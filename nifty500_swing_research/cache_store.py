"""Keep screen caches across published-app restarts."""
from __future__ import annotations

import pickle
import threading
from pathlib import Path

from cache_io import LOCK, write_bytes
from db import database_url, load_cache, save_cache
from universes import all_universes, cache_root

CACHE_NAMES = (
    "candidates_ranked.csv",
    "a_tier.csv",
    "top_candidates.json",
    "screen_summary.json",
    "market_regime.json",
    "portfolio_risk_summary.json",
    "closes_cache.csv",
    "ohlcv_cache.pkl",
    "nifty_cache.csv",
    "sector_fundamentals.json",
)

_upload_lock = threading.Lock()


def _rel(path: Path) -> str:
    root = cache_root().resolve()
    return str(path.resolve().relative_to(root)).replace("\\", "/")


def _stable_bytes(path: Path) -> bytes | None:
    try:
        before = path.stat()
        data = path.read_bytes()
        after = path.stat()
    except OSError:
        return None
    if before.st_mtime_ns != after.st_mtime_ns or before.st_size != after.st_size:
        return None
    if len(data) != after.st_size:
        return None
    if path.suffix == ".pkl":
        try:
            pickle.loads(data)
        except Exception:
            return None
    return data


def restore() -> None:
    if database_url() == "":
        return
    stored = load_cache()
    root = cache_root().resolve()
    with LOCK:
        for rel, content in stored.items():
            path = (root / rel).resolve()
            if root not in path.parents and path != root:
                continue
            if path.name == "swing_board.json":
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                write_bytes(path, content)


def sync() -> None:
    if database_url() == "":
        return
    with LOCK:
        files: dict[str, bytes] = {}
        for spec in all_universes():
            for name in CACHE_NAMES:
                path = spec.folder / name
                if not path.exists() or not path.is_file():
                    continue
                data = _stable_bytes(path)
                if data is None:
                    continue
                files[_rel(path)] = data
    if files:
        with _upload_lock:
            save_cache(files)
