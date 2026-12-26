"""Safe boundary tests: an idle trusted helper stands in for a slow parser."""

import subprocess
import sys
import threading

import pytest
from fastapi.testclient import TestClient
from test_api import wait

from stacklens import worker
from stacklens.api import create_app

ROW = {"path": "sample.py", "language": "Python", "text": "def sample(): pass"}


def idle_process():
    return subprocess.Popen(
        [sys.executable, "-I", "-c", "import time; time.sleep(30)"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )


@pytest.mark.skipif(sys.platform != "linux", reason="Linux child rlimits")
def test_live_worker_resource_caps():
    import resource

    with worker.ParserWorker() as parser:
        assert parser.extract(ROW)["symbols"]
        for key, cap in (
            (resource.RLIMIT_CORE, 0),
            (resource.RLIMIT_AS, worker.ADDRESS_BYTES),
            (resource.RLIMIT_CPU, worker.CPU_SECONDS),
        ):
            soft, hard = resource.prlimit(parser.process.pid, key)
            assert 0 <= soft <= hard <= cap


@pytest.mark.skipif(sys.platform != "linux", reason="Linux child rlimits")
def test_never_relax_inherited_resource_limits(monkeypatch):
    import resource

    seen = {}
    monkeypatch.setattr(resource, "getrlimit", lambda key: (64, 128))
    monkeypatch.setattr(resource, "setrlimit", lambda key, limit: seen.update({key: limit}))
    worker.apply_child_limits()
    assert seen[resource.RLIMIT_AS] == seen[resource.RLIMIT_CPU] == (64, 64)
    assert seen[resource.RLIMIT_CORE] == (0, 0)


def test_bounded_request_does_not_launch_child(monkeypatch):
    monkeypatch.setattr(worker, "MAX_REQUEST", 32)
    with worker.ParserWorker() as parser, pytest.raises(worker.ParserError, match="input too large"):
        parser.extract(ROW)
    assert parser.process is None


def test_truncated_child_response_reaped_and_replaced(monkeypatch):
    with worker.ParserWorker() as parser:
        assert parser.extract(ROW)["symbols"]
        child = parser.process
        with monkeypatch.context() as m:
            m.setattr(worker, "MAX_FACTS", 10)
            with pytest.raises(worker.ParserError):
                parser.extract(ROW)
        assert child.poll() is not None and parser.process is None
        assert parser.extract(ROW)["symbols"]


def test_wall_timeout_reaps_waiting_child(monkeypatch):
    child = idle_process()
    monkeypatch.setattr(worker, "_spawn", lambda: child)
    with worker.ParserWorker() as parser:
        parser.timeout = 0.1
        with pytest.raises(worker.ParserError, match="timed out"):
            parser.extract(ROW)
        assert child.poll() is not None and parser.process is None


def test_cancel_while_parsing_keeps_published_snapshot(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    path = root / "sample.py"
    path.write_text(ROW["text"])
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    monkeypatch.setenv("STACKLENS_PARSE_SECONDS", "20")
    token = "p" * 32
    with TestClient(
        create_app(token, [root]),
        base_url="http://127.0.0.1:7331",
        headers={"Authorization": f"Bearer {token}"},
    ) as client:
        job = client.post("/api/v1/repos", json={"location": str(root)}).json()
        assert wait(client, job["job"])["state"] == "completed"
        base = "/api/v1/repos/" + job["repo"]
        path.write_text("def different(): pass")
        started = threading.Event()
        children = []

        def spawn():
            proc = idle_process()
            children.append(proc)
            started.set()
            return proc

        monkeypatch.setattr(worker, "_spawn", spawn)
        jid = client.post(base + "/jobs").json()["job"]
        assert started.wait(5)
        assert client.post("/api/v1/jobs/" + jid + "/cancel").is_success
        assert wait(client, jid)["state"] == "cancelled"
        assert children[0].poll() is not None
        assert client.get(base + "/source?path=sample.py").json()["text"] == ROW["text"]
