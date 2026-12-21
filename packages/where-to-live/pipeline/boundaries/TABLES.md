# Boundaries

Not a table: the county map the app draws, as TopoJSON, matching the master county list.

```
cd pipeline/boundaries && npm ci && node build_topo.mjs   # public/vendor/maps/counties-2024-albers.json
node render_check.mjs                                     # data-local/work/boundaries/check.svg, to look at
```

Versions are pinned exactly in `package.json` (d3-geo 3.1.1, d3-geo-projection 4.0.0, shapefile 0.6.6,
topojson-client 3.1.0, topojson-server 3.0.1, topojson-simplify 3.0.3) and, with their dependencies, in
`package-lock.json`. `node_modules/` is ignored.

## counties-2024-albers.json

- File: `public/vendor/maps/counties-2024-albers.json`, 796,009 bytes.
- sha256: `3a0598ad8df63456d1ba1592209be04c87c9a78800fb968f5f04034743cc068f` (built 2026-12-18; two runs gave
  the same bytes).
- Objects:
  - `counties`: 3,144 geometries, `id` = 5-digit fips, `properties.name` = the Census `NAME` (for example
    "Travis", "Capitol" for the Capitol Planning Region), as in us-atlas.
  - `states`: 51 geometries (50 states + DC), merged from the counties by the first two fips digits,
    `id` = 2-digit state fips, `properties.name` = the shapefile's `STATE_NAME`.
  - `nation`: one MultiPolygon merged from the states.
- Projected coordinates, ready to draw with `d3.geoPath()` and no projection in `viewBox="0 0 975 610"`.

Source: U.S. Census Bureau, 2024 Cartographic Boundary File, County and Equivalent, 1:5,000,000
(`cb_2024_us_county_5m`), https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_5m.zip ,
metadata dated 2025-05. Terms, from the file's metadata: free to use with acknowledgement of the U.S. Census
Bureau; meant for display at small scales, not for area calculation or geocoding. Full text and credit line in
`public/vendor/maps/LICENSE-boundaries.txt`. Credit to show: "County boundaries: U.S. Census Bureau, 2024
Cartographic Boundary Files."

### How it is built

The same steps as us-atlas 3.0.1's `counties-albers-10m.json` (its `prepublish` script), on the 2024 file
instead of 2017:

1. Keep the 3,144 shapes whose `GEOID` is in `data-local/tables/counties.parquet`. That drops 91: Puerto Rico
   (72) and the island areas (60, 66, 69, 78).
2. Project each county with `d3.geoAlbersUsa().scale(1300).translate([487.5, 305])` through
   `d3-geo-projection`'s `geoProject`, which puts the lower 48 in a 975 x 610 frame with Alaska and Hawaii as
   insets.
3. `topology(..., 1e5)` (geo2topo `-q 1e5`).
4. Planar `presimplify`, `simplify` at 0.25 square pixels, drop detached rings under 0.25 square pixels
   (toposimplify `-f -p 0.25`), quantize again with the same transform.
5. Merge counties into states by `id.slice(0, 2)`, then states into the nation (topomerge).

One difference: state names come from the county shapefile's `STATE_NAME` field instead of a pass over the
state shapefile.

### Checks (the script's last step, plus a look)

- Every master fips has exactly one county shape, no shape lacks a master fips, every shape is non-empty and
  named: 3,144 of 3,144. The script exits non-zero otherwise.
- 51 states, each named; file under 1.2 MB.
- Extent: every county except 02016 Aleutians West lies inside the 975 x 610 box (x 18.5 to 957.1, y 13.0 to
  605.8). 02016's far western islands project left of the box, to x = -57.6, because d3's geoAlbersUsa places
  them there; us-atlas 3.0.1 has the same 12 island polygons there (checked against its file). A map in
  `viewBox="0 0 975 610"` crops them.
- Same projection as us-atlas: for the 3,133 counties in both files, county centroids differ by at most 0.67
  pixels (51570 Colonial Heights VA), and by under 0.07 pixels for 06075, 48453, 30031, 15001 and 02020.
  Only in us-atlas: the 8 old Connecticut counties and 02261 Valdez-Cordova. Only here: the 9 Connecticut
  planning regions and 02063 Chugach, 02066 Copper River.
- Rendered with `render_check.mjs` and looked at (PNG via `qlmanage`): Alaska and Hawaii insets sit bottom left
  as in us-atlas; Connecticut shows 9 planning regions inside the state line; Chugach and Copper River are
  distinct shapes in Alaska.
