"""Deterministic exports. All repository strings are data, never markup."""

import json
import re

import networkx as nx

from . import store as s


def shapes_conflict(templates, shape, url):
    """OpenAPI forbids equivalent paths with different template parameter names."""
    return shape in templates and templates[shape] != url


def openapi(ns):
    paths: dict = {}
    omitted = []
    templates: dict[str, str] = {}
    for n in ns:
        if n["kind"] != "endpoint":
            continue
        m = n["meta"]
        url = m["full"]
        method = m["method"].lower()
        if m["framework"] == "Express":
            url = re.sub(r":(\w+)", r"{\1}", url)
        if m["framework"] == "Flask":
            url = re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", url)
        names = re.findall(r"\{(\w+)\}", url)
        shape = re.sub(r"\{\w+\}", "{}", url)
        remainder = re.sub(r"\{\w+\}", "", url)
        if (
            n["status"] != "confirmed"
            or method not in {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
            or len(names) != len(set(names))
            or any(char in remainder for char in "{}")
            or any(char.isspace() or ord(char) < 32 for char in url)
            or shapes_conflict(templates, shape, url)
            or not url.startswith("/")
            or re.search(r"[()?*<>\\]", url)
            or method in paths.get(url, {})
        ):
            omitted.append(n["name"])
            continue
        templates[shape] = url
        params = [
            dict(name=k, required=True, schema={"type": "string"}, **{"in": "path"}) for k in names
        ]
        paths.setdefault(url, {})[method] = dict(
            parameters=params,
            responses={"default": {"description": "Response not verified"}},
            **{"x-source": f"{n['path']}:{n['line']}", "x-static-incomplete": True},
        )
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Static route inventory",
            "version": "0",
            "description": "Incomplete. Parameter types are placeholders. No live validation.",
        },
        "paths": paths,
        "x-omitted": omitted,
    }


def markdown(repo, ns, es):
    def safe(s):
        return re.sub(r"([^\w\s./])", r"\\\1", " ".join(str(s).split()))

    r = repo["summary"]
    lines = [
        "# " + safe(repo["name"]),
        "",
        f"Snapshot {r['date']} UTC epoch · revision {r['revision'] or 'unavailable'} · analyzer {r['version']}",
        "",
        f"{r['files']} files · {r['nodes']} entities · {r['edges']} links · {r['cycles']} import cycles",
        "",
        "## Technology",
        safe(", ".join(r["languages"]) + " / " + ", ".join(r["frameworks"])),
        "",
        "## Suggested starting points",
    ]
    for n in ns:
        if any("entry" in v.lower() for v in n["meta"].get("roles", [])):
            lines.append("- " + safe(n["path"]))
    for title, kind in [
        ("Architecture and modules", "file"),
        ("Routes", "endpoint"),
        ("Database declarations", "model"),
        ("Dependencies", "dependency"),
    ]:
        lines.extend(["", "## " + title])
        for n in ns:
            if n["kind"] != kind:
                continue
            m = n["meta"]
            detail = ", ".join(m.get("roles", [])) or m.get("language", "")
            if kind == "model":
                detail = (
                    m["table"]
                    + " · "
                    + ", ".join(
                        c["name"] + " " + c["type"] + (" → " + c["foreign"] if c.get("foreign") else "")
                        for c in m["columns"]
                    )
                )
            if kind == "endpoint":
                detail = m["handler"] + " · " + n["status"]
            if kind == "dependency":
                detail = (
                    ("resolved " + m["resolved"]) if "resolved" in m else "declared " + m["declared"]
                )
            lines.append("- " + safe(f"{n['name']} · {detail} ({n['path']}:{n['line']})"))
    lines.extend(
        [
            "",
            "## Limits",
            f"{r['unresolved']} unresolved relationships. Static declarations only. Dispatch, runtime routes and deployed schemas may differ.",
            safe(r["coverage"]),
        ]
    )
    return "\n".join(lines)


FORMATS = {
    "markdown": ("md", "text/markdown"),
    "json": ("json", "application/json"),
    "openapi": ("json", "application/json"),
    "mermaid": ("mmd", "text/plain"),
    "graphml": ("graphml", "application/xml"),
}


def export(rid, fmt):
    repo = s.get(s.repos, rid)
    if not repo["summary"]:
        raise ValueError("No published analysis")
    ns, es = s.graph(rid)
    if fmt == "markdown":
        return markdown(repo, ns, es)
    if fmt == "openapi":
        return json.dumps(openapi(ns), indent=2)
    if fmt == "json":
        return json.dumps({"summary": repo["summary"], "nodes": ns, "edges": es}, indent=2)
    if fmt == "mermaid":
        ids = {n["id"] for n in ns if n["kind"] == "file"}
        lines = ["flowchart LR"]
        for n in ns:
            if n["id"] in ids:
                lines.append(
                    "  n" + n["id"] + '["' + re.sub(r"[^a-zA-Z0-9_./ -]", "_", n["path"]) + '"]'
                )
        lines.extend(
            f"  n{e['source']} -->|imports| n{e['target']}"
            for e in es
            if e["kind"] == "IMPORTS" and e["target"] in ids
        )
        return "\n".join(lines)
    if fmt == "graphml":
        graph: nx.MultiDiGraph = nx.MultiDiGraph()
        for n in ns:
            graph.add_node(n["id"], data=json.dumps(n))
        for e in es:
            graph.add_edge(e["source"], e["target"], data=json.dumps(e))
        return "\n".join(nx.generate_graphml(graph))
    raise ValueError("Unknown format")
