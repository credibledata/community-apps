// Finer land for a map zoomed to one country or region: Natural Earth's 1:10m states and provinces (public domain),
// one small TopoJSON per country holding its admin-1 regions, so the map can draw the coast, the border and the state
// lines. The world map and the globe keep the 1:50m file; the planner reads one of these when a country is picked.
//   node tooling/build_fine_land.mjs <ne_10m_admin_1.geojson> app/static/geo/fine ISO2 [ISO2 ...]
import { readFile, writeFile, mkdir, rm } from "node:fs/promises";
import path from "node:path";
import { topology } from "topojson-server";
import { presimplify, simplify, filter, filterWeight } from "topojson-simplify";
import { quantize } from "topojson-client";

const [src, out, ...want] = process.argv.slice(2);
// detail kept: points whose triangle is under this many square degrees go, and islands smaller than ISLAND vanish;
// the biggest countries are only ever seen a region at a time, so they keep a little less
const MIN_WEIGHT = 1.5e-4, BIG_WEIGHT = 6e-4, BIG = 1500, ISLAND = 4e-4;
const adm = JSON.parse(await readFile(src, "utf8"));
await rm(out, { recursive: true, force: true });
await mkdir(out, { recursive: true });

let total = 0, n = 0;
for (const iso of want) {
  const feats = adm.features.filter((f) => f.properties.iso_a2 === iso && f.geometry);
  if (!feats.length) { console.log(`${iso}: no regions`); continue; }
  const fc = { type: "FeatureCollection", features: feats.map((f) => ({ type: "Feature", geometry: f.geometry, properties: {} })) };
  let t = presimplify(topology({ regions: fc }, 1e6));
  const [x0, y0, x1, y1] = t.bbox;
  t = simplify(t, (x1 - x0) * (y1 - y0) > BIG ? BIG_WEIGHT : MIN_WEIGHT);
  t = filter(t, filterWeight(t, ISLAND));
  const q = quantize(t, 1e5);
  const json = JSON.stringify(q);
  await writeFile(path.join(out, `${iso}.json`), json);
  total += json.length;
  console.log(`${iso}: ${(json.length / 1024).toFixed(0)} KB`);
  n++;
}
console.log(`${n} countries, ${(total / 1024 / 1024).toFixed(1)} MB in all`);
