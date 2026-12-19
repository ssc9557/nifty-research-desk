"""Full daily technical analysis for one NSE name.

Uses the cached OHLCV from the last screen, with a Yahoo fallback.
Research only. Does not place trades.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pandas_ta as ta

from research_book import DISCLAIMER, annotate, fetch_symbol_ohlcv, load_ohlcv, load_ranked


def _last(series: pd.Series | None) -> float | None:
    if series is None or len(series) == 0:
        return None
    value = series.iloc[-1]
    if pd.isna(value):
        return None
    return float(value)


def _col(frame: pd.DataFrame | None, prefix: str) -> float | None:
    if frame is None:
        return None
    cols = [c for c in frame.columns if str(c).startswith(prefix)]
    if not cols:
        return None
    value = frame[cols[0]].iloc[-1]
    if pd.isna(value):
        return None
    return float(value)


def _round(value: float | None, digits: int = 2) -> float | None:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return None
    return round(float(value), digits)


def _load_frame(symbol: str, universe: str) -> pd.DataFrame | None:
    frames = load_ohlcv(universe)
    df = frames.get(symbol)
    if df is None or len(df) < 60:
        df = fetch_symbol_ohlcv(symbol, universe)
    if df is None or len(df) < 60:
        return None
    work = df.sort_index().copy()
    need = ["open", "high", "low", "close", "volume"]
    if any(col not in work.columns for col in need):
        return None
    work = work.dropna(subset=need)
    work = work[work["volume"] > 0]
    return work if len(work) >= 60 else None


def _screen_row(symbol: str, universe: str) -> dict | None:
    ranked = annotate(load_ranked(universe))
    if ranked.empty:
        return None
    hit = ranked[ranked["symbol"] == symbol]
    if hit.empty:
        return None
    return hit.iloc[0].to_dict()


def analyze_symbol(symbol: str, universe: str = "nifty500") -> dict:
    symbol = symbol.upper().strip()
    frame = _load_frame(symbol, universe)
    if frame is None:
        raise ValueError(f"Not enough daily bars for {symbol}. Run a screen or pick another name.")

    close = frame["close"]
    high = frame["high"]
    low = frame["low"]
    volume = frame["volume"]
    px = float(close.iloc[-1])
    asof = str(pd.Timestamp(frame.index[-1]).date())

    ema20 = ta.ema(close, length=20)
    ema50 = ta.ema(close, length=50)
    ema200 = ta.ema(close, length=200) if len(close) >= 200 else None
    rsi = ta.rsi(close, length=14)
    macd = ta.macd(close, fast=12, slow=26, signal=9)
    adx = ta.adx(high, low, close, length=14)
    atr = ta.atr(high, low, close, length=14)
    bb = ta.bbands(close, length=20, std=2.0)
    roc20 = ta.roc(close, length=20)
    stoch = ta.stoch(high, low, close, k=14, d=3, smooth_k=3)
    mfi = ta.mfi(high, low, close, volume, length=14)
    obv = ta.obv(close, volume)

    e20 = _last(ema20)
    e50 = _last(ema50)
    e200 = _last(ema200)
    rsi_v = _last(rsi)
    adx_v = _col(adx, "ADX_")
    plus_di = _col(adx, "DMP_")
    minus_di = _col(adx, "DMN_")
    macd_line = _col(macd, "MACD_")
    macd_signal = None
    if macd is not None:
        sig_cols = [c for c in macd.columns if str(c).startswith("MACDs_")]
        if sig_cols:
            sv = macd[sig_cols[0]].iloc[-1]
            macd_signal = float(sv) if pd.notna(sv) else None
    macd_hist = _col(macd, "MACDh_")
    atr_v = _last(atr)
    atr_pct = (atr_v / px * 100) if atr_v and px else None
    roc20_v = _last(roc20)
    mfi_v = _last(mfi)
    stoch_k = _col(stoch, "STOCHk_")
    stoch_d = _col(stoch, "STOCHd_")

    vol_sma20 = float(volume.rolling(20).mean().iloc[-1])
    vol_ratio = float(volume.iloc[-1] / vol_sma20) if vol_sma20 else None
    obv_slope = None
    if obv is not None and len(obv) >= 10:
        obv_slope = float(obv.iloc[-1] - obv.iloc[-10])

    bb_pos = None
    bb_width_pctile = None
    bbl = bbm = bbu = None
    if bb is not None and len(bb.columns) >= 3:
        bbl_s = bb[[c for c in bb.columns if str(c).startswith("BBL_")][0]]
        bbm_s = bb[[c for c in bb.columns if str(c).startswith("BBM_")][0]]
        bbu_s = bb[[c for c in bb.columns if str(c).startswith("BBU_")][0]]
        bbl, bbm, bbu = _last(bbl_s), _last(bbm_s), _last(bbu_s)
        if bbl is not None and bbu is not None and bbu > bbl:
            bb_pos = (px - bbl) / (bbu - bbl)
        width = (bbu_s - bbl_s) / bbm_s
        bb_width_pctile = float(width.rank(pct=True).iloc[-1]) if len(width.dropna()) else None

    hi52 = float(high.max())
    lo52 = float(low.min())
    dist_52w_high = (px / hi52 - 1.0) * 100 if hi52 else None
    dist_52w_low = (px / lo52 - 1.0) * 100 if lo52 else None

    # 10% screen stop formula (same as score_symbol)
    swing_low_10 = float(low.iloc[-10:].min())
    stop_ema = e20 * 0.985 if e20 is not None else swing_low_10
    screen_stop = min(swing_low_10, stop_ema)
    if atr_v is not None:
        screen_stop = max(screen_stop, px - 2.5 * atr_v)
    screen_target = px * 1.10
    screen_risk = (px - screen_stop) / px * 100 if px > screen_stop else None
    screen_rr = (0.10 / ((px - screen_stop) / px)) if px > screen_stop else None

    # Swing stop formula
    swing_low_8 = float(low.iloc[-8:].min())
    swing_risk = (px - swing_low_8) / px * 100 if px > swing_low_8 else None
    swing_target = px + 2 * (px - swing_low_8) if px > swing_low_8 else None
    swing_rr = 2.0 if swing_target is not None else None

    support = float(low.iloc[-20:].min())
    resistance = float(high.iloc[-20:].max())

    ret_5d = float(close.iloc[-1] / close.iloc[-6] - 1) * 100 if len(close) > 6 else None
    ret_20d = float(close.iloc[-1] / close.iloc[-21] - 1) * 100 if len(close) > 21 else None

    # Structure reading
    bullets: list[str] = []
    score = 0

    if e20 is not None and e50 is not None and px > e20 > e50:
        score += 2
        bullets.append("Price is above EMA20 and EMA20 is above EMA50 — daily uptrend stack is intact.")
        trend = "uptrend"
    elif e20 is not None and e50 is not None and px < e20 < e50:
        score -= 2
        bullets.append("Price is below EMA20 and EMA20 is below EMA50 — daily downtrend stack.")
        trend = "downtrend"
    elif e20 is not None and px > e20:
        score += 1
        bullets.append("Price is above EMA20, but the full EMA20 > EMA50 stack is not clean.")
        trend = "mixed"
    else:
        score -= 1
        bullets.append("Price is under EMA20 — short-term trend is soft.")
        trend = "mixed"

    if e200 is not None:
        if px > e200:
            score += 1
            bullets.append("Price is above EMA200 — longer-term bias is still up.")
        else:
            score -= 1
            bullets.append("Price is below EMA200 — longer-term bias is soft.")

    if adx_v is not None:
        if adx_v >= 25:
            score += 1
            bullets.append(f"ADX {adx_v:.0f} shows a trending tape.")
        elif adx_v < 18:
            score -= 1
            bullets.append(f"ADX {adx_v:.0f} is low — more range than trend.")

    if plus_di is not None and minus_di is not None:
        if plus_di > minus_di:
            bullets.append(f"+DI ({plus_di:.0f}) is above −DI ({minus_di:.0f}).")
        else:
            score -= 1
            bullets.append(f"−DI ({minus_di:.0f}) is above +DI ({plus_di:.0f}).")

    if rsi_v is not None:
        if 48 <= rsi_v <= 68:
            score += 1
            bullets.append(f"RSI {rsi_v:.0f} sits in a constructive working band.")
            momentum = "constructive"
        elif rsi_v > 75:
            score -= 1
            bullets.append(f"RSI {rsi_v:.0f} is stretched — chase risk is high.")
            momentum = "overbought"
        elif rsi_v < 35:
            score -= 1
            bullets.append(f"RSI {rsi_v:.0f} is weak.")
            momentum = "oversold"
        elif 40 <= rsi_v < 48:
            bullets.append(f"RSI {rsi_v:.0f} is recovering but not yet strong.")
            momentum = "recovering"
        else:
            bullets.append(f"RSI {rsi_v:.0f}.")
            momentum = "neutral"
    else:
        momentum = "unknown"

    if macd_hist is not None and macd_line is not None and macd_signal is not None:
        if macd_hist > 0 and macd_line > macd_signal:
            score += 1
            bullets.append("MACD is above its signal with a positive histogram.")
        elif macd_hist > 0:
            bullets.append("MACD histogram is rising, but the line is not cleanly above the signal.")
        else:
            score -= 1
            bullets.append("MACD histogram is negative.")

    if roc20_v is not None:
        if 3 <= roc20_v <= 18:
            score += 1
            bullets.append(f"20-session return {roc20_v:.1f}% is in a workable swing band.")
        elif roc20_v > 25:
            score -= 1
            bullets.append(f"20-session return {roc20_v:.1f}% is extended.")
        elif roc20_v < 0:
            score -= 1
            bullets.append(f"20-session return {roc20_v:.1f}% is negative.")

    if vol_ratio is not None and vol_ratio >= 1.3:
        score += 1
        bullets.append(f"Volume is {vol_ratio:.1f}× the 20-day average.")
    if obv_slope is not None and obv_slope > 0:
        bullets.append("OBV has risen over the last 10 sessions.")
    elif obv_slope is not None and obv_slope < 0:
        bullets.append("OBV has fallen over the last 10 sessions.")

    if bb_width_pctile is not None and bb_width_pctile <= 0.20:
        bullets.append("Bollinger bands are compressed — a squeeze is in play.")
    if bb_pos is not None:
        if bb_pos >= 0.85:
            bullets.append("Price is near the upper Bollinger band.")
        elif bb_pos <= 0.15:
            bullets.append("Price is near the lower Bollinger band.")

    if screen_risk is not None and screen_risk > 7:
        bullets.append(f"10% screen stop is wide at {screen_risk:.1f}% of price.")
    if swing_risk is not None:
        if 1.5 <= swing_risk <= 6:
            score += 1
            bullets.append(f"Swing stop under the 8-session low risks {swing_risk:.1f}% — inside the desk’s 1.5–6% band.")
        else:
            bullets.append(f"Swing stop under the 8-session low risks {swing_risk:.1f}% — outside the 1.5–6% swing gate.")

    if score >= 4:
        verdict = "Constructive"
        bias = "bullish"
    elif score <= -2:
        verdict = "Weak / defensive"
        bias = "bearish"
    else:
        verdict = "Mixed"
        bias = "neutral"

    screen = _screen_row(symbol, universe)
    company = None
    industry = None
    screen_bits = None
    if screen:
        company = screen.get("company")
        industry = screen.get("industry")
        screen_bits = {
            "score": _round(float(screen["score"]), 1) if pd.notna(screen.get("score")) else None,
            "a_tier": bool(screen.get("a_tier")),
            "hit_rate_20d_10pct": _round(float(screen["hit_rate_20d_10pct"]), 3)
            if pd.notna(screen.get("hit_rate_20d_10pct"))
            else None,
            "exp_move_15d_pct": _round(float(screen["exp_move_15d_pct"]), 2)
            if pd.notna(screen.get("exp_move_15d_pct"))
            else None,
            "stop_hint": _round(float(screen["stop_hint"]), 2) if pd.notna(screen.get("stop_hint")) else None,
            "rr_to_10pct": _round(float(screen["rr_to_10pct"]), 2) if pd.notna(screen.get("rr_to_10pct")) else None,
            "reasons": screen.get("reasons"),
        }

    return {
        "symbol": symbol,
        "company": company,
        "industry": industry,
        "universe": universe,
        "asof": asof,
        "price": _round(px, 2),
        "verdict": verdict,
        "bias": bias,
        "trend": trend,
        "momentum": momentum,
        "bullets": bullets,
        "trend_block": {
            "ema20": _round(e20, 2),
            "ema50": _round(e50, 2),
            "ema200": _round(e200, 2),
            "above_ema20": bool(e20 is not None and px > e20),
            "above_ema50": bool(e50 is not None and px > e50),
            "above_ema200": bool(e200 is not None and px > e200) if e200 is not None else None,
            "ema_stack_bull": bool(e20 is not None and e50 is not None and px > e20 > e50),
            "adx14": _round(adx_v, 1),
            "plus_di": _round(plus_di, 1),
            "minus_di": _round(minus_di, 1),
            "dist_ema20_pct": _round((px / e20 - 1) * 100, 2) if e20 else None,
            "dist_ema50_pct": _round((px / e50 - 1) * 100, 2) if e50 else None,
        },
        "momentum_block": {
            "rsi14": _round(rsi_v, 1),
            "macd": _round(macd_line, 3),
            "macd_signal": _round(macd_signal, 3),
            "macd_hist": _round(macd_hist, 3),
            "roc20": _round(roc20_v, 2),
            "stoch_k": _round(stoch_k, 1),
            "stoch_d": _round(stoch_d, 1),
            "mfi14": _round(mfi_v, 1),
            "ret_5d_pct": _round(ret_5d, 2),
            "ret_20d_pct": _round(ret_20d, 2),
        },
        "volatility_block": {
            "atr14": _round(atr_v, 2),
            "atr_pct": _round(atr_pct, 2),
            "bb_lower": _round(bbl, 2),
            "bb_mid": _round(bbm, 2),
            "bb_upper": _round(bbu, 2),
            "bb_pos": _round(bb_pos, 2),
            "bb_width_pctile": _round(bb_width_pctile, 2),
            "dist_52w_high_pct": _round(dist_52w_high, 2),
            "dist_52w_low_pct": _round(dist_52w_low, 2) if lo52 else None,
            "high_52w": _round(hi52, 2),
            "low_52w": _round(lo52, 2),
        },
        "volume_block": {
            "vol_ratio": _round(vol_ratio, 2),
            "obv_slope_10d": _round(obv_slope, 0) if obv_slope is not None else None,
            "mfi14": _round(mfi_v, 1),
        },
        "levels": {
            "support_20d": _round(support, 2),
            "resistance_20d": _round(resistance, 2),
            "screen_stop": _round(screen_stop, 2),
            "screen_target_10pct": _round(screen_target, 2),
            "screen_risk_pct": _round(screen_risk, 2),
            "screen_rr": _round(screen_rr, 2),
            "swing_stop": _round(swing_low_8, 2),
            "swing_target_2r": _round(swing_target, 2),
            "swing_risk_pct": _round(swing_risk, 2),
            "swing_rr": swing_rr,
            "stop_method": (
                "10% screen stop = max(min(10-day low, EMA20×0.985), price − 2.5×ATR14). "
                "Swing stop = lowest low of the last 8 sessions; target = 2R."
            ),
        },
        "screen": screen_bits,
        "disclaimer": DISCLAIMER,
    }
