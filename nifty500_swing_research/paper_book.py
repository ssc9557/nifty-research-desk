"""Local paper book. Fills at the last daily close. Does not send orders."""
from __future__ import annotations

import contextvars
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BOOK_PATH = ROOT / "paper_book.json"
_lock = threading.Lock()

# Delivery-side estimates for a discount broker. Not a tax computation.
_STT = 0.001
_STAMP = 0.00015
_EXCHANGE = 0.0000297
_SEBI = 0.000001
_GST = 0.18
_DP = 15.93

DEFAULTS = {
    "starting_capital": 1_000_000.0,
    "risk_pct": 0.01,
    "max_weight": 0.08,
}


def buy_charges(notional: float) -> float:
    exch = notional * (_EXCHANGE + _SEBI)
    return notional * (_STT + _STAMP) + exch + _GST * exch


def sell_charges(notional: float) -> float:
    exch = notional * (_EXCHANGE + _SEBI)
    return notional * _STT + exch + _GST * exch + _DP


def _empty() -> dict:
    return {"version": 1, "settings": dict(DEFAULTS), "seq": 0, "open": [], "closed": []}


def _normalize(data: dict) -> dict:
    data.setdefault("settings", dict(DEFAULTS))
    data.setdefault("open", [])
    data.setdefault("closed", [])
    data.setdefault("seq", 0)
    for key, value in DEFAULTS.items():
        data["settings"].setdefault(key, value)
    return data


_book_id: contextvars.ContextVar[int] = contextvars.ContextVar("paper_book_id", default=1)


def set_book_id(book_id: int) -> None:
    _book_id.set(2 if int(book_id) == 2 else 1)


def _current_book_id() -> int:
    return 2 if _book_id.get() == 2 else 1


def _load() -> dict:
    from db import database_url, load_paper, published, require_store

    require_store()
    if database_url():
        stored = load_paper(_current_book_id())
        return _normalize(stored or _empty())
    if published():
        raise RuntimeError("DATABASE_URL is not set")
    if not BOOK_PATH.exists():
        return _empty()
    return _normalize(json.loads(BOOK_PATH.read_text(encoding="utf-8")))


def _save(data: dict) -> None:
    from db import database_url, published, save_paper

    if database_url():
        save_paper(data, _current_book_id())
        return
    if published():
        raise RuntimeError("DATABASE_URL is not set")
    BOOK_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _round(value: float, digits: int = 2) -> float:
    return round(float(value), digits)


def _candidate(symbol: str, universe: str) -> dict:
    import research_book as book

    for row in book.candidates(universe):
        if row.get("symbol") == symbol:
            return row
    raise ValueError(f"{symbol} is not in the latest {universe} screen")


def _levels(row: dict, universe: str, setup: str) -> tuple[float, float, str]:
    price = row.get("price")
    if price is None or float(price) <= 0:
        raise ValueError(f"{row.get('symbol')} has no last close")
    price = float(price)
    if setup == "swing":
        from swing_screen import swing_board

        hit = next((item for item in swing_board(universe).get("rows") or [] if item["symbol"] == row["symbol"]), None)
        if hit is None:
            raise ValueError(f"{row['symbol']} has no swing setup on this screen")
        return float(hit["stop"]), float(hit["target"]), "swing"
    if setup != "10pct":
        raise ValueError("setup must be 10pct or swing")
    stop = row.get("stop_hint")
    if stop is None:
        raise ValueError(f"{row['symbol']} has no stop")
    return float(stop), _round(price * 1.10), "10pct"


def _marks(data: dict) -> dict[tuple[str, str], dict]:
    import research_book as book

    wanted: dict[str, set[str]] = {}
    for trade in data["open"]:
        wanted.setdefault(trade["universe"], set()).add(trade["symbol"])
    found: dict[tuple[str, str], dict] = {}
    for universe, symbols in wanted.items():
        try:
            rows = book.candidates(universe)
        except Exception:
            continue
        for row in rows:
            if row.get("symbol") in symbols:
                found[(universe, row["symbol"])] = row
    return found


def _cash(data: dict) -> float:
    cash = float(data["settings"]["starting_capital"])
    for trade in data["open"]:
        cash -= trade["position_value"] + trade["charges_in"]
    for trade in data["closed"]:
        cash -= trade["position_value"] + trade["charges_in"]
        cash += trade["exit_value"] - trade["charges_out"]
    return cash


def _equity(data: dict, marks: dict[tuple[str, str], dict]) -> tuple[float, float]:
    cash = _cash(data)
    market = 0.0
    for trade in data["open"]:
        row = marks.get((trade["universe"], trade["symbol"]))
        price = row.get("price") if row else None
        market += trade["qty"] * (float(price) if price else trade["entry"])
    return cash, cash + market


def _affordable(cash: float, entry: float) -> int:
    if entry <= 0 or cash <= entry:
        return 0
    qty = int(cash // entry)
    while qty > 0 and qty * entry + buy_charges(qty * entry) > cash + 1e-6:
        qty -= 1
    return qty


def _plan(data: dict, symbol: str, universe: str, setup: str) -> dict:
    """Size a paper buy from an already loaded book. Does not write."""
    symbol = symbol.upper().strip()
    row = _candidate(symbol, universe)
    entry = float(row["price"])
    stop, target, setup_id = _levels(row, universe, setup)
    if stop >= entry:
        raise ValueError(f"Stop {stop:.2f} is not below the last close {entry:.2f}")
    if target <= entry:
        raise ValueError(f"Target {target:.2f} is not above the last close {entry:.2f}")
    marks = _marks(data)
    cash, equity = _equity(data, marks)
    risk_pct = float(data["settings"]["risk_pct"])
    max_weight = float(data["settings"]["max_weight"])
    per_share = entry - stop
    risk_budget = equity * risk_pct
    by_risk = int(risk_budget // per_share) if per_share > 0 else 0
    by_weight = int((equity * max_weight) // entry) if entry > 0 else 0
    by_cash = _affordable(cash, entry)
    qty = max(0, min(by_risk, by_weight, by_cash))
    binding = "risk"
    if qty == by_weight and by_weight <= by_risk and by_weight <= by_cash:
        binding = "max weight"
    elif qty == by_cash and by_cash <= by_risk and by_cash <= by_weight:
        binding = "cash"
    if qty < 1:
        raise ValueError(
            "Size rounds to 0 shares. Raise capital, raise risk %, or pick a tighter stop. "
            f"Cash {_round(cash):,.0f}, equity {_round(equity):,.0f}, risk budget {_round(risk_budget):,.0f}."
        )
    notional = qty * entry
    charges = buy_charges(notional)
    planned_risk = qty * per_share
    planned_reward = qty * (target - entry)
    adv = float(row.get("adv_inr") or 0)
    from universes import resolve

    spec = resolve(universe)
    return {
        "symbol": symbol,
        "company": row.get("company") or symbol,
        "industry": row.get("industry") or "",
        "universe": spec.id,
        "universe_label": spec.label,
        "setup": setup_id,
        "asof": row.get("asof"),
        "entry": _round(entry),
        "stop": _round(stop),
        "target": _round(target),
        "qty": qty,
        "risk_per_share": _round(per_share),
        "planned_risk_inr": _round(planned_risk),
        "planned_reward_inr": _round(planned_reward),
        "rr": _round(planned_reward / planned_risk, 2) if planned_risk else None,
        "position_value": _round(notional),
        "charges_in": _round(charges),
        "equity_at_entry": _round(equity),
        "cash_after": _round(cash - notional - charges),
        "risk_pct_of_equity": _round(100 * planned_risk / equity, 2) if equity else None,
        "weight_pct": _round(100 * notional / equity, 2) if equity else None,
        "adv_inr": adv or None,
        "adv_participation_pct": _round(100 * notional / adv, 3) if adv else None,
        "wide_stop": (per_share / entry) > 0.07,
        "risk_pct_price": _round(100 * per_share / entry, 2),
        "binding": binding,
        "by_risk": by_risk,
        "by_weight": by_weight,
        "by_cash": by_cash,
        "note": "Paper fill at the last daily close. Charges are a delivery estimate. No order is sent.",
    }


def plan_buy(symbol: str, universe: str, setup: str = "10pct") -> dict:
    with _lock:
        data = _load()
    return _plan(data, symbol, universe, setup)


def buy(symbol: str, universe: str, setup: str = "10pct") -> dict:
    with _lock:
        data = _load()
    plan = _plan(data, symbol, universe, setup)
    with _lock:
        data = _load()
        if any(trade["symbol"] == plan["symbol"] and trade["universe"] == plan["universe"] for trade in data["open"]):
            raise ValueError(f"{plan['symbol']} is already open in this paper book")
        data["seq"] = int(data["seq"]) + 1
        trade = {
            "id": f"P-{data['seq']:04d}",
            "opened_wall": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            **{key: plan[key] for key in (
                "symbol", "company", "industry", "universe", "universe_label", "setup", "asof",
                "entry", "stop", "target", "qty", "risk_per_share", "planned_risk_inr", "planned_reward_inr",
                "rr", "position_value", "charges_in", "equity_at_entry", "risk_pct_of_equity", "weight_pct",
                "adv_inr", "adv_participation_pct", "wide_stop", "risk_pct_price", "binding", "note",
            )},
        }
        data["open"].append(trade)
        _save(data)
    return snapshot()


def sell(trade_id: str) -> dict:
    with _lock:
        data = _load()
        trade = next((item for item in data["open"] if item["id"] == trade_id), None)
        if trade is None:
            raise ValueError(f"{trade_id} is not an open paper position")
        row = _candidate(trade["symbol"], trade["universe"])
        exit_price = float(row["price"])
        exit_value = trade["qty"] * exit_price
        charges_out = sell_charges(exit_value)
        gross = (exit_price - trade["entry"]) * trade["qty"]
        net = gross - trade["charges_in"] - charges_out
        risk = trade["planned_risk_inr"] or None
        closed = {
            **trade,
            "exit": _round(exit_price),
            "exit_asof": row.get("asof"),
            "exit_value": _round(exit_value),
            "charges_out": _round(charges_out),
            "gross_pnl": _round(gross),
            "net_pnl": _round(net),
            "return_pct": _round(100 * net / (trade["position_value"] + trade["charges_in"]), 2),
            "r_multiple": _round(net / risk, 2) if risk else None,
            "outcome": "win" if net > 1 else "loss" if net < -1 else "flat",
            "closed_wall": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        data["open"] = [item for item in data["open"] if item["id"] != trade_id]
        data["closed"].insert(0, closed)
        _save(data)
    return snapshot()


def update_settings(starting_capital: float | None, risk_pct: float | None, max_weight: float | None) -> dict:
    with _lock:
        data = _load()
        settings = data["settings"]
        if starting_capital is not None:
            if data["open"] or data["closed"]:
                raise ValueError("Starting capital stays fixed once the book has a trade")
            if not 10_000 <= starting_capital <= 1_000_000_000:
                raise ValueError("Starting capital must be between 10,000 and 1,00,00,00,000")
            settings["starting_capital"] = float(starting_capital)
        if risk_pct is not None:
            if not 0.001 <= risk_pct <= 0.05:
                raise ValueError("Risk per trade must be between 0.1% and 5%")
            settings["risk_pct"] = float(risk_pct)
        if max_weight is not None:
            if not 0.01 <= max_weight <= 0.25:
                raise ValueError("Max name weight must be between 1% and 25%")
            settings["max_weight"] = float(max_weight)
        _save(data)
    return snapshot()


def _decorate(trade: dict, row: dict | None) -> dict:
    marked = dict(trade)
    price = float(row["price"]) if row and row.get("price") else None
    marked["mark"] = _round(price) if price else None
    marked["mark_asof"] = row.get("asof") if row else None
    if price is None:
        marked["unrealized_net"] = None
        marked["open_r"] = None
        marked["flag"] = "No mark"
        return marked
    exit_value = trade["qty"] * price
    gross = (price - trade["entry"]) * trade["qty"]
    net = gross - trade["charges_in"] - sell_charges(exit_value)
    marked["unrealized_gross"] = _round(gross)
    marked["unrealized_net"] = _round(net)
    marked["open_r"] = _round(net / trade["planned_risk_inr"], 2) if trade["planned_risk_inr"] else None
    marked["to_stop_pct"] = _round(100 * (price - trade["stop"]) / price, 2)
    marked["to_target_pct"] = _round(100 * (trade["target"] - price) / price, 2)
    if price <= trade["stop"]:
        marked["flag"] = "Stop touched"
    elif price >= trade["target"]:
        marked["flag"] = "Target touched"
    else:
        marked["flag"] = "Open"
    return marked


def snapshot() -> dict:
    with _lock:
        data = _load()
    marks = _marks(data)
    opens = [_decorate(trade, marks.get((trade["universe"], trade["symbol"]))) for trade in data["open"]]
    closed = list(data["closed"])
    cash, equity = _equity(data, marks)
    realized = sum(trade["net_pnl"] for trade in closed)
    unrealized = sum(trade["unrealized_net"] or 0 for trade in opens)
    open_risk = sum(trade["planned_risk_inr"] for trade in opens)
    wins = [trade for trade in closed if trade["outcome"] == "win"]
    losses = [trade for trade in closed if trade["outcome"] == "loss"]
    rs = [trade["r_multiple"] for trade in closed if trade.get("r_multiple") is not None]
    gross_win = sum(trade["net_pnl"] for trade in wins)
    gross_loss = abs(sum(trade["net_pnl"] for trade in losses))
    return {
        "settings": data["settings"],
        "cash": _round(cash),
        "equity": _round(equity),
        "realized_pnl": _round(realized),
        "unrealized_pnl": _round(unrealized),
        "open_risk_inr": _round(open_risk),
        "open_risk_pct": _round(100 * open_risk / equity, 2) if equity else None,
        "open": opens,
        "closed": closed,
        "stats": {
            "closed_n": len(closed),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": _round(len(wins) / len(closed), 4) if closed else None,
            "avg_r": _round(sum(rs) / len(rs), 2) if rs else None,
            "profit_factor": _round(gross_win / gross_loss, 2) if gross_loss else None,
            "net_pnl": _round(realized),
        },
        "charges_note": (
            "Buy charges estimate STT 0.10%, stamp 0.015%, exchange and SEBI, plus GST on those fees. "
            "Sell adds STT 0.10% and a ₹15.93 DP charge. This is not a tax computation."
        ),
        "disclaimer": "Paper fills use the last daily close in the screen cache. No order is sent.",
    }
