import unittest
from collections import defaultdict
from datetime import date
from decimal import Decimal as D

from lot_matcher import held_more_than_a_year, match_sales


def lots_from(items):
    lots = defaultdict(list)
    for i, (acct, asset, d, units, cost) in enumerate(items, start=2):
        lots[(acct, asset)].append({"date": d, "units": D(units), "left": D(units), "cost": D(cost), "line": i})
    return lots


def sale(acct, asset, d, units, proceeds, line=2):
    return {"account": acct, "asset": asset, "date": d, "units": D(units), "proceeds": D(proceeds), "line": line}


class LotMatcherTests(unittest.TestCase):
    def test_one_year_boundary_ignores_leap_years(self):
        # exactly one year later is NOT "more than a year", even when the span has 366 days
        self.assertFalse(held_more_than_a_year(date(2023, 3, 1), date(2024, 3, 1)))
        self.assertTrue(held_more_than_a_year(date(2023, 3, 1), date(2024, 3, 2)))
        self.assertFalse(held_more_than_a_year(date(2025, 5, 20), date(2026, 5, 20)))
        self.assertTrue(held_more_than_a_year(date(2025, 5, 20), date(2026, 5, 21)))

    def test_feb_29_purchase(self):
        self.assertFalse(held_more_than_a_year(date(2024, 2, 29), date(2025, 3, 1)))
        self.assertTrue(held_more_than_a_year(date(2024, 2, 29), date(2025, 3, 2)))

    def test_sale_split_over_two_lots_oldest_first(self):
        lots = lots_from([("A", "BTC", date(2026, 3, 1), "1.0", "2600"), ("A", "BTC", date(2025, 5, 20), "0.5", "1250")])
        rows, problems = match_sales(lots, [sale("A", "BTC", date(2026, 8, 4), "1.0", "3100")])
        self.assertEqual(problems, [])
        self.assertEqual([r["acquired"] for r in rows], ["2025-05-20", "2026-03-01"])
        self.assertEqual([r["term"] for r in rows], ["long", "short"])
        self.assertEqual(sum(r["proceeds_usd"] for r in rows), D("3100.00"))
        self.assertEqual([r["basis_usd"] for r in rows], [D("1250.00"), D("1300.00")])

    def test_lot_bought_after_the_sale_is_not_used(self):
        lots = lots_from([("A", "ETH", date(2026, 9, 1), "2", "5000")])
        rows, problems = match_sales(lots, [sale("A", "ETH", date(2026, 8, 1), "1", "2000")])
        self.assertEqual(rows, [])
        self.assertTrue(problems[0].startswith("STOP"))

    def test_shortfall_stops_and_blocks_later_sales_only_for_that_account_and_asset(self):
        lots = lots_from([
            ("A", "BTC", date(2025, 1, 1), "0.5", "1000"),
            ("B", "BTC", date(2025, 1, 1), "5", "10000"),
        ])
        sales = [
            sale("A", "BTC", date(2026, 2, 1), "0.8", "2000", 2),
            sale("A", "BTC", date(2026, 3, 1), "0.1", "300", 3),
            sale("B", "BTC", date(2026, 3, 1), "1", "3000", 4),
        ]
        rows, problems = match_sales(lots, sales)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["account"], "B")
        self.assertTrue(problems[0].startswith("STOP"))
        self.assertTrue(problems[1].startswith("SKIPPED"))

    def test_accounts_do_not_share_lots(self):
        lots = lots_from([("A", "BTC", date(2025, 1, 1), "1", "1000")])
        rows, problems = match_sales(lots, [sale("B", "BTC", date(2026, 1, 1), "1", "3000")])
        self.assertEqual(rows, [])
        self.assertEqual(len(problems), 1)

    def test_rounding_never_loses_a_cent(self):
        lots = lots_from([
            ("A", "BTC", date(2025, 1, 1), "1", "100"),
            ("A", "BTC", date(2025, 2, 1), "1", "100"),
            ("A", "BTC", date(2025, 3, 1), "1", "100"),
        ])
        rows, _ = match_sales(lots, [sale("A", "BTC", date(2026, 6, 1), "3", "100.00")])
        self.assertEqual(sum(r["proceeds_usd"] for r in rows), D("100.00"))


if __name__ == "__main__":
    unittest.main()
