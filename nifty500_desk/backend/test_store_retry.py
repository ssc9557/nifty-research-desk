"""Published store retry stays off the event loop and fails closed."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from fastapi.testclient import TestClient
except RuntimeError:
    TestClient = None

BACKEND = Path(__file__).resolve().parent
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import main  # noqa: E402


@unittest.skipIf(TestClient is None, "fastapi TestClient needs httpx")
class StoreRetryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._ready = main._store_ready
        main._store_ready = False

    def tearDown(self) -> None:
        main._store_ready = self._ready

    def test_failed_restore_returns_503_for_screen_routes(self) -> None:
        with patch.object(main, "_ensure_store", side_effect=RuntimeError("db down")):
            with TestClient(main.app) as client:
                health = client.get("/api/health")
                snapshot = client.get("/api/snapshot")
                screen = client.post("/api/screen")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(snapshot.status_code, 503)
        self.assertEqual(snapshot.json()["detail"], "The published store is not ready yet")
        self.assertEqual(screen.status_code, 503)

    def test_ready_store_serves_snapshot(self) -> None:
        main._store_ready = True
        with TestClient(main.app) as client:
            snapshot = client.get("/api/snapshot")
        self.assertEqual(snapshot.status_code, 200)
        self.assertIn("summary", snapshot.json())


if __name__ == "__main__":
    unittest.main()
