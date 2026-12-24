"""Index universes for the research desk. Nifty 500 keeps the original cache folder."""
from __future__ import annotations

import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
_cache_root: Path | None = None
_cache_lock = threading.Lock()


@dataclass(frozen=True)
class Universe:
    id: str
    label: str
    list_csv: Path
    folder: Path
    benchmark: str


def _writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".write_probe.", dir=path)
        os.close(fd)
        os.unlink(name)
        return True
    except OSError:
        return False


def cache_root() -> Path:
    global _cache_root
    if _cache_root is not None:
        return _cache_root
    with _cache_lock:
        if _cache_root is not None:
            return _cache_root
        override = os.environ.get("NIFTY_CACHE_DIR", "").strip()
        if override:
            root = Path(override)
            root.mkdir(parents=True, exist_ok=True)
        elif _writable(ROOT):
            root = ROOT
        else:
            root = Path("/tmp/nifty-research-desk")
            root.mkdir(parents=True, exist_ok=True)
        _cache_root = root
        return root


def _spec(uid: str, label: str, csv_name: str, folder: Path, benchmark: str) -> Universe:
    folder.mkdir(parents=True, exist_ok=True)
    return Universe(uid, label, ROOT / csv_name, folder, benchmark)


def all_universes() -> list[Universe]:
    base = cache_root()
    return [
        _spec("nifty500", "Nifty 500", "ind_nifty500list.csv", base, "^NSEI"),
        _spec(
            "midcap150",
            "Nifty Midcap 150",
            "ind_niftymidcap150list.csv",
            base / "universes" / "midcap150",
            "NIFTYMIDCAP150.NS",
        ),
        _spec(
            "smallcap250",
            "Nifty Smallcap 250",
            "ind_niftysmallcap250list.csv",
            base / "universes" / "smallcap250",
            "NIFTYSMLCAP250.NS",
        ),
    ]


def resolve(uid: str | None) -> Universe:
    key = (uid or "nifty500").strip().lower()
    for item in all_universes():
        if item.id == key:
            return item
    known = ", ".join(item.id for item in all_universes())
    raise KeyError(f"Unknown universe '{uid}'. Use one of: {known}")


def catalog() -> list[dict]:
    return [{"id": item.id, "label": item.label} for item in all_universes()]
