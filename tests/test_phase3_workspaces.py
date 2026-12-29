import json

import pytest

from stacklens.workspace import WorkspaceIndex, manifest_evidence


def index(manifests, sources=(), missing_facts=()):
    files = {
        path: {"facts": {"npm_workspace": manifest_evidence(data)}, "status": "indexed"}
        for path, data in manifests.items()
    }
    files.update({path: {"facts": {}, "status": "analyzed"} for path in sources})
    files.update({path: {"facts": {}, "status": "failed"} for path in missing_facts})
    return WorkspaceIndex(files)


def package(name, exports="./src/index.ts", **extra):
    return {"name": name, "version": "1.2.3", "exports": exports, **extra}


def test_workspace_membership_and_literal_exports_are_scoped():
    manifests = {
        "package.json": {"workspaces": ["./packages/*", "apps/app"]},
        "apps/app/package.json": {"name": "app"},
        "packages/lib/package.json": package("@s/lib", {".": "./index.ts", "./api": "./api.mts"}),
        "packages/lib/private/package.json": {"name": "private"},
        "other/lib/package.json": package("@s/lib"),
        "nested/package.json": {"workspaces": ["packages/*"]},
        "nested/packages/lib/package.json": package("@s/lib", "./index.js"),
    }
    files = ["packages/lib/index.ts", "packages/lib/api.mts", "nested/packages/lib/index.js"]
    for items in (manifests.items(), reversed(manifests.items())):
        tree = index(dict(items), files, ["failed/package.json"])
        assert tree.resolve("apps/app/source.ts", "@s/lib") == (files[0], "workspace_export")
        assert tree.resolve("source.ts", "@s/lib/api") == (files[1], "workspace_export")
        assert tree.resolve("nested/source.js", "@s/lib") == (files[2], "workspace_export")
        for outsider in ("other/lib/code.js", "failed/code.js", "packages/lib/private/code.js"):
            assert tree.resolve(outsider, "@s/lib") == (None, "external_or_unresolved")


@pytest.mark.parametrize("patterns", [["packages/**"], ["packages/*", "!packages/unused"], None, {}])
def test_unsupported_workspace_layout_is_not_partially_expanded(patterns):
    tree = index(
        {"package.json": {"workspaces": patterns}, "packages/lib/package.json": package("lib")},
        ["packages/lib/src/index.ts"],
    )
    assert tree.resolve("app.ts", "lib")[0] is None


def test_duplicate_member_names_are_ambiguous_and_bare_builtins_are_not_packages():
    tree = index(
        {
            "package.json": {"workspaces": ["*"]},
            "one/package.json": package("same"),
            "two/package.json": package("same"),
            "three/package.json": package("path"),
        },
        ["one/src/index.ts", "two/src/index.ts", "three/src/index.ts"],
    )
    assert tree.resolve("app.ts", "same") == (None, "ambiguous_workspace")
    assert tree.resolve("app.ts", "path") == (None, "external_or_unresolved")


@pytest.mark.parametrize(
    ("exports", "specifier"),
    [
        ({"import": "./src/index.ts"}, "lib"),
        ({".": {"default": "./src/index.ts"}}, "lib"),
        ({".": "./src/index.ts", "import": "./src/index.ts"}, "lib"),
        ({"./*": "./src/*.ts"}, "lib/index"),
        ({".": "./src/index.ts"}, "lib/src/index.ts"),
        ("./../code.ts", "lib"),
        ("./a/../src/index.ts", "lib"),
        ("./src/node_modules/a.ts", "lib"),
        ("./src/%69ndex.ts", "lib"),
        ("./src/index", "lib"),
        (["./src/index.ts"], "lib"),
        (None, "lib"),
    ],
)
def test_unmodeled_targets_never_fall_through_to_index_or_main(exports, specifier):
    meta = package("lib", exports, main="./src/index.ts")
    tree = index({"package.json": {"workspaces": ["a"]}, "a/package.json": meta}, ["a/src/index.ts"])
    assert tree.resolve("app.ts", specifier) == (None, "unsupported_workspace_export")


def test_target_must_exist_and_have_indexed_text():
    manifests = {"package.json": {"workspaces": ["a"]}, "a/package.json": package("lib")}
    for tree in (index(manifests), index(manifests, missing_facts=["a/src/index.ts"])):
        assert tree.resolve("app.ts", "lib") == (None, "workspace_target_unavailable")


@pytest.mark.parametrize(
    ("spec", "resolves"),
    [
        ("*", True),
        ("workspace:*", True),
        ("1.2.3", True),
        ("workspace:1.2.3", True),
        ("2.0.0", False),
        ("npm:somewhere-else", False),
        ("^1.2.0", False),
    ],
)
def test_explicit_dependency_must_not_contradict_workspace_candidate(spec, resolves):
    manifests = {
        "package.json": {"workspaces": ["a"], "dependencies": {"lib": spec}},
        "a/package.json": package("lib"),
    }
    result = index(manifests, ["a/src/index.ts"]).resolve("app.ts", "lib")
    assert result == (
        ("a/src/index.ts", "workspace_export") if resolves else (None, "unverified_workspace_dependency")
    )


def test_unreadable_member_prevents_a_false_unique_match():
    tree = index(
        {"package.json": {"workspaces": ["packages/*"]}, "packages/one/package.json": package("lib")},
        ["packages/one/src/index.ts"],
        ["packages/two/package.json"],
    )
    assert tree.resolve("app.ts", "lib") == (None, "incomplete_workspace")


def test_root_dependency_redirect_is_not_silently_hoisted_into_a_member():
    tree = index(
        {
            "package.json": {"workspaces": ["packages/*"], "dependencies": {"lib": "npm:another"}},
            "packages/app/package.json": {"name": "app"},
            "packages/lib/package.json": package("lib"),
        },
        ["packages/lib/src/index.ts"],
    )
    assert tree.resolve("packages/app/main.ts", "lib") == (None, "unverified_workspace_dependency")


def test_real_analysis_links_literal_workspace_export_with_import_location(tmp_path, monkeypatch):
    from stacklens import store

    monkeypatch.setenv("STACKLENS_HOME", str(tmp_path / "index"))
    root = tmp_path / "project"
    (root / "packages" / "util" / "src").mkdir(parents=True)
    (root / "package.json").write_text(json.dumps({"workspaces": ["packages/*"]}))
    (root / "packages/util/package.json").write_text(json.dumps(package("@app/util")))
    (root / "packages/util/src/index.ts").write_text("export function fromWorkspace() {}")
    (root / "main.ts").write_text(
        "// Consumer\nimport {fromWorkspace} from '@app/util';\n"
        "export function run(){ fromWorkspace(); }\n"
    )
    rid = store.register(root)["id"]
    store.analyze(rid, store.queue(rid))
    nodes, edges = store.graph(rid)
    by_id = {n["id"]: n for n in nodes}
    imports = [e for e in edges if e["kind"] == "IMPORTS" and e["path"] == "main.ts"]
    assert len(imports) == 1
    assert imports[0]["line"] == 2
    assert by_id[imports[0]["target"]]["path"] == "packages/util/src/index.ts"
    calls = [e for e in edges if e["kind"] == "CALLS" and e["path"] == "main.ts"]
    assert len(calls) == 1 and calls[0]["line"] == 3
    assert by_id[calls[0]["target"]]["name"] == "fromWorkspace"
