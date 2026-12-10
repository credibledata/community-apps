# Ski area tables (builder: ski)

Rebuild everything: `pipeline/ski/run.sh`. It downloads at most once a day per file (OpenSkiMap, Wikidata), reuses
cached DEM tiles, and rebuilds every table in about 15 seconds once the downloads are there. All tables are in
`data-local/tables/`. OpenSkiMap data as of 2026-12-03 (OSM snapshot 2026-12-03 01:00 UTC, OpenSkiData format
16.0.0).

| Table | Rows | Grain |
|---|---|---|
| ski_areas | 5,926 | one ski area (4,878 operating, 1,048 lost) |
| runs | 112,367 | one downhill or terrain park run |
| lifts | 33,425 | one lift (all statuses) |
| run_profiles | ~343,000 | one point every ~25 m along a notable run (about 8,000 runs) |
| difficulty_colors | 21 | convention and difficulty |
| pitch_by_difficulty | 17 | convention and difficulty |
| pitch_hist | 315 | convention, difficulty and 2.5 percent pitch bin |
| lift_mix_country | 256 | country and lift group |
| wikidata_links | 1,021 | one ski area with a Wikidata item |
| nsaa_season | 350 | US season and NSAA region |

Scripts, in run order: `fetch_openskimap.sh`, `areas_base.py`, `geometry.py`, `runs_lifts.py`, `dem.py`,
`wikidata.py`, `nsaa.py`, `assemble.py`. Region rules are in `regions.py`.

## Caveats that apply to everything here

- **Mega areas.** OpenSkiMap maps some lift-linked groups as one area that also contains the single resorts:
  Dolomiti Superski holds 39 other areas, Ski amade 23, Les Portes du Soleil 8, Les Trois Vallees 6, Paradiski 2.
  A run or lift that belongs to several areas counts in each. So Les Trois Vallees (2,611 m vertical) and Meribel
  (2,310 m) both appear in a vertical ranking. Use `n_member_areas > 0` to spot a group and `part_of_area_id` to spot
  a member; for rankings, either drop members or label groups "lift-linked area". Some single resorts are also split
  into several areas (Chamonix into six).
- **Mapped, not measured.** Run lengths, difficulties and lifts are what OpenStreetMap volunteers have drawn. Well
  mapped in the Alps, North America and Japan; thin in China, Russia and South America. 609 operating areas have no
  downhill runs mapped at all (mostly Skimap.org points).
- **Difficulty** is OpenSkiMap's normalised scale (novice, easy, intermediate, advanced, expert, freeride, extreme).
  The colour a skier sees depends on the convention: an `easy` run is green in North America and Japan, blue in
  Europe. Always show both (see `difficulty_colors`).
- **Lost areas** come almost entirely from Skimap.org via OpenSkiMap (1,012 of 1,048 have no other source), most as a bare point. Their
  elevations are DEM estimates (below). Many closed for business reasons, not snow.

## ski_areas

Grain: one row per ski area worth showing. Kept: operating areas with downhill skiing, plus lost areas (abandoned or
disused, not nordic only), each with a name and at least one real source (an OpenStreetMap object or a Skimap.org
record). Dropped: OpenSkiMap's generated clusters (no name and no source; mostly nordic trail networks), nordic-only
areas, and proposed or never-opened areas. Run and lift statistics count only operating downhill runs and operating
lifts.

| Column | Unit | Meaning |
|---|---|---|
| area_id | | OpenSkiMap id. Stable while the source OSM object is unchanged. |
| name | | As in OpenSkiMap; can hold several languages, comma separated. |
| status | | operating, abandoned or disused. |
| is_lost | | true for abandoned or disused. |
| country | ISO2 | First country in OpenSkiMap's places, unless under a quarter of the area's runs lie there; then the country with most runs. |
| country_name, admin_region, admin_code, locality | | English names and ISO 3166-2 code of that place. |
| countries_all | | Every country the area touches, comma separated. |
| ski_region | | Hand-made label, rules below. |
| hemisphere | | north or south, by lat. |
| lat, lon | degrees | Label point: OpenSkiMap's viewport centre (for a Skimap.org point, the point). |
| base_m, summit_m | m | Lowest and highest point of the operating downhill runs and lifts (elevation_source osm), else the lowest and highest DEM pixel within 500 m of the label point (dem). |
| vertical_m | m | summit_m minus base_m. |
| elevation_source | | osm (4,713 areas) or dem (1,213: 796 lost, 417 operating). |
| dem_point_m | m | DEM height at the label point, only for areas sent to the DEM (lost, unmapped, plus a check sample of 300). |
| convention | | Run difficulty convention: europe, north_america or japan. |
| run_km, n_runs | km, count | Operating downhill runs, inclined length. |
| km_novice ... km_extreme, km_unknown | km | Run length by difficulty (unknown = no difficulty tagged). |
| n_novice ... n_extreme, n_unknown | count | Runs by difficulty. |
| n_park | count | Terrain park runs (`snow_park`). |
| lit_km, n_lit | km, count | Downhill runs tagged lit (night skiing). 980 operating areas have some. |
| n_snowmaking | count | Runs tagged with snowmaking. Barely mapped; do not compare areas on it. |
| longest_run_id, longest_run_m | id, m | Longest run with a real descent (`runs.real_descent`), inclined length. Joins to runs and run_profiles. |
| steepest_run_id, steepest_run_pitch_pct | id, percent | Highest average pitch among runs of 300 m or more whose own descent backs up the pitch (`pitch_ok`). |
| biggest_descent_run_id, biggest_descent_m | id, m | Run with the most descent. |
| aspect_n ... aspect_nw | share 0 to 1 | Share of run length facing each of 8 compass directions (the direction you ski down). Sums to 1. |
| aspect_km | km | Run length the aspect shares rest on (flat pieces and polygon runs have no aspect). |
| n_lifts, lift_km | count, km | Operating lifts. |
| lifts_chair, lifts_gondola, lifts_cable_car, lifts_surface, lifts_carpet, lifts_train, lifts_other | count | Lift mix. gondola includes mixed chair-gondola lifts; surface = T-bar, J-bar, platter, drag, rope tow; train = funicular and railway. |
| longest_lift_id, longest_lift_m | id, m | |
| capacity_per_hour_tagged, lifts_with_capacity | people per hour, count | Sum over the lifts that have capacity tagged (about a quarter). Not a total. |
| n_member_areas | count | Other kept areas this one contains (80 percent or more of their runs). Above 0 means a lift-linked group. |
| part_of_area_id | | The largest group area that contains this one, if any. |
| wikidata, website | | From OpenSkiMap. |
| era5_cell | | `round(lat*10)_round(lon*10)` on the label point, rounding half away from zero (DuckDB `round`). Example: Whistler `501_-1229`. |
| base_lon, base_lat | degrees | Lowest run or lift point (osm), else the lowest DEM pixel within 500 m (dem). |
| mid_lon, mid_lat, mid_m | degrees, m | mid_m is (base_m + summit_m) / 2. The point is the run vertex or lift end whose height is closest to mid_m (osm), else the label point (dem). |
| summit_lon, summit_lat | degrees | Highest run or lift point (osm), else the highest DEM pixel within 500 m (dem). |
| geometry_type | | Point or Polygon in OpenSkiMap. |
| source_osm, source_skimap, skimap_only | | Source ids. skimap_only rows exist only because of Skimap.org (see licence note). |
| openskimap_url | | Link to the area on openskimap.org. |
| osm_data_as_of | date | OSM snapshot date of the OpenSkiMap build. |

**ski_region rules** (`pipeline/ski/regions.py`): first, a hand-drawn outline of the Alps (the edge of the Po plain,
the Swiss plateau and the Bavarian and Austrian foreland; Jura, Vosges, Black Forest and Apennines stay out), split
into Western and Eastern Alps at 9.4 E (roughly the Lake Constance, Splugen, Lake Como line, so Laax and Madesimo
are Western). Then the Pyrenees by box (42.0 to 43.35 N, 2.2 W to 3.3 E, in Spain, France or Andorra). Then by
country and state or province: Scandinavia (NO, SE, FI); Hokkaido (JP-01); Honshu (JP-02 to JP-35; Shikoku and
Kyushu are other); Rockies US (CO, UT, WY, MT, ID, NM, AZ, and Nevada east of 119.4 W); Sierra and Cascades (CA,
OR, WA, and the Tahoe side of Nevada); Northeast US (New England, NY, PA, NJ); Midwest US; BC and Alberta; Quebec
and Eastern Canada (QC, ON and the Atlantic provinces); Andes (South American Andean countries); Australian Alps
(Australia except Tasmania); NZ Southern Alps (South Island only; Ruapehu on the North Island is other). The
Southeast US, Alaska, the Prairies, the rest of Europe (Carpathians, Tatras, German uplands, Balkans), China, Korea,
Russia and so on are `other` (2,130 rows).

**DEM fill.** Tilezen Terrarium tiles at zoom 12 (about 25 to 35 m pixels). A check on 300 operating areas with
mapped elevations: the DEM summit within 500 m sits a median 3 m from the mapped summit, but the DEM vertical
overstates small areas (median 157 m against 118 m mapped for areas under 300 m), because the 500 m circle catches
terrain the area never used. Treat DEM vertical as rough; summit is good.

## runs

Grain: one OpenSkiMap run whose uses include downhill or snow_park (nordic, sled, hike, skitour-only are left out).
No geometry.

| Column | Unit | Meaning |
|---|---|---|
| run_id | | OpenSkiMap id. |
| name, ref | | Name and piste number. |
| area_ids, area_id | | All ski areas the run belongs to; area_id is the first. Null for runs in no area. |
| area_names | | Comma separated. |
| country, admin_region | | ISO2 and region name. |
| difficulty, convention | | Normalised difficulty and the local convention. |
| local_colour, local_name | | What a skier there sees (from `difficulty_colors`). |
| osm_colour | | OpenSkiMap's own display colour. |
| uses | | List: downhill, snow_park, connection, skitour and so on. |
| is_downhill, is_park | | |
| lit, gladed, patrolled, oneway | | Tag is yes (false covers both no and untagged). |
| grooming | | classic, mogul, backcountry and so on. |
| status | | operating, abandoned, disused and so on. |
| snowmaking | | Tag, mostly null. |
| geom_type | | LineString or Polygon (polygons have no length or pitch). |
| length_m | m | Inclined length. |
| horizontal_m | m | Horizontal length from the 3D line. |
| descent_m, ascent_m | m | Total down and up along the run. |
| avg_pitch_pct, max_pitch_pct, avg_pitch_deg | percent, degrees | Average and steepest pitch (rise over run, 100 percent = 45 degrees). max pitch comes from a 30 m DEM and spikes on short runs; use it only on runs over 300 m. |
| real_descent | | A run you ski down: downhill, not a connection, no "uphill" in the name, descent of 50 m or more and more down than up. Used for longest-run picks and the longest and descent hall of fame. |
| pitch_ok | | descent_m is at least half what avg pitch implies over the length. False on 4,132 runs (DEM spikes, traverses). |
| bottom_m, top_m | m | Lowest and highest point. |
| top_lon, top_lat, bottom_lon, bottom_lat | degrees | Highest and lowest vertex. |
| lat, lon | degrees | OpenSkiMap label point. |
| aspect_n_m ... aspect_nw_m | m | Run length facing each direction. Each run is cut into ~100 m pieces; a piece's aspect is the compass direction of its descent; pieces dropping under 2 m are flat. |
| aspect | | Dominant direction. |
| wikidata | | |
| profile_reason | | Why the run has a profile: area longest, area steepest, area biggest descent, hall of fame longest, hall of fame descent, hall of fame steepest long run (top 50 each, runs of 500 m or more with pitch_ok). Null if none. |

## lifts

Grain: one OpenSkiMap lift, any status. No geometry.

Columns: lift_id, name, ref, lift_type (chair_lift, gondola, t-bar ...), lift_group (as in ski_areas), status,
area_ids, area_id, area_names, country, admin_region, length_m (inclined, m), vertical_m (m), capacity_per_hour
(about a quarter tagged), occupancy (seats per carrier), detachable, bubble, heating, duration_sec, speed_m_per_s,
pitch_pct, bottom_lon, bottom_lat, bottom_m, top_lon, top_lat, top_m (bottom and top station from the 3D line),
lat, lon (label point). Note: 2,556 funiculars and many cable cars are city or tourist lines outside any ski area;
filter on area_id for ski lifts.

## run_profiles

Grain: one point along a notable run (`runs.profile_reason` not null), from OpenSkiMap's elevation profile.
Columns: run_id, seq (0 at the top), distance_m (along the run from the top, every ~25 m), elev_m. Always ordered
top to bottom.

## difficulty_colors

convention, difficulty, local_colour, local_name. Hand-made, checked against the most common colour OpenSkiMap gives
each pair. North America: green circle, blue square, black diamond, double black diamond. Europe: green, blue, red,
black. Japan: green, red, black.

## pitch_by_difficulty and pitch_hist

For "what does a black run really mean?". Runs of 300 m or more, operating, downhill, in an operating kept area,
with a difficulty and pitch_ok. `pitch_by_difficulty`: convention, difficulty, local_colour, local_name, n_runs,
p10_pct, p25_pct, median_pct, p75_pct, p90_pct, mean_pct, median_deg, difficulty_rank (1 = novice). `pitch_hist`:
convention, difficulty, bin_lo_pct (2.5 percent bins), n_runs, share (of that convention and difficulty). Headline:
a European black has a median pitch of 31 percent, a North American black 30, a Japanese black 32; a North American
double black 38. Show n: Japan has no expert runs over 300 m, North America only 23 freeride and 11 extreme.

## lift_mix_country

Grain: country (of the area) and lift_group. Operating lifts in operating kept areas, each lift counted once.
Columns: country, lift_group, n_lifts, lift_km, share_of_lifts, country_lifts. Japan is 88 percent chairs, Norway
77 percent surface lifts.

## wikidata_links

Grain: one ski area that has a Wikidata ski resort item. Matched by OpenSkiMap's own wikidataID first (425), then by
Skimap.org id, Wikidata P6400 (596). Columns: area_id, wikidata, label, matched_by, wikipedia_en, website, image
(Wikimedia Commons file page), inception_year, opening_year (both sparse: 64 and 78 rows), wikidata_url. Links
only; Wikidata has too few numbers for ski resorts to use. Images each carry their own Commons licence: show the
author and licence if one is ever displayed.

## nsaa_season

Grain: US season and NSAA region, 1978-79 to 2025-26. Transcribed from NSAA's free PDFs into
`pipeline/ski/nsaa/*.csv` and checked (the five regions add up to the national total in every season, within
rounding; Pacific South plus Pacific North equal Pacific West). Columns: season (start year), season_label
(2025-26), region (Northeast, Southeast, Midwest, Rocky Mountain, Pacific West, Pacific South, Pacific North,
United States), region_level (region, part of Pacific West, national: sum only the `region` rows), visits_m
(millions), visits, national_rank (of 48 seasons, national rows), areas_operating (US ski areas open that season,
national rows, 1993-94 on), source. Pacific South and North exist only from 1995-96. NSAA regions are not our
ski_region labels.

Headline: 2025-26 had 53.1 million visits, rank 30 of 48, down from 61.6 million; 487 areas operated, down from 494;
12 of the 15 that did not open cited inadequate snow.

## Credits

- **OpenSkiMap / OpenSkiData**, Open Database License 1.0 (https://opendatacommons.org/licenses/odbl/). Attribution,
  verbatim as OpenSkiData asks:
  > Data from OpenSkiData / OpenSkiMap.org, © OpenStreetMap contributors (ODbL), Skimap.org, Who's On First, © Mapterhorn

  with links to https://www.openstreetmap.org/copyright, https://openskimap.org, https://skimap.org,
  https://whosonfirst.org/docs/licenses/ and https://mapterhorn.com/attribution. Our Parquet tables derived from it
  are a derivative database and, if published, must also be offered under ODbL.
- **Tilezen Terrarium elevation tiles** (AWS Open Data, https://registry.opendata.aws/terrain-tiles/): DEM fill for
  lost and unmapped areas. Credit the underlying sources as listed at
  https://github.com/tilezen/joerd/blob/master/docs/attribution.md (USGS 3DEP, SRTM and GMTED2010; ETOPO1; EU-DEM;
  national models for Austria, Australia, Canada, Mexico, New Zealand, Norway and the UK).
- **Wikidata**, CC0 (https://www.wikidata.org/wiki/Wikidata:Licensing): wikidata_links.
- **NSAA**: "Source: NSAA, 2025/26 Kottke End of Season & Guest Experience Report", link
  https://www.nsaa.org/NSAA/About/Media/Industry_Stats.aspx. No licence is stated; we use the season totals as facts
  with credit and never republish the PDFs (they stay in data-local/raw/nsaa).

## Licence doubts

- Skimap.org: 1,012 of the 1,048 lost areas and many point-only operating areas exist only because of Skimap.org
  records. OpenSkiData publishes them under ODbL and credits Skimap.org, but Skimap.org's own terms say no copying
  without permission. Not confirmed end to end; ask OpenSkiMap's maintainer if the lost-areas story goes public.
- Terrarium's attribution list includes a New Zealand source marked "All rights reserved". We use only derived
  heights for a handful of NZ areas.
- NSAA states no licence. Headline season totals with credit is the usual practice.

## What is not here

- Pass affiliations (Epic, Ikon and so on): no open list; not built.
- Glaciers, snowmaking inventories, opening dates: no usable open source.
- `spots.csv` (lift stations, halfpipes) is downloaded but not used yet.
