"""Trusted built-in adapters. No dynamic plugin loading from repositories."""

import ast
import json
import re
import tomllib
from pathlib import PurePosixPath

import yaml

from .syntax import expr, field, literal, string, txt
from .ts_paths import config_facts, unique_keys
from .workspace import manifest_evidence

METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}


def kwargs(call):
    return {k.arg: k.value for k in call.keywords}


def py_orm(n):
    table = None
    columns = []
    indexes: list[str] = []
    relationships = []
    for stmt in n.body:
        if not isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            continue
        value = stmt.value
        key = expr(stmt.targets[0] if isinstance(stmt, ast.Assign) else stmt.target)
        if key == "__tablename__":
            table = string(value)
        if key == "__table_args__" and isinstance(value, ast.Tuple):
            indexes.extend(
                expr(v) for v in value.elts if isinstance(v, ast.Call) and expr(v.func).endswith("Index")
            )
        if not isinstance(value, ast.Call):
            continue
        fn = expr(value.func).split(".")[-1]
        if fn == "relationship":
            relationships.append({"field": key, "target": expr(value.args[0]) if value.args else None})
        if fn not in ("Column", "mapped_column"):
            continue
        opts = {
            k: v.value
            for k, v in kwargs(value).items()
            if isinstance(v, ast.Constant) and isinstance(v.value, bool)
        }
        args = list(value.args)
        if args and string(args[0]):
            key = string(args.pop(0))
        fk = next(
            (
                string(a.args[0])
                for a in args
                if isinstance(a, ast.Call) and expr(a.func).split(".")[-1] == "ForeignKey" and a.args
            ),
            None,
        )
        typ = (
            expr(args[0])
            if args and not expr(args[0]).split("(")[0].endswith("ForeignKey")
            else expr(getattr(stmt, "annotation", None))
        )
        if opts.get("index"):
            indexes.append(key)
        columns.append(
            {
                "name": key,
                "type": typ or "unknown",
                "primary": opts.get("primary_key"),
                "nullable": opts.get("nullable"),
                "unique": opts.get("unique"),
                "foreign": fk,
                "line": stmt.lineno,
            }
        )
    if table:
        return {
            "name": n.name,
            "table": table,
            "line": n.lineno,
            "end": n.end_lineno,
            "columns": columns,
            "relationships": relationships,
            "indexes": indexes,
            "framework": "SQLAlchemy",
        }


def blueprint_prefix(call, *, constructor=False):
    """Return (literal value or None, known). None means inherit, not an empty override."""
    opts = kwargs(call)
    value = opts.get("url_prefix")
    if value is None:
        if (
            constructor
            and len(call.args) >= 6
            and not any(isinstance(x, ast.Starred) for x in call.args[:6])
        ):
            value = call.args[5]  # Blueprint's sixth positional parameter is url_prefix.
        elif None in opts or (constructor and any(isinstance(x, ast.Starred) for x in call.args)):
            return None, False
    if value is None or (isinstance(value, ast.Constant) and value.value is None):
        return None, True
    literal_value = string(value)
    return literal_value, literal_value is not None


def python_web(file, f, tree, root):
    if tree is None:
        return
    imports = {a: (m.split(".")[0], name) for m, name, a, _, scope in f["imports"] if not scope}
    for module, label in [("flask", "Flask"), ("fastapi", "FastAPI"), ("sqlalchemy", "SQLAlchemy")]:
        if any(m == module for m, _ in imports.values()):
            f["frameworks"].append(label)
    for n in tree.body:
        if isinstance(n, ast.ClassDef) and "SQLAlchemy" in f["frameworks"] and (model := py_orm(n)):
            f["models"].append(model)
        if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call):
            call = n.value
            name = expr(call.func)
            alias, _, member = name.partition(".")
            module, original = imports.get(alias, ("", ""))
            # Match a direct imported constructor or a module's immediate constructor only.
            constructor = original if not member else member if not original else ""
            if (module == "fastapi" and constructor in {"FastAPI", "APIRouter"}) or (
                module == "flask" and constructor in {"Flask", "Blueprint"}
            ):
                opts = kwargs(call)
                key = "prefix" if module == "fastapi" else "url_prefix"
                app = constructor in ("FastAPI", "Flask")
                f["routers"][expr(n.targets[0])] = {
                    "prefix": string(opts[key]) if key in opts else "",
                    "app": app,
                    "framework": "FastAPI" if module == "fastapi" else "Flask",
                }
                if constructor == "Blueprint":
                    r = f["routers"][expr(n.targets[0])]
                    r["prefix"], r["prefix_known"] = blueprint_prefix(call, constructor=True)
                if app:
                    f["roles"].append("Backend entry")
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call):
            call = n.value
            parent, _, fn = expr(call.func).rpartition(".")
            if fn == "register_blueprint":
                child = call.args[0] if call.args else kwargs(call).get("blueprint")
                if isinstance(child, (ast.Attribute, ast.Name)):
                    prefix, known = blueprint_prefix(call)
                    f["blueprint_mounts"].append([parent, expr(child), prefix, known, n.lineno])
            elif fn == "include_router" and call.args:
                opts = kwargs(call)
                prefix = string(opts["prefix"]) if "prefix" in opts else ""
                f["mounts"].append([parent, expr(call.args[0]), prefix, n.lineno])
    for n in tree.body:
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in n.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            router, _, fn = expr(dec.func).rpartition(".")
            if fn not in METHODS | {"route", "api_route"} or router not in f["routers"]:
                continue
            opts = kwargs(dec)
            url = string(dec.args[0] if dec.args else opts.get("path") or opts.get("rule"))
            methods = [fn] if fn in METHODS else ["get"]
            if "methods" in opts:
                methods = [string(x) for x in getattr(opts["methods"], "elts", []) if string(x)]
                if not methods:
                    f["warnings"].append(f"Dynamic route methods at line {dec.lineno}")
            params = re.findall(r"(?:\{|<(?:\w+:)?)(\w+)", url or "")
            framework = f["routers"][router]["framework"]
            query = []
            body = []
            if framework == "FastAPI":
                for arg in n.args.args + n.args.kwonlyargs:
                    if arg.arg in params:
                        continue
                    annotation = expr(arg.annotation)
                    if annotation in ("str", "int", "float", "bool"):
                        query.append(arg.arg)
                    elif annotation:
                        body.append(annotation)
            for method in methods:
                if method.lower() in METHODS:
                    f["routes"].append(
                        {
                            "router": router,
                            "framework": framework,
                            "method": method.upper(),
                            "line": dec.lineno,
                            "end": n.end_lineno,
                            "url": url,
                            "handler": n.name,
                            "parameters": params,
                            "queryCandidates": query,
                            "schemaCandidates": body,
                            "response": expr(opts.get("response_model") or n.returns),
                            "dependencies": expr(opts.get("dependencies")),
                        }
                    )


def web(file, f, tree, root):
    if not root or tree is not None or file["language"] == "Java":
        return
    packages = {m: a for m, _, a, _, _ in f["imports"]}
    if "react" in packages or "react-dom/client" in packages:
        f["frameworks"].append("React")
        f["roles"].append("Frontend entry" if "react-dom/client" in packages else "Frontend")
    if "express" not in packages:
        return
    f["frameworks"].append("Express")
    express = packages["express"]
    stack = [root]
    while stack:
        n = stack.pop()
        stack.extend(reversed(n.named_children))
        if n.type != "call_expression":
            continue
        fn = txt(field(n, "function"))
        line = n.start_point.row + 1
        if fn in (express, express + ".Router") and n.parent.type == "variable_declarator":
            app = fn == express
            f["routers"][txt(field(n.parent, "name"))] = {"prefix": "", "app": app}
            if app:
                f["roles"].append("Backend entry")
        router, _, method = fn.rpartition(".")
        args = field(n, "arguments")
        if not args or router not in f["routers"]:
            continue
        values = args.named_children
        if method == "use" and len(values) >= 2:
            f["mounts"].append([router, txt(values[-1]), literal(values[0]), line])
        if method not in METHODS or len(values) < 2:
            continue
        url = literal(values[0])
        handler = values[-1]
        name = txt(handler)[:100]
        if handler.type in ("function_expression", "arrow_function"):
            name = "inline@" + str(handler.start_point.row + 1)
            f["symbols"].append(
                {
                    "name": name,
                    "q": name,
                    "kind": "function",
                    "line": handler.start_point.row + 1,
                    "end": handler.end_point.row + 1,
                    "exported": False,
                }
            )
        f["routes"].append(
            {
                "router": router,
                "framework": "Express",
                "method": method.upper(),
                "line": line,
                "end": n.end_point.row + 1,
                "url": url,
                "handler": name,
                "parameters": re.findall(r":(\w+)", url or ""),
                "middleware": [txt(v)[:80] for v in values[1:-1]],
            }
        )


def prisma(file, f, *_):
    if file["language"] != "Prisma":
        return
    f["frameworks"].append("Prisma")
    model: dict | None = None
    for i, row in enumerate(file["text"].splitlines(), 1):
        line = row.split("//")[0].strip()
        if not line:
            continue
        if match := re.fullmatch(r"model\s+(\w+)\s*\{", line):
            name = match[1]
            model = {
                "name": name,
                "table": name,
                "columns": [],
                "indexes": [],
                "relationships": [],
                "line": i,
                "framework": "Prisma",
            }
        elif model and line == "}":
            model["end"] = i
            for rel in model["relationships"]:
                for col in model["columns"]:
                    if col["name"] == rel["field"]:
                        col["foreign"] = rel["target"]
            f["models"].append(model)
            model = None
        elif model and line.startswith("@@"):
            if mapping := re.search(r'@@map\("([^"]+)"\)', line):
                model["table"] = mapping[1]
            else:
                model["indexes"].append(line)
        elif model and len(line.split()) >= 2:
            key, typ = line.split()[:2]
            if "@relation" in line:
                fields = re.search(r"fields:\s*\[(\w+)\]", line)
                refs = re.search(r"references:\s*\[(\w+)\]", line)
                if fields and refs:
                    model["relationships"].append(
                        {"field": fields[1], "target": typ.rstrip("?") + "." + refs[1]}
                    )
                else:
                    f["warnings"].append(f"Unresolved Prisma relation at {i}")
            elif not typ.endswith("[]"):
                model["columns"].append(
                    {
                        "name": key,
                        "type": typ,
                        "primary": "@id" in line,
                        "nullable": typ.endswith("?"),
                        "unique": "@unique" in line,
                        "line": i,
                    }
                )
    if model:
        f["warnings"].append("Unterminated Prisma model")


def manifests(file, f, *_):
    path = PurePosixPath(file["path"])
    text = file["text"]
    name = path.name
    if name == "tsconfig.json":
        f["tsconfig"] = config_facts(text)
        if f["tsconfig"].get("error"):
            f["warnings"].append(
                "TypeScript config is invalid or unsupported for source-path resolution."
            )
    if name in ("package.json", "package-lock.json"):
        data = (
            json.loads(text, object_pairs_hook=unique_keys)
            if name == "package.json"
            else json.loads(text)
        )
        if name == "package.json":
            f["npm_workspace"] = manifest_evidence(data)
            f["roles"].append("Workspace" if "workspaces" in data else "Package")
            for group in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                for package, version in data.get(group, {}).items():
                    f["packages"].append(
                        {
                            "name": package,
                            "declared": version
                            if re.fullmatch(r"[\d.\s^~*|<>=x+-]+", version)
                            else "non-semver",
                            "group": group,
                        }
                    )
        elif name == "package-lock.json":
            for key, pkg in data.get("packages", {}).items():
                if "node_modules/" in key and "version" in pkg:
                    f["packages"].append(
                        {"name": key.split("node_modules/")[-1], "resolved": pkg["version"]}
                    )
    if name in ("requirements.txt", "pyproject.toml"):
        f["roles"].append("Package")
        requirements = (
            text.splitlines()
            if name == "requirements.txt"
            else tomllib.loads(text).get("project", {}).get("dependencies", [])
        )
        for r in requirements:
            if m := re.match(r"^([\w.-]+)(?:\[[^\]]+\])?\s*([=!~<>\d.,* ]*)", r.strip()):
                f["packages"].append({"name": m[1], "declared": m[2] or "unspecified"})
    if name.startswith("Dockerfile") or name in (
        "compose.yml",
        "compose.yaml",
        "docker-compose.yml",
        "docker-compose.yaml",
    ):
        f["roles"].append("Deployment")
    if name in ("compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml"):
        try:
            config = yaml.compose(text, Loader=yaml.SafeLoader)
        except yaml.YAMLError:
            f["warnings"].append("Malformed Compose YAML")
            return
        if isinstance(config, yaml.MappingNode):
            for key, services in config.value:
                if (
                    isinstance(key, yaml.ScalarNode)
                    and key.value == "services"
                    and isinstance(services, yaml.MappingNode)
                ):
                    for service, _ in services.value:
                        if isinstance(service, yaml.ScalarNode):
                            f["symbols"].append(
                                {
                                    "name": service.value,
                                    "q": service.value,
                                    "line": service.start_mark.line + 1,
                                    "kind": "service",
                                    "exported": False,
                                }
                            )
    if "tests" in path.parts or name.startswith("test_"):
        f["roles"].append("Test candidate")
    if path.stem in ("service", "services"):
        f["roles"].append("Service candidate")


def classify(file, f, *_):
    if f["models"]:
        f["roles"].append("Database")
    if f["routes"]:
        f["roles"].append("Routing")


adapters = [manifests, python_web, web, prisma, classify]
