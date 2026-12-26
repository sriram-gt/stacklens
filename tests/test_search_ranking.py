"""Literal search relevance and stable paging across indexed repositories."""

from stacklens import queries
from stacklens import store as s


def test_symbol_relevance_and_pagination(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "data"))
    root = tmp_path / "repo"
    root.mkdir()
    (root / "alpha.py").write_text(
        "def z_order(): pass\ndef Order(): pass\ndef order_service(): pass\n", encoding="utf-8"
    )
    (root / "order_path.py").write_text("def aaa(): pass\n", encoding="utf-8")
    rid = s.register(root)["id"]
    assert s.analyze(rid, s.queue(rid))["files"] == 2

    hits = queries.search(rid, "ORDER", language="Python")
    names = [n["name"] for n in hits]
    assert names.index("Order") < names.index("order_service") < names.index("z_order")
    assert names.index("z_order") < names.index("aaa")
    assert queries.search(rid, "ORDER", language="Python", limit=2) == hits[:2]
    assert queries.search(rid, "ORDER", language="Python", offset=2, limit=2) == hits[2:4]
    assert queries.search(rid, "ORDER", language="JavaScript") == []


def test_content_relevance_literal_escaping_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "data"))
    root = tmp_path / "repo"
    root.mkdir()
    (root / "a.py").write_text("# filler\n# 100%_needle\n", encoding="utf-8")
    (root / "z.py").write_text("# 100%_needle\n", encoding="utf-8")
    (root / "other.py").write_text("# 100XXneedle\n", encoding="utf-8")
    rid = s.register(root)["id"]
    s.analyze(rid, s.queue(rid))
    other = tmp_path / "another"
    other.mkdir()
    (other / "x.py").write_text("# 100%_needle\n", encoding="utf-8")
    other_rid = s.register(other)["id"]
    s.analyze(other_rid, s.queue(other_rid))

    hits = queries.search(rid, "100%_NEEDLE", content=True)
    assert [(n["path"], n["line"]) for n in hits] == [("z.py", 1), ("a.py", 2)]
    assert queries.search(rid, "100%_NEEDLE", content=True, offset=1, limit=1) == hits[1:]
    assert queries.search(other_rid, "100%_NEEDLE", content=True)[0]["path"] == "x.py"
    assert queries.search(rid, "", content=True) == []


def test_changes_preserve_utf8_bom_and_reject_split_index(tmp_path, monkeypatch):
    import hashlib
    import struct
    import subprocess

    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "data"))
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "--template="], cwd=root, check=True)
    path = root / "example.py"
    path.write_bytes(b"\xef\xbb\xbfdef initial(): pass")
    subprocess.run(["git", "add", "example.py"], cwd=root, check=True)
    rid = s.register(root)["id"]
    assert s.analyze(rid, s.queue(rid))["changes"]["unstaged"] == []
    path.write_bytes(b"\xef\xbb\xbfdef edited(): pass")
    assert s.analyze(rid, s.queue(rid))["changes"]["unstaged"] == ["example.py"]
    index = root / ".git" / "index"
    raw = index.read_bytes()[:-20] + struct.pack(">4sI", b"link", 0)
    index.write_bytes(raw + hashlib.sha1(raw, usedforsecurity=False).digest())
    assert s.analyze(rid, s.queue(rid))["changes"]["unstaged"] is None
