import { useCallback, useEffect, useRef, useState } from "react";
import { getCandidates, getSnapshot, getStatus, getUniverses, startScreen } from "./api";
import { Busy } from "./Busy";
import { Overview } from "./views/Overview";
import { Paper } from "./views/Paper";
import { RiskBook } from "./views/RiskBook";
import { Screener } from "./views/Screener";
import { Sectors } from "./views/Sectors";
import { Swing } from "./views/Swing";
import { SymbolView } from "./views/SymbolView";
import { Watchlist } from "./views/Watchlist";
import type { Candidate, ScreenStatus, Snapshot, View } from "./types";
import { readWatchlist, writeWatchlist } from "./watchlist";

export function App() {
  const [view, setView] = useState<View>("overview");
  const [symbol, setSymbol] = useState<string | null>(null);
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [status, setStatus] = useState<ScreenStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [watchlist, setWatchlist] = useState<string[]>(() => readWatchlist());
  const [returnView, setReturnView] = useState<View>("screener");
  const [symbolMode, setSymbolMode] = useState<"screen" | "swing">("screen");
  const [universe, setUniverse] = useState(() => localStorage.getItem("nifty-desk-universe") || "nifty500");
  const [starting, setStarting] = useState(false);
  const [parentReady, setParentReady] = useState(false);
  const refreshIdRef = useRef(0);
  const universeRef = useRef(universe);
  universeRef.current = universe;
  const [universes, setUniverses] = useState<{ id: string; label: string }[]>([
    { id: "nifty500", label: "Nifty 500" },
    { id: "midcap150", label: "Nifty Midcap 150" },
    { id: "smallcap250", label: "Nifty Smallcap 250" },
  ]);

  const refresh = useCallback(async () => {
    if (universeRef.current !== universe) return;
    const refreshId = ++refreshIdRef.current;
    setParentReady(false);
    try {
      const [snap, rows, job] = await Promise.all([
        getSnapshot(universe),
        getCandidates(universe),
        getStatus(universe),
      ]);
      if (refreshId !== refreshIdRef.current) return;
      setSnapshot(snap);
      setCandidates(rows);
      setStatus(job);
      setError(null);
    } catch (err) {
      if (refreshId !== refreshIdRef.current) return;
      throw err;
    } finally {
      if (refreshId === refreshIdRef.current) setParentReady(true);
    }
  }, [universe]);

  useEffect(() => {
    getUniverses().then(setUniverses).catch(() => undefined);
  }, []);

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, [refresh]);

  useEffect(() => {
    if (status?.state !== "running") return;
    let cancel = false;
    const timer = window.setInterval(() => {
      getStatus(universe)
        .then((job) => {
          if (cancel || universeRef.current !== universe) return;
          setStatus(job);
          if (job.state === "done") {
            refresh().catch((err: Error) => setError(err.message));
          }
          if (job.state === "error") setError(job.error || "Screen failed");
        })
        .catch((err: Error) => {
          if (!cancel && universeRef.current === universe) setError(err.message);
        });
    }, 1000);
    return () => {
      cancel = true;
      window.clearInterval(timer);
    };
  }, [status?.state, refresh, universe]);

  function openSymbol(next: string, nextUniverse?: string) {
    if (nextUniverse && nextUniverse !== universe) {
      localStorage.setItem("nifty-desk-universe", nextUniverse);
      refreshIdRef.current += 1;
      setUniverse(nextUniverse);
      setSnapshot(null);
      setCandidates([]);
      setError(null);
      setParentReady(false);
    }
    const from = view === "symbol" ? returnView : view;
    setReturnView(from);
    setSymbolMode(from === "swing" ? "swing" : "screen");
    setSymbol(next);
    setView("symbol");
  }

  function toggleWatch(next: string) {
    setWatchlist((current) => {
      const updated = current.includes(next) ? current.filter((item) => item !== next) : [...current, next];
      writeWatchlist(updated);
      return updated;
    });
  }

  function replaceWatchlist(symbols: string[]) {
    writeWatchlist(symbols);
    setWatchlist(symbols);
  }

  async function run() {
    setError(null);
    setStarting(true);
    try {
      const job = await startScreen(universe);
      setStatus(job);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start screen");
    } finally {
      setStarting(false);
    }
  }

  const running = starting || status?.state === "running";
  const progress = status && status.total > 0 ? Math.round((status.chunk / status.total) * 100) : 0;
  const disclaimer = snapshot?.disclaimer || "Research hypothesis only. Past hit rates are not forecasts. Not financial advice.";

  const label = universes.find((item) => item.id === universe)?.label || "Nifty 500";

  return (
    <div className="app">
      <header className="header">
        <div className="brand">
          <strong>{label.toUpperCase()}</strong>
          <span>As of {status?.asof || snapshot?.summary.asof || "—"} · {snapshot?.scored ?? "—"} names</span>
        </div>
        <label className="field">
          Universe
          <select
            value={universe}
            onChange={(event) => {
              const next = event.target.value;
              localStorage.setItem("nifty-desk-universe", next);
              refreshIdRef.current += 1;
              setUniverse(next);
              setSnapshot(null);
              setCandidates([]);
              setError(null);
              setParentReady(false);
            }}
          >
            {universes.map((item) => (
              <option key={item.id} value={item.id}>{item.label}</option>
            ))}
          </select>
        </label>
        <nav className="nav">
          <button className={view === "overview" ? "active" : ""} onClick={() => setView("overview")}>Overview</button>
          <button className={view === "screener" ? "active" : ""} onClick={() => setView("screener")}>Screener</button>
          <button className={view === "sectors" ? "active" : ""} onClick={() => setView("sectors")}>Sectors</button>
          <button className={view === "swing" ? "active" : ""} onClick={() => setView("swing")}>Swing</button>
          <button className={view === "watchlist" ? "active" : ""} onClick={() => setView("watchlist")}>Watchlist</button>
          <button className={view === "risk" ? "active" : ""} onClick={() => setView("risk")}>Risk book</button>
          <button className={view === "paper" ? "active" : ""} onClick={() => setView("paper")}>Paper</button>
          <button className={view === "symbol" ? "active" : ""} onClick={() => setView("symbol")}>
            {symbol || "Symbol"}
          </button>
        </nav>
        <div className="grow" />
        <div className="runbox">
          {running && (
            <div className={status?.total ? "progress" : "progress indeterminate"} title={status?.message}>
              <div style={{ width: status?.total ? `${progress}%` : undefined }} />
            </div>
          )}
          <div className="muted">{running ? status?.message || "Starting screen" : status?.state === "error" ? "Last run failed" : "Cache ready"}</div>
          <button className="primary" onClick={run} disabled={running}>
            {running ? <Busy label="Running" /> : "Run screen"}
          </button>
        </div>
      </header>
      <div className="banner">{disclaimer} No orders are sent from this desk.</div>
      {error && <div className="warn-banner">{error}</div>}
      <main className="main">
        {!snapshot && !error && view !== "sectors" && view !== "watchlist" && view !== "paper" && (
          <Busy label="Loading the last screen…" />
        )}
        {snapshot && view === "overview" && (
          <Overview snapshot={snapshot} candidates={candidates} onOpen={openSymbol} />
        )}
        {snapshot && view === "screener" && (
          <Screener rows={candidates} watchlist={watchlist} onToggleWatch={toggleWatch} onOpen={openSymbol} />
        )}
        {view === "sectors" && <Sectors universe={universe} onOpen={openSymbol} />}
        {view === "swing" && <Swing universe={universe} onOpen={openSymbol} />}
        {view === "watchlist" && (
          <Watchlist universe={universe} watchlist={watchlist} onWatchlist={replaceWatchlist} onOpen={openSymbol} />
        )}
        {view === "symbol" && !symbol && (
          <section className="panel">
            <h2>Symbol</h2>
            <p className="muted">Pick a name from the latest screen, then use Analysis for the full daily technical read.</p>
            <label className="field" style={{ maxWidth: 320, marginTop: 12 }}>
              Ticker
              <input
                list="symbol-picker"
                placeholder="Type a symbol"
                onKeyDown={(event) => {
                  if (event.key !== "Enter") return;
                  const value = (event.target as HTMLInputElement).value.trim().toUpperCase();
                  if (value) openSymbol(value);
                }}
                onChange={(event) => {
                  const value = event.target.value.trim().toUpperCase();
                  if (candidates.some((row) => row.symbol === value) || watchlist.includes(value)) openSymbol(value);
                }}
              />
              <datalist id="symbol-picker">
                {candidates.map((row) => (
                  <option key={row.symbol} value={row.symbol}>{row.company}</option>
                ))}
              </datalist>
            </label>
          </section>
        )}
        {view === "symbol" && symbol && (
          <SymbolView
            symbol={symbol}
            universe={universe}
            mode={symbolMode}
            watched={watchlist.includes(symbol)}
            onToggleWatch={toggleWatch}
            onBack={() => setView(returnView === "symbol" ? "screener" : returnView)}
          />
        )}
        {view === "risk" && <RiskBook universe={universe} candidates={candidates} parentReady={parentReady} onOpen={openSymbol} />}
        {view === "paper" && <Paper universe={universe} candidates={candidates} onOpen={openSymbol} />}
      </main>
    </div>
  );
}
