import subprocess

from stacklens import store as s


def test_git_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "data"))
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "--template="], cwd=root, check=True)
    path = root / "example.py"
    path.write_bytes(b"def initial(): pass")
    subprocess.run(["git", "add", "example.py"], cwd=root, check=True)
    rid = s.register(root)["id"]
    assert s.analyze(rid, s.queue(rid))["changes"]["unstaged"] == []
    path.write_bytes(b"def edited(): pass")
    assert s.analyze(rid, s.queue(rid))["changes"]["unstaged"] == ["example.py"]
