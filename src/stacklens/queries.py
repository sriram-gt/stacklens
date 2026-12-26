"""Read-only indexed views. No filesystem access."""

from collections import defaultdict, deque

import sqlalchemy as sa

from . import search_fts
from .graph import uid
from .store import db, entities, files, graph, rows


def source(rid, path):
    with db().connect() as c:
        text = c.scalar(
            sa.select(files.c.text).where(
                files.c.repo == rid, files.c.path == path, files.c.digest != ""
            )
        )
        if text is None:
            raise LookupError("Source unavailable for this file")
        findings = list(
            c.scalars(
                sa.select(entities.c.data)
                .where(entities.c.repo == rid, entities.c.path == path, ~entities.c.edge)
                .limit(500)
            )
        )
        return {"path": path, "text": text, "findings": findings}


def _literal_rank(column, q, start):
    """Rank literal matches without changing escape or case semantics."""
    return sa.case(
        (sa.func.lower(column) == q.lower(), start),
        (column.istartswith(q, autoescape=True), start + 1),
        (column.icontains(q, autoescape=True), start + 2),
        else_=start + 3,
    )


def search(rid, q="", kind="", language="", offset=0, limit=50, content=False, method="", framework=""):
    if content:
        if not q:
            return []
        stmt = sa.select(files.c.path, files.c.text).where(
            files.c.repo == rid, files.c.text.icontains(q, autoescape=True)
        )
        if language:
            stmt = stmt.where(files.c.language == language)
        results = []
        # Favor paths that match the search term, then use the first occurrence
        # as a deterministic relevance signal without changing literal matching.
        rank = _literal_rank(files.c.path, q, 0)
        position = sa.func.instr(sa.func.lower(files.c.text), q.lower())
        paths = search_fts.candidates(q, rid)
        with db().connect() as c:
            if paths is not None and search_fts.enabled(c):
                stmt = stmt.where(files.c.path.in_(paths))
            page = c.execute(stmt.order_by(rank, position, files.c.path).offset(offset).limit(limit))
            matches = page.mappings().all()
        for row in matches:
            text = row["text"]
            start = max(0, text.lower().find(q.lower()))
            results.append(
                {
                    "id": uid(row["path"]),
                    "name": row["path"],
                    "path": row["path"],
                    "line": text.count("\n", 0, start) + 1,
                    "kind": "text",
                    "meta": {},
                    "status": "confirmed",
                    "snippet": text[max(start - 50, 0) : start + 120],
                }
            )
        return results
    e = entities.c
    stmt = sa.select(e.data).where(e.repo == rid, ~e.edge)
    if kind:
        stmt = stmt.where(e.kind == kind)
    if method:
        stmt = stmt.where(sa.func.json_extract(e.data, "$.meta.method") == method)
    if framework:
        stmt = stmt.where(sa.func.json_extract(e.data, "$.meta.framework") == framework)
    if language:
        stmt = stmt.where(
            e.path.in_(sa.select(files.c.path).where(files.c.repo == rid, files.c.language == language))
        )
    if q:
        qualified = sa.func.json_extract(e.data, "$.meta.q")
        stmt = stmt.where(
            sa.or_(
                e.name.icontains(q, autoescape=True),
                e.path.icontains(q, autoescape=True),
                qualified.icontains(q, autoescape=True),
            )
        )
        # Exact and prefix name hits outrank contained name hits. Qualified
        # names outrank incidental matches in a file path. Keep stable ties.
        rank = sa.case(
            (e.name.icontains(q, autoescape=True), _literal_rank(e.name, q, 0)),
            (qualified.icontains(q, autoescape=True), _literal_rank(qualified, q, 3)),
            else_=_literal_rank(e.path, q, 6),
        )
        stmt = stmt.order_by(rank)
    return [r["data"] for r in rows(stmt.order_by(e.name, e.id).offset(offset).limit(limit))]


def view(rid, mode="files", focus="", depth=2, kind="", relation="", q="", limit=60, offset=0):
    ns, es = graph(rid)
    if mode == "modules":
        groups: dict = {}
        mapping = {}
        for n in ns:
            if n["kind"] != "file":
                continue
            folder = n["path"].rpartition("/")[0] or "."
            key = uid(rid, folder)
            mapping[n["id"]] = key
            groups.setdefault(
                key, dict(n, id=key, kind="module", name=folder, path="", meta={"members": 0})
            )["meta"]["members"] += 1
        aggregate: dict = {}
        for e in es:
            a, b = mapping.get(e["source"]), mapping.get(e["target"])
            if a and b and a != b:
                group = aggregate.setdefault(
                    (a, b), dict(e, id=uid(a, b), source=a, target=b, meta={"count": 0})
                )
                group["meta"]["count"] += 1
        ns, es = list(groups.values()), list(aggregate.values())
    index = {n["id"]: n for n in ns}
    paths = {}
    partial = False
    if relation:
        es = [e for e in es if e["kind"] == relation]
    if focus:
        if focus not in index:
            raise LookupError("Select an indexed node")
        adjacent = defaultdict(list)
        for e in es:
            a, b = e["source"], e["target"]
            if mode == "all" and index[focus]["kind"] == "endpoint":
                if e["kind"] in ("ROUTES_TO", "CALLS", "MAPS_TO_TABLE", "REFERENCES"):
                    adjacent[a].append(b)
            elif mode == "impact":
                if e["status"] == "unresolved":
                    partial = True
                if e["kind"] == "EXPORTS":
                    continue
                if e["kind"] == "DEFINES":
                    adjacent[a].append(b)
                else:
                    adjacent[b].append(a)
            else:
                adjacent[a].append(b)
                adjacent[b].append(a)
        paths[focus] = [focus]
        queue = deque([focus])
        while queue:
            key = queue.popleft()
            if len(paths[key]) > depth:
                if any(n not in paths for n in adjacent[key]):
                    partial = True
                continue
            for other in adjacent[key]:
                if other not in paths:
                    if len(paths) >= limit:
                        partial = True
                        break
                    paths[other] = paths[key] + [other]
                    queue.append(other)
        ns = [index[k] for k in paths]
    elif mode in ("files", "schema", "apis"):
        expected = {"files": "file", "schema": "model", "apis": "endpoint"}[mode]
        ns = [n for n in ns if n["kind"] == expected]
    if kind:
        ns = [n for n in ns if n["kind"] == kind]
    if q:
        ns = [n for n in ns if q.lower() in (n["name"] + " " + n["path"]).lower()]
    total = len(ns)
    ns = ns[offset : offset + limit]
    selected = {n["id"] for n in ns}
    es = [e for e in es if e["source"] in selected and e["target"] in selected]
    return {
        "nodes": ns,
        "edges": es[:250],
        "paths": paths,
        "partial": partial or len(es) > 250 or total > limit,
        "total": total,
    }
