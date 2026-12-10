# The mountain snow model (round F, F1)

Why: 3,205 of 4,875 operating ski areas have no station and no US snow-water cell, so their snow came from the
ERA5-Land 0.1 degree cell. The cell's ground sits far below the lifts (Niseko United: cell 334 m, lifts 257 to
1,183 m), so depths, base chances, season length and "today against normal" read low. The model moves the cell's
weather up to the area's mid height and builds the snowpack there. It ships for an area only where it beats the raw
cell on stations it was not tuned on (the gate, below); elsewhere the area shows only "against its own normal".

Code: `pipeline/mountain/` (fetch.py, httpom.py, snowmodel.py, targets.py, tune.py, gate.py, build.py). Output:
`data-local/work/mountain/` (nothing in data-local/tables until the app integration step).

## Inputs

All from Open-Meteo's public AWS bucket (s3://openmeteo/data, keyless, CC BY 4.0; same credit as `era5_land` and
`era5` in tables-global.md), hourly, read by HTTP range requests for only the cells needed (at most 4 at a time):

| Input | Bucket path | Grid | Daily value |
|---|---|---|---|
| Air temperature at 2 m | copernicus_era5_land/temperature_2m | 0.1 deg | mean, min, max of the UTC day, and the mean weighted by the hour's precipitation |
| Cell height | copernicus_era5_land/static/HSURF.om | 0.1 deg | (cells.cell_elev_m) |
| Precipitation | copernicus_era5/precipitation | 0.25 deg | sum of the UTC day, at the ERA5 cell nearest the ERA5-Land cell |

Record: 1 Jan 1990 (a spin-up year before the 1991-2020 normal) to the last day both variables have. Files:
`data-local/work/mountain/met/t/*.parquet` (era5_cell, date, tmean_c, tmin_c, tmax_c, tpw_c) and `met/p/*.parquet`
(sf_cell, date, precip_mm), one per bucket file; `fetch.py` is resumable and rereads the last 3 chunk files.

## The model (daily, at a target height z; dz = z minus the cell height)

1. Temperature: each daily temperature minus LAPSE x dz.
2. Precipitation: P x PMULT x clip(1 + PGRAD x dz in km, 0.5, PCAP). It grows with height, up to a cap.
3. Rain or snow: the snow share falls in a straight line from 1 at TSNOW - 1 C to 0 at TSNOW + 1 C, read on the
   temperature while it precipitated (the daily mean when the reanalysis had no wet hour).
4. Melt: DDF x degree-days above 0 C. Degree-days come from the day's min and max as a straight-line daily cycle
   (Tmax squared over twice the range when the day crosses 0 C). DDF follows the sun: DDF_MAX at the summer solstice,
   DDF_MAX x DDF_WINTER_SHARE at the winter one, a sine between (the hemisphere's own).
5. Snow water: SWE plus snow minus melt, never below 0, capped at 5,000 mm.
6. Depth: fresh snow arrives at 68 to 200 kg/m3 by temperature (Hedstrom and Pomeroy 1998); the whole pack settles
   toward RHO_MAX (dry days) or 450 kg/m3 (melt days) at the rate SETTLE a day. Depth in cm = 100 x SWE in mm /
   density. Most stations measure depth, so the depth is what is tuned and shown; pillows are compared in snow water.

Fixed: the 2 C width of the rain-snow ramp, the wet density 450, DDF_WINTER_SHARE 0.4, the SWE cap.

## Tuning and scoring (`tune.py`, `gate.py`)

Check stations: every station any operating area links to in `area_station` (any tier) with a measured depth or snow
water series, 10 or more complete 1991-2020 seasons and a known height; SNOWGRID points are left out (a model):
1,108 stations (818 depth, 290 snow water). The model runs at the station's own height, from the ski-area cell
nearest the station among the cells of the areas it serves, so the test asks what an area's own cell says at that
height. Pillows are compared in snow water, depth stations in depth. The raw cell is ERA5-Land depth as the app reads
it today (the bucket has no ERA5-Land snow water, so its peak is scored on depth stations only).

Two-fold cross-validation: the stations are split in half, alternating within each gate region; tune on one half,
score the other, then the reverse, so every station is scored by parameters that never saw it. The app's parameters
are then tuned on all stations. Tuner: scipy Powell, 300 evaluations a fold. Loss per station, weighted
1/sqrt(stations in its region): weekly base-chance error + 0.25 x |ln((model peak + 10)/(station peak + 10))| +
|base-day error| / 120.

Scores, on the same days and complete seasons for station, model and raw cell (the app's definitions):
- peak: the median season peak (cm of depth);
- base days: the median, over complete 1991-2020 seasons, of days with 30 cm of depth (100 mm of snow water);
- p_base: the mean absolute error of the weekly chance of a day with a 75 cm base (200 mm), weeks 13-43;
- rank: Spearman correlation, over past dates (weekly, 1 Dec to 27 Apr), of the date's percentile against its own
  1991-2020 normal ("today against normal").

Tuned parameters (all stations; the two folds in data-local/work/mountain/params.json): lapse 4.78 C/km, precipitation
+52% a km capped at x1.22, precipitation multiplier 1.59, snow below -1.4 C and rain above +0.6 C (TSNOW -0.44),
DDF 3.96 mm/C/day at the summer solstice (1.58 at the winter one), dry density 450 kg/m3 (at the bound), settling
0.23 a day. The cap is poorly pinned (2.99 in one fold, 1.10 in the other): few stations sit far above their cell.

Held-out, all 1,108 stations (model / raw cell): median peak error 10 / 13 cm, base days 15 / 24.5 days, p_base
8.3 / 17.6 points, rank 0.73 / 0.73. Full tables by region, climate class and network: data-local/work/mountain/
score_report.md.

Gate regions: `ski_region`, with "other" split by continent (Japan's few "other" areas take Honshu's verdict).
Climate class: Koppen's C/D line at the target height (coldest month's 1991-2020 mean above -3 C, from the cell at
6.5 C/km) is "maritime", else "continental" (reported; the v2 gate does not use it).

## The gate (`gate_apply.py`, rule in `pipeline/mountain/gate_rule.json`, rerun on its own in about a second)

Version 3 (Girish, 2026-12-06). In order:
1. A source (the mountain model or the raw ERA5-Land cell) passes in a gate region when its |median peak bias| is 35 cm
   or less and its p_base error 15 points or less, on the region's held-out stations.
2. A region with 3 or more held-out check stations takes the passing source with the lower p_base error, unless its
   rank (the Spearman of today against normal) is more than 0.05 below the other passing source's; then it takes the
   other. This is the score report's own "beats" tolerance on rank.
3. The verdict reaches an area only where 3 or more of the region's held-out stations lie within 200 km of it.
4. Otherwise (no verdict, or too few check stations near the area), an area with a tier 4 station with a 1991-2020
   normal (below the base, or under 100 m above it) uses that station, marked "measured below the lifts"; else it is
   relative only.
An area whose model never melts out (snow on the first day of most 1991-2020 seasons) cannot take the model. The rule
and the headline scores are written onto every row of `gate_regions.parquet` (the app's `mountain_gate`), and each
area's count of nearby check stations onto `area_gate.check_stations` and `area_driver.check_stations`, so the app
reads them from data.

Why v3: under v2 a region's verdict reached every area in it. "Other Europe" had 36 held-out stations, all in France
(Jura, Massif Central, 805 to 1,405 m) and Switzerland (the Plateau), and they certified the model at 1,257 areas in
about 30 countries (Czechia 281, Poland 221, Germany 199, Slovakia 129, Romania 71); 112 of them ran the model above
the highest check station. And Quebec took the model although it ranks today against normal worse (0.65 against 0.74).

Result on the 2026-12-06 scores: mountain_model 311 (Eastern Alps 127, other Europe 95: southern Germany 71, France
14, Switzerland 9, Italy 1; BC and Alberta 33, Western Alps 27, Pyrenees 25, other North America 4), era5_checked 101
(Quebec and Eastern Canada), station_below_lifts 111 (Honshu 59, Hokkaido 38, Quebec 7, BC 4, other North America 3),
relative_only 2,682 (other Europe 1,162, other Asia 542, Scandinavia 440, Honshu 296, Hokkaido 78, Andes 57, Quebec 27,
NZ 22, BC 17, other North America 13, Australia 11, the rest 17). Most of central and eastern Europe is relative only
until stations there join the check.

Version 2 (2026-12-04, no rank test, no distance test) and version 1 (the model where it beat the raw cell on peak,
base days and p_base with rank within 0.05, unchecked regions on the global and climate-class verdicts; it let Perisher
through with a 25 cm median peak) are kept in the file for the record.

Paths (`area_gate.snow_path`): `mountain_model`, `era5_checked` (the raw cell, checked: Quebec and Eastern Canada),
`station_below_lifts` (snow_source stays `station`, below_lifts true), `relative_only`.

## What the app tables become (candidates in data-local/work/mountain/candidate/)

The gate runs the app's own `pipeline/app/snow_pages.sql` on a copy-on-write clone of the tables with the gated drivers,
so the raw-cell and below-the-lifts paths come out exactly as the app builds them; the model and relative-only rows are
laid over the top.
- `area_driver`: snow_source `mountain_model` (station_id `mtn:<area_id>`, station_elev_m = the model height, the
  area's mid), `era5_checked`, `station` (with below_lifts for the fallback) or `relative_only` (still the raw cell,
  `era5:<cell>`); new columns model_height_m, cell_elev_m, climate_class, gate_region, gate_basis (region,
  region_failed, unchecked), checked_note ("measured below the lifts", "no station nearby to check it"). The value
  `era5` no longer appears.
- `area_now`: every area keeps its own `as_of` (the day its value is from) and gains `provisional` (true when that day
  came from the ECMWF IFS gap fill, below). Model areas from the model's own series and normal; relative-only areas keep
  percentile, pct_of_median and n_seasons from the raw cell, with value, depth, median and last season set to null.
- `area_climatology`, `area_season`: model areas from the model; relative-only areas have no rows.
- `area_curve`: model areas from the model, with a `provisional` column for gap-filled days; relative-only areas have
  no rows.
- `area_analogs`: model areas from the model; relative-only areas keep season and rank only.
- `area_weekly_odds`: p_base from the model; null for relative-only areas; powder columns unchanged.

## The gap fill (`gapfill.py`, check in `gapcheck.py`)

ERA5-Land arrives about 6 days late. From the day after its last day to yesterday (UTC), the model runs on ECMWF IFS
(Open-Meteo bucket `ecmwf_ifs`, CC BY 4.0, hourly, O1280 reduced Gaussian grid of about 9 km, history since 2017):
temperature_2m and precipitation at the grid point nearest each model cell (the O1280 rows are rebuilt from the Gauss
latitudes; IFS and ERA5-Land cell heights correlate 0.98, median difference 0 m), temperatures moved from the IFS
height to the cell height with the tuned lapse. Only whole UTC days up to yesterday are kept, so forecast hours are never
used. Those days are provisional (`area_now.provisional`, `area_curve.provisional`); the next refresh reruns the model
from 1990 on ERA5 for every day ERA5 then covers, so a provisional day is replaced as soon as ERA5-Land has it.
`data-local/work/mountain/met_status.json` holds the ERA5 and gap-fill end dates.

Check on a past overlap (1 Oct 2025 to 28 Nov 2026, 1,213 cells of the mountain-model areas), in
`data-local/work/mountain/gap_check.md`: IFS against ERA5-Land daily mean temperature, median bias -0.32 C, mean
absolute difference 0.81 C, correlation 0.995; precipitation ratio IFS/ERA5 1.04 (cells' 10th-90th percentile 0.87 to
1.25), daily correlation 0.87. Snow: from the same ERA5-driven snowpack, 6 days on IFS against 6 days on ERA5 (60 start
days, 23,407 area-days with snow): median difference +0.1 cm, median absolute 1.6 cm, 90th percentile 6.4 cm, 86%
within 5 cm; the 75 cm base flips on 0.9% of area-days.

## The daily refresh (`tooling/refresh.sh`)

One command brings every source up to date incrementally, rebuilds the derived and app tables (and the mountain model
with its gap fill and gate) into a copy-on-write staging copy of the tables (`data-local/work/refresh/tables`, through
`SNOWLINE_TABLES` and `SNOWLINE_WORK_APP`, which the builders' common.py files and pipeline/app/build.sh honour), then
writes data-local/tables file by file and restages. The gate runs by default: right after the mountain step the gated
area_* tables and mountain_gate are laid over the staging copy and the app tables that read them are rebuilt; the write
refuses while any area_* table holds `era5` or mountain_gate is older than area_driver. `--no-write` stops before the
write; `--no-mountain` leaves the gate out and never writes. Step 0 rebuilds the plain drivers in the staging copy,
because the model and its gap fill find their areas as `era5` rows. Timings per step:
`data-local/work/refresh/timings.tsv`.

Measured 2026-12-04 (`--no-write`): 14 min in all. Fetches side by side 11 min, of which SNOWGRID is 11 min (GeoSphere
allows one request every 16 s; with SNOWLINE_SINCE it fetches only the last 21 days, it took 44 min refetching from
1961) and every other source 4 min or less (Open-Meteo: ERA5, ERA5-Land weather and the IFS gap fill, 3.4 min; SNOTEL
with `--since`, 3.9 min); derives one at a time 3 min (the mountain model, derive and gate 38 s). After the run: SNOTEL
and BC pillows, GeoSphere stations 4 Dec; ECCC, JMA, MeteoSwiss, SNOWGRID, IMS, UA SWE, NOHRSC 3 Dec; Meteo-France 2 Dec;
GHCN and SLF 30 Nov (their own publication lag); ERA5-Land 28 Nov; mountain-model areas 3 Dec (provisional from 29 Nov).
Relative-only areas stay on ERA5-Land's last day (the gap fill drives the model, not the raw cell).

## Known limits

- The model cannot fix its inputs. ERA5 (0.25 degree) precipitation is far too low on narrow, snowy ranges: the
  Perisher cell gets about 60 mm a month in winter and is about 2 C warmer than the valley in July, so the model
  gives Perisher a 25 cm median peak. Japan's sea-effect snow is about half (Kutchan: modelled peak 79 cm against
  179 measured), so Hokkaido and Honshu fail their gate.
- Areas with no check station within 200 km are relative only under gate v3 (Australia, New Zealand, the Andes,
  Scandinavia, other Asia, most of central and eastern Europe): the model may well be right there, but nothing shows it.
- The precipitation cap is poorly pinned by the stations (2.99 and 1.10 in the two folds); it matters only for areas
  whose mid height is far above their cell.
- The gate's numbers come from tune.py's held-out scores; rerun tune.py (about 10 minutes) after a change to the model
  or the station set, then gate_apply.py.
