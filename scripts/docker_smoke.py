"""Verify Docker Compose startup, access controls, and persistent Harbor indexing.

Run from any directory with Docker and its Compose plugin available. This uses a
throwaway Compose project; it never removes the user's normal index volume.
Port 7331 must be free.
"""

import json
import os
import secrets
import subprocess
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:7331"


def request(path, token=None, body=None):
    headers = {}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    if body is not None:
        headers["Content-Type"] = "application/json"
    data = json.dumps(body).encode() if body is not None else None
    with urlopen(Request(BASE + path, data=data, headers=headers), timeout=5) as response:
        return response.read()


def get_json(path, token, body=None):
    return json.loads(request(path, token, body))


def wait_ready(token):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            return get_json("/api/v1/health", token)
        except (URLError, TimeoutError):
            time.sleep(1)
    raise RuntimeError("StackLens did not become ready")


def wait_job(job, token):
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        state = get_json("/api/v1/jobs/" + job, token)
        if state["state"] in {"completed", "warnings"}:
            return state
        if state["state"] in {"failed", "cancelled", "interrupted"}:
            raise RuntimeError(f"Harbor analysis ended: {state['state']}")
        time.sleep(0.5)
    raise RuntimeError("Harbor analysis timed out")


def verify_access(token):
    health = wait_ready(token)
    assert "/workspace" in health["roots"], health
    assert b"<html" in request("/").lower(), "Frontend HTML unavailable"
    try:
        request("/api/v1/repos")
    except HTTPError as exc:
        assert exc.code == 401, exc.code
    else:
        raise AssertionError("API allowed requests without bearer token")


def main():
    project = "stacklens-smoke-" + uuid4().hex[:12]
    token = secrets.token_urlsafe(32)
    env = dict(os.environ, STACKLENS_TOKEN=token)
    command = ["docker", "compose", "-p", project]

    def compose(*args, capture=False):
        return subprocess.run(
            [*command, *args],
            cwd=ROOT,
            env=env,
            check=True,
            text=True,
            stdout=subprocess.PIPE if capture else None,
            timeout=600,
        ).stdout

    try:
        compose("up", "--build", "-d")
        verify_access(token)
        assert compose("exec", "-T", "stacklens", "id", "-u", capture=True).strip() != "0"
        container = compose("ps", "-q", "stacklens", capture=True).strip()
        mounts_output = subprocess.check_output(
            ["docker", "inspect", "--format", "{{json .Mounts}}", container], text=True, timeout=30
        )
        mounts = {item["Destination"]: item for item in json.loads(mounts_output)}
        assert mounts["/workspace"]["RW"] is False
        assert mounts["/home/lens/data"]["RW"] is True

        submitted = get_json("/api/v1/repos", token, {"location": "/workspace/harbor"})
        result = wait_job(submitted["job"], token)
        rid = submitted["repo"]
        assert result["report"]
        before = get_json("/api/v1/repos/" + rid, token)
        assert before["summary"]
        endpoints = get_json("/api/v1/repos/" + rid + "/search?kind=endpoint", token)
        assert len(endpoints) >= 2, "Harbor endpoint evidence missing"

        # Removing and recreating the container (but not its volume) proves the
        # second service uses the persisted index rather than its original process.
        compose("down")
        compose("up", "-d")
        verify_access(token)
        after = get_json("/api/v1/repos/" + rid, token)
        assert before == after, "Repository index did not survive container recreation"
        assert get_json("/api/v1/repos/" + rid + "/search?kind=endpoint", token) == endpoints
        print("Docker smoke passed: frontend, bearer gate, mounts, Harbor index and persistence.")
    finally:
        # Only the randomly generated smoke project's named volume is removed.
        compose("down", "--volumes", "--remove-orphans")


if __name__ == "__main__":
    main()
