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


if __name__ == "__main__":
    unittest.main()
