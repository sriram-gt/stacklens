import io
import stat
import warnings
import zipfile

import pytest

from stacklens import ingest


def archive(entries):
    data = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(data, "w") as z:
        warnings.simplefilter("ignore", UserWarning)
        for name, value in entries:
            z.writestr(name, value)
    data.seek(0)
    return data


def noop(*args):
    pass


@pytest.mark.parametrize(
    "entries",
    [
        [("good.py", b"x"), ("../escape", b"x")],
        [("src/A.py", b"x"), ("src/a.py", b"y")],
        [("src/a.py", b"x"), ("SRC/b.py", b"y")],
        [("x", b"x"), ("x/file.py", b"y")],
        [("x/file.py", b"x"), ("x", b"y")],
        [("x.py", b"x"), ("x.py", b"y")],
        [("caf\u00e9.py", b"x"), ("cafe\u0301.py", b"y")],
    ],
)
def test_archive_tree_preflight(tmp_path, entries):
    with pytest.raises(ValueError):
        ingest.extract(archive(entries), tmp_path, noop)
    assert not list(tmp_path.iterdir())


def test_implicit_directories_count_toward_budget(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "MAX_FILES", 3)
    with pytest.raises(ValueError, match="including directories"):
        ingest.extract(archive([("a/b/c/f.py", b"x")]), tmp_path, noop)
    assert not list(tmp_path.iterdir())


def test_explicit_directory_after_child_is_valid(tmp_path):
    ingest.extract(archive([("a/b.py", b"x"), ("a/", b"")]), tmp_path, noop)
    assert (tmp_path / "a" / "b.py").read_bytes() == b"x"


def test_special_file_and_directory_type_rejected(tmp_path):
    for kind in (stat.S_IFIFO, stat.S_IFLNK, stat.S_IFDIR):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            info = zipfile.ZipInfo("bad.py")
            info.create_system = 3
            info.external_attr = (kind | 0o644) << 16
            z.writestr(info, b"x")
        with pytest.raises(ValueError, match="Unsafe"):
            ingest.extract(data, tmp_path, noop)
    assert not list(tmp_path.iterdir())


def test_protected_archive_directories_not_written(tmp_path):
    entries = [("project/.ssh/config", b"private"), ("project/.git/HEAD", b"x"), ("main.py", b"x")]
    ingest.extract(archive(entries), tmp_path, noop)
    assert list(tmp_path.iterdir()) == [tmp_path / "main.py"]


def test_byte_budget_preflight(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "MAX_BYTES", 3)
    with pytest.raises(ValueError, match="Archive limit"):
        ingest.extract(archive([("a.py", b"xx"), ("b.py", b"xx")]), tmp_path, noop)
    assert not list(tmp_path.iterdir())


def test_cancel_during_large_member_removes_partial_file(tmp_path):
    class Cancelled(Exception):
        pass

    extraction_ticks = 0

    def cancel(state, *_):
        nonlocal extraction_ticks
        if state == "extracting":
            extraction_ticks += 1
            if extraction_ticks == 4:
                raise Cancelled()

    with pytest.raises(Cancelled):
        ingest.extract(archive([("large.py", b"x" * 250000)]), tmp_path, cancel)
    assert extraction_ticks == 4
    assert not (tmp_path / "large.py").exists()


def test_clone_directory_budget_and_cancellation(tmp_path, monkeypatch):
    root = tmp_path / "clone"
    root.mkdir()
    monkeypatch.setattr(ingest, "MAX_FILES", 0)
    for i in range(101):
        (root / str(i)).mkdir()
    monkeypatch.setattr(ingest.socket, "gethostbyname", lambda host: "8.8.8.8")
    calls = []

    class Process:
        pid = 123
        returncode = None

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def poll(self):
            return None

    monkeypatch.setattr(ingest.subprocess, "Popen", lambda *a, **kw: Process())
    if ingest.os.name == "nt":
        monkeypatch.setattr(ingest.subprocess, "run", lambda *a, **kw: calls.append(a))
    else:
        monkeypatch.setattr(ingest.os, "killpg", lambda *a: calls.append(a))
    with pytest.raises(ValueError, match="Git entry limit"):
        ingest.clone("https://github.com/example/repo", root, noop)
    assert calls
    for child in root.iterdir():
        child.rmdir()

    def cancel(*args):
        raise RuntimeError("cancel")

    with pytest.raises(RuntimeError, match="cancel"):
        ingest.clone("https://github.com/example/repo", root, cancel)
    assert len(calls) == 2


def test_clone_checks_resource_budget_after_process_exit(tmp_path, monkeypatch):
    root = tmp_path / "clone"
    root.mkdir()
    monkeypatch.setattr(ingest, "MAX_FILES", 0)
    monkeypatch.setattr(ingest.socket, "gethostbyname", lambda host: "8.8.8.8")

    class Process:
        returncode = 0

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def poll(self):
            for i in range(101):
                (root / str(i)).mkdir(exist_ok=True)
            return self.returncode

    monkeypatch.setattr(ingest.subprocess, "Popen", lambda *a, **kw: Process())
    with pytest.raises(ValueError, match="Git entry limit"):
        ingest.clone("https://github.com/example/repo", root, noop)
