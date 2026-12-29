"""Link syntax facts against the complete path and declaration indexes."""

import hashlib
import posixpath as posix
from collections import Counter, defaultdict

import networkx as nx

from . import VERSION
from .flask_routes import BlueprintMounts, rule_path
from .ts_paths import SourcePaths
from .workspace import WorkspaceIndex


def uid(*parts):
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:24]


def python_path(files, path, module):
    levels = len(module) - len(module.lstrip("."))
    base = posix.dirname(path) if levels else ""
    base = posix.join(base, "../" * (levels - 1), module[levels:].replace(".", "/"))
    return next(
        (
            posix.normpath(base + suffix)
            for suffix in (".py", "/__init__.py", ".pyi")
            if posix.normpath(base + suffix) in files
        ),
        None,
    )


class Graph:
    def __init__(self, rid):
        self.rid = rid
        self.nodes = {}
        self.edges = {}
        self.occurrences: Counter[str] = Counter()

    def record(self, path, line, end, kind, name, status, key, meta):
        return {
            "id": key,
            "repo": self.rid,
            "path": path,
            "line": line,
            "end": end,
            "kind": kind,
            "name": name,
            "status": status,
            "version": VERSION,
            "analyzer": "stacklens.static",
            "meta": meta,
        }

    def node(self, path, kind, name, line=1, end=None, status="confirmed", **meta):
        base = uid(self.rid, path, kind, meta.get("q", name))
        self.occurrences[base] += 1
        key = uid(base, self.occurrences[base])
        self.nodes[key] = self.record(path, line, end or line, kind, name, status, key, meta)
        if len(self.nodes) > 60000:
            raise ValueError("Graph node limit exceeded")
        return key

    def edge(self, a, b, kind, path, line=1, status="confirmed", **meta):
        base = uid(a, b, kind)
        self.occurrences[base] += 1
        key = uid(base, self.occurrences[base])
        self.edges[key] = dict(
            self.record(path, line, line, kind, kind, status, key, meta), source=a, target=b
        )
        if len(self.edges) > 120000:
            raise ValueError("Graph edge limit exceeded")


def build(rid, files, tick):
    g = Graph(rid)
    ids = {}
    symbols = defaultdict(list)
    source_paths = SourcePaths(files, WorkspaceIndex(files))
    models = defaultdict(list)
    for path, file in files.items():
        f = file["facts"]
        ids[path] = g.node(
            path,
            "file",
            posix.basename(path),
            end=file["text"].count("\n") + 1,
            language=file["language"],
            roles=f["roles"],
            frameworks=f["frameworks"],
            coverage=file["status"],
        )
        for s in f["symbols"]:
            key = g.node(path, **s)
            symbols[path, s["q"]].append(key)
            g.edge(ids[path], key, "DEFINES", path, s["line"])
            if s["exported"]:
                g.edge(
                    ids[path],
                    key,
                    "EXPORTS",
                    path,
                    s["line"],
                    "inferred" if file["language"] == "Python" else "confirmed",
                )
            if s.get("default"):
                symbols[path, "default"].append(key)
        for model in f["models"]:
            key = g.node(path, "model", **model)
            models[model["table"]].append(key)
            if model["name"] != model["table"]:
                models[model["name"]].append(key)
            g.edge(ids[path], key, "DEFINES", path, model["line"])
            for a in symbols[path, model["name"]]:
                g.edge(a, key, "MAPS_TO_TABLE", path, model["line"])
        for pkg in f["packages"]:
            key = g.node(path, "dependency", **pkg)
            g.edge(ids[path], key, "DEPENDS_ON", path, pkg.get("line", 1))
    packages = defaultdict(list)
    for path, file in files.items():
        if file["language"] == "Java":
            packages[file["facts"].get("package", "") + "." + posix.basename(path)[:-5]].append(path)
    bindings: dict[tuple, list] = defaultdict(list)
    unknown = {}

    def missing(path, name, line):
        if (path, name) not in unknown:
            unknown[path, name] = g.node(path, "unresolved", name, line, status="unresolved")
        return unknown[path, name]

    def unique(keys):
        return keys[0] if len(keys) == 1 else None

    exports: dict[tuple, list] = defaultdict(list)
    explicit_exports: set[tuple] = set()

    def exported(path, name, visited):
        key = (path, name)
        if key in visited or len(visited) >= 32:
            return None
        targets = symbols.get((path, name), [])
        if (
            path
            and files[path]["language"] in {"JavaScript", "JSX", "TypeScript", "TSX"}
            and key not in explicit_exports
        ):
            # A declaration in the indexed module is not necessarily exported.
            # Named default declarations aren't named exports by themselves.
            targets = [
                t
                for t in targets
                if g.nodes[t]["meta"].get("exported")
                and (name == "default" or not g.nodes[t]["meta"].get("default"))
            ]
        aliases = exports.get(key, [])
        if (targets and aliases) or len(aliases) > 1:
            return None
        if targets:
            return unique(targets)
        if not aliases:
            return None
        other, original, _ = aliases[0]
        visited = visited | {key}
        if other is None:
            return lookup(path, "", original, visited)
        if not other:
            return None
        return exported(other, original, visited)

    def lookup(path, scope, name, visited=frozenset()):
        while True:
            local = (scope + "." if scope else "") + name
            if symbols[path, local]:
                return unique(symbols[path, local])
            # An unaliased Python `import pkg.submodule` binds a dotted prefix.
            # Try the longest explicit binding first, never guessing past ambiguity.
            parts = name.split(".")
            for i in range(len(parts), 0, -1):
                head, tail = ".".join(parts[:i]), ".".join(parts[i:])
                imports = bindings.get((path, scope, head), [])
                if imports:
                    if len(imports) != 1:
                        return None
                    other, original = imports[0]
                    return exported(other, ".".join(filter(None, [original, tail])), visited)
            if not scope:
                return None
            scope = scope.rpartition(".")[0]

    for path, file in files.items():
        py = file["language"] == "Python"
        for module, original, alias, line, scope in file["facts"]["imports"]:
            evidence = {}
            if file["language"] == "Java":
                other = unique(packages.get(module, []))
            elif py:
                other = python_path(files, path, module)
                if original:
                    sub = python_path(
                        files, path, module + ("" if module.endswith(".") else ".") + original
                    )
                    if sub:
                        other, original = sub, ""
            else:
                other, reason, config = source_paths.resolve(path, module)
                evidence["resolution"] = reason
                if config is not None:
                    evidence["config"] = config
            if other:
                bindings[path, scope, alias].append((other, original))
                target = ids[other]
            else:
                target = missing(path, module, line)
                if alias and not py and file["language"] != "Java":
                    # An unresolved binding still shadows outer or duplicate bindings.
                    bindings[path, scope, alias].append(("", original))
            g.edge(
                ids[path],
                target,
                "IMPORTS",
                path,
                line,
                "confirmed" if other else "unresolved",
                binding=alias,
                module=module,
                **evidence,
            )
    # Build the export index before resolving references so multi-hop barrels work
    # independently of traversal order. An unresolved module stays unresolved.
    for path, file in files.items():
        for module, original, alias, line in file["facts"].get("reexports", []):
            other = source_paths.resolve(path, module)[0] if module else None
            if module and other is None:
                # Preserve the alias as unresolved; never fall back to an unrelated declaration.
                exports[path, alias].append(("", original, line))
                continue
            # "export { foo }" where foo is already declared needs no alias.
            if module is None and original == alias and symbols[path, original]:
                explicit_exports.add((path, alias))
                for target in symbols[path, original]:
                    g.edge(ids[path], target, "EXPORTS", path, line)
                continue
            exports[path, alias].append((other, original, line))
    for (path, alias), entries in list(exports.items()):
        target = exported(path, alias, frozenset())
        if target:
            g.edge(ids[path], target, "EXPORTS", path, entries[0][2], "inferred", binding=alias)

    blueprint_mounts = BlueprintMounts(files, bindings)
    mounts = defaultdict(list)
    for path, file in files.items():
        for parent, child, prefix, line in file["facts"]["mounts"]:
            head, _, tail = child.partition(".")
            binding = unique(bindings[path, "", head])
            other, router = (binding[0], tail or binding[1]) if binding else (path, child)
            mounts[other, router].append((path, parent, prefix, line))

    def prefixes(path, router, visited):
        if (path, router) in visited or len(visited) > 10:
            return [("", False, [])]
        r = files[path]["facts"]["routers"].get(router, {})
        own = r.get("prefix")
        parents = mounts[path, router]
        if not parents:
            return [(own or "", own is not None and r.get("app", False), [])]
        result = []
        for p, par, prefix, line in parents:
            for start, ok, proof in prefixes(p, par, visited | {(path, router)}):
                result.append(
                    (
                        start + (prefix or "") + (own or ""),
                        ok and prefix is not None and own is not None,
                        proof + [[p, line]],
                    )
                )
                if len(result) > 64:
                    raise ValueError("Router expansion limit exceeded")
        return result

    for i, (path, file) in enumerate(files.items()):
        tick("resolving", i, len(files))
        f = file["facts"]
        for scope, name, kind, line in f["refs"]:
            source = unique(symbols[path, scope]) or ids[path]
            target = lookup(path, scope, name)
            g.edge(
                source,
                target or missing(path, name, line),
                kind,
                path,
                line,
                "inferred" if target else "unresolved",
            )
        for route in f["routes"]:
            flask = route["framework"] == "Flask"
            locations = (
                blueprint_mounts.prefixes((path, route["router"]))
                if flask
                else prefixes(path, route["router"], set())
            )
            for prefix, ok, proof in locations:
                if flask:
                    full = rule_path(prefix, route["url"])
                    ok = ok and full.startswith("/")
                else:
                    full = prefix + (route["url"] or "?")
                status = "confirmed" if ok and route["url"] is not None else "unresolved"
                key = g.node(
                    path,
                    "endpoint",
                    route["method"] + " " + full,
                    status=status,
                    full=full,
                    mounts=proof,
                    **route,
                )
                g.edge(ids[path], key, "DEFINES", path, route["line"])
                handler = lookup(path, "", route["handler"])
                g.edge(
                    key,
                    handler or missing(path, route["handler"], route["line"]),
                    "ROUTES_TO",
                    path,
                    route["line"],
                    "confirmed" if handler else "unresolved",
                )
        for model in f["models"]:
            a = unique(models[model["table"]])
            if not a:
                continue
            for col in model["columns"]:
                if col.get("foreign"):
                    target = unique(models[col["foreign"].split(".")[0]])
                    g.edge(
                        a,
                        target or missing(path, col["foreign"], col["line"]),
                        "HAS_FOREIGN_KEY",
                        path,
                        col["line"],
                        "confirmed" if target else "unresolved",
                        column=col["name"],
                    )
    return g


def dependencies(nodes, edges):
    graph: nx.DiGraph = nx.DiGraph()
    graph.add_nodes_from(n["id"] for n in nodes if n["kind"] == "file")
    graph.add_edges_from(
        (e["source"], e["target"])
        for e in edges
        if e["kind"] == "IMPORTS" and e["status"] != "unresolved"
    )
    cycles = [
        sorted(c)
        for c in nx.strongly_connected_components(graph)
        if len(c) > 1 or any(graph.has_edge(k, k) for k in c)
    ]
    counts = [{"id": k, "incoming": graph.in_degree(k), "outgoing": graph.out_degree(k)} for k in graph]
    return {"cycles": cycles, "counts": sorted(counts, key=lambda x: -x["incoming"])}
