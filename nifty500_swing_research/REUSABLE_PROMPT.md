# Reusable Nifty 500 — “~10% in 2–4 weeks” research prompt

Copy/paste this into an agent when you want a fresh screen. Research only — not financial advice.

---

## Prompt

```text
You are doing RESEARCH ONLY on Indian cash equities (NSE). Do not place trades. Do not give personalized financial advice. Label all outputs as research hypotheses.

Goal: From the current Nifty 500 universe, find stocks where a +10% move in 2–4 weeks (≈10–20 trading days) is BOTH (a) historically/volatility-feasible and (b) supported by a constructive swing setup NOW.

### Data
1. Pull official Nifty 500 constituents (NSE ind_nifty500list.csv).
2. Download ≥6–9 months of daily OHLCV via Yahoo (SYMBOL.NS). Drop symbols with <80 clean sessions or broken liquidity.
3. Also pull Nifty 50 (^NSEI) for regime context.

### Hard feasibility gates (must pass)
- ATR(14)/Price * sqrt(15) ≥ 8%  (enough typical range for ~10% in ~3 weeks)
- Historical hit-rate: fraction of days where max close over next 20 sessions ≥ +10%  ≥ 15% (prefer ≥25%)
- 20-day average traded value ≥ ₹5–10 Cr (raise floor if you need easier exits)
- Skip if stop distance to a sensible technical stop > 7% (10% target would be poor R:R)

### Setup score (bullish swing, room to run — not chase)
Add points for:
- Price > EMA20 > EMA50
- ADX(14) ≥ 25 (or ≥20)
- RSI(14) in 48–68 (penalize >75 or <35)
- MACD line > signal and histogram > 0
- ROC(20) between +3% and +18% (penalize >25% extension)
- OBV rising over ~10 sessions; volume/volSMA20 ≥ 1.3 is a bonus
- BB width in bottom quartile THEN price near upper half (squeeze→expansion)
- Within ~12% of recent high (constructive), not a free-fall bounce only
- Reward/risk to +10% vs stop under recent swing low / EMA20 ≥ 1.5 (prefer ≥2.0)

### Regime overlay (changes aggressiveness)
Compute Nifty RSI(14), 20d return, price vs EMA50, and % of Nifty500 with bullish EMA stack.
- If index RSI > 70 or index already +10% in 20d: prefer pullback/continuation with RSI≤65, require RR≥2, cut list to ≤8 names.
- If index below EMA50 and breadth weak: only take BB-squeeze + volume breakouts; otherwise say “no trade / wait”.

### Portfolio / risk framing (research book, not advice)
- Diversify: ≤2 names per industry; final shortlist 5–12.
- Suggest position risk ≤0.5–1.0% of equity per name; single-name book weight ≤5–8%.
- Circuit ideas: pause new entries if research-basket DD from peak >10%; daily book loss −3%.
- Define invalidation: close below stop_hint / EMA20 break on rising volume.

### Deliverables
1. Market regime 5-bullet snapshot.
2. Ranked table: Symbol, Industry, Price, Score, ATR15d%, HitRate20d(+10%), RSI, ADX, ROC20, Risk%, RR→10%, 1-line thesis.
3. A-tier (tighter): RSI 52–66, RR≥1.8, ROC20 3–18, HitRate20≥25%, Score≥100 — top 8–12.
4. For top 5: candle chart with EMA20/50, stop & +10% target lines; note what would invalidate.
5. End with: “This is research, not advice. Past hit rates ≠ future returns.”

### Anti-patterns (never promote)
- Low-volatility large caps that rarely move 10% in a month
- RSI>75 / parabolic extensions “because momentum”
- Illiquid names where ADV can’t support size
- Pure news/rumour without technical feasibility
- Mixing crypto/Solana/DEX tooling into this India equity task
```

---

## Why this prompt works most of the time

1. **Splits “can it move 10%?” from “is the setup good?”** — volatility/hit-rate gates kill quiet blue-chips; RSI/EMA/MACD gates kill exhausted pumps.
2. **Forces R:R to the same 10% target** — stops the habit of picking volatile names with 9% stops.
3. **Regime overlay** — the same screen is too aggressive in melt-ups and too quiet in drawdowns; the prompt adapts.
4. **Breadth + industry caps** — reduces one-theme cluster risk when midcaps are all ripping together.
5. **Explicit anti-patterns** — keeps the agent from storytelling illiquid or overbought names.

## One-line daily refresh

```text
Re-run the Nifty500 10%-in-2-4-weeks research screen (feasibility + setup + regime + A-tier) as of today. Research only; refresh ranked table and note what changed vs last run.
```
