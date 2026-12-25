"""Narrow Java adapter for explicit declarations and literal annotations."""

import re

from .syntax import field, txt


def annotations(node):
    result = {}
    for mods in node.named_children:
        if mods.type != "modifiers":
            continue
        for a in mods.named_children:
            if a.type not in ("annotation", "marker_annotation"):
                continue
            args = field(a, "arguments")
            values = {}
            if args:
                for arg in args.named_children:
                    key = txt(field(arg, "key")) or "value"
                    value = field(arg, "value") or arg
                    values[key] = (
                        txt(value)[1:-1]
                        if value.type == "string_literal"
                        else {"true": True, "false": False}.get(value.type)
                    )
            result[txt(field(a, "name"))] = values
    return result


def java(root, f):
    imports = []
    for n in root.named_children:
        if n.type == "package_declaration":
            f["package"] = txt(n.named_children[0])
        if n.type == "import_declaration":
            module = txt(n)[7:].strip(" ;")
            imports.append(module)
            short = module.split(".")[-1]
            f["imports"].append([module, short, short, n.start_point.row + 1, ""])
    spring = any(m.startswith("org.springframework.") for m in imports)
    jpa = any(m.startswith(("jakarta.persistence.", "javax.persistence.")) for m in imports)
    for cls in root.named_children:
        if cls.type not in ("class_declaration", "interface_declaration"):
            continue
        name = txt(field(cls, "name"))
        mods = annotations(cls)
        line = cls.start_point.row + 1
        f["symbols"].append(
            {
                "q": name,
                "name": name,
                "kind": cls.type.split("_")[0],
                "line": line,
                "end": cls.end_point.row + 1,
                "decorators": mods,
                "exported": "public" in txt(cls.children[0]).split(),
            }
        )
        for part in cls.named_children:
            if part.type in ("superclass", "super_interfaces", "extends_interfaces"):
                for child in part.named_children:
                    for target in child.named_children if child.type == "type_list" else [child]:
                        f["refs"].append(
                            [
                                name,
                                txt(target),
                                "IMPLEMENTS" if part.type == "super_interfaces" else "INHERITS",
                                part.start_point.row + 1,
                            ]
                        )
        if spring and "SpringBootApplication" in mods:
            f["roles"].append("Backend entry")
            f["frameworks"].append("Spring Boot")
        mvc = spring and ("RestController" in mods or "Controller" in mods)
        if mvc:
            f["frameworks"].append("Spring MVC")
            mapping = mods.get("RequestMapping", {})
            f["routers"][name] = {"prefix": mapping.get("path", mapping.get("value", "")), "app": True}
        columns = []
        body = field(cls, "body")
        if not body:
            continue
        for item in body.named_children:
            a = annotations(item)
            line = item.start_point.row + 1
            if item.type == "field_declaration" and jpa and "Entity" in mods and "Transient" not in a:
                opts = a.get("Column", {})
                key = txt(field(field(item, "declarator"), "name"))
                if key:
                    columns.append(
                        {
                            "name": opts.get("name") or key,
                            "type": txt(field(item, "type")),
                            "primary": "Id" in a,
                            "unique": opts.get("unique"),
                            "nullable": opts.get("nullable"),
                            "line": line,
                        }
                    )
            if item.type not in ("method_declaration", "constructor_declaration"):
                continue
            method = txt(field(item, "name"))
            q = name + "." + method
            f["symbols"].append(
                {
                    "q": q,
                    "name": method,
                    "kind": "method",
                    "line": line,
                    "end": item.end_point.row + 1,
                    "decorators": a,
                    "exported": False,
                }
            )
            if mvc:
                for verb in ("Get", "Post", "Put", "Delete", "Patch"):
                    mapping = a.get(verb + "Mapping")
                    if mapping is None:
                        continue
                    url = mapping.get("path", mapping.get("value", ""))
                    f["routes"].append(
                        {
                            "method": verb.upper(),
                            "url": url,
                            "router": name,
                            "handler": q,
                            "framework": "Spring MVC",
                            "parameters": re.findall(r"\{(\w+)\}", url or ""),
                            "response": txt(field(item, "type")),
                            "line": line,
                            "end": item.end_point.row + 1,
                        }
                    )
            stack = [item]
            while stack:
                child = stack.pop()
                if child.type in ("method_invocation", "object_creation_expression"):
                    owner = txt(field(child, "object"))
                    called = txt(field(child, "name") or field(child, "type"))
                    f["refs"].append(
                        [q, (owner + "." if owner else "") + called, "CALLS", child.start_point.row + 1]
                    )
                stack.extend(child.named_children)
        if jpa and "Entity" in mods:
            f["frameworks"].append("JPA")
            f["models"].append(
                {
                    "name": name,
                    "table": mods.get("Table", {}).get("name") or name,
                    "line": cls.start_point.row + 1,
                    "end": cls.end_point.row + 1,
                    "framework": "JPA",
                    "columns": columns,
                }
            )
