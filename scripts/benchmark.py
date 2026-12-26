"""Measure local, deterministic synthetic input. Never run the generated code."""

import argparse
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import psutil

from stacklens import VERSION, queries
from stacklens import store as s


def measure(fn):
    start = time.perf_counter()
    result = fn()
    return result, time.perf_counter() - start


def queries_sample(fn, samples):
    result, first = measure(fn)
    warm = [measure(fn)[1] for _ in range(samples)]
    return result, {"first_s": round(first, 6), "warm_median_s": round(statistics.median(warm), 6)}


def parent_peak_mib():
    if sys.platform == "win32":
        return round(psutil.Process().memory_info().peak_wset / 2**20, 1)
    if sys.platform.startswith("linux") or sys.platform == "darwin":
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(peak / (2**20 if sys.platform == "darwin" else 1024), 1)
    return None


def benchmark(files, samples):
    with tempfile.TemporaryDirectory() as temp, patch.dict("os.environ", STACKLENS_HOME=temp + "/index"):
        root = Path(temp) / "example"
        root.mkdir()
        for i in range(files):
            next_id = (i + 1) % files
            (root / f"m{i}.py").write_text(
                f"from m{next_id} import f{next_id}\ndef f{i}(): return {i}\n", encoding="utf-8"
            )
        rid = s.register(root)["id"]

        def run():
            return s.analyze(rid, s.queue(rid))

        try:
            report, initial = measure(run)
            second, incremental = measure(run)
            graph, graph_s = queries_sample(lambda: queries.view(rid), samples)
            last = files - 1
            symbols, search_s = queries_sample(lambda: queries.search(rid, f"f{last}"), samples)
            content, content_s = queries_sample(
                lambda: queries.search(rid, f"return {last}", content=True), samples
            )
            expected = f"m{last}.py"
            if not (
                report["files"] == second["reused"] == files
                and graph["nodes"]
                and any(x["path"] == expected for x in symbols)
                and any(x["path"] == expected for x in content)
            ):
                raise RuntimeError("Incomplete benchmark workload; timing results withheld")
            return {
                "os": platform.platform(),
                "python": platform.python_version(),
                "analyzer_version": VERSION,
                "cpu": platform.processor() or platform.machine(),
                "ram_gib": round(psutil.virtual_memory().total / 2**30, 1),
                "files": report["files"],
                "nodes": report["nodes"],
                "edges": report["edges"],
                "reused": second["reused"],
                "initial_s": round(initial, 4),
                "incremental_s": round(incremental, 4),
                "warm_samples": samples,
                "graph_nodes_returned": len(graph["nodes"]),
                "graph": graph_s,
                "symbol_search": search_s,
                "content_search": content_s,
                "parent_peak_rss_mib": parent_peak_mib(),
            }
        finally:
            s.db().dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files", type=int, default=1000, help="generated modules (2..10000)")
    parser.add_argument("--samples", type=int, default=3, help="warm queries per operation (1..25)")
    args = parser.parse_args()
    if not 2 <= args.files <= 10_000 or not 1 <= args.samples <= 25:
        parser.error("--files must be 2..10000 and --samples must be 1..25")
    print(json.dumps(benchmark(args.files, args.samples), indent=2))


if __name__ == "__main__":
    main()
