"""A disposable static parser. Bounded newline-delimited JSON; never pickle."""

import json
import os
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import suppress
from pathlib import Path

MAX_FACTS = 4 * 1024 * 1024
MAX_REQUEST = 4 * 1024 * 1024
ADDRESS_BYTES = 512 * 1024 * 1024
CPU_SECONDS = 300
POLL_SECONDS = 0.15


class ParserError(ValueError):
    """A single file's exchange failed; do not publish its facts."""


def apply_child_limits():
    # Never change limits in the multi-threaded parent or in a preexec_fn.
    # RLIMIT_AS has different semantics across operating systems.
    if sys.platform == "linux":
        import resource

        for key, desired in (
            (resource.RLIMIT_CORE, 0),
            (resource.RLIMIT_AS, ADDRESS_BYTES),
            (resource.RLIMIT_CPU, CPU_SECONDS),
        ):
            soft, hard = resource.getrlimit(key)
            cap = min([desired, *(v for v in (soft, hard) if v != resource.RLIM_INFINITY)])
            resource.setrlimit(key, (cap, cap))


def serve():
    apply_child_limits()
    from .syntax import parse

    while line := sys.stdin.buffer.readline(MAX_REQUEST + 2):
        # A truncated frame cannot be resynchronized safely; let the parent restart.
        if len(line) > MAX_REQUEST + 1 or not line.endswith(b"\n"):
            return
        try:
            facts = parse(json.loads(line))
            result = json.dumps({"facts": facts}).encode()
            if len(result) > MAX_FACTS:
                raise ValueError("Parse output too large")
        except (
            ValueError,
            TypeError,
            LookupError,
            SyntaxError,
            RuntimeError,
            AttributeError,
            OverflowError,
            MemoryError,
        ) as exc:
            result = json.dumps({"error": type(exc).__name__}).encode()
        sys.stdout.buffer.write(result + b"\n")
        sys.stdout.buffer.flush()


def _spawn():
    return subprocess.Popen(
        [sys.executable, "-I", "-m", "stacklens.worker"],
        cwd=Path(__file__).parent,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={
            k: v
            for k, v in os.environ.items()
            if k.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LANG"}
        },
    )


class ParserWorker:
    def __init__(self):
        self.process: subprocess.Popen[bytes] | None = None
        self.reader = ThreadPoolExecutor(max_workers=1)
        self.timeout = max(1, int(os.getenv("STACKLENS_PARSE_SECONDS", "10")))

    def __enter__(self):
        return self

    def close(self):
        if proc := self.process:
            proc.kill()
            proc.wait()
            if proc.stdin:
                # A partially buffered write may fail again on flush after kill.
                with suppress(BrokenPipeError):
                    proc.stdin.close()
            if proc.stdout:
                proc.stdout.close()
            self.process = None

    def __exit__(self, *_):
        try:
            self.close()
        finally:
            self.reader.shutdown()

    def extract(self, row, check: Callable[[], None] | None = None):
        if len(row["text"]) > MAX_REQUEST or len(row["path"]) > MAX_REQUEST:
            raise ParserError("Parse input too large")
        frame = json.dumps({k: row[k] for k in ("language", "path", "text")}).encode()
        if len(frame) > MAX_REQUEST:
            raise ParserError("Parse input too large")
        if self.process is None:
            self.process = _spawn()
        proc = self.process

        def exchange():
            if proc is None or proc.stdin is None or proc.stdout is None:
                raise RuntimeError("Parser pipes unavailable")
            proc.stdin.write(frame + b"\n")
            proc.stdin.flush()
            return proc.stdout.readline(MAX_FACTS + 2)

        future = self.reader.submit(exchange)
        deadline = time.monotonic() + self.timeout
        try:
            # The exchange thread may be blocked writing OR reading. Poll from
            # the job thread so cancellation still wins before the file timeout.
            while not future.done():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ParserError("Parser timed out")
                if wait([future], timeout=min(remaining, POLL_SECONDS)).done:
                    break
                if check:
                    check()
            try:
                line = future.result()
            except (OSError, RuntimeError) as exc:
                raise ParserError("Parser exchange failed") from exc
            if len(line) > MAX_FACTS + 1 or not line.endswith(b"\n"):
                raise ParserError("Incomplete or oversized parser response")
            try:
                payload = json.loads(line)
            except (ValueError, RecursionError) as exc:
                raise ParserError("Invalid parser response") from exc
            if not isinstance(payload, dict) or not isinstance(payload.get("facts"), dict):
                raise ParserError("Parser rejected source or returned invalid facts")
            return payload["facts"]
        except BaseException:
            # Kill before closing pipes: the I/O thread might hold a pipe lock.
            # In particular, never consume a stale response on the next file.
            self.close()
            raise


if __name__ == "__main__":
    serve()
