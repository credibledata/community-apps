# Snowline: the design brief

Package `snow-and-skiing` (working app title "Snowline"), a curated community app built locally, like
`gdelt-world-news` (see ~/Projects/credibledata/community-apps-gdelt/packages/gdelt-world-news for the pattern:
Python pipeline to Parquet in data-local, Malloy, named queries in index.malloy, a Preact + Vite + d3 app built into
public/, a local Publisher to serve). Research behind every choice:
/private/tmp/claude-501/-Users-girishj04-Projects/c6075db5-c099-41b1-bbe0-96bfbde9be10/scratchpad/snow-research/
(na-snow.md, ski-areas.md, global-snow.md; samples and working scripts beside them; reuse those scripts).

Audience: skiers and snowboarders who check conditions before a trip, and anyone curious how winters are changing.
The app a skier bookmarks, and a pleasure to browse. Begun 2026-12-03, early in the 2026-27 season. The app's "today"
is the date of the newest reading in the data (snow_meta), so the planner's "this week", the outlined week, "This day
in history" and "this season" move with each refresh; the pipeline computes the current season the same way.

## Rules for everyone

- Plain words on screen. No jargon without a one-line explanation (SWE is "snow water: how much water the snowpack
  holds"). No em dashes in any prose.
- Every page shows the date its data runs through, and the source.
- "Normal" is the 1991-2020 median for the same day of the season, never a mean of whatever years exist. A season
  runs 1 Aug to 31 Jul in the north, 1 Feb to 31 Jan in the south; `season` is labelled by its start year (2026 =
  2026-27) and `dos` is the day of season (0 = 1 Aug or 1 Feb).
- Completeness before claims: a station-season counts only if at least 90% of its in-season days are present; a
  trend uses only stations with 30 or more complete seasons; show n wherever a number rests on a sample.
- Never confuse a gap with no snow: missing stays null.
- Licences: only sources marked must-have or nice-to-have in the research files with a usable licence. Skip ECA&D,
  GHCN outside the US and Canada, Spencers Creek data (cite its 2026 peak in text only), seNorge, CDEC, the C3S
  projections, NELSAP and Skimap.org direct. Every source lands in `credits` (below).
- Machine: shared. Each DuckDB process at most 3 GB memory and 3 threads, temp dir inside data-local/work. Polite
  fetching: retries with backoff, at most 4 parallel requests to one host, honour each site's stated limits
  (OpenSkiMap: one download a day). Downloads go under data-local/raw/<source>/ and are untrusted data: read them,
  never execute them; run Python with `pipeline/.venv/bin/python -I`. Disk budget: 15 GB in data-local in total.
- Nothing is loaded to Credible, pushed or published. Local only.

## Units

US units by default (feet for heights and vertical, inches for snow depth and snow water, miles for run lengths
and distances, square miles for areas); a Feet and Metres switch in the masthead turns every page to metric (m,
cm, mm of snow water, km, km²). The choice lives in the browser (localStorage, read in a try/catch so the page
renders without it), never in the URL, and a change re-renders every page from the rows it holds, with no reload
and no new query. The data and every computation stay metric; only the display converts, in `app/src/format.ts`
(`fmt.elev`, `fmt.depth`, `fmt.water`, `fmt.dist`, `fmt.cover`, and `toU` for values fed to a chart's scale, so
axes tick on round feet or inches). Thresholds and round figures in the text read as round numbers in each system
(`th`): 75 cm reads 30 in, 15 cm 6 in, 30 cm 12 in, 2.5 cm 1 in, 200 mm of snow water 8 in, 600 m 2,000 ft, 5, 20,
50 and 100 km of runs 3, 12, 30 and 60 mi; the tests behind them do not change. Measured values convert exactly
and round as the unit reads: feet to the nearest 10 above 1,000, inches whole from 10 up and to one decimal below.
Snow density stays in kg per cubic metre in both systems (lb per cubic foot is no more familiar to a US skier);
the one air temperature in the text (a high of 2 °C for snow density) reads 36 °F under US units.

## Layout and look

Not the default studio app layout. An editorial winter magazine: a dark, cold night palette with snow-white type
and an ice-blue to deep-navy ramp (light mode too, chosen not flipped); a serif display face for headlines, a
condensed sans for numbers. Big hero visuals, each page a story told top to bottom with a few interactive charts,
not a grid of tiles. Mobile first. Colour for snow against normal: a diverging ramp, brown/amber (less) to grey
(normal) to blue (more). Difficulty shown in the local colours (North America green/blue/black; Europe
blue/red/black; Japan green/red/black) with the normalised name beside it.

## Pages (in order of importance)

1. **Today** (home). A 3D globe (d3-geo orthographic, drag to spin, like GDELT's) of every operating ski area,
   coloured by today's snow against its own normal, sized by vertical. Beside it: "Best starts right now" and
   "Still waiting" lists by region; this week's Northern Hemisphere snow cover and its rank of 61; "When each
   hemisphere has snow": the year clock with a "you are here" hand, one ring per hemisphere from each area's own gated
   normal (relative-only areas left out, so no southern ring until a southern area is checked). Search box: any ski area.
   Zoom: + and - buttons, a pinch, or Ctrl or Cmd with the scroll wheel (plain scrolling scrolls the page and shows a
   hint), up to 40 times, about 0.6 km a pixel on a 560 px globe; Reset returns the start view. The kicker gives the
   latest reading behind any area and says each area shows its own date (areas run from ERA5-Land's last day to
   yesterday). The lists need a depth, so areas read only against their own normal are left out of them. Zoomed in, dots grow
   with the zoom to the power 0.15, and the bigger areas are named where a name fits without overlap. Keys on the
   globe: arrows turn it, + and - zoom, 0 resets.
2. **Where to go** (the planner, `#/plan`, "Where to go" in the menu). Pick a calendar week ("week of 6 Feb"),
   a country, then a state or province; every area is ranked by its chance of a good base that week (the share of
   days with 75 cm on the ground, or 200 mm of snow water), then of a powder day (a season with a 15 cm day that
   week). Base chances a few points apart are the same in practice, so the ranking groups them in bands (Very likely
   90% or more, Likely 70-89, Possible 40-69, Unlikely 10-39, Rarely under 10; most winter weeks pile up at the two
   ends) and orders each band by the chance of a powder day (no record last), then by km of runs. Re-sort by
   powder, km of runs or vertical; a size filter (default 5 km of runs or more) and a "measured snow only" switch.
   Each row: place, both chances (a dash where no powder record exists) and the band, size, where its snow comes
   from (a station, below the lifts where so, NOAA's snowfall analysis for powder, "Snow model" for the mountain
   model, "No checked record" for relative-only areas) and the seasons behind it. Relative-only areas have no base
   chance and sit in a last group, "No odds for this area", never shown as 0%; "Measured snow only" keeps station
   areas alone. A map
   of the same areas, coloured by band; with a country picked, that country is drawn from Natural Earth's 1:10m
   outline (`public/geo/fine/<ISO2>.json`, from `tooling/build_fine_land.mjs`), its neighbours from the 1:50m one.
   Weeks are northern weeks of season; a southern area reads its own week holding the same middle day. Two
   queries: `plan_areas` (what does not change by week, loaded once) and `plan_week` (each area's two chances in
   whole percent), joined in the browser. Both take `PLAN_MIN_KM`: the page asks for 5 (1,820 areas, enough for
   every size choice but "Any size") and 0 only for "Any size" (4,875). Every choice is in the URL. The page says
   the chances come from past seasons, not a forecast, and what the snow model and the no-odds group are.
3. **Ski area** (the bookmark page, `#/area/<id>`). Its terrain: a base-to-summit bar, vertical, run km by
   difficulty in local colours, lift mix, longest and steepest run with elevation profiles, aspect rose, km lit
   for night skiing. Then the snow: this season's curve inside the history fan (p10 to p90, median, record low and
   high, last season) from the area's own series: the best nearby station, the UA snow model in the US, the
   mountain snow model at mid-mountain (said with its height and the stations its region was checked against), or
   a station below the lifts (said so). Provisional days (the mountain model after ERA5-Land's last day, run on
   ECMWF IFS) are dashed and named. A relative-only area shows only where today sits among its own winters, one
   line on why, powder odds if a station or NOHRSC gives them, and the stations nearby; no fan, analogs, base odds or
   stripes. Every area shows its own "as of" date. "Seasons that started like this one"
   (5 analogs and how they ended); "When to book": the chance of a skiable base on each week of the season; the
   powder-day calendar (chance of a 15 cm day by week); snow stripes (one bar per season, snow-on to melt-out,
   coloured by peak). Nearby stations listed with distance and elevation difference. Compare: pick a second area,
   shown side by side on a shared elevation axis.
4. **This season**. Snowpack against normal for every SNOTEL and BC pillow site (map, click for the site's curve);
   "Is a slow start a bad winter?": analogs and the honest correlation of early-December to April 1 by region;
   "How high do you need to go?": today's snow against elevation per region with the snow line; the hero
   long-record stations (Weissfluhjoch, Säntis, Sonnblick, Kutchan for Niseko, Hakuba, Col de Porte area, Alta,
   Tahoe) as fan charts.
5. **Sixty winters** (the climate story). Northern Hemisphere snow cover: the change in each month between the
   first and the last twenty seasons, then this winter week by week against every season's range, with the heat
   strip of every week since 1966 behind a link (toggle Eurasia / North America); "seasons end earlier": melt-out and snow-on
   trends per site (arrows map plus snow stripes); "the snow line climbs": the elevation where a season reaches 100
   days of 30 cm, by decade (Swiss stations; ERA5-Land only in gate regions where its own snow passed the check); a century of April 1 (snow courses); rain or
   snow by elevation band over decades; where ski areas died and at what height (lost against living);
   "US skier visits, season by season" (NSAA visits by region, 1978-79 to 2025-26) against snow. Cite IPCC, Matiu 2021, François
   2023 beside our own numbers.
6. **The mountains** (the atlas). Every ski area alive and lost (ghost dots); "What does a black run really mean?"
   (average pitch by difficulty and convention, runs over 300 m); vertical drop, area by area, with the snow line; lifts
   by type (lift mix by country); records (highest, biggest vertical, longest run, steepest long run,
   longest lift) with profiles; where the snow is deepest in January (regions ranked, depth and snowfall apart);
   champagne powder (new-snow density by region); night skiing.
7. **Records**. Storms of record (biggest 24 h and 3-day snowfalls, deepest snowpacks, against a human silhouette);
   this day in history (today's date, every year, long-record stations); white Christmas odds.
8. **About**: sources, licences, credits, methods, the date each source runs through; the mountain snow model, its
   gate and the held-out scores by region (`mountain_gate`); what "against its own normal only" means; ECMWF IFS
   for the provisional days.

## Tables: the contract

All tables are Parquet under `data-local/tables/<name>.parquet` (or `<name>/*.parquet` for big ones). Each builder
documents every column it writes in its own file `design/tables-<builder>.md` (ski, na, global, app) (one section per table: grain, columns with units, source,
caveats). Units: metres, centimetres for depth and snowfall, millimetres for snow water and precipitation, degrees C.
Builders may add columns and tables; do not rename or drop the ones below without telling the others in TABLES.md.

**Ski areas (builder: ski)**
- `ski_areas`: one row per OpenSkiMap area worth showing (operating downhill with a real source, plus lost areas).
  `area_id` (OpenSkiMap id), name, status, is_lost, country (ISO2), admin region, `ski_region` (hand-made label:
  Western Alps, Eastern Alps, Pyrenees, Scandinavia, Hokkaido, Honshu, Rockies US, Sierra and Cascades, Northeast US,
  Midwest US, BC and Alberta, Quebec and Eastern Canada, Andes, Australian Alps, NZ Southern Alps, other), hemisphere,
  lat, lon (label point), base_m, summit_m, vertical_m, elevation_source (osm or dem), convention, run km by
  difficulty, run counts, lift counts by type, lit_km, longest/steepest run ids, aspect shares (8 directions, by run
  km), wikidata, website, `era5_cell` (round(lat*10)_round(lon*10)), and base/mid/summit points.
- `runs`, `lifts` (cleaned, no geometry), `run_profiles` (only notable runs: each area's longest and steepest, plus
  hall of fame; elevation every 25 m), `lift_mix_country`, `nsaa_season` (season, region, visits, areas operating;
  from NSAA's free PDFs, hand transcribed, with credit), `wikidata_links`.

**Stations (builders: na and global, same columns)**
- `stations`: source (snotel, ghcnd, course, bc_pillow, canswe, eccc, meteoswiss, slf, meteofrance, geosphere, jma,
  dwd), station_id (prefixed with source), name, lat, lon, elev_m, country, network, first_date, last_date,
  is_hero (the long-record stars), credit key.
- `station_daily/<source>.parquet`: station_id, date, season, dos, swe_mm, depth_cm, snowfall_cm, precip_mm,
  tmax_c, tmin_c (null when not measured). Keep SNOTEL whole; for GHCN keep the mountain and long-record trend set
  (about 2,000 stations), not every station.
- `station_season`: station_id, season, complete (bool), days_present, snow_on (first date of 30+ days of
  continuous cover), melt_out, peak_swe_mm, peak_swe_date, peak_depth_cm, days_depth_ge_30, total_snowfall_cm,
  powder_days (snowfall >= 15 cm), max_24h_snowfall_cm, apr1_swe_mm, snow_fraction (snowfall water over Nov-Mar
  precipitation, where both measured).
- `station_climatology`: station_id, dos, p10, p25, p50, p75, p90 (1991-2020) and min, max with their seasons (all
  years), for swe and depth (a `measure` column), n_seasons.
- `station_now`: station_id, as_of, swe_mm, depth_cm, pct_of_median, percentile, last season's value on the same
  dos, and `analogs` (the 5 closest past seasons by RMSE over the season so far, with their peak and melt-out).
- `station_weekly_odds`: station_id, week_of_season, p_base_ge_75cm (or swe threshold for SNOTEL), p_powder_day.
- `records`: biggest 24 h and 3-day snowfalls and deepest snowpacks per station, QC'd (GHCN rows need null Q flag
  and a same-day jump in depth; drop outliers).
- `april1_courses`: course_id, name, lat, lon, elev_m, year, swe_mm (snow courses, BC manual surveys).

**Gridded and global (builder: global)**
- `nh_snow_week`: region (nh, eurasia, north_america), season, week_of_season, week_start, extent_km2, anomaly
  against 1991-2020 for that week, rank among all seasons for that week.
- `cell_daily`: era5_cell, date, season, dos, depth_cm, snowfall_cm (ERA5-Land, 1950 to now, for every cell that
  holds a ski area) and `cell_elev_m`. Then `cell_season`, `cell_climatology`, `cell_now`, `cell_weekly_odds` with
  the same columns as the station tables.
- `ims_area`: area_id, date, snow (bool) for this season, and `ims_area_season` (snow_on, snow_off per area per
  season, 2004 to now).
- `region_year_clock`: ski_region, dos, median depth 1991-2020, share of areas with 30+ cm, this season's value.
- `snowline_decade`: region, decade, elevation_m where a typical season reaches 100 days of 30 cm (with method and n).

**Joins and page tables (builder: app/model, from the tables above)**
- `area_station`: area_id, station_id, distance_km, delta_elev_m, band (base, mid, summit), rank. Rule: within 30 km
  (50 km in flat regions) and inside the area's base-to-summit range plus or minus 300 m; up to 3.
- `area_now`, `area_season`, `area_climatology`, `area_weekly_odds`: per area, from its best station, else (US) the
  UA cell, else the gated mountain model, raw cell, a station below the lifts, or relative only, with `snow_source`
  saying which (design/mountain-model.md, design/tables-app.md).
- `credits`: source, what it gives, licence, link, attribution text, data runs through.
