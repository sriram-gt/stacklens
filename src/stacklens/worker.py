"""One disposable parser process per job. The wire format is JSON, never pickle."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .syntax import parse

MAX_FACTS = 4 * 1024 * 1024


def serve():
    for line in sys.stdin.buffer:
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


class ParserWorker:
    def __init__(self):
        self.process = None
        self.reader = ThreadPoolExecutor(max_workers=1)
        self.timeout = max(1, int(os.getenv("STACKLENS_PARSE_SECONDS", "10")))

    def __enter__(self):
        return self

    def close(self):
        if self.process:
            self.process.kill()
            self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None

    def __exit__(self, *_):
        self.close()
        self.reader.shutdown()

    def extract(self, row):
        if self.process is None:
            self.process = subprocess.Popen(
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
        proc = self.process

        def exchange():
            if proc.stdin is None or proc.stdout is None:
                raise RuntimeError("Parser pipes unavailable")
            proc.stdin.write(json.dumps(row).encode() + b"\n")
            proc.stdin.flush()
            return proc.stdout.readline(MAX_FACTS + 2)

        try:
            line = self.reader.submit(exchange).result(timeout=self.timeout)
            if not line.endswith(b"\n"):
                raise RuntimeError("Parser exited")
            payload = json.loads(line)
        except (OSError, RuntimeError, ValueError) as exc:
            self.close()
            raise RuntimeError("Parser terminated or timed out") from exc
        if "error" in payload:
            raise ValueError(payload["error"])
        return payload["facts"]


if __name__ == "__main__":
    serve()
