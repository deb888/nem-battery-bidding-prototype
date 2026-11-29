# AEMO Electricity Data Model (MMSDM) — the tables this repo follows

Source: AEMO, MMS Data Model Report (Electricity Data Model),
published on NEMWEB at nemweb.com.au / visualisations.aemo.com.au.
The tables below are the actual MMS tables. Do not invent columns —
there is no `expected_cap_mw` column in MMS.

All times are NEM time. All dispatch tables are 5-minute, 288
intervals a day. Join key: `SETTLEMENTDATE` + `DUID`.
Price joins on `SETTLEMENTDATE` + `REGIONID`.

## The tables the trader alert uses

### DISPATCHLOAD — dispatch target (Package: DISPATCH)

What AEMO dispatched each unit to, every 5 minutes.
Private for the current day, public next day.

| Column | Type | What it means |
|---|---|---|
| SETTLEMENTDATE | DATE | Interval date-time, e.g. `2026-11-30 17:05:00` |
| DUID | VARCHAR2(10) | Dispatchable Unit Identifier |
| INTERVENTION | NUMBER(2,0) | 0 = pricing run, 1 = physical run |
| RUNNO | NUMBER(3,0) | Dispatch run no, always 1 |
| INITIALMW | NUMBER(15,5) | Initial MW at start of period |
| TOTALCLEARED | NUMBER(15,5) | **Target MW for end of period — the capped target** |
| AVAILABILITY | NUMBER(15,5) | **Bid energy availability MW — what the unit could do uncapped** |
| SEMIDISPATCHCAP | NUMBER(3,0) | **1 = the target is capped, 0 = not capped. A flag, not MW** |
| RAMPDOWNRATE / RAMPUPRATE | NUMBER(15,5) | Ramp rates, lesser of bid or telemetered rate |

Primary key: `DUID, INTERVENTION, RUNNO, SETTLEMENTDATE`.

Curtailment, when capped: `AVAILABILITY - TOTALCLEARED`.

### DISPATCH_UNIT_SCADA — actual output (Package: DISPATCH)

What the unit actually did, from SCADA at the start of the interval.
Public data, every 5 minutes, 288 rows per unit per day.

| Column | Type | What it means |
|---|---|---|
| SETTLEMENTDATE | DATE | Date-time of the dispatch interval |
| DUID | VARCHAR2(20) | Dispatchable Unit Identifier |
| SCADAVALUE | NUMBER(16,6) | **Instantaneous MW reading from SCADA** |

Primary key: `DUID, SETTLEMENTDATE`.

This is the "actual" in the trader alert. Compare it with
`DISPATCHLOAD.TOTALCLEARED`.

### DISPATCHPRICE — price (Package: DISPATCH)

5-minute dispatch prices, every 5 minutes.

| Column | Type | What it means |
|---|---|---|
| SETTLEMENTDATE | DATE | Interval date-time |
| REGIONID | VARCHAR2 | e.g. `VIC1`, `NSW1`, `QLD1`, `SA1`, `TAS1` |
| INTERVENTION | NUMBER(2,0) | Intervention flag |
| RRP | NUMBER | **Regional Reference Price, $/MWh** |

Primary key: `SETTLEMENTDATE, REGIONID, INTERVENTION`.
On a price revision the new price goes to `RRP` and the old price
to `ROP`, as an audit trail.

### DISPATCHREGIONSUM — regional summary (Package: DISPATCH)

Regional dispatch result per 5-minute interval.

Key columns: `SETTLEMENTDATE, REGIONID, TOTALDEMAND,
AVAILABLEGENERATION, DISPATCHABLEGENERATION, CLEAREDSUPPLY,
SEMISCHEDULE_CLEAREDMW, SEMISCHEDULE_COMPLIANCEMW`.

### BIDDAYOFFER_D — daily bid, price bands (Package: BIDDING)

Daily bid summary. Price bands are locked at 12:30 the day before
and cannot be rebid.

Key columns: `SETTLEMENTDATE, DUID, BIDTYPE, PRICEBAND1..PRICEBAND10,
MAXAVAIL, FIXEDLOAD`.

### BIDPEROFFER_D — per-interval bid, volumes (Package: BIDDING)

Per-interval availability and rebids. This is the table a rebid
changes.

Key columns: `SETTLEMENTDATE, DUID, BIDTYPE, BANDAVAIL1..BANDAVAIL10`.
Join with `BIDDAYOFFER_D` on `DUID, SETTLEMENTDATE, BIDTYPE`.

### DUDETAIL — unit registration (Package: PARTICIPANT)

Static details per unit, updated only when registration changes.
Public.

Key columns: `DUID, EFFECTIVEDATE, VERSIONNO, CONNECTIONPOINTID,
REGISTEREDCAPACITY, MAXCAPACITY` — maximum capacity as used for
bid validation.

### DISPATCHOFFERTRK — which bid was used (Package: DISPATCH)

Bid tracking: which bids from `BIDDAYOFFER` / `BIDPEROFFER` were
applied for a given unit and bid type in each dispatch interval.
Updates every 5 minutes. Private, public next day.

Key columns: `SETTLEMENTDATE, DUID, BIDTYPE, BIDSETTLEMENTDATE,
BIDOFFERDATE`.

## How the trader alert maps to MMS

| Alert idea | MMS table and column |
|---|---|
| Is the target capped? | `DISPATCHLOAD.SEMIDISPATCHCAP` = 1 |
| Capped target / cap MW | `DISPATCHLOAD.TOTALCLEARED` |
| What it could do uncapped | `DISPATCHLOAD.AVAILABILITY` |
| Actual inverter output now | `DISPATCH_UNIT_SCADA.SCADAVALUE` |
| Price at that interval | `DISPATCHPRICE.RRP` (by `REGIONID`) |
| Rebid volumes | `BIDPEROFFER_D.BANDAVAIL1..10` |
| Price bands (locked) | `BIDDAYOFFER_D.PRICEBAND1..10` |
| Unit max capacity | `DUDETAIL.MAXCAPACITY` |

Alert rule, in MMS terms:

```
if DISPATCHLOAD.SEMIDISPATCHCAP = 1
   and DISPATCH_UNIT_SCADA.SCADAVALUE > DISPATCHLOAD.TOTALCLEARED:
    breach
    excess_mw = SCADAVALUE - TOTALCLEARED
    curtailment_mw = AVAILABILITY - TOTALCLEARED
    action: control inverter down to TOTALCLEARED
    rebid: BIDPEROFFER_D, reduce volume to TOTALCLEARED,
           before gate closure
```

Example in `data/mms_*_sample.csv`, BATT1, VIC1:

| SETTLEMENTDATE | SEMIDISPATCHCAP | TOTALCLEARED | SCADAVALUE | RRP | Result |
|---|---|---|---|---|---|
| 2026-11-30 17:00:00 | 0 | 50 | 20 | $20 | OK |
| 2026-11-30 17:05:00 | 1 | 25 | 50 | $450 | **BREACH, excess 25 MW** |
| 2026-11-30 17:10:00 | 1 | 25 | 25 | $450 | OK, at cap |
| 2026-11-30 17:15:00 | 1 | 40 | 50 | $450 | **BREACH, excess 10 MW** |

## Where the data comes from

- Current reports: `nemweb.com.au/Reports/Current/` — one file per
  event, e.g. `Dispatch_SCADA`, `DispatchPrice`, `DispatchLoad`.
- MMSDM archive: `nemweb.com.au/Data_Archive/` — monthly snapshots.
- Full report: AEMO MMS Data Model Report, Electricity Data Model,
  at visualisations.aemo.com.au — package DISPATCH, BIDDING,
  PARTICIPANT.

The sample CSVs in `data/` use the exact MMS column names above.
They are samples, not real AEMO data. To use real data, download
the matching NEMWEB files and replace the sample rows — the column
names and join keys stay the same.
