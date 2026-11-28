import { useEffect, useRef, useState } from "react";
import { ColorType, CrosshairMode, LineStyle, createChart, type IChartApi } from "lightweight-charts";
import { crore, inr, num, ratioPct } from "../format";
import type { SwingRow, SymbolDetail } from "../types";
import { buyPaper, getPaper, getSwing, getSymbol, sellPaper } from "../api";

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
  const box = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    let cancel = false;
    setLoading(true);
    setError(null);
    setDetail(null);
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
      getSwing(universe)
        .then((board) => {
          if (!cancel) setSwingRow(board.rows.find((row) => row.symbol === symbol) || null);
        })
        .catch(() => {
          if (!cancel) setSwingRow(null);
        });
    } else {
      setSwingRow(null);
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
    const stop = swingRow?.stop ?? detail.stop;
    const target = swingRow?.target ?? detail.target;
    if (stop != null) {
      candles.createPriceLine({
        price: stop,
        color: "#ff4444",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        title: swingRow ? "Swing stop" : "Stop",
        axisLabelVisible: true,
      });
    }
    if (target != null) {
      candles.createPriceLine({
        price: target,
        color: "#00ff88",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        title: swingRow ? "2R" : "+10%",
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
  }, [detail, swingRow]);

  const row = detail?.row;
  const reasons = (row?.reasons || "").split(";").map((part) => part.trim()).filter(Boolean);

  return (
    <section className="symbol-layout">
      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", gap: 8, marginBottom: 8 }}>
          <button onClick={onBack}>Back</button>
          <span className="muted">
            {swingRow
              ? "EMA20 orange · EMA50 blue · dashed swing stop and 2R target"
              : "EMA20 orange · EMA50 blue · dashed stop and +10% target"}
          </span>
        </div>
        {loading && <p>Loading daily bars…</p>}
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
          <div><span>Score</span><strong>{num(swingRow?.score ?? row?.score, 0)}</strong></div>
          <div><span>RSI</span><strong>{num(swingRow?.rsi14 ?? row?.rsi14, 1)}</strong></div>
          <div><span>ADX</span><strong>{num(swingRow?.adx14 ?? row?.adx14, 0)}</strong></div>
          <div><span>ROC20</span><strong>{num(swingRow?.roc20 ?? row?.roc20, 1)}</strong></div>
          <div><span>Hit 20d</span><strong>{swingRow ? "—" : ratioPct(row?.hit_rate_20d_10pct, 0)}</strong></div>
          <div><span>Stop</span><strong className="down">{inr(swingRow?.stop ?? detail?.stop)}</strong></div>
          <div><span>{swingRow ? "2R target" : "+10% target"}</span><strong className="up">{inr(swingRow?.target ?? detail?.target)}</strong></div>
          <div><span>Risk</span><strong>{num(swingRow?.risk_pct ?? row?.risk_pct, 1)}%</strong></div>
          <div><span>RR</span><strong>{num(swingRow?.rr ?? row?.rr_to_10pct, 2)}</strong></div>
          <div><span>ADV</span><strong>{crore(row?.adv_inr)}</strong></div>
          <div><span>A-tier</span><strong>{row?.a_tier ? "Yes" : "No"}</strong></div>
        </div>
        <p>{swingRow ? "Invalid if price trades through the 8-session low, or if 20 sessions pass with neither the stop nor the 2R target hit." : detail?.invalidation}</p>
        <div className="reasons">
          {reasons.map((reason) => (
            <span key={reason} className="chip">{reason}</span>
          ))}
        </div>
        <div className="actions">
          <button
            className={paperId ? "sell" : "primary"}
            disabled={paperBusy || (!paperId && mode === "swing" && !swingRow)}
            onClick={paperTrade}
          >
            {paperId ? "Paper sell" : "Paper buy"}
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
  );
}
