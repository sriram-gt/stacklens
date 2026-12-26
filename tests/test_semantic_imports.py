from stacklens import store as s


def test_explicit_barrel_reexports(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "source"
    root.mkdir()
    sources = {
        "lib.ts": "export function real() {}",
        "barrel.ts": "export {real as named} from './lib'",
        "index.ts": "export {named as default} from './barrel'",
        "main.ts": "import invoke from './index'; export function run() {invoke()}",
        "a.ts": "export {cycle} from './b'",
        "b.ts": "export {cycle} from './a'",
        "bad.ts": "import {cycle} from './a'; export function bad() {cycle()}",
        "local.ts": "import {real} from './lib'; export {real as alias}",
        "consumer.ts": "import {alias} from './local'; export function use() {alias()}",
        "missing.ts": "export {go as absent} from './unavailable'",
        "missing_consumer.ts": "import {absent} from './missing'; absent()",
        "star.ts": "export * from './lib'",
        "star_consumer.ts": "import {real} from './star'; real()",
    }
    for name, code in sources.items():
        (root / name).write_text(code)
    rid = s.register(root)["id"]
    s.analyze(rid, s.queue(rid))
    nodes, edges = s.graph(rid)
    by_id = {node["id"]: node for node in nodes}
    calls = {e["path"]: (e["status"], by_id[e["target"]]["name"]) for e in edges if e["kind"] == "CALLS"}
    assert calls["main.ts"] == ("inferred", "real")
    assert calls["consumer.ts"] == ("inferred", "real")
    assert calls["bad.ts"] == ("unresolved", "cycle")
    assert calls["missing_consumer.ts"] == ("unresolved", "absent")
    assert calls["star_consumer.ts"] == ("unresolved", "real")
    assert any(
        e["kind"] == "EXPORTS" and e["path"] == "index.ts" and by_id[e["target"]]["name"] == "real"
        for e in edges
    )


def test_python_dotted_imports(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "source"
    root.mkdir()
    (root / "pkg").mkdir()
    (root / "pkg" / "sub.py").write_text("def go(): pass")
    (root / "app.py").write_text("import pkg.sub\ndef run(): return pkg.sub.go()")
    rid = s.register(root)["id"]
    s.analyze(rid, s.queue(rid))
    nodes, edges = s.graph(rid)
    by_id = {node["id"]: node for node in nodes}
    calls = [e for e in edges if e["kind"] == "CALLS"]
    assert len(calls) == 1
    assert calls[0]["status"] == "inferred"
    assert by_id[calls[0]["target"]]["path"] == "pkg/sub.py"
