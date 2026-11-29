"""Tests for trader_alert.py — AEMO Electricity Data Model (MMSDM).

Run: python3 -m unittest test_trader_alert -v
"""

import unittest

from trader_alert import (
    MMSRow,
    check_inverter_cap,
    check_table,
    join_mms_rows,
    sample_table,
)


def _row(cap=1, availability=50.0, cleared=25.0, scada=50.0, rrp=450.0):
    return MMSRow("2026-11-30 17:05:00", "BATT1", "VIC1",
                  cap, availability, cleared, scada, rrp)


class TestMMSTraderAlert(unittest.TestCase):
    def test_breach_when_capped_and_scada_over_totalcleared(self):
        result = check_inverter_cap(_row())
        self.assertTrue(result["alert"])
        self.assertEqual(result["level"], "BREACH")
        self.assertEqual(result["excess_mw"], 25.0)
        self.assertEqual(result["curtailment_mw"], 25.0)
        self.assertEqual(result["rebid_mw"], 25.0)
        self.assertIn("BIDPEROFFER_D", result["rebid"])

    def test_ok_when_scada_under_totalcleared(self):
        result = check_inverter_cap(_row(scada=20.0))
        self.assertFalse(result["alert"])

    def test_ok_when_scada_equals_totalcleared(self):
        result = check_inverter_cap(_row(scada=25.0))
        self.assertFalse(result["alert"])

    def test_no_alert_when_not_capped_even_if_scada_over_cleared(self):
        # SEMIDISPATCHCAP = 0 means the target is not capped.
        result = check_inverter_cap(_row(cap=0, cleared=25.0, scada=50.0))
        self.assertFalse(result["alert"])

    def test_check_table_returns_only_breaches(self):
        alerts = check_table(sample_table())
        self.assertEqual(len(alerts), 2)
        self.assertEqual(
            [a["settlementdate"] for a in alerts],
            ["2026-11-30 17:05:00", "2026-11-30 17:15:00"],
        )

    def test_join_mms_sample_files(self):
        rows = join_mms_rows(
            "data/mms_dispatchload_sample.csv",
            "data/mms_dispatch_unit_scada_sample.csv",
            "data/mms_dispatchprice_sample.csv",
        )
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1].duid, "BATT1")
        self.assertEqual(rows[1].semidispatchcap, 1)
        self.assertEqual(rows[1].totalcleared_mw, 25.0)
        self.assertEqual(rows[1].scadavalue_mw, 50.0)
        self.assertEqual(rows[1].rrp, 450.0)
        self.assertEqual(len(check_table(rows)), 2)


if __name__ == "__main__":
    unittest.main()
