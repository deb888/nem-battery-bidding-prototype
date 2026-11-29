"""
Trader alert from AEMO's Electricity Data Model (MMSDM) — not an
invented InfoServer table.

This follows the actual MMS tables in AEMO's Electricity Data Model
Report, published on NEMWEB. There is no "expected_cap_mw" column
in MMS. The cap is expressed like this:

  DISPATCHLOAD.SEMIDISPATCHCAP
      NUMBER(3,0), boolean flag: 1 = the dispatch target is capped.
  DISPATCHLOAD.TOTALCLEARED
      NUMBER(15,5), target MW for end of period — the capped target.
  DISPATCHLOAD.AVAILABILITY
      NUMBER(15,5), bid energy availability MW — what the unit could
      do if it was not capped. Curtailment = AVAILABILITY - TOTALCLEARED
      when SEMIDISPATCHCAP = 1.
  DISPATCH_UNIT_SCADA.SCADAVALUE
      NUMBER(16,6), instantaneous MW from SCADA at the start of the
      dispatch interval — what the inverter is actually doing now.
  DISPATCHPRICE.RRP
      Regional Reference Price, $/MWh, for the region and interval.
  BIDDAYOFFER_D.PRICEBAND1..PRICEBAND10
      10 price bands, locked 12:30 day before.
  BIDPEROFFER_D.BANDAVAIL1..BANDAVAIL10
      per-interval band availability — the volumes a rebid changes.

Alert rule, in MMS terms:
  if SEMIDISPATCHCAP = 1 and SCADAVALUE > TOTALCLEARED:
      breach. Excess = SCADAVALUE - TOTALCLEARED.
      Trader action: control the inverter down to TOTALCLEARED,
      and send a rebid (BIDPEROFFER_D) reducing offered volume to
      TOTALCLEARED before gate closure.

Join key for every table: SETTLEMENTDATE + DUID.
DISPATCHPRICE joins on SETTLEMENTDATE + REGIONID (VIC1 here).

Run:  python3 trader_alert.py
Test: python3 -m unittest test_trader_alert -v

Sample files in data/ use the exact MMS column names above.
They are samples, not real AEMO data.
"""

import csv
from dataclasses import dataclass


@dataclass
class MMSRow:
    """One 5-minute interval for one DUID, joined across MMS tables."""
    settlementdate: str  # e.g. "2026-11-30 17:05:00", NEM time
    duid: str
    regionid: str = "VIC1"
    semidispatchcap: int = 0  # DISPATCHLOAD.SEMIDISPATCHCAP, 0 or 1
    availability_mw: float = 0.0  # DISPATCHLOAD.AVAILABILITY
    totalcleared_mw: float = 0.0  # DISPATCHLOAD.TOTALCLEARED
    scadavalue_mw: float = 0.0  # DISPATCH_UNIT_SCADA.SCADAVALUE
    rrp: float = 0.0  # DISPATCHPRICE.RRP


def _read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def load_mms_dispatchload(path):
    """DISPATCHLOAD: SETTLEMENTDATE, DUID, TOTALCLEARED, AVAILABILITY,
    SEMIDISPATCHCAP. Keyed by (SETTLEMENTDATE, DUID)."""
    rows = {}
    for row in _read_csv(path):
        key = (row["SETTLEMENTDATE"], row["DUID"])
        rows[key] = {
            "semidispatchcap": int(row["SEMIDISPATCHCAP"]),
            "availability_mw": float(row["AVAILABILITY"]),
            "totalcleared_mw": float(row["TOTALCLEARED"]),
        }
    return rows


def load_mms_scada(path):
    """DISPATCH_UNIT_SCADA: SETTLEMENTDATE, DUID, SCADAVALUE."""
    rows = {}
    for row in _read_csv(path):
        rows[(row["SETTLEMENTDATE"], row["DUID"])] = float(row["SCADAVALUE"])
    return rows


def load_mms_price(path):
    """DISPATCHPRICE: SETTLEMENTDATE, REGIONID, RRP."""
    rows = {}
    for row in _read_csv(path):
        rows[(row["SETTLEMENTDATE"], row["REGIONID"])] = float(row["RRP"])
    return rows


def join_mms_rows(dispatchload_path, scada_path, price_path, regionid="VIC1"):
    """Join the three MMS tables on SETTLEMENTDATE / DUID / REGIONID."""
    dispatchload = load_mms_dispatchload(dispatchload_path)
    scada = load_mms_scada(scada_path)
    prices = load_mms_price(price_path)
    rows = []
    for (settlementdate, duid), d in sorted(dispatchload.items()):
        rows.append(MMSRow(
            settlementdate=settlementdate,
            duid=duid,
            regionid=regionid,
            semidispatchcap=d["semidispatchcap"],
            availability_mw=d["availability_mw"],
            totalcleared_mw=d["totalcleared_mw"],
            scadavalue_mw=scada.get((settlementdate, duid), 0.0),
            rrp=prices.get((settlementdate, regionid), 0.0),
        ))
    return rows


def check_inverter_cap(row):
    """Check one MMS row. Return an alert dict.

    Breach only when the target is capped (SEMIDISPATCHCAP = 1) and
    the actual SCADA output is above the capped target TOTALCLEARED.
    SCADAVALUE == TOTALCLEARED is OK — at the cap, not over it.
    """
    excess_mw = round(row.scadavalue_mw - row.totalcleared_mw, 2)
    curtailment_mw = round(row.availability_mw - row.totalcleared_mw, 2)
    if row.semidispatchcap == 1 and row.scadavalue_mw > row.totalcleared_mw:
        return {
            "alert": True,
            "level": "BREACH",
            "settlementdate": row.settlementdate,
            "duid": row.duid,
            "regionid": row.regionid,
            "semidispatchcap": row.semidispatchcap,
            "availability_mw": row.availability_mw,
            "totalcleared_mw": row.totalcleared_mw,
            "scadavalue_mw": row.scadavalue_mw,
            "excess_mw": excess_mw,
            "curtailment_mw": curtailment_mw,
            "rrp": row.rrp,
            "message": (
                f"[{row.duid} {row.settlementdate}] Inverter cap breach: "
                f"SEMIDISPATCHCAP=1, SCADAVALUE {row.scadavalue_mw} MW > "
                f"TOTALCLEARED {row.totalcleared_mw} MW by {excess_mw} MW "
                f"at ${row.rrp:.0f}/MWh."
            ),
            "action": "Control the inverter down to TOTALCLEARED.",
            "rebid_mw": row.totalcleared_mw,
            "rebid": (
                f"Send a rebid for {row.duid} (BIDPEROFFER_D): reduce "
                f"offered volume to {row.totalcleared_mw} MW before "
                f"gate closure."
            ),
        }
    return {
        "alert": False,
        "level": "OK",
        "settlementdate": row.settlementdate,
        "duid": row.duid,
        "regionid": row.regionid,
        "semidispatchcap": row.semidispatchcap,
        "availability_mw": row.availability_mw,
        "totalcleared_mw": row.totalcleared_mw,
        "scadavalue_mw": row.scadavalue_mw,
        "excess_mw": excess_mw,
        "curtailment_mw": curtailment_mw,
        "rrp": row.rrp,
        "message": (
            f"[{row.duid} {row.settlementdate}] OK: SCADAVALUE "
            f"{row.scadavalue_mw} MW within TOTALCLEARED "
            f"{row.totalcleared_mw} MW (SEMIDISPATCHCAP="
            f"{row.semidispatchcap})."
        ),
        "action": "No action.",
        "rebid_mw": None,
        "rebid": "",
    }


# Backwards-compatible name for the MMS check.
check_mms_cap = check_inverter_cap


def check_table(rows):
    """Check every row. Return only the alerts (breaches)."""
    return [r for r in (check_inverter_cap(row) for row in rows) if r["alert"]]


def sample_table():
    """Sample MMS rows, matching data/mms_*_sample.csv."""
    return [
        MMSRow("2026-11-30 17:00:00", "BATT1", "VIC1", 0, 50.0, 50.0, 20.0, 20.0),
        MMSRow("2026-11-30 17:05:00", "BATT1", "VIC1", 1, 50.0, 25.0, 50.0, 450.0),
        MMSRow("2026-11-30 17:10:00", "BATT1", "VIC1", 1, 50.0, 25.0, 25.0, 450.0),
        MMSRow("2026-11-30 17:15:00", "BATT1", "VIC1", 1, 50.0, 40.0, 50.0, 450.0),
    ]


def main():
    print("Trader alert — AEMO Electricity Data Model (MMSDM)")
    print("Tables: DISPATCHLOAD + DISPATCH_UNIT_SCADA + DISPATCHPRICE")
    print()
    try:
        rows = join_mms_rows(
            "data/mms_dispatchload_sample.csv",
            "data/mms_dispatch_unit_scada_sample.csv",
            "data/mms_dispatchprice_sample.csv",
        )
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
        print("No alerts — all SCADA output within capped targets.")


if __name__ == "__main__":
    main()
