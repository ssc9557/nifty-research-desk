import { useMemo } from "react";
import {
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Hint } from "../Hint";
import { inr, moveColor, num, ratioPct, signedPct } from "../format";
import type { Candidate, Snapshot } from "../types";

type Point = {
  symbol: string;
  hit: number;
  score: number;
  exp: number;
  a_tier: boolean;
};

function Dot(props: unknown) {
  const { cx, cy, payload } = props as { cx?: number; cy?: number; payload?: Point };
  if (cx == null || cy == null || !payload) return <g />;
  return (
    <circle
      cx={cx}
      cy={cy}
      r={payload.a_tier ? 5.5 : 3.2}
      fill={moveColor(payload.exp)}
      stroke={payload.a_tier ? "#ffaa00" : "transparent"}
      strokeWidth={payload.a_tier ? 1.4 : 0}
    />
  );
}

export function Overview({
  snapshot,
  candidates,
  onOpen,
}: {
  snapshot: Snapshot;
  candidates: Candidate[];
  onOpen: (symbol: string) => void;
}) {
  const regime = snapshot.regime;
  const points = useMemo<Point[]>(
    () =>
      candidates
        .filter((row) => row.hit_rate_20d_10pct != null && row.score != null && row.exp_move_15d_pct != null)
        .map((row) => ({
          symbol: row.symbol,
          hit: (row.hit_rate_20d_10pct || 0) * 100,
          score: row.score || 0,
          exp: row.exp_move_15d_pct || 0,
          a_tier: Boolean(row.a_tier),
        })),
    [candidates],
  );

  return (
    <>
      <section className="cards">
        <article className="card">
          <div className="k"><Hint term="rsi14">Benchmark RSI 14</Hint></div>
          <div className="v">{num(regime?.nifty_rsi14, 1)}</div>
        </article>
        <article className="card">
          <div className="k">Benchmark 20-session return</div>
          <div className={`v ${(regime?.nifty_ret_20d_pct || 0) >= 0 ? "up" : "down"}`}>
            {signedPct(regime?.nifty_ret_20d_pct, 1)}
          </div>
        </article>
        <article className="card">
          <div className="k"><Hint term="ema50">Benchmark vs EMA50</Hint></div>
          <div className="v">{regime?.nifty_above_ema50 ? "Above" : "Below"}</div>
        </article>
        <article className="card">
          <div className="k">Universe EMA stack bull</div>
          <div className="v">{ratioPct(regime?.pct_universe_ema_stack_bull, 0)}</div>
        </article>
        <article className="card">
          <div className="k"><Hint term="rsi14">RSI 48–68 share</Hint></div>
          <div className="v">{ratioPct(regime?.pct_universe_rsi_48_68, 0)}</div>
        </article>
        <article className="card">
          <div className="k"><Hint term="hit20">Median 20d +10% hit rate</Hint></div>
          <div className="v">{ratioPct(snapshot.summary.median_hit_rate_20d, 0)}</div>
        </article>
      </section>

      {snapshot.crowded_tape && (
        <div className="warn-banner">
          Crowded tape — the benchmark is already extended. Prefer <Hint term="rr">reward/risk</Hint> of at least 2 and <Hint term="rsi14">RSI</Hint> at or below 65.
        </div>
      )}

      <section className="panel">
        <h2><Hint term="a_tier">A-tier setups ({snapshot.a_tier_count})</Hint></h2>
        <p className="muted">
          <Hint term="score">Score ≥ 100</Hint>
          {", "}
          <Hint term="rsi14">RSI 52–66</Hint>
          {", "}
          <Hint term="roc20">ROC20 3–18%</Hint>
          {", "}
          <Hint term="hit20">20-session +10% hit rate ≥ 25%</Hint>
          {", "}
          <Hint term="atr15">ATR-implied 15-session move ≥ 8%</Hint>
          {", "}
          <Hint term="rr">reward/risk ≥ 1.8</Hint>
          .
        </p>
        <div className="tier-grid">
          {snapshot.a_tier.map((row) => (
            <button key={row.symbol} className="tier" onClick={() => onOpen(row.symbol)}>
              <div className="sym">{row.symbol}</div>
              <div className="sub">{row.industry}</div>
              <div className="row"><Hint term="score">Score</Hint><strong>{num(row.score, 0)}</strong></div>
              <div className="row"><Hint term="rsi14">RSI</Hint><span>{num(row.rsi14, 1)}</span></div>
              <div className="row"><Hint term="hit20">Hit 20d</Hint><span>{ratioPct(row.hit_rate_20d_10pct, 0)}</span></div>
              <div className="row"><Hint term="rr">RR to 10%</Hint><span>{num(row.rr_to_10pct, 2)}</span></div>
              <div className="row"><span>Price</span><span>{inr(row.price)}</span></div>
            </button>
          ))}
        </div>
      </section>

      <section className="panel">
        <h2>Feasibility vs setup</h2>
        <div className="legend">
          <span><i className="swatch" style={{ background: "#5a46a0" }} /> <Hint term="atr15">Quieter ATR</Hint></span>
          <span><i className="swatch" style={{ background: "#00ff88" }} /> <Hint term="atr15">Wider 15-session range</Hint></span>
          <span><i className="swatch" style={{ background: "#ffaa00" }} /> <Hint term="a_tier">A-tier ring</Hint></span>
        </div>
        <div style={{ width: "100%", height: 380 }}>
          <ResponsiveContainer>
            <ScatterChart margin={{ top: 8, right: 12, bottom: 28, left: 0 }}>
              <CartesianGrid stroke="#2c2c44" />
              <XAxis
                dataKey="hit"
                type="number"
                name="Hit rate"
                unit="%"
                stroke="#9a9ab0"
                tick={{ fill: "#9a9ab0", fontSize: 11 }}
                label={{ value: "+10% within 20 sessions (%)", position: "bottom", fill: "#9a9ab0", fontSize: 12 }}
              />
              <YAxis
                dataKey="score"
                type="number"
                name="Score"
                stroke="#9a9ab0"
                tick={{ fill: "#9a9ab0", fontSize: 11 }}
                width={40}
              />
              <Tooltip
                cursor={{ strokeDasharray: "3 3" }}
                content={({ payload }) => {
                  const point = payload?.[0]?.payload as Point | undefined;
                  if (!point) return null;
                  return (
                    <div className="card">
                      <strong>{point.symbol}</strong>
                      <div className="muted">
                        <Hint term="score">Score {point.score.toFixed(0)}</Hint>
                        {" · "}
                        <Hint term="hit20">hit {point.hit.toFixed(0)}%</Hint>
                        {" · "}
                        <Hint term="atr15">ATR15 {point.exp.toFixed(1)}%</Hint>
                      </div>
                    </div>
                  );
                }}
              />
              <Scatter data={points} shape={Dot} onClick={(point) => onOpen((point as Point).symbol)} />
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </section>
    </>
  );
}
