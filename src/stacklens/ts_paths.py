"""Conservative source-path evidence for JavaScript and TypeScript imports.

Configuration is decoded by the parser worker. Resolution only touches published
file facts and repository-relative paths; it never opens or executes a target.
"""

import json
import posixpath as posix
import re
from typing import TypeGuard

# Keep lookup work per imported specifier bounded independently of the byte cap.
MAX_PATTERNS = 128
MAX_LITERAL = 512
SUFFIXES = (
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mts",
    ".cts",
    ".mjs",
    ".cjs",
    ".json",
    "/index.ts",
    "/index.tsx",
    "/index.js",
    "/index.jsx",
)


def _jsonc(text):
    """Strip comments and trailing commas outside strings; preserve JSON escapes."""
    chars = list(text)
    i = 0
    previous = -1
    comma_after_value = False
    while i < len(chars):
        char = chars[i]
        if char == '"':
            i += 1
            while i < len(chars) and chars[i] != '"':
                i += 2 if chars[i] == "\\" else 1
            previous = i
        elif char == "/" and i + 1 < len(chars) and chars[i + 1] in ("/", "*"):
            if chars[i + 1] == "/":
                end = i + 2
                while end < len(chars) and chars[end] not in "\r\n":
                    end += 1
            else:
                end = text.find("*/", i + 2)
                if end == -1:
                    raise ValueError("unclosed comment")
                end += 2
            chars[i:end] = " " * (end - i)
            i = end
            continue
        elif not char.isspace():
            if char == ",":
                comma_after_value = previous >= 0 and chars[previous] not in "[{,:"
            if char in ("]", "}") and previous >= 0 and chars[previous] == "," and comma_after_value:
                chars[previous] = " "
            previous = i
        i += 1
    return json.loads("".join(chars), object_pairs_hook=unique_keys)


def unique_keys(pairs):
    """Do not turn contradictory manifest fields into confirmed evidence."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate config property")
        result[key] = value
    return result


def _literal(value: object) -> TypeGuard[str]:
    return (
        isinstance(value, str)
        and 0 < len(value) <= MAX_LITERAL
        and not any(ord(c) < 32 for c in value)
        and not value.startswith(("/", "~"))
        and not re.search(r"[\\:$?#]", value)
    )


def config_facts(text):
    """Keep only bounded inputs to path resolution, or a fixed uncertainty code."""
    try:
        data = _jsonc(text)
    except (ValueError, RecursionError):
        return {"error": "invalid_tsconfig"}
    if not isinstance(data, dict):
        return {"error": "invalid_tsconfig"}
    opts = data.get("compilerOptions", {})
    if not isinstance(opts, dict):
        return {"error": "invalid_tsconfig"}
    # Following extends/references or consulting module-resolution plugins would
    # require different project ownership/rules. Never inherit an outer alias
    # past an unmodeled (or empty) nearer config.
    if "extends" in data or "references" in data or "moduleSuffixes" in opts or "rootDirs" in opts:
        return {"error": "unsupported_tsconfig"}
    base = opts.get("baseUrl")
    if "baseUrl" in opts and (not _literal(base) or "*" in base):
        return {"error": "unsupported_tsconfig"}
    paths = opts.get("paths", {})
    if not isinstance(paths, dict) or len(paths) > MAX_PATTERNS:
        return {"error": "unsupported_tsconfig"}
    rules = {}
    for key, values in paths.items():
        if not _literal(key) or key.count("*") > 1:
            return {"error": "unsupported_tsconfig"}
        # Keep an unsupported mapping as a barrier: never substitute a shorter
        # wildcard or workspace package for a matching multi-target rule.
        target = values[0] if isinstance(values, list) and len(values) == 1 else None
        rules[key] = target if _literal(target) and target.count("*") <= key.count("*") else None
    return {"base": base, "paths": rules}


def _candidate(files, base):
    base = posix.normpath(base)
    if base == ".." or base.startswith(("../", "/")):
        return None, "outside_index"
    if base in files:
        return (
            (base, "indexed")
            if files[base]["status"] in ("analyzed", "indexed")
            else (None, "unavailable")
        )
    matches = [name for suffix in SUFFIXES if (name := posix.normpath(base + suffix)) in files]
    if len(matches) > 1:
        # Extension/resolution mode and runtime loader precedence are not modeled.
        return None, "ambiguous"
    if matches and files[matches[0]]["status"] in ("analyzed", "indexed"):
        return matches[0], "indexed"
    return None, "unavailable" if matches else "missing"


def _mapping(rules, specifier):
    if specifier in rules and "*" not in specifier:
        return (rules[specifier], ""), None
    best_len = -1
    best = None
    tied = False
    for pattern, target in rules.items():
        prefix, star, suffix = pattern.partition("*")
        if not star or not specifier.startswith(prefix) or not specifier.endswith(suffix):
            continue
        end = len(specifier) - len(suffix)
        if end < len(prefix):
            continue
        if len(prefix) > best_len:
            best_len = len(prefix)
            best = (target, specifier[len(prefix) : end])
            tied = False
        elif len(prefix) == best_len:
            tied = True
    return best, "ambiguous_alias_pattern" if tied else None


class SourcePaths:
    def __init__(self, files, workspaces):
        self.files = files
        self.workspaces = workspaces
        self.configs = {
            posix.dirname(path): (path, row["facts"].get("tsconfig", {"error": "invalid_tsconfig"}))
            for path, row in files.items()
            if posix.basename(path) == "tsconfig.json"
        }

    def resolve(self, importer, module):
        """Return (indexed target, evidence code, optional config path)."""
        folder = posix.dirname(importer)
        if not _literal(module) or "*" in module:
            return None, "unsupported_specifier", None
        if module in (".", "..") or module.startswith(("./", "../")):
            target, code = _candidate(self.files, posix.join(folder, module))
            return target, "relative_" + code, None
        while folder not in self.configs and folder:
            folder = posix.dirname(folder)
        if folder in self.configs:
            path, config = self.configs[folder]
            if "error" in config:
                return None, config["error"], path
            match, error = _mapping(config["paths"], module)
            if error:
                return None, error, path
            base = posix.join(folder, config["base"] or ".")
            if match is not None:
                target, captured = match
                if target is None:
                    return None, "unsupported_alias_target", path
                candidate, code = _candidate(self.files, posix.join(base, target.replace("*", captured)))
                return candidate, "alias_" + code, path
            if config["base"] is not None:
                candidate, code = _candidate(self.files, posix.join(base, module))
                if code != "missing":
                    return candidate, "base_url_" + code, path
        candidate, code = self.workspaces.resolve(importer, module)
        return candidate, code, None
