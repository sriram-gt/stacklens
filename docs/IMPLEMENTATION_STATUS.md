# Implementation status

## Local developer preview

StackLens is a public, local-first developer preview in [sriram-gt/stacklens](https://github.com/sriram-gt/stacklens). All eight work areas have working code or verification artifacts. There is no packaged release or hosted deployment.

| Area | Delivered and checked | Remaining scope |
| --- | --- | --- |
| Foundation | Windows setup, isolated environment, two lockfiles, SQLite WAL, Alembic baseline, CLI, authenticated native service and Vite proxy | Docker smoke passed on Ubuntu CI; packaged release and hosted service are not implemented |
| Ingestion | Approved folder registration, ZIP upload and extraction, public GitHub clone, nested ignores, links, size limits, cancellation and atomic publication | ZIP preflight, chunk cancellation, bounded clone and parser exchange; broader process/filesystem isolation remains |
| Syntax | Python, JS, JSX, TS, TSX and Java grammars loaded. Real code, aliases, calls, cycles, scope, malformed files, stable IDs and incremental add/edit/delete exercised | Scoped TypeScript paths and literal workspace exports (cache version 5); conditional exports, dynamic loaders and full compiler behavior remain outside scope |
| Frameworks | FastAPI, Flask, Express, React, SQLAlchemy, Prisma and narrow Spring Boot, Spring MVC and JPA patterns | Literal Flask Blueprint override and nested/repeated mount evidence added; runtime factories, host routing and other frameworks remain |
| Explorers | Folder import, overview, graph filters, route navigation, read-only source, schema graph, impact, downloads, search, reanalysis and repository switching exercised in Chromium | Responsive sidebar, keyboard graph node list, adjustable graph page size, direct page selection; wider accessibility review remains |
| Search and changes | SQLite substring lookup, working-tree comparison with Git index v2/v3 and consecutive snapshot deltas | Optional FTS5 trigram content index and last 20 analysis metadata summaries; token-ranked entity search, full history replay and remote refresh remain |
| Knowledge | Markdown, Mermaid, GraphML, JSON, OpenAPI, browser SVG implementation, opt-in local and external provider adapters | Consent-gated installed local Ollama model preflight, loopback contract tests; no live-model inference validated |
| Hardening | Parser timeout process, controlled imports, ZIP, access, origin, malicious text, provider consent, evidence-validation and source allowlist tests | Bounded parser frames and cancellation, Linux CPU/address-space ceilings; portable OS isolation, independent review and long-duration tests remain |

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

## Second follow-up development

- [GitHub Actions run 51981565103](https://github.com/sriram-gt/stacklens/actions/runs/51981565103) at baseline `dbc09d8` passed Windows, Ubuntu and Docker, including the 65-test backend suite, frontend/browser checks, dependency audits and container persistence.
- Added optional contentless SQLite FTS5 trigram candidate indexing with exact literal filtering, transactional maintenance, migration/backfill, capability fallback and opt-out. See [content search](content-search.md).
- Retain up to 20 published analysis metadata summaries per registration with atomic publication, migration backfill and authenticated API/CLI browsing and an accessible Diagnostics panel; no historical source/graph copy. See [history](snapshot-history.md).
- Deeper static Flask Blueprint registration evidence handles literal overrides, repeated/nested mounts and qualified imports; unresolved/dynamic routes are not exported as confirmed. Analyzer cache version is 4.
- Parser exchanges use bounded request/response frames and can be interrupted by job cancellation. Linux child address-space and CPU ceilings are distinct from Windows wall/message limits; this is not a full sandbox.
- Large graph pages support 25/60/100 nodes, direct page navigation and keyboard-focused list inspection. List views avoid diagram layout unless export requires it.
- Ollama requests check the installed-model metadata only after consent and reject unavailable/cloud aliases without sending evidence. A model-free local HTTP fixture verifies the provider contract. No actual local-model inference or external provider request has been validated.

### Integrated native verification

- Python 3.12.16 on Linux with frozen locks: Ruff and mypy (21 source files) passed; 101 backend tests passed with one existing TestClient deprecation warning.
- ESLint, four Vitest tests, strict TypeScript, and Vite production build passed. All five Playwright workflows passed against the integrated local service using Chromium 158.0.8127.0, including new history and large-graph regression workflows. Dependency audits found no known vulnerabilities.
- Native CLI doctor, Harbor analysis and unchanged reanalysis passed at cache version 4: 17 files reused, 63 nodes, 82 edges, two endpoints and four models. A separate history command returned both retained summaries.
- A 1,500-file generated Python corpus had 3,000 nodes, 4,500 edges and all 1,500 parse records reused. Observed 2.5756 s initial analysis, 1.5390 s incremental and 1.752 ms median warm content search. Parent peak RSS was 95.8 MiB; see [benchmark limitations](benchmarks.md).
- [GitHub Actions run 51984619896](https://github.com/sriram-gt/stacklens/actions/runs/51984619896) passed Windows, Ubuntu and Docker at `86c1da3`. This verifies that revision, not a standalone release, hosted deployment or live model.

## Phase 3: source mapping for real projects

Relative and aliased JavaScript/TypeScript imports and explicit local workspace exports now resolve against the indexed snapshot. Import records carry the resolution reason and, when relevant, the owning config. An imported member that is not exported cannot become a confirmed symbol just because its name exists in the target file. Ambiguous or unsupported mappings stay unresolved. Analyzer version 5 invalidates older parsed facts on the next analysis.

- On Linux, the frozen Python 3.12 environment passed Ruff, mypy (23 source files) and **150 backend tests**. The existing TestClient deprecation warning remains.
- CLI tests compare incremental exports with fresh reparses after edits, additions, deletions, renames and changes to workspace names, exports and config mappings. A failed discovery leaves the last published export, source and history intact. A persisted version 4 index reparsed all five files on upgrade, resolved its previously missing workspace target, then reused all five files on the unchanged run.
- The original Dispatch fixture checks mixed Python/TypeScript route, import, call and database evidence. [Pinned real-source checks](phase3-corpus.md) independently verified 16 source/license files: Flask (4 files / 67 nodes / 109 edges), Redux Toolkit (5 / 114 / 144) and JupyterLab (7 / 142 / 210). Each unchanged incremental graph matched its cold graph. These are selected source slices, not whole-project scale or coverage benchmarks.
- CLI doctor, clean Harbor import and incremental reanalysis passed. Harbor retained 17 files, 63 nodes, 82 edges, two endpoints and four models, with all 17 parsed records reused on the second run.
- Frontend lint, four Vitest tests, TypeScript and production build passed. All five existing browser workflows passed against the local API using the configured Chromium executable override (158.0.8127.0); the pinned Playwright CDN download was unavailable locally. No frontend dependencies changed. The npm and locked Python advisory checks reported no known vulnerabilities at the time of this run.
- Local verification did not include Docker or Windows. Check GitHub Actions on this revision for the Windows/Ubuntu matrix and the container smoke test. No analyzed project was installed, built or executed.

## Release scope

StackLens remains a local-first developer preview. Packaging a standalone artifact, validating upgrades and recovery, measuring production-sized workloads and testing live models are separate work. See [security](security.md) and [limitations](limitations.md).
