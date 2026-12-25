from pathlib import Path

from stacklens import queries
from stacklens import store as s


def test_harbor(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    rid = s.register(Path("examples/harbor"))["id"]
    result = s.analyze(rid, s.queue(rid))
    assert not result["warnings"]
    routes = queries.search(rid, kind="endpoint")
    assert {r["name"] for r in routes} == {"GET /api/v1/shop/orders/{order_id}", "GET /health"}
    assert all(r["status"] == "confirmed" for r in routes)
    ns, es = s.graph(rid)
    assert len([e for e in es if e["kind"] == "ROUTES_TO" and e["status"] == "confirmed"]) == 2
    assert len(queries.view(rid, "schema")["edges"]) == 2
    assert any(
        e["kind"] == "IMPORTS" and e["meta"]["module"] == "@/OrderCard" and e["status"] == "confirmed"
        for e in es
    )
    model = next(n for n in ns if n["name"] == "Order" and n["kind"] == "model")
    assert any(n["kind"] == "endpoint" for n in queries.view(rid, "impact", model["id"], 5)["nodes"])


def test_flask(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    rid = s.register(Path("tests/fixtures/edge"))["id"]
    assert s.analyze(rid, s.queue(rid))["cycles"] == 1
    assert queries.search(rid, kind="endpoint")[0]["name"] == "DELETE /items/<int:key>"
