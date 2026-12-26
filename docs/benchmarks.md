# Local measurement

Run from the project root after setup.

```powershell
.\.venv\Scripts\python.exe scripts/benchmark.py
```

One Windows 11 build 26300 run used CPython 3.12.10 on Intel64 Family 6 Model 186 Stepping 2, GenuineIntel, with 15.7 GiB visible RAM. The generator writes 1,000 tiny Python modules in a ring, each containing one import and one function. Timings use the performance counter. The second analysis uses unchanged inputs. The developer machine also had verification work in progress. These are single observations.

| Observation | Measured |
| --- | ---: |
| Files / nodes / edges | 1,000 / 2,000 / 3,000 |
| Initial analysis | 13.8190 s |
| Incremental analysis | 4.6876 s |
| Reused parse records | 1,000 |
| Default graph query, 60-node response | 201.3 ms |
| Search for f999 | 65.3 ms |
| Parent process peak working set | 96.5 MiB |

The memory figure excludes the parser subprocess, browser and filesystem cache. The test covers a simple synthetic repository. It establishes no large-monorepo performance guarantee. A separate early sandbox run with a different parser configuration took 30.92 s initial and 12.21 s incremental. Environment and implementation varied, so those runs cannot isolate any particular optimization.

## Reproducible scale runs

The workload size and number of repeated queries are configurable. For example, from a frozen
development environment:

```console
uv run --frozen python scripts/benchmark.py --files 1500 --samples 3
```

Valid ranges are 2–10,000 files and 1–25 warm query samples. Each invocation creates a fresh,
temporary index and runs initial and unchanged reanalysis. After that it measures a bounded
default graph, literal symbol search, and literal source-content search. Per query it reports the
first observation and median of the requested warm samples, not a cold-cache guarantee. A run
that did not index/reuse every generated module or return the expected search hits fails instead
of printing misleading timings. The reported peak RSS is for the parent process only (Linux,
macOS and Windows). For comparisons, record the Git commit, Python/analyzer versions and the
same query count, file count and machine conditions. The corpus is still a ring of tiny Python
modules, not a representative mixed-language monorepo.


## Second follow-up measurements (Linux, Python 3.12.16, analyzer v4)

The integrated 1,500-module synthetic ring returned 3,000 nodes and 4,500 edges.
Initial indexing took 2.5756 s and unchanged reanalysis took 1.5390 s, with all
1,500 files reused. For three warm query samples the observed median was 94.824 ms
for the bounded 60-node graph, 24.789 ms for symbol search and 1.752 ms for content
search. Parent peak RSS was 95.8 MiB. These observations on the temporary developer
machine are not a cold-cache or monorepo guarantee.

An isolated FTS5 candidate-index measurement (Linux/SQLite 3.55, generated source
text stored in the database; parser and graph excluded, selective queries, median
of three lookups) found 512 source-like files totaling 4.56 MiB added 296 KiB of
database size and required 0.215 s backfill; scan was 11.45 ms versus 2.80 ms with
FTS. An intentionally high-entropy near-limit 62.47 MiB corpus added 40.8 MiB of
database size and backfill took 165 s with other work active; scan was 235.8 ms
versus 2.4 ms with FTS. Index creation and publication consume time and disk;
`STACKLENS_FTS=0` disables it when write throughput or space is more important.
These synthetic measurements do not predict performance on arbitrary code.
