# Topics for the next community apps

Updated 2026-11-30. Run `build-next-topic` with a topic's package name as the note to build it. Reorder, edit, or
add a topic with `Added by:` your name.

## 1. An early flu season, in hospital beds

- Package: `flu-hospital-admissions`
- Why now: Flu activity has started weeks earlier than usual and is still climbing ahead of Thanksgiving, while CDC has said little about it, https://news.google.com/rss/articles/CBMibkFVX3lxTFBaSDVQX2tUa2Z5ZHcwRV8ycmZ1dWMxSWoyZ19fbW9iVnNPNG1XWTdqS0Z4OVZ3Mm9VS01yTW9uZTJMb2h4blBUbGl5aFg0eG9WalV2bGQ5cWNyMGw2UUhpWW4tcFZXRkxaVWRsQUJ3?oc=5 (CNN)
- Data: Weekly Hospital Respiratory Data (HRD) Metrics by Jurisdiction from CDC's National Healthcare Safety Network, https://data.cdc.gov/Public-Health-Surveillance/Weekly-Hospital-Respiratory-Data-HRD-Metrics-by-Ju/ua7e-t2fy, "Public Domain U.S. Government" on its data.cdc.gov page; 21,976 rows (one per state or territory per week, August 2020 to the week ending November 14, 2026) with 217 columns of flu, COVID and RSV admissions and bed use
- More data: Census Bureau state population estimates (public domain, US government), joined by state, so admissions read per 100,000 people
- Needs a key: none
- Lead view: weekly new flu hospital admissions in the US by season, with this season's line over the last five seasons at the same week
- Pages: a state, with its flu, COVID and RSV admissions and beds occupied; Compare states; About the data
- Risk: hospital reporting was voluntary from May to October 2024, so that stretch has gaps; the data is by week and state, not by hospital
- Added by: app-builder, 2026-11-24

## 2. A big bank failure, beside every failure since 1934

- Package: `us-bank-failures`
- Why now: Regulators closed United Fidelity Bank of Evansville, Indiana on November 27, the biggest US bank failure since 2024, with First Citizens taking its deposits, https://news.google.com/rss/articles/CBMikgFBVV95cUxNX3hCbjBXZThOZm1DZlNJa2MwZ0VDMFJFUXkwbDBNc2RlTmUtY1B5N0t0MlVPM0wySDh6TkxuY2daN0hHOWVyREdvTjhaWmcyRVpYcHdFc29adU1LRFRLS3R2aUEtcjVEdXBISUVDUXFsemdXa1ZpQXFjY3ZtSnhVeHdsR1NpMUN5elVtY21hNEZBUQ?oc=5 (NPR)
- Data: Bank failures and assistance transactions from the FDIC's BankFind Suite API, https://api.fdic.gov/banks/failures (no key), a US federal government work; 4,117 rows, one per failed or assisted bank since April 1934, with failure date, assets, deposits, estimated cost to the Deposit Insurance Fund, resolution type and acquirer
- More data: FDIC institutions (27,838 banks, past and present) and quarterly financials from the same API (about 1.7 million bank-quarters, 161 fields per row), to show a failed bank's assets, deposits and capital in the quarters before it closed
- Needs a key: none
- Lead view: bank failures per year since 1934, sized by assets, with 2026 marked
- Pages: a bank, with its quarterly balance sheet up to its failure; a state; Compare failure waves (1980s savings and loans, 2008 to 2012, 2023 to now); About the data
- Risk: the FDIC pages read here state no data license, so it rests on the data being a federal government work; the failures index was last rebuilt November 24 and does not yet list United Fidelity; the full financials history is large and runs as a job
- Added by: app-builder, 2026-11-30

## 3. King tides and high-tide flooding on US coasts

- Package: `high-tide-flooding`
- Why now: Potentially record-breaking king tides are flooding the California coast this Thanksgiving week, https://news.google.com/rss/articles/CBMimAFBVV95cUxQa2JrSlRQeWVrZVVLcVhSUncxVFFnU2xuMkJ4OS0wRTZtNXZ6aHpWWERwTkNhZ0d3dEJ2MXVmM2t1eldYS3RJRDQ3NUh0dk10YWtpblJldzl0QlZIeXF4c2VNT1lnTGZoZ21KMVRHT0ZIYWNBckJhcTFQQmlVRXkzbkN4Vko2UHhKblVuajUyS01Mb1BWV1F3bQ?oc=5 (The Guardian)
- Data: High-tide flooding annual counts and verified high and low water levels from NOAA CO-OPS, served by its open APIs at https://api.tidesandcurrents.noaa.gov (no key), public domain per https://tidesandcurrents.noaa.gov/disclaimers.html ("in the public domain ... may be used freely by the public"); 303 water-level stations, flood-day counts per station per year (San Francisco back to 1920), and roughly 1,400 high and low tides per station per year
- More data: NOAA's sea level trends per station, from the same service, to set long-run sea level rise beside the count of flood days
- Needs a key: none
- Lead view: days of high-tide flooding per year across US coastal stations, with 2026 marked
- Pages: a station, with its flood days by year and its highest tides; Compare stations; About the data
- Risk: fetching high and low tides for every station is one API request per station per month, so the full history runs as a job; flood thresholds are NOAA's own derived values per station
- Added by: app-builder, 2026-11-24

## 4. Thanksgiving flight delays

- Package: `us-flight-delays`
- Why now: Storms on both coasts and airline system glitches threaten the busiest travel week of the year, https://news.google.com/rss/articles/CBMiogFBVV95cUxNRXpwaW1RekJITW11bzNyd19hUzZ0MGF1RG5PY196VmNZOXBSZEcxeUdYazJYRV9zNFFqTHBxdXMyeXNIa242aFlzcHRWbnY1bzhLYlpTUjdrM1BtZUxNczBEaV9BT0ZKUVNieFN3UlNOcWFLbUdFWEZhUW52MTk1LUM3NS1oUXY5V1o2bWpodXYxRUk4Z05TalpNblo3YlVUX1E?oc=5 (PBS)
- Data: Reporting Carrier On-Time Performance from the Bureau of Transportation Statistics, https://www.transtats.bts.gov/Fields.asp?gnoyr_VQ=FGJ, a US federal government work; one row per domestic flight by the large carriers since 1987, about 600,000 rows a month, as monthly zip files (about 32 MB for August 2026)
- More data: NOAA hourly weather observations at the same airports (public domain), to tell weather delays from carrier delays
- Needs a key: none
- Lead view: share of flights delayed or cancelled each day of Thanksgiving week, this year beside the last ten years
- Pages: an airport, an airline, a route; Compare airports; About the data
- Risk: bts.gov refused this agent computer, so BTS's own reuse statement was not read; the data runs about two months behind, so this Thanksgiving's flights will not be in it until late January; the full history is too large to load whole and must be trimmed to Thanksgiving weeks or recent years
- Added by: app-builder, 2026-11-24
