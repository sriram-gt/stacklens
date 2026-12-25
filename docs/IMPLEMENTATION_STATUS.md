# Implementation status

## Local developer preview

The repository started empty. All eight work areas have working code or verification artifacts. The public-release gate is open. No remote repository, release or hosted deployment was created.

| Area | Delivered and checked | Remaining scope |
| --- | --- | --- |
| Foundation | Windows setup, isolated environment, two lockfiles, SQLite WAL, Alembic baseline, CLI, authenticated native service and Vite proxy | Verify Linux and Docker environments |
| Ingestion | Approved folder registration, ZIP upload and extraction, public GitHub clone, nested ignores, links, size limits, cancellation and atomic publication | More hostile archive, clone interruption and resource exhaustion cases |
| Syntax | Python, JS, JSX, TS, TSX and Java grammars loaded. Real code, aliases, calls, cycles, scope, malformed files, stable IDs and incremental add/edit/delete exercised | Expand scope, re-export and package semantics |
| Frameworks | FastAPI, Flask, Express, React, SQLAlchemy, Prisma and narrow Spring Boot, Spring MVC and JPA patterns | Advanced framework patterns and additional adapters |
| Explorers | Folder import, overview, graph filters, route navigation, read-only source, schema graph, impact, downloads, search, reanalysis and repository switching exercised in Chromium | Broader browser, keyboard, mobile, density and large-corpus review |
| Search and changes | SQLite substring lookup, working-tree comparison with Git index v2/v3 and consecutive snapshot deltas | Full-text ranking, historical snapshots and remote clone updates |
| Knowledge | Markdown, Mermaid, GraphML, JSON, OpenAPI, browser SVG implementation, opt-in local and external provider adapters | No live provider requests. SVG and complex OpenAPI semantics need additional review |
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
- docker compose config --quiet succeeded with a temporary token. Docker Desktop's daemon was unavailable. Container build, runtime and GitHub Actions remain unverified. No model keys or external repository snippets were sent. Provider invocation was tested against an isolated mock.

## Exact next task

Run the Docker quickstart in README.md on a machine with Docker Desktop running. Verify non-root volume permissions, authenticated browser access, /workspace/harbor analysis and persistence after a restart. Record results and correct any image-specific behavior. Then validate Ollama with a user-selected installed local model and exercise provider cancellation. Before a release, run CI on both operating systems, review [security](security.md), [limitations](limitations.md) and expand the semantic corpus.
