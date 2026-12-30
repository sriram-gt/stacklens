"""Fetch pinned source slices explicitly, or verify their static analysis offline."""

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.request import urlopen

PINS = {
    "flask": ["pallets/flask", "7fff56f5172c48b6f3aedf17ee14ef5c2533dfd1"],
    "rtk": ["reduxjs/redux-toolkit", "69820b1eeba213891b8b32c113358c8b748801c6"],
    "lab": ["jupyterlab/jupyterlab", "71239d1fc061ed720ab4fe9ef800e45cbba8991e"],
}
DIGESTS = {
    ("flask", "LICENSE.txt"): "489a8e1108509ed98a37bb983e11e0f7e1d31f0bd8f99a79c8448e7ff37d07ea",
    (
        "flask",
        "examples/tutorial/flaskr/__init__.py",
    ): "ecfe54451a0cb1cfb8aac26d0f65bdfc4b1fc5ccd7148f4ad38829a8ba26f03a",
    (
        "flask",
        "examples/tutorial/flaskr/auth.py",
    ): "a5ed5eaa05c6f6ee3e5bdb07b9e657a6e9320a115a68fd74b1cb4ac646680167",
    (
        "flask",
        "examples/tutorial/flaskr/db.py",
    ): "700f9d0a455bf79c9bf6de4f2784f13b96256faea19c15ddee71fb7957e14c31",
    ("rtk", "LICENSE"): "49784961ec6c4941437b7a2c54d8977d0528076a9e7c73dd40f7d0942b8f106d",
    ("rtk", "package.json"): "1e32234e272736e282c163d6fa3873d318854bae5c68bcb4b4cef5fcfab2caa9",
    (
        "rtk",
        "packages/toolkit/package.json",
    ): "1af3b2e030ddd4badf44b12b7a4fca4a42bdf7bf10bb2c9754dc11aadc8d13b6",
    (
        "rtk",
        "packages/toolkit/src/configureStore.ts",
    ): "bda72c64169013823119b6fe461448ade6370345e75443c4842a853b310b0218",
    (
        "rtk",
        "packages/toolkit/src/getDefaultEnhancers.ts",
    ): "c09c79d4e20dfb6f8b4262598a7e93ce5757faabb36621269ce28bd1413a58a3",
    ("lab", "LICENSE"): "009450f0063a001b5d498e1b52b641045da0ff031919b0f910c1484d233441ed",
    ("lab", "package.json"): "16414ab01dd41721b76f9f7a009fc4aae9c32ad227e1578748fc6d567adf6b50",
    (
        "lab",
        "jupyterlab/coreconfig.py",
    ): "fca0499c1f1c9102f80e15b0ebeddd3a04c5294d2031f45ee5281ec537d6c44c",
    (
        "lab",
        "packages/coreutils/package.json",
    ): "e7541313013c6abcb0f9c34df64bbc6d57be7f568475c0d937104849ccf872bf",
    (
        "lab",
        "packages/coreutils/src/pageconfig.ts",
    ): "02473d1d1374119fb7288d810d081f0be812a837c2d093f82bbb536d21c16a24",
    (
        "lab",
        "packages/coreutils/src/index.ts",
    ): "312a74aec17847763c6a40a76df76b54d06b51e9dd638fb75909803e1870b910",
    (
        "lab",
        "packages/coreutils/src/activitymonitor.ts",
    ): "f716824f90a2b964e6cd2a590e5b7654d1fd9b36b6cd9d5820c10862802bf924",
}

# Coordinates in immutable upstream files (1-based, not StackLens IDs).
NODES = {
    "flask": [
        ("examples/tutorial/flaskr/__init__.py", 6, "function", "create_app"),
        ("examples/tutorial/flaskr/db.py", 9, "function", "get_db"),
    ],
    "rtk": [("packages/toolkit/src/configureStore.ts", 121, "function", "configureStore")],
    "lab": [
        ("jupyterlab/coreconfig.py", 42, "class", "CoreConfig"),
        ("packages/coreutils/src/activitymonitor.ts", 10, "class", "ActivityMonitor"),
    ],
}
# An import must reach the actual file, not just match an import string.
IMPORTS = {
    "flask": [("examples/tutorial/flaskr/auth.py", 14, "examples/tutorial/flaskr/db.py")],
    "rtk": [
        ("packages/toolkit/src/configureStore.ts", 33, "packages/toolkit/src/getDefaultEnhancers.ts")
    ],
    "lab": [("packages/coreutils/src/index.ts", 8, "packages/coreutils/src/activitymonitor.ts")],
}
MAX_BYTES = 512 * 1024


def checked(stream, key):
    data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or hashlib.sha256(data).hexdigest() != DIGESTS[key]:
        raise ValueError(f"Unexpected bytes for {key[0]}/{key[1]}; check the pinned revision.")
    return data


def download(destination):
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new destination; existing files are never replaced.")
    # Publish only after every file, including all three licenses, verifies.
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        staging = Path(temporary) / "slices"
        for key in DIGESTS:
            project, name = key
            owner_repo, revision = PINS[project]
            url = f"https://raw.githubusercontent.com/{owner_repo}/{revision}/{name}"
            with urlopen(url, timeout=30) as response:
                data = checked(response, key)
            path = staging / project / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        staging.rename(destination)


def inspect(project, target):
    from stacklens import store

    rid = store.register(target)["id"]
    summary = store.analyze(rid, store.queue(rid))
    nodes, edges = store.graph(rid)
    index = {node["id"]: node for node in nodes}
    confirmed = {
        (n["path"], n["line"], n["kind"], n["name"]) for n in nodes if n["status"] == "confirmed"
    }
    linked = {
        (e["path"], e["line"], index[e["target"]]["path"])
        for e in edges
        if e["kind"] == "IMPORTS" and e["status"] == "confirmed" and index[e["target"]]["kind"] == "file"
    }
    missing = sorted(set(NODES[project]) - confirmed) + sorted(set(IMPORTS[project]) - linked)
    if missing:
        raise ValueError(f"{project}: expected source anchors missing: {missing}")
    if project == "lab":
        # interfaces.ts is intentionally not in this slice. Do not invent a link.
        source = ("packages/coreutils/src/index.ts", 9)
        at_line = [e for e in edges if e["kind"] == "IMPORTS" and (e["path"], e["line"]) == source]
        if not at_line or any(
            e["status"] != "unresolved" or index[e["target"]]["kind"] != "unresolved" for e in at_line
        ):
            raise ValueError(f"{project}: omitted ./interfaces must remain unresolved")
    # Compare stable graph records in the same registration. Preserve analyzer
    # IDs, evidence locations and statuses, but ignore database iteration order.
    store.analyze(rid, store.queue(rid), incremental=True)
    second_nodes, second_edges = store.graph(rid)
    if index != {n["id"]: n for n in second_nodes} or {e["id"]: e for e in edges} != {
        e["id"]: e for e in second_edges
    }:
        raise ValueError(f"{project}: unchanged incremental analysis differs from cold analysis")
    return {k: summary[k] for k in ("files", "nodes", "edges")}


def verify(cache):
    from unittest.mock import patch

    from stacklens import VERSION, store

    results = {}
    with tempfile.TemporaryDirectory() as temporary:
        base = Path(temporary)
        # Project only the hash-checked bytes. Unrelated files, hooks, dependencies
        # or configuration in the caller's cache cannot affect the analysis.
        for key in DIGESTS:
            project, name = key
            path = cache / project / name
            if path.resolve() != cache.resolve() / project / name or not path.is_file():
                raise ValueError(f"Missing or indirect input: {project}/{name}")
            with path.open("rb") as src:
                data = checked(src, key)
            dest = base / "inputs" / project / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        with patch.dict(os.environ, STACKLENS_HOME=str(base / "index")):
            try:
                for project in PINS:
                    results[project] = inspect(project, base / "inputs" / project)
            finally:
                store.db().dispose()
    print(json.dumps({"analyzer_version": VERSION, "pinned_source_slices": results}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--download", type=Path, metavar="NEW_DIR", help="fetch only the allowlisted GitHub files"
    )
    group.add_argument(
        "--verify", type=Path, metavar="DIR", help="check hashes and static evidence without network"
    )
    args = parser.parse_args()
    try:
        if args.download is not None:
            download(args.download)
            print(f"Downloaded and verified {len(DIGESTS)} files.")
        else:
            verify(args.verify)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Corpus verification: {exc}\n")


if __name__ == "__main__":
    main()
