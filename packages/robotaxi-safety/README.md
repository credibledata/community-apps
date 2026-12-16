# How safe are robotaxis

A data app on the crashes driverless cars report to the US government, county by county, and how often Waymo's
robotaxis crash per mile compared with human drivers on the same streets.

## What it responds to

- Swiss Re's study of Waymo's insurance claims over 220 million miles (Swiss Re, Waymo and CleanTechnica,
  December 10, 2026; Yahoo Finance, December 11): "Waymo robotaxis have 95% fewer injury claims than human drivers".
- Reports that nearly half of those miles carry no passenger (Futurism; SFGATE, "Waymo is increasingly driving
  around with no passengers"), and the Google trending search "waymo empty robotaxi miles" (December 14).
- City-by-city figures reporting Waymo's edge widening in San Francisco and Phoenix while Los Angeles and Atlanta
  slip (December 16).

## The questions

**1. Do driverless cars crash less often per mile than human drivers where they drive?** The fair comparison is
crashes per million miles on the same kinds of streets in the same cities, at the same severity (injury, airbag,
serious injury), not raw counts. Data: each driverless crash report (NHTSA's Standing General Order), Waymo's
rider-only miles by county, and a human crash rate for those streets. Baseline: human drivers in the same
counties, on non-freeway roads. *Answer: yes, by Waymo's own count and benchmark. Over 339 million rider-only miles, Waymo had 84% fewer injury crashes than human drivers would be expected to have on the same roads (215 against 1,355), and 95% fewer serious-injury crashes (4 against 76). Airbag crashes 83% fewer, police-reported 79% (`waymo_benchmarks -> kpis`). Rests on Waymo's Safety Impact hub; Swiss Re's insurance study (reported, not measured here) points the same way: 95.2% fewer bodily-injury claims.*

**2. Which cities, and is the gap widening or closing?** Rates by county for each place Waymo drives, and how they
moved as miles grew. Data: Waymo's miles and crashes by county, and the crash reports by month. Baseline: each
county's own human rate. *Answer: the gap varies widely by county: San Francisco 91% fewer injury crashes, Fulton (Atlanta) 86%, Travis (Austin) 86%, Maricopa (Phoenix) 75%, Los Angeles 64% (`waymo_benchmarks -> by_county`, with 95% intervals). Whether it is widening is left open: Waymo's hub gives each county's figures over all its miles, not by period. Rests on Waymo's hub.*

**3. What do robotaxis hit, and how badly?** Crash partner (car, cyclist, pedestrian, fixed object), whether the
robotaxi was moving or stopped, speed, and highest injury. Data: the crash reports' fields. Baseline: the same
mix across all companies. *Answer: mostly other cars. 1,348 of the reports since April 2025 involved a car, SUV, pickup or van; 31 a pedestrian, cyclist or scooter, 18 of them with an injury. In 989 reports the automated vehicle was stopped or parked, against 959 moving. Most reported no injury; 181 had a minor one at worst, and 2 were fatal (`crashes -> by_partner`, `by_av_state`, `by_severity`). Rests on NHTSA's crash reports; a report is not a finding of fault.*

**4. Beyond Waymo: Zoox, Tesla, Avride and the rest.** How many crashes each company reports, where, and of what
kind. Data: the crash reports. Baseline: none for rates, since only Waymo publishes miles; counts only.
*Answer: Waymo filed the most reports, 1,608, because it drives the most driverless miles; Zoox, Avride (91) and Tesla follow far behind (`crashes -> by_company`). No company but Waymo publishes miles, so these stay counts, not rates. Rests on NHTSA's crash reports.*

**5. How do these compare with the deaths on the same roads?** Fatal crashes by human drivers in the same
counties each year, as scale beside the robotaxi record. Data: NHTSA's Fatality Analysis Reporting System.
Baseline: the five years before. *Answer: human drivers killed 39,254 people on US roads in 2024, up from 36,355 in 2019 (`fars -> by_year`); in Los Angeles County alone, 778 in 2024 (`counties -> deaths_by_year`). Shown as the scale beside the robotaxi record, not added to it: FARS ends in 2024, before most robotaxi miles. Rests on NHTSA's FARS.*

## Sources

All fetched 2026-12-16.

| Dataset | Publisher | What it is | Span | Grain | Terms |
|---|---|---|---|---|---|
| [Standing General Order crash reports, ADS](https://www.nhtsa.gov/laws-regulations/standing-general-order-crash-reporting) | NHTSA | Every crash a company running automated driving systems must report | Incidents 2025-04 to 2026-11 (this file) | One report (latest version per Report ID) | US government work, public domain |
| [Safety Impact data hub](https://waymo.com/safety/impact/), CSV1-CSV3 | Waymo | Rider-only miles by county; each crash with its SGO report ID; crash rates against human benchmarks | 2020-09 to 2026-09 | County; crash; outcome x location | © Waymo LLC; published "allowing any researcher or other third party to replicate and verify the results" |
| [Fatality Analysis Reporting System](https://www.nhtsa.gov/research-data/fatality-analysis-reporting-system-fars) | NHTSA | Every fatal crash on US public roads | 2019-2024 | County x year (from each crash) | US government work, public domain |
| [2020 place and county codes](https://www.census.gov/library/reference/code-lists/ansi.html) | US Census Bureau | City-to-county lookup used to place each crash report in a county | 2020 | Place x county | Public domain |
| [Waymo safety study](https://www.swissre.com/reinsurance/insights/waymo-safety.html) | Swiss Re | **Reported figures**, not measured here: 95.2% fewer bodily-injury claims, 93.7% fewer property-damage claims, over 220.7 million miles | 2019-01 to 2026-03, published 2026-12-10 | Three figures | Quoted with attribution |

Swiss Re's figures stay in a table of their own and are always shown as Swiss Re's; no rate in the app is
computed from them.

**Withheld:** the crash reports' narrative, street address, latitude and longitude, ZIP code (NHTSA marks it as
possibly identifying), VIN and serial number are dropped. 30 reports have a narrative NHTSA withheld as
confidential.

### Cross-source check

- **Crash reports to Waymo's hub.** Of the 1,541 Waymo SGO report IDs in the hub's crash list since 2025-04, 1,349
  are in NHTSA's current crash-report file and join on Report ID. The other 192 are reports NHTSA holds in its
  archive files (incidents before the current file's window, or other versions), which this machine could not reach.
- **Counties.** 1,946 of 1,948 crash reports get a county: 1,349 from Waymo's own county, 371 from a hand lookup
  for cities spanning several counties or neighbourhoods the Census does not list, and 226 from the Census place
  that lies in one county. Two have no city.
- **Waymo's rate against its benchmark**, for any-injury crashes in all locations (dynamic benchmark), is the
  same in the shaped table as on Waymo's hub: 0.63 against 4.0 per million miles, 84.1% fewer.
- **FARS counties** match the Census county list for all but one to five county codes a year (unknown-county codes).

### Rebuild

`pipeline/fetch.sh /tmp/raw` downloads every source; the commands at its end shape them into `/tmp/shaped`. Each
file is loaded as a managed table in the `community` database:

| Table | Rows | Script |
|---|---|---|
| `robotaxi_safety__crashes` | 1,948 | `shape_crashes.py` |
| `robotaxi_safety__places` | 47 | `shape_crashes.py` |
| `robotaxi_safety__waymo_miles` | 18 | `shape_waymo.py` |
| `robotaxi_safety__waymo_crashes` | 2,269 | `shape_waymo.py` |
| `robotaxi_safety__waymo_benchmarks` | 799 | `shape_waymo.py` |
| `robotaxi_safety__fars_county_year` | 17,135 | `shape_fars.py` |
| `robotaxi_safety__reported` | 3 | `reported.csv` |

**Refresh:** none. NHTSA updates the crash reports monthly and Waymo its hub quarterly, but the app's headline is
the per-mile comparison over all of Waymo's miles, which moves slowly; the monthly revisit picks up new releases.

## The card

- The thing: a driverless car with its roof sensor, and a check mark for the safety question. Picked: it names the subject at a glance.
- The place: the five Waymo counties as shapes, shaded by percent fewer. Too small to tell apart on a card.
- The unit: 100 expected human injury crashes as dots, 16 of them filled for Waymo. True to the headline, but it reads as a chart before it reads as cars.

Built by Credible's app-builder.
