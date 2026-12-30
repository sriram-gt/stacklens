"""Resolve literal npm workspace exports against files in the published graph.

Package metadata is reduced in the isolated parser. Neither this index nor its
caller consults node_modules, package-manager state, the filesystem or the network.
"""

import posixpath
import re
from collections import defaultdict

_NAME = re.compile(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*")
_PART = re.compile(r"[a-zA-Z0-9_@.+-]+")
_VERSION = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
_MAX_ENTRIES = 256
_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mts", ".cts", ".mjs", ".cjs", ".json")

# Bare builtins take precedence over a same-named workspace. node:-only
# modules need no entry, because such specifiers cannot be package names.
_BUILTINS = frozenset(
    [
        "assert",
        "async_hooks",
        "buffer",
        "child_process",
        "cluster",
        "console",
        "constants",
        "crypto",
        "dgram",
        "diagnostics_channel",
        "dns",
        "domain",
        "events",
        "fs",
        "http",
        "http2",
        "https",
        "inspector",
        "module",
        "net",
        "os",
        "path",
        "perf_hooks",
        "process",
        "punycode",
        "querystring",
        "readline",
        "repl",
        "stream",
        "string_decoder",
        "sys",
        "timers",
        "tls",
        "trace_events",
        "tty",
        "url",
        "util",
        "v8",
        "vm",
        "wasi",
        "worker_threads",
        "zlib",
    ]
)
_GROUPS = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies")


def _name(s):
    return isinstance(s, str) and len(s) <= 214 and _NAME.fullmatch(s) is not None


def _path(s):
    return (
        isinstance(s, str)
        and 0 < len(s) <= 512
        and all(
            part not in {".", "..", "node_modules"} and _PART.fullmatch(part) for part in s.split("/")
        )
    )


def _patterns(value):
    if not isinstance(value, list) or len(value) > _MAX_ENTRIES:
        return None
    out = []
    for entry in value:
        if not isinstance(entry, str):
            return None
        entry = entry.removeprefix("./").removesuffix("/")
        if entry != "*" and not _path(entry.removesuffix("/*")):
            # Negation, recursive globs etc. can change the membership of a
            # seemingly supported sibling pattern. Never partially expand them.
            return None
        out.append(entry)
    return out


def _exports(value):
    if isinstance(value, str):
        value = {".": value}
    if not isinstance(value, dict) or len(value) > _MAX_ENTRIES:
        return {}
    if any(not (k == "." or k.startswith("./")) for k in value):
        # A conditional entry point or an invalid mix of conditions and subpaths.
        return {}
    return {
        k: v[2:]
        for k, v in value.items()
        if (k == "." or _path(k[2:]))
        and isinstance(v, str)
        and v.startswith("./")
        and _path(v[2:])
        and v.endswith(_EXTENSIONS)
    }


def manifest_evidence(data):
    """Bounded, JSON-safe facts. Never keep dependency URLs or install scripts."""
    result = {
        "name": data.get("name") if _name(data.get("name")) else None,
        "exports": _exports(data.get("exports")),
    }
    if "workspaces" in data:
        result["workspaces"] = _patterns(data["workspaces"])
    version = data.get("version")
    result["version"] = (
        version
        if isinstance(version, str) and len(version) <= 64 and _VERSION.fullmatch(version)
        else None
    )
    deps: dict[str, str | None] = {}
    result["dependencies"] = deps
    for group in _GROUPS:
        specs = data.get(group, {})
        if not isinstance(specs, dict) or len(specs) > _MAX_ENTRIES:
            result["dependencies"] = None
            break
        for package, spec in specs.items():
            if not _name(package):
                continue
            hint = None
            if isinstance(spec, str):
                if spec in {"*", "workspace:*", "workspace:^", "workspace:~"}:
                    hint = "*"
                elif len(spec) <= 64 and _VERSION.fullmatch(spec.removeprefix("workspace:")):
                    hint = spec.removeprefix("workspace:")
            if package in deps and deps[package] != hint:
                hint = None
            deps[package] = hint
    return result


def _nearest(folder, folders):
    while folder not in folders:
        if not folder:
            return None
        folder = posixpath.dirname(folder)
    return folder


class WorkspaceIndex:
    def __init__(self, files):
        self.files = files
        # Even a failed/unindexed package.json is a package boundary.
        self.packages = {
            posixpath.dirname(path): row["facts"].get("npm_workspace", {})
            for path, row in files.items()
            if posixpath.basename(path) == "package.json"
        }
        declared = {folder for folder, meta in self.packages.items() if "workspaces" in meta}
        self.members: dict[str, dict[str, list[str]]] = {}
        self.owners: dict[str, str] = {}
        self.incomplete: set[str] = set()
        rules = {}
        for root in declared:
            patterns = self.packages[root]["workspaces"]
            if patterns is None:
                continue
            literals = set(patterns)
            parents = {p.rpartition("/")[0] for p in patterns if p.rpartition("/")[2] == "*"}
            rules[root] = (literals, parents)
            self.members[root] = defaultdict(list)
            self.owners[root] = root

        for folder, meta in self.packages.items():
            if not folder:
                continue
            root = _nearest(posixpath.dirname(folder), declared)
            if root not in rules:
                continue
            relative = posixpath.relpath(folder, root or ".")
            exact, parents = rules[root]
            if relative not in exact and posixpath.dirname(relative) not in parents:
                continue
            if folder not in declared:
                self.owners[folder] = root
            name = meta.get("name")
            if name:
                self.members[root][name].append(folder)
            else:
                # A matched but unnamed/unreadable member could shadow a known name.
                self.incomplete.add(root)

    def resolve(self, importer_path, module):
        """Return the indexed file and/or a stable, non-sensitive evidence reason."""
        unknown = (None, "external_or_unresolved")
        parts = module.split("/", 2)
        count = 2 if module.startswith("@") else 1
        name = "/".join(parts[:count])
        if not _name(name) or name in _BUILTINS:
            return unknown
        tail = module[len(name) :]
        if tail and (not tail.startswith("/") or not _path(tail[1:])):
            return unknown
        owner = _nearest(posixpath.dirname(importer_path), self.packages)
        root = self.owners.get(owner)
        if root is None:
            return unknown
        matches = self.members[root].get(name)
        if not matches:
            return unknown
        if root in self.incomplete:
            return None, "incomplete_workspace"
        if len(matches) != 1 or self.packages[root].get("name") == name:
            return None, "ambiguous_workspace"
        folder = matches[0]
        meta = self.packages[folder]
        # A local declaration is not evidence of a particular installed version.
        # Reject both direct and root-level dependency redirects or unmodeled ranges.
        for declaring in (owner, root):
            deps = self.packages[declaring].get("dependencies")
            if deps is None:
                return None, "unverified_workspace_dependency"
            if name in deps:
                hint = deps[name]
                if hint is None or (hint != "*" and hint != meta.get("version")):
                    return None, "unverified_workspace_dependency"
        relative = meta["exports"].get("." + tail)
        if relative is None:
            return None, "unsupported_workspace_export"
        target = posixpath.join(folder, relative)
        row = self.files.get(target)
        if not row or row["status"] not in {"indexed", "analyzed"}:
            return None, "workspace_target_unavailable"
        return target, "workspace_export"
