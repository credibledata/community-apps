// County boundaries for the map, matching the master county list (2024 counties: CT planning regions, AK 2019 split).
//
//   cd pipeline/boundaries && npm ci && node build_topo.mjs
//
// Same recipe as us-atlas 3.0.1's counties-albers-10m.json (its `prepublish` script), on the Census 2024
// cartographic boundary file instead of 2017:
//   geoAlbersUsa().scale(1300).translate([487.5, 305])   -> fits the 975 x 610 box, AK and HI as insets
//   geo2topo -q 1e5                                      -> topology(..., 1e5)
//   toposimplify -f -p 0.25                              -> planar presimplify, simplify at 0.25 px², drop small
//                                                           detached rings, requantize
//   topomerge states=counties -k 'd.id.slice(0, 2)'      -> mergeArcs per state fips
//   topomerge nation=states                              -> mergeArcs of everything
// One difference: counties carry properties.name while merging, so states get their name from the shapefile's
// STATE_NAME here instead of a second pass over the state shapefile.
//
// Writes public/vendor/maps/counties-2024-albers.json and ends with the coverage check against
// data-local/tables/counties.parquet (read with the duckdb CLI).

import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {existsSync, mkdirSync, readFileSync, writeFileSync, renameSync, statSync} from "node:fs";
import {dirname, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import * as shapefile from "shapefile";
import {geoAlbersUsa} from "d3-geo";
import {geoProject} from "d3-geo-projection";
import {topology} from "topojson-server";
import {presimplify, simplify, filter, filterAttachedWeight, planarTriangleArea, planarRingArea}
  from "topojson-simplify";
import {mergeArcs, feature, quantize} from "topojson-client";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const RAW = resolve(PKG, "data-local/raw/boundaries");
const WORK = resolve(PKG, "data-local/work/boundaries");
const OUT = resolve(PKG, "public/vendor/maps/counties-2024-albers.json");
const MASTER = resolve(PKG, "data-local/tables/counties.parquet");
const NAME = "cb_2024_us_county_5m";
const URL = `https://www2.census.gov/geo/tiger/GENZ2024/shp/${NAME}.zip`;

// 1. Source file, cached.
mkdirSync(RAW, {recursive: true});
mkdirSync(WORK, {recursive: true});
const zip = resolve(RAW, `${NAME}.zip`);
if (!existsSync(zip)) {
  console.log(`fetching ${URL}`);
  const res = await fetch(URL, {headers: {"User-Agent": "community-apps-where-to-live"}});
  if (!res.ok) throw new Error(`${URL}: HTTP ${res.status}`);
  writeFileSync(zip + ".part", Buffer.from(await res.arrayBuffer()));
  renameSync(zip + ".part", zip);
}
if (!existsSync(resolve(WORK, `${NAME}.shp`))) {
  execFileSync("unzip", ["-o", "-q", zip, `${NAME}.shp`, `${NAME}.dbf`, `${NAME}.prj`, "-d", WORK]);
}

// 2. Master county list.
const master = new Map(
  execFileSync("duckdb", ["-csv", "-noheader", "-c", `SELECT fips, county_name FROM '${MASTER}' ORDER BY fips`],
    {encoding: "utf8"}).trim().split("\n").map(line => line.split(",")).map(([f, ...n]) => [f, n.join(",")])
);

// 3. Read, keep master fips only (drops PR and the territories), project.
const source = await shapefile.read(resolve(WORK, `${NAME}.shp`), resolve(WORK, `${NAME}.dbf`), {encoding: "utf-8"});
const stateName = new Map();
const projection = geoAlbersUsa().scale(1300).translate([487.5, 305]);
const features = [];
const dropped = [];
for (const f of source.features) {
  const p = f.properties;
  if (!master.has(p.GEOID)) { dropped.push(p.GEOID); continue; }
  stateName.set(p.STATEFP, p.STATE_NAME);
  const projected = geoProject({type: "Feature", id: p.GEOID, properties: {name: p.NAME}, geometry: f.geometry},
    projection);
  features.push(projected);
}
features.sort((a, b) => a.id < b.id ? -1 : 1);
console.log(`source: ${source.features.length} shapes, ${features.length} kept, ${dropped.length} outside the master ` +
  `(${[...new Set(dropped.map(d => d.slice(0, 2)))].sort().join(" ")})`);

// 4. Topology, simplify, merge.
let topo = topology({counties: {type: "FeatureCollection", features}}, 1e5);
const transform = topo.transform;
topo = presimplify(topo, planarTriangleArea);
topo = simplify(topo, 0.25);
topo = filter(topo, filterAttachedWeight(topo, 0.25, planarRingArea));
topo = quantize(topo, transform);

const byState = new Map();
for (const g of topo.objects.counties.geometries) {
  const k = g.id.slice(0, 2);
  if (!byState.has(k)) byState.set(k, []);
  byState.get(k).push(g);
}
topo.objects.states = {
  type: "GeometryCollection",
  geometries: [...byState].sort(([a], [b]) => a < b ? -1 : 1)
    .map(([k, gs]) => ({...mergeArcs(topo, gs), id: k, properties: {name: stateName.get(k)}})),
};
topo.objects.nation = {type: "GeometryCollection", geometries: [mergeArcs(topo, topo.objects.states.geometries)]};
topo = {type: topo.type, bbox: topo.bbox, transform: topo.transform, objects: topo.objects, arcs: topo.arcs};

mkdirSync(dirname(OUT), {recursive: true});
writeFileSync(OUT, JSON.stringify(topo) + "\n");
const bytes = readFileSync(OUT);
console.log(`wrote ${OUT}: ${statSync(OUT).size} bytes, sha256 ${createHash("sha256").update(bytes).digest("hex")}`);

// 5. Coverage check: every master fips has exactly one non-empty shape, no shape lacks a master fips,
//    states are the 50 + DC, and the file is under 1.2 MB.
const problems = [];
const seen = new Map();
for (const g of topo.objects.counties.geometries) seen.set(g.id, (seen.get(g.id) || 0) + 1);
for (const f of master.keys()) {
  if (!seen.has(f)) problems.push(`no shape for ${f} ${master.get(f)}`);
  else if (seen.get(f) > 1) problems.push(`${seen.get(f)} shapes for ${f}`);
}
for (const f of seen.keys()) if (!master.has(f)) problems.push(`shape ${f} is not in the master`);
const counties = feature(topo, topo.objects.counties).features;
for (const c of counties) {
  if (!c.geometry || !c.geometry.coordinates.length) problems.push(`empty shape for ${c.id}`);
  if (!c.properties || !c.properties.name) problems.push(`no name for ${c.id}`);
}
// Extent: everything inside the 975 x 610 box except the far western Aleutian islands of 02016 Aleutians West,
// which d3's geoAlbersUsa places left of the box (x down to about -58). us-atlas 3.0.1 has the same 12 islands
// there; a map drawn in viewBox 0 0 975 610 crops them.
const extent = fs => {
  let [x0, y0, x1, y1] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const f of fs) for (const [x, y] of (f.geometry.type === "Polygon" ? [f.geometry.coordinates]
    : f.geometry.coordinates).flat(2)) {
    x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y);
  }
  return [x0, y0, x1, y1];
};
const [x0, y0, x1, y1] = extent(counties.filter(c => c.id !== "02016"));
if (x0 < 0 || y0 < 0 || x1 > 975 || y1 > 610) problems.push(`extent ${[x0, y0, x1, y1]} outside 975 x 610`);
const aleutians = extent(counties.filter(c => c.id === "02016"));
const states = topo.objects.states.geometries;
if (states.length !== 51 || states.some(s => !s.properties.name)) problems.push(`${states.length} states`);
if (statSync(OUT).size >= 1.2e6) problems.push(`file is ${statSync(OUT).size} bytes, over 1.2 MB`);
console.log(`counties: ${topo.objects.counties.geometries.length} shapes for ${master.size} master fips; ` +
  `states: ${states.length}; nation: ${topo.objects.nation.geometries.length}; arcs: ${topo.arcs.length}; ` +
  `extent without 02016 [${[x0, y0, x1, y1].map(v => v.toFixed(1)).join(", ")}], ` +
  `02016 [${aleutians.map(v => v.toFixed(1)).join(", ")}]`);
if (problems.length) {
  console.error(problems.join("\n"));
  process.exit(1);
}
console.log("coverage ok");
