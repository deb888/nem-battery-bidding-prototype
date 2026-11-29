"""Tests for trader_alert.py. Stdlib only.

Run: python3 -m unittest test_trader_alert -v
"""

import unittest

from trader_alert import (
    InfoServerRow,
    check_inverter_cap,
    check_table,
    load_info_server_table,
    sample_table,
)


class TestTraderAlert(unittest.TestCase):
    def test_breach_when_actual_over_cap(self):
        row = InfoServerRow(204, "BATT1", 25.0, 50.0, 450.0)
        result = check_inverter_cap(row)
        self.assertTrue(result["alert"])
        self.assertEqual(result["level"], "BREACH")
        self.assertEqual(result["excess_mw"], 25.0)
        self.assertEqual(result["rebid_mw"], 25.0)
        self.assertIn("rebid", result["rebid"].lower())

    def test_ok_when_actual_under_cap(self):
        row = InfoServerRow(100, "BATT1", 50.0, 20.0, 20.0)
        result = check_inverter_cap(row)
        self.assertFalse(result["alert"])
        self.assertEqual(result["level"], "OK")

    def test_ok_when_actual_equals_cap(self):
        row = InfoServerRow(205, "BATT1", 25.0, 25.0, 450.0)
        result = check_inverter_cap(row)
        self.assertFalse(result["alert"])

    def test_check_table_returns_only_breaches(self):
        alerts = check_table(sample_table())
        self.assertEqual(len(alerts), 2)
        self.assertEqual([a["interval"] for a in alerts], [204, 206])

    def test_load_sample_csv(self):
        rows = load_info_server_table("data/info_server_sample.csv")
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1].interval, 204)
        self.assertEqual(rows[1].expected_cap_mw, 25.0)
        self.assertEqual(rows[1].actual_mw, 50.0)


if __name__ == "__main__":
    unittest.main()
