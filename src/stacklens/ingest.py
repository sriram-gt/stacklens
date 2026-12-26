"""Untrusted inputs. Local trees are read only. Imports use fresh private directories."""

import hashlib
import ipaddress
import os
import re
import socket
import stat
import subprocess
import time
import unicodedata
import zipfile
from itertools import islice
from pathlib import Path

from pathspec import GitIgnoreSpec

MAX_FILES = int(os.getenv("STACKLENS_FILES", "10000"))
MAX_BYTES = int(os.getenv("STACKLENS_BYTES", "67108864"))
MAX_FILE = int(os.getenv("STACKLENS_FILE_BYTES", "524288"))
DEFAULTS = {"dist", "build", "vendor", "coverage", "target", "out", "generated"}
EXCLUDE = {
    ".git",
    ".local",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".tools",
    ".next",
    ".cache",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".idea",
    ".ssh",
    ".aws",
    ".gnupg",
    ".terraform",
}
LANG = {
    ".java": "Java",
    ".py": "Python",
    ".pyi": "Python",
    ".js": "JavaScript",
    ".jsx": "JSX",
    ".ts": "TypeScript",
    ".tsx": "TSX",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
    ".prisma": "Prisma",
    ".json": "JSON",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".toml": "TOML",
    ".md": "Markdown",
    ".sql": "SQL",
    ".xml": "XML",
    ".css": "CSS",
    ".html": "HTML",
    ".txt": "Text",
    ".lock": "Lock",
}
CODE = {"Java", "Python", "JavaScript", "TypeScript", "JSX", "TSX"}


def link(p):
    return (
        p.is_symlink()
        or p.is_junction()
        or bool(getattr(p.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    )


def safe_name(name):
    return bool(
        name
        and name not in {".", ".."}
        and name == name.rstrip(" .")
        and not re.search(r'[:\\/<>"|?*\x00-\x1f]', name)
        and not re.fullmatch(r"(?i)(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]) *(\..*)?", name)
    )


def sensitive(name):
    n = name.lower()
    if n in (".env.example", ".env.sample", ".env.template"):
        return False
    return (
        n.startswith(
            (
                ".env",
                "id_rsa",
                "id_ed25519",
                "id_ecdsa",
                ".netrc",
                ".npmrc",
                ".pypirc",
                ".git-credentials",
            )
        )
        or any(
            s in n
            for s in (
                "credential",
                "secret",
                "private_key",
                "service-account",
                "service_account",
                "password",
            )
        )
        or n.endswith((".pem", ".pfx", ".p12", ".key", ".keystore", ".jks", ".kdbx", ".der", ".crt"))
    )


def approved(raw, roots):
    if not raw or raw.startswith(("\\\\", "//")) or "\x00" in raw:
        raise ValueError("Use an approved local path")
    path = Path(raw).absolute()
    if any(link(p) for p in (*reversed(path.parents), path)):
        raise ValueError("Linked roots are disabled")
    path = path.resolve(strict=True)
    if any(sensitive(part) or part.lower() in {".git", ".ssh", ".aws", ".gnupg"} for part in path.parts):
        raise ValueError("Protected directory")
    if not path.is_dir() or not any(path.is_relative_to(Path(r).resolve()) for r in roots):
        raise ValueError("Directory outside approved roots. Start serve with --allow ROOT.")
    return path


def discover(root, tick, include_generated=False, private=None):
    seen = total = 0
    stack: list[tuple[Path, list]] = [(root, [])]
    while stack:
        folder, rules = stack.pop()
        tick("discovering", seen, 0)
        if link(folder) or not folder.resolve().is_relative_to(root):
            continue
        rules = rules.copy()
        for name in (".gitignore", ".stacklensignore"):
            p = folder / name
            if p.is_file() and not link(p) and p.stat().st_nlink == 1 and p.stat().st_size < 65536:
                rules.append(
                    (
                        folder,
                        GitIgnoreSpec.from_lines(p.read_text("utf8", errors="replace").splitlines()),
                    )
                )
        for p in sorted(islice(folder.iterdir(), MAX_FILES - seen + 1)):
            seen += 1
            if seen > MAX_FILES:
                raise ValueError("Entry limit exceeded")
            if not safe_name(p.name) or sensitive(p.name) or link(p) or p == private:
                continue
            if p.name.lower() in EXCLUDE or (not include_generated and p.name.lower() in DEFAULTS):
                continue
            directory = p.is_dir()
            ignored = False
            for base, spec in rules:
                result = spec.check_file(p.relative_to(base).as_posix() + ("/" if directory else ""))
                if result.include is not None:
                    ignored = result.include
            if ignored:
                continue
            if directory:
                stack.append((p, rules))
                continue
            if not p.is_file() or p.stat().st_nlink > 1 or not p.resolve().is_relative_to(root):
                continue
            size = p.stat().st_size
            lang = LANG.get(
                p.suffix.lower(),
                "Docker"
                if p.name.startswith("Dockerfile")
                else "Template"
                if p.name.startswith(".env.")
                else "Unknown",
            )
            status = (
                "oversized" if size > MAX_FILE else "unsupported" if lang == "Unknown" else "indexed"
            )
            data = b""
            if status != "oversized":
                with p.open("rb") as f:
                    data = f.read(MAX_FILE + 1 if lang != "Unknown" else 4096)
                total += len(data)
                if total > MAX_BYTES:
                    raise ValueError("Repository read budget exceeded")
                if len(data) > MAX_FILE:
                    status = "oversized"
                elif b"\x00" in data:
                    status = "binary"
                elif b"PRIVATE KEY-----" in data:
                    continue
            text = ""
            if status == "indexed":
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeError:
                    status = "encoding"
            yield {
                "path": p.relative_to(root).as_posix(),
                "size": size,
                "language": lang,
                "status": status,
                "text": text,
                "digest": hashlib.sha256(data).hexdigest() if status == "indexed" else "",
            }


def extract(archive, root, tick):
    total = 0
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) > MAX_FILES:
            raise ValueError("Too many entries")
        # Validate the complete tree before writing anything. Include implicit
        # directories and use portable names so collisions are rejected even on Linux.
        paths: dict[tuple[str, ...], tuple[tuple[str, ...], bool]] = {}
        explicit: set[tuple[str, ...]] = set()
        for i, e in enumerate(entries):
            tick("validating archive", i, len(entries))
            parts = tuple(e.orig_filename.removesuffix("/").split("/"))
            kind = stat.S_IFMT(e.external_attr >> 16)
            directory = e.is_dir()
            if (
                kind not in (0, stat.S_IFREG, stat.S_IFDIR)
                or (kind == stat.S_IFDIR and not directory)
                or (kind == stat.S_IFREG and directory)
                or (directory and e.file_size)
                or bool(e.flag_bits & 1)
                or len(parts) > 64
                or not all(safe_name(s) for s in parts)
            ):
                raise ValueError("Unsafe archive entry")
            key = tuple(unicodedata.normalize("NFC", part.casefold()) for part in parts)
            if key in explicit:
                raise ValueError("Duplicate archive entry")
            explicit.add(key)
            for depth in range(1, len(parts) + 1):
                prefix = key[:depth]
                value = (parts[:depth], directory or depth < len(parts))
                if prefix in paths and paths[prefix] != value:
                    raise ValueError("Conflicting archive paths")
                paths[prefix] = value
                if len(paths) > MAX_FILES:
                    raise ValueError("Archive entry limit exceeded (including directories)")
            target = root.joinpath(*parts)
            total += e.file_size
            if (
                total > MAX_BYTES
                or e.file_size > 200 * max(e.compress_size, 1)
                or not target.resolve().is_relative_to(root)
            ):
                raise ValueError("Archive limit or path violation")

        written = 0
        for i, e in enumerate(entries):
            tick("extracting", i, len(entries))
            parts = tuple(e.orig_filename.removesuffix("/").split("/"))
            if e.is_dir() or any(sensitive(x) or x.lower() in EXCLUDE for x in parts):
                continue
            target = root.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            copied = 0
            with z.open(e) as src, target.open("xb") as out:
                try:
                    while data := src.read(65536):
                        tick("extracting", i, len(entries))
                        copied += len(data)
                        written += len(data)
                        if copied > e.file_size or written > MAX_BYTES:
                            raise ValueError("Archive extraction budget exceeded")
                        out.write(data)
                    if copied != e.file_size:
                        raise ValueError("Archive entry size mismatch")
                except BaseException:
                    out.close()
                    target.unlink(missing_ok=True)
                    raise


def git_host(url):
    m = re.fullmatch(
        r"https://(github\.com|gitlab\.com|bitbucket\.org)/([\w-]+)/([a-zA-Z0-9_][\w.-]*)", url, re.ASCII
    )
    if not m or url.endswith("."):
        raise ValueError("Use a public HTTPS owner/repository URL on GitHub, GitLab or Bitbucket")
    return m[1]


def _clone_usage(root):
    size = count = 0
    for folder, dirs, files in os.walk(root):
        count += len(dirs)
        if count > MAX_FILES + 100:
            raise ValueError("Git entry limit exceeded")
        for name in files:
            try:
                size += (Path(folder) / name).stat().st_size
            except FileNotFoundError:
                pass
            count += 1
            if count > MAX_FILES + 100 or size > MAX_BYTES * 2:
                raise ValueError("Git size limit exceeded")
    return size


def clone(url, root, tick):
    host = git_host(url)
    ip = socket.gethostbyname(host)
    if not ipaddress.ip_address(ip).is_global:
        raise ValueError("Non-public Git address")
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "TEMP", "TMP", "WINDIR", "PATH", "PROGRAMFILES"}
    }
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="https",
        GIT_LFS_SKIP_SMUDGE="1",
        GIT_ATTR_NOSYSTEM="1",
        HOME=str(root.parent),
    )
    cmd = [
        "git",
        "-c",
        "core.hooksPath=" + os.devnull,
        "-c",
        "core.symlinks=false",
        "-c",
        "credential.helper=",
        "-c",
        "http.followRedirects=false",
        "-c",
        "http.curloptResolve=" + host + ":443:" + ip,
        "-c",
        "protocol.file.allow=never",
        "-c",
        "fetch.fsckObjects=true",
        "clone",
        "--depth=1",
        "--single-branch",
        "--no-tags",
        "--no-recurse-submodules",
        "--template=",
        "--",
        url,
        str(root),
    ]
    start = time.monotonic()
    with subprocess.Popen(
        cmd,
        cwd=root.parent,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    ) as proc:
        try:
            while True:
                size = _clone_usage(root)
                tick("cloning", size, MAX_BYTES * 2)
                if time.monotonic() - start > 120:
                    raise ValueError("Git timeout")
                if proc.poll() is not None:
                    # The process may have written more during the scan.
                    tick("cloning", _clone_usage(root), MAX_BYTES * 2)
                    break
                time.sleep(0.2)
        finally:
            if proc.poll() is None:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, check=False
                    )
                elif hasattr(os, "killpg"):
                    try:
                        os.killpg(proc.pid, 9)
                    except ProcessLookupError:
                        pass
    if proc.returncode:
        raise ValueError("Git clone failed. Check public access, URL and TLS connectivity.")


def revision(root):
    git = root / ".git"
    if not git.is_dir() or link(git):
        return None

    def read(p):
        if (
            not p.is_file()
            or p.stat().st_size > 256
            or any(link(x) for x in [p, *p.parents] if x.is_relative_to(git))
        ):
            return ""
        return p.read_bytes().decode("ascii", "ignore").strip()

    value = read(git / "HEAD")
    if value.startswith("ref: refs/") and all(safe_name(s) for s in value[5:].split("/")):
        value = read(git / value[5:])
    return value if re.fullmatch("[a-f0-9]{40,64}", value) else None
