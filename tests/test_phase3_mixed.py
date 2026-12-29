"""CLI evidence checks on an original source-only logistics project, not a deployed corpus."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from stacklens.cli import app

ROOT = Path(__file__).parent / "fixtures" / "dispatch"


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    # No project dependencies are installed and none of the target modules run.
    # Fetch public reports from the same temporary index created by the CLI.
    runner = CliRunner()
    env = {"STACKLENS_HOME": str(tmp_path_factory.mktemp("dispatch-index"))}

    def command(*args):
        result = runner.invoke(app, list(args), env=env)
        assert result.exit_code == 0, (result.output, result.exception)
        return json.loads(result.stdout)

    command("analyze", str(ROOT), "--json")
    return command("export", str(ROOT), "--format", "json"), command(
        "export", str(ROOT), "--format", "openapi"
    )


def test_mixed_routes_and_openapi_keep_declaration_lines(snapshot):
    graph, spec = snapshot
    nodes = {n["id"]: n for n in graph["nodes"]}
    endpoints = [n for n in nodes.values() if n["kind"] == "endpoint"]
    confirmed = {(n["name"], n["path"], n["line"]): n for n in endpoints if n["status"] == "confirmed"}
    fastapi = confirmed["GET /v1/shipments/{tracking_id}", "control/routes.py", 7]
    gateway = confirmed["POST /dispatch/:id", "gateway/index.ts", 6]
    assert len(confirmed) == 2
    assert fastapi["meta"]["mounts"] == [["control/app.py", 5]]

    handlers = {
        (e["source"], nodes[e["target"]]["name"], nodes[e["target"]]["path"], nodes[e["target"]]["line"])
        for e in graph["edges"]
        if e["kind"] == "ROUTES_TO" and e["status"] == "confirmed"
    }
    assert (fastapi["id"], "shipment", "control/routes.py", 8) in handlers
    assert (gateway["id"], "dispatch", "gateway/dispatch.ts", 1) in handlers

    # An Express path computed at runtime and a Flask mount supplied by a
    # deployment-specific function must not be exported as confirmed paths.
    unresolved = {(n["path"], n["line"], n["name"]) for n in endpoints if n["status"] == "unresolved"}
    assert {(p, line) for p, line, _ in unresolved} == {("collector/app.py", 8), ("gateway/index.ts", 7)}
    assert {name for _, _, name in unresolved} == set(spec["x-omitted"])
    assert set(spec["paths"]) == {"/v1/shipments/{tracking_id}", "/dispatch/{id}"}
    assert spec["paths"]["/v1/shipments/{tracking_id}"]["get"]["x-source"] == "control/routes.py:7"
    assert spec["paths"]["/dispatch/{id}"]["post"]["x-source"] == "gateway/index.ts:6"


def test_mixed_graph_preserves_import_call_and_database_evidence(snapshot):
    graph, _ = snapshot
    nodes = {n["id"]: n for n in graph["nodes"]}

    def links(kind, path):
        return [
            (e, nodes[e["source"]], nodes[e["target"]])
            for e in graph["edges"]
            if e["kind"] == kind and e["path"] == path
        ]

    gateway_imports = {
        (e["line"], e["meta"]["module"], e["status"], target["path"], target["kind"])
        for e, _, target in links("IMPORTS", "gateway/index.ts")
    }
    assert (2, "./dispatch", "confirmed", "gateway/dispatch.ts", "file") in gateway_imports
    assert (3, "deployment-settings", "unresolved", "gateway/index.ts", "unresolved") in gateway_imports

    assert (9, "shipment", "inferred", "control/service.py", 4, "load_shipment") in {
        (e["line"], source["name"], e["status"], target["path"], target["line"], target["name"])
        for e, source, target in links("CALLS", "control/routes.py")
    }
    assert {
        (e["line"], e["meta"]["column"], source["name"], target["name"], target["kind"], e["status"])
        for e, source, target in links("HAS_FOREIGN_KEY", "control/records.py")
    } == {
        (17, "depot_id", "Shipment", "Depot", "model", "confirmed"),
        (18, "carrier_id", "Shipment", "carriers.id", "unresolved", "unresolved"),
    }
