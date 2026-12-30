import json

import pytest

from stacklens import store
from stacklens.ts_paths import SourcePaths, config_facts
from stacklens.workspace import WorkspaceIndex


def config(paths, **opts):
    return json.dumps({"compilerOptions": {"paths": paths, **opts}})


def resolver(configs, paths):
    files = {
        path: {"facts": {"tsconfig": config_facts(text)}, "status": "indexed"}
        for path, text in configs.items()
    }
    files.update({path: {"facts": {}, "status": "analyzed"} for path in paths})
    return SourcePaths(files, WorkspaceIndex(files))


def test_closest_config_owns_import_and_more_specific_rule_wins():
    declarations = [("@/*", ["broad/*"]), ("@/lib/*", ["precise/*"]), ("@/lib/a", ["pinned.ts"])]
    files = [
        "src/broad/lib/a.ts",
        "packages/a/src/precise/a.ts",
        "packages/a/src/broad/lib/b.ts",
        "packages/a/src/precise/b.ts",
        "packages/a/src/pinned.ts",
    ]
    for rules in (dict(declarations), dict(reversed(declarations))):
        configs = {
            "tsconfig.json": config({"@/*": ["src/broad/*"]}),
            "packages/a/tsconfig.json": config(rules, baseUrl="src"),
        }
        for ordered in (configs, dict(reversed(configs.items()))):
            resolve = resolver(ordered, files).resolve
            assert resolve("app.ts", "@/lib/a") == (
                "src/broad/lib/a.ts",
                "alias_indexed",
                "tsconfig.json",
            )
            assert resolve("packages/a/ui/app.ts", "@/lib/a") == (
                "packages/a/src/pinned.ts",
                "alias_indexed",
                "packages/a/tsconfig.json",
            )
            assert resolve("packages/a/ui/app.ts", "@/lib/b") == (
                "packages/a/src/precise/b.ts",
                "alias_indexed",
                "packages/a/tsconfig.json",
            )


@pytest.mark.parametrize(
    ("inner", "reason"),
    [
        ("{}", "external_or_unresolved"),
        ('{"extends":"../tsconfig.json"}', "unsupported_tsconfig"),
        ('{"compilerOptions":{"paths":{,"x":["./root.ts"]}}}', "invalid_tsconfig"),
        ('{"compilerOptions":{},}', "external_or_unresolved"),
        ('{"compilerOptions":{,}}', "invalid_tsconfig"),
        ('{"compilerOptions":{},"compilerOptions":{}}', "invalid_tsconfig"),
        (
            '{"compilerOptions":{"paths":{"@/*":["../mapped/*","./local/*"]}}}',
            "unsupported_alias_target",
        ),
    ],
)
def test_no_parent_fallback_through_nearer_config(inner, reason):
    resolve = resolver(
        {"tsconfig.json": config({"@/*": ["mapped/*"]}), "app/tsconfig.json": inner},
        ["mapped/a.ts", "app/local/a.ts"],
    ).resolve
    assert resolve("app/source.ts", "@/a")[:2] == (None, reason)


def test_jsonc_literal_and_wildcard_suffix_and_ambiguous_pattern():
    evidence = """{
      // comment tokens in a string don't start a comment
      "description":"https://example.test/*ignore*/",
      "compilerOptions": { /* in between */ "paths": {
        "@/*/svc": ["src/*/service"], "@/*": ["other/*"],
        "exact": ["./index"], // trailing comma
      },},
    }"""
    resolve = resolver(
        {"tsconfig.json": evidence}, ["index.ts", "src/user/service.ts", "other/user/svc.ts"]
    ).resolve
    assert resolve("app.ts", "exact")[0] == "index.ts"
    assert resolve("app.ts", "@/user/svc")[:2] == (None, "ambiguous_alias_pattern")


@pytest.mark.parametrize(
    ("mapping", "sources", "reason"),
    [
        ("../outside", ["outside.ts"], "alias_outside_index"),
        ("./m", ["m.ts", "m/index.ts"], "alias_ambiguous"),
        ("./missing", [], "alias_missing"),
        ("/absolute", [], "unsupported_alias_target"),
    ],
)
def test_never_fabricates_alias_target(mapping, sources, reason):
    resolve = resolver({"tsconfig.json": config({"exact": [mapping]})}, sources).resolve
    assert resolve("app.ts", "exact") == (None, reason, "tsconfig.json")


def test_real_parser_to_graph_preserves_anchors_exports_and_uncertainty(tmp_path, monkeypatch):
    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "source"
    sources = {
        "tsconfig.json": config({"@/*": ["old/*"]}),
        "old/lib.ts": "export function run() {}",
        "app/tsconfig.json": config({"@/*": ["./new/*"]}),
        "app/new/lib.ts": "function hidden() {}\nexport function run() {}\n",
        "app/barrel.ts": "export {run as act} from '@/lib'\n",
        "app/main.ts": "import {act} from './barrel'\nimport {hidden} from '@/lib'\nact()\nhidden()\n",
    }
    for path, text in sources.items():
        dest = root / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
    rid = store.register(root)["id"]
    store.analyze(rid, store.queue(rid))
    nodes, edges = store.graph(rid)
    by_id = {n["id"]: n for n in nodes}
    alias = next(
        e for e in edges if e["kind"] == "IMPORTS" and e["path"] == "app/main.ts" and e["line"] == 2
    )
    assert alias["meta"]["resolution"] == "alias_indexed"
    assert alias["meta"]["config"] == "app/tsconfig.json"
    assert by_id[alias["target"]]["path"] == "app/new/lib.ts"
    calls = {e["line"]: e for e in edges if e["kind"] == "CALLS" and e["path"] == "app/main.ts"}
    assert (by_id[calls[3]["target"]]["path"], by_id[calls[3]["target"]]["line"]) == (
        "app/new/lib.ts",
        2,
    )
    assert calls[3]["status"] == "inferred"
    assert calls[4]["status"] == "unresolved"
