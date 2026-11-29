# NEM Battery Bidding Prototype — with Inverter Dispatch

A small Python prototype for AEMO National Electricity Market (NEM)
battery bidding, with the Inverter Dispatch concept included.

No live AEMO connection. No real bidding. Sample prices only.
For learning and demonstration.

## Concept, in 30 seconds

1. AEMO dispatches the NEM every 5 minutes, 288 intervals a day.
2. Each battery unit offers up to 10 price bands. AEMO stacks them
   cheapest first. The last offer accepted sets the Regional Reference
   Price (RRP). Everyone dispatched is paid the RRP.
3. A battery charges when the price is low and discharges when the
   price is high. That is energy arbitrage.
4. The inverter is the gate between the battery (DC) and the grid (AC).
   Inverter Dispatch is AEMO's way of setting an inverter setpoint
   and curtailing it when the network cannot take more power.
5. So the flow is: price -> battery decision -> inverter dispatch
   -> grid -> revenue at the RRP.

Full step-by-step concept: [docs/inverter-dispatch.md](docs/inverter-dispatch.md)

## Run it

```bash
python3 battery_bidding.py
python3 trader_alert.py
python3 -m unittest test_battery_bidding test_trader_alert -v
```

No dependencies. Python 3.11+.

## Trader alert — AEMO Electricity Data Model (MMSDM)

`trader_alert.py` follows the actual MMS tables, see
[docs/mms-data-model.md](docs/mms-data-model.md). No invented
`expected_cap_mw` column.

It joins `DISPATCHLOAD` (TOTALCLEARED, AVAILABILITY,
SEMIDISPATCHCAP), `DISPATCH_UNIT_SCADA` (SCADAVALUE) and
`DISPATCHPRICE` (RRP) on SETTLEMENTDATE + DUID. If
SEMIDISPATCHCAP = 1 and SCADAVALUE > TOTALCLEARED, it raises an
alert: control the inverter down to TOTALCLEARED and send a rebid
(BIDPEROFFER_D) at that volume, before gate closure.

Example: 2026-11-30 17:05, BATT1, SEMIDISPATCHCAP=1,
TOTALCLEARED 25 MW, SCADAVALUE 50 MW → breach by 25 MW at
$450/MWh → rebid at 25 MW.

## What you get

- `battery_bidding.py` — Battery, InverterDispatch, 10 bid bands,
  5-minute simulation for one sample VIC day.
- `trader_alert.py` — MMS cap check, trader alert and rebid.
- `data/mms_dispatchload_sample.csv` — sample DISPATCHLOAD.
- `data/mms_dispatch_unit_scada_sample.csv` — sample SCADA.
- `data/mms_dispatchprice_sample.csv` — sample DISPATCHPRICE.
- `docs/mms-data-model.md` — the actual MMS tables, columns and
  how the alert maps to them.
- `test_battery_bidding.py` — tests for bands, charge/discharge,
  inverter curtailment, and the full-day simulation.
- `test_trader_alert.py` — tests for cap breach, OK, and rebid.
- `docs/inverter-dispatch.md` — the concept, step by step, with
  sources and next steps.

## Example output

```
NEM battery bidding prototype (VIC, sample day)
Bid bands (10, NEM rule):
  band  1: $  -1,000/MWh  5.0 MW
  ...
  band 10: $  20,300/MWh  5.0 MW

Inverter dispatch: rating 50 MW, curtailment 0% in this run
  intervals: 288
  charged_intervals: 11
  discharged_intervals: 18
  idle_intervals: 259
  revenue_aud: 33291.67
  final_soc_mwh: 10.0
```

Numbers are from sample prices, not real market results.

## Battery in the prototype

- 100 MWh capacity, 50 MW power, 90% efficiency
- State of charge kept between 10 and 90 MWh
- Charge at $30/MWh or less, discharge at $300/MWh or more

Change those numbers at the top of `battery_bidding.py` to try
a different battery.

## Inverter dispatch in the prototype

`InverterDispatch.dispatch_mw()` clamps to the 50 MW rating, then
applies curtailment: actual = limited x (1 - curtailment).
Curtailment 0 = no limit, 0.5 = half output, 1.0 = fully curtailed.

## What this is not

- Not a live AEMO bidder. It submits nothing to the market.
- Not financial advice. Do not bid for real on the basis of this code.
- No FCAS, no forecasting, no network constraints yet.

Next steps are in [docs/inverter-dispatch.md](docs/inverter-dispatch.md),
section 6.

## License

MIT
