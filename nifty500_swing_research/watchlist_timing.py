"""Watchlist upload timing for daily NSE names.

Parses a user watchlist and labels each name with a research buy, wait,
hold, trim, or sell window from the last daily close. Does not place trades.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import date

import numpy as np
import pandas as pd
import pandas_ta as ta

from research_book import DISCLAIMER, fetch_benchmark, fetch_symbol_ohlcv, load_nifty, load_ohlcv
from swing_screen import _eval_symbol, _nifty_trend_ok
from universes import all_universes, resolve

MAX_NAMES = 40
SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9.&-]{0,19}$")
HEADER_HINTS = {
    "SYMBOL",
    "TICKER",
    "NSE SYMBOL",
    "NSESYMBOL",
    "INSTRUMENT",
    "SCRIP",
    "STOCK",
    "NAME",
    "CODE",
}
SKIP_TOKENS = HEADER_HINTS | {
    "EQ",
    "BE",
    "BZ",
    "NSE",
    "BSE",
    "QTY",
    "QUANTITY",
    "AVG",
    "PRICE",
    "LTP",
    "ISIN",
    "SERIES",
    "EXCHANGE",
    "COMPANY",
    "INDUSTRY",
}

RULES = [
    "Timing uses the last completed daily close. The next cash session is the action window, not an intraday clock.",
    "Buy window: the swing pullback rules pass, or a constructive 10% setup is still close to EMA20.",
    "Wait for pullback: the uptrend is intact, but price or RSI is extended. The buy zone is about 1% under to 4% above EMA20.",
    "Sell window, if you hold: last close is through the stop, a paper target is hit, or the daily trend has broken.",
    "Trim: RSI above 75 or a 20-day return above 25%. Do not open a new long in that tape.",
    "A name outside the last screen is still timed if daily bars can be loaded.",
]

ACTION_ORDER = {
    "sell_window": 0,
    "trim": 1,
    "buy_window": 2,
    "hold": 3,
    "wait_pullback": 4,
    "wait_setup": 5,
    "no_data": 6,
}


def _round(value: float | None, digits: int = 2) -> float | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return round(float(value), digits)


def _last(series: pd.Series | None) -> float | None:
    if series is None or len(series) == 0:
        return None
    value = series.iloc[-1]
    if pd.isna(value):
        return None
    return float(value)


def _col(frame: pd.DataFrame | None, prefix: str) -> pd.Series | None:
    if frame is None:
        return None
    cols = [c for c in frame.columns if str(c).startswith(prefix)]
    if not cols:
        return None
    return frame[cols[0]]


def normalize_symbol(raw: str) -> str | None:
    text = (raw or "").strip().upper()
    if not text:
        return None
    text = text.replace("NSE:", "").replace("BSE:", "").replace(".NS", "").replace(".BO", "")
    text = text.split()[0] if text.split() else text
    text = text.strip("\"'`")
    if text in SKIP_TOKENS or not SYMBOL_RE.match(text):
        return None
    if text.replace(".", "").replace("-", "").isdigit():
        return None
    return text


def parse_watchlist_text(text: str) -> list[str]:
    """Extract NSE symbols from CSV, TSV, or one-ticker-per-line text."""
    if not text or not str(text).strip():
        return []
    blob = str(text).replace("\ufeff", "").strip()
    sample = blob[:2048]
    dialect = csv.excel
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
    except csv.Error:
        dialect = csv.excel
    rows = list(csv.reader(io.StringIO(blob), dialect))
    if not rows:
        rows = [[part] for part in re.split(r"[\s,;|]+", blob) if part]

    header_idx = None
    for i, cell in enumerate(rows[0]):
        if cell.strip().upper().replace("_", " ") in HEADER_HINTS:
            header_idx = i
            break
    start = 1 if header_idx is not None or any(
        token.strip().upper().replace("_", " ") in HEADER_HINTS for token in rows[0]
    ) else 0
    if header_idx is None and start == 1:
        header_idx = 0

    found: list[str] = []
    seen: set[str] = set()
    for row in rows[start:]:
        cells = [row[header_idx]] if header_idx is not None and header_idx < len(row) else row
        if header_idx is None:
            cells = row
        picked = None
        for cell in cells:
            picked = normalize_symbol(cell)
            if picked:
                break
        if picked and picked not in seen:
            seen.add(picked)
            found.append(picked)
    if not found:
        for token in re.split(r"[\s,;|]+", blob):
            picked = normalize_symbol(token)
            if picked and picked not in seen:
                seen.add(picked)
                found.append(picked)
    return found


def name_index() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for spec in all_universes():
        if not spec.list_csv.exists():
            continue
        frame = pd.read_csv(spec.list_csv)
        for rec in frame.to_dict(orient="records"):
            symbol = str(rec.get("Symbol") or "").upper()
            if not symbol or symbol in out:
                continue
            out[symbol] = {
                "company": str(rec.get("Company Name") or symbol),
                "industry": str(rec.get("Industry") or ""),
                "listed_universe": spec.id,
            }
    return out


def _clean_frame(df: pd.DataFrame | None) -> pd.DataFrame | None:
    if df is None or len(df) == 0:
        return None
    work = df.sort_index().copy()
    need = ["open", "high", "low", "close", "volume"]
    if any(col not in work.columns for col in need):
        return None
    work = work.dropna(subset=need)
    work = work[work["volume"] > 0]
    return work if len(work) >= 60 else None


def _stale(df: pd.DataFrame) -> bool:
    last = pd.Timestamp(df.index[-1]).date()
    return (date.today() - last).days > 3


def _cached_frame(symbol: str, universe: str) -> pd.DataFrame | None:
    frames = load_ohlcv(universe)
    hit = _clean_frame(frames.get(symbol))
    if hit is not None:
        return hit
    for spec in all_universes():
        if spec.id == universe:
            continue
        other = _clean_frame(load_ohlcv(spec.id).get(symbol))
        if other is not None:
            return other
    return None


def load_timing_frame(symbol: str, universe: str, refresh: bool = True) -> pd.DataFrame | None:
    cached = _cached_frame(symbol, universe)
    if cached is not None and not (refresh and _stale(cached)):
        return cached
    fetched = fetch_symbol_ohlcv(symbol, universe)
    cleaned = _clean_frame(fetched)
    if cleaned is not None:
        return cleaned
    return cached


def _paper_opens() -> dict[str, dict]:
    try:
        import paper_book

        opens = paper_book.snapshot().get("open") or []
    except Exception:
        return {}
    held: dict[str, dict] = {}
    for trade in opens:
        symbol = str(trade.get("symbol") or "").upper()
        if symbol and symbol not in held:
            held[symbol] = trade
    return held


def _regime_ok(universe: str) -> bool | None:
    flag = _nifty_trend_ok(universe)
    if flag is not None:
        return flag
    close = load_nifty(universe)
    if close is None or len(close) < 50:
        close = fetch_benchmark(universe)
    if close is None or len(close) < 50:
        return None
    ema50 = float(close.ewm(span=50, adjust=False).mean().iloc[-1])
    return bool(float(close.iloc[-1]) > ema50)


def evaluate_frame(
    symbol: str,
    frame: pd.DataFrame,
    *,
    regime_ok: bool | None = None,
    held: dict | None = None,
    meta: dict | None = None,
) -> dict:
    work = _clean_frame(frame)
    info = meta or {}
    base = {
        "symbol": symbol,
        "company": info.get("company") or symbol,
        "industry": info.get("industry") or "",
        "listed_universe": info.get("listed_universe"),
        "held": bool(held),
        "paper_id": held.get("id") if held else None,
        "action": "no_data",
        "action_label": "No data",
        "when": "Daily bars are missing, so no buy or sell window can be timed.",
        "error": None,
    }
    if work is None:
        base["error"] = "Need at least 60 clean daily bars"
        return base

    close = work["close"]
    high = work["high"]
    low = work["low"]
    volume = work["volume"]
    px = float(close.iloc[-1])
    asof = str(pd.Timestamp(work.index[-1]).date())

    ema20 = ta.ema(close, length=20)
    ema50 = ta.ema(close, length=50)
    rsi = ta.rsi(close, length=14)
    macd = ta.macd(close, fast=12, slow=26, signal=9)
    adx = ta.adx(high, low, close, length=14)
    atr = ta.atr(high, low, close, length=14)
    roc20 = ta.roc(close, length=20)

    e20 = _last(ema20)
    e50 = _last(ema50)
    rsi_v = _last(rsi)
    atr_v = _last(atr)
    roc_v = _last(roc20)
    adx_s = _col(adx, "ADX_")
    hist_s = _col(macd, "MACDh_")
    adx_v = _last(adx_s)
    hist_v = _last(hist_s)
    hist_prev = float(hist_s.iloc[-2]) if hist_s is not None and len(hist_s) >= 2 and pd.notna(hist_s.iloc[-2]) else None

    if any(v is None for v in (e20, e50, rsi_v, atr_v, adx_v, hist_v)):
        base.update({"asof": asof, "price": _round(px), "error": "Indicators did not settle on this history"})
        return base

    dist = px / e20 - 1.0
    swing_low = float(low.iloc[-8:].min())
    swing_low_10 = float(low.iloc[-10:].min())
    screen_stop = min(swing_low_10, e20 * 0.985)
    screen_stop = max(screen_stop, px - 2.5 * atr_v)
    stop = float(held["stop"]) if held and held.get("stop") is not None else swing_low
    target = float(held["target"]) if held and held.get("target") is not None else (px + 2 * (px - swing_low) if px > swing_low else px * 1.10)
    buy_low = e20 * 0.99
    buy_high = e20 * 1.04
    adv = float((close * volume).rolling(20).mean().iloc[-1])
    uptrend = px > e20 > e50
    downtrend = px < e20 < e50
    macd_up = hist_prev is not None and hist_v > hist_prev
    swing_row, swing_stage = _eval_symbol(symbol, work)
    constructive = bool(
        uptrend
        and adx_v >= 20
        and 48 <= rsi_v <= 68
        and roc_v is not None
        and 3 <= roc_v <= 18
        and hist_v > 0
        and dist <= 0.04
        and px > screen_stop
        and ((px - screen_stop) / px) <= 0.07
        and np.isfinite(adv)
        and adv >= 5e7
    )
    stretched = rsi_v > 75 or (roc_v is not None and roc_v > 25) or (dist > 0.08 and rsi_v > 70)
    stop_hit = px <= stop or px <= swing_low
    target_hit = bool(held and held.get("target") is not None and px >= float(held["target"]))
    trend_broken = downtrend or (px < e50 and rsi_v < 40) or (px < e20 and hist_v < 0 and (hist_prev is None or hist_v < hist_prev) and rsi_v < 45)

    action = "wait_setup"
    label = "Wait"
    when = "No clean buy or sell trigger on the last daily close. Recheck after the next session."
    reasons: list[str] = []

    if held and (stop_hit or target_hit or trend_broken):
        action = "sell_window"
        label = "Sell window"
        if target_hit:
            when = (
                f"If this paper long is still open, the last close {px:.2f} is at or through the "
                f"{float(held['target']):.2f} target. The sell window is the next session."
            )
            reasons.append("Paper target reached on the last close.")
        elif stop_hit:
            when = (
                f"If you hold, the last close {px:.2f} is through the stop {stop:.2f}. "
                "Time to sell is the next session; do not wait for a bounce to repair the stop."
            )
            reasons.append("Last close is at or under the stop.")
        else:
            when = (
                f"If you hold, the daily trend has broken (close {px:.2f}, EMA20 {e20:.2f}, EMA50 {e50:.2f}). "
                "Time to sell is the next session while that break is intact."
            )
            reasons.append("Daily uptrend stack has failed.")
    elif (not held) and (stop_hit or downtrend or trend_broken):
        action = "wait_setup"
        label = "No long yet"
        when = (
            f"Not a buy. Last close {px:.2f} is weak versus the stop {stop:.2f} or the EMA stack. "
            "Wait for a later daily close back above EMA20 with MACD turning up."
        )
        reasons.append("Breakdown or stop breach — skip new longs until structure repairs.")
    elif stretched:
        if held:
            action = "trim"
            label = "Trim / sell strength"
            when = (
                f"If you hold, the tape is stretched (RSI {rsi_v:.0f}"
                + (f", 20-day {roc_v:.1f}%" if roc_v is not None else "")
                + f"). Time to trim is while price is extended; trail the rest under EMA20 {e20:.2f}."
            )
        else:
            action = "wait_pullback"
            label = "Wait for pullback"
            when = (
                f"Do not chase. Time to buy is after a daily close back into {buy_low:.2f}–{buy_high:.2f} "
                f"(EMA20 band) with RSI cooling toward 50. Last close is {px:.2f}."
            )
        reasons.append("Price or momentum is extended versus the desk’s chase filters.")
    elif swing_row or constructive:
        if regime_ok is False:
            action = "wait_setup"
            label = "Wait on index"
            when = (
                "The name’s daily setup is close, but the benchmark is below its 50-day average. "
                "Wait for the index to reclaim EMA50 before treating this as a buy window."
            )
            reasons.append("Index filter: benchmark is under EMA50.")
        elif held:
            action = "hold"
            label = "Hold"
            when = (
                f"Already held and the last close still supports the long. Hold while price stays above "
                f"{stop:.2f}. Next review is the following daily close."
            )
            reasons.append("Open paper long with the setup still intact.")
        else:
            action = "buy_window"
            label = "Buy window"
            setup = "swing pullback" if swing_row else "constructive 10% swing"
            when = (
                f"Last close {asof} qualifies as a {setup}. The buy window is the next cash session "
                f"if the open still holds {buy_low:.2f}–{buy_high:.2f}. Skip a gap through the stop {stop:.2f}."
            )
            reasons.append("Daily buy rules passed on the last close.")
            if swing_row:
                reasons.append(f"Swing trigger: {swing_row.get('macd_turn')}.")
    elif held and px > e20 and not stretched:
        action = "hold"
        label = "Hold"
        when = (
            f"No exit trigger on the last close. Hold while price stays above stop {stop:.2f} and EMA20 {e20:.2f}. "
            f"A daily close through the stop is the sell window. Target in view: {target:.2f}."
        )
        reasons.append("Open position, trend still above EMA20, stop not hit.")
    elif uptrend and (dist > 0.04 or rsi_v > 58 or not macd_up):
        action = "wait_pullback"
        label = "Wait for pullback"
        missing = []
        if dist > 0.04:
            missing.append(f"price is {dist * 100:.1f}% above EMA20")
        if rsi_v > 58:
            missing.append(f"RSI {rsi_v:.0f} is above the 40–58 pullback band")
        if not macd_up:
            missing.append("MACD histogram is not turning up")
        when = (
            "Uptrend is intact, but it is not the buy bar yet. Time to buy is a later daily close "
            f"back in {buy_low:.2f}–{buy_high:.2f} with RSI 40–58 and MACD turning up. "
            + ("Now: " + "; ".join(missing) + "." if missing else "")
        )
        reasons.extend(missing or ["Waiting for the pullback trigger."])
    else:
        missing = []
        if not (px > e20 > e50):
            missing.append("EMA20/EMA50 uptrend stack is not in place")
        if adx_v < 20:
            missing.append(f"ADX {adx_v:.0f} is under 20")
        if not (40 <= rsi_v <= 58):
            missing.append(f"RSI {rsi_v:.0f} is outside 40–58")
        if roc_v is None or not (0 <= roc_v <= 15):
            missing.append("20-day return is outside 0–15%")
        if not macd_up:
            missing.append("MACD histogram is not rising")
        if swing_stage and swing_stage != "pass":
            missing.append(f"swing screen stopped at {swing_stage}")
        action = "wait_setup"
        label = "Wait for setup"
        when = (
            "Not a buy window on this close. Recheck after later sessions once the missing gates repair: "
            + "; ".join(missing[:4])
            + "."
        )
        reasons.extend(missing)

    reasons.append(f"Buy zone {buy_low:.2f}–{buy_high:.2f}. Stop {stop:.2f}. Working target {target:.2f}.")
    if regime_ok is True:
        reasons.append("Benchmark is above its 50-day average.")
    elif regime_ok is False:
        reasons.append("Benchmark is below its 50-day average.")

    return {
        "symbol": symbol,
        "company": info.get("company") or symbol,
        "industry": info.get("industry") or "",
        "listed_universe": info.get("listed_universe"),
        "asof": asof,
        "price": _round(px),
        "action": action,
        "action_label": label,
        "when": when,
        "held": bool(held),
        "paper_id": held.get("id") if held else None,
        "ema20": _round(e20),
        "ema50": _round(e50),
        "rsi14": _round(rsi_v, 1),
        "adx14": _round(adx_v, 1),
        "roc20": _round(roc_v, 2) if roc_v is not None else None,
        "dist_ema20_pct": _round(dist * 100, 2),
        "macd_hist": _round(hist_v, 3),
        "buy_zone_low": _round(buy_low),
        "buy_zone_high": _round(buy_high),
        "stop": _round(stop),
        "target": _round(target),
        "screen_stop": _round(screen_stop),
        "adv_inr": _round(adv, 0) if np.isfinite(adv) else None,
        "swing_pass": bool(swing_row),
        "constructive": constructive,
        "regime_ok": regime_ok,
        "reasons": reasons,
        "error": None,
        "horizon": "10–20 sessions",
    }


def analyze_watchlist(
    symbols: list[str] | None = None,
    text: str | None = None,
    universe: str = "nifty500",
    refresh: bool = True,
) -> dict:
    spec = resolve(universe)
    parsed = parse_watchlist_text(text or "")
    extra = []
    for item in symbols or []:
        picked = normalize_symbol(str(item))
        if picked:
            extra.append(picked)
    ordered: list[str] = []
    seen: set[str] = set()
    for symbol in extra + parsed:
        if symbol not in seen:
            seen.add(symbol)
            ordered.append(symbol)
    skipped = ordered[MAX_NAMES:]
    ordered = ordered[:MAX_NAMES]
    if not ordered:
        raise ValueError("No NSE symbols found. Upload a CSV or paste tickers such as RELIANCE, TCS.")

    names = name_index()
    held_map = _paper_opens()
    regime_ok = _regime_ok(spec.id)
    rows = []
    asof_dates: list[str] = []
    for symbol in ordered:
        meta = names.get(symbol) or {"company": symbol, "industry": "", "listed_universe": None}
        try:
            frame = load_timing_frame(symbol, spec.id, refresh=refresh)
            row = evaluate_frame(
                symbol,
                frame if frame is not None else pd.DataFrame(),
                regime_ok=regime_ok,
                held=held_map.get(symbol),
                meta=meta,
            )
        except Exception as exc:
            row = {
                "symbol": symbol,
                "company": meta.get("company") or symbol,
                "industry": meta.get("industry") or "",
                "listed_universe": meta.get("listed_universe"),
                "action": "no_data",
                "action_label": "No data",
                "when": "Could not load daily bars for this ticker.",
                "held": symbol in held_map,
                "error": str(exc),
                "reasons": [],
            }
        if row.get("asof"):
            asof_dates.append(str(row["asof"]))
        rows.append(row)

    rows.sort(key=lambda item: (ACTION_ORDER.get(item.get("action") or "no_data", 9), item["symbol"]))
    counts = {key: 0 for key in ACTION_ORDER}
    for row in rows:
        counts[row.get("action") or "no_data"] = counts.get(row.get("action") or "no_data", 0) + 1
    return {
        "universe": spec.id,
        "asof": max(asof_dates) if asof_dates else None,
        "regime_ok": regime_ok,
        "count": len(rows),
        "skipped": skipped,
        "counts": counts,
        "rules": RULES,
        "rows": rows,
        "disclaimer": DISCLAIMER + " Timing windows are research labels from daily bars, not trade instructions.",
    }


def sample_csv() -> str:
    return "Symbol\nRELIANCE\nTCS\nINFY\nHDFCBANK\nSBIN\n"
