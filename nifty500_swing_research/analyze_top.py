"""Risk + portfolio analytics + charts for top Nifty500 swing candidates."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import mplfinance as mpf
import numpy as np
import pandas as pd
import pandas_ta as ta
import yfinance as yf

ROOT = Path(__file__).resolve().parent
TOP = json.loads((ROOT / "top_candidates.json").read_text(encoding="utf-8"))
RANKED = pd.read_csv(ROOT / "candidates_ranked.csv")
CLOSES = pd.read_csv(ROOT / "closes_cache.csv", index_col=0, parse_dates=True)

plt.style.use("dark_background")
plt.rcParams.update({
    "figure.facecolor": "#1a1a2e",
    "axes.facecolor": "#1a1a2e",
    "axes.edgecolor": "#333333",
    "grid.color": "#333333",
    "grid.alpha": 0.4,
})


def sharpe(returns: pd.Series, periods=252) -> float:
    if returns.std() == 0 or returns.empty:
        return 0.0
    return float(returns.mean() / returns.std() * np.sqrt(periods))


def max_dd(equity: pd.Series) -> float:
    peak = equity.cummax()
    return float(((equity - peak) / peak).min())


def historical_var(returns: pd.Series, conf=0.95) -> float:
    return float(-np.percentile(returns.dropna(), (1 - conf) * 100))


def main():
    top15 = TOP[:15]
    syms = [r["symbol"] for r in top15]
    print("Top symbols:", syms)

    # Benchmark
    bench = yf.download(["^NSEI", "^CRSLDX"], period="9mo", auto_adjust=True, progress=False)
    # CRSLDX may fail; Nifty 500 proxy often ^CRSLDX or use NIFTYBEES
    nifty = yf.download("^NSEI", period="9mo", auto_adjust=True, progress=False)
    if isinstance(nifty.columns, pd.MultiIndex):
        nifty_close = nifty["Close"].iloc[:, 0] if nifty["Close"].ndim > 1 else nifty["Close"]
    else:
        nifty_close = nifty["Close"]
    nifty_close = nifty_close.dropna()
    nifty_ret = nifty_close.pct_change().dropna()

    # Equal-weight basket of top 10 (research portfolio)
    basket_syms = [r["symbol"] for r in TOP[:10] if r["symbol"] in CLOSES.columns]
    basket = CLOSES[basket_syms].dropna(how="all").ffill(limit=2)
    basket_ret = basket.pct_change().dropna(how="all")
    ew = basket_ret.mean(axis=1).dropna()
    equity = (1 + ew).cumprod()

    # Align benchmark
    common = ew.index.intersection(nifty_ret.index)
    ew_a = ew.loc[common]
    nf_a = nifty_ret.loc[common]

    metrics = {
        "basket_symbols": basket_syms,
        "basket_total_return_9mo": float(equity.iloc[-1] - 1),
        "basket_sharpe": sharpe(ew),
        "basket_max_dd": max_dd(equity),
        "basket_var95_daily": historical_var(ew),
        "nifty_total_return_9mo": float((1 + nf_a).cumprod().iloc[-1] - 1) if len(nf_a) else None,
        "nifty_sharpe": sharpe(nf_a),
        "information_ratio": float(
            (ew_a - nf_a).mean() / (ew_a - nf_a).std() * np.sqrt(252)
        ) if (ew_a - nf_a).std() else None,
        "corr_to_nifty": float(ew_a.corr(nf_a)),
        "avg_pairwise_corr_top10": float(
            basket_ret.corr().where(~np.eye(len(basket_syms), dtype=bool)).stack().mean()
        ),
        "industry_counts": pd.Series([r["industry"] for r in top15]).value_counts().to_dict(),
        "median_risk_pct_top15": float(np.median([r["risk_pct"] for r in top15 if r.get("risk_pct")])),
        "median_rr_top15": float(np.median([r["rr_to_10pct"] for r in top15 if r.get("rr_to_10pct")])),
        "risk_notes": [
            "Cap single name <=5-8% of swing book (mid/small can gap).",
            "Halt new entries if basket DD from peak >10%.",
            "Daily loss circuit: -3% of book.",
            "Prefer RR>=1.5 to 10% target; skip if stop >7% away.",
            "Avoid chasing RSI>70 / ROC20>25 already extended names.",
        ],
    }
    (ROOT / "portfolio_risk_summary.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))

    # Equity + drawdown chart
    peak = equity.cummax()
    dd = (equity - peak) / peak
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7), height_ratios=[2, 1], sharex=True)
    ax1.plot(equity.index, equity, color="#00ff88", lw=1.5, label="EW Top10 research basket")
    ax1.plot(equity.index, peak, color="#555555", lw=0.8, ls="--")
    ax1.set_title("Equal-weight Top10 candidate basket (research)", fontsize=13)
    ax1.set_ylabel("Growth of 1")
    ax1.legend(loc="upper left")
    ax1.grid(True, alpha=0.3)
    ax2.fill_between(dd.index, dd, 0, color="#ff4444", alpha=0.5)
    ax2.set_ylabel("Drawdown")
    ax2.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(ROOT / "basket_equity_dd.png", dpi=140, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)

    # Score vs hit-rate scatter for shortlist context
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.scatter(
        RANKED["hit_rate_20d_10pct"] * 100,
        RANKED["score"],
        c=RANKED["exp_move_15d_pct"],
        cmap="viridis",
        s=12,
        alpha=0.5,
    )
    top_df = RANKED[RANKED["symbol"].isin(syms)]
    ax.scatter(top_df["hit_rate_20d_10pct"] * 100, top_df["score"], c="#ff6600", s=60, label="Top15")
    for _, r in top_df.iterrows():
        ax.annotate(r["symbol"], (r["hit_rate_20d_10pct"] * 100, r["score"]), fontsize=7, color="#ffcc00")
    ax.set_xlabel("Historical +10% hit rate in 20 trading days (%)")
    ax.set_ylabel("Setup score")
    ax.set_title("Nifty500: feasibility vs setup quality")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.colorbar(ax.collections[0], ax=ax, label="ATR-implied 15d move %")
    fig.tight_layout()
    fig.savefig(ROOT / "score_vs_hitrate.png", dpi=140, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)

    # Candles for top 6
    style = mpf.make_mpf_style(
        base_mpf_style="nightclouds",
        marketcolors=mpf.make_marketcolors(
            up="#00ff88", down="#ff4444",
            wick={"up": "#00ff88", "down": "#ff4444"},
            edge={"up": "#00ff88", "down": "#ff4444"},
            volume={"up": "#00ff88", "down": "#ff4444"},
        ),
        facecolor="#1a1a2e", figcolor="#1a1a2e",
        gridcolor="#333333", gridstyle="--",
    )
    for rec in TOP[:6]:
        t = rec["symbol"] + ".NS"
        raw = yf.download(t, period="6mo", auto_adjust=True, progress=False)
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = [c[0] for c in raw.columns]
        df = raw.rename(columns=str.title)[["Open", "High", "Low", "Close", "Volume"]].dropna()
        if len(df) < 40:
            continue
        plot_df = df.tail(90).copy()
        ema20 = plot_df["Close"].ewm(span=20).mean()
        ema50 = plot_df["Close"].ewm(span=50).mean()
        ap = [
            mpf.make_addplot(ema20, color="#ff6600", width=1.1),
            mpf.make_addplot(ema50, color="#3399ff", width=1.1),
        ]
        # target / stop lines via hlines
        stop = rec.get("stop_hint")
        target = rec["price"] * 1.10
        mpf.plot(
            plot_df,
            type="candle",
            style=style,
            addplot=ap,
            volume=True,
            figsize=(12, 7),
            title=f"{rec['symbol']} | score={rec['score']} RSI={rec['rsi14']} hit20={rec['hit_rate_20d_10pct']}",
            hlines=dict(hlines=[stop, target], colors=["#ff4444", "#00ff88"], linestyle="-."),
            savefig=dict(fname=str(ROOT / f"chart_{rec['symbol']}.png"), dpi=130, bbox_inches="tight"),
        )
        print("chart:", rec["symbol"])

    # Universe regime snapshot
    regime = {
        "nifty_rsi14": float(ta.rsi(nifty_close, 14).iloc[-1]),
        "nifty_ret_20d_pct": float(nifty_close.iloc[-1] / nifty_close.iloc[-21] - 1) * 100,
        "nifty_above_ema50": bool(nifty_close.iloc[-1] > nifty_close.ewm(span=50).mean().iloc[-1]),
        "pct_universe_ema_stack_bull": float(
            (
                (RANKED["price"] > RANKED["ema20"]) & (RANKED["ema20"] > RANKED["ema50"])
            ).mean()
        ),
        "pct_universe_rsi_48_68": float(RANKED["rsi14"].between(48, 68).mean()),
        "asof": TOP[0]["asof"],
    }
    (ROOT / "market_regime.json").write_text(json.dumps(regime, indent=2), encoding="utf-8")
    print("regime:", json.dumps(regime, indent=2))


if __name__ == "__main__":
    main()
