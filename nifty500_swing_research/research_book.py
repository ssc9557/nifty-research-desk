"""Regime, A-tier, basket series, and symbol bars for the research desk.

Reads the files written by screen_10pct_swing. Does not place trades.
"""
from __future__ import annotations

import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
import pandas_ta as ta
import yfinance as yf

ROOT = Path(__file__).resolve().parent
RANKED_CSV = ROOT / "candidates_ranked.csv"
SUMMARY_JSON = ROOT / "screen_summary.json"
TOP_JSON = ROOT / "top_candidates.json"
REGIME_JSON = ROOT / "market_regime.json"
RISK_JSON = ROOT / "portfolio_risk_summary.json"
CLOSES_CSV = ROOT / "closes_cache.csv"
OHLCV_PKL = ROOT / "ohlcv_cache.pkl"
NIFTY_CSV = ROOT / "nifty_cache.csv"
A_TIER_CSV = ROOT / "a_tier.csv"


def _uni(universe: str = "nifty500"):
    from universes import resolve

    return resolve(universe)

DISCLAIMER = (
    "Research hypothesis only. Past hit rates are not forecasts. Not financial advice."
)
RISK_NOTES = [
    "Cap single name at 5-8% of a swing book (mid and small names can gap).",
    "Pause new ideas if the research basket drawdown from peak exceeds 10%.",
    "Daily loss circuit: -3% of the book.",
    "Prefer reward/risk of at least 1.5 to a 10% target; skip if the stop is more than 7% away.",
    "Avoid chasing RSI above 70 or ROC20 above 25%.",
]


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _records(df: pd.DataFrame) -> list[dict]:
    if df is None or df.empty:
        return []
    return json.loads(df.to_json(orient="records"))


def load_ranked(universe: str = "nifty500") -> pd.DataFrame:
    path = _uni(universe).folder / "candidates_ranked.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def a_tier_mask(df: pd.DataFrame) -> pd.Series:
    """Tighter swing list used by the desk."""
    if df.empty:
        return pd.Series(dtype=bool)
    return (
        df["score"].ge(100)
        & df["rsi14"].between(52, 66)
        & df["rr_to_10pct"].ge(1.8)
        & df["roc20"].between(3, 18)
        & df["hit_rate_20d_10pct"].ge(0.25)
        & df["exp_move_15d_pct"].ge(8)
    )


def annotate(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if out.empty:
        return out
    out["a_tier"] = a_tier_mask(out)
    return out


def save_ohlcv(frames: dict[str, pd.DataFrame], universe: str = "nifty500") -> None:
    payload: dict[str, pd.DataFrame] = {}
    for ticker, df in frames.items():
        sym = ticker.replace(".NS", "")
        cols = [c for c in ("open", "high", "low", "close", "volume") if c in df.columns]
        if len(cols) < 5:
            continue
        slim = df[cols].dropna(subset=["close"]).copy()
        slim.index = pd.to_datetime(slim.index)
        payload[sym] = slim
    path = _uni(universe).folder / "ohlcv_cache.pkl"
    from cache_io import LOCK, write_bytes

    blob = pickle.dumps(payload, protocol=pickle.HIGHEST_PROTOCOL)
    with LOCK:
        write_bytes(path, blob)


def load_ohlcv(universe: str = "nifty500") -> dict[str, pd.DataFrame]:
    path = _uni(universe).folder / "ohlcv_cache.pkl"
    from cache_io import LOCK

    with LOCK:
        if not path.exists():
            return {}
        with path.open("rb") as fh:
            data = pickle.load(fh)
        return data if isinstance(data, dict) else {}


def upsert_ohlcv(symbol: str, df: pd.DataFrame, universe: str = "nifty500") -> None:
    from cache_io import LOCK, write_bytes

    path = _uni(universe).folder / "ohlcv_cache.pkl"
    with LOCK:
        data = {}
        if path.exists():
            with path.open("rb") as fh:
                loaded = pickle.load(fh)
            if isinstance(loaded, dict):
                data = loaded
        data[symbol] = df
        write_bytes(path, pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL))


def _flatten_yf(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = [str(c[0]).lower() for c in out.columns]
    else:
        out.columns = [str(c).lower() for c in out.columns]
    return out


def fetch_symbol_ohlcv(symbol: str, universe: str = "nifty500") -> pd.DataFrame | None:
    raw = yf.download(
        f"{symbol}.NS",
        period="9mo",
        interval="1d",
        auto_adjust=True,
        progress=False,
    )
    if raw is None or raw.empty:
        return None
    df = _flatten_yf(raw)
    need = ["open", "high", "low", "close", "volume"]
    if any(c not in df.columns for c in need):
        return None
    df = df[need].dropna(subset=["close"])
    df = df[df["volume"] > 0]
    if len(df) < 40:
        return None
    df.index = pd.to_datetime(df.index)
    upsert_ohlcv(symbol, df, universe)
    return df


def fetch_benchmark(universe: str = "nifty500") -> pd.Series | None:
    spec = _uni(universe)
    raw = yf.download(spec.benchmark, period="9mo", auto_adjust=True, progress=False)
    if raw is None or raw.empty:
        return None
    df = _flatten_yf(raw)
    if "close" not in df.columns:
        return None
    close = df["close"].dropna()
    if close.empty:
        return None
    close.index = pd.to_datetime(close.index)
    close.to_csv(spec.folder / "nifty_cache.csv", header=["close"])
    return close


def load_nifty(universe: str = "nifty500") -> pd.Series | None:
    path = _uni(universe).folder / "nifty_cache.csv"
    if not path.exists():
        return None
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    col = "close" if "close" in df.columns else df.columns[0]
    return df[col].dropna()


def load_closes(universe: str = "nifty500") -> pd.DataFrame:
    path = _uni(universe).folder / "closes_cache.csv"
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path, index_col=0, parse_dates=True)


def _sharpe(returns: pd.Series, periods: int = 252) -> float:
    if returns.empty or returns.std() == 0 or pd.isna(returns.std()):
        return 0.0
    return float(returns.mean() / returns.std() * np.sqrt(periods))


def _max_dd(equity: pd.Series) -> float:
    peak = equity.cummax()
    return float(((equity - peak) / peak).min())


def _var95(returns: pd.Series) -> float:
    if returns.empty:
        return 0.0
    return float(-np.percentile(returns.dropna(), 5))


def series_payload(values: pd.Series) -> list[dict]:
    rows = []
    for ts, val in values.items():
        if pd.isna(val):
            continue
        rows.append({"date": pd.Timestamp(ts).strftime("%Y-%m-%d"), "value": round(float(val), 6)})
    return rows


def basket_frame(closes: pd.DataFrame, symbols: list[str]) -> tuple[pd.Series, pd.Series, list[str]]:
    cols = [s for s in symbols if s in closes.columns]
    if not cols:
        empty = pd.Series(dtype=float)
        return empty, empty, []
    basket = closes[cols].apply(pd.to_numeric, errors="coerce").dropna(how="all").ffill(limit=2)
    rets = basket.pct_change().dropna(how="all")
    ew = rets.mean(axis=1).dropna()
    equity = (1 + ew).cumprod()
    peak = equity.cummax()
    dd = (equity - peak) / peak
    return equity, dd, cols


def compute_regime(ranked: pd.DataFrame, nifty_close: pd.Series | None, asof: str | None) -> dict:
    regime = {
        "nifty_rsi14": None,
        "nifty_ret_20d_pct": None,
        "nifty_above_ema50": None,
        "pct_universe_ema_stack_bull": None,
        "pct_universe_rsi_48_68": None,
        "asof": asof,
    }
    if nifty_close is not None and len(nifty_close) > 50:
        rsi = ta.rsi(nifty_close, length=14)
        regime["nifty_rsi14"] = round(float(rsi.iloc[-1]), 2) if pd.notna(rsi.iloc[-1]) else None
        regime["nifty_ret_20d_pct"] = round(float(nifty_close.iloc[-1] / nifty_close.iloc[-21] - 1) * 100, 2)
        ema50 = nifty_close.ewm(span=50, adjust=False).mean().iloc[-1]
        regime["nifty_above_ema50"] = bool(nifty_close.iloc[-1] > ema50)
    if not ranked.empty and {"price", "ema20", "ema50", "rsi14"}.issubset(ranked.columns):
        regime["pct_universe_ema_stack_bull"] = float(
            ((ranked["price"] > ranked["ema20"]) & (ranked["ema20"] > ranked["ema50"])).mean()
        )
        regime["pct_universe_rsi_48_68"] = float(ranked["rsi14"].between(48, 68).mean())
    return regime


def compute_risk(
    top_records: list[dict],
    closes: pd.DataFrame,
    nifty_close: pd.Series | None,
) -> dict:
    top15 = top_records[:15]
    symbols = [r["symbol"] for r in top_records[:10]]
    equity, dd, cols = basket_frame(closes, symbols)
    metrics: dict = {
        "basket_symbols": cols,
        "basket_total_return_9mo": None,
        "basket_sharpe": None,
        "basket_max_dd": None,
        "basket_var95_daily": None,
        "nifty_total_return_9mo": None,
        "nifty_sharpe": None,
        "information_ratio": None,
        "corr_to_nifty": None,
        "avg_pairwise_corr_top10": None,
        "industry_counts": pd.Series([r.get("industry") for r in top15 if r.get("industry")]).value_counts().to_dict(),
        "median_risk_pct_top15": None,
        "median_rr_top15": None,
        "risk_notes": RISK_NOTES,
    }
    risks = [r["risk_pct"] for r in top15 if r.get("risk_pct") is not None]
    rrs = [r["rr_to_10pct"] for r in top15 if r.get("rr_to_10pct") is not None]
    if risks:
        metrics["median_risk_pct_top15"] = float(np.median(risks))
    if rrs:
        metrics["median_rr_top15"] = float(np.median(rrs))
    if not equity.empty:
        rets = equity.pct_change().dropna()
        metrics["basket_total_return_9mo"] = float(equity.iloc[-1] - 1)
        metrics["basket_sharpe"] = _sharpe(rets)
        metrics["basket_max_dd"] = _max_dd(equity)
        metrics["basket_var95_daily"] = _var95(rets)
        px = closes[cols].apply(pd.to_numeric, errors="coerce")
        pair = px.pct_change().dropna(how="all")
        if len(cols) > 1:
            corr = pair.corr()
            metrics["avg_pairwise_corr_top10"] = float(
                corr.where(~np.eye(len(cols), dtype=bool)).stack().mean()
            )
        if nifty_close is not None and len(nifty_close) > 20:
            nf = nifty_close.pct_change().dropna()
            common = rets.index.intersection(nf.index)
            if len(common) > 20:
                ew_a = rets.loc[common]
                nf_a = nf.loc[common]
                metrics["nifty_total_return_9mo"] = float((1 + nf_a).cumprod().iloc[-1] - 1)
                metrics["nifty_sharpe"] = _sharpe(nf_a)
                active = ew_a - nf_a
                if active.std() and not pd.isna(active.std()):
                    metrics["information_ratio"] = float(active.mean() / active.std() * np.sqrt(252))
                metrics["corr_to_nifty"] = float(ew_a.corr(nf_a))
    return metrics


def save_book(
    ranked: pd.DataFrame,
    closes: pd.DataFrame,
    top_records: list[dict],
    nifty_close: pd.Series | None,
    asof: str | None,
    universe: str = "nifty500",
) -> None:
    folder = _uni(universe).folder
    regime = compute_regime(ranked, nifty_close, asof)
    risk = compute_risk(top_records, closes, nifty_close)
    (folder / "market_regime.json").write_text(json.dumps(regime, indent=2), encoding="utf-8")
    (folder / "portfolio_risk_summary.json").write_text(
        json.dumps(risk, indent=2, default=_json_default), encoding="utf-8"
    )
    tier = annotate(ranked)
    tier = tier[tier["a_tier"]].drop(columns=["a_tier"])
    tier.to_csv(folder / "a_tier.csv", index=False)


def _json_default(obj):
    if isinstance(obj, (np.floating, np.integer)):
        return obj.item()
    raise TypeError(type(obj))


def crowded_tape(regime: dict | None) -> bool:
    if not regime:
        return False
    rsi = regime.get("nifty_rsi14") or 0
    ret = regime.get("nifty_ret_20d_pct") or 0
    return float(rsi) > 70 or float(ret) >= 10


def snapshot(universe: str = "nifty500") -> dict:
    spec = _uni(universe)
    ranked = annotate(load_ranked(universe))
    summary = _read_json(spec.folder / "screen_summary.json") or {}
    regime = _read_json(spec.folder / "market_regime.json")
    risk = _read_json(spec.folder / "portfolio_risk_summary.json") or {
        "risk_notes": RISK_NOTES,
        "industry_counts": {},
        "basket_symbols": [],
    }
    tier = ranked[ranked["a_tier"]] if not ranked.empty and "a_tier" in ranked.columns else ranked.iloc[0:0]
    tier = tier.sort_values("score", ascending=False) if not tier.empty else tier
    return {
        "summary": summary,
        "regime": regime,
        "risk": risk,
        "a_tier": _records(tier.head(12)),
        "a_tier_count": int(len(tier)),
        "crowded_tape": crowded_tape(regime),
        "scored": int(len(ranked)),
        "disclaimer": DISCLAIMER,
        "universe": {"id": spec.id, "label": spec.label},
    }


def candidates(universe: str = "nifty500") -> list[dict]:
    ranked = annotate(load_ranked(universe))
    if ranked.empty:
        return []
    return _records(ranked.sort_values("score", ascending=False))


def _watchlist_row(symbol: str, df: pd.DataFrame | None) -> dict:
    from watchlist_timing import name_index

    meta = name_index().get(symbol) or {}
    price = None
    asof = None
    stop = None
    if df is not None and len(df) >= 8:
        work = df.sort_index()
        price = round(float(work["close"].iloc[-1]), 2)
        asof = str(pd.Timestamp(work.index[-1]).date())
        stop = round(float(work["low"].iloc[-8:].min()), 2)
    return {
        "symbol": symbol,
        "company": meta.get("company") or symbol,
        "industry": meta.get("industry") or "",
        "asof": asof,
        "price": price,
        "score": None,
        "exp_move_15d_pct": None,
        "hit_rate_20d_10pct": None,
        "rsi14": None,
        "adx14": None,
        "roc20": None,
        "vol_ratio": None,
        "stop_hint": stop,
        "risk_pct": round((price - stop) / price * 100, 2) if price and stop and price > stop else None,
        "rr_to_10pct": None,
        "adv_inr": None,
        "reasons": "Loaded from the watchlist. This name was not in the latest ranked screen.",
        "a_tier": False,
        "ema20": None,
        "ema50": None,
        "dist_52w_high_pct": None,
    }


def symbol_detail(symbol: str, universe: str = "nifty500") -> dict | None:
    ranked = annotate(load_ranked(universe))
    row = None
    if not ranked.empty:
        hit = ranked[ranked["symbol"] == symbol]
        if not hit.empty:
            row = json.loads(hit.iloc[[0]].to_json(orient="records"))[0]
    frames = load_ohlcv(universe)
    df = frames.get(symbol)
    if df is None or len(df) < 40:
        df = fetch_symbol_ohlcv(symbol, universe)
    if row is None:
        if df is None or len(df) < 40:
            return None
        row = _watchlist_row(symbol, df)
    bars = []
    ema20 = []
    ema50 = []
    if df is not None and len(df) >= 40:
        work = df.sort_index().copy()
        e20 = ta.ema(work["close"], length=20)
        e50 = ta.ema(work["close"], length=50)
        tail = work.tail(120)
        for ts, rec in tail.iterrows():
            day = pd.Timestamp(ts).strftime("%Y-%m-%d")
            o = float(rec["open"])
            c = float(rec["close"])
            bars.append(
                {
                    "time": day,
                    "open": round(o, 4),
                    "high": round(float(rec["high"]), 4),
                    "low": round(float(rec["low"]), 4),
                    "close": round(c, 4),
                    "volume": float(rec["volume"]),
                    "color": "#00ff88" if c >= o else "#ff4444",
                }
            )
            if e20 is not None and pd.notna(e20.loc[ts]):
                ema20.append({"time": day, "value": round(float(e20.loc[ts]), 4)})
            if e50 is not None and pd.notna(e50.loc[ts]):
                ema50.append({"time": day, "value": round(float(e50.loc[ts]), 4)})
        last_bar = bars[-1]["time"] if bars else None
        ranked_asof = str(row.get("asof") or "")
        if last_bar and last_bar > ranked_asof:
            row = dict(row)
            row["asof"] = last_bar
            row["price"] = bars[-1]["close"]
            if e20 is not None and pd.notna(e20.iloc[-1]):
                row["ema20"] = round(float(e20.iloc[-1]), 2)
            if e50 is not None and pd.notna(e50.iloc[-1]):
                row["ema50"] = round(float(e50.iloc[-1]), 2)
            rsi = ta.rsi(work["close"], length=14)
            if rsi is not None and pd.notna(rsi.iloc[-1]):
                row["rsi14"] = round(float(rsi.iloc[-1]), 1)
            adx = ta.adx(work["high"], work["low"], work["close"], length=14)
            if adx is not None:
                adx_cols = [c for c in adx.columns if str(c).startswith("ADX_")]
                if adx_cols and pd.notna(adx[adx_cols[0]].iloc[-1]):
                    row["adx14"] = round(float(adx[adx_cols[0]].iloc[-1]), 1)
            roc = ta.roc(work["close"], length=20)
            if roc is not None and pd.notna(roc.iloc[-1]):
                row["roc20"] = round(float(roc.iloc[-1]), 2)
            adv = float((work["close"] * work["volume"]).rolling(20).mean().iloc[-1])
            if pd.notna(adv):
                row["adv_inr"] = round(adv, 0)
            if len(work) >= 8:
                fresh_stop = round(float(work["low"].iloc[-8:].min()), 2)
                row["stop_hint"] = fresh_stop
                px = float(row["price"])
                row["risk_pct"] = round((px - fresh_stop) / px * 100, 2) if px > fresh_stop else None
                row["rr_to_10pct"] = round(0.10 / ((px - fresh_stop) / px), 2) if px > fresh_stop else None
            row["score"] = None
            row["hit_rate_20d_10pct"] = None
            row["exp_move_15d_pct"] = None
            row["a_tier"] = False
            row["reasons"] = "Price and technicals refreshed from daily bars. Run screen to refresh the ranked score."
    price = row.get("price") or 0
    stop = row.get("stop_hint")
    if stop is None and df is not None and len(df) >= 8:
        stop = round(float(df.sort_index()["low"].iloc[-8:].min()), 2)
    return {
        "row": row,
        "bars": bars,
        "ema20": ema20,
        "ema50": ema50,
        "stop": stop,
        "target": round(float(price) * 1.10, 2) if price else None,
        "invalidation": "Daily close below the stop hint, or a close back under EMA20 on rising volume.",
        "disclaimer": DISCLAIMER,
    }


def basket(universe: str = "nifty500") -> dict:
    spec = _uni(universe)
    closes = load_closes(universe)
    top = _read_json(spec.folder / "top_candidates.json") or []
    risk = _read_json(spec.folder / "portfolio_risk_summary.json") or {"risk_notes": RISK_NOTES}
    symbols = risk.get("basket_symbols") or [r["symbol"] for r in top[:10]]
    equity, dd, cols = basket_frame(closes, symbols)
    nifty = load_nifty(universe)
    nifty_line: list[dict] = []
    if nifty is not None and not equity.empty:
        aligned = nifty.reindex(equity.index).ffill().dropna()
        if len(aligned) > 5:
            rebasing = aligned / aligned.iloc[0]
            common = equity.index.intersection(rebasing.index)
            nifty_line = series_payload(rebasing.loc[common])
    return {
        "symbols": cols,
        "equity": series_payload(equity),
        "drawdown": series_payload(dd),
        "nifty": nifty_line,
        "metrics": risk,
        "disclaimer": DISCLAIMER,
    }
