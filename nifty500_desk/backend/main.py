"""Local research API for the Nifty 500 desk. Binds to localhost only. No orders."""
from __future__ import annotations

import sys
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

from viewer import LIMITS, current_viewer, paper_book_id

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

WEB = (Path(__file__).resolve().parents[2] / "web").resolve()


_store_ready = False
_store_lock = threading.Lock()


def _ensure_store() -> None:
    global _store_ready
    if _store_ready:
        return
    research = Path(__file__).resolve().parents[2] / "nifty500_swing_research"
    if str(research) not in sys.path:
        sys.path.insert(0, str(research))
    from db import ensure_schema
    from cache_store import restore

    with _store_lock:
        if _store_ready:
            return
        ensure_schema()
        restore()
        _store_ready = True


@app.on_event("startup")
def _restore_published_store() -> None:
    try:
        _ensure_store()
    except Exception as exc:
        print(f"published store startup failed: {type(exc).__name__}", flush=True)


def _needs_published_store(path: str) -> bool:
    return path.startswith("/api/") and path != "/api/health"


@app.middleware("http")
async def _retry_published_store(request: Request, call_next):
    if _needs_published_store(request.url.path) and not _store_ready:
        try:
            await run_in_threadpool(_ensure_store)
        except Exception as exc:
            print(f"published store retry failed: {type(exc).__name__}", flush=True)
            return JSONResponse(
                {"detail": "The published store is not ready yet"},
                status_code=503,
            )
    return await call_next(request)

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


def _symbol(symbol: str) -> str:
    import re

    cleaned = symbol.upper().strip()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.&-]{0,19}", cleaned):
        raise HTTPException(status_code=400, detail="Enter a valid NSE symbol")
    return cleaned


def _paper_response(payload: dict) -> JSONResponse:
    return JSONResponse(payload, headers={"cache-control": "private, no-store"})


def _bind_paper(request: Request) -> dict:
    import paper_book

    viewer = current_viewer(request)
    paper_book.set_book_id(paper_book_id(viewer))
    return viewer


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
def start_screen(request: Request, universe: str = "nifty500") -> dict:
    current_viewer(request)
    LIMITS.check("screen", 2, 60)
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
    cleaned = _symbol(symbol)
    detail = book.symbol_detail(cleaned, _uid(universe))
    if detail is None:
        raise HTTPException(status_code=404, detail=f"{cleaned} is not in the latest screen")
    return detail


@app.get("/api/symbol/{symbol}/analysis")
def symbol_analysis(request: Request, symbol: str, universe: str = "nifty500") -> dict:
    from symbol_analysis import analyze_symbol

    current_viewer(request)
    LIMITS.check("symbol-analysis", 20, 60)
    try:
        return analyze_symbol(_symbol(symbol), _uid(universe))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/basket")
def basket(universe: str = "nifty500") -> dict:
    return book.basket(_uid(universe))


@app.get("/api/swing")
def swing(universe: str = "nifty500") -> dict:
    from swing_screen import swing_board

    return swing_board(_uid(universe))


class WatchlistTiming(BaseModel):
    symbols: list[str] = []
    text: str = ""
    universe: str = "nifty500"
    refresh: bool = True


@app.post("/api/watchlist/timing")
def watchlist_timing(request: Request, body: WatchlistTiming) -> dict:
    from watchlist_timing import analyze_watchlist

    _bind_paper(request)
    LIMITS.check("watchlist", 6, 60)
    try:
        return analyze_watchlist(body.symbols, body.text, _uid(body.universe), body.refresh)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/watchlist/sample")
def watchlist_sample() -> dict:
    from watchlist_timing import sample_csv

    return {"filename": "watchlist-sample.csv", "csv": sample_csv()}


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
def paper(request: Request) -> JSONResponse:
    import paper_book

    _bind_paper(request)
    return _paper_response(paper_book.snapshot())


@app.get("/api/paper/quote")
def paper_quote(request: Request, symbol: str, universe: str = "nifty500", setup: str = "10pct") -> JSONResponse:
    import paper_book

    _bind_paper(request)
    return _paper_response(_paper(lambda: paper_book.plan_buy(_symbol(symbol), _uid(universe), setup)))


@app.post("/api/paper/buy")
def paper_buy(request: Request, body: PaperBuy) -> JSONResponse:
    import paper_book

    _bind_paper(request)
    LIMITS.check("paper-write", 20, 60)
    return _paper_response(_paper(lambda: paper_book.buy(_symbol(body.symbol), _uid(body.universe), body.setup)))


@app.post("/api/paper/sell")
def paper_sell(request: Request, body: PaperSell) -> JSONResponse:
    import paper_book

    _bind_paper(request)
    LIMITS.check("paper-write", 20, 60)
    return _paper_response(_paper(lambda: paper_book.sell(body.id)))


@app.post("/api/paper/settings")
def paper_settings(request: Request, body: PaperSettings) -> JSONResponse:
    import paper_book

    _bind_paper(request)
    LIMITS.check("paper-write", 20, 60)
    return _paper_response(
        _paper(lambda: paper_book.update_settings(body.starting_capital, body.risk_pct, body.max_weight))
    )


_sector_lock = threading.Lock()
_sector_job = {
    "state": "idle",
    "done": 0,
    "total": 0,
    "message": "Idle",
    "sector": None,
    "universe": None,
    "error": None,
}


def _sector_status() -> dict:
    with _sector_lock:
        return dict(_sector_job)


def _sector_update(**info) -> None:
    with _sector_lock:
        _sector_job.update(info)


def _refresh_sector(universe: str, sector: str) -> None:
    import sector_fundamentals

    try:
        result = sector_fundamentals.refresh_sector(
            universe,
            sector,
            lambda **info: _sector_update(**info, state="running", sector=sector, universe=universe, error=None),
        )
        _sector_update(
            state="done",
            done=result["total"],
            total=result["total"],
            message=f"Loaded {result['loaded']} of {result['total']}",
            sector=sector,
            universe=universe,
            error=None,
        )
    except Exception as exc:
        _sector_update(state="error", message="Fundamentals failed", error=str(exc), sector=sector, universe=universe)


@app.get("/api/sectors")
def sectors(universe: str = "nifty500") -> dict:
    import sector_fundamentals

    uid = _uid(universe)
    return {"universe": uid, "sectors": sector_fundamentals.list_sectors(uid)}


@app.get("/api/sectors/board")
def sector_board(universe: str = "nifty500", sector: str = "") -> dict:
    import sector_fundamentals

    uid = _uid(universe)
    if not sector.strip():
        raise HTTPException(status_code=400, detail="Pick a sector")
    try:
        return sector_fundamentals.board(uid, sector)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/sectors/status")
def sector_status() -> dict:
    return _sector_status()


@app.post("/api/sectors/refresh")
def sector_refresh(request: Request, universe: str = "nifty500", sector: str = "") -> dict:
    import sector_fundamentals

    current_viewer(request)
    LIMITS.check("sector-refresh", 2, 60)
    uid = _uid(universe)
    if not sector.strip():
        raise HTTPException(status_code=400, detail="Pick a sector")
    try:
        sector_fundamentals.sector_members(uid, sector)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    with _sector_lock:
        if _sector_job["state"] == "running":
            raise HTTPException(status_code=409, detail="A fundamentals refresh is already running")
        _sector_job.update(
            {
                "state": "running",
                "done": 0,
                "total": 0,
                "message": "Starting fundamentals",
                "sector": sector.strip(),
                "universe": uid,
                "error": None,
            }
        )
    threading.Thread(target=_refresh_sector, args=(uid, sector.strip()), daemon=True).start()
    return _sector_status()


if (WEB / "assets").exists():
    app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


def _spa_file(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="Not found")
    index = WEB / "index.html"
    candidate = (WEB / full_path).resolve() if full_path else index
    if full_path and (candidate == WEB or WEB in candidate.parents) and candidate.is_file():
        return FileResponse(candidate)
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="The desk UI has not been built")


@app.get("/")
def spa_root():
    return _spa_file("")


@app.get("/{full_path:path}")
def spa(full_path: str):
    return _spa_file(full_path)
