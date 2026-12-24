"""Restore writes share the cache lock used by screen and sector jobs."""
from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import cache_store
from cache_io import LOCK


class RestoreLockTests(unittest.TestCase):
    def test_restore_waits_for_the_cache_lock(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            started = threading.Event()
            finished = threading.Event()

            def run_restore() -> None:
                started.set()
                cache_store.restore()
                finished.set()

            with patch.dict(os.environ, {"DATABASE_URL": "postgres://example", "NIFTY_CACHE_DIR": str(root)}):
                with patch("cache_store.database_url", return_value="postgres://example"):
                    with patch("cache_store.load_cache", return_value={"screen_summary.json": b'{"asof":"test"}'}):
                        with patch("cache_store.cache_root", return_value=root):
                            held = LOCK.acquire()
                            self.assertTrue(held)
                            worker = threading.Thread(target=run_restore)
                            worker.start()
                            self.assertTrue(started.wait(1))
                            time.sleep(0.1)
                            self.assertFalse(finished.is_set())
                            self.assertFalse((root / "screen_summary.json").exists())
                            LOCK.release()
                            worker.join(2)
                            self.assertTrue(finished.is_set())
                            self.assertEqual((root / "screen_summary.json").read_bytes(), b'{"asof":"test"}')

    def test_sync_releases_the_cache_lock_before_upload(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / "screen_summary.json").write_bytes(b'{"asof":"test"}')
            uploading = threading.Event()
            release_upload = threading.Event()
            finished = threading.Event()

            def slow_save(files: dict[str, bytes]) -> None:
                uploading.set()
                self.assertTrue(release_upload.wait(2))
                self.assertIn("screen_summary.json", files)

            def run_sync() -> None:
                cache_store.sync()
                finished.set()

            spec = type("Spec", (), {"folder": root})()
            with patch("cache_store.database_url", return_value="postgres://example"):
                with patch("cache_store.all_universes", return_value=[spec]):
                    with patch("cache_store.cache_root", return_value=root):
                        with patch("cache_store.save_cache", side_effect=slow_save):
                            worker = threading.Thread(target=run_sync)
                            worker.start()
                            self.assertTrue(uploading.wait(2))
                            acquired = LOCK.acquire(timeout=0.5)
                            self.assertTrue(acquired)
                            if acquired:
                                LOCK.release()
                            release_upload.set()
                            worker.join(2)
                            self.assertTrue(finished.is_set())


if __name__ == "__main__":
    unittest.main()
