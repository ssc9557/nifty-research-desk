"""
Nifty 500 research screener: stocks where ~10% in 2-4 weeks is historically
plausible AND current technical setup leans constructive.

Research only — not financial advice.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_ta as ta
import yfinance as yf

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent
LIST_CSV = ROOT / "ind_nifty500list.csv"
OUT_CSV = ROOT / "candidates_ranked.csv"
OUT_JSON = ROOT / "screen_summary.json"
OUT_TOP = ROOT / "top_candidates.json"

# ~6 months daily history is enough for ATR/ADX + hit-rate stats
LOOKBACK = "9mo"
HORIZON_DAYS = (10, 20)  # ~2 and ~4 trading weeks
TARGET = 0.10


def load_universe(list_csv: Path | None = None) -> pd.DataFrame:
    df = pd.read_csv(list_csv or LIST_CSV)
    df["yf"] = df["Symbol"].astype(str).str.strip() + ".NS"
    # yfinance quirks for a few NSE symbols
    remap = {
        "M&M.NS": "M&M.NS",
        "L&TFH.NS": "L&TFH.NS",
    }
    df["yf"] = df["yf"].replace(remap)
    return df


def _flatten_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    d = frame.copy()
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = [str(c[0]).lower() for c in d.columns]
    else:
        d.columns = [str(c).lower() for c in d.columns]
    return d


def download_batch(tickers: list[str]) -> dict[str, pd.DataFrame]:
    data = yf.download(
        tickers,
        period=LOOKBACK,
        interval="1d",
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )
    out: dict[str, pd.DataFrame] = {}
    if data is None or len(data) == 0:
        return out
    if len(tickers) == 1:
        t = tickers[0]
        d = _flatten_ohlcv(data)
        if "close" not in d.columns:
            return out
        d = d.dropna(subset=["close"])
        if len(d) >= 60:
            out[t] = d
        return out

    # MultiIndex columns: (ticker, OHLCV) when group_by="ticker"
    level0 = data.columns.get_level_values(0)
    for t in tickers:
        try:
            if t not in level0:
                continue
            d = _flatten_ohlcv(data[t])
            if "close" not in d.columns:
                continue
            d = d.dropna(subset=["close"])
            if len(d) < 60:
                continue
            out[t] = d
        except Exception:
            continue
    return out


def forward_hit_rate(close: pd.Series, horizon: int, target: float = TARGET) -> float:
    """Fraction of days where max close over next `horizon` days >= +target."""
    fut_max = close.iloc[::-1].rolling(horizon, min_periods=horizon).max().iloc[::-1].shift(-1)
    # align: for each day i, max of close[i+1 : i+horizon]
    fwd = pd.Series(index=close.index, dtype=float)
    arr = close.values
    n = len(arr)
    hits = []
    for i in range(n - horizon):
        mx = arr[i + 1 : i + 1 + horizon].max()
        hits.append(mx / arr[i] - 1.0 >= target)
    return float(np.mean(hits)) if hits else np.nan


def realized_upside_p50(close: pd.Series, horizon: int) -> float:
    """Median of max upside over next horizon days."""
    arr = close.values
    ups = []
    for i in range(len(arr) - horizon):
        ups.append(arr[i + 1 : i + 1 + horizon].max() / arr[i] - 1.0)
    return float(np.median(ups)) if ups else np.nan


def score_symbol(symbol: str, industry: str, company: str, df: pd.DataFrame) -> dict | None:
    d = df.copy()
    d = d.dropna(subset=["open", "high", "low", "close", "volume"])
    d = d[d["volume"] > 0]
    if len(d) < 80:
        return None

    close = d["close"]
    high = d["high"]
    low = d["low"]
    vol = d["volume"]

    # Indicators
    rsi = ta.rsi(close, length=14)
    macd = ta.macd(close, fast=12, slow=26, signal=9)
    adx = ta.adx(high, low, close, length=14)
    atr = ta.atr(high, low, close, length=14)
    ema20 = ta.ema(close, length=20)
    ema50 = ta.ema(close, length=50)
    bb = ta.bbands(close, length=20, std=2.0)
    roc10 = ta.roc(close, length=10)
    roc20 = ta.roc(close, length=20)
    mfi = ta.mfi(high, low, close, vol, length=14)
    obv = ta.obv(close, vol)

    last = d.index[-1]
    px = float(close.iloc[-1])
    atr_v = float(atr.iloc[-1]) if atr is not None and pd.notna(atr.iloc[-1]) else np.nan
    atr_pct = atr_v / px if px else np.nan

    # Historical feasibility of +10% in 2w / 4w
    hit_10d = forward_hit_rate(close, 10)
    hit_20d = forward_hit_rate(close, 20)
    med_up_10 = realized_upside_p50(close, 10)
    med_up_20 = realized_upside_p50(close, 20)

    # Expected move over ~15 trading days from ATR (rough)
    # 1-day ATR * sqrt(15)
    exp_move_15d = atr_pct * np.sqrt(15) if pd.notna(atr_pct) else np.nan

    rsi_v = float(rsi.iloc[-1]) if rsi is not None and pd.notna(rsi.iloc[-1]) else np.nan

    def _col(frame: pd.DataFrame | None, prefix: str) -> float:
        if frame is None:
            return np.nan
        cols = [c for c in frame.columns if str(c).startswith(prefix)]
        if not cols:
            return np.nan
        v = frame[cols[0]].iloc[-1]
        return float(v) if pd.notna(v) else np.nan

    adx_v = _col(adx, "ADX_")
    macdh = _col(macd, "MACDh_")
    macdline = _col(macd, "MACD_")
    # MACDs_ is signal; avoid matching MACD_ / MACDh_
    signal = np.nan
    if macd is not None:
        sig_cols = [c for c in macd.columns if str(c).startswith("MACDs_")]
        if sig_cols:
            sv = macd[sig_cols[0]].iloc[-1]
            signal = float(sv) if pd.notna(sv) else np.nan
    e20 = float(ema20.iloc[-1]) if ema20 is not None else np.nan
    e50 = float(ema50.iloc[-1]) if ema50 is not None else np.nan
    roc10_v = float(roc10.iloc[-1]) if roc10 is not None else np.nan
    roc20_v = float(roc20.iloc[-1]) if roc20 is not None else np.nan
    mfi_v = float(mfi.iloc[-1]) if mfi is not None else np.nan

    vol_sma20 = float(vol.rolling(20).mean().iloc[-1])
    vol_ratio = float(vol.iloc[-1] / vol_sma20) if vol_sma20 else np.nan

    # BB width percentile (squeeze = low) — column names vary by pandas-ta version
    if bb is not None and len(bb.columns) >= 3:
        bbl = bb[[c for c in bb.columns if c.startswith("BBL_")][0]]
        bbm = bb[[c for c in bb.columns if c.startswith("BBM_")][0]]
        bbu = bb[[c for c in bb.columns if c.startswith("BBU_")][0]]
        width = (bbu - bbl) / bbm
        bb_pct = float(width.rank(pct=True).iloc[-1])
        denom = float(bbu.iloc[-1] - bbl.iloc[-1])
        bb_pos = float((px - bbl.iloc[-1]) / denom) if denom else np.nan
    else:
        bb_pct, bb_pos = np.nan, np.nan

    # OBV slope (10d)
    if obv is not None and len(obv) >= 10:
        obv_slope = float(obv.iloc[-1] - obv.iloc[-10])
    else:
        obv_slope = np.nan

    # Distance from 52w high (approx from available window)
    hi52 = float(high.max())
    dist_52w = px / hi52 - 1.0

    # Recent return
    ret_5d = float(close.iloc[-1] / close.iloc[-6] - 1) if len(close) > 6 else np.nan
    ret_20d = float(close.iloc[-1] / close.iloc[-21] - 1) if len(close) > 21 else np.nan

    # Risk: stop candidate = min(EMA20, recent swing low 10d) style
    swing_low = float(low.iloc[-10:].min())
    stop_ema = e20 * 0.985 if pd.notna(e20) else swing_low
    stop = max(min(swing_low, stop_ema), px - 2.5 * atr_v) if pd.notna(atr_v) else swing_low
    risk_pct = (px - stop) / px if px > stop else np.nan
    reward_pct = TARGET
    rr = reward_pct / risk_pct if risk_pct and risk_pct > 0 else np.nan

    # --- Scoring ---
    score = 0.0
    reasons = []

    # Feasibility (must be able to move 10%)
    if pd.notna(exp_move_15d) and exp_move_15d >= 0.08:
        score += 15
        reasons.append(f"ATR15d~{exp_move_15d*100:.1f}%")
    elif pd.notna(exp_move_15d) and exp_move_15d >= 0.06:
        score += 8
        reasons.append(f"ATR15d~{exp_move_15d*100:.1f}%")
    else:
        score -= 10  # too quiet for 10% swing

    if pd.notna(hit_20d) and hit_20d >= 0.25:
        score += 20
        reasons.append(f"hit20={hit_20d*100:.0f}%")
    elif pd.notna(hit_20d) and hit_20d >= 0.15:
        score += 10
        reasons.append(f"hit20={hit_20d*100:.0f}%")
    else:
        score -= 5

    if pd.notna(hit_10d) and hit_10d >= 0.15:
        score += 10
        reasons.append(f"hit10={hit_10d*100:.0f}%")

    # Trend structure
    if pd.notna(e20) and pd.notna(e50) and px > e20 > e50:
        score += 15
        reasons.append("EMA stack bull")
    elif pd.notna(e20) and px > e20:
        score += 6
        reasons.append("above EMA20")

    if pd.notna(adx_v) and adx_v >= 25:
        score += 10
        reasons.append(f"ADX={adx_v:.0f}")
    elif pd.notna(adx_v) and adx_v >= 20:
        score += 5

    # Momentum sweet spot (room to run, not exhausted)
    if pd.notna(rsi_v):
        if 48 <= rsi_v <= 68:
            score += 12
            reasons.append(f"RSI={rsi_v:.0f}")
        elif 40 <= rsi_v < 48:
            score += 6
            reasons.append(f"RSI={rsi_v:.0f} recover")
        elif rsi_v > 75:
            score -= 12
            reasons.append("RSI overbought")
        elif rsi_v < 35:
            score -= 5
            reasons.append("RSI weak")

    if pd.notna(macdh) and macdh > 0 and pd.notna(macdline) and macdline > signal:
        score += 10
        reasons.append("MACD bull")
    elif pd.notna(macdh) and macdh > 0:
        score += 4

    if pd.notna(roc10_v) and roc10_v > 0:
        score += 5
    if pd.notna(roc20_v) and 2 <= roc20_v <= 18:
        score += 8
        reasons.append(f"ROC20={roc20_v:.1f}%")
    elif pd.notna(roc20_v) and roc20_v > 25:
        score -= 8
        reasons.append("extended ROC")

    # Volume / flow
    if pd.notna(vol_ratio) and vol_ratio >= 1.3:
        score += 8
        reasons.append(f"volx={vol_ratio:.1f}")
    if pd.notna(mfi_v) and 45 <= mfi_v <= 70:
        score += 5
    if pd.notna(obv_slope) and obv_slope > 0:
        score += 5
        reasons.append("OBV up")

    # Squeeze / breakout context
    if pd.notna(bb_pct) and bb_pct <= 0.25 and pd.notna(bb_pos) and bb_pos >= 0.6:
        score += 10
        reasons.append("BB squeeze break")
    elif pd.notna(bb_pct) and bb_pct <= 0.20:
        score += 4
        reasons.append("BB squeeze")

    # Near highs but not blow-off (constructive)
    if pd.notna(dist_52w) and -0.12 <= dist_52w <= -0.01:
        score += 6
        reasons.append("near 52w high")
    elif pd.notna(dist_52w) and dist_52w > -0.01:
        score += 3

    # Risk/reward for 10% target
    if pd.notna(rr) and rr >= 2.0:
        score += 12
        reasons.append(f"RR={rr:.1f}")
    elif pd.notna(rr) and rr >= 1.5:
        score += 6
        reasons.append(f"RR={rr:.1f}")
    elif pd.notna(rr) and rr < 1.0:
        score -= 8

    # Liquidity proxy: avg daily turnover
    adv = float((close * vol).rolling(20).mean().iloc[-1])

    return {
        "symbol": symbol,
        "yf": symbol + ".NS" if not symbol.endswith(".NS") else symbol,
        "company": company,
        "industry": industry,
        "asof": str(last.date()),
        "price": round(px, 2),
        "score": round(score, 1),
        "atr_pct": round(atr_pct * 100, 2) if pd.notna(atr_pct) else None,
        "exp_move_15d_pct": round(float(exp_move_15d) * 100, 2) if pd.notna(exp_move_15d) else None,
        "hit_rate_10d_10pct": round(hit_10d, 3) if pd.notna(hit_10d) else None,
        "hit_rate_20d_10pct": round(hit_20d, 3) if pd.notna(hit_20d) else None,
        "median_upside_10d": round(med_up_10, 4) if pd.notna(med_up_10) else None,
        "median_upside_20d": round(med_up_20, 4) if pd.notna(med_up_20) else None,
        "rsi14": round(rsi_v, 1) if pd.notna(rsi_v) else None,
        "adx14": round(adx_v, 1) if pd.notna(adx_v) else None,
        "macd_hist": round(macdh, 3) if pd.notna(macdh) else None,
        "ema20": round(e20, 2) if pd.notna(e20) else None,
        "ema50": round(e50, 2) if pd.notna(e50) else None,
        "roc10": round(roc10_v, 2) if pd.notna(roc10_v) else None,
        "roc20": round(roc20_v, 2) if pd.notna(roc20_v) else None,
        "mfi14": round(mfi_v, 1) if pd.notna(mfi_v) else None,
        "vol_ratio": round(vol_ratio, 2) if pd.notna(vol_ratio) else None,
        "bb_width_pctile": round(bb_pct, 2) if pd.notna(bb_pct) else None,
        "dist_52w_high_pct": round(dist_52w * 100, 2) if pd.notna(dist_52w) else None,
        "ret_5d_pct": round(ret_5d * 100, 2) if pd.notna(ret_5d) else None,
        "ret_20d_pct": round(ret_20d * 100, 2) if pd.notna(ret_20d) else None,
        "stop_hint": round(stop, 2),
        "risk_pct": round(risk_pct * 100, 2) if pd.notna(risk_pct) else None,
        "rr_to_10pct": round(rr, 2) if pd.notna(rr) else None,
        "adv_inr": round(adv, 0),
        "reasons": "; ".join(reasons),
    }


def run_screen(progress_cb=None, universe: str = "nifty500") -> dict:
    """Download, score, and write the shared research cache.

    progress_cb receives dicts with state, chunk, total, and message.
    """
    from research_book import fetch_benchmark, save_book, save_ohlcv
    from universes import resolve

    spec = resolve(universe)

    def report(**info) -> None:
        if progress_cb:
            info.setdefault("universe", spec.id)
            progress_cb(info)

    uni = load_universe(spec.list_csv)
    tickers = uni["yf"].tolist()
    chunk = 80
    nchunks = max(1, (len(tickers) + chunk - 1) // chunk)
    frames: dict[str, pd.DataFrame] = {}
    for i in range(0, len(tickers), chunk):
        part = tickers[i : i + chunk]
        idx = i // chunk + 1
        report(
            state="running",
            chunk=idx,
            total=nchunks,
            message=f"{spec.label}: downloading chunk {idx}/{nchunks} ({len(part)} names)",
        )
        try:
            frames.update(download_batch(part))
        except Exception as exc:
            report(
                state="running",
                chunk=idx,
                total=nchunks,
                message=f"Chunk {idx} failed ({exc}); continuing",
            )

    report(state="running", chunk=nchunks, total=nchunks, message="Saving price cache")
    save_ohlcv(frames, universe)
    closes = {t.replace(".NS", ""): d["close"] for t, d in frames.items() if "close" in d.columns}
    close_df = pd.DataFrame(closes)
    close_df.to_csv(spec.folder / "closes_cache.csv")

    rows = []
    errors = []
    meta = uni.set_index("yf")
    total = max(len(frames), 1)
    for n, (t, d) in enumerate(frames.items(), start=1):
        if n == 1 or n % 50 == 0 or n == len(frames):
            report(
                state="running",
                chunk=nchunks,
                total=nchunks,
                message=f"{spec.label}: scoring {n}/{total}",
            )
        try:
            m = meta.loc[t]
            sym = str(m["Symbol"])
            row = score_symbol(sym, str(m["Industry"]), str(m["Company Name"]), d)
            if row:
                rows.append(row)
        except Exception as exc:
            errors.append({"ticker": t, "error": f"{type(exc).__name__}: {exc}"})

    if not rows:
        raise RuntimeError("No symbols scored")

    res = pd.DataFrame(rows).sort_values("score", ascending=False)
    res.to_csv(spec.folder / "candidates_ranked.csv", index=False)

    short = res[
        (res["score"] >= 55)
        & (res["hit_rate_20d_10pct"] >= 0.12)
        & (res["exp_move_15d_pct"] >= 6.0)
        & (res["rsi14"].between(40, 72))
        & (res["rr_to_10pct"] >= 1.2)
        & (res["adv_inr"] >= 5e7)
    ].copy()
    short["ind_rank"] = short.groupby("industry")["score"].rank(ascending=False, method="first")
    diversified = short[short["ind_rank"] <= 2].sort_values("score", ascending=False)
    top = diversified.head(25)
    top_records = json.loads(top.drop(columns=["ind_rank"], errors="ignore").to_json(orient="records"))
    (spec.folder / "top_candidates.json").write_text(json.dumps(top_records, indent=2), encoding="utf-8")

    asof = str(res["asof"].mode().iloc[0]) if len(res) else None
    summary = {
        "asof": asof,
        "universe_downloaded": len(frames),
        "universe_listed": len(tickers),
        "scored": len(res),
        "score_errors": len(errors),
        "shortlist_n": int(len(short)),
        "top_n": len(top_records),
        "median_hit_rate_20d": float(res["hit_rate_20d_10pct"].median()),
        "pct_stocks_hit20_ge_15": float((res["hit_rate_20d_10pct"] >= 0.15).mean()),
        "top_symbols": [r["symbol"] for r in top_records[:15]],
        "universe": spec.id,
        "label": spec.label,
        "note": "Research screen only. Past hit rates != future returns. Not advice.",
    }
    (spec.folder / "screen_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    report(state="running", chunk=nchunks, total=nchunks, message=f"{spec.label}: benchmark and risk book")
    benchmark = None
    try:
        benchmark = fetch_benchmark(universe)
    except Exception:
        benchmark = None
    save_book(res, close_df, top_records, benchmark, asof, universe)
    stale_board = spec.folder / "swing_board.json"
    if stale_board.exists():
        stale_board.unlink()
    try:
        from cache_store import sync

        sync()
    except Exception:
        pass
    report(state="done", chunk=nchunks, total=nchunks, message="Screen complete", asof=asof)
    return summary


def main():
    def _print(info: dict) -> None:
        print(info.get("message", info))

    summary = run_screen(_print)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
