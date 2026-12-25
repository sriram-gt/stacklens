import time

from fastapi.testclient import TestClient

from stacklens.api import create_app


def wait(client, job):
    for _ in range(300):
        data = client.get("/api/v1/jobs/" + job).json()
        if data["state"] in ("completed", "warnings", "failed", "cancelled"):
            return data
        time.sleep(0.02)
    raise AssertionError("timeout")


def test_web(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "code"
    root.mkdir()
    (root / "service.py").write_text("def calculate(): pass")
    token = "a" * 32
    with TestClient(create_app(token, [root]), base_url="http://127.0.0.1:7331") as c:
        repos = "/api/v1/repos"
        assert c.get(repos).status_code == 401
        c.headers["Authorization"] = "Bearer " + token
        assert c.get(repos, headers={"Origin": "https://elsewhere.local"}).status_code == 403
        assert c.post(repos, json={"location": str(tmp_path)}).status_code == 400
        job = c.post(repos, json={"location": str(root)}).json()
        assert wait(c, job["job"])["state"] == "completed"
        repo = repos + "/" + job["repo"]
        assert c.get(repo + "/graph").json()["nodes"][0]["name"] == "service.py"
        assert c.get(repo + "/source?path=../service.py").status_code == 404
        assert c.get(repo + "/search?q=calculate").json()[0]["line"] == 1
        assert wait(c, c.post(repo + "/jobs").json()["job"])["report"]["reused"] == 1
        assert c.delete(repo).status_code == 200
        assert (root / "service.py").exists()
