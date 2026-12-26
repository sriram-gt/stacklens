# Developer runbook

Use PowerShell 7 from the repository root for all commands. The primary setup script chooses .tools/bin/uv.exe or uv on PATH, resolves the locked Python 3.12 environment and runs npm ci and the production build. Keep a modern Git on PATH for public cloning. No GPU, provider account, Docker runtime or WSL is required.

## Setup and startup

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\stacklens.exe doctor
.\scripts\serve.ps1
```

Doctor reports the grammar ABI for six language variants, then SQLite WAL ready. The server prints a private launch URL. Default approved root is examples. Use -Allow with an existing parent directory. Direct stacklens serve accepts repeated --allow values and defaults to no new local roots. The source checkout supplies the distribution folder and example. A standalone Python wheel requires separately built frontend assets and STACKLENS_WEB pointing at them.

For live development, use one terminal per command from the root.

```powershell
.\scripts\serve.ps1 -Dev
```

```powershell
npm.cmd run dev --prefix apps/web
```

The Vite proxy targets 127.0.0.1 port 7331 and accepts the development origin on port 5173. For production assets run the build script and restart the native service.

```powershell
.\scripts\build.ps1
```

## Checks

Install the test browser once. The following installation was tested with a project-local browser path.

```powershell
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD\.tools\browsers"
.\apps\web\node_modules\.bin\playwright.cmd install chromium --only-shell
.\scripts\test.ps1 -Browser
```

The test script executes the following checks from the root. The final check requires the browser. The Windows link test tries a directory symlink then a temporary junction. A restricted shell that prohibits both cannot complete that test.

```powershell
.\.venv\Scripts\ruff.exe check src tests scripts
.\.venv\Scripts\mypy.exe src
.\.venv\Scripts\python.exe -m pytest -q
npm.cmd run lint --prefix apps/web
npm.cmd test --prefix apps/web
npm.cmd run build --prefix apps/web
.\.venv\Scripts\python.exe scripts/e2e.py
.\.venv\Scripts\python.exe scripts/benchmark.py
```

Playwright uses a separate temporary index and test port 7433. It writes reserved fixtures in .local/project and .local/harbor-e2e and refreshes screenshots in docs. Do not place personal work in those test directories. Rebuild before running the browser test directly. Vite warns about editor and graph bundle size. The Monaco chunk loads only for source viewing.

## Configuration

See .env.example for defaults. Environment values must be set in the launching process. The application does not load the example file. STACKLENS_FILES counts visited directory entries. STACKLENS_BYTES bounds discovery reads and archive bytes. STACKLENS_FILE_BYTES bounds a single source file. STACKLENS_SECONDS is the cooperative job timeout. STACKLENS_PARSE_SECONDS limits one worker exchange. Parser JSON frames are capped at 4 MiB per direction regardless of larger file limits. Linux workers also enforce the process-level ceilings described in [security](security.md). The graph caps are 60,000 nodes and 120,000 edges per snapshot. Optional provider configuration is in [privacy](privacy.md).

## Delivery checks

The [status document](IMPLEMENTATION_STATUS.md) identifies the exact verification scope. Windows CI configuration is a specification until GitHub Actions actually runs. Dependency advisories are point-in-time checks. Refresh uv.lock and apps/web/package-lock.json together with relevant manifest updates.
