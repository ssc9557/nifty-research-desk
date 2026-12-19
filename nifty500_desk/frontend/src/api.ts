import type { Basket, Candidate, PaperBook, PaperTrade, ScreenStatus, SectorBoard, SectorJob, SectorSummary, Snapshot, SwingBoard, SymbolAnalysis, SymbolDetail, WatchBoard } from "./types";

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = (body as { detail?: string }).detail;
    throw new Error(detail || `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

function withUniverse(url: string, universe: string) {
  const join = url.includes("?") ? "&" : "?";
  return `${url}${join}universe=${encodeURIComponent(universe)}`;
}

export function getUniverses() {
  return getJson<{ id: string; label: string }[]>("/api/universes");
}

export function getSnapshot(universe: string) {
  return getJson<Snapshot>(withUniverse("/api/snapshot", universe));
}

export function getCandidates(universe: string) {
  return getJson<Candidate[]>(withUniverse("/api/candidates", universe));
}

export function getStatus(universe: string) {
  return getJson<ScreenStatus>(withUniverse("/api/screen/status", universe));
}

export function getSymbol(symbol: string, universe: string) {
  return getJson<SymbolDetail>(withUniverse(`/api/symbol/${encodeURIComponent(symbol)}`, universe));
}

export function getSymbolAnalysis(symbol: string, universe: string) {
  return getJson<SymbolAnalysis>(withUniverse(`/api/symbol/${encodeURIComponent(symbol)}/analysis`, universe));
}

export function getBasket(universe: string) {
  return getJson<Basket>(withUniverse("/api/basket", universe));
}

export function getSwing(universe: string) {
  return getJson<SwingBoard>(withUniverse("/api/swing", universe));
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const payload = await res.json().catch(() => ({}));
    const detail = (payload as { detail?: string }).detail;
    throw new Error(detail || `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export function getPaper() {
  return getJson<PaperBook>("/api/paper");
}

export function quotePaper(symbol: string, universe: string, setup: string) {
  const query = new URLSearchParams({ symbol, universe, setup });
  return getJson<PaperTrade>(`/api/paper/quote?${query.toString()}`);
}

export function buyPaper(symbol: string, universe: string, setup: string) {
  return postJson<PaperBook>("/api/paper/buy", { symbol, universe, setup });
}

export function sellPaper(id: string) {
  return postJson<PaperBook>("/api/paper/sell", { id });
}

export function savePaperSettings(settings: { starting_capital?: number; risk_pct?: number; max_weight?: number }) {
  return postJson<PaperBook>("/api/paper/settings", settings);
}

export function getSectors(universe: string) {
  return getJson<{ universe: string; sectors: SectorSummary[] }>(withUniverse("/api/sectors", universe));
}

export function getSectorBoard(universe: string, sector: string) {
  const query = new URLSearchParams({ universe, sector });
  return getJson<SectorBoard>(`/api/sectors/board?${query.toString()}`);
}

export function getSectorStatus() {
  return getJson<SectorJob>("/api/sectors/status");
}

export async function refreshSector(universe: string, sector: string): Promise<SectorJob> {
  const query = new URLSearchParams({ universe, sector });
  const res = await fetch(`/api/sectors/refresh?${query.toString()}`, { method: "POST" });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = (body as { detail?: string }).detail;
    throw new Error(detail || `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<SectorJob>;
}

export function timeWatchlist(payload: { symbols: string[]; text: string; universe: string; refresh?: boolean }) {
  return postJson<WatchBoard>("/api/watchlist/timing", payload);
}

export async function startScreen(universe: string): Promise<ScreenStatus> {
  const res = await fetch(withUniverse("/api/screen", universe), { method: "POST" });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = (body as { detail?: string }).detail;
    throw new Error(detail || `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<ScreenStatus>;
}
