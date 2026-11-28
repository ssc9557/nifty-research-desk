"""Unit tests for sector membership and fundamental field mapping. No network."""
from __future__ import annotations

import unittest

import sector_fundamentals as sector


class SectorListTests(unittest.TestCase):
    def test_nifty500_sector_counts(self):
        rows = {item["sector"]: item["count"] for item in sector.list_sectors("nifty500")}
        self.assertEqual(rows["Financial Services"], 98)
        self.assertEqual(rows["Metals & Mining"], 20)
        self.assertEqual(rows["Media Entertainment & Publication"], 4)
        self.assertEqual(rows["Textiles"], 5)
        self.assertEqual(sum(rows.values()), 501)

    def test_unknown_sector(self):
        with self.assertRaises(KeyError):
            sector.sector_members("nifty500", "Not A Real Sector")

    def test_board_merges_cached_figures(self):
        members = sector.sector_members("nifty500", "Media Entertainment & Publication")
        symbol = members[0]["symbol"]
        original = sector._read_cache
        sector._read_cache = lambda universe: {
            symbol: {
                "price": 100.5,
                "revenue": 1_000_000_000,
                "net_profit": -25_000_000,
                "trailing_pe": None,
                "revenue_basis": "ttm",
                "profit_basis": "ttm",
                "error": None,
                "fetched_at": "2026-11-28T12:00:00Z",
            }
        }
        try:
            payload = sector.board("nifty500", "Media Entertainment & Publication")
        finally:
            sector._read_cache = original
        self.assertEqual(payload["count"], 4)
        match = next(row for row in payload["rows"] if row["symbol"] == symbol)
        self.assertEqual(match["revenue"], 1_000_000_000)
        self.assertEqual(match["net_profit"], -25_000_000)
        self.assertEqual(match["fetched_at"], "2026-11-28T12:00:00Z")
        untouched = next(row for row in payload["rows"] if row["symbol"] != symbol)
        self.assertIsNone(untouched["revenue"])
        self.assertIsNone(untouched["fetched_at"])


class QuoteMappingTests(unittest.TestCase):
    def test_yahoo_quote_scales(self):
        row = sector.fundamentals_from_quote(
            {
                "currentPrice": 1382.6,
                "marketCap": None,
                "totalRevenue": 11_990_330_245_120,
                "netIncomeToCommon": 821_100_019_712,
                "ebitda": 1_868_889_980_928,
                "trailingPE": 22.7851,
                "forwardPE": 18.734055,
                "priceToBook": 1.9810406,
                "enterpriseToEbitda": 12.311,
                "trailingEps": 60.68,
                "profitMargins": 0.06848,
                "operatingMargins": 0.1122,
                "returnOnEquity": 0.08759,
                "revenueGrowth": 0.298,
                "earningsGrowth": 0.407,
                "debtToEquity": 44.325,
                "dividendYield": 0.43,
            },
            market_cap=18_709_996_334_768,
        )
        self.assertEqual(row["price"], 1382.6)
        self.assertEqual(row["market_cap"], 18_709_996_334_768)
        self.assertEqual(row["revenue_basis"], "ttm")
        self.assertEqual(row["profit_basis"], "ttm")
        self.assertEqual(row["trailing_pe"], 22.79)
        self.assertEqual(row["profit_margin"], 6.85)
        self.assertEqual(row["roe"], 8.76)
        self.assertEqual(row["revenue_growth"], 29.8)
        self.assertEqual(row["debt_to_equity"], 0.443)
        self.assertEqual(row["dividend_yield"], 0.43)
        self.assertEqual(row["ebitda_basis"], "ttm")
        self.assertIsNone(row["error"])

    def test_stub_ebitda_uses_annual_figure(self):
        row = sector.fundamentals_from_quote(
            {
                "ebitda": 142_000_000,
                "netIncomeToCommon": 1_770_000_000,
                "totalRevenue": 84_367_998_976,
                "enterpriseValue": 39_357_878_272,
                "enterpriseToEbitda": 277.168,
            },
            annual={"ebitda": 5_181_000_000},
        )
        self.assertEqual(row["ebitda"], 5_181_000_000)
        self.assertEqual(row["ebitda_basis"], "annual")
        self.assertEqual(row["ev_ebitda"], 7.6)

    def test_annual_fallback_and_loss(self):
        row = sector.fundamentals_from_quote(
            {"regularMarketPrice": 40.0, "trailingPE": -5, "forwardPE": 0},
            annual={"revenue": 500.0, "net_profit": -20.0, "ebitda": 10.0},
        )
        self.assertEqual(row["price"], 40.0)
        self.assertEqual(row["revenue"], 500)
        self.assertEqual(row["revenue_basis"], "annual")
        self.assertEqual(row["net_profit"], -20)
        self.assertEqual(row["profit_basis"], "annual")
        self.assertEqual(row["ebitda"], 10)
        self.assertIsNone(row["trailing_pe"])
        self.assertIsNone(row["forward_pe"])

    def test_empty_quote_has_no_figures(self):
        row = sector.fundamentals_from_quote({})
        self.assertFalse(sector._has_figures(row))


if __name__ == "__main__":
    unittest.main()
