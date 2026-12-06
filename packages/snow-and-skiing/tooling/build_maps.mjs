// Natural Earth (public domain) to compact TopoJSON for the app: the world at 1:50m keyed by ISO alpha-2 (the globe
// and the maps), and the state and province lines of the US and Canada (the snowpack map).
//   node tooling/build_maps.mjs <natural-earth-dir> app/static/geo
import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { topology } from "topojson-server";
import { presimplify, simplify, quantile } from "topojson-simplify";
import { quantize } from "topojson-client";

const [ref, out] = process.argv.slice(2);
await mkdir(out, { recursive: true });
const world = JSON.parse(await readFile(path.join(ref, "ne_50m_admin_0.geojson"), "utf8"));
for (const f of world.features) {
  const p = f.properties;
  const iso = p.ISO_A2_EH && p.ISO_A2_EH !== "-99" ? p.ISO_A2_EH : p.ISO_A2;
  f.properties = { iso2: iso, name: p.NAME };
}
let t = presimplify(topology({ countries: world }, 1e4));
t = simplify(t, quantile(t, 0.2));
await writeFile(path.join(out, "world-50m.json"), JSON.stringify(quantize(t, 1e4)));
const adm = JSON.parse(await readFile(path.join(ref, "ne_10m_admin_1.geojson"), "utf8"));
const fc = { type: "FeatureCollection", features: adm.features.filter((f) => ["US", "CA"].includes(f.properties.iso_a2)).map((f) => ({
  type: "Feature", geometry: f.geometry, properties: { name: f.properties.name, iso2: f.properties.iso_a2 } })) };
let a = presimplify(topology({ regions: fc }, 1e4));
a = simplify(a, quantile(a, 0.04));
await writeFile(path.join(out, "na-adm1.json"), JSON.stringify(quantize(a, 1e4)));
console.log("maps written");
