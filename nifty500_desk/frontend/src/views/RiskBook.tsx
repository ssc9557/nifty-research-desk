import { useEffect, useMemo, useRef, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getBasket } from "../api";
import { Busy } from "../Busy";
import { Hint } from "../Hint";
import { num, pct, signedPct } from "../format";
import type { Basket, Candidate } from "../types";

export function RiskBook({
  universe,
  candidates,
  dataEpoch,
  onOpen,
}: {
  universe: string;
  candidates: Candidate[];
  dataEpoch: number;
  onOpen: (symbol: string) => void;
}) {
  const [book, setBook] = useState<Basket | null>(null);
  const [error, setError] = useState<string | null>(null);
  const loadedUniverseRef = useRef<string | null>(null);
  const pendingEpochRef = useRef<number | null>(null);
  const mountedRef = useRef(false);

  useEffect(() => {
    const universeChanged = loadedUniverseRef.current !== universe;
    if (universeChanged) {
      loadedUniverseRef.current = universe;
      pendingEpochRef.current = dataEpoch;
      setBook(null);
      setError(null);
      const alreadyLoaded = mountedRef.current ? false : dataEpoch > 0;
      mountedRef.current = true;
      if (!alreadyLoaded) return;
      pendingEpochRef.current = null;
    } else if (pendingEpochRef.current !== null) {
      if (dataEpoch === pendingEpochRef.current) return;
      pendingEpochRef.current = null;
    }
    let cancel = false;
    getBasket(universe)
      .then((payload) => {
        if (!cancel) {
          setBook(payload);
          setError(null);
        }
      })
      .catch((err: Error) => {
        if (!cancel) setError(err.message);
      });
    return () => {
      cancel = true;
    };
  }, [universe, dataEpoch]);

  const chartRows = useMemo(() => {
    if (!book) return [];
    const nifty = new Map(book.nifty.map((point) => [point.date, point.value]));
    return book.equity.map((point, index) => ({
      date: point.date.slice(5),
      equity: point.value,
      drawdown: (book.drawdown[index]?.value || 0) * 100,
      nifty: nifty.get(point.date) ?? null,
    }));
  }, [book]);

  const industries = Object.entries(book?.metrics.industry_counts || {}).sort((a, b) => b[1] - a[1]);
  const maxCount = Math.max(1, ...industries.map(([, count]) => count));
  const tierCounts = useMemo(() => {
    const counts = new Map<string, number>();
    candidates.filter((row) => row.a_tier).forEach((row) => {
      counts.set(row.industry, (counts.get(row.industry) || 0) + 1);
    });
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, [candidates]);
  const metrics = book?.metrics;

  return (
    <>
      {error && <p className="error">{error}</p>}
      {!book && !error && <Busy label="Loading the risk book…" />}
      {book && (
      <>
      <section className="metrics">
        <article className="card"><div className="k">Basket return (window)</div><div className="v">{signedPct((metrics?.basket_total_return_9mo || 0) * 100, 1)}</div></article>
        <article className="card"><div className="k">Basket Sharpe</div><div className="v">{num(metrics?.basket_sharpe, 2)}</div></article>
        <article className="card"><div className="k">Max drawdown</div><div className="v down">{pct((metrics?.basket_max_dd || 0) * 100, 1)}</div></article>
        <article className="card"><div className="k">Daily VaR 95%</div><div className="v">{pct((metrics?.basket_var95_daily || 0) * 100, 2)}</div></article>
        <article className="card"><div className="k">Corr to benchmark</div><div className="v">{num(metrics?.corr_to_nifty, 2)}</div></article>
        <article className="card"><div className="k"><Hint term="rr">Median risk / RR</Hint></div><div className="v">{num(metrics?.median_risk_pct_top15, 1)}% · {num(metrics?.median_rr_top15, 2)}</div></article>
      </section>

      <section className="panel">
        <h2>Equal-weight research basket</h2>
        <div className="chips">
          {(book?.symbols || []).map((symbol) => (
            <button key={symbol} className="chip" onClick={() => onOpen(symbol)}>{symbol}</button>
          ))}
        </div>
        <p className="muted">Growth of 1. This is a historical path of the current top basket, not a live portfolio and not a recommendation.</p>
        <div className="chart-panel">
          <ResponsiveContainer>
            <AreaChart data={chartRows} syncId="book">
              <CartesianGrid stroke="#2c2c44" />
              <XAxis dataKey="date" minTickGap={28} stroke="#9a9ab0" tick={{ fill: "#9a9ab0", fontSize: 11 }} />
              <YAxis stroke="#9a9ab0" tick={{ fill: "#9a9ab0", fontSize: 11 }} width={48} />
              <Tooltip />
              <Area type="monotone" dataKey="equity" stroke="#00ff88" fill="#00ff8833" name="Basket" />
              {book && book.nifty.length > 0 && (
                <Line type="monotone" dataKey="nifty" stroke="#3399ff" dot={false} name="Benchmark" />
              )}
            </AreaChart>
          </ResponsiveContainer>
        </div>
        <div className="chart-panel">
          <ResponsiveContainer>
            <AreaChart data={chartRows} syncId="book">
              <CartesianGrid stroke="#2c2c44" />
              <XAxis dataKey="date" minTickGap={28} stroke="#9a9ab0" tick={{ fill: "#9a9ab0", fontSize: 11 }} />
              <YAxis stroke="#9a9ab0" tick={{ fill: "#9a9ab0", fontSize: 11 }} width={48} unit="%" />
              <Tooltip />
              <Area type="monotone" dataKey="drawdown" stroke="#ff4444" fill="#ff444433" name="Drawdown %" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="panel">
        <h2>Industry concentration</h2>
        <p className="muted">Research basket is built with at most two names per industry. Bars above two are highlighted.</p>
        <div className="stack">
          {industries.map(([name, count]) => (
            <div className="bar-row" key={name}>
              <span>{name}</span>
              <div className={count > 2 ? "bar hot" : "bar"}><span style={{ width: `${(count / maxCount) * 100}%` }} /></div>
              <strong className={count > 2 ? "amber" : undefined}>{count}</strong>
            </div>
          ))}
        </div>
        <h2 style={{ marginTop: 18 }}><Hint term="a_tier">A-tier industry counts</Hint></h2>
        <div className="stack">
          {tierCounts.map(([name, count]) => (
            <div className="bar-row" key={name}>
              <span>{name}</span>
              <div className={count > 2 ? "bar hot" : "bar"}><span style={{ width: `${(count / Math.max(...tierCounts.map((item) => item[1]), 1)) * 100}%` }} /></div>
              <strong className={count > 2 ? "amber" : undefined}>{count}</strong>
            </div>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2>Risk limits for a research book</h2>
        <ul className="notes">
          {(metrics?.risk_notes || []).map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
        <p className="muted">These limits describe how a swing book can be framed. This desk does not size positions or send orders.</p>
      </section>
      </>
      )}
    </>
  );
}
