"""Parser adapters return serializable, path-independent facts."""

import ast
from functools import lru_cache

import tree_sitter_java
import tree_sitter_javascript as js
import tree_sitter_python as python
import tree_sitter_typescript as ts
from tree_sitter import Language, Parser

from .ingest import CODE


@lru_cache
def grammar(lang):
    return Language(
        {
            "Java": tree_sitter_java.language,
            "Python": python.language,
            "TypeScript": ts.language_typescript,
            "TSX": ts.language_tsx,
        }.get(lang, js.language)()
    )


def empty():
    return {
        "symbols": [],
        "imports": [],
        "reexports": [],
        "refs": [],
        "warnings": [],
        "routes": [],
        "models": [],
        "mounts": [],
        "blueprint_mounts": [],
        "routers": {},
        "frameworks": [],
        "packages": [],
        "roles": [],
        "aliases": {},
    }


def string(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def expr(node):
    return ast.unparse(node)[:256] if node else ""


class PythonAdapter(ast.NodeVisitor):
    def __init__(self, f):
        self.f = f
        self.scope = ""
        self.classes = set()

    def define(self, n):
        name = n.name
        qualified = (self.scope + "." if self.scope else "") + name
        kind = (
            "class"
            if isinstance(n, ast.ClassDef)
            else "method"
            if self.scope in self.classes
            else "function"
        )
        if kind == "class":
            self.classes.add(qualified)
            for base in n.bases:
                self.f["refs"].append([qualified, expr(base), "INHERITS", base.lineno])
        self.f["symbols"].append(
            {
                "name": name,
                "q": qualified,
                "kind": kind,
                "line": n.lineno,
                "end": n.end_lineno,
                "decorators": [expr(d) for d in n.decorator_list],
                "exported": not self.scope and not name.startswith("_"),
            }
        )
        old = self.scope
        self.scope = qualified
        for child in n.body:
            self.visit(child)
        self.scope = old

    visit_FunctionDef = visit_AsyncFunctionDef = visit_ClassDef = define

    def visit_Import(self, n):
        for a in n.names:
            self.f["imports"].append([a.name, "", a.asname or a.name, n.lineno, self.scope])

    def visit_ImportFrom(self, n):
        for a in n.names:
            self.f["imports"].append(
                ["." * n.level + (n.module or ""), a.name, a.asname or a.name, n.lineno, self.scope]
            )

    def visit_Call(self, n):
        self.f["refs"].append([self.scope, expr(n.func), "CALLS", n.lineno])
        self.generic_visit(n)

    def visit_If(self, n):
        if expr(n.test) == "__name__ == '__main__'":
            self.f["roles"].append("Entry point")
        self.generic_visit(n)


def txt(n):
    return n.text.decode() if n else ""


def field(n, k):
    return n.child_by_field_name(k) if n else None


def literal(n):
    return txt(n)[1:-1] if n and n.type == "string" else None


def javascript(root, f):
    stack = [(root, "")]
    while stack:
        n, scope = stack.pop()
        t = n.type
        line = n.start_point.row + 1
        name = txt(field(n, "name"))
        value = field(n, "value")
        kind = {
            "function_declaration": "function",
            "generator_function_declaration": "function",
            "class_declaration": "class",
            "interface_declaration": "interface",
            "method_definition": "method",
            "type_alias_declaration": "type",
        }.get(t)
        if (
            t == "variable_declarator"
            and value
            and value.type in ("function_expression", "arrow_function")
        ):
            kind = "function"
        if kind and name:
            scope = (scope + "." if scope else "") + name
            parent = n.parent.parent if t == "variable_declarator" else n.parent
            exported = parent.type == "export_statement"
            f["symbols"].append(
                {
                    "q": scope,
                    "name": name,
                    "kind": kind,
                    "line": line,
                    "end": n.end_point.row + 1,
                    "exported": exported,
                    "default": exported and any(c.type == "default" for c in parent.children),
                    "decorators": [txt(c) for c in n.named_children if c.type == "decorator"],
                }
            )
            for c in n.named_children:
                if c.type == "class_heritage":
                    for b in c.named_children:
                        for target in b.named_children if b.type.endswith("_clause") else [b]:
                            f["refs"].append(
                                [
                                    scope,
                                    txt(target),
                                    "IMPLEMENTS" if b.type == "implements_clause" else "INHERITS",
                                    line,
                                ]
                            )
        if t == "export_statement":
            source = field(n, "source")
            module = literal(source)
            for clause in n.named_children:
                if clause.type != "export_clause":
                    continue
                for item in clause.named_children:
                    original = txt(field(item, "name"))
                    alias = txt(field(item, "alias")) or original
                    # Explicit named re-exports only; leave star/dynamic exports uncertain.
                    if original and alias and (module or source is None):
                        f["reexports"].append([module, original, alias, line])
        if t in ("import_statement", "export_statement") and field(n, "source"):
            module = literal(field(n, "source"))
            if module:
                bindings = []
                for clause in n.named_children:
                    if clause.type != "import_clause":
                        continue
                    for item in clause.named_children:
                        if item.type == "identifier":
                            bindings.append(("default", txt(item)))
                        if item.type == "namespace_import":
                            bindings.append(("", txt(item.named_children[-1])))
                        if item.type == "named_imports":
                            for b in item.named_children:
                                if field(b, "name"):
                                    bindings.append(
                                        (
                                            txt(field(b, "name")),
                                            txt(field(b, "alias") or field(b, "name")),
                                        )
                                    )
                for original, alias in bindings or [("", "")]:
                    f["imports"].append([module, original, alias, line, scope])
        if t in ("call_expression", "new_expression"):
            fn = txt(field(n, "function") or field(n, "constructor"))
            args = field(n, "arguments")
            if (
                fn in ("require", "import")
                and args
                and args.named_children
                and (module := literal(args.named_children[0]))
            ):
                alias = txt(field(n.parent, "name")) if n.parent.type == "variable_declarator" else ""
                f["imports"].append([module, "", alias, line, scope])
            elif fn:
                f["refs"].append([scope, fn[:160], "CALLS", line])
        if t in ("jsx_opening_element", "jsx_self_closing_element") and name[:1].isupper():
            f["refs"].append([scope, name, "REFERENCES", line])
        stack.extend((c, scope) for c in reversed(n.named_children))


def parse(file):
    lang = file["language"]
    text = file["text"]
    f = empty()
    tree = module = None
    if lang in CODE:
        tree = Parser(grammar(lang)).parse(text.encode()).root_node
        if tree.has_error:
            f["warnings"].append("Tree-sitter syntax errors. Results may be incomplete.")
        if lang == "Python":
            try:
                module = ast.parse(text)
            except SyntaxError as e:
                f["warnings"].append(f"Python syntax error at line {e.lineno}")
            else:
                PythonAdapter(f).visit(module)
        elif lang == "Java":
            from .java import java

            java(tree, f)
        else:
            javascript(tree, f)
    from .plugins import adapters

    for plugin in adapters:
        plugin(file, f, module, tree)
    return f
