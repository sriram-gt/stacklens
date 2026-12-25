from stacklens import store as s


def test_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "data"))
    root = tmp_path / "code"
    root.mkdir()
    a = root / "a.py"
    a.write_text("from b import pay\ndef run(): return pay()")
    (root / "b.py").write_text("import a\ndef pay(): pass")
    (root / "client.ts").write_text("import {foo} from './lib'; export const app = () => foo()")
    (root / "lib.js").write_text("export function foo() {}")
    rid = s.register(root)["id"]

    def run():
        return s.analyze(rid, s.queue(rid))

    first = run()
    assert first["cycles"] == 1 and first["kinds"]["function"] == 4
    ns, es = s.graph(rid)
    assert len([e for e in es if e["kind"] == "CALLS" and e["status"] == "inferred"]) == 2
    assert run()["reused"] == 4
    assert s.graph(rid) == (ns, es)
    a.unlink()
    (root / "b.py").write_text("pass")
    (root / "new.py").write_text("class New: pass")
    last = run()
    assert last["reused"] == 2 and last["cycles"] == 0
    assert last["changes"]["removed"] == ["a.py"]
    assert last["changes"]["modified"] == ["b.py"]
    assert not any(x["name"] == "pay" for x in s.graph(rid)[0])
