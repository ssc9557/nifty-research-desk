# Nifty Research Desk

A local research terminal for Indian equities. It screens **Nifty 500**, **Nifty Midcap 150**, and **Nifty Smallcap 250** for names that have historically been able to move about 10% in two to four weeks, then applies a separate daily trend-pullback swing screen. A paper book sizes a one-click buy and a one-click sell from those levels.

The desk binds to `127.0.0.1`. It does not send broker orders.

> Research hypothesis only. Past hit rates are not forecasts. This is not financial advice, not a recommendation, and not an offer to buy or sell any security.

Screenshots below are from the local desk on **27 Nov 2026**.

## Screenshots

### Overview

Regime cards for the selected benchmark, a crowded-tape warning when the index is already extended, and the A-tier shortlist.

![Overview of the Nifty 500 screen, 42 A-tier names, benchmark RSI 66](docs/screenshots/overview.png)

The same view on Nifty Midcap 150. The header, the benchmark cards, and the A-tier list all follow the universe switch.

![Nifty Midcap 150 overview, 148 names, 16 A-tier setups](docs/screenshots/midcap.png)

### Screener

Sortable, filterable table of every scored name, with CSV export. Filters cover industry, score, RSI, reward/risk, average daily turnover, the A-tier flag, and the local watchlist.

![Nifty 500 screener ranked by score](docs/screenshots/screener.png)

### Swing

A stricter long-only screen. On this date, 4 of 497 Nifty 500 names passed every gate.

![Swing rules and the dropout funnel](docs/screenshots/swing.png)

![Four qualified swing setups](docs/screenshots/swing-setups.png)

### Symbol

Daily candles with EMA20, EMA50, and the stop and target for the screen you opened the name from. The 10% screen draws a stop hint and a +10% target. The swing screen draws the 8-session low and the 2R target.

![Zensar Technologies daily chart with the swing stop and 2R target](docs/screenshots/symbol.png)

### Risk book

An equal-weight path of the current diversified top basket, plus drawdown context, industry concentration, and the framing limits used by the paper book. The path is history of the names that rank highly today. It is not a live portfolio.

![Risk book for the Nifty 500 research basket](docs/screenshots/risk-book.png)

### Paper

Type a symbol, pick the 10% screen or the swing setup, and the desk computes shares, rupee risk, weight, charges, and cash left. **Paper buy** and **Paper sell** fill at the last daily close. The same buttons sit on the symbol page.

![Paper quote for BALKRISIND: 34 shares, stop 2243.12, target 2560.58](docs/screenshots/paper.png)

## What it does

| View | Role |
| --- | --- |
| Overview | Benchmark regime, crowded-tape flag, A-tier cards, feasibility scatter |
| Screener | Full ranked universe, filters, CSV |
| Swing | Trend-pullback setups and the dropout funnel |
| Symbol | Candles, moving averages, stop, target, one-click paper trade |
| Risk book | Basket equity, drawdown, industry counts, book limits |
| Paper | Fixed-fractional size, open blotter, closed journal |

The universe switch covers three NSE lists:

| Id | Index | Benchmark used for the regime |
| --- | --- | --- |
| `nifty500` | Nifty 500 | `^NSEI` |
| `midcap150` | Nifty Midcap 150 | `NIFTYMIDCAP150.NS` |
| `smallcap250` | Nifty Smallcap 250 | `NIFTYSMLCAP250.NS` |

Constituent lists are the official NSE archive CSVs shipped in `nifty500_swing_research`. Prices come from Yahoo Finance (`.NS`), daily bars, auto-adjusted, about nine months. **Run screen** refreshes one universe at a time and writes a local cache. One screen job runs at a time.

## 10% screen

The question this screen answers is whether a name has room and a history of making a 10% move inside 10 and 20 sessions, and whether the current daily structure is constructive. It is long-only.

Each name is scored from:

- ATR(14) relative to price, scaled by the square root of 15 sessions, as a rough 15-session move
- Historical rate at which the close reached +10% inside the next 10 and next 20 sessions
- EMA20 above EMA50
- ADX
- RSI in a working band, with a penalty when RSI is above 75
- MACD above its signal
- 20-session rate of change between 3% and 18%
- Rising OBV
- Volume versus its recent average
- Bollinger squeeze
- Distance to the 52-week high
- Reward/risk from the last close to +10%, against a stop at the recent swing low or EMA20, with an ATR floor

**A-tier** requires all of the following:

- score at least 100
- RSI from 52 to 66
- 20-session rate of change from 3% to 18%
- 20-session +10% hit rate at least 25%
- ATR-implied 15-session move at least 8%
- reward/risk to +10% at least 1.8

The diversified top list keeps at most two names from one industry. A name needs average daily turnover of at least ₹5 crore to stay on the shortlist. The tape is marked crowded when the benchmark RSI is above 70 or the benchmark’s 20-session return is at least 10%.

## Swing screen

This is a separate rule set. It does not reuse the 10% score. A name qualifies only when every gate passes:

1. Close above EMA20, EMA20 above EMA50, ADX(14) at least 20.
2. Close between 1% under EMA20 and 4% above it.
3. RSI(14) from 40 to 58.
4. 20-session return from 0% to 15%.
5. Today’s MACD histogram is higher than yesterday’s.
6. Stop is the lowest low of the last 8 sessions, and that risk is 1.5% to 6% of price.
7. 20-day average turnover is at least ₹5 crore.

The target is 2R. The intended hold is 10 to 20 sessions. If neither the stop nor the target is reached in 20 sessions, the idea is stale. Among names that pass, the rank prefers ADX between 25 and 45, RSI near 50, a close near EMA20, a fresh MACD turn, and a volume ratio between 0.8 and 1.8. Longs are allowed when the benchmark itself is above its 50-day average.

## Paper book

The paper book is local JSON (`paper_book.json`, not committed). Fills use the last daily close already in the screen cache.

Default book:

- starting capital ₹10,00,000
- risk 1% of current equity per trade
- maximum 8% of equity in one name

Share count is the minimum of three whole-share limits:

```
risk budget     = equity × risk %
shares by risk  = floor(risk budget / (entry − stop))
shares by weight = floor(equity × max weight / entry)
shares by cash  = as many as cash can pay for, including estimated buy charges
```

The 10% setup uses the screen stop and a target 10% above the last close. The swing setup uses the swing stop and the 2R target, and it is available only when the name currently passes the swing gates. One open paper position per symbol per universe. **Paper sell** closes the whole position at the latest close.

A mark at the same close as the entry shows a small loss, because the open P&L already subtracts estimated delivery charges: STT 0.10% on each side, stamp duty 0.015% on the buy, exchange and SEBI charges, GST on those fees, and a ₹15.93 depository charge on the sell. That is a cost sketch so the blotter is not frictionless. It is not a tax computation.

Closed trades record net P&L, return on the cash outlay, and R, where R is net P&L divided by the rupee risk planned at entry. The header shows equity, cash, open risk, win rate, average R, and profit factor.

Starting capital can be edited only before the first trade. Risk % and max weight apply to the next buy.

## Risk book limits

These are framing notes for a research book. The desk does not size a live account from them, except that the paper book uses the 8% name cap and the 1% risk default.

- Cap a single name at 5–8% of a swing book.
- Pause new ideas if the research basket drawdown from its peak exceeds 10%.
- Daily loss circuit at −3% of the book.
- Prefer reward/risk of at least 1.5 to a 10% target, and skip a stop that is more than 7% away. The paper book still accepts a wide stop, and the share count falls so rupee risk stays inside the risk %.
- Avoid chasing RSI above 70 or a 20-session return above 25%.

## Layout

```
nifty500_desk/                 FastAPI on 127.0.0.1:8787 and the Vite React UI
  backend/main.py              screen job, snapshot, candidates, symbol, swing, paper
  frontend/                    dark terminal: Overview, Screener, Swing, Risk, Paper, Symbol
  start.ps1                    launches the API and the UI
nifty500_swing_research/       scoring, swing rules, universes, paper math
  screen_10pct_swing.py
  swing_screen.py
  research_book.py
  paper_book.py
  universes.py
  ind_nifty500list.csv
  ind_niftymidcap150list.csv
  ind_niftysmallcap250list.csv
docs/screenshots/              images in this README
```

Nifty 500 caches sit in `nifty500_swing_research`. Midcap and smallcap caches sit in `universes/midcap150` and `universes/smallcap250`. Those generated files are gitignored. Clone the repo and press **Run screen** to build them. The first pass downloads daily bars and takes a few minutes.

The watchlist lives in the browser under `localStorage` key `nifty-desk-watchlist`. The selected universe is `nifty-desk-universe`.

## Run it

Requirements: Python 3.12, Node.js 18 or newer, and a network path to Yahoo Finance when you refresh a screen.

```powershell
cd nifty500_desk
python -m pip install -r backend/requirements.txt
cd frontend
npm install
cd ..
.\start.ps1
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The UI proxies `/api` to `http://127.0.0.1:8787`.

A published copy serves the built UI and the API from one process:

```bash
python -m pip install -r requirements.txt
cd nifty500_desk/frontend && npm install && npm run build && cd ../..
mkdir -p web && cp -R nifty500_desk/frontend/dist/. web/
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

The published desk keeps the paper book and the latest screen cache in Postgres. Prices still come from Yahoo Finance when you press **Run screen**.

`start.ps1` uses `python` on `PATH`, and falls back to the per-user Python 3.12 install on Windows when `python` is not on `PATH`.

Optional chart scripts in `nifty500_swing_research/analyze_top.py` also need `matplotlib` and `mplfinance`. The desk itself does not.

## Stack

- Python: FastAPI, uvicorn, pandas, pandas-ta, yfinance, numpy
- UI: React 18, TypeScript, Vite, TanStack Table, lightweight-charts, Recharts
- Theme: background `#1a1a2e`, up `#00ff88`, down `#ff4444`, EMA20 `#ff6600`, EMA50 `#3399ff`

## Licence and data

Code in this repository is released for portfolio and research use. NSE constituent lists are included so the screens know their universes. Daily prices are fetched by you, on your machine, from Yahoo Finance, and are not stored in this repository. Respect the terms of those data sources. Nothing here is investment advice.
