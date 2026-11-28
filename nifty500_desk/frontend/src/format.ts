export function pct(value: number | null | undefined, digits = 1): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${value.toFixed(digits)}%`;
}

export function num(value: number | null | undefined, digits = 1): string {
  if (value == null || Number.isNaN(value)) return "—";
  return value.toFixed(digits);
}

export function inr(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return value.toLocaleString("en-IN", { maximumFractionDigits: 2 });
}

export function crore(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${(value / 1e7).toFixed(1)} Cr`;
}

export function ratioPct(value: number | null | undefined, digits = 0): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

export function signedPct(value: number | null | undefined, digits = 1): string {
  if (value == null || Number.isNaN(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${value.toFixed(digits)}%`;
}

export function moveColor(exp: number): string {
  const t = Math.max(0, Math.min(1, (exp - 5) / 20));
  const r = Math.round(90 + (0 - 90) * t);
  const g = Math.round(70 + (255 - 70) * t);
  const b = Math.round(160 + (136 - 160) * t);
  return `rgb(${r},${g},${b})`;
}

export function downloadCsv(filename: string, rows: Record<string, unknown>[], columns: string[]) {
  const lines = [
    columns.join(","),
    ...rows.map((row) =>
      columns
        .map((col) => {
          const raw = row[col];
          const text = raw == null ? "" : String(raw);
          return `"${text.replaceAll('"', '""')}"`;
        })
        .join(","),
    ),
  ];
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
