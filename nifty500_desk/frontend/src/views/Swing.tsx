import { useEffect, useMemo, useState } from "react";
import { getSwing } from "../api";
import { Busy } from "../Busy";
import { Hint } from "../Hint";
import { crore, inr, num } from "../format";
import type { SwingBoard, SwingRow } from "../types";

const FUNNEL_LABELS: { key: string; label: string }[] = [
  { key: "trend", label: "No uptrend" },
  { key: "pullback", label: "Not at EMA20" },
  { key: "rsi", label: "RSI outside 40–58" },
  { key: "roc", label: "20-day return outside 0–15%" },
  { key: "trigger", label: "MACD not turning up" },
  { key: "stop", label: "Stop outside 1.5–6%" },
  { key: "liquidity", label: "Turnover under ₹5 Cr" },
  { key: "pass", label: "Qualified" },
];

export function Swing({ universe, onOpen }: { universe: string; onOpen: (symbol: string) => void }) {
  const [board, setBoard] = useState<SwingBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");

  useEffect(() => {
    let cancel = false;
    setBoard(null);
    setError(null);
    getSwing(universe)
      .then((payload) => {
        if (!cancel) setBoard(payload);
      })
      .catch((err: Error) => {
        if (!cancel) setError(err.message);
      });
    return () => {
      cancel = true;
    };
  }, [universe]);

  const rows = useMemo(() => {
    const q = query.trim().toUpperCase();
    const all = board?.rows || [];
    if (!q) return all;
    return all.filter((row) => row.symbol.includes(q) || row.company.toUpperCase().includes(q));
  }, [board, query]);

  return (
    <>
      {error && <p className="error">{error}</p>}
      {!board && !error && <Busy label="Building the swing list from cached daily bars…" />}
      {board && (
        <>
          <section className="panel">
            <h2>Swing basis</h2>
            <p>{board.basis}</p>
            <ul className="notes">
              {board.rules.map((rule) => (
                <li key={rule}>{rule}</li>
              ))}
            </ul>
            {board.regime_ok === false && (
              <div className="warn-banner">The benchmark is below its 50-day average. These longs are lower quality until the index trend turns up.</div>
            )}
            {board.regime_ok === true && (
              <p className="muted">Index filter: the benchmark is above its 50-day average, so long pullbacks are allowed.</p>
            )}
          </section>

          <section className="panel">
            <h2>Where the universe dropped out ({board.scanned} scanned, {board.count} qualified)</h2>
            <div className="stack">
              {FUNNEL_LABELS.map(({ key, label }) => {
                const count = board.funnel?.[key] || 0;
                const width = board.scanned ? (count / board.scanned) * 100 : 0;
                return (
                  <div className="bar-row" key={key}>
                    <span>
                      {key === "rsi" ? <Hint term="rsi14">{label}</Hint> : key === "roc" ? <Hint term="roc20">{label}</Hint> : key === "pullback" ? <Hint term="ema20">{label}</Hint> : label}
                    </span>
                    <div className={key === "pass" ? "bar" : "bar hot"}><span style={{ width: `${width}%` }} /></div>
                    <strong>{count}</strong>
                  </div>
                );
              })}
            </div>
          </section>

          <section className="panel">
            <div className="filters">
              <label className="field">
                Search
                <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Symbol or name" />
              </label>
              <span className="muted">{rows.length} setups</span>
            </div>
            <div className="table-wrap" style={{ marginTop: 12 }}>
              <table className="grid">
                <thead>
                  <tr>
                    <th className="left">Symbol</th>
                    <th className="left">Industry</th>
                    <th><Hint term="score">Score</Hint></th>
                    <th>Price</th>
                    <th><Hint term="vs_ema20">vs EMA20</Hint></th>
                    <th><Hint term="rsi14">RSI</Hint></th>
                    <th><Hint term="adx">ADX</Hint></th>
                    <th><Hint term="roc20">ROC20</Hint></th>
                    <th>Stop</th>
                    <th><Hint term="risk">Risk</Hint></th>
                    <th>2R target</th>
                    <th className="left">Trigger</th>
                    <th><Hint term="adv">ADV</Hint></th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row: SwingRow) => (
                    <tr key={row.symbol} onClick={() => onOpen(row.symbol)}>
                      <td className="left">{row.symbol}</td>
                      <td className="left">{row.industry}</td>
                      <td>{num(row.score, 0)}</td>
                      <td>{inr(row.price)}</td>
                      <td>{num(row.dist_ema20_pct, 2)}%</td>
                      <td>{num(row.rsi14, 1)}</td>
                      <td>{num(row.adx14, 0)}</td>
                      <td>{num(row.roc20, 1)}%</td>
                      <td className="down">{inr(row.stop)}</td>
                      <td>{num(row.risk_pct, 2)}%</td>
                      <td className="up">{inr(row.target)}</td>
                      <td className="left">{row.macd_turn}</td>
                      <td>{crore(row.adv_inr)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length === 0 && <p className="muted">No name currently passes every gate. That is expected when the tape is extended and few stocks are sitting on EMA20.</p>}
          </section>
        </>
      )}
    </>
  );
}
