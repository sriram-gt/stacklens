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
