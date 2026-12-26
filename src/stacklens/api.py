"""Loopback application boundary."""

import os
import secrets
import shutil
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

import sqlalchemy as sa
from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from filelock import Timeout
from pydantic import BaseModel, Field

from . import history as snapshots
from . import ingest, queries
from . import store as s
from .graph import dependencies


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    digest: str = ""
    consent: bool = False


class Registration(BaseModel):
    kind: Literal["local", "git", "example"] = "local"
    location: str = Field(default="", max_length=1024)


class View(BaseModel):
    nodes: list[dict]
    edges: list[dict]
    total: int
    partial: bool
    paths: dict


class Repository(BaseModel):
    id: str
    name: str
    kind: str
    root: str
    summary: dict | None


class Job(BaseModel):
    id: str
    repo: str
    state: str
    done: int
    total: int
    started: float
    error: str | None
    report: dict | None


class Submitted(BaseModel):
    repo: str
    job: str


def create_app(token: str, roots=(), port=7331, dev=False):
    if len(token) < 24:
        raise ValueError("Access token must be at least 24 characters")
    pool = ThreadPoolExecutor(max_workers=2)
    base = Path(__file__).resolve().parents[2]

    @asynccontextmanager
    async def lifespan(app):
        for row in s.rows(sa.select(s.jobs).where(s.jobs.c.state.not_in(s.TERMINAL))):
            try:
                with s.lock(row["repo"]):
                    s.update(row["id"], state="interrupted")
            except Timeout:
                pass
        yield
        pool.shutdown()

    app = FastAPI(
        title="StackLens",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    api = APIRouter(prefix="/api/v1")
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {"http://" + h for h in hosts}
    if dev:
        origins.add("http://127.0.0.1:5173")

    def error(msg, status):
        return JSONResponse({"error": msg}, status_code=status)

    @app.middleware("http")
    async def gate(request: Request, call_next):
        headers = request.headers
        if (
            headers.get("host") not in hosts
            or headers.get("origin")
            and headers["origin"] not in origins
        ):
            return error("Invalid origin", 403)
        if request.url.path.startswith("/api/"):
            if not secrets.compare_digest(
                headers.get("authorization", "").encode(), ("Bearer " + token).encode()
            ):
                return error("Local access token required", 401)
            if request.method not in ("GET", "HEAD"):
                cap = ingest.MAX_BYTES if request.url.path == "/api/v1/zip" else 16384
                length = headers.get("content-length", "0" if request.method == "DELETE" else "")
                if (
                    "transfer-encoding" in headers
                    or not length.isdigit()
                    or len(length) > 12
                    or int(length) > cap
                ):
                    return error("Invalid request size", 413)
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; worker-src 'self' blob:; frame-ancestors 'none'; object-src 'none'",
            }
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, e):
        return error("Invalid request parameters", 422)

    @app.exception_handler(HTTPException)
    async def http_error(request, e):
        return error(str(e.detail), e.status_code)

    @app.exception_handler(LookupError)
    async def missing(request, e):
        return error("Record or indexed source unavailable", 404)

    @app.exception_handler(ValueError)
    @app.exception_handler(OSError)
    async def bad(request, e):
        return error(str(e) if isinstance(e, ValueError) else "Path unavailable", 400)

    @app.exception_handler(Timeout)
    async def busy(request, e):
        return error("Analysis already running", 409)

    def submit(repo, prepare=None, incremental=True, generated=False, cleanup=None):
        rid = repo["id"]
        guard = s.lock(rid)
        guard.acquire()
        try:
            if len(s.rows(sa.select(s.jobs.c.id).where(s.jobs.c.state.not_in(s.TERMINAL)))) >= 8:
                raise HTTPException(429, "Job queue full")
            jid = s.queue(rid)

            def work():
                try:
                    s.analyze(rid, jid, incremental, generated, prepare)
                finally:
                    try:
                        if cleanup:
                            cleanup.unlink(missing_ok=True)
                    finally:
                        guard.release(force=True)

            pool.submit(work)
            return {"job": jid, "repo": rid}
        except Exception:
            guard.release()
            raise

    @api.get("/openapi.json")
    def spec() -> dict:
        return app.openapi()

    @api.get("/health")
    def health() -> dict:
        return {
            "version": s.VERSION,
            "roots": [str(r) for r in roots],
            "limits": {"files": ingest.MAX_FILES, "bytes": ingest.MAX_BYTES, "file": ingest.MAX_FILE},
            "example": (base / "examples/harbor").is_dir(),
        }

    @api.get("/repos")
    def repos() -> list[Repository]:
        return s.rows(sa.select(s.repos).order_by(s.repos.c.name).limit(500))

    @api.post("/repos")
    def register(body: Registration) -> Submitted:
        if body.kind == "git":
            url = body.location
            ingest.git_host(url)
            root = s.home() / "imports" / uuid4().hex
            root.mkdir(parents=True)
            return submit(
                s.register(root, url.split("/")[-1], "git"),
                lambda path, tick: ingest.clone(url, path, tick),
            )
        if body.kind == "example":
            root = base / "examples/harbor"
            if not root.is_dir():
                raise LookupError()
            return submit(s.register(root, "Harbor · Example", "example"))
        return submit(s.register(ingest.approved(body.location, roots)))

    @api.post("/zip")
    async def archive(request: Request) -> Submitted:
        root = s.home() / "imports" / uuid4().hex
        root.mkdir(parents=True)
        temp = root.with_suffix(".zip")
        try:
            with temp.open("xb") as out:
                async for chunk in request.stream():
                    out.write(chunk)
        except BaseException:
            temp.unlink(missing_ok=True)
            root.rmdir()
            raise
        return submit(
            s.register(root, "Archive " + root.name[:6], "zip"),
            lambda path, tick: ingest.extract(temp, path, tick),
            cleanup=temp,
        )

    @api.get("/repos/{rid}")
    def detail(rid: str) -> Repository:
        return s.get(s.repos, rid)

    @api.delete("/repos/{rid}")
    def delete(rid: str) -> dict:
        repo = s.get(s.repos, rid)
        with s.lock(repo["id"]), s.db().begin() as c:
            for table in (s.files, s.entities, s.jobs):
                c.execute(table.delete().where(table.c.repo == rid))
            c.execute(s.repos.delete().where(s.repos.c.id == rid))
        root = Path(repo["root"])
        if (
            repo["kind"] in ("git", "zip")
            and root.resolve().parent == s.home() / "imports"
            and not ingest.link(root)
        ):
            shutil.rmtree(root)
        return {"removed": rid}

    @api.post("/repos/{rid}/jobs")
    def start(rid: str, incremental: bool = True, generated: bool = False) -> Submitted:
        return submit(s.get(s.repos, rid), incremental=incremental, generated=generated)

    @api.get("/repos/{rid}/jobs")
    def history(rid: str) -> list[Job]:
        return s.rows(
            sa.select(s.jobs).where(s.jobs.c.repo == rid).order_by(s.jobs.c.started.desc()).limit(50)
        )

    @api.get("/repos/{rid}/snapshots")
    def retained(
        rid: str,
        offset: int = Query(0, ge=0),
        limit: int = Query(snapshots.RETENTION, ge=1, le=snapshots.RETENTION),
    ) -> list[dict]:
        with s.db().connect() as c:
            if c.scalar(sa.select(s.repos.c.id).where(s.repos.c.id == rid)) is None:
                raise LookupError("Repository unavailable")
            return snapshots.list_snapshots(c, rid, offset, limit)

    @api.get("/repos/{rid}/snapshots/{sid}")
    def retained_snapshot(rid: str, sid: str) -> dict:
        with s.db().connect() as c:
            return snapshots.snapshot(c, rid, sid)

    @api.get("/jobs/{jid}")
    def status(jid: str) -> Job:
        return s.get(s.jobs, jid)

    @api.post("/jobs/{jid}/cancel")
    def cancel(jid: str) -> Job:
        s.update(jid, cancel=True)
        return status(jid)

    @api.get("/repos/{rid}/search")
    def search(
        rid: str,
        q: str = Query("", max_length=200),
        kind: str = "",
        language: str = "",
        offset: int = Query(0, ge=0),
        limit: int = Query(50, ge=1, le=200),
        content: bool = False,
        method: str = "",
        framework: str = "",
    ) -> list[dict]:
        return queries.search(rid, q, kind, language, offset, limit, content, method, framework)

    @api.get("/repos/{rid}/source")
    def source(rid: str, path: str) -> dict:
        return queries.source(rid, path)

    @api.get("/repos/{rid}/graph")
    def graph(
        rid: str,
        mode: Literal["files", "schema", "apis", "modules", "all", "impact"] = "files",
        focus: str = "",
        depth: int = Query(2, ge=1, le=8),
        kind: str = "",
        relation: str = "",
        q: str = "",
        limit: int = Query(60, ge=1, le=100),
        offset: int = Query(0, ge=0),
    ) -> View:
        return queries.view(rid, mode, focus, depth, kind, relation, q, limit, offset)

    @api.get("/repos/{rid}/dependencies")
    def deps(rid: str, offset: int = Query(0, ge=0)) -> dict:
        ns, es = s.graph(rid)
        info = dependencies(ns, es)
        paths = {n["id"]: n["path"] for n in ns}
        for n in info["counts"]:
            n["path"] = paths[n["id"]]
        info["cycles"] = [[paths[k] for k in group[:100]] for group in info["cycles"]]
        return {k: values[offset : offset + 100] for k, values in info.items()}

    @api.get("/repos/{rid}/architecture")
    def architecture(rid: str, offset: int = Query(0, ge=0)) -> list[dict]:
        e = s.entities.c
        return [
            r["data"]
            for r in s.rows(
                sa.select(e.data)
                .where(
                    e.repo == rid,
                    e.kind == "file",
                    sa.func.json_array_length(e.data, "$.meta.roles") > 0,
                )
                .order_by(e.path)
                .offset(offset)
                .limit(50)
            )
        ]

    @api.get("/repos/{rid}/tree")
    def tree(rid: str, folder: str = "", offset: int = Query(0, ge=0)) -> list[dict]:
        prefix = folder + "/" if folder else ""
        children = {}
        for r in s.rows(
            sa.select(s.files.c.path, s.files.c.status)
            .where(s.files.c.repo == rid, s.files.c.path.startswith(prefix, autoescape=True))
            .order_by(s.files.c.path)
        ):
            name, slash, _ = r["path"][len(prefix) :].partition("/")
            children[name] = {
                "path": prefix + name,
                "name": name,
                "directory": bool(slash),
                "status": "directory" if slash else r["status"],
            }
        return sorted(children.values(), key=lambda x: (not x["directory"], x["name"]))[
            offset : offset + 100
        ]

    @api.get("/repos/{rid}/export")
    def export(
        rid: str, format: Literal["markdown", "json", "mermaid", "graphml", "openapi"] = "markdown"
    ):
        from fastapi import Response

        from .reports import FORMATS
        from .reports import export as render

        ext, mime = FORMATS[format]
        return Response(
            render(rid, format),
            media_type=mime,
            headers={"Content-Disposition": f'attachment; filename="stacklens.{ext}"'},
        )

    from . import assistant

    @api.get("/provider")
    def provider() -> dict:
        return assistant.config()

    @api.post("/repos/{rid}/preview")
    def preview(rid: str, body: Question) -> dict:
        return assistant.preview(rid, body.question)

    @api.post("/repos/{rid}/ask")
    async def ask(rid: str, body: Question, request: Request) -> list[dict]:
        from starlette.concurrency import run_in_threadpool

        bundle = await run_in_threadpool(preview, rid, body)
        if bundle["digest"] != body.digest:
            raise ValueError("Preview changed. Review again.")
        return await assistant.generate(body.question, bundle, body.consent, request.is_disconnected)

    app.include_router(api)
    dist = Path(os.getenv("STACKLENS_WEB", base / "apps/web/dist"))
    if dist.is_dir():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app
