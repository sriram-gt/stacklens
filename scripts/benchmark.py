"""Benchmark locally generated source. Never run fixture code."""

import json
import os
import platform
import tempfile
import time
from pathlib import Path

import psutil

from stacklens import queries
from stacklens import store as s


def measure(fn):
    t = time.perf_counter()
    result = fn()
    return result, round(time.perf_counter() - t, 4)


with tempfile.TemporaryDirectory() as temp:
    root = Path(temp) / "example"
    root.mkdir()
    os.environ["STACKLENS_HOME"] = str(Path(temp) / "index")
    for i in range(1000):
        (root / f"m{i}.py").write_text(
            f"from m{(i + 1) % 1000} import f{i + 1 if i < 999 else 0}\ndef f{i}(): return {i}"
        )
    rid = s.register(root)["id"]

    def run():
        return s.analyze(rid, s.queue(rid))

    report, initial = measure(run)
    second, incremental = measure(run)
    _, graph = measure(lambda: queries.view(rid))
    _, search = measure(lambda: queries.search(rid, "f999"))
    mem = psutil.Process().memory_info()
    print(
        json.dumps(
            {
                "os": platform.platform(),
                "python": platform.python_version(),
                "cpu": platform.processor(),
                "ram_gib": round(psutil.virtual_memory().total / 2**30, 1),
                "files": report["files"],
                "nodes": report["nodes"],
                "edges": report["edges"],
                "reused": second["reused"],
                "initial_s": initial,
                "incremental_s": incremental,
                "graph_s": graph,
                "search_s": search,
                "peak_rss_mib": round(getattr(mem, "peak_wset", 0) / 2**20, 1) or None,
            },
            indent=2,
        )
    )
    s.db().dispose()
