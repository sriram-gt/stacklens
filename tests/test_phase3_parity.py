"""The cached CLI path and a forced reparse must publish the same evidence."""

import json

import pytest
import sqlalchemy as sa
from typer.testing import CliRunner

from stacklens import ingest, queries
from stacklens import store as s
from stacklens.cli import app


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "project"
    root.mkdir()
    return root


def put(root, path, text):
    path = root / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf8")


def cli(*args):
    result = CliRunner().invoke(app, args)
    assert result.exit_code == 0, (result.output, result.exception)
    return json.loads(result.stdout)


def analyze(root, mode="--incremental"):
    return cli("analyze", str(root), mode, "--json")


def exported(root):
    return cli("export", str(root), "--format", "json")


def by_id(records):
    return {record["id"]: record for record in records}


def assert_full_parity(root, warm):
    # IDs are registration-scoped. Reparse the same tree under the same ID
    # without consulting cached facts, so IDs, anchors, and metadata all count.
    cold_summary = analyze(root, "--no-incremental")
    assert cold_summary["reused"] == 0
    cold = exported(root)
    for key in ("nodes", "edges"):
        assert len(warm[key]) == len(cold[key])
        assert by_id(warm[key]) == by_id(cold[key])
    for key in (
        "files",
        "coverage",
        "languages",
        "frameworks",
        "kinds",
        "cycles",
        "unresolved",
        "warnings",
    ):
        assert warm["summary"][key] == cold_summary[key]


def import_target(snapshot, path, module, line):
    (edge,) = [
        e
        for e in snapshot["edges"]
        if e["kind"] == "IMPORTS" and e["path"] == path and e["meta"]["module"] == module
    ]
    assert edge["line"] == line
    target = by_id(snapshot["nodes"])[edge["target"]]
    if edge["status"] == "unresolved":
        assert target["kind"] == "unresolved"
        return None
    assert edge["status"] == "confirmed" and target["kind"] == "file"
    return target["path"]


def test_edits_renames_removals_and_alias_change_match_full_rebuild(project):
    config = {"compilerOptions": {"paths": {"@/*": ["old/*"]}}}
    put(project, "tsconfig.json", json.dumps(config))
    put(project, "main.ts", "import {run} from '@/task';\nrun();\n")
    put(project, "old/task.ts", "// sample-anchor\nexport function run() {}\n")
    put(project, "keep.py", "def untouched(): pass\n")
    put(project, "removed.py", "def discarded(): pass\n")
    analyze(project)
    assert import_target(exported(project), "main.ts", "@/task", 1) == "old/task.ts"

    (project / "new").mkdir()
    (project / "old/task.ts").rename(project / "new/task.ts")
    (project / "removed.py").unlink()
    put(project, "added.py", "def added(): pass\n")
    put(project, "main.ts", "\nimport {run} from '@/task';\nrun();\n")
    config["compilerOptions"]["paths"]["@/*"] = ["new/*"]
    put(project, "tsconfig.json", json.dumps(config))
    report = analyze(project)
    assert report["reused"] > 0
    assert set(report["changes"]["removed"]) == {"old/task.ts", "removed.py"}
    assert set(report["changes"]["added"]) == {"new/task.ts", "added.py"}
    assert set(report["changes"]["modified"]) == {"main.ts", "tsconfig.json"}
    warm = exported(project)
    assert import_target(warm, "main.ts", "@/task", 2) == "new/task.ts"
    (rid,) = {n["repo"] for n in warm["nodes"]}
    assert [(h["path"], h["line"]) for h in queries.search(rid, "sample-anchor", content=True)] == [
        ("new/task.ts", 1)
    ]
    assert queries.source(rid, "main.ts")["text"].splitlines()[1] == "import {run} from '@/task';"
    with pytest.raises(LookupError):
        queries.source(rid, "old/task.ts")
    assert_full_parity(project, warm)


def test_unchanged_importer_relinks_on_workspace_name_and_export_changes(project):
    put(project, "package.json", '{"private":true,"workspaces":["packages/*"]}')
    put(
        project,
        "packages/app/package.json",
        '{"name":"app","dependencies":{"@example/lib":"workspace:*"}}',
    )
    caller = "packages/app/main.ts"
    put(project, caller, "import {read} from '@example/lib';\nread();\n")
    manifest = {"name": "@example/lib", "exports": "./first.ts"}
    put(project, "packages/lib/package.json", json.dumps(manifest))
    for name in ("first", "second"):
        put(project, f"packages/lib/{name}.ts", "export function read() {}\n")
    analyze(project)
    assert import_target(exported(project), caller, "@example/lib", 1) == "packages/lib/first.ts"

    # A manifest-only edit must rebind an unchanged caller to another file.
    manifest["exports"] = "./second.ts"
    put(project, "packages/lib/package.json", json.dumps(manifest))
    report = analyze(project)
    assert report["reused"] == report["files"] - 1
    warm = exported(project)
    assert import_target(warm, caller, "@example/lib", 1) == "packages/lib/second.ts"
    assert_full_parity(project, warm)

    # Two declared members have the same package name. Neither candidate wins.
    put(project, "packages/shadow/package.json", json.dumps(manifest))
    put(project, "packages/shadow/second.ts", "export function read() {}\n")
    assert analyze(project)["reused"] > 0
    ambiguous = exported(project)
    assert import_target(ambiguous, caller, "@example/lib", 1) is None
    assert_full_parity(project, ambiguous)

    (project / "packages/shadow/package.json").unlink()
    assert analyze(project)["reused"] > 0
    restored = exported(project)
    assert import_target(restored, caller, "@example/lib", 1) == "packages/lib/second.ts"
    assert_full_parity(project, restored)


def test_failed_reanalysis_keeps_exported_graph_sources_and_history(project, monkeypatch):
    put(project, "app.ts", "import {run} from './lib';\nrun();\n")
    put(project, "lib.ts", "export function run() {}\n")
    original_source = (project / "lib.ts").read_bytes().decode("utf-8")
    analyze(project)
    before = exported(project)
    history = cli("history", str(project), "--json")
    (rid,) = {n["repo"] for n in before["nodes"]}
    (project / "lib.ts").rename(project / "moved.ts")
    put(project, "app.ts", "import {run} from './moved';\nrun();\n")

    # Trip the actual discovery limit instead of faking successful work.
    monkeypatch.setattr(ingest, "MAX_FILES", 1)
    failed = CliRunner().invoke(app, ["analyze", str(project), "--incremental", "--json"])
    assert failed.exit_code == 1
    assert exported(project) == before
    assert cli("history", str(project), "--json") == history
    assert queries.source(rid, "app.ts")["text"].splitlines()[0] == "import {run} from './lib';"
    assert queries.source(rid, "lib.ts")["text"] == original_source
    with pytest.raises(LookupError):
        queries.source(rid, "moved.ts")


def test_upgrade_from_version_four_discards_old_manifest_facts(project):
    # A Phase 2 index contains parsed facts but no workspace-export evidence.
    # Recreate that cache boundary without depending on git or another wheel.
    put(project, "package.json", '{"private":true,"workspaces":["packages/*"]}')
    put(project, "app.ts", "import {read} from '@example/lib';\nread();\n")
    put(project, "packages/lib/package.json", '{"name":"@example/lib","exports":"./index.ts"}')
    put(project, "packages/lib/index.ts", "export function read() {}\n")
    published = analyze(project)
    (rid,) = {n["repo"] for n in exported(project)["nodes"]}
    with s.db().begin() as connection:
        connection.execute(
            s.repos.update().where(s.repos.c.id == rid).values(summary={**published, "version": "4"})
        )
        rows = connection.execute(
            sa.select(s.files.c.path, s.files.c.facts).where(s.files.c.repo == rid)
        ).all()
        for path, facts in rows:
            if path.endswith("package.json"):
                facts.pop("npm_workspace", None)
                connection.execute(
                    s.files.update()
                    .where(s.files.c.repo == rid, s.files.c.path == path)
                    .values(facts=facts)
                )

    upgraded = analyze(project)
    assert upgraded["version"] != "4" and upgraded["reused"] == 0
    assert import_target(exported(project), "app.ts", "@example/lib", 1) == "packages/lib/index.ts"
    assert analyze(project)["reused"] == upgraded["files"]
