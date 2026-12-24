"""Sector membership and Yahoo Finance fundamentals for the research desk.

Sector names are the NSE industry on the official constituent list. Figures are
research inputs, not advice, and they are cached locally after a refresh.
"""
from __future__ import annotations

import csv
import json
import threading
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime, timezone
from typing import Callable

from universes import resolve

FIGURE_KEYS = (
    "price",
    "market_cap",
    "revenue",
    "net_profit",
    "ebitda",
    "ebitda_basis",
    "eps",
    "trailing_pe",
    "forward_pe",
    "price_to_book",
    "ev_ebitda",
    "roe",
    "profit_margin",
    "operating_margin",
    "revenue_growth",
    "earnings_growth",
    "debt_to_equity",
    "dividend_yield",
    "revenue_basis",
    "profit_basis",
)

DISCLAIMER = (
    "Sector membership is the NSE industry on the index constituent list. "
    "Revenue, profit, and ratios come from Yahoo Finance: trailing twelve months "
    "when Yahoo provides them, otherwise the latest annual statement. If trailing "
    "EBITDA is below trailing profit and the latest annual EBITDA is much larger, "
    "that annual figure is shown and marked FY. A negative "
    "profit is a loss. Past figures are not a forecast. This is not financial advice."
)

_file_lock = threading.Lock()
_FETCH_TIMEOUT_S = 45


def _num(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _round(value: float | None, digits: int) -> float | None:
    if value is None:
        return None
    return round(value, digits)


def _pct(value) -> float | None:
    """Yahoo quote margins and growth rates are decimals (0.068 means 6.8%)."""
    number = _num(value)
    if number is None:
        return None
    return round(number * 100, 2)


def _cache_path(universe: str):
    return resolve(universe).folder / "sector_fundamentals.json"


def _read_cache(universe: str) -> dict:
    path = _cache_path(universe)
    from cache_io import LOCK

    with LOCK:
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}


def _write_cache(universe: str, data: dict) -> None:
    path = _cache_path(universe)
    from cache_io import LOCK, write_bytes

    with LOCK:
        write_bytes(path, json.dumps(data, indent=2).encode("utf-8"))


def _members(universe: str) -> list[dict]:
    spec = resolve(universe)
    rows: list[dict] = []
    with spec.list_csv.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            symbol = (row.get("Symbol") or "").strip()
            company = (row.get("Company Name") or "").strip()
            sector = (row.get("Industry") or "").strip()
            if not symbol or not sector:
                continue
            rows.append({"symbol": symbol, "company": company, "sector": sector})
    return rows


def list_sectors(universe: str) -> list[dict]:
    cache = _read_cache(universe)
    counts: dict[str, int] = {}
    loaded: dict[str, int] = {}
    for row in _members(universe):
        counts[row["sector"]] = counts.get(row["sector"], 0) + 1
        hit = cache.get(row["symbol"]) if isinstance(cache.get(row["symbol"]), dict) else {}
        if _has_figures(hit):
            loaded[row["sector"]] = loaded.get(row["sector"], 0) + 1
    return [
        {"sector": name, "count": counts[name], "loaded": loaded.get(name, 0)}
        for name in sorted(counts)
    ]


def sector_members(universe: str, sector: str) -> list[dict]:
    name = sector.strip()
    rows = [row for row in _members(universe) if row["sector"] == name]
    if rows:
        return rows
    known = ", ".join(item["sector"] for item in list_sectors(universe))
    raise KeyError(f"Unknown sector '{sector}'. Use one of: {known}")


def _has_figures(hit: dict | None) -> bool:
    if not hit:
        return False
    return any(hit.get(key) is not None for key in ("revenue", "net_profit", "trailing_pe", "market_cap", "price"))


def blank_figures(error: str | None = None) -> dict:
    row = {key: None for key in FIGURE_KEYS}
    row["error"] = error
    return row


def _statement_value(frame, names: tuple[str, ...]) -> float | None:
    if frame is None or getattr(frame, "empty", True):
        return None
    index = list(getattr(frame, "index", []))
    for name in names:
        if name not in index:
            continue
        series = frame.loc[name]
        values = series.to_numpy().ravel().tolist() if hasattr(series, "to_numpy") else list(series)
        for value in values:
            number = _num(value)
            if number is not None:
                return number
    return None


def annual_from_frame(frame) -> dict:
    return {
        "revenue": _statement_value(frame, ("Total Revenue",)),
        "net_profit": _statement_value(frame, ("Net Income", "Net Income Common Stockholders")),
        "ebitda": _statement_value(frame, ("EBITDA", "Normalized EBITDA")),
    }


def _choose_ebitda(quote: float | None, annual: float | None, net_profit: float | None) -> tuple[float | None, str | None]:
    """Prefer the filed EBITDA when Yahoo's quote figure is below trailing profit.

    Some NSE quotes publish a stub EBITDA that is smaller than net profit while the
    latest annual statement is several times larger. EV/EBITDA is then recomputed
    from enterprise value so the multiple matches the figure on the row.
    """
    if annual is not None and quote is not None and net_profit is not None and net_profit > 0:
        if quote < net_profit and annual > quote * 5:
            return annual, "annual"
    if quote is not None:
        return quote, "ttm"
    if annual is not None:
        return annual, "annual"
    return None, None


def _ev_ebitda(ebitda: float | None, basis: str | None, enterprise_value: float | None, quote_multiple: float | None) -> float | None:
    if basis == "annual" and ebitda not in (None, 0) and enterprise_value is not None:
        return round(enterprise_value / ebitda, 2)
    if quote_multiple is None or quote_multiple <= 0:
        return None
    return round(quote_multiple, 2)


def fundamentals_from_quote(info: dict, annual: dict | None = None, market_cap: float | None = None) -> dict:
    """Map a Yahoo quote payload onto the desk's fundamental fields.

    Ratios that Yahoo reports as decimals are stored as percentages.
    debtToEquity is Yahoo's percent-style figure (44.3 means a 0.443 ratio).
    dividendYield from current Yahoo quotes is already a percent (0.43 means 0.43%).
    """
    annual = annual or {}
    row = blank_figures()
    info = info or {}

    price = _num(info.get("currentPrice"))
    if price is None:
        price = _num(info.get("regularMarketPrice"))
    row["price"] = _round(price, 2)

    cap = _num(market_cap)
    if cap is None:
        cap = _num(info.get("marketCap"))
    row["market_cap"] = _round(cap, 0)

    revenue = _num(info.get("totalRevenue"))
    if revenue is not None:
        row["revenue"] = _round(revenue, 0)
        row["revenue_basis"] = "ttm"
    elif annual.get("revenue") is not None:
        row["revenue"] = _round(_num(annual.get("revenue")), 0)
        row["revenue_basis"] = "annual"

    profit = _num(info.get("netIncomeToCommon"))
    if profit is not None:
        row["net_profit"] = _round(profit, 0)
        row["profit_basis"] = "ttm"
    elif annual.get("net_profit") is not None:
        row["net_profit"] = _round(_num(annual.get("net_profit")), 0)
        row["profit_basis"] = "annual"

    ebitda, ebitda_basis = _choose_ebitda(
        _num(info.get("ebitda")),
        _num(annual.get("ebitda")),
        row["net_profit"],
    )
    row["ebitda"] = _round(ebitda, 0)
    row["ebitda_basis"] = ebitda_basis
    row["eps"] = _round(_num(info.get("trailingEps")), 2)

    trailing = _num(info.get("trailingPE"))
    forward = _num(info.get("forwardPE"))
    row["trailing_pe"] = _round(trailing, 2) if trailing and trailing > 0 else None
    row["forward_pe"] = _round(forward, 2) if forward and forward > 0 else None
    row["price_to_book"] = _round(_num(info.get("priceToBook")), 2)
    row["ev_ebitda"] = _ev_ebitda(
        ebitda,
        ebitda_basis,
        _num(info.get("enterpriseValue")),
        _num(info.get("enterpriseToEbitda")),
    )

    row["roe"] = _pct(info.get("returnOnEquity"))
    row["profit_margin"] = _pct(info.get("profitMargins"))
    row["operating_margin"] = _pct(info.get("operatingMargins"))
    row["revenue_growth"] = _pct(info.get("revenueGrowth"))
    growth = info.get("earningsGrowth")
    if _num(growth) is None:
        growth = info.get("earningsQuarterlyGrowth")
    row["earnings_growth"] = _pct(growth)

    debt = _num(info.get("debtToEquity"))
    row["debt_to_equity"] = _round(debt / 100, 3) if debt is not None else None
    row["dividend_yield"] = _round(_num(info.get("dividendYield")), 2)
    return row


def _run_timed(fn: Callable, seconds: int = _FETCH_TIMEOUT_S):
    pool = ThreadPoolExecutor(max_workers=1)
    future = pool.submit(fn)
    try:
        return future.result(timeout=seconds)
    except FuturesTimeout as exc:
        raise TimeoutError(f"Timed out after {seconds}s") from exc
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def fetch_symbol(symbol: str) -> dict:
    import yfinance as yf

    ticker = yf.Ticker(f"{symbol}.NS")
    try:
        info = _run_timed(lambda: ticker.get_info() if hasattr(ticker, "get_info") else ticker.info)
    except Exception as exc:
        return blank_figures(f"{symbol}: {exc}")
    if not isinstance(info, dict):
        info = {}

    quote_ebitda = _num(info.get("ebitda"))
    profit = _num(info.get("netIncomeToCommon"))
    needs_statement = (
        _num(info.get("totalRevenue")) is None
        or profit is None
        or quote_ebitda is None
        or (profit is not None and profit > 0 and quote_ebitda is not None and quote_ebitda < profit)
    )
    annual = None
    if needs_statement:
        try:
            annual = _run_timed(lambda: annual_from_frame(ticker.financials))
        except Exception:
            annual = None

    cap = _num(info.get("marketCap"))
    if cap is None:
        try:
            cap = _run_timed(lambda: _num(ticker.fast_info.market_cap))
        except Exception:
            cap = None

    row = fundamentals_from_quote(info, annual, cap)
    if not _has_figures(row):
        row["error"] = f"No fundamentals returned for {symbol}"
    return row


def board(universe: str, sector: str) -> dict:
    spec = resolve(universe)
    members = sector_members(spec.id, sector)
    cache = _read_cache(spec.id)
    rows = []
    for member in members:
        hit = cache.get(member["symbol"]) if isinstance(cache.get(member["symbol"]), dict) else {}
        figures = blank_figures()
        if hit:
            for key in (*FIGURE_KEYS, "error"):
                if key in hit:
                    figures[key] = hit.get(key)
        rows.append(
            {
                **member,
                **figures,
                "fetched_at": hit.get("fetched_at") if hit else None,
            }
        )
    loaded = sum(1 for row in rows if _has_figures(row))
    return {
        "universe": spec.id,
        "sector": sector.strip(),
        "count": len(rows),
        "loaded": loaded,
        "rows": rows,
        "disclaimer": DISCLAIMER,
    }


def refresh_sector(universe: str, sector: str, progress: Callable[..., None] | None = None) -> dict:
    spec = resolve(universe)
    members = sector_members(spec.id, sector)
    total = len(members)
    loaded = 0
    for index, member in enumerate(members, start=1):
        if progress:
            progress(done=index - 1, total=total, message=f"Fetching {member['symbol']} ({index}/{total})")
        try:
            figures = fetch_symbol(member["symbol"])
        except Exception as exc:
            figures = blank_figures(f"{member['symbol']}: {exc}")
        if _has_figures(figures):
            loaded += 1
        stored = {
            **member,
            **figures,
            "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        with _file_lock:
            data = _read_cache(spec.id)
            data[member["symbol"]] = stored
            _write_cache(spec.id, data)
        if progress:
            progress(done=index, total=total, message=f"Fetched {member['symbol']} ({index}/{total})")
    try:
        from cache_store import sync

        sync()
    except Exception:
        pass
    return {"loaded": loaded, "total": total, "sector": sector.strip(), "universe": spec.id}
