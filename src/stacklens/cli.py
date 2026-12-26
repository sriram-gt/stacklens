import json
import os
import secrets
from pathlib import Path
from typing import Annotated

import sqlalchemy as sa
import typer
from rich.console import Console

from . import history as snapshots
from . import ingest, queries
from . import store as s
from .graph import dependencies
from .syntax import grammar

app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False)
repositories = typer.Typer()
app.add_typer(repositories, name="repos")
console = Console(highlight=False, markup=False)


def output(value, machine=False):
    if machine:
        print(json.dumps(value, ensure_ascii=True))
    elif isinstance(value, list):
        for n in value:
            console.print(
                f"{n.get('name', '')}   {n.get('path', n.get('root', ''))}   {n.get('line', '')}"
            )
    else:
        console.print(value)


def lookup(path):
    result = s.rows(sa.select(s.repos).where(s.repos.c.root == str(Path(path).resolve())))
    if not result or not result[0]["summary"]:
        raise typer.BadParameter("Run stacklens analyze PATH first")
    return result[0]


@app.command()
def analyze(path: Path, incremental: bool = True, json: bool = False, generated: bool = False):
    try:
        repo = s.register(ingest.approved(str(path), [path]))
        rid = repo["id"]
        with s.lock(rid):
            report = s.analyze(rid, s.queue(rid), incremental, generated)
        output(report, json)
    except Exception as e:
        typer.echo(
            f"Analysis failed ({type(e).__name__}). Check directory access, limits and concurrent jobs.",
            err=True,
        )
        raise typer.Exit(1) from e


@repositories.command(name="list")
def listing(json: bool = False):
    output(s.rows(sa.select(s.repos)), json)


@app.command()
def summary(path: Path, json: bool = False):
    output(lookup(path)["summary"], json)


@app.command()
def history(path: Path, snapshot: str = "", json: bool = False):
    """List retained analysis summaries or inspect one using --snapshot ID."""
    rid = lookup(path)["id"]
    with s.db().connect() as c:
        if snapshot:
            try:
                output(snapshots.snapshot(c, rid, snapshot), json)
            except LookupError as exc:
                raise typer.BadParameter("Snapshot not retained for this repository") from exc
            return
        records = snapshots.list_snapshots(c, rid)
    if json:
        output(records, True)
    else:
        for rec in records:
            console.print(
                f"{rec['id']}  {rec['files']} files  {rec['nodes']} nodes  {rec['edges']} edges"
            )


@app.command()
def apis(path: Path, json: bool = False):
    output(queries.search(lookup(path)["id"], kind="endpoint", limit=10000), json)


@app.command()
def database(path: Path, json: bool = False):
    output(queries.search(lookup(path)["id"], kind="model", limit=10000), json)


@app.command(name="dependencies")
def deps(path: Path, json: bool = False):
    rid = lookup(path)["id"]
    output(
        dict(
            **dependencies(*s.graph(rid)), packages=queries.search(rid, kind="dependency", limit=10000)
        ),
        json,
    )


@app.command()
def impact(
    path: Path,
    file: str = typer.Option(...),
    depth: int = typer.Option(3, min=1, max=8),
    json: bool = False,
):
    rid = lookup(path)["id"]
    target = next((n for n in queries.search(rid, file, "file", limit=10000) if n["path"] == file), None)
    if not target:
        raise typer.BadParameter("Use an indexed repository-relative file path with forward slashes")
    data = queries.view(rid, "impact", target["id"], depth)
    output(data if json else data["nodes"], json)


@app.command()
def export(path: Path, format: str = "markdown"):
    import sys

    from .reports import export as render

    try:
        sys.stdout.buffer.write((render(lookup(path)["id"], format) + "\n").encode("utf8"))
    except ValueError as e:
        raise typer.BadParameter(str(e)) from e


@app.command()
def graph(path: Path, format: str = "mermaid"):
    export(path, format)


@app.command()
def doctor():
    for language in sorted(ingest.CODE):
        console.print(language, grammar(language).abi_version)
    s.rows(sa.select(s.repos.c.id).limit(1))
    console.print("SQLite WAL ready", s.home())


@app.command()
def serve(
    allow: Annotated[list[Path] | None, typer.Option("--allow")] = None,
    port: int = 7331,
    dev: bool = False,
):
    import uvicorn

    from .api import create_app

    container = os.getenv("STACKLENS_CONTAINER") == "1"
    if container and not os.getenv("STACKLENS_TOKEN"):
        raise typer.BadParameter("Container mode requires STACKLENS_TOKEN")
    token = os.getenv("STACKLENS_TOKEN") or secrets.token_urlsafe(32)
    api = create_app(token, [p.resolve(strict=True) for p in (allow or [])], port, dev)
    if not container:
        typer.echo(f"Open http://127.0.0.1:{5173 if dev else port}/#token={token}")
    uvicorn.run(
        api,
        host="0.0.0.0" if container else "127.0.0.1",
        port=port,
        access_log=False,
        proxy_headers=False,
    )
