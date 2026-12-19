import { useEffect, useMemo, useRef, useState } from "react";
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { getSectorBoard, getSectorStatus, getSectors, refreshSector } from "../api";
import { Busy } from "../Busy";
import { downloadCsv, inr, num, pct } from "../format";
import type { SectorBoard, SectorCompany, SectorJob, SectorSummary } from "../types";

const EXPORT_COLS = [
  "symbol",
  "company",
  "sector",
  "price",
  "market_cap",
  "revenue",
  "revenue_basis",
  "net_profit",
  "profit_basis",
  "ebitda",
  "ebitda_basis",
  "eps",
  "trailing_pe",
  "forward_pe",
  "price_to_book",
  "ev_ebitda",
  "roe",
  "profit_margin",
  "operating_margin",
  "revenue_growth",
  "earnings_growth",
  "debt_to_equity",
  "dividend_yield",
  "fetched_at",
  "error",
];

function rupeeCrore(value: number | null | undefined, basis?: string | null): string {
  if (value == null || Number.isNaN(value)) return "—";
  const text = `${(value / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 1, minimumFractionDigits: 1 })} Cr`;
  return basis === "annual" ? `${text} FY` : text;
}

function pe(value: number | null): string {
  if (value == null || value <= 0) return "—";
  return num(value, 1);
}

function stamp(value: string | null): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return `${date.toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" })} IST`;
}

function median(values: number[]): number | null {
  if (!values.length) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

export function Sectors({ universe, onOpen }: { universe: string; onOpen: (symbol: string) => void }) {
  const [sectors, setSectors] = useState<SectorSummary[]>([]);
  const [sector, setSector] = useState("");
  const [board, setBoard] = useState<SectorBoard | null>(null);
  const [job, setJob] = useState<SectorJob | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [sorting, setSorting] = useState<SortingState>([{ id: "market_cap", desc: true }]);
  const [sectorsLoading, setSectorsLoading] = useState(true);
  const [boardLoading, setBoardLoading] = useState(false);
  const [starting, setStarting] = useState(false);
  const universeRef = useRef(universe);
  universeRef.current = universe;

  useEffect(() => {
    let cancel = false;
    setSector("");
    setBoard(null);
    setError(null);
    setSectorsLoading(true);
    getSectors(universe)
      .then((payload) => {
        if (cancel) return;
        setSectors(payload.sectors);
        const saved = localStorage.getItem(`nifty-desk-sector:${universe}`) || "";
        if (payload.sectors.some((item) => item.sector === saved)) setSector(saved);
      })
      .catch((err: Error) => {
        if (!cancel) setError(err.message);
      })
      .finally(() => {
        if (!cancel) setSectorsLoading(false);
      });
    return () => {
      cancel = true;
    };
  }, [universe]);

  useEffect(() => {
    getSectorStatus()
      .then(setJob)
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!sector) {
      setBoard(null);
      setBoardLoading(false);
      return;
    }
    localStorage.setItem(`nifty-desk-sector:${universe}`, sector);
    let cancel = false;
    setBoard(null);
    setBoardLoading(true);
    getSectorBoard(universe, sector)
      .then((payload) => {
        if (!cancel) setBoard(payload);
      })
      .catch((err: Error) => {
        if (!cancel) setError(err.message);
      })
      .finally(() => {
        if (!cancel) setBoardLoading(false);
      });
    return () => {
      cancel = true;
    };
  }, [universe, sector]);

  const jobRunning = job?.state === "running" && job.sector === sector && job.universe === universe;
  const refreshing = starting || jobRunning;

  useEffect(() => {
    if (!jobRunning) return;
    let cancel = false;
    const timer = window.setInterval(() => {
      Promise.all([getSectorStatus(), getSectorBoard(universe, sector)])
        .then(([status, payload]) => {
          if (cancel) return;
          setJob(status);
          if (status.sector === sector && status.universe === universe) setBoard(payload);
          if (status.state !== "running") {
            const requestedUniverse = universe;
            getSectors(requestedUniverse)
              .then((next) => {
                if (universeRef.current === requestedUniverse) setSectors(next.sectors);
              })
              .catch(() => undefined);
          }
        })
        .catch((err: Error) => {
          if (!cancel) setError(err.message);
        });
    }, 1000);
    return () => {
      cancel = true;
      window.clearInterval(timer);
    };
  }, [jobRunning, universe, sector]);

  async function load() {
    setError(null);
    setStarting(true);
    try {
      setJob(await refreshSector(universe, sector));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load fundamentals");
    } finally {
      setStarting(false);
    }
  }

  const rows = useMemo(() => {
    const q = query.trim().toUpperCase();
    const all = board?.rows || [];
    if (!q) return all;
    return all.filter((row) => row.symbol.includes(q) || row.company.toUpperCase().includes(q));
  }, [board, query]);

  const stats = useMemo(() => {
    const revenue = rows.reduce((sum, row) => sum + (row.revenue || 0), 0);
    const profits = rows.filter((row) => row.net_profit != null && row.net_profit > 0).length;
    const losses = rows.filter((row) => row.net_profit != null && row.net_profit < 0).length;
    const peValues = rows.map((row) => row.trailing_pe).filter((value): value is number => value != null && value > 0);
    return { revenue, profits, losses, medianPe: median(peValues) };
  }, [rows]);

  const columns = useMemo<ColumnDef<SectorCompany>[]>(() => {
    const defs: ColumnDef<SectorCompany>[] = [
      { accessorKey: "symbol", header: "Symbol", meta: { left: true } },
      { accessorKey: "company", header: "Company", meta: { left: true } },
      { accessorKey: "price", header: "Price", cell: ({ getValue }) => inr(getValue() as number | null) },
      { accessorKey: "market_cap", header: "Mkt cap", cell: ({ getValue }) => rupeeCrore(getValue() as number | null) },
      {
        accessorKey: "revenue",
        header: "Revenue",
        cell: ({ row, getValue }) => rupeeCrore(getValue() as number | null, row.original.revenue_basis),
      },
      {
        accessorKey: "net_profit",
        header: "Profit/Loss",
        cell: ({ row, getValue }) => {
          const value = getValue() as number | null;
          const text = rupeeCrore(value, row.original.profit_basis);
          if (value == null) return text;
          return <span className={value >= 0 ? "up" : "down"}>{text}</span>;
        },
      },
      {
        accessorKey: "ebitda",
        header: "EBITDA",
        cell: ({ row, getValue }) => rupeeCrore(getValue() as number | null, row.original.ebitda_basis),
      },
      { accessorKey: "eps", header: "EPS", cell: ({ getValue }) => num(getValue() as number | null, 2) },
      { accessorKey: "trailing_pe", header: "P/E", cell: ({ getValue }) => pe(getValue() as number | null) },
      { accessorKey: "forward_pe", header: "Fwd P/E", cell: ({ getValue }) => pe(getValue() as number | null) },
      { accessorKey: "price_to_book", header: "P/B", cell: ({ getValue }) => num(getValue() as number | null, 2) },
      { accessorKey: "ev_ebitda", header: "EV/EBITDA", cell: ({ getValue }) => num(getValue() as number | null, 1) },
      { accessorKey: "roe", header: "ROE", cell: ({ getValue }) => pct(getValue() as number | null, 1) },
      { accessorKey: "profit_margin", header: "Margin", cell: ({ getValue }) => pct(getValue() as number | null, 1) },
      { accessorKey: "operating_margin", header: "Op. margin", cell: ({ getValue }) => pct(getValue() as number | null, 1) },
      { accessorKey: "revenue_growth", header: "Rev growth", cell: ({ getValue }) => pct(getValue() as number | null, 1) },
      { accessorKey: "earnings_growth", header: "Earn growth", cell: ({ getValue }) => pct(getValue() as number | null, 1) },
      { accessorKey: "debt_to_equity", header: "D/E", cell: ({ getValue }) => num(getValue() as number | null, 2) },
      { accessorKey: "dividend_yield", header: "Div yield", cell: ({ getValue }) => pct(getValue() as number | null, 2) },
    ];
    return defs.map((column) => ({ ...column, sortUndefined: "last" as const }));
  }, []);

  const table = useReactTable({
    data: rows,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  const updated = rows.map((row) => row.fetched_at).filter((value): value is string => Boolean(value)).sort().at(-1) || null;
  const missing = rows.filter((row) => row.error && row.revenue == null && row.trailing_pe == null).length;
  const progress = job && job.total > 0 ? Math.round((job.done / job.total) * 100) : 0;

  return (
    <>
      <section className="panel">
        <h2>Sector fundamentals</h2>
        <p className="muted">{board?.disclaimer || "Pick a sector to list every constituent and its latest reported figures."}</p>
        <div className="filters" style={{ marginTop: 12 }}>
          <label className="field">
            Sector
            <select
              className="wide"
              value={sector}
              onChange={(event) => {
                setQuery("");
                setSector(event.target.value);
              }}
            >
              <option value="">Select a sector</option>
              {sectors.map((item) => (
                <option key={item.sector} value={item.sector}>
                  {item.sector} ({item.count})
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            Search
            <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Symbol or name" />
          </label>
          <button className="primary" onClick={load} disabled={!sector || refreshing}>
            {refreshing ? <Busy label="Loading" /> : board && board.loaded > 0 ? "Refresh fundamentals" : "Load fundamentals"}
          </button>
          <button
            onClick={() => downloadCsv(`${universe}-${sector || "sector"}.csv`, rows as unknown as Record<string, unknown>[], EXPORT_COLS)}
            disabled={!rows.length}
          >
            Export CSV ({rows.length})
          </button>
        </div>
        {refreshing && (
          <div className="runbox" style={{ marginTop: 12 }}>
            <div
              className={!starting && job?.total ? "progress" : "progress indeterminate"}
              title={starting ? undefined : job?.message}
            >
              <div style={{ width: !starting && job?.total ? `${progress}%` : undefined }} />
            </div>
            <Busy label={starting ? "Starting fundamentals…" : job?.message || "Starting fundamentals…"} />
          </div>
        )}
        {job?.state === "error" && job.sector === sector && <p className="error">{job.error || job.message}</p>}
        {error && <p className="error">{error}</p>}
      </section>

      {sectorsLoading && <Busy label="Loading sectors…" />}
      {!sectorsLoading && !sector && <p className="muted">Choose a sector to list its companies.</p>}
      {sector && boardLoading && !board && !error && <Busy label="Loading the constituent list…" />}
      {board && (
        <>
          <section className="cards">
            <div className="card"><div className="k">Companies</div><div className="v">{rows.length}</div></div>
            <div className="card"><div className="k">With figures</div><div className="v">{board.loaded}</div></div>
            <div className="card"><div className="k">Sector revenue</div><div className="v">{stats.revenue ? rupeeCrore(stats.revenue) : "—"}</div></div>
            <div className="card"><div className="k">Median P/E</div><div className="v">{stats.medianPe == null ? "—" : num(stats.medianPe, 1)}</div></div>
            <div className="card"><div className="k">Profit / loss</div><div className="v"><span className="up">{stats.profits}</span> / <span className="down">{stats.losses}</span></div></div>
          </section>
          <section className="panel">
            <div className="filters">
              <span className="muted">
                {board.sector} · updated {stamp(updated)}
                {missing > 0 ? ` · ${missing} names returned no figures` : ""}
              </span>
            </div>
            <div className="table-wrap" style={{ marginTop: 12 }}>
              <table className="grid">
                <thead>
                  {table.getHeaderGroups().map((group) => (
                    <tr key={group.id}>
                      {group.headers.map((header) => {
                        const left = (header.column.columnDef.meta as { left?: boolean } | undefined)?.left;
                        return (
                          <th key={header.id} className={left ? "left" : undefined} onClick={header.column.getToggleSortingHandler()}>
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            {{ asc: " ↑", desc: " ↓" }[header.column.getIsSorted() as string] ?? ""}
                          </th>
                        );
                      })}
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {table.getRowModel().rows.map((row) => (
                    <tr key={row.id} onClick={() => onOpen(row.original.symbol)} title={row.original.error || undefined}>
                      {row.getVisibleCells().map((cell) => {
                        const left = (cell.column.columnDef.meta as { left?: boolean } | undefined)?.left;
                        return (
                          <td key={cell.id} className={left ? "left" : undefined}>
                            {flexRender(cell.column.columnDef.cell, cell.getContext())}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  );
}
