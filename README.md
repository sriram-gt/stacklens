# StackLens

**See beyond the source code.**

StackLens is a local-first repository explorer. Follow an unfamiliar HTTP route to its handler, open the exact source line and trace which callers might depend on a change. The graph is built from syntax trees, manifests and explicit resolution rules. The main workflow runs offline after installation.

This is an early developer preview. See [implementation status](docs/IMPLEMENTATION_STATUS.md) for verified behavior and release gaps.

![StackLens showing the Harbor database relationships](docs/database.png)

## Windows quickstart

Use PowerShell 7 from the checkout root for every command below. Prerequisites are Git, Node.js 24 with npm, and uv. The tested interpreter is Python 3.12.10. uv can provision Python 3.12. This checkout also accepts a project-local uv executable at .tools/bin/uv.exe. For a fresh checkout with Python but no uv, the following optional bootstrap keeps uv inside the repository.

```powershell
py -3.12 -m pip install --target .tools uv==0.14.0
```

Install from the lockfiles, build the web client, check the parsers and start the local service.

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\stacklens.exe doctor
.\scripts\serve.ps1
```

Open the private link printed by the server. It contains a bearer token in the URL fragment. Keep it private. The default server is on 127.0.0.1 port 7331. Select **Analyze example** to index Harbor, or explicitly approve a parent directory at launch. Stop the first server with Ctrl+C before changing roots.

```powershell
.\scripts\serve.ps1 -Allow D:\Projects
```

Paste an absolute directory beneath that root in **Import repository**. CLI registration also works. ZIP uploads are raw archives. Git import accepts public HTTPS owner/repository URLs on GitHub, GitLab and Bitbucket. No runtime environment variable is required for native use. Leave AI off for a completely local workflow.

## Try a trace

1. Open API Explorer and select GET /api/v1/shop/orders/{order_id}. The router chain contributes three prefixes.
2. Select View source. The route declaration is on server/orders.py line 7.
3. In Database select Order, then Explore impact. Set depth to five. Follow the path through the class, service and handler.
4. Check Diagnostics for unresolved references. Download Markdown, JSON, GraphML, Mermaid or partial OpenAPI from Documentation.

![Overview of a real test copy of Harbor with one extra Python file](docs/overview.png)

## CLI

Run in the checkout root. Replace examples/harbor with your own project path. CLI registration explicitly grants access to that directory. All commands share the same local index as the server.

```powershell
$sl = ".\.venv\Scripts\stacklens.exe"
& $sl --help
& $sl analyze examples/harbor --json
& $sl analyze examples/harbor --incremental --json
& $sl repos list --json
& $sl summary examples/harbor --json
& $sl history examples/harbor
& $sl graph examples/harbor --format mermaid
& $sl apis examples/harbor
& $sl database examples/harbor
& $sl dependencies examples/harbor --json
& $sl impact examples/harbor --file server/models.py --depth 5 --json
& $sl export examples/harbor --format markdown
```

The original Harbor example contains 17 files, two HTTP routes and four models. The browser screenshots show the automated test copy, which adds one file to exercise reanalysis. Exports go to standard output unless you redirect them.

## How it works

```mermaid
flowchart LR
  Local[Folder, ZIP or public Git] --> Scan[Ignore rules and hashes]
  Scan --> Parse[Tree-sitter and adapters]
  Parse --> Resolve[Bindings and graph]
  Resolve --> Store[(SQLite WAL)]
  Store --> CLI[CLI and reports]
  Store --> API[Authenticated FastAPI]
  API --> UI[React explorers]
  API --> Consent[Evidence preview]
  Consent -->|opt in| AI[Model provider]
```

Imports and symbols are resolved against the current snapshot. Calls, inferred exports and unresolved references remain distinguishable. Each reanalysis hashes the tree, reuses compatible file facts and rebuilds relationships. A failed job retains the last published snapshot. The last 20 successful/warning-bearing analysis summaries per repository can be browsed in Diagnostics or through the CLI/API [history](docs/snapshot-history.md); this is metadata, not historical source or graph replay. [Content search](docs/content-search.md) can accelerate literal searching with SQLite FTS5 trigram indexing when supported.

![File import graph filtered to the Harbor server](docs/architecture.png)

## Language support

| Language | Evidence currently extracted |
| --- | --- |
| Python | Classes, functions, methods, decorators, scoped and dotted import bindings, bases, direct calls and conventional public exports |
| JavaScript / JSX | Functions, methods, arrow bindings, classes, ES imports and explicit named barrel re-exports, simple require calls, JSX references |
| TypeScript / TSX | JavaScript features plus interfaces, type aliases, selected inheritance, scoped tsconfig paths and literal local workspace exports |
| Java | Classes, interfaces, methods, constructors, package declarations, explicit imports, annotations and simple references |
| Prisma | Multiline models, scalar columns and selected relations via a dedicated schema parser |

## Framework support

| Framework | Supported patterns |
| --- | --- |
| FastAPI | Literal decorators, nested include_router prefixes, direct handlers, parameter and schema candidates |
| Flask | Direct app decorators, literal method lists, repeated/nested Blueprint registration and literal prefix overrides; unknown mounts remain unresolved |
| Express | App and Router variables, literal route calls, selected middleware and mounts |
| React | React imports, JSX component references and react-dom/client entry signals |
| SQLAlchemy | Explicit declarative tables, Column and mapped_column fields, ForeignKey, selected constraints and relationships |
| Prisma | Multiline declarations, simple @relation references, table maps and index declarations |
| Spring Boot / MVC | Imported application and controller annotations and literal verb mappings |
| JPA | Imported entity, table, ID and column annotations on fields |

Review the [source-mapping rules](docs/analysis-engine.md#typescript-paths-and-local-npm-workspaces) and [checks against pinned real-project source slices](docs/phase3-corpus.md). Read the [limitations](docs/limitations.md) before relying on inferred behavior. A declaration cannot establish a deployed schema, installed dependency or live endpoint. The product never starts the analyzed project.

## Development and tests

All commands run in the checkout root. Use separate PowerShell terminals for the backend and Vite.

```powershell
.\scripts\serve.ps1 -Dev
```

```powershell
npm.cmd run dev --prefix apps/web
```

Use the printed private link on 127.0.0.1 port 5173. Build and test from the same root.

```powershell
.\scripts\build.ps1
.\scripts\test.ps1
.\apps\web\node_modules\.bin\playwright.cmd install chromium --only-shell
.\scripts\test.ps1 -Browser
```

For this checkout the Chromium test runtime was installed under .tools/browsers. See [development](docs/development.md) for reproducible paths, expected output and separate checks.

## Optional Docker quickstart

From the checkout root with Docker Desktop running, use a throwaway token and keep its value private. A Docker smoke check is configured in CI; see the implementation status for the verification record. For a disposable local container check, run `python scripts/docker_smoke.py` when port 7331 is free and Docker Compose is available.

```powershell
$env:STACKLENS_TOKEN = [guid]::NewGuid().ToString("N")
docker compose up --build -d
"http://127.0.0.1:7331/#token=$env:STACKLENS_TOKEN"
docker compose down
```

The volume mounts examples read-only at /workspace. Use /workspace/harbor as the local path. Change only the host side of the mount to inspect another tree. A named volume retains the index.

## Privacy and security

Local source snapshots are stored unencrypted in ~/.stacklens unless STACKLENS_HOME is set. Use a private directory and keep tokens and exported data out of source control. Never expose the service publicly. Review the [threat model](docs/security.md) and [provider settings](docs/privacy.md). Provider calls require explicit preview approval. A citation confirms a valid source location. Review the claim yourself.

## Project map

| Location | Purpose |
| --- | --- |
| src/stacklens | Python package, migrations, analysis, storage, API, reports, AI and CLI |
| apps/web | Strict TypeScript, React, Tailwind, React Flow, Monaco, Vitest and Playwright |
| examples/harbor | Original static-analysis target |
| tests | Backend integration, security, semantic and graph fixtures |
| scripts | Windows setup, build, test, serve and reproducible benchmarks |
| docs | [Architecture](docs/architecture.md), [analysis](docs/analysis-engine.md), [graph](docs/graph-schema.md), [API](docs/api.md), [benchmarks](docs/benchmarks.md) and project tracker |
| .github/workflows | Windows, Linux and Docker smoke verification configuration |

## Roadmap

Priorities are live-model validation, portable process isolation, larger real-world corpus measurements, deeper cross-package/framework resolution, richer search and historical source/graph retention, remote refresh, and continued accessibility review. New adapters require fixtures and explicit evidence rules. See [contributing](CONTRIBUTING.md) and [analyzer development](docs/analyzer-development.md).

Released under the [MIT license](LICENSE).
