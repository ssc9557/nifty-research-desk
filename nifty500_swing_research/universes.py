"""Index universes for the research desk. Nifty 500 keeps the original cache folder."""
from __future__ import annotations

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


def _spec(uid: str, label: str, csv_name: str, folder: Path, benchmark: str) -> Universe:
    folder.mkdir(parents=True, exist_ok=True)
    return Universe(uid, label, ROOT / csv_name, folder, benchmark)


def all_universes() -> list[Universe]:
    return [
        _spec("nifty500", "Nifty 500", "ind_nifty500list.csv", ROOT, "^NSEI"),
        _spec(
            "midcap150",
            "Nifty Midcap 150",
            "ind_niftymidcap150list.csv",
            ROOT / "universes" / "midcap150",
            "NIFTYMIDCAP150.NS",
        ),
        _spec(
            "smallcap250",
            "Nifty Smallcap 250",
            "ind_niftysmallcap250list.csv",
            ROOT / "universes" / "smallcap250",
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
