"""
Trader alert from the InfoServer table — inverter cap breach.

Simple, stdlib-only. No live AEMO connection, no real bidding.

Idea in one line:
  InfoServer says what cap the inverter is expected to run at.
  If the actual inverter output is now greater than that cap,
  raise an alert so the trader knows to control the output and
  send a rebid to the market.

Run:  python3 trader_alert.py
Test: python3 -m unittest test_trader_alert -v

InfoServer table columns (CSV):
  interval, duid, expected_cap_mw, actual_mw, price_aud_per_mwh

  interval            5-minute interval number, 0-287
  duid                Dispatchable Unit Identifier, e.g. BATT1
  expected_cap_mw     cap the InfoServer expects for this interval
  actual_mw           inverter output now (MW, discharge is positive)
  price_aud_per_mwh   RRP for the interval, for the alert message
"""

import csv
from dataclasses import dataclass


@dataclass
class InfoServerRow:
    interval: int
    duid: str
    expected_cap_mw: float
    actual_mw: float
    price_aud_per_mwh: float = 0.0


def load_info_server_table(path):
    """Read an InfoServer CSV table into a list of InfoServerRow."""
    rows = []
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            rows.append(InfoServerRow(
                interval=int(row["interval"]),
                duid=row["duid"],
                expected_cap_mw=float(row["expected_cap_mw"]),
                actual_mw=float(row["actual_mw"]),
                price_aud_per_mwh=float(row.get("price_aud_per_mwh") or 0.0),
            ))
    return rows


def check_inverter_cap(row):
    """Check one InfoServer row. Return an alert dict.

    Alert only when actual is greater than the expected cap.
    Equal to the cap is OK — the inverter is at its limit, not over it.
    """
    excess_mw = round(row.actual_mw - row.expected_cap_mw, 2)
    if row.actual_mw > row.expected_cap_mw:
        return {
            "alert": True,
            "level": "BREACH",
            "interval": row.interval,
            "duid": row.duid,
            "expected_cap_mw": row.expected_cap_mw,
            "actual_mw": row.actual_mw,
            "excess_mw": excess_mw,
            "price_aud_per_mwh": row.price_aud_per_mwh,
            "message": (
                f"[{row.duid} interval {row.interval}] Inverter cap breach: "
                f"actual {row.actual_mw} MW > expected cap "
                f"{row.expected_cap_mw} MW by {excess_mw} MW "
                f"at ${row.price_aud_per_mwh:.0f}/MWh."
            ),
            # What the trader does next:
            "action": "Control the inverter down to the expected cap.",
            "rebid_mw": row.expected_cap_mw,
            "rebid": (
                f"Send a rebid for {row.duid}: reduce offered volume to "
                f"{row.expected_cap_mw} MW before gate closure."
            ),
        }
    return {
        "alert": False,
        "level": "OK",
        "interval": row.interval,
        "duid": row.duid,
        "expected_cap_mw": row.expected_cap_mw,
        "actual_mw": row.actual_mw,
        "excess_mw": excess_mw,
        "price_aud_per_mwh": row.price_aud_per_mwh,
        "message": (
            f"[{row.duid} interval {row.interval}] OK: actual "
            f"{row.actual_mw} MW within expected cap "
            f"{row.expected_cap_mw} MW."
        ),
        "action": "No action.",
        "rebid_mw": None,
        "rebid": "",
    }


def check_table(rows):
    """Check every row. Return only the alerts (breaches)."""
    return [check_inverter_cap(row) for row in rows if check_inverter_cap(row)["alert"]]


def sample_table():
    """A small sample InfoServer table, matching the prototype battery.

    Interval 204 is the evening peak: battery wants to discharge 50 MW,
    but InfoServer expects the inverter capped at 25 MW.
    """
    return [
        InfoServerRow(100, "BATT1", 50.0, 20.0, 20.0),
        InfoServerRow(204, "BATT1", 25.0, 50.0, 450.0),
        InfoServerRow(205, "BATT1", 25.0, 25.0, 450.0),
        InfoServerRow(206, "BATT1", 40.0, 50.0, 450.0),
    ]


def main():
    print("Trader alert — InfoServer inverter cap check")
    print("Table: data/info_server_sample.csv")
    print()
    try:
        rows = load_info_server_table("data/info_server_sample.csv")
    except FileNotFoundError:
        rows = sample_table()
    alerts = check_table(rows)
    for row in rows:
        print(" ", check_inverter_cap(row)["message"])
    print()
    if alerts:
        print(f"{len(alerts)} alert(s) — trader action needed:")
        for alert in alerts:
            print(f"  {alert['action']}")
            print(f"  {alert['rebid']}")
    else:
        print("No alerts — all inverter output within expected caps.")


if __name__ == "__main__":
    main()
