import { useEffect, useRef, useState } from "react";
import { ColorType, CrosshairMode, LineStyle, createChart, type IChartApi } from "lightweight-charts";
import { Busy } from "../Busy";
import { Hint } from "../Hint";
import { crore, inr, num, pct, ratioPct, signedPct } from "../format";
import type { SwingRow, SymbolAnalysis, SymbolDetail } from "../types";
import { buyPaper, getPaper, getSwing, getSymbol, getSymbolAnalysis, sellPaper } from "../api";

function biasClass(bias: string) {
  if (bias === "bullish") return "bull";
  if (bias === "bearish") return "bear";
  return "neutral";
}

export function SymbolView({
  symbol,
  universe,
  watched,
  mode,
  onToggleWatch,
  onBack,
}: {
  symbol: string;
  universe: string;
  watched: boolean;
  mode: "screen" | "swing";
  onToggleWatch: (symbol: string) => void;
  onBack: () => void;
}) {
  const [detail, setDetail] = useState<SymbolDetail | null>(null);
  const [swingRow, setSwingRow] = useState<SwingRow | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [paperId, setPaperId] = useState<string | null>(null);
  const [paperNote, setPaperNote] = useState<string | null>(null);
  const [paperBusy, setPaperBusy] = useState(false);
  const [swingLoading, setSwingLoading] = useState(false);
  const [analysis, setAnalysis] = useState<SymbolAnalysis | null>(null);
  const [analysisOpen, setAnalysisOpen] = useState(false);
  const [analysisLoading, setAnalysisLoading] = useState(false);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const box = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancel = false;
    setLoading(true);
    setError(null);
    setDetail(null);
    setAnalysis(null);
    setAnalysisOpen(false);
    setAnalysisError(null);
    getSymbol(symbol, universe)
      .then((payload) => {
        if (!cancel) setDetail(payload);
      })
      .catch((err: Error) => {
        if (!cancel) setError(err.message);
      })
      .finally(() => {
        if (!cancel) setLoading(false);
      });
    if (mode === "swing") {
      setSwingLoading(true);
      getSwing(universe)
        .then((board) => {
          if (!cancel) setSwingRow(board.rows.find((row) => row.symbol === symbol) || null);
        })
        .catch(() => {
          if (!cancel) setSwingRow(null);
        })
        .finally(() => {
          if (!cancel) setSwingLoading(false);
        });
    } else {
      setSwingRow(null);
      setSwingLoading(false);
    }
    getPaper()
      .then((book) => {
        if (cancel) return;
        const open = book.open.find((trade) => trade.symbol === symbol && trade.universe === universe);
        setPaperId(open?.id || null);
      })
      .catch(() => {
        if (!cancel) setPaperId(null);
      });
    return () => {
      cancel = true;
    };
  }, [symbol, universe, mode]);

  async function runAnalysis() {
    setAnalysisOpen(true);
    setAnalysisLoading(true);
    setAnalysisError(null);
    try {
      setAnalysis(await getSymbolAnalysis(symbol, universe));
    } catch (err) {
      setAnalysis(null);
      setAnalysisError(err instanceof Error ? err.message : "Analysis failed");
    } finally {
      setAnalysisLoading(false);
    }
  }

  async function paperTrade() {
    setPaperBusy(true);
    setPaperNote(null);
    try {
      if (paperId) {
        const book = await sellPaper(paperId);
        const closed = book.closed.find((trade) => trade.id === paperId);
        setPaperId(null);
        setPaperNote(
          closed
            ? `Paper sell ${closed.qty} @ ${inr(closed.exit)} · net ${inr(closed.net_pnl)} · ${num(closed.r_multiple, 2)}R`
            : "Paper sell filled",
        );
      } else {
        const setup = mode === "swing" ? "swing" : "10pct";
        const book = await buyPaper(symbol, universe, setup);
        const open = book.open.find((trade) => trade.symbol === symbol && trade.universe === universe);
        setPaperId(open?.id || null);
        setPaperNote(
          open
            ? `Paper buy ${open.qty} @ ${inr(open.entry)} · stop ${inr(open.stop)} · target ${inr(open.target)} · risk ₹${inr(open.planned_risk_inr)}`
            : "Paper buy filled",
        );
      }
    } catch (err) {
      setPaperNote(err instanceof Error ? err.message : "Paper trade failed");
    } finally {
      setPaperBusy(false);
    }
  }

  useEffect(() => {
    if (!box.current || !detail || detail.bars.length === 0) return;
    const chart: IChartApi = createChart(box.current, {
      width: box.current.clientWidth,
      height: 460,
      layout: {
        background: { type: ColorType.Solid, color: "#141428" },
        textColor: "#c8c8d4",
      },
      grid: { vertLines: { color: "#2c2c44" }, horzLines: { color: "#2c2c44" } },
      rightPriceScale: { borderColor: "#2c2c44", scaleMargins: { top: 0.08, bottom: 0.22 } },
      timeScale: { borderColor: "#2c2c44" },
      crosshair: { mode: CrosshairMode.Normal },
    });
    const candles = chart.addCandlestickSeries({
      upColor: "#00ff88",
      downColor: "#ff4444",
      borderUpColor: "#00ff88",
      borderDownColor: "#ff4444",
      wickUpColor: "#00ff88",
      wickDownColor: "#ff4444",
    });
    candles.setData(detail.bars.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })));
    const ema20 = chart.addLineSeries({ color: "#ff6600", lineWidth: 2, priceLineVisible: false, lastValueVisible: false });
    const ema50 = chart.addLineSeries({ color: "#3399ff", lineWidth: 2, priceLineVisible: false, lastValueVisible: false });
    ema20.setData(detail.ema20);
    ema50.setData(detail.ema50);
    const stop = analysis?.levels.screen_stop ?? swingRow?.stop ?? detail.stop;
    const target = analysis?.levels.screen_target_10pct ?? swingRow?.target ?? detail.target;
    const stopTitle = swingRow ? "Swing stop" : analysis ? "Screen stop" : "Stop";
    const targetTitle = swingRow ? "2R" : "+10%";
    if (stop != null) {
      candles.createPriceLine({
        price: stop,
        color: "#ff4444",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        title: stopTitle,
        axisLabelVisible: true,
      });
    }
    if (target != null) {
      candles.createPriceLine({
        price: target,
        color: "#00ff88",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        title: targetTitle,
        axisLabelVisible: true,
      });
    }
    if (analysis?.levels.swing_stop != null && !swingRow) {
      candles.createPriceLine({
        price: analysis.levels.swing_stop,
        color: "#ffaa00",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        title: "Swing stop",
        axisLabelVisible: true,
      });
    }
    const volume = chart.addHistogramSeries({
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
      priceLineVisible: false,
      lastValueVisible: false,
    });
    chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
    volume.setData(detail.bars.map((bar) => ({ time: bar.time, value: bar.volume, color: bar.color })));
    chart.timeScale().fitContent();

    const onResize = () => {
      if (box.current) chart.applyOptions({ width: box.current.clientWidth });
    };
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.remove();
    };
  }, [detail, swingRow, analysis]);

  const row = detail?.row;
  const reasons = (row?.reasons || "").split(";").map((part) => part.trim()).filter(Boolean);

  return (
    <>
      <section className={`symbol-layout${analysisOpen ? " with-analysis" : ""}`}>
        <div className="panel">
          <div style={{ display: "flex", justifyContent: "space-between", gap: 8, marginBottom: 8, flexWrap: "wrap" }}>
            <button onClick={onBack}>Back</button>
            <span className="muted">
              {swingRow
                ? (
                  <>
                    <Hint term="ema20">EMA20</Hint> orange · <Hint term="ema50">EMA50</Hint> blue · dashed swing stop and 2R target
                  </>
                )
                : (
                  <>
                    <Hint term="ema20">EMA20</Hint> orange · <Hint term="ema50">EMA50</Hint> blue · dashed stop and +10% target
                  </>
                )}
            </span>
          </div>
          {loading && <Busy label="Loading daily bars…" />}
          {swingLoading && <Busy label="Loading the swing setup…" />}
          {error && <p className="error">{error}</p>}
          {!loading && detail && detail.bars.length === 0 && <p>No daily bars cached for this symbol.</p>}
          <div className="chart-box" ref={box} />
        </div>
        <aside className="panel">
          <h2>{symbol}</h2>
          <div className="muted">{row?.company}</div>
          <div className="muted">{row?.industry}</div>
          <div className="stat-list">
            <div><span>Price</span><strong>{inr(row?.price)}</strong></div>
            <div><Hint term="score">Score</Hint><strong>{num(swingRow?.score ?? row?.score, 0)}</strong></div>
            <div><Hint term="rsi14">RSI</Hint><strong>{num(swingRow?.rsi14 ?? row?.rsi14, 1)}</strong></div>
            <div><Hint term="adx">ADX</Hint><strong>{num(swingRow?.adx14 ?? row?.adx14, 0)}</strong></div>
            <div><Hint term="roc20">ROC20</Hint><strong>{num(swingRow?.roc20 ?? row?.roc20, 1)}</strong></div>
            <div><Hint term="hit20">Hit 20d</Hint><strong>{swingRow ? "—" : ratioPct(row?.hit_rate_20d_10pct, 0)}</strong></div>
            <div><span>Stop</span><strong className="down">{inr(swingRow?.stop ?? detail?.stop)}</strong></div>
            <div><span>{swingRow ? "2R target" : "+10% target"}</span><strong className="up">{inr(swingRow?.target ?? detail?.target)}</strong></div>
            <div><Hint term="risk">Risk</Hint><strong>{num(swingRow?.risk_pct ?? row?.risk_pct, 1)}%</strong></div>
            <div><Hint term="rr">RR</Hint><strong>{num(swingRow?.rr ?? row?.rr_to_10pct, 2)}</strong></div>
            <div><Hint term="adv">ADV</Hint><strong>{crore(row?.adv_inr)}</strong></div>
            <div><Hint term="a_tier">A-tier</Hint><strong>{row?.a_tier ? "Yes" : "No"}</strong></div>
          </div>
          <p>{swingRow ? "Invalid if price trades through the 8-session low, or if 20 sessions pass with neither the stop nor the 2R target hit." : detail?.invalidation}</p>
          <div className="reasons">
            {reasons.map((reason) => (
              <span key={reason} className="chip">{reason}</span>
            ))}
          </div>
          <div className="actions">
            <button className="primary" onClick={runAnalysis} disabled={analysisLoading || loading || Boolean(error)}>
              {analysisLoading ? <Busy label="Analysing…" /> : analysisOpen ? "Refresh analysis" : "Analysis"}
            </button>
            <button
              className={paperId ? "sell" : "primary"}
              disabled={paperBusy || (!paperId && mode === "swing" && !swingRow)}
              onClick={paperTrade}
            >
              {paperBusy ? <Busy label={paperId ? "Selling…" : "Buying…"} /> : paperId ? "Paper sell" : "Paper buy"}
            </button>
            <button className={watched ? "active" : ""} onClick={() => onToggleWatch(symbol)}>
              {watched ? "On watchlist" : "Add to watchlist"}
            </button>
          </div>
          {paperNote && <p className="paper-note">{paperNote}</p>}
          {!paperId && mode === "swing" && !swingRow && (
            <p className="muted">Paper buy uses the swing stop and 2R target, and this name is not a current swing setup.</p>
          )}
        </aside>
      </section>

      {analysisOpen && (
        <section className="panel analysis-panel">
          <div className="verdict">
            <strong>{analysis?.verdict || (analysisLoading ? "Working…" : "Analysis")}</strong>
            {analysisLoading && <Busy label="Building the daily technical read…" />}
            {analysis && <span className={`chip ${biasClass(analysis.bias)}`}>{analysis.bias}</span>}
            {analysis && <span className="chip">{analysis.trend}</span>}
            {analysis && <span className="chip">{analysis.momentum}</span>}
            {analysis && <span className="muted">As of {analysis.asof} · {inr(analysis.price)}</span>}
            <button style={{ marginLeft: "auto" }} onClick={() => setAnalysisOpen(false)}>Hide</button>
          </div>
          {analysisError && <p className="error">{analysisError}</p>}
          {analysisLoading && !analysis && <Busy label="Building the daily technical read…" />}
          {analysis && (
            <>
              <ul className="notes">
                {analysis.bullets.map((bullet) => (
                  <li key={bullet}>{bullet}</li>
                ))}
              </ul>
              <div className="analysis-grid">
                <div className="panel analysis-card">
                  <h3>Trend</h3>
                  <div className="stat-list">
                    <div><Hint term="ema20">EMA20</Hint><strong>{inr(analysis.trend_block.ema20)}</strong></div>
                    <div><Hint term="ema50">EMA50</Hint><strong>{inr(analysis.trend_block.ema50)}</strong></div>
                    <div><span>EMA200</span><strong>{inr(analysis.trend_block.ema200)}</strong></div>
                    <div><Hint term="vs_ema20">vs EMA20</Hint><strong>{signedPct(analysis.trend_block.dist_ema20_pct, 2)}</strong></div>
                    <div><Hint term="adx">ADX</Hint><strong>{num(analysis.trend_block.adx14, 1)}</strong></div>
                    <div><span>+DI / −DI</span><strong>{num(analysis.trend_block.plus_di, 0)} / {num(analysis.trend_block.minus_di, 0)}</strong></div>
                    <div><span>EMA stack</span><strong>{analysis.trend_block.ema_stack_bull ? "Bull" : "No"}</strong></div>
                  </div>
                </div>
                <div className="panel analysis-card">
                  <h3>Momentum</h3>
                  <div className="stat-list">
                    <div><Hint term="rsi14">RSI 14</Hint><strong>{num(analysis.momentum_block.rsi14, 1)}</strong></div>
                    <div><span>MACD hist</span><strong>{num(analysis.momentum_block.macd_hist, 3)}</strong></div>
                    <div><Hint term="roc20">ROC20</Hint><strong>{signedPct(analysis.momentum_block.roc20, 1)}</strong></div>
                    <div><span>Stoch K/D</span><strong>{num(analysis.momentum_block.stoch_k, 0)} / {num(analysis.momentum_block.stoch_d, 0)}</strong></div>
                    <div><span>MFI</span><strong>{num(analysis.momentum_block.mfi14, 1)}</strong></div>
                    <div><span>5d / 20d</span><strong>{signedPct(analysis.momentum_block.ret_5d_pct, 1)} · {signedPct(analysis.momentum_block.ret_20d_pct, 1)}</strong></div>
                  </div>
                </div>
                <div className="panel analysis-card">
                  <h3>Volatility & range</h3>
                  <div className="stat-list">
                    <div><span>ATR 14</span><strong>{inr(analysis.volatility_block.atr14)}</strong></div>
                    <div><span>ATR %</span><strong>{pct(analysis.volatility_block.atr_pct, 2)}</strong></div>
                    <div><span>BB position</span><strong>{num(analysis.volatility_block.bb_pos, 2)}</strong></div>
                    <div><span>BB width %ile</span><strong>{num(analysis.volatility_block.bb_width_pctile, 2)}</strong></div>
                    <div><span>vs 52w high</span><strong>{signedPct(analysis.volatility_block.dist_52w_high_pct, 1)}</strong></div>
                    <div><span>20d support</span><strong>{inr(analysis.levels.support_20d)}</strong></div>
                    <div><span>20d resistance</span><strong>{inr(analysis.levels.resistance_20d)}</strong></div>
                  </div>
                </div>
                <div className="panel analysis-card">
                  <h3>Stops & targets</h3>
                  <div className="stat-list">
                    <div><span>Screen stop</span><strong className="down">{inr(analysis.levels.screen_stop)}</strong></div>
                    <div><span>+10% target</span><strong className="up">{inr(analysis.levels.screen_target_10pct)}</strong></div>
                    <div><Hint term="rr">Screen risk / RR</Hint><strong>{pct(analysis.levels.screen_risk_pct, 2)} · {num(analysis.levels.screen_rr, 2)}</strong></div>
                    <div><span>Swing stop</span><strong className="down">{inr(analysis.levels.swing_stop)}</strong></div>
                    <div><span>2R target</span><strong className="up">{inr(analysis.levels.swing_target_2r)}</strong></div>
                    <div><span>Swing risk / RR</span><strong>{pct(analysis.levels.swing_risk_pct, 2)} · {num(analysis.levels.swing_rr, 2)}</strong></div>
                    <div><span>Vol × / OBV</span><strong>{num(analysis.volume_block.vol_ratio, 2)} · {analysis.volume_block.obv_slope_10d != null && analysis.volume_block.obv_slope_10d > 0 ? "up" : analysis.volume_block.obv_slope_10d != null && analysis.volume_block.obv_slope_10d < 0 ? "down" : "—"}</strong></div>
                  </div>
                  <p className="muted" style={{ marginTop: 8 }}>{analysis.levels.stop_method}</p>
                </div>
              </div>
              {analysis.screen && (
                <div className="panel analysis-card">
                  <h3>Screen context</h3>
                  <div className="stat-list">
                    <div><Hint term="score">Score</Hint><strong>{num(analysis.screen.score, 0)}</strong></div>
                    <div><Hint term="a_tier">A-tier</Hint><strong>{analysis.screen.a_tier ? "Yes" : "No"}</strong></div>
                    <div><Hint term="hit20">Hit 20d</Hint><strong>{ratioPct(analysis.screen.hit_rate_20d_10pct, 0)}</strong></div>
                    <div><Hint term="atr15">ATR 15d move</Hint><strong>{pct(analysis.screen.exp_move_15d_pct, 1)}</strong></div>
                    <div><Hint term="rr">Screen RR</Hint><strong>{num(analysis.screen.rr_to_10pct, 2)}</strong></div>
                  </div>
                  {analysis.screen.reasons && (
                    <div className="reasons">
                      {analysis.screen.reasons.split(";").map((part) => part.trim()).filter(Boolean).map((reason) => (
                        <span key={reason} className="chip">{reason}</span>
                      ))}
                    </div>
                  )}
                </div>
              )}
              <p className="muted">{analysis.disclaimer}</p>
            </>
          )}
        </section>
      )}
    </>
  );
}
