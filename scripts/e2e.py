"""Own the server lifecycle in-process, including on Windows."""

import os
import subprocess
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from stacklens.api import create_app

root = Path(__file__).resolve().parents[1]
work = root / ".local"
work.mkdir(exist_ok=True)
with TemporaryDirectory(dir=work) as home:
    os.environ["STACKLENS_HOME"] = home
    app = create_app("test-only-not-for-real-data-1234", [work], 7433)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=7433, access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(150):
            if server.started:
                break
            time.sleep(0.05)
        if not server.started:
            raise RuntimeError("Test server startup failed")
        result = subprocess.run(
            ["node", "node_modules/@playwright/test/cli.js", "test"], cwd=root / "apps/web", check=False
        )
    finally:
        server.should_exit = True
        thread.join(10)
        from stacklens.store import db

        db().dispose()
    raise SystemExit(result.returncode)
