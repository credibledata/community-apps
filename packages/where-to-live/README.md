# Where to live

Say what you want from a place to live, and every US county is scored, mapped and explained, today and by
mid-century. The scoring is a Malloy model: the reader's settings travel as Malloy givens, so Credible's agent and an
analyst run the same `match` the app does, and can explain any county. The idea comes from "A Home Fit For You", an
entry in MotherDuck's DiveMaxxing 2026.

## What it shows

| View | Address | What it answers |
|---|---|---|
| Find | `#/` | The matcher. Four starting points, then 18 factors in five groups (climate, cost, place, safety and health, daily life), each a plain question, a target where it has one, and how much it matters. A map of every county by match, the top matches beside it with why each is there, and what it gives up. Every setting is in the address, so a link shares the list |
| County | `#/county/<fips>` | One county against the whole country: a plain summary, its fit on each factor, its months, hot days now and by mid-century, disaster losses by hazard, home costs and building, everyday places, who moves in and out, where its friendships reach, and counties like it |
| Compare | `#/compare?ids=` | Up to four counties side by side, factor by factor |
| 2050 | `#/2050` | Added hot days by mid-century for every county, and the reader's top matches then against now |
| Moves | `#/moves` | The counties gaining and losing the most people, then one county's arrivals, departures and friendships |
| Explore | `#/explore` | One factor at a time across the country, by state and kind of place, and what a cheaper home comes with |
| About | `#/about` | Sources with credits and terms, how the score is made, coverage, caveats |

`tooling/MODEL-NOTES.md` describes the model: each factor's rule, the givens, the views and the choices behind them.

## Sources

Each credit line is the one the source's `pipeline/*/TABLES.md` asks for.

| Data | Publisher | Terms | Credit |
|---|---|---|---|
| People, homes, income, commutes, internet | U.S. Census Bureau, ACS 2020-2024 5-year | US government work | Source: U.S. Census Bureau, American Community Survey 2020-2024 5-year estimates. |
| Kinds of place | USDA Economic Research Service | US government work | Source: USDA Economic Research Service, Rural-Urban Continuum Codes 2023. |
| Climate normals | NOAA NCEI | US government work, no-warranty disclaimer | Climate averages 1991-2020: NOAA NCEI, Monthly U.S. Climate Divisional Database (nClimDiv), doi:10.7289/V5M32STR. Snowfall: NOAA NCEI, U.S. Climate Normals 1991-2020, station normals. |
| July dew point | PRISM Group, Oregon State University | "may be freely reproduced and distributed" with name, URL and access date | July dew point: PRISM Group, Oregon State University, https://prism.oregonstate.edu, accessed 18 Dec 2026. |
| Future heat | NOAA Climate Resilience Information System (LOCA2, CMIP6) | CC BY 4.0 | U.S. Federal Government, 2024: Climate Resilience Information System. [Online] https://cris.climate.gov. Accessed 18 Dec 2026. |
| Natural hazards | FEMA National Risk Index, December 2025 (v1.20) | FEMA Terms and Conditions | This product uses the Federal Emergency Management Agency's National Risk Index dataset API or downloadable datasets but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency's website(s). |
| Air quality | U.S. EPA AirData | US government work | Air quality: U.S. EPA AirData, annual AQI by county, 2023 to 2025. |
| Primary care doctors | HRSA Area Health Resources Files (AMA physician data) | AMA data under copyright restrictions; see Caveats | Health Resources and Services Administration. (2026). Area Health Resources Files: Physician data from the American Medical Association [Data set]. |
| Home values and rents | Zillow Economic Research | Free for public use; "Proper and clear attribution of all data to Zillow is required." | Home values and rents: Zillow Home Value Index and Zillow Observed Rent Index, Zillow Economic Research. |
| Building permits | U.S. Census Bureau, Building Permits Survey | US government work | Building permits: U.S. Census Bureau, Building Permits Survey. |
| Moves | IRS Statistics of Income | US government work | Source: IRS Statistics of Income, county-to-county migration data, 2019-2020 to 2023-2024. |
| Friendships | Meta, via the Humanitarian Data Exchange | CC0 | Friendship ties: Meta Social Connectedness Index (January 2026), via the Humanitarian Data Exchange. |
| Everyday places | Overture Maps Foundation, release 2026-12-16 | Per record: CDLA Permissive 2.0, Apache 2.0 (Foursquare), CC0 | Places: Overture Maps Foundation, overturemaps.org, release 2026-12-16. Data from Meta, Microsoft, BrightQuery, DAC, Uberall, RenderSEO, Birdeye and PinMeTo, available under CDLA Permissive 2.0. Data from Foursquare. Copyright 2024 Foursquare Labs, Inc. All rights reserved. Available under Apache 2.0. Foursquare data was transformed to the Overture schema. Data from AllThePlaces, available under CC0 1.0. |
| Parks, airports, population centers | NPS, FAA, OurAirports, Census | US government works; OurAirports public domain | Park boundaries: National Park Service Land Resources Division. Boardings: FAA, CY 2025 Commercial Service Enplanements. Airport locations: OurAirports. Population centers: U.S. Census Bureau, 2020 Census. |
| County boundaries | U.S. Census Bureau | Free with acknowledgement | County boundaries: U.S. Census Bureau, 2024 Cartographic Boundary Files. |

The data was reshaped: every table is keyed by a 5-digit county code over one list of 3,144 counties (Connecticut
as its 9 planning regions), and the model joins them. The app is independent; no source made or endorses it.

## Caveats

- County numbers are averages over towns, suburbs and open land.
- ACS figures cover 2020 to 2024 and lag today's prices; Zillow is more recent.
- Climate models run warm against the record, so the app only shows their change, never their count beside the record.
- IRS moves leave out arrivals from abroad, so big cities can look as if they are shrinking.
- Overture listings run high and include closed places; the app compares counties rather than counting.
- Doctor counts come from AMA data in HRSA's Area Health Resources Files, which HRSA says may not be reproduced
  without the copyright owner's consent. The app shows them as primary care doctors per 100,000 people.
- Every threshold and slope in the score is the model's choice and is documented on its field.

## How to rebuild

From the package root, with the package's venv (`pipeline/.venv/bin/python -I pipeline/<area>/<script>.py`):

1. `counties/build_counties.py` (the master county list)
2. `people/build_people.py`, `people/build_rural_urban.py`
3. `climate/build_climate.py`, `climate/build_heat_future.py`
4. `housing/build_zillow.py`, `housing/build_permits.py`
5. `risk/build_risk.py`, `risk/build_air.py`, `risk/build_health_access.py`, `risk/build_county_centers.py`,
   `risk/build_outdoors.py`, `risk/build_travel.py`
6. `places/fetch_overture.py`, `places/build_amenities.py`
7. `moves/build_moves.py`, `moves/build_friend_ties.py`
8. `model/build_similar.py` (reads the tables above)
9. `boundaries/build_topo.mjs` (the map file in `public/vendor/maps`, pinned; rebuild only when the boundaries change)

Then `tooling/load_tables.sh plan`, `first` (or `refresh`) and `verify` load each table in `tooling/tables.txt` into
Credible's `community` database as `where_to_live__<table>`. Locally, `tooling/serve.sh` serves the package on a
Publisher over the Parquet files.

## The card

- The thing: a house with a heart-shaped window. Apt, but it says "real estate", not "where".
- The place: the lower 48 shaded by the default reader's match. True to the data and unlike any card but the wildfire map.
- The unit, arranged by the data: a row of map pins of rising height for the top matches. Reads as a ranking, not as places.

Picked: the place. The lower 48 as a halftone of dots in the maps' ramp, gold to indigo, each dot the default reader's fit for the counties around it and larger where it is better (from `match -> map_scores`), and one pin on the best match. Square tiles in two tones read too close to the wildfire card, and the counties themselves turned to speckle at card size. `tooling/draw_card.cjs` draws it.
