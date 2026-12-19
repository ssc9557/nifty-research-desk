export type Candidate = {
  symbol: string;
  company: string;
  industry: string;
  asof: string;
  price: number | null;
  score: number | null;
  exp_move_15d_pct: number | null;
  hit_rate_20d_10pct: number | null;
  rsi14: number | null;
  adx14: number | null;
  roc20: number | null;
  vol_ratio: number | null;
  stop_hint: number | null;
  risk_pct: number | null;
  rr_to_10pct: number | null;
  adv_inr: number | null;
  reasons: string | null;
  a_tier?: boolean;
  ema20: number | null;
  ema50: number | null;
  dist_52w_high_pct: number | null;
};

export type Regime = {
  nifty_rsi14: number | null;
  nifty_ret_20d_pct: number | null;
  nifty_above_ema50: boolean | null;
  pct_universe_ema_stack_bull: number | null;
  pct_universe_rsi_48_68: number | null;
  asof: string | null;
};

export type RiskMetrics = {
  basket_symbols?: string[];
  basket_total_return_9mo?: number | null;
  basket_sharpe?: number | null;
  basket_max_dd?: number | null;
  basket_var95_daily?: number | null;
  nifty_total_return_9mo?: number | null;
  nifty_sharpe?: number | null;
  information_ratio?: number | null;
  corr_to_nifty?: number | null;
  avg_pairwise_corr_top10?: number | null;
  industry_counts?: Record<string, number>;
  median_risk_pct_top15?: number | null;
  median_rr_top15?: number | null;
  risk_notes?: string[];
};

export type Snapshot = {
  summary: {
    asof?: string | null;
    scored?: number;
    shortlist_n?: number;
    universe_downloaded?: number;
    median_hit_rate_20d?: number;
    pct_stocks_hit20_ge_15?: number;
    note?: string;
  };
  regime: Regime | null;
  risk: RiskMetrics;
  a_tier: Candidate[];
  a_tier_count: number;
  crowded_tape: boolean;
  scored: number;
  disclaimer: string;
};

export type ScreenStatus = {
  state: "idle" | "running" | "done" | "error";
  chunk: number;
  total: number;
  message: string;
  asof: string | null;
  error: string | null;
};

export type Bar = {
  time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  color: string;
};

export type LinePoint = { time: string; value: number };

export type SymbolDetail = {
  row: Candidate;
  bars: Bar[];
  ema20: LinePoint[];
  ema50: LinePoint[];
  stop: number | null;
  target: number | null;
  invalidation: string;
  disclaimer: string;
};

export type SymbolAnalysis = {
  symbol: string;
  company: string | null;
  industry: string | null;
  universe: string;
  asof: string;
  price: number | null;
  verdict: string;
  bias: "bullish" | "bearish" | "neutral";
  trend: string;
  momentum: string;
  bullets: string[];
  trend_block: {
    ema20: number | null;
    ema50: number | null;
    ema200: number | null;
    above_ema20: boolean;
    above_ema50: boolean;
    above_ema200: boolean | null;
    ema_stack_bull: boolean;
    adx14: number | null;
    plus_di: number | null;
    minus_di: number | null;
    dist_ema20_pct: number | null;
    dist_ema50_pct: number | null;
  };
  momentum_block: {
    rsi14: number | null;
    macd: number | null;
    macd_signal: number | null;
    macd_hist: number | null;
    roc20: number | null;
    stoch_k: number | null;
    stoch_d: number | null;
    mfi14: number | null;
    ret_5d_pct: number | null;
    ret_20d_pct: number | null;
  };
  volatility_block: {
    atr14: number | null;
    atr_pct: number | null;
    bb_lower: number | null;
    bb_mid: number | null;
    bb_upper: number | null;
    bb_pos: number | null;
    bb_width_pctile: number | null;
    dist_52w_high_pct: number | null;
    dist_52w_low_pct: number | null;
    high_52w: number | null;
    low_52w: number | null;
  };
  volume_block: {
    vol_ratio: number | null;
    obv_slope_10d: number | null;
    mfi14: number | null;
  };
  levels: {
    support_20d: number | null;
    resistance_20d: number | null;
    screen_stop: number | null;
    screen_target_10pct: number | null;
    screen_risk_pct: number | null;
    screen_rr: number | null;
    swing_stop: number | null;
    swing_target_2r: number | null;
    swing_risk_pct: number | null;
    swing_rr: number | null;
    stop_method: string;
  };
  screen: {
    score: number | null;
    a_tier: boolean;
    hit_rate_20d_10pct: number | null;
    exp_move_15d_pct: number | null;
    stop_hint: number | null;
    rr_to_10pct: number | null;
    reasons: string | null;
  } | null;
  disclaimer: string;
};

export type Point = { date: string; value: number };

export type Basket = {
  symbols: string[];
  equity: Point[];
  drawdown: Point[];
  nifty: Point[];
  metrics: RiskMetrics;
  disclaimer: string;
};

export type View = "overview" | "screener" | "sectors" | "swing" | "watchlist" | "symbol" | "risk" | "paper";

export type WatchAction =
  | "buy_window"
  | "wait_pullback"
  | "wait_setup"
  | "hold"
  | "trim"
  | "sell_window"
  | "no_data";

export type WatchRow = {
  symbol: string;
  company: string;
  industry: string;
  listed_universe?: string | null;
  asof?: string | null;
  price?: number | null;
  action: WatchAction;
  action_label: string;
  when: string;
  held: boolean;
  paper_id?: string | null;
  ema20?: number | null;
  ema50?: number | null;
  rsi14?: number | null;
  adx14?: number | null;
  roc20?: number | null;
  dist_ema20_pct?: number | null;
  buy_zone_low?: number | null;
  buy_zone_high?: number | null;
  stop?: number | null;
  target?: number | null;
  swing_pass?: boolean;
  constructive?: boolean;
  reasons?: string[];
  error?: string | null;
  horizon?: string;
};

export type WatchBoard = {
  universe: string;
  asof: string | null;
  regime_ok: boolean | null;
  count: number;
  skipped: string[];
  counts: Record<string, number>;
  rules: string[];
  rows: WatchRow[];
  disclaimer: string;
};

export type SectorSummary = {
  sector: string;
  count: number;
  loaded: number;
};

export type SectorCompany = {
  symbol: string;
  company: string;
  sector: string;
  price: number | null;
  market_cap: number | null;
  revenue: number | null;
  net_profit: number | null;
  ebitda: number | null;
  ebitda_basis: "ttm" | "annual" | null;
  eps: number | null;
  trailing_pe: number | null;
  forward_pe: number | null;
  price_to_book: number | null;
  ev_ebitda: number | null;
  roe: number | null;
  profit_margin: number | null;
  operating_margin: number | null;
  revenue_growth: number | null;
  earnings_growth: number | null;
  debt_to_equity: number | null;
  dividend_yield: number | null;
  revenue_basis: "ttm" | "annual" | null;
  profit_basis: "ttm" | "annual" | null;
  fetched_at: string | null;
  error: string | null;
};

export type SectorBoard = {
  universe: string;
  sector: string;
  count: number;
  loaded: number;
  rows: SectorCompany[];
  disclaimer: string;
};

export type SectorJob = {
  state: "idle" | "running" | "done" | "error";
  done: number;
  total: number;
  message: string;
  sector: string | null;
  universe: string | null;
  error: string | null;
};

export type PaperTrade = {
  id?: string;
  symbol: string;
  company: string;
  universe: string;
  universe_label: string;
  setup: string;
  asof: string | null;
  entry: number;
  stop: number;
  target: number;
  qty: number;
  risk_per_share: number;
  planned_risk_inr: number;
  planned_reward_inr: number;
  rr: number | null;
  position_value: number;
  charges_in: number;
  equity_at_entry?: number;
  cash_after?: number;
  risk_pct_of_equity: number | null;
  weight_pct: number | null;
  adv_participation_pct: number | null;
  wide_stop: boolean;
  risk_pct_price: number;
  binding?: string;
  note?: string;
  mark?: number | null;
  unrealized_net?: number | null;
  open_r?: number | null;
  flag?: string;
  to_stop_pct?: number | null;
  to_target_pct?: number | null;
  exit?: number;
  exit_asof?: string | null;
  net_pnl?: number;
  gross_pnl?: number;
  return_pct?: number | null;
  r_multiple?: number | null;
  outcome?: string;
  charges_out?: number;
};

export type PaperBook = {
  settings: { starting_capital: number; risk_pct: number; max_weight: number };
  cash: number;
  equity: number;
  realized_pnl: number;
  unrealized_pnl: number;
  open_risk_inr: number;
  open_risk_pct: number | null;
  open: PaperTrade[];
  closed: PaperTrade[];
  stats: {
    closed_n: number;
    wins: number;
    losses: number;
    win_rate: number | null;
    avg_r: number | null;
    profit_factor: number | null;
    net_pnl: number;
  };
  charges_note: string;
  disclaimer: string;
};

export type SwingRow = {
  symbol: string;
  company: string;
  industry: string;
  asof: string;
  price: number;
  ema20: number;
  ema50: number;
  rsi14: number;
  adx14: number;
  roc20: number;
  dist_ema20_pct: number;
  macd_turn: string;
  stop: number;
  risk_pct: number;
  target: number;
  rr: number;
  time_stop_sessions: number;
  adv_inr: number;
  score: number;
};

export type SwingBoard = {
  basis: string;
  rules: string[];
  asof: string | null;
  regime_ok: boolean | null;
  count: number;
  scanned: number;
  funnel: Record<string, number>;
  rows: SwingRow[];
  note?: string;
};
