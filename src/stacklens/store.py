import os
import time
from collections import Counter
from functools import lru_cache, partial
from pathlib import Path
from uuid import uuid4

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from filelock import FileLock

from . import VERSION, history
from .changes import unstaged
from .graph import build, dependencies
from .ingest import CODE, discover, link, revision
from .search_fts import configure as configure_search
from .syntax import empty
from .worker import ParserError, ParserWorker

schema = sa.MetaData()


def col(name, typ=sa.String, **kw):
    return sa.Column(name, typ, **kw)


repos = sa.Table(
    "repositories",
    schema,
    col("id", primary_key=True),
    col("name"),
    col("root", unique=True),
    col("kind"),
    col("summary", sa.JSON),
)
jobs = sa.Table(
    "jobs",
    schema,
    col("id", primary_key=True),
    col("repo", index=True),
    col("state"),
    col("done", sa.Integer),
    col("total", sa.Integer),
    col("started", sa.Float),
    col("error"),
    col("cancel", sa.Boolean),
    col("report", sa.JSON),
)
files = sa.Table(
    "files",
    schema,
    col("repo", primary_key=True),
    col("path", primary_key=True),
    col("digest"),
    col("language"),
    col("size", sa.Integer),
    col("status"),
    col("text", sa.Text),
    col("facts", sa.JSON),
)
entities = sa.Table(
    "entities",
    schema,
    col("repo", primary_key=True),
    col("id", primary_key=True),
    col("kind", index=True),
    col("name"),
    col("path", index=True),
    col("edge", sa.Boolean),
    col("data", sa.JSON),
)
TERMINAL = {"completed", "warnings", "failed", "cancelled", "interrupted"}


def home():
    return Path(os.getenv("STACKLENS_HOME", Path.home() / ".stacklens")).resolve()


@lru_cache
def connect(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    engine = sa.create_engine(
        sa.URL.create("sqlite", database=str(folder / "index.sqlite")), connect_args={"timeout": 30}
    )
    with FileLock(str(folder / "schema.lock")), engine.begin() as c:
        c.exec_driver_sql("PRAGMA journal_mode=WAL")
        cfg = Config()
        cfg.set_main_option(
            "script_location", str(Path(__file__).with_name("migrations")).replace("%", "%%")
        )
        cfg.attributes["connection"] = c
        # SQLite legacy transaction control may autocommit DDL before the
        # migration version is written. Keep the schema and backfill together.
        with c.begin_nested():
            command.upgrade(cfg, "head")
            configure_search(c)
    return engine


def db():
    return connect(home())


def rows(query):
    with db().connect() as c:
        return [dict(r) for r in c.execute(query).mappings()]


def get(table, key):
    values = rows(sa.select(table).where(table.c.id == key))
    if not values:
        raise LookupError("Record not found")
    return values[0]


def write(stmt):
    with db().begin() as c:
        c.execute(stmt)


def register(root, name=None, kind="local"):
    root = root.resolve()
    if root.is_relative_to(home()) and kind == "local":
        raise ValueError("Private StackLens directory")
    values = rows(sa.select(repos).where(repos.c.root == str(root)))
    if values:
        return values[0]
    rid = uuid4().hex
    write(repos.insert().values(id=rid, root=str(root), name=name or root.name, kind=kind))
    return get(repos, rid)


def lock(rid):
    return FileLock(str(home() / (rid + ".lock")), timeout=0, thread_local=False)


def queue(rid):
    jid = uuid4().hex
    write(
        jobs.insert().values(
            repo=rid, id=jid, state="queued", started=time.time(), done=0, total=0, cancel=False
        )
    )
    return jid


def update(jid, **values):
    write(jobs.update().where(jobs.c.id == jid).values(**values))


def graph(rid):
    ns: list[dict] = []
    es: list[dict] = []
    with db().connect() as c:
        for edge, data in c.execute(
            sa.select(entities.c.edge, entities.c.data).where(entities.c.repo == rid)
        ):
            (es if edge else ns).append(data)
    return ns, es


class Cancelled(Exception):
    pass


def analyze(rid, jid, incremental=True, generated=False, prepare=None):
    repo = get(repos, rid)
    root = Path(repo["root"])
    start = time.monotonic()
    last: list[str | float] = ["", 0.0]

    def tick(state, i=0, total=0):
        now = time.monotonic()
        if now - start > int(os.getenv("STACKLENS_SECONDS", "300")):
            raise ValueError("Analysis timeout")
        if last[0] != state or now - float(last[1]) > 0.15:
            if get(jobs, jid)["cancel"]:
                raise Cancelled()
            update(jid, state=state, done=i, total=total)
            last[:] = [state, now]

    try:
        if prepare:
            prepare(root, tick)
        elif repo["kind"] in ("git", "zip") and not repo["summary"]:
            raise ValueError("Incomplete import. Remove it and import again.")
        if not root.is_dir() or root.resolve() != root or link(root):
            raise ValueError("Repository unavailable")
        before = repo["summary"] or {}
        previous = {
            r["path"]: r
            for r in rows(
                sa.select(files.c.path, files.c.digest, files.c.status).where(files.c.repo == rid)
            )
        }
        current = {row["path"]: row for row in discover(root, tick, generated, home())}
        reused = 0
        warnings = []
        modified = []
        with db().connect() as c, ParserWorker() as worker:
            for i, (path, row) in enumerate(current.items()):
                tick("parsing", i, len(current))
                old = previous.get(path)
                if old and old["digest"] != row["digest"]:
                    modified.append(path)
                row.update(repo=rid, facts=empty())
                if row["status"] != "indexed":
                    continue
                if (
                    incremental
                    and before.get("version") == VERSION
                    and old
                    and old["digest"] == row["digest"]
                    and old["status"] != "failed"
                ):
                    row.update(
                        status=old["status"],
                        facts=c.scalar(
                            sa.select(files.c.facts).where(files.c.repo == rid, files.c.path == path)
                        ),
                    )
                    reused += 1
                else:
                    try:
                        row["facts"] = worker.extract(row, partial(tick, "parsing", i, len(current)))
                        if row["language"] in CODE | {"Prisma"}:
                            row["status"] = "analyzed"
                    except ParserError as e:
                        row["status"] = "failed"
                        row["facts"]["warnings"].append(str(e))
                for msg in row["facts"]["warnings"]:
                    warnings.append({"path": path, "message": msg})
        if current and all(row["status"] == "failed" for row in current.values()):
            raise ValueError("All parsers failed. Check the worker environment and input formats.")
        tick("building")
        g = build(rid, current, tick)
        ns, es = list(g.nodes.values()), list(g.edges.values())
        stats = dependencies(ns, es)
        old_nodes, old_edges = graph(rid)

        def delta(old, new):
            data = {r["id"]: r for r in old}
            return {
                k: [
                    {"id": x, "name": group[x]["name"], "path": group[x]["path"]}
                    for x in sorted(keys)[:200]
                ]
                for k, keys, group in [
                    ("added", new.keys() - data.keys(), new),
                    ("removed", data.keys() - new.keys(), data),
                    ("changed", {x for x in new.keys() & data.keys() if data[x] != new[x]}, new),
                ]
            }

        summary = {
            "version": VERSION,
            "revision": revision(root),
            "previous": before.get("revision"),
            "date": time.time(),
            "files": len(current),
            "reused": reused,
            "nodes": len(ns),
            "edges": len(es),
            "cycles": len(stats["cycles"]),
            "unresolved": sum(e["status"] == "unresolved" for e in es),
            "languages": Counter(r["language"] for r in current.values()),
            "coverage": Counter(r["status"] for r in current.values()),
            "frameworks": sorted({x for r in current.values() for x in r["facts"]["frameworks"]}),
            "kinds": Counter(n["kind"] for n in ns),
            "warnings": warnings[:200],
            "changes": {
                "unstaged": unstaged(root, current),
                "added": sorted(current.keys() - previous.keys())[:200],
                "removed": sorted(previous.keys() - current.keys())[:200],
                "modified": modified[:200],
                "nodes": delta(old_nodes, g.nodes) if before else {},
                "edges": delta(old_edges, g.edges) if before else {},
            },
        }
        tick("persisting")
        with db().begin() as c:
            for table in (entities, files):
                c.execute(table.delete().where(table.c.repo == rid))
            for table, records in (
                (files, list(current.values())),
                (
                    entities,
                    [
                        {
                            "repo": rid,
                            "id": n["id"],
                            "kind": n["kind"],
                            "name": n["name"],
                            "path": n["path"],
                            "edge": "target" in n,
                            "data": n,
                        }
                        for n in ns + es
                    ],
                ),
            ):
                for k in range(0, len(records), 500):
                    c.execute(table.insert(), records[k : k + 500])
            summary["seconds"] = round(time.monotonic() - start, 3)
            history.publish(c, rid, jid, summary)
            c.execute(repos.update().where(repos.c.id == rid).values(summary=summary))
            c.execute(
                jobs.update()
                .where(jobs.c.id == jid)
                .values(
                    state="warnings" if warnings else "completed",
                    done=len(current),
                    total=len(current),
                    report={
                        k: summary[k]
                        for k in ("revision", "files", "reused", "seconds", "nodes", "edges")
                    },
                )
            )
        return summary
    except Cancelled:
        update(jid, state="cancelled")
    except Exception as exc:
        update(
            jid,
            state="failed",
            error=str(exc)[:220]
            if type(exc) is ValueError
            else type(exc).__name__ + " while analyzing. Check paths, format and limits.",
        )
        raise
