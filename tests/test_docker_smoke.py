"""Regression checks for startup retry behavior; no Docker daemon needed."""

import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

path = Path(__file__).resolve().parents[1] / "scripts" / "docker_smoke.py"
spec = importlib.util.spec_from_file_location("docker_smoke", path)
assert spec and spec.loader
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


class DockerReadinessTests(unittest.TestCase):
    def test_startup_socket_failures_are_retried(self):
        health = {"roots": ["/workspace"]}
        transient = [
            ConnectionResetError(104, "Connection reset by peer"),
            URLError(ConnectionRefusedError()),
            TimeoutError(),
            health,
        ]
        with patch.object(smoke, "get_json", side_effect=transient) as get_json:
            with patch.object(smoke.time, "sleep") as sleep:
                self.assertEqual(smoke.wait_ready("test-only"), health)
                self.assertEqual(get_json.call_count, 4)
                self.assertEqual(sleep.call_count, 3)

    def test_permanent_http_error_is_not_retried(self):
        failure = HTTPError(smoke.BASE, 401, "Unauthorized", {}, None)
        with patch.object(smoke, "get_json", side_effect=failure) as get_json:
            with self.assertRaises(HTTPError):
                smoke.wait_ready("test-only")
            self.assertEqual(get_json.call_count, 1)

    def test_deadline_preserves_last_transport_error(self):
        with patch.object(smoke, "get_json", side_effect=ConnectionResetError()):
            with patch.object(smoke.time, "monotonic", side_effect=[0, 0, 121]):
                with patch.object(smoke.time, "sleep"):
                    with self.assertRaisesRegex(RuntimeError, "ConnectionResetError"):
                        smoke.wait_ready("test-only")


if __name__ == "__main__":
    unittest.main()
