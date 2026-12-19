import { useEffect, useMemo, useState } from "react";
import { buyPaper, getPaper, quotePaper, savePaperSettings, sellPaper } from "../api";
import { Busy } from "../Busy";
import { Hint } from "../Hint";
import { inr, num, ratioPct } from "../format";
import type { Candidate, PaperBook, PaperTrade } from "../types";

function setupLabel(setup: string) {
  return setup === "swing" ? "Swing 2R" : "10% screen";
}

function moneyClass(value: number | null | undefined) {
  if (value == null || value === 0) return "";
  return value > 0 ? "up" : "down";
}

export function Paper({
  universe,
  candidates,
  onOpen,
}: {
  universe: string;
  candidates: Candidate[];
  onOpen: (symbol: string, universe?: string) => void;
}) {
  const [book, setBook] = useState<PaperBook | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [symbol, setSymbol] = useState("");
  const [setup, setSetup] = useState("10pct");
  const [quote, setQuote] = useState<PaperTrade | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [quoting, setQuoting] = useState(false);
  const [sellingId, setSellingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [capital, setCapital] = useState("");
  const [riskPct, setRiskPct] = useState("");
  const [maxWeight, setMaxWeight] = useState("");

  async function load() {
    const payload = await getPaper();
    setBook(payload);
    setCapital(String(payload.settings.starting_capital));
    setRiskPct(String(+(payload.settings.risk_pct * 100).toFixed(2)));
    setMaxWeight(String(+(payload.settings.max_weight * 100).toFixed(2)));
    setError(null);
    return payload;
  }

  useEffect(() => {
    load().catch((err: Error) => setError(err.message));
  }, []);

  const known = useMemo(() => new Set(candidates.map((row) => row.symbol)), [candidates]);
  const typed = symbol.trim().toUpperCase();

  useEffect(() => {
    if (!typed || !known.has(typed)) {
      setQuote(null);
      setQuoting(false);
      setQuoteError(typed.length >= 3 && !known.has(typed) ? `${typed} is not in this universe` : null);
      return;
    }
    let cancel = false;
    setQuote(null);
    setQuoting(true);
    quotePaper(typed, universe, setup)
      .then((plan) => {
        if (!cancel) {
          setQuote(plan);
          setQuoteError(null);
        }
      })
      .catch((err: Error) => {
        if (!cancel) {
          setQuote(null);
          setQuoteError(err.message);
        }
      })
      .finally(() => {
        if (!cancel) setQuoting(false);
      });
    return () => {
      cancel = true;
    };
  }, [typed, universe, setup, known]);

  async function buy() {
    if (!quote) return;
    setBusy(true);
    try {
      setBook(await buyPaper(quote.symbol, universe, setup));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Paper buy failed");
    } finally {
      setBusy(false);
    }
  }

  async function sell(id: string) {
    setBusy(true);
    setSellingId(id);
    try {
      setBook(await sellPaper(id));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Paper sell failed");
    } finally {
      setBusy(false);
      setSellingId(null);
    }
  }

  async function saveSettings() {
    setBusy(true);
    setSaving(true);
    try {
      const next = await savePaperSettings({
        starting_capital: Number(capital),
        risk_pct: Number(riskPct) / 100,
        max_weight: Number(maxWeight) / 100,
      });
      setBook(next);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save settings");
    } finally {
      setBusy(false);
      setSaving(false);
    }
  }

  const lockedCapital = Boolean(book && (book.open.length || book.closed.length));

  return (
    <>
      {error && <p className="error">{error}</p>}
      {!book && !error && <Busy label="Loading the paper book…" />}
      {book && (
        <>
          <section className="cards">
            <article className="card"><div className="k">Equity</div><div className="v">{inr(book.equity)}</div></article>
            <article className="card"><div className="k">Cash</div><div className="v">{inr(book.cash)}</div></article>
            <article className="card"><div className="k">Unrealized</div><div className={`v ${moneyClass(book.unrealized_pnl)}`}>{inr(book.unrealized_pnl)}</div></article>
            <article className="card"><div className="k">Realized</div><div className={`v ${moneyClass(book.realized_pnl)}`}>{inr(book.realized_pnl)}</div></article>
            <article className="card"><div className="k">Open risk</div><div className="v">{inr(book.open_risk_inr)} · {num(book.open_risk_pct, 2)}%</div></article>
            <article className="card"><div className="k">Closed win rate</div><div className="v">{ratioPct(book.stats.win_rate, 0)}</div></article>
            <article className="card"><div className="k">Average R</div><div className="v">{num(book.stats.avg_r, 2)}</div></article>
            <article className="card"><div className="k">Profit factor</div><div className="v">{num(book.stats.profit_factor, 2)}</div></article>
          </section>

          <section className="panel">
            <h2>One-click paper buy</h2>
            <p className="muted">{book.disclaimer} Size is the lesser of 1R risk, the max name weight, and available cash. Shares are whole.</p>
            <div className="filters">
              <label className="field">
                Symbol
                <input
                  list="paper-symbols"
                  value={symbol}
                  onChange={(event) => setSymbol(event.target.value.toUpperCase())}
                  placeholder="Type a symbol"
                />
                <datalist id="paper-symbols">
                  {candidates.map((row) => (
                    <option key={row.symbol} value={row.symbol}>{row.company}</option>
                  ))}
                </datalist>
              </label>
              <label className="field">
                Setup
                <select value={setup} onChange={(event) => setSetup(event.target.value)}>
                  <option value="10pct">10% screen</option>
                  <option value="swing">Swing 2R</option>
                </select>
              </label>
              <button
                className="primary"
                disabled={!quote || busy || Boolean(book.open.some((trade) => trade.symbol === typed && trade.universe === universe))}
                onClick={buy}
              >
                {busy && !sellingId && !saving ? <Busy label="Buying…" /> : "Paper buy"}
              </button>
            </div>
            {quoting && <Busy label="Pricing the paper buy…" />}
            {quoteError && <p className="paper-note error">{quoteError}</p>}
            {quote && (
              <div className="stat-list">
                <div><span>Last close</span><strong>{inr(quote.entry)}</strong></div>
                <div><span>Stop</span><strong className="down">{inr(quote.stop)}</strong></div>
                <div><span>Target</span><strong className="up">{inr(quote.target)}</strong></div>
                <div><span>Shares</span><strong>{quote.qty}</strong></div>
                <div><span>Position</span><strong>{inr(quote.position_value)}</strong></div>
                <div><span>Risk ₹</span><strong>{inr(quote.planned_risk_inr)}</strong></div>
                <div><span>Risk / equity</span><strong>{num(quote.risk_pct_of_equity, 2)}%</strong></div>
                <div><span>Weight</span><strong>{num(quote.weight_pct, 2)}%</strong></div>
                <div><Hint term="rr">R multiple</Hint><strong>{num(quote.rr, 2)}</strong></div>
                <div><Hint term="risk">Stop distance</Hint><strong>{num(quote.risk_pct_price, 2)}%</strong></div>
                <div><span>Buy charges</span><strong>{inr(quote.charges_in)}</strong></div>
                <div><span>Cash after</span><strong>{inr(quote.cash_after)}</strong></div>
                <div><span>Sizing bound</span><strong>{quote.binding}</strong></div>
                <div><Hint term="adv">ADV used</Hint><strong>{quote.adv_participation_pct == null ? "—" : `${num(quote.adv_participation_pct, 3)}%`}</strong></div>
              </div>
            )}
            {quote?.wide_stop && <p className="paper-note">Stop is more than 7% away. The book still sizes it, and the share count falls so the rupee risk stays inside the risk %.</p>}
          </section>

          <section className="panel">
            <h2>Open paper positions ({book.open.length})</h2>
            <div className="table-wrap">
              <table className="grid">
                <thead>
                  <tr>
                    <th className="left">Symbol</th>
                    <th className="left">Setup</th>
                    <th>Qty</th>
                    <th>Entry</th>
                    <th>Mark</th>
                    <th>Stop</th>
                    <th>Target</th>
                    <th>Unrealized</th>
                    <th>Open R</th>
                    <th className="left">Flag</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {book.open.map((trade) => (
                    <tr key={trade.id} onClick={() => onOpen(trade.symbol, trade.universe)}>
                      <td className="left">{trade.symbol}</td>
                      <td className="left">{setupLabel(trade.setup)}</td>
                      <td>{trade.qty}</td>
                      <td>{inr(trade.entry)}</td>
                      <td>{inr(trade.mark)}</td>
                      <td className="down">{inr(trade.stop)}</td>
                      <td className="up">{inr(trade.target)}</td>
                      <td className={moneyClass(trade.unrealized_net)}>{inr(trade.unrealized_net)}</td>
                      <td>{num(trade.open_r, 2)}</td>
                      <td className="left">{trade.flag}</td>
                      <td>
                        <button
                          className="sell"
                          disabled={busy || !trade.id}
                          onClick={(event) => {
                            event.stopPropagation();
                            if (trade.id) sell(trade.id);
                          }}
                        >
                          {sellingId === trade.id ? <Busy label="Selling…" /> : "Paper sell"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {book.open.length === 0 && <p className="muted">No open paper position.</p>}
          </section>

          <section className="panel">
            <h2>Closed paper trades ({book.stats.closed_n})</h2>
            <div className="table-wrap">
              <table className="grid">
                <thead>
                  <tr>
                    <th className="left">Symbol</th>
                    <th className="left">Setup</th>
                    <th>Qty</th>
                    <th>Entry</th>
                    <th>Exit</th>
                    <th>Net P&L</th>
                    <th>Return</th>
                    <th>R</th>
                    <th className="left">Outcome</th>
                  </tr>
                </thead>
                <tbody>
                  {book.closed.map((trade) => (
                    <tr key={trade.id} onClick={() => onOpen(trade.symbol, trade.universe)}>
                      <td className="left">{trade.symbol}</td>
                      <td className="left">{setupLabel(trade.setup)}</td>
                      <td>{trade.qty}</td>
                      <td>{inr(trade.entry)}</td>
                      <td>{inr(trade.exit)}</td>
                      <td className={moneyClass(trade.net_pnl)}>{inr(trade.net_pnl)}</td>
                      <td>{num(trade.return_pct, 2)}%</td>
                      <td>{num(trade.r_multiple, 2)}</td>
                      <td className="left">{trade.outcome}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted">{book.charges_note}</p>
          </section>

          <section className="panel">
            <h2>Book settings</h2>
            <div className="filters">
              <label className="field">
                Starting capital ₹
                <input value={capital} disabled={lockedCapital} onChange={(event) => setCapital(event.target.value)} />
              </label>
              <label className="field">
                Risk per trade %
                <input value={riskPct} onChange={(event) => setRiskPct(event.target.value)} />
              </label>
              <label className="field">
                Max name weight %
                <input value={maxWeight} onChange={(event) => setMaxWeight(event.target.value)} />
              </label>
              <button disabled={busy} onClick={saveSettings}>{saving ? <Busy label="Saving…" /> : "Save"}</button>
            </div>
            {lockedCapital && <p className="muted">Starting capital stays fixed after the first paper trade. Risk % and max weight apply to the next buy.</p>}
          </section>
        </>
      )}
    </>
  );
}
