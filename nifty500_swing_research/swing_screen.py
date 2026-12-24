"""Daily trend-pullback swing screen for Nifty 500.

Long only. A name qualifies only when the trend is up, price has come back
to the 20-day average, momentum is turning up, and the pullback low gives
a stop that is 1.5% to 6% away. Target is 2R. Intended hold is 10–20 sessions.

Research only. Does not place trades.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pandas_ta as ta

from research_book import load_nifty, load_ohlcv
from universes import resolve

BASIS = (
    "Daily trend-pullback continuation. Look for longs only after price dips "
    "back to the 20-day average inside an existing uptrend. The stop sits under "
    "the pullback low. The target is twice that risk. The idea expires after 20 sessions."
)

RULES = [
    "Long only, daily bars. Intended hold is 10 to 20 sessions.",
    "Trend: close above EMA20, EMA20 above EMA50, and ADX(14) at least 20.",
    "Pullback: close between 1% under and 4% above EMA20. RSI(14) from 40 to 58. 20-day return from 0% to 15%.",
    "Trigger: today's MACD histogram is higher than yesterday's.",
    "Stop: lowest low of the last 8 sessions. Keep the idea only when that risk is 1.5% to 6% of price.",
    "Target: two times that risk (2R). If neither stop nor target is reached in 20 sessions, the setup is stale.",
    "Liquidity: 20-day average turnover at least ₹5 crore.",
]


def _col_series(frame: pd.DataFrame | None, prefix: str) -> pd.Series | None:
    if frame is None:
        return None
    cols = [c for c in frame.columns if str(c).startswith(prefix)]
    if not cols:
        return None
    return frame[cols[0]]


def _nifty_trend_ok(universe: str) -> bool | None:
    close = load_nifty(universe)
    if close is None or len(close) < 50:
        return None
    ema50 = close.ewm(span=50, adjust=False).mean().iloc[-1]
    return bool(close.iloc[-1] > ema50)


def _eval_symbol(symbol: str, df: pd.DataFrame) -> tuple[dict | None, str]:
    work = df.dropna(subset=["open", "high", "low", "close", "volume"])
    work = work[work["volume"] > 0]
    if len(work) < 60:
        return None, "bars"

    close = work["close"]
    high = work["high"]
    low = work["low"]
    volume = work["volume"]
    px = float(close.iloc[-1])
    if not px:
        return None, "bars"

    ema20 = ta.ema(close, length=20)
    ema50 = ta.ema(close, length=50)
    rsi = ta.rsi(close, length=14)
    adx = ta.adx(high, low, close, length=14)
    atr = ta.atr(high, low, close, length=14)
    macd = ta.macd(close, fast=12, slow=26, signal=9)
    if ema20 is None or ema50 is None or rsi is None or atr is None:
        return None, "bars"

    e20 = float(ema20.iloc[-1])
    e50 = float(ema50.iloc[-1])
    rsi_v = float(rsi.iloc[-1])
    atr_v = float(atr.iloc[-1])
    adx_s = _col_series(adx, "ADX_")
    hist = _col_series(macd, "MACDh_")
    if adx_s is None or hist is None or len(hist) < 2:
        return None, "bars"
    adx_v = float(adx_s.iloc[-1])
    hist_v = float(hist.iloc[-1])
    hist_prev = float(hist.iloc[-2])
    if any(np.isnan(v) for v in (e20, e50, rsi_v, atr_v, adx_v, hist_v, hist_prev)):
        return None, "bars"

    if not (px > e20 > e50 and adx_v >= 20):
        return None, "trend"

    dist = px / e20 - 1.0
    if not (-0.01 <= dist <= 0.04):
        return None, "pullback"
    if not (40 <= rsi_v <= 58):
        return None, "rsi"

    roc20 = px / float(close.iloc[-21]) - 1.0 if len(close) > 21 else np.nan
    if not (0.0 <= roc20 <= 0.15):
        return None, "roc"
    if not (hist_v > hist_prev):
        return None, "trigger"

    swing_low = float(low.iloc[-8:].min())
    if swing_low >= px:
        return None, "stop"
    risk_pct = (px - swing_low) / px
    if not (0.015 <= risk_pct <= 0.06):
        return None, "stop"

    adv = float((close * volume).rolling(20).mean().iloc[-1])
    if not np.isfinite(adv) or adv < 5e7:
        return None, "liquidity"

    fresh = hist_prev <= 0 < hist_v
    vol_ratio = float(volume.iloc[-1] / volume.rolling(20).mean().iloc[-1])
    score = 0.0
    if 25 <= adx_v <= 45:
        score += 25
    else:
        score += 12
    score += max(0.0, 20 - abs(rsi_v - 50) * 2)
    score += max(0.0, 15 - abs(dist * 100) * 4)
    score += 20 if fresh else 8
    if 0.8 <= vol_ratio <= 1.8:
        score += 10

    return {
        "symbol": symbol,
        "asof": str(pd.Timestamp(work.index[-1]).date()),
        "price": round(px, 2),
        "ema20": round(e20, 2),
        "ema50": round(e50, 2),
        "rsi14": round(rsi_v, 1),
        "adx14": round(adx_v, 1),
        "roc20": round(float(roc20) * 100, 2),
        "dist_ema20_pct": round(dist * 100, 2),
        "macd_turn": "fresh cross" if fresh else "histogram rising",
        "stop": round(swing_low, 2),
        "risk_pct": round(risk_pct * 100, 2),
        "target": round(px + 2 * (px - swing_low), 2),
        "rr": 2.0,
        "time_stop_sessions": 20,
        "adv_inr": round(adv, 0),
        "vol_ratio": round(vol_ratio, 2),
        "atr_pct": round(atr_v / px * 100, 2),
        "score": round(score, 1),
    }, "pass"


def compute_board(universe: str = "nifty500") -> dict:
    spec = resolve(universe)
    frames = load_ohlcv(universe)
    meta = pd.read_csv(spec.list_csv)
    names = meta.set_index("Symbol")
    rows = []
    funnel = {key: 0 for key in ("bars", "trend", "pullback", "rsi", "roc", "trigger", "stop", "liquidity", "pass")}
    for symbol, frame in frames.items():
        try:
            row, stage = _eval_symbol(symbol, frame)
        except Exception:
            row, stage = None, "bars"
        funnel[stage] = funnel.get(stage, 0) + 1
        if not row:
            continue
        if symbol in names.index:
            info = names.loc[symbol]
            if isinstance(info, pd.DataFrame):
                info = info.iloc[0]
            row["company"] = str(info["Company Name"])
            row["industry"] = str(info["Industry"])
        else:
            row["company"] = symbol
            row["industry"] = ""
        rows.append(row)
    rows.sort(key=lambda item: item["score"], reverse=True)
    asof = rows[0]["asof"] if rows else None
    regime_ok = _nifty_trend_ok(universe)
    return {
        "basis": BASIS,
        "rules": RULES,
        "asof": asof,
        "regime_ok": regime_ok,
        "count": len(rows),
        "scanned": len(frames),
        "funnel": funnel,
        "rows": rows,
        "universe": {"id": spec.id, "label": spec.label},
    }


def swing_board(universe: str = "nifty500") -> dict:
    """Return the swing list, recomputing when the price cache is newer."""
    spec = resolve(universe)
    ohlcv = spec.folder / "ohlcv_cache.pkl"
    board_path = spec.folder / "swing_board.json"
    empty = {
        "basis": BASIS,
        "rules": RULES,
        "asof": None,
        "regime_ok": None,
        "count": 0,
        "scanned": 0,
        "funnel": {},
        "rows": [],
        "universe": {"id": spec.id, "label": spec.label},
        "note": "Run a screen once so daily bars are cached.",
    }
    if not ohlcv.exists():
        return empty
    from cache_io import LOCK, write_bytes

    def token() -> dict | None:
        if not ohlcv.exists():
            return None
        stat = ohlcv.stat()
        return {"mtime_ns": stat.st_mtime_ns, "size": stat.st_size}

    for _ in range(3):
        with LOCK:
            current = token()
            if current is None:
                return empty
            if board_path.exists():
                try:
                    cached = json.loads(board_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    cached = None
                if isinstance(cached, dict) and cached.get("ohlcv_token") == current:
                    return cached
        board = compute_board(universe)
        board["ohlcv_token"] = current
        with LOCK:
            if token() == current:
                write_bytes(board_path, json.dumps(board).encode("utf-8"))
                return board
    board = compute_board(universe)
    latest = token()
    if latest is not None:
        board["ohlcv_token"] = latest
    return board
