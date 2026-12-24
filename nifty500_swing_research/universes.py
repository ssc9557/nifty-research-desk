"""Index universes for the research desk. Nifty 500 keeps the original cache folder."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent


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
        probe = path / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def cache_root() -> Path:
    override = os.environ.get("NIFTY_CACHE_DIR", "").strip()
    if override:
        root = Path(override)
        root.mkdir(parents=True, exist_ok=True)
        return root
    if _writable(ROOT):
        return ROOT
    fallback = Path("/tmp/nifty-research-desk")
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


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
