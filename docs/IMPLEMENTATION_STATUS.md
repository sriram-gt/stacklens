# Implementation status

## Local developer preview

StackLens is a public, local-first developer preview in [sriram-gt/stacklens](https://github.com/sriram-gt/stacklens). All eight work areas have working code or verification artifacts. There is no packaged release or hosted deployment.

| Area | Delivered and checked | Remaining scope |
| --- | --- | --- |
| Foundation | Windows setup, isolated environment, two lockfiles, SQLite WAL, Alembic baseline, CLI, authenticated native service and Vite proxy | Container smoke test passed on Ubuntu CI; no local Docker daemon available |
| Ingestion | Approved folder registration, ZIP upload and extraction, public GitHub clone, nested ignores, links, size limits, cancellation and atomic publication | Portable whole-tree ZIP preflight, chunk cancellation and bounded clone checks added; stronger OS isolation remains |
| Syntax | Python, JS, JSX, TS, TSX and Java grammars loaded. Real code, aliases, calls, cycles, scope, malformed files, stable IDs and incremental add/edit/delete exercised | Explicit named barrel re-exports and dotted Python import resolution added (analyzer cache version 3); wildcard, package and dynamic semantics remain |
| Frameworks | FastAPI, Flask, Express, React, SQLAlchemy, Prisma and narrow Spring Boot, Spring MVC and JPA patterns | Advanced framework patterns and additional adapters |
| Explorers | Folder import, overview, graph filters, route navigation, read-only source, schema graph, impact, downloads, search, reanalysis and repository switching exercised in Chromium | Responsive sidebar, keyboard graph node list, edge labels and narrow-viewport regression added; wider browser and large-corpus review remains |
| Search and changes | SQLite substring lookup, working-tree comparison with Git index v2/v3 and consecutive snapshot deltas | Deterministic relevance-ranked literal search and safer Git index checks added; FTS, retained history and remote refresh remain |
| Knowledge | Markdown, Mermaid, GraphML, JSON, OpenAPI, browser SVG implementation, opt-in local and external provider adapters | Cancellation and malformed-response handling and stricter static OpenAPI exports added; no live provider requests |
| Hardening | Parser timeout process, controlled imports, ZIP, access, origin, malicious text, provider consent, evidence-validation and source allowlist tests | Stronger OS isolation, independent review and long-duration tests |

## Verification record

All command paths below are relative to the checkout root on Windows 11. See [development](development.md) for exact setup, separate checks and environment. Local tools were Git 2.54.0, Node 24.15.0, npm 12.0.2, uv 0.14.0 and CPython 3.12.10.

- scripts/setup.ps1 completed with uv sync --frozen, npm ci and the production build. The optional Python launcher bootstrap in the README was not needed. The local uv tool was installed with an existing runtime's pip.
- scripts/serve.ps1 and scripts/serve.ps1 -Dev with npm.cmd run dev --prefix apps/web both served HTTP 200 and authenticated health version 2. Shutdown reported already-exited child processes. Checks found ports 5173, 7331 and 7433 closed afterward.
- scripts/test.ps1 -Browser completed. Ruff, Mypy on 16 source files, ESLint, strict TypeScript and the production build passed. Pytest passed 31 tests. Vitest passed two tests. Playwright passed both workflows. Earlier failures included bodyless DELETE handling, stale job state and a test selector that matched the import card. These were corrected and rerun.
- The final npm audit and pip-audit of the exported locked runtime packages reported no known vulnerabilities. These are point-in-time checks. Starlette emitted a TestClient deprecation warning. Vite warned about large chunks and a dependency compiler directive. The editor loads lazily.
- The Git importer cloned and discovered one file from public octocat/Hello-World at 7fd1a60b01f91b314f59955a4e4d4e80d8edf11d. GitLab and Bitbucket were not contacted. ZIP ingestion was exercised through the authenticated API.
- CLI doctor, help, repository listing, analyze, incremental reanalysis, summary, APIs, database, dependencies, impact, Mermaid and Markdown were exercised. The unmodified Harbor tree yielded 17 files, 63 nodes, 82 edges, two endpoints and four models. The browser fixture adds one test file.
- A self-index during development observed 93 files, 1,875 nodes and 3,051 edges in 2.5 seconds with no warnings. Documentation was still changing. This count is not a baseline for the final checkout. See [synthetic benchmark](benchmarks.md).
- docker compose config --quiet succeeded with a temporary token. Docker Desktop's daemon was unavailable. Container build and runtime were unverified at that point. No model keys or external repository snippets were sent. Provider invocation was tested against an isolated mock.

## Follow-up development and verification

- [GitHub Actions run 51853998706](https://github.com/sriram-gt/stacklens/actions/runs/51853998706) verified both Windows and Ubuntu for the initial commit `620e5d1`, including backend, frontend, browser and dependency checks.
- Follow-up work adds a Docker smoke job (authenticated startup, non-root execution, read-only source mount, Harbor indexing and persisted index after container recreation), bounded archive and clone ingestion, explicit semantic alias resolution, relevance-ranked literal search, provider lifecycle checks, conservative OpenAPI exports, and accessible narrow-viewport navigation.
- Follow-up native Linux checks used Python 3.12.16 with the frozen dependency lock: Ruff and mypy (16 source files) passed, and all 62 backend pytest tests passed. The known FastAPI TestClient deprecation warning remains. The analyzer cache version was incremented to 3.
- Frontend ESLint, two Vitest tests, strict TypeScript and production build passed. All three browser workflows passed using Chromium 158.0.8127.0 via the optional PLAYWRIGHT_CHROMIUM_EXECUTABLE setting (the pinned download was unavailable in the development environment). This included the new mobile and keyboard regression, full-stack evidence and incremental changes, and local import to graph.
- Native CLI doctor, Harbor analysis and separate-process summary passed at cache version 3: 17 files, 63 nodes, 82 edges, two endpoints and four models. npm audit and pip-audit of exported locked runtime packages found no known vulnerabilities.
- [GitHub Actions run 51980976876](https://github.com/sriram-gt/stacklens/actions/runs/51980976876) passed the Docker smoke job at commit `7f86584`: build/startup, authenticated frontend and API, non-root execution, read-only source mount, Harbor indexing and index persistence after container recreation. Its cross-platform matrix did not complete because Ruff flagged nested context managers in the smoke regression tests; the lint correction requires fresh CI.
- No live-provider requests have been validated.

## Exact next task

Verify the latest cross-platform CI after the lint correction. The Docker smoke run already passed on Ubuntu CI; repeat on the latest commit. Run the Docker quickstart in README.md on a machine with a working Docker daemon if needed. Then validate Ollama with a user-selected installed local model; external providers require explicit evidence consent. FTS, historical snapshot retention, deeper framework semantics, stronger OS isolation and scale/accessibility review remain follow-up work. See [security](security.md) and [limitations](limitations.md).
