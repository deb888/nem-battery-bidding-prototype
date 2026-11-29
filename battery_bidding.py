"""
NEM battery bidding prototype with inverter dispatch.

Simple, stdlib-only. No live AEMO connection, no real bidding.
Run:  python3 battery_bidding.py
Test: python3 -m unittest test_battery_bidding -v

Concept in one line:
  price -> battery decision -> inverter dispatch (AEMO setpoint / curtailment)
  -> grid -> revenue at the 5-minute Regional Reference Price (RRP).
"""

from dataclasses import dataclass


INTERVAL_HOURS = 5 / 60  # one NEM dispatch interval
PRICE_FLOOR = -1000.0    # $/MWh, NEM price floor
PRICE_CAP = 20300.0      # $/MWh, NEM market price cap (AEMC reviewed)


@dataclass
class Battery:
    """A grid battery. Power is MW, energy is MWh, SoC is stored energy."""
    capacity_mwh: float = 100.0
    power_mw: float = 50.0
    soc_mwh: float = 50.0
    min_soc_mwh: float = 10.0
    max_soc_mwh: float = 90.0
    efficiency: float = 0.90

    def decide_mw(self, price: float) -> float:
        """Return target MW. Positive = discharge, negative = charge, 0 = idle.

        Simple rule for a prototype:
        - high price and charge left -> discharge
        - low price and room left -> charge
        - otherwise -> wait
        """
        if price >= 300 and self.soc_mwh > self.min_soc_mwh:
            return self.power_mw
        if price <= 30 and self.soc_mwh < self.max_soc_mwh:
            return -self.power_mw
        return 0.0

    def apply_mw(self, actual_mw: float) -> float:
        """Apply dispatched MW for one 5-minute interval. Return energy MWh."""
        energy_mwh = actual_mw * INTERVAL_HOURS
        if actual_mw > 0:  # discharging: lose a little to efficiency
            self.soc_mwh -= energy_mwh / self.efficiency
        elif actual_mw < 0:  # charging: store a little less than drawn
            self.soc_mwh -= energy_mwh * self.efficiency
        self.soc_mwh = max(self.min_soc_mwh, min(self.max_soc_mwh, self.soc_mwh))
        return energy_mwh


@dataclass
class InverterDispatch:
    """The inverter is the gate between the battery (DC) and the grid (AC).

    AEMO's Inverter Dispatch concept: AEMO / the network can set an active
    power setpoint or curtail inverter output to manage network limits,
    voltage and frequency. This prototype models that as one number:
    curtailment 0.0 = no limit, 1.0 = fully curtailed.
    """
    rating_mw: float = 50.0
    curtailment: float = 0.0  # 0.0 to 1.0, set by AEMO / network

    def dispatch_mw(self, target_mw: float) -> float:
        limited = max(-self.rating_mw, min(self.rating_mw, target_mw))
        return limited * (1.0 - self.curtailment)


def build_bid_bands(power_mw: float = 50.0):
    """Build the 10 NEM price bands for one battery unit.

    In the real NEM, prices are locked by 12:30 the day before and
    volumes can be rebid up to gate closure. Here the bands are fixed
    and the volume in each band is power / 10, for illustration only.
    """
    prices = [-1000.0, -50.0, 0.0, 50.0, 100.0, 300.0,
              1000.0, 3000.0, 10000.0, PRICE_CAP]
    volume = power_mw / 10
    return [{"band": i + 1, "price_aud_per_mwh": p, "volume_mw": volume}
            for i, p in enumerate(prices)]


def sample_prices_vic():
    """288 x 5-minute prices for one sample VIC day. Deterministic.

    Shape only: cheap overnight, low midday, expensive evening peak.
    These are sample numbers, not real AEMO prices.
    """
    prices = []
    for interval in range(288):
        hour = interval * 5 / 60
        if 17 <= hour < 21:
            price = 450.0
        elif 7 <= hour < 9:
            price = 180.0
        elif 10 <= hour < 15:
            price = 20.0
        elif 0 <= hour < 5:
            price = 10.0
        else:
            price = 80.0
        prices.append(price)
    return prices


def simulate(prices, battery=None, inverter=None):
    """Run one day. Return a summary dict."""
    battery = battery or Battery()
    inverter = inverter or InverterDispatch()
    revenue = 0.0
    charged = discharged = idle = 0
    for price in prices:
        target = battery.decide_mw(price)
        actual = inverter.dispatch_mw(target)
        energy = battery.apply_mw(actual)
        # Discharge earns price, charge costs price. Energy is signed.
        revenue += energy * price
        if actual > 0:
            discharged += 1
        elif actual < 0:
            charged += 1
        else:
            idle += 1
    return {
        "intervals": len(prices),
        "charged_intervals": charged,
        "discharged_intervals": discharged,
        "idle_intervals": idle,
        "revenue_aud": round(revenue, 2),
        "final_soc_mwh": round(battery.soc_mwh, 2),
    }


def main():
    print("NEM battery bidding prototype (VIC, sample day)")
    print("Bid bands (10, NEM rule):")
    for band in build_bid_bands():
        print(f"  band {band['band']:>2}: ${band['price_aud_per_mwh']:>8,.0f}/MWh  "
              f"{band['volume_mw']:.1f} MW")
    print()
    print("Inverter dispatch: rating 50 MW, curtailment 0% in this run")
    result = simulate(sample_prices_vic())
    for key, value in result.items():
        print(f"  {key}: {value}")
    print()
    print("Read docs/inverter-dispatch.md for the concept, step by step.")


if __name__ == "__main__":
    main()
