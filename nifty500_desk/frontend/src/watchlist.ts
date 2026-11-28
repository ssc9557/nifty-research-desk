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
