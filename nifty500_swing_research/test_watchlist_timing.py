"""Watchlist parser and daily timing labels. Synthetic bars only."""
from __future__ import annotations

import unittest

import numpy as np
import pandas as pd

import watchlist_timing as timing


def _bars(closes: list[float], start: str = "2025-01-01") -> pd.DataFrame:
    idx = pd.bdate_range(start, periods=len(closes))
    close = np.array(closes, dtype=float)
    high = close * 1.012
    low = close * 0.988
    open_ = np.concatenate([[close[0]], close[:-1]])
    volume = np.full(len(closes), 2_500_000.0)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )


def _uptrend_then_pullback() -> pd.DataFrame:
    # Climb, dip toward EMA20, then a bounce so MACD histogram turns up.
    up = list(np.linspace(100, 160, 120))
    peak = up[-1]
    trough = peak * (1 - 0.035)
    dip = list(np.linspace(peak * 0.997, trough, 6))
    return _bars(up + dip + [trough + 1.8])


def _extended_uptrend() -> pd.DataFrame:
    up = list(np.linspace(80, 160, 80))
    spike = list(np.linspace(162, 210, 20))
    return _bars(up + spike)


def _breakdown() -> pd.DataFrame:
    up = list(np.linspace(120, 160, 70))
    down = list(np.linspace(158, 110, 30))
    return _bars(up + down)


class ParseTests(unittest.TestCase):
    def test_plain_lines_and_yahoo_suffix(self):
        text = "RELIANCE.NS\nTCS\nINFY"
        self.assertEqual(timing.parse_watchlist_text(text), ["RELIANCE", "TCS", "INFY"])

    def test_nse_prefix_and_csv_header(self):
        text = "Symbol,Qty\nNSE:HDFCBANK,10\nSBIN,5\n"
        self.assertEqual(timing.parse_watchlist_text(text), ["HDFCBANK", "SBIN"])

    def test_broker_instrument_column(self):
        text = "Instrument,Qty,Avg. cost\nNSE:ITC,12,420\nBHARTIARTL,3,1600\n"
        self.assertEqual(timing.parse_watchlist_text(text), ["ITC", "BHARTIARTL"])

    def test_skips_headers_and_duplicates(self):
        text = "ticker,ticker\nABB,ABB\n"
        self.assertEqual(timing.parse_watchlist_text(text), ["ABB"])

    def test_normalize_rejects_noise(self):
        self.assertIsNone(timing.normalize_symbol("EQ"))
        self.assertIsNone(timing.normalize_symbol("12345"))
        self.assertEqual(timing.normalize_symbol("  m&m.ns "), "M&M")


class TimingTests(unittest.TestCase):
    def test_buy_window_on_pullback(self):
        row = timing.evaluate_frame("TEST", _uptrend_then_pullback(), regime_ok=True)
        self.assertEqual(row["action"], "buy_window")
        self.assertIsNotNone(row["buy_zone_low"])
        self.assertIsNotNone(row["stop"])
        self.assertIn("next cash session", row["when"].lower())

    def test_extended_tape_is_not_a_fresh_buy(self):
        row = timing.evaluate_frame("TEST", _extended_uptrend(), regime_ok=True)
        self.assertIn(row["action"], {"wait_pullback", "trim", "wait_setup"})
        self.assertNotEqual(row["action"], "buy_window")

    def test_breakdown_is_not_a_buy(self):
        row = timing.evaluate_frame("TEST", _breakdown(), regime_ok=True)
        self.assertNotEqual(row["action"], "buy_window")
        self.assertIn(row["action"], {"wait_setup", "wait_pullback", "sell_window"})

    def test_held_breakdown_is_sell_window(self):
        held = {"id": "P-0001", "stop": 150.0, "target": 190.0}
        row = timing.evaluate_frame("TEST", _breakdown(), regime_ok=True, held=held)
        self.assertEqual(row["action"], "sell_window")
        self.assertIn("sell", row["when"].lower())

    def test_index_filter_blocks_buy(self):
        frame = _uptrend_then_pullback()
        open_row = timing.evaluate_frame("TEST", frame, regime_ok=True)
        blocked = timing.evaluate_frame("TEST", frame, regime_ok=False)
        self.assertEqual(open_row["action"], "buy_window")
        self.assertEqual(blocked["action"], "wait_setup")
        self.assertIn("benchmark", blocked["when"].lower())


if __name__ == "__main__":
    unittest.main()
