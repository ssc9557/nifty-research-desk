"""Local research API for the Nifty 500 desk. Binds to localhost only. No orders."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware

RESEARCH = Path(__file__).resolve().parents[2] / "nifty500_swing_research"
sys.path.insert(0, str(RESEARCH))

import research_book as book  # noqa: E402
from screen_10pct_swing import run_screen  # noqa: E402
from universes import catalog, resolve  # noqa: E402

app = FastAPI(title="Nifty 500 research desk", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

_lock = threading.Lock()
_job = {
    "state": "idle",
    "chunk": 0,
    "total": 0,
    "message": "Idle",
    "asof": None,
    "error": None,
    "universe": "nifty500",
}


def _uid(universe: str) -> str:
    try:
        return resolve(universe).id
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _status() -> dict:
    with _lock:
        return dict(_job)


def _update(**info) -> None:
    with _lock:
        _job.update(info)


def _run(universe: str) -> None:
    try:
        summary = run_screen(lambda info: _update(**info), universe)
        _update(state="done", message="Screen complete", asof=summary.get("asof"), error=None, universe=universe)
    except Exception as exc:
        _update(state="error", message="Screen failed", error=str(exc), universe=universe)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/universes")
def universes() -> list[dict]:
    return catalog()


@app.get("/api/screen/status")
def screen_status(universe: str = "nifty500") -> dict:
    uid = _uid(universe)
    status = _status()
    if not status.get("asof") or status.get("universe") != uid:
        summary = book.snapshot(uid).get("summary") or {}
        if status.get("state") != "running":
            status["asof"] = summary.get("asof")
            status["universe"] = uid
    return status


@app.post("/api/screen")
def start_screen(universe: str = "nifty500") -> dict:
    uid = _uid(universe)
    with _lock:
        if _job["state"] == "running":
            raise HTTPException(status_code=409, detail="A screen is already running")
        _job.update(
            {
                "state": "running",
                "chunk": 0,
                "total": 0,
                "message": "Starting screen",
                "error": None,
                "universe": uid,
            }
        )
    threading.Thread(target=_run, args=(uid,), daemon=True).start()
    return _status()


@app.get("/api/snapshot")
def snapshot(universe: str = "nifty500") -> dict:
    return book.snapshot(_uid(universe))


@app.get("/api/candidates")
def candidates(universe: str = "nifty500") -> list[dict]:
    return book.candidates(_uid(universe))


@app.get("/api/symbol/{symbol}")
def symbol(symbol: str, universe: str = "nifty500") -> dict:
    detail = book.symbol_detail(symbol.upper(), _uid(universe))
    if detail is None:
        raise HTTPException(status_code=404, detail=f"{symbol} is not in the latest screen")
    return detail


@app.get("/api/basket")
def basket(universe: str = "nifty500") -> dict:
    return book.basket(_uid(universe))


@app.get("/api/swing")
def swing(universe: str = "nifty500") -> dict:
    from swing_screen import swing_board

    return swing_board(_uid(universe))


class PaperBuy(BaseModel):
    symbol: str
    universe: str = "nifty500"
    setup: str = "10pct"


class PaperSell(BaseModel):
    id: str


class PaperSettings(BaseModel):
    starting_capital: float | None = None
    risk_pct: float | None = None
    max_weight: float | None = None


def _paper(call):
    try:
        return call()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/paper")
def paper() -> dict:
    import paper_book

    return paper_book.snapshot()


@app.get("/api/paper/quote")
def paper_quote(symbol: str, universe: str = "nifty500", setup: str = "10pct") -> dict:
    import paper_book

    return _paper(lambda: paper_book.plan_buy(symbol, _uid(universe), setup))


@app.post("/api/paper/buy")
def paper_buy(body: PaperBuy) -> dict:
    import paper_book

    return _paper(lambda: paper_book.buy(body.symbol, _uid(body.universe), body.setup))


@app.post("/api/paper/sell")
def paper_sell(body: PaperSell) -> dict:
    import paper_book

    return _paper(lambda: paper_book.sell(body.id))


@app.post("/api/paper/settings")
def paper_settings(body: PaperSettings) -> dict:
    import paper_book

    return _paper(
        lambda: paper_book.update_settings(body.starting_capital, body.risk_pct, body.max_weight)
    )
