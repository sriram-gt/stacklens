from pathlib import Path

import pytest

from stacklens import queries, reports
from stacklens import store as s


def endpoints(path):
    rid = s.register(path)["id"]
    s.analyze(rid, s.queue(rid))
    return queries.search(rid, kind="endpoint")


def test_literal_mounts_preserve_rule_slashes_source_and_handler(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = Path("tests/fixtures/flask_mounts")
    nodes = endpoints(root)
    by_name = {n["name"]: n for n in nodes}
    assert len(nodes) == len(by_name) == 6
    assert {n["meta"]["full"] for n in nodes if n["status"] == "confirmed"} == {
        "/v1/purchases/<int:order_id>/",
        "/v1/purchases/",
        "/orders/<int:order_id>/",
        "/orders/",
        "/",
        "/<int:order_id>/",
    }
    assert all(n["status"] == "confirmed" for n in nodes)
    nested = by_name["GET /v1/purchases/<int:order_id>/"]
    assert nested["meta"]["mounts"] == [["application.py", 6], ["catalog.py", 5]]
    assert (nested["path"], nested["line"]) == ("orders.py", 6)
    symbols, edges = s.graph(nested["repo"])
    handler = next(e for e in edges if e["kind"] == "ROUTES_TO" and e["source"] == nested["id"])
    assert handler["status"] == "confirmed"
    assert next(n for n in symbols if n["id"] == handler["target"])["name"] == "details"
    assert "/v1/purchases/{order_id}/" in reports.openapi(nodes)["paths"]


@pytest.mark.parametrize(
    ("constructor", "register", "full", "confirmed"),
    [
        ("url_prefix=get_prefix()", 'url_prefix="/fixed"', "/fixed/x", True),
        ("url_prefix=get_prefix()", "url_prefix=None", "?/x", False),
        ("**factory_options()", "", "?/x", False),
        ('None, None, None, "/positional"', "", "/positional/x", True),
        ('url_prefix="/original"', "url_prefix=get_prefix()", "?/x", False),
        ('url_prefix="/original"', "**get_options()", "?/x", False),
    ],
)
def test_dynamic_and_positional_registration(
    tmp_path, monkeypatch, constructor, register, full, confirmed
):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "fixture"
    root.mkdir()
    (root / "app.py").write_text(
        "from flask import Flask, Blueprint\n"
        "app = Flask(__name__)\n"
        f"bp = Blueprint('bp', __name__, {constructor})\n"
        "@bp.get('/x')\n"
        "def show(): return 'x'\n"
        f"app.register_blueprint(bp, {register})\n"
        "raise Exception('Analyzed targets must never be executed')\n"
    )
    [node] = endpoints(root)
    assert node["meta"]["full"] == full
    assert node["status"] == ("confirmed" if confirmed else "unresolved")
    assert node["meta"]["mounts"] == [["app.py", 6]]
    assert bool(reports.openapi([node])["paths"]) is confirmed


def test_ambiguous_import_and_cyclic_mounts_arent_confirmed(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "fixture"
    root.mkdir()
    (root / "section.py").write_text(
        "from flask import Blueprint\n"
        "outer = Blueprint('outer', __name__)\n"
        "inner = Blueprint('inner', __name__)\n"
        "@inner.get('/items')\n"
        "def list_items(): return []\n"
        "outer.register_blueprint(inner)\n"
        "inner.register_blueprint(outer)\n"
    )
    (root / "service.py").write_text(
        "from flask import Flask\n"
        "from section import outer as bp\n"
        "from unknown_module import outer as bp\n"
        "app = Flask(__name__)\n"
        "app.register_blueprint(bp, url_prefix='/guessed')\n"
    )
    [node] = endpoints(root)
    assert node["status"] == "unresolved"
    assert "/guessed" not in node["name"]
    assert reports.openapi([node])["paths"] == {}


@pytest.mark.parametrize(
    ("prefix", "full", "confirmed"),
    [
        ("/api", "/api", True),
        ("/api/", "/api/", True),
        ("", "", False),
    ],
)
def test_empty_rule_preserves_mount_exactly(tmp_path, monkeypatch, prefix, full, confirmed):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "fixture"
    root.mkdir()
    (root / "app.py").write_text(
        "from flask import Flask, Blueprint\n"
        "app = Flask(__name__)\n"
        f"bp = Blueprint('bp', __name__, url_prefix={prefix!r})\n"
        "@bp.get('')\n"
        "def root(): return 'x'\n"
        "app.register_blueprint(bp)\n"
    )
    [route] = endpoints(root)
    assert route["meta"]["full"] == full
    assert route["status"] == ("confirmed" if confirmed else "unresolved")
