# Inverter Dispatch — concept, step by step

Simple version. This is the concept behind the prototype in this repo.
It is about the Australian National Electricity Market (NEM), run by AEMO.

## 1. The NEM in one paragraph

Australia's NEM covers NSW, QLD, SA, TAS and VIC. It is a gross pool:
generators do not sell to one customer, they sell into one pool.
AEMO runs dispatch every 5 minutes, 288 times a day.
In each interval AEMO works out what the regions need, stacks all the
offers cheapest first, and dispatches the cheapest offers until demand
is met. That is done by AEMO's dispatch engine, NEMDE.

The last, most expensive offer accepted sets the price for that region.
That price is the Regional Reference Price (RRP). Everyone dispatched
in that region is paid the RRP, not their own bid price.

Since October 2021 the NEM settles every 5 minutes, not on a 30-minute
average. A battery that can react in seconds gets paid for the exact
5 minutes it helps, which is why batteries fit this market well.

## 2. Battery bidding in one paragraph

A battery is two things at once: a generator when it discharges, and
a load when it charges. So it bids in both directions.

Each unit has a Dispatchable Unit Identifier (DUID). For each DUID it
offers up to 10 price bands. Each band is a price and a quantity in MW.
Example: band 1 at -$1,000/MWh for 5 MW, band 10 at the price cap for
5 MW, and bands in between.

Prices are locked by 12:30 pm the day before. Volumes in each band can
still be moved around during the day by rebidding, up to gate closure,
about 20 seconds before the interval. A rebid needs a genuine reason,
such as changed market conditions.

A battery wants to charge when the price is low and discharge when the
price is high. That is energy arbitrage. It can also earn money in
Frequency Control Ancillary Services (FCAS), which pay it to be ready
to help keep frequency at 50 Hz. This prototype does energy only, no FCAS.

## 3. Inverter dispatch — what it is

A battery stores DC power. The grid runs on AC power. The inverter is
the box in between that converts DC to AC and back.

AEMO is developing an Inverter Management System, called Inverter
Dispatch. The idea is simple: AEMO and the networks need a way to tell
inverters what to do, and to turn them down when the network cannot
take more power.

In plain terms, inverter dispatch is:

1. AEMO / the network sets an active power setpoint for the inverter.
2. The inverter follows that setpoint, up to its rating in MW.
3. If the network is constrained, AEMO can curtail the inverter, which
   means reduce its output, sometimes to zero.
4. The inverter must also respect voltage and frequency limits.

Why it matters for batteries: a battery can decide to discharge 50 MW,
but if its inverter is curtailed to 25 MW, only 25 MW reaches the grid.
The bid, the battery, and the inverter are three separate steps, and
the inverter is the last gate before the market.

AEMO published a High Level Implementation Assessment for this
initiative on 19 December 2025. It is a preliminary design for
stakeholder feedback, not a finished live system. Treat the details
as developing, not final.

## 4. How this prototype implements it, step by step

### Workflow diagram

```mermaid
flowchart LR
    A["AEMO NEM\n5-min price (RRP)"] --> B["Battery decision\ncharge ≤ $30 / discharge ≥ $300 / else idle"]
    B --> C["10 bid bands\n-$1,000 to $20,300/MWh"]
    C --> D["Inverter dispatch\nclamp to 50 MW, then curtail"]
    D --> E["Grid (AC)\nactual MW delivered"]
    E --> F["Revenue\nat 5-min RRP"]
    F --> G["Update SoC\n10–90 MWh, 90% efficiency"]
    G --> A
```

In words: price → battery decision → bid bands → inverter dispatch → grid → revenue → update state of charge, then repeat for the next 5-minute interval.

File: `battery_bidding.py`. Stdlib only, no live data.

Step 1 — Price in.
`sample_prices_vic()` makes 288 five-minute prices for one sample VIC
day: cheap overnight, low midday, expensive in the evening peak.
These are sample numbers, not real AEMO prices.

Step 2 — Battery decision.
`Battery.decide_mw(price)` applies one simple rule:
- price $300/MWh or more, and charge left: discharge at 50 MW.
- price $30/MWh or less, and room left: charge at 50 MW.
- otherwise: idle.
It also respects minimum and maximum state of charge (10 to 90 MWh
in a 100 MWh battery).

Step 3 — Bid bands.
`build_bid_bands()` builds the 10 NEM bands, from -$1,000/MWh to the
$20,300/MWh price cap. In the real NEM those prices lock at 12:30 the
day before. Here they are fixed for illustration.

Step 4 — Inverter dispatch.
`InverterDispatch.dispatch_mw(target_mw)` is the inverter gate:
- first, clamp the target to the inverter rating, 50 MW.
- then, apply curtailment: actual = limited x (1 - curtailment).
- curtailment 0 = no limit, 0.5 = half output, 1.0 = fully curtailed.
This is the Inverter Dispatch concept in one function.

Step 5 — Update the battery.
`Battery.apply_mw(actual_mw)` updates state of charge for one
5-minute interval, with 90% round-trip efficiency. Discharging loses
a little, charging stores a little less than drawn.

Step 6 — Money.
`simulate()` adds up revenue over the day: discharged energy x price
minus charged energy x price, at the RRP for each interval.

## 5. What the prototype does not do

- No live AEMO / NEMWEB connection. Prices are samples.
- No real bidding to AEMO. This does not submit anything to the market.
- No FCAS, no network constraints, no forecasting.
- No inverter hardware control. The inverter here is a model, not a device.

Those are the next steps if you take this to market.

## 6. Next steps to send it to market

1. Replace sample prices with real AEMO NEMWEB data: DISPATCHPRICE
   for RRP, DISPATCHREGIONSUM for demand, from nemweb.com.au.
2. Add a price forecast, so the battery charges before a peak, not
   only after the price is already high.
3. Add FCAS bids alongside energy bids.
4. Add network limits and real inverter setpoints from the site.
5. Add logging, tests for edge cases, and a proper rebid loop.
6. Get market advice before bidding for real. This prototype is for
   learning and demonstration only.

## 7. Trader alert — AEMO Electricity Data Model (MMSDM)

File: `trader_alert.py`. Full table reference:
`docs/mms-data-model.md`. This follows the actual MMS tables, not
an invented InfoServer table — there is no `expected_cap_mw`
column in MMS.

How to place it in the workflow:

1. **MMS tables in.** Join on `SETTLEMENTDATE` + `DUID`:
   - `DISPATCHLOAD` — `TOTALCLEARED` (capped target MW),
     `AVAILABILITY` (what it could do uncapped),
     `SEMIDISPATCHCAP` (1 = target is capped, a flag, not MW).
   - `DISPATCH_UNIT_SCADA` — `SCADAVALUE` (actual MW now).
   - `DISPATCHPRICE` — `RRP` (by `REGIONID`, e.g. VIC1).
2. **Compare.** Breach only if `SEMIDISPATCHCAP = 1` and
   `SCADAVALUE > TOTALCLEARED`. Excess = `SCADAVALUE - TOTALCLEARED`.
   Curtailment = `AVAILABILITY - TOTALCLEARED`. Equal to the cap is OK.
3. **Alert the trader.** On a breach, the alert says the DUID,
   SETTLEMENTDATE, SEMIDISPATCHCAP, TOTALCLEARED, SCADAVALUE,
   excess MW, and RRP, e.g. 2026-11-30 17:05, BATT1:
   SEMIDISPATCHCAP=1, TOTALCLEARED 25 MW, SCADAVALUE 50 MW,
   excess 25 MW at $450/MWh.
4. **Control it.** Trader action: bring the inverter down to
   TOTALCLEARED — in this example, 50 MW → 25 MW.
5. **Rebid to the market.** Send a rebid for that DUID in
   `BIDPEROFFER_D` (`BANDAVAIL1..10`), reducing the offered volume
   to TOTALCLEARED, before gate closure (about 20 seconds before
   the interval). Price bands in `BIDDAYOFFER_D` (`PRICEBAND1..10`)
   are locked at 12:30 the day before and are not rebid.
6. **No breach, no alert.** If SCADAVALUE is within TOTALCLEARED,
   or SEMIDISPATCHCAP = 0, nothing is sent.

```mermaid
flowchart LR
    A["MMS: DISPATCHLOAD\nTOTALCLEARED + SEMIDISPATCHCAP"] --> B["Compare\nSCADAVALUE > TOTALCLEARED?"]
    C["MMS: DISPATCH_UNIT_SCADA\nSCADAVALUE"] --> B
    B -->|No| D["OK\nno action"]
    B -->|Yes, cap = 1| E["Trader alert\nBREACH, excess MW"]
    E --> F["Control inverter\ndown to TOTALCLEARED"]
    F --> G["Rebid: BIDPEROFFER_D\nat TOTALCLEARED, before gate closure"]
```

This prototype only raises the alert and prints the rebid. It does
not send a rebid to AEMO and does not control real hardware.

## Sources

- AEMO, Inverter Management System (Inverter Dispatch), High Level
  Implementation Assessment, 19 December 2025, aemo.com.au.
- AEMO NEMWEB public data, nemweb.com.au — DISPATCHPRICE,
  DISPATCHREGIONSUM, BIDDAYOFFER_D.
- NEM 5-minute dispatch and 10-band bidding: AEMO / AEMC market
  explanations, and the guides linked in the README.
