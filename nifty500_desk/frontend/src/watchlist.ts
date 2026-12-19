const KEY = "nifty-desk-watchlist";

export function readWatchlist(): string[] {
  try {
    const raw = JSON.parse(localStorage.getItem(KEY) || "[]") as unknown;
    return Array.isArray(raw) ? raw.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

export function writeWatchlist(symbols: string[]) {
  localStorage.setItem(KEY, JSON.stringify(symbols));
}

export function mergeWatchlist(current: string[], incoming: string[]): string[] {
  const seen = new Set(current.map((item) => item.toUpperCase()));
  const next = [...current];
  for (const raw of incoming) {
    const symbol = raw.trim().toUpperCase();
    if (!symbol || seen.has(symbol)) continue;
    seen.add(symbol);
    next.push(symbol);
  }
  return next;
}

export function parseWatchlistText(text: string): string[] {
  const found: string[] = [];
  const seen = new Set<string>();
  for (const line of text.replace(/^\uFEFF/, "").split(/\r?\n/)) {
    const cells = line.split(/[,;\t|]/).map((cell) => cell.trim()).filter(Boolean);
    for (const cell of cells) {
      const symbol = cell
        .toUpperCase()
        .replace(/^NSE:/, "")
        .replace(/^BSE:/, "")
        .replace(/\.NS$/, "")
        .replace(/\.BO$/, "")
        .split(/\s+/)[0];
      if (!symbol || ["SYMBOL", "TICKER", "INSTRUMENT", "NSE", "BSE", "EQ", "QTY"].includes(symbol)) continue;
      if (!/^[A-Z0-9][A-Z0-9.&-]{0,19}$/.test(symbol) || seen.has(symbol)) continue;
      seen.add(symbol);
      found.push(symbol);
      break;
    }
  }
  return found;
}
