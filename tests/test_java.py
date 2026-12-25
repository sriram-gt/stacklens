from pathlib import Path

from stacklens import queries
from stacklens import store as s


def test_java(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "data"))
    rid = s.register(Path("tests/fixtures/java"))["id"]
    report = s.analyze(rid, s.queue(rid))
    assert report["frameworks"] == ["JPA", "Spring Boot", "Spring MVC"]
    assert not report["warnings"]
    routes = queries.search(rid, kind="endpoint")
    assert routes[0]["name"] == "GET /orders/{id}"
    assert routes[0]["status"] == "confirmed"
    assert any(n["kind"] == "model" for n in queries.view(rid, "all", routes[0]["id"], 5)["nodes"])
    model = queries.search(rid, kind="model")[0]
    assert model["meta"]["table"] == "orders"
    assert model["meta"]["columns"][1]["nullable"] is False
    assert model["meta"]["columns"][1]["name"] == "order_number"
