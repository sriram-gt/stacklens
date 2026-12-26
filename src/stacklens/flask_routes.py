"""Link literal Flask Blueprint registrations without importing an application."""

from collections import Counter, defaultdict


def join_prefix(parent, child):
    # None means no prefix. An explicitly empty string is still a prefix.
    if child is None:
        return parent
    if parent is None:
        return child
    return parent.rstrip("/") + "/" + child.lstrip("/")


def rule_path(prefix, rule):
    if prefix is None:
        return rule if rule is not None else "?"
    if rule == "":
        return prefix
    return join_prefix(prefix, rule if rule is not None else "?")


class BlueprintMounts:
    def __init__(self, files, bindings):
        self.routers = {
            (path, name): r
            for path, file in files.items()
            for name, r in file["facts"]["routers"].items()
            if r.get("framework") == "Flask"
        }
        self.parents: dict[tuple, list] = defaultdict(list)
        for path, file in files.items():
            declarations = file["facts"].get("blueprint_mounts", [])
            if not declarations:
                continue
            counts = Counter(alias for _, _, alias, _, scope in file["facts"]["imports"] if not scope)
            for parent, child, prefix, known, line in declarations:
                target = self.resolve(path, child, bindings, counts)
                if target is None or self.routers[target]["app"]:
                    continue
                owner = self.resolve(path, parent, bindings, counts)
                self.parents[target].append((owner, prefix, known, path, line))

    def resolve(self, path, expression, bindings, counts):
        parts = expression.split(".")
        for i in range(len(parts), 0, -1):
            head = ".".join(parts[:i])
            if not counts[head]:
                continue
            matches = bindings.get((path, "", head), [])
            if counts[head] != 1 or len(matches) != 1 or (path, head) in self.routers:
                return None
            other, original = matches[0]
            target = other, ".".join(filter(None, [original, *parts[i:]]))
            return target if target in self.routers else None
        return (path, expression) if (path, expression) in self.routers else None

    def prefixes(self, target, visited=frozenset()):
        if target is None or target in visited or len(visited) > 10:
            return [("?", False, [])]
        router = self.routers[target]
        if router["app"]:
            return [(None, True, [])]
        own = router["prefix"] if router["prefix_known"] else "?"
        if target not in self.parents:
            return [(own, False, [])]  # The blueprint may be mounted by a factory at runtime.
        result = []
        for parent, prefix, known, path, line in self.parents[target]:
            if known and prefix is None:
                prefix, known = own, router["prefix_known"]
            for base, ok, proof in self.prefixes(parent, visited | {target}):
                result.append(
                    (join_prefix(base, prefix if known else "?"), ok and known, proof + [[path, line]])
                )
                if len(result) > 64:
                    raise ValueError("Router expansion limit exceeded")
        return result
