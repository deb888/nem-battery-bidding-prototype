"""Tests for battery_bidding.py. Stdlib only.

Run: python3 -m unittest test_battery_bidding -v
"""

import unittest

from battery_bidding import (
    Battery,
    InverterDispatch,
    build_bid_bands,
    sample_prices_vic,
    simulate,
)


class TestBidBands(unittest.TestCase):
    def test_ten_bands(self):
        bands = build_bid_bands()
        self.assertEqual(len(bands), 10)
        prices = [b["price_aud_per_mwh"] for b in bands]
        self.assertEqual(prices, sorted(prices))
        self.assertEqual(prices[0], -1000.0)
        self.assertEqual(prices[-1], 20300.0)


class TestBattery(unittest.TestCase):
    def test_discharge_at_high_price(self):
        battery = Battery(soc_mwh=50.0)
        self.assertEqual(battery.decide_mw(450.0), 50.0)

    def test_charge_at_low_price(self):
        battery = Battery(soc_mwh=50.0)
        self.assertEqual(battery.decide_mw(10.0), -50.0)

    def test_idle_at_mid_price(self):
        battery = Battery(soc_mwh=50.0)
        self.assertEqual(battery.decide_mw(100.0), 0.0)

    def test_no_discharge_when_empty(self):
        battery = Battery(soc_mwh=10.0)
        self.assertEqual(battery.decide_mw(450.0), 0.0)

    def test_no_charge_when_full(self):
        battery = Battery(soc_mwh=90.0)
        self.assertEqual(battery.decide_mw(10.0), 0.0)


class TestInverterDispatch(unittest.TestCase):
    def test_no_curtailment(self):
        inverter = InverterDispatch(curtailment=0.0)
        self.assertEqual(inverter.dispatch_mw(50.0), 50.0)

    def test_half_curtailment(self):
        inverter = InverterDispatch(curtailment=0.5)
        self.assertEqual(inverter.dispatch_mw(50.0), 25.0)

    def test_full_curtailment(self):
        inverter = InverterDispatch(curtailment=1.0)
        self.assertEqual(inverter.dispatch_mw(50.0), 0.0)

    def test_rating_limit(self):
        inverter = InverterDispatch(rating_mw=50.0)
        self.assertEqual(inverter.dispatch_mw(200.0), 50.0)


class TestSimulate(unittest.TestCase):
    def test_sample_day(self):
        result = simulate(sample_prices_vic())
        self.assertEqual(result["intervals"], 288)
        self.assertEqual(
            result["charged_intervals"]
            + result["discharged_intervals"]
            + result["idle_intervals"],
            288,
        )
        self.assertGreater(result["revenue_aud"], 0)


if __name__ == "__main__":
    unittest.main()
