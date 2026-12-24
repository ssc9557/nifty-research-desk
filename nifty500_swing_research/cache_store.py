"""Keep screen caches across published-app restarts."""
from __future__ import annotations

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
    "swing_board.json",
    "sector_fundamentals.json",
)


def _rel(path: Path) -> str:
    root = Path(__file__).resolve().parent
    return str(path.resolve().relative_to(root)).replace("\\", "/")


def restore() -> None:
    if database_url() == "":
        return
    stored = load_cache()
    root = Path(__file__).resolve().parent
    for rel, content in stored.items():
        path = (root / rel).resolve()
        if root not in path.parents and path != root:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(content)


def sync() -> None:
    if database_url() == "":
        return
    files: dict[str, bytes] = {}
    for spec in all_universes():
        for name in CACHE_NAMES:
            path = spec.folder / name
            if path.exists() and path.is_file():
                files[_rel(path)] = path.read_bytes()
    if files:
        save_cache(files)
