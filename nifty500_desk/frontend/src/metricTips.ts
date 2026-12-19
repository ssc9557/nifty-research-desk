export type MetricKey =
  | "score"
  | "rsi14"
  | "rr"
  | "roc20"
  | "hit20"
  | "atr15"
  | "a_tier"
  | "adx"
  | "adv"
  | "risk"
  | "ema20"
  | "ema50"
  | "vs_ema20";

export type MetricTip = {
  title: string;
  body: string;
};

export const METRIC_TIPS: Record<MetricKey, MetricTip> = {
  score: {
    title: "Screener score",
    body: "Composite research score from the 10% swing screen. A-tier requires score ≥ 100, meaning the screener score is high enough. Points come from a feasible 15-day move, past +10% hit rate, EMA trend, RSI, ROC20, volume, and reward/risk. It ranks setups. It is not a forecast.",
  },
  rsi14: {
    title: "RSI 14",
    body: "14-session Relative Strength Index. A-tier wants RSI14 between 52 and 66: momentum is up, but not overheated. Readings above 70 are stretched. The desk prefers not to chase that tape.",
  },
  rr: {
    title: "Reward / risk to a 10% target",
    body: "rr_to_10pct is the 10% upside divided by the stop distance. A-tier requires rr_to_10pct ≥ 1.8, so reward to a 10% target is at least 1.8× the stop distance. Example: 5% risk to the stop gives RR 2.0.",
  },
  roc20: {
    title: "ROC20",
    body: "20-session rate of change: how far price moved over the last 20 trading days, in percent. A-tier wants roc20 between 3 and 18: the 20-day return is positive, but not a chase. ROC20 above 25% is treated as extended.",
  },
  hit20: {
    title: "20-session +10% hit rate",
    body: "hit_rate_20d_10pct is the historical share of days when this name later reached +10% within 20 sessions. A-tier requires hit_rate_20d_10pct ≥ 0.25: in the past, this setup hit +10% within 20 days at least 25% of the time. Past hit rates are not forecasts.",
  },
  atr15: {
    title: "ATR-implied 15-session move",
    body: "exp_move_15d_pct is the ATR-based 15-day expected range, roughly 1-day ATR% × √15. A-tier requires exp_move_15d_pct ≥ 8, so the ATR-based 15-day move is at least 8%. A quieter name is less likely to travel 10%.",
  },
  a_tier: {
    title: "A-tier setup",
    body: "A tighter swing list. All of these must pass: score ≥ 100, RSI14 between 52 and 66, rr_to_10pct ≥ 1.8, roc20 between 3 and 18, hit_rate_20d_10pct ≥ 0.25, and exp_move_15d_pct ≥ 8.",
  },
  adx: {
    title: "ADX 14",
    body: "14-session Average Directional Index. It measures trend strength, not direction. The screener gives extra score from ADX 20, and more from ADX 25.",
  },
  adv: {
    title: "Average daily turnover",
    body: "20-session average of close × volume, shown in ₹ crore. The screen keeps names with at least ₹5 crore average daily turnover so the research list stays in liquid stocks.",
  },
  risk: {
    title: "Stop distance",
    body: "Percent drop from the last price to the stop hint. The screener stop uses the 10-session swing low, EMA20 × 0.985, and a 2.5× ATR floor. Wider stops cut the share of a 10% target that is reward.",
  },
  ema20: {
    title: "EMA 20",
    body: "20-session exponential moving average of the close. Price above a rising EMA20 is the short-term trend the swing rules watch. The chart draws EMA20 in orange.",
  },
  ema50: {
    title: "EMA 50",
    body: "50-session exponential moving average of the close. A bull EMA stack is price > EMA20 > EMA50. The chart draws EMA50 in blue. The index filter also checks whether the benchmark is above its EMA50.",
  },
  vs_ema20: {
    title: "Distance from EMA20",
    body: "How far the last close sits from EMA20, in percent. Near-zero means price is sitting on the 20-session average. A large positive gap means the name is extended above that average.",
  },
};
