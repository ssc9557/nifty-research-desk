import { useMemo, useState } from "react";
import { timeWatchlist } from "../api";
import { Busy } from "../Busy";
import { Hint } from "../Hint";
import { downloadCsv, inr, num } from "../format";
import type { WatchAction, WatchBoard, WatchRow } from "../types";
import { mergeWatchlist, parseWatchlistText } from "../watchlist";

const FILTERS: { id: "all" | WatchAction; label: string }[] = [
  { id: "all", label: "All" },
  { id: "buy_window", label: "Buy window" },
  { id: "wait_pullback", label: "Wait pullback" },
  { id: "wait_setup", label: "Wait setup" },
  { id: "hold", label: "Hold" },
  { id: "trim", label: "Trim" },
  { id: "sell_window", label: "Sell window" },
];

function actionClass(action: WatchAction) {
  if (action === "buy_window") return "bull";
  if (action === "sell_window") return "bear";
  if (action === "trim" || action === "wait_pullback") return "hot";
  return "neutral";
}

const EXPORT_COLS = [
  "symbol",
  "company",
  "action_label",
  "when",
  "asof",
  "price",
  "buy_zone_low",
  "buy_zone_high",
  "stop",
  "target",
  "rsi14",
  "held",
];

export function Watchlist({
  universe,
  watchlist,
  onWatchlist,
  onOpen,
}: {
  universe: string;
  watchlist: string[];
  onWatchlist: (symbols: string[]) => void;
  onOpen: (symbol: string) => void;
}) {
  const [paste, setPaste] = useState("");
  const [board, setBoard] = useState<WatchBoard | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [filter, setFilter] = useState<(typeof FILTERS)[number]["id"]>("all");
  const [note, setNote] = useState<string | null>(null);

  const rows = useMemo(() => {
    const all = board?.rows || [];
    if (filter === "all") return all;
    return all.filter((row) => row.action === filter);
  }, [board, filter]);

  async function analyze(symbols: string[], text: string) {
    setBusy(true);
    setError(null);
    try {
      const payload = await timeWatchlist({ symbols, text, universe, refresh: true });
      setBoard(payload);
      const timed = payload.rows.map((row) => row.symbol);
      onWatchlist(mergeWatchlist(watchlist, timed));
      setNote(
        payload.skipped.length
          ? `Timed ${payload.count} names. ${payload.skipped.length} extra tickers were skipped (limit 40).`
          : `Timed ${payload.count} names from the last daily close.`,
      );
    } catch (err) {
      setBoard(null);
      setError(err instanceof Error ? err.message : "Could not time the watchlist");
    } finally {
      setBusy(false);
    }
  }

  async function onFile(file: File | undefined) {
    if (!file) return;
    const text = await file.text();
    setPaste(text);
    const parsed = parseWatchlistText(text);
    if (!parsed.length) {
      setError("No NSE symbols found in that file. Use a Symbol column or one ticker per line.");
      return;
    }
    await analyze(mergeWatchlist(watchlist, parsed), text);
  }

  return (
    <>
      <section className="panel">
        <h2>Watchlist timing</h2>
        <p>
          Upload a watchlist and the desk labels each name with a buy, wait, hold, trim, or sell window
          from the last daily close. This is a research read of the swing rules, not a trade instruction.
        </p>
        <div className="watch-upload">
          <label className="field">
            Upload CSV or TXT
            <input
              type="file"
              accept=".csv,.txt,.tsv,text/csv,text/plain"
              disabled={busy}
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                onFile(file).catch((err: Error) => setError(err.message));
              }}
            />
          </label>
          <label className="field grow-field">
            Or paste tickers
            <textarea
              value={paste}
              onChange={(event) => setPaste(event.target.value)}
              placeholder={"RELIANCE\nTCS\nNSE:INFY\nSymbol\nHDFCBANK"}
              rows={5}
            />
          </label>
        </div>
        <div className="actions">
          <button
            className="primary"
            disabled={busy}
            onClick={() => analyze(watchlist, paste)}
          >
            {busy ? <Busy label="Timing names…" /> : "Time buy / sell windows"}
          </button>
          <button
            disabled={busy || !watchlist.length}
            onClick={() => analyze(watchlist, "")}
          >
            {busy ? <Busy label="Timing names…" /> : `Time saved watchlist (${watchlist.length})`}
          </button>
          <button
            onClick={() =>
              downloadCsv("watchlist-sample.csv", [{ Symbol: "RELIANCE" }, { Symbol: "TCS" }, { Symbol: "INFY" }], ["Symbol"])
            }
          >
            Download sample CSV
          </button>
          <button
            disabled={!watchlist.length}
            onClick={() => {
              onWatchlist([]);
              setBoard(null);
              setNote("Watchlist cleared.");
            }}
          >
            Clear watchlist
          </button>
        </div>
        {busy && <Busy label="Loading daily bars and timing each name…" />}
        {note && <p className="muted">{note}</p>}
        {error && <p className="error">{error}</p>}
        {watchlist.length > 0 && (
          <div className="chips" style={{ marginTop: 10 }}>
            {watchlist.map((symbol) => (
              <button key={symbol} className="chip" onClick={() => onOpen(symbol)}>
                {symbol}
              </button>
            ))}
          </div>
        )}
      </section>

      {board && (
        <>
          <section className="cards">
            <div className="card"><div className="k">As of</div><div className="v">{board.asof || "—"}</div></div>
            <div className="card"><div className="k">Buy window</div><div className="v up">{board.counts.buy_window || 0}</div></div>
            <div className="card"><div className="k">Wait</div><div className="v">{(board.counts.wait_pullback || 0) + (board.counts.wait_setup || 0)}</div></div>
            <div className="card"><div className="k">Hold</div><div className="v">{board.counts.hold || 0}</div></div>
            <div className="card"><div className="k">Sell / trim</div><div className="v down">{(board.counts.sell_window || 0) + (board.counts.trim || 0)}</div></div>
          </section>

          {board.regime_ok === false && (
            <div className="warn-banner">The benchmark is below its 50-day average. Buy windows are held back until the index trend turns up.</div>
          )}

          <section className="panel">
            <h2>How the windows are timed</h2>
            <ul className="notes">
              {board.rules.map((rule) => (
                <li key={rule}>{rule}</li>
              ))}
            </ul>
          </section>

          <section className="panel">
            <div className="filters">
              {FILTERS.map((item) => (
                <button
                  key={item.id}
                  className={filter === item.id ? "active" : ""}
                  onClick={() => setFilter(item.id)}
                >
                  {item.label}
                </button>
              ))}
              <button
                onClick={() => downloadCsv("watchlist-timing.csv", rows as unknown as Record<string, unknown>[], EXPORT_COLS)}
              >
                Export CSV ({rows.length})
              </button>
            </div>
            <div className="table-wrap" style={{ marginTop: 12 }}>
              <table className="grid watch-grid">
                <thead>
                  <tr>
                    <th className="left">Symbol</th>
                    <th className="left">Window</th>
                    <th className="left">When</th>
                    <th>Price</th>
                    <th>Buy zone</th>
                    <th>Stop</th>
                    <th>Target</th>
                    <th><Hint term="rsi14">RSI</Hint></th>
                    <th><Hint term="vs_ema20">vs EMA20</Hint></th>
                    <th>Held</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row: WatchRow) => (
                    <tr key={row.symbol} onClick={() => onOpen(row.symbol)}>
                      <td className="left">
                        <strong>{row.symbol}</strong>
                        <div className="muted">{row.company}</div>
                      </td>
                      <td className="left">
                        <span className={`chip ${actionClass(row.action)}`}>{row.action_label}</span>
                      </td>
                      <td className="left when">{row.when}</td>
                      <td>{inr(row.price)}</td>
                      <td>
                        {row.buy_zone_low != null && row.buy_zone_high != null
                          ? `${inr(row.buy_zone_low)}–${inr(row.buy_zone_high)}`
                          : "—"}
                      </td>
                      <td className="down">{inr(row.stop)}</td>
                      <td className="up">{inr(row.target)}</td>
                      <td>{num(row.rsi14, 1)}</td>
                      <td>{row.dist_ema20_pct != null ? `${num(row.dist_ema20_pct, 2)}%` : "—"}</td>
                      <td>{row.held ? "Paper" : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length === 0 && <p className="muted">No names in this filter.</p>}
            <p className="muted" style={{ marginTop: 10 }}>{board.disclaimer}</p>
          </section>
        </>
      )}
    </>
  );
}
