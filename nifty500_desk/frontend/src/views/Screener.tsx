import { useMemo, useState } from "react";
import {
  flexRender,
  getCoreRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { Hint } from "../Hint";
import { crore, downloadCsv, inr, num, ratioPct } from "../format";
import type { Candidate } from "../types";

const EXPORT_COLS = [
  "symbol",
  "company",
  "industry",
  "score",
  "price",
  "rsi14",
  "adx14",
  "roc20",
  "hit_rate_20d_10pct",
  "exp_move_15d_pct",
  "risk_pct",
  "rr_to_10pct",
  "adv_inr",
  "reasons",
];

export function Screener({
  rows,
  watchlist,
  onToggleWatch,
  onOpen,
}: {
  rows: Candidate[];
  watchlist: string[];
  onToggleWatch: (symbol: string) => void;
  onOpen: (symbol: string) => void;
}) {
  const [industry, setIndustry] = useState("all");
  const [query, setQuery] = useState("");
  const [aOnly, setAOnly] = useState(false);
  const [watchOnly, setWatchOnly] = useState(false);
  const [minScore, setMinScore] = useState(0);
  const [rsiMin, setRsiMin] = useState(0);
  const [rsiMax, setRsiMax] = useState(100);
  const [minRr, setMinRr] = useState(0);
  const [minAdvCr, setMinAdvCr] = useState(0);
  const [sorting, setSorting] = useState<SortingState>([{ id: "score", desc: true }]);

  const industries = useMemo(
    () => Array.from(new Set(rows.map((row) => row.industry).filter(Boolean))).sort(),
    [rows],
  );

  const filtered = useMemo(() => {
    const q = query.trim().toUpperCase();
    return rows.filter((row) => {
      if (industry !== "all" && row.industry !== industry) return false;
      if (aOnly && !row.a_tier) return false;
      if (watchOnly && !watchlist.includes(row.symbol)) return false;
      if (q && !row.symbol.includes(q) && !(row.company || "").toUpperCase().includes(q)) return false;
      if ((row.score || 0) < minScore) return false;
      const rsi = row.rsi14;
      if (rsi != null && (rsi < rsiMin || rsi > rsiMax)) return false;
      if ((row.rr_to_10pct || 0) < minRr) return false;
      if ((row.adv_inr || 0) / 1e7 < minAdvCr) return false;
      return true;
    });
  }, [rows, industry, query, aOnly, watchOnly, watchlist, minScore, rsiMin, rsiMax, minRr, minAdvCr]);

  const columns = useMemo<ColumnDef<Candidate>[]>(
    () => [
      {
        id: "watch",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <button
            className={watchlist.includes(row.original.symbol) ? "active" : ""}
            onClick={(event) => {
              event.stopPropagation();
              onToggleWatch(row.original.symbol);
            }}
          >
            {watchlist.includes(row.original.symbol) ? "★" : "☆"}
          </button>
        ),
      },
      { accessorKey: "symbol", header: "Symbol", meta: { left: true } },
      { accessorKey: "industry", header: "Industry", meta: { left: true } },
      { accessorKey: "score", header: () => <Hint term="score">Score</Hint>, cell: ({ getValue }) => num(getValue() as number, 0) },
      { accessorKey: "price", header: "Price", cell: ({ getValue }) => inr(getValue() as number) },
      { accessorKey: "rsi14", header: () => <Hint term="rsi14">RSI</Hint>, cell: ({ getValue }) => num(getValue() as number, 1) },
      { accessorKey: "adx14", header: () => <Hint term="adx">ADX</Hint>, cell: ({ getValue }) => num(getValue() as number, 0) },
      { accessorKey: "roc20", header: () => <Hint term="roc20">ROC20</Hint>, cell: ({ getValue }) => num(getValue() as number, 1) },
      {
        accessorKey: "hit_rate_20d_10pct",
        header: () => <Hint term="hit20">Hit20</Hint>,
        cell: ({ getValue }) => ratioPct(getValue() as number, 0),
      },
      { accessorKey: "exp_move_15d_pct", header: () => <Hint term="atr15">ATR15</Hint>, cell: ({ getValue }) => num(getValue() as number, 1) },
      { accessorKey: "risk_pct", header: () => <Hint term="risk">Risk%</Hint>, cell: ({ getValue }) => num(getValue() as number, 1) },
      { accessorKey: "rr_to_10pct", header: () => <Hint term="rr">RR</Hint>, cell: ({ getValue }) => num(getValue() as number, 2) },
      { accessorKey: "adv_inr", header: () => <Hint term="adv">ADV</Hint>, cell: ({ getValue }) => crore(getValue() as number) },
      {
        accessorKey: "reasons",
        header: "Reasons",
        meta: { left: true },
        cell: ({ getValue }) => <span className="ellipsis">{String(getValue() || "")}</span>,
      },
    ],
    [onToggleWatch, watchlist],
  );

  const table = useReactTable({
    data: filtered,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
  });

  return (
    <section className="panel">
      <div className="filters">
        <label className="field">
          Search
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Symbol or name" />
        </label>
        <label className="field">
          Industry
          <select value={industry} onChange={(event) => setIndustry(event.target.value)}>
            <option value="all">All</option>
            {industries.map((name) => (
              <option key={name} value={name}>{name}</option>
            ))}
          </select>
        </label>
        <label className="field">
          <Hint term="score">Min score</Hint>
          <input type="number" value={minScore} min={0} onChange={(event) => setMinScore(Number(event.target.value))} />
        </label>
        <label className="field">
          <Hint term="rsi14">RSI min</Hint>
          <input type="number" value={rsiMin} onChange={(event) => setRsiMin(Number(event.target.value))} />
        </label>
        <label className="field">
          <Hint term="rsi14">RSI max</Hint>
          <input type="number" value={rsiMax} onChange={(event) => setRsiMax(Number(event.target.value))} />
        </label>
        <label className="field">
          <Hint term="rr">Min RR</Hint>
          <input type="number" step="0.1" value={minRr} onChange={(event) => setMinRr(Number(event.target.value))} />
        </label>
        <label className="field">
          <Hint term="adv">Min ADV (Cr)</Hint>
          <input type="number" value={minAdvCr} onChange={(event) => setMinAdvCr(Number(event.target.value))} />
        </label>
        <label className="check"><input type="checkbox" checked={aOnly} onChange={(event) => setAOnly(event.target.checked)} /> <Hint term="a_tier">A-tier only</Hint></label>
        <label className="check"><input type="checkbox" checked={watchOnly} onChange={(event) => setWatchOnly(event.target.checked)} /> Watchlist</label>
        <button
          onClick={() =>
            downloadCsv(
              "nifty500-screen.csv",
              filtered as unknown as Record<string, unknown>[],
              EXPORT_COLS,
            )
          }
        >
          Export CSV ({filtered.length})
        </button>
      </div>
      <div className="table-wrap" style={{ marginTop: 12 }}>
        <table className="grid">
          <thead>
            {table.getHeaderGroups().map((group) => (
              <tr key={group.id}>
                {group.headers.map((header) => {
                  const left = (header.column.columnDef.meta as { left?: boolean } | undefined)?.left;
                  return (
                    <th
                      key={header.id}
                      className={left ? "left" : undefined}
                      onClick={header.column.getToggleSortingHandler()}
                    >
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
              <tr key={row.id} onClick={() => onOpen(row.original.symbol)}>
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
  );
}
