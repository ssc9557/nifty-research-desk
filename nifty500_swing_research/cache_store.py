"""Keep screen caches across published-app restarts."""
from __future__ import annotations

import os
import pickle
import threading
from pathlib import Path

from db import database_url, load_cache, save_cache
from universes import all_universes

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

_lock = threading.Lock()
_generation = 0


def _rel(path: Path) -> str:
    root = Path(__file__).resolve().parent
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
    root = Path(__file__).resolve().parent
    with _lock:
        for rel, payload in stored.items():
            path = (root / rel).resolve()
            if root not in path.parents and path != root:
                continue
            if path.name == "swing_board.json":
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists():
                continue
            content, mtime = payload
            path.write_bytes(content)
            if mtime is not None:
                os.utime(path, (mtime, mtime))
        for spec in all_universes():
            board = spec.folder / "swing_board.json"
            ohlcv = spec.folder / "ohlcv_cache.pkl"
            if board.exists() and ohlcv.exists() and board.stat().st_mtime < ohlcv.stat().st_mtime:
                board.unlink()
            elif board.exists() and not ohlcv.exists():
                board.unlink()


def sync() -> None:
    if database_url() == "":
        return
    global _generation
    with _lock:
        _generation += 1
        generation = _generation
        files: dict[str, tuple[bytes, float]] = {}
        for spec in all_universes():
            board = spec.folder / "swing_board.json"
            ohlcv = spec.folder / "ohlcv_cache.pkl"
            if board.exists() and (not ohlcv.exists() or board.stat().st_mtime < ohlcv.stat().st_mtime):
                board.unlink()
            for name in CACHE_NAMES:
                path = spec.folder / name
                if not path.exists() or not path.is_file():
                    continue
                data = _stable_bytes(path)
                if data is None:
                    continue
                files[_rel(path)] = (data, path.stat().st_mtime)
    if files:
        save_cache(files, generation)
