import json
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from stacklens import history
from stacklens import store as s
from stacklens.api import create_app
from stacklens.cli import app


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "private"))
    root = tmp_path / "project"
    root.mkdir()
    (root / "example.py").write_text("def first(): return 'private source content'\n", encoding="utf8")
    return root, s.register(root)["id"]


def run(rid):
    jid = s.queue(rid)
    summary = s.analyze(rid, jid)
    return jid, summary


def test_history_browse_delete_and_cli(repo, tmp_path):
    root, rid = repo
    old, first = run(rid)
    (root / "example.py").unlink()
    new, _ = run(rid)
    other = tmp_path / "other"
    other.mkdir()
    other_id = s.register(other)["id"]

    token = "a" * 32
    endpoint = f"/api/v1/repos/{rid}/snapshots"
    with TestClient(create_app(token), base_url="http://localhost:7331") as client:
        assert client.get(endpoint).status_code == 401
        assert client.get(f"{endpoint}/{old}").status_code == 401
        client.headers["authorization"] = "Bearer " + token
        records = client.get(endpoint).json()
        assert [r["id"] for r in records] == [new, old]
        assert [r["files"] for r in records] == [0, 1]
        assert "changes" not in records[1]
        assert client.get(endpoint, params={"limit": 1, "offset": 1}).json() == records[1:]
        assert client.get(endpoint, params={"offset": str(2**100)}).json() == []
        assert client.get(endpoint, params={"limit": 21}).status_code == 422
        assert client.get(endpoint, params={"offset": -1}).status_code == 422
        assert client.get("/api/v1/repos/missing/snapshots").status_code == 404
        assert client.get(f"/api/v1/repos/{other_id}/snapshots").json() == []
        assert client.get(f"/api/v1/repos/{other_id}/snapshots/{old}").status_code == 404
        assert client.get(f"{endpoint}/missing").status_code == 404
        detail = client.get(f"{endpoint}/{old}").json()
        assert detail["date"] == first["date"]
        assert detail["changes"]["added"] == {"paths": ["example.py"], "partial": False}
        assert detail["changes"]["unstaged"] is None
        assert "private source content" not in json.dumps(detail)
        assert "example.py" in client.get(f"{endpoint}/{new}").json()["changes"]["removed"]["paths"]
        assert CliRunner().invoke(app, ["history", str(root)]).exit_code == 0
        cli = CliRunner().invoke(app, ["history", str(root), "--json"])
        assert cli.exit_code == 0 and json.loads(cli.stdout) == records
        cli = CliRunner().invoke(app, ["history", str(root), "--snapshot", old, "--json"])
        assert cli.exit_code == 0 and json.loads(cli.stdout) == detail

        assert client.delete(f"/api/v1/repos/{rid}").status_code == 200
        assert client.get(f"{endpoint}/{old}").status_code == 404
    with s.db().connect() as c:
        assert history.list_snapshots(c, rid) == []
    assert root.is_dir()


def test_failed_publication_and_cancel_preserve_current_and_history(repo, monkeypatch):
    root, rid = repo
    old, summary = run(rid)
    (root / "example.py").write_text("def second(): pass\n")
    original = history.publish

    def fail_after_insertion(c, rid, jid, new_summary):
        original(c, rid, jid, new_summary)
        raise RuntimeError("simulated storage failure")

    monkeypatch.setattr(history, "publish", fail_after_insertion)
    failed = s.queue(rid)
    with pytest.raises(RuntimeError, match="storage failure"):
        s.analyze(rid, failed)
    assert s.get(s.jobs, failed)["state"] == "failed"
    cancelled = s.queue(rid)
    s.update(cancelled, cancel=True)
    assert s.analyze(rid, cancelled) is None
    assert s.get(s.jobs, cancelled)["state"] == "cancelled"
    assert s.get(s.repos, rid)["summary"] == summary
    with s.db().connect() as c:
        assert [x["id"] for x in history.list_snapshots(c, rid)] == [old]
        assert "def first()" in c.scalar(sa.select(s.files.c.text).where(s.files.c.repo == rid))


def test_retention_is_per_repo_and_independent_of_clock(repo, tmp_path):
    _, rid = repo
    other = tmp_path / "other"
    other.mkdir()
    other_id = s.register(other)["id"]
    summary = {
        "files": 0,
        "nodes": 0,
        "edges": 0,
        "date": 1,
        "changes": {"added": ["x" * 1000, *[str(i) for i in range(history.PATH_SAMPLE + 2)]]},
    }
    with s.db().begin() as c:
        history.publish(c, other_id, "other", summary)
        for i in range(history.RETENTION + 3):
            history.publish(c, rid, str(i), summary)
        retained = history.list_snapshots(c, rid, limit=1000)
        assert [row["id"] for row in retained] == list(map(str, range(history.RETENTION + 2, 2, -1)))
        assert history.snapshot(c, other_id, "other")["id"] == "other"
        assert history.snapshot(c, rid, "3")["changes"]["added"] == {
            "paths": [str(i) for i in range(history.PATH_SAMPLE)],
            "partial": True,
        }
        with pytest.raises(LookupError):
            history.snapshot(c, rid, "2")


def test_upgrade_preserves_and_backfills_only_last_published_summary(tmp_path, monkeypatch):
    folder = tmp_path / "existing"
    folder.mkdir()
    monkeypatch.setenv("STACKLENS_HOME", str(folder))
    root = tmp_path / "code"
    root.mkdir()
    engine = sa.create_engine(sa.URL.create("sqlite", database=str(folder / "index.sqlite")))
    config = Config()
    config.set_main_option("script_location", str(Path(s.__file__).with_name("migrations")))
    legacy = {"date": 7.0, "files": 2, "nodes": 4, "edges": 1, "revision": None, "version": "3"}
    with engine.begin() as c:
        config.attributes["connection"] = c
        command.upgrade(config, "search_fts_v1")
        assert "snapshot_history" not in sa.inspect(c).get_table_names()
        c.execute(s.repos.insert().values(id="prior", root=str(root), kind="local", summary=legacy))
        c.execute(s.repos.insert().values(id="empty", root=str(tmp_path / "empty"), kind="local"))
    engine.dispose()
    with s.db().connect() as c:
        assert s.get(s.repos, "prior")["summary"] == legacy
        assert history.snapshot(c, "prior", "baseline-prior")["date"] == 7
        assert history.list_snapshots(c, "empty") == []
    new, _ = run("prior")
    with s.db().connect() as c:
        assert [r["id"] for r in history.list_snapshots(c, "prior")] == [new, "baseline-prior"]
