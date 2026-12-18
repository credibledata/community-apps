// Draws the built TopoJSON to an SVG for a look by eye: county lines, state lines, and Connecticut's planning
// regions, Alaska's 2019 split (02063, 02066) and Hawaii filled so the insets and the new units stand out.
//
//   node render_check.mjs [out.svg]      (default data-local/work/boundaries/check.svg)
//   qlmanage -t -s 1200 -o <dir> <out.svg>   to get a PNG on macOS

import {readFileSync, writeFileSync} from "node:fs";
import {dirname, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {geoPath} from "d3-geo";
import {feature, mesh} from "topojson-client";

const PKG = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const topo = JSON.parse(readFileSync(resolve(PKG, "public/vendor/maps/counties-2024-albers.json"), "utf8"));
const out = process.argv[2] || resolve(PKG, "data-local/work/boundaries/check.svg");
const path = geoPath();
const fill = id => id.startsWith("09") ? ["#e4572e", "#f3a712", "#29335c", "#669bbc", "#a8c686", "#8f2d56",
  "#d81159", "#218380", "#73d2de"][(+id.slice(2) - 110) / 10]
  : id === "02063" ? "#e4572e" : id === "02066" ? "#29335c" : id.startsWith("15") ? "#a8c686" : "#eee";
const counties = feature(topo, topo.objects.counties).features
  .map(f => `<path d="${path(f)}" fill="${fill(f.id)}"><title>${f.id} ${f.properties.name}</title></path>`).join("");
const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 975 610" width="1950" height="1220">
<rect width="975" height="610" fill="white"/>${counties}
<path d="${path(mesh(topo, topo.objects.counties, (a, b) => a !== b))}" fill="none" stroke="#999" stroke-width="0.3"/>
<path d="${path(mesh(topo, topo.objects.states, (a, b) => a !== b))}" fill="none" stroke="#222" stroke-width="0.8"/>
<path d="${path(feature(topo, topo.objects.nation))}" fill="none" stroke="#000" stroke-width="1"/>
</svg>`;
writeFileSync(out, svg);
console.log(`wrote ${out}`);
