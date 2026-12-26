"""HTTP contract tests with an ephemeral loopback server, never a real model."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from fastapi.testclient import TestClient

from stacklens import assistant
from stacklens import store as s
from stacklens.api import create_app


@pytest.fixture()
def daemon(monkeypatch):
    seen = []
    state = {"models": [{"name": "fixture:latest", "size": 123}]}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, data):
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            seen.append((self.path, None, self.headers.get("Authorization")))
            self.respond(state)

        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, payload, self.headers.get("Authorization")))
            self.respond({"message": {"content": '{"claims":[{"text":"A fixture","refs":["E1"]}]}'}})

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        monkeypatch.setitem(
            assistant.TARGETS, "ollama", f"http://127.0.0.1:{server.server_port}/api/chat"
        )
        try:
            yield seen, state
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_ollama_consent_to_wire(tmp_path, monkeypatch, daemon):
    seen, state = daemon
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    monkeypatch.setenv("STACKLENS_PROVIDER", "ollama")
    monkeypatch.setenv("STACKLENS_MODEL", "fixture")
    monkeypatch.setenv("STACKLENS_API_KEY", "unused-fake-key")
    root = tmp_path / "code"
    root.mkdir()
    (root / "fare.py").write_text("def calculate_fare():\n    password='redact-me'\n    return 5\n")
    repo = s.register(root)["id"]
    s.analyze(repo, s.queue(repo))
    token = "x" * 32
    url = f"/api/v1/repos/{repo}"
    question = "What does calculate_fare do?"
    with TestClient(create_app(token, [root]), base_url="http://127.0.0.1:7331") as client:
        client.headers["Authorization"] = "Bearer " + token
        preview = client.post(url + "/preview", json={"question": question})
        assert preview.status_code == 200
        bundle = preview.json()
        assert bundle["evidence"] and "[redacted]" in str(bundle["evidence"])
        assert not seen
        ask = {"question": question, "digest": bundle["digest"]}
        assert client.post(url + "/ask", json=ask).status_code == 400
        assert (
            client.post(url + "/ask", json={**ask, "consent": True, "digest": "old"}).status_code == 400
        )
        assert not seen
        result = client.post(url + "/ask", json={**ask, "consent": True})
        assert result.status_code == 200
        assert result.json() == [{"text": "A fixture", "citations": [bundle["evidence"][0]]}]
        assert [row[0] for row in seen] == ["/api/tags", "/api/chat"]
        assert all(auth is None for _, _, auth in seen)
        payload = seen[1][1]
        assert (
            payload["model"] == "fixture" and payload["stream"] is False and payload["format"] == "json"
        )
        assert "tools" not in payload and payload["messages"][0]["role"] == "system"
        assert json.loads(payload["messages"][1]["content"]) == {
            "question": question,
            "evidence": bundle["evidence"],
        }
        assert "redact-me" not in json.dumps(payload)
        # Even an unchanged model name may now point to a remote alias.
        seen.clear()
        state["models"][0]["remote_model"] = "remote"
        blocked = client.post(url + "/ask", json={**ask, "consent": True})
        assert blocked.status_code == 400 and "no evidence was sent" in blocked.text
        assert seen == [("/api/tags", None, None)]


@pytest.mark.parametrize(
    ("models", "name"),
    [
        (None, "fixture"),
        ([None, {}], "fixture"),
        ([{"name": "another", "size": 1}], "fixture"),
        ([{"name": "fixture:cloud", "size": 1}], "fixture:cloud"),
        ([{"name": "fixture:q4-cloud", "size": 1}], "fixture:q4-cloud"),
        ([{"name": "fixture", "size": 1, "remote_host": "somewhere"}], "fixture:latest"),
        ([{"name": "fixture", "size": False}], "fixture"),
        ([{"name": "fixture", "size": 1}, {"name": "fixture:latest", "size": 1}], "fixture"),
    ],
)
def test_unconfirmed_model_is_rejected(models, name):
    assert not assistant.installed_local_model({"models": models}, name)
