// Draws card.svg: the lower 48 as a halftone of dots, each the fit of the country around it for the app's default
// reader, in the app's map ramp and sized by class, with a pin on the best match. From the package folder, with the
// local Publisher up (tooling/serve.sh):
//   tooling/q.sh 'run: match -> map_scores' > /tmp/scores.json
//   node tooling/draw_card.cjs /tmp/scores.json card.svg
//   python3 ../studio/scripts/card_art.py card.svg
const fs = require('fs')
const path = require('path')
const [scoresPath, out] = process.argv.slice(2)
const pkg = path.join(__dirname, '..')
const d3 = require(path.join(pkg, 'public/vendor/d3.min.js'))
const topojson = require(path.join(pkg, 'public/vendor/topojson-client.min.js'))
const topo = JSON.parse(fs.readFileSync(path.join(pkg, 'public/vendor/maps/counties-2024-albers.json'), 'utf8'))
const rows = JSON.parse(fs.readFileSync(scoresPath, 'utf8'))

// The ember theme's light ramp (--seq-1 to --seq-5) and accent, from public/styles.css.
const RAMP = ['#f2d08e', '#eba25a', '#de6374', '#8d4ea1', '#362e7e']
const ACCENT = '#362e7e'
const RADII = [2.1, 2.25, 2.4, 2.6, 2.75]
const STEP = 7 // dot spacing, in the card's 240 x 110 units
const SMOOTH = 9 // each dot averages the counties whose centres lie this close
const PIN = 12.5 // the pin head's radius

const lower48 = (g) => !['02', '15', '72'].includes(String(g.id).slice(0, 2))
const geoms = topo.objects.counties.geometries.filter(lower48)
const scored = rows.filter((r) => r.ranking_score != null)
const score = new Map(scored.map((r) => [r.fips, r.ranking_score]))
const best = [...scored].sort((a, b) => b.ranking_score - a.ranking_score)[0]

const W = 240, H = 110
const nation = topojson.merge(topo, geoms)
const fit = d3.geoIdentity().fitExtent([[6, 6], [W - 6, H - 6]], nation)
const geoPath = d3.geoPath(fit)
const features = geoms.map((g) => topojson.feature(topo, g))
const shapes = features.map((f) => {
  const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates
  return { id: f.id, polys: polys.map((p) => p.map((ring) => ring.map((pt) => fit(pt)))), box: geoPath.bounds(f) }
})
const inRing = (x, y, ring) => {
  let inside = false
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j]
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) inside = !inside
  }
  return inside
}
const countyAt = (x, y) => {
  for (const c of shapes) {
    const [[x0, y0], [x1, y1]] = c.box
    if (x < x0 || x > x1 || y < y0 || y > y1) continue
    for (const p of c.polys) if (inRing(x, y, p[0]) && !p.slice(1).some((h) => inRing(x, y, h))) return c.id
  }
  return null
}

// A dot on each point of a staggered grid that falls on a scored county. Its value is the mean fit of that county and
// of the counties whose centres lie within SMOOTH, so regions read as regions at card size; the dots are then cut into
// five classes by quantile, as the app's map cuts counties.
const centres = features.filter((f) => score.has(f.id)).map((f) => [...geoPath.centroid(f), score.get(f.id)])
const [[nx0, ny0], [nx1, ny1]] = geoPath.bounds(nation)
const dots = []
for (let y = ny0 + STEP / 2, row = 0; y < ny1; y += STEP * 0.866, row++) {
  for (let x = nx0 + (row % 2 ? STEP : STEP / 2); x < nx1; x += STEP) {
    const id = countyAt(x, y)
    if (!id || !score.has(id)) continue
    const near = centres.filter(([cx, cy]) => (cx - x) ** 2 + (cy - y) ** 2 <= SMOOTH ** 2).map((c) => c[2])
    dots.push([x, y, d3.mean([score.get(id), ...near])])
  }
}
const sorted = dots.map((d) => d[2]).sort(d3.ascending)
const breaks = [0.2, 0.4, 0.6, 0.8].map((q) => d3.quantileSorted(sorted, q))
const byClass = RAMP.map(() => [])
for (const [x, y, s] of dots) byClass[breaks.filter((b) => s > b).length].push([x, y])

const r1 = (n) => Math.round(n * 10) / 10
const circles = (pts, r) => pts.map(([x, y]) => `M${r1(x - r)} ${r1(y)}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`).join('')
const parts = byClass.map((pts, c) => `<path fill="${RAMP[c]}" d="${circles(pts, RADII[c])}"/>`)

// The pin: its tip on the best match's centre, a soft shadow under it, a light hole in its head.
const [bx, by] = geoPath.centroid(features.find((f) => f.id === best.fips))
const r = PIN, cy = by - r * 2.2
const pin = `M${r1(bx)} ${r1(by)}C${r1(bx - 3)} ${r1(by - 6)} ${r1(bx - r)} ${r1(cy + 5.5)} ${r1(bx - r)} ${r1(cy)}` +
  `A${r} ${r} 0 1 1 ${r1(bx + r)} ${r1(cy)}C${r1(bx + r)} ${r1(cy + 5.5)} ${r1(bx + 3)} ${r1(by - 6)} ${r1(bx)} ${r1(by)}Z`
parts.push(`<ellipse cx="${r1(bx)}" cy="${r1(by + 0.5)}" rx="5.5" ry="2" fill="#1f1c19" fill-opacity="0.28"/>`)
parts.push(`<path fill="${ACCENT}" stroke="#ffffff" stroke-width="2" stroke-linejoin="round" d="${pin}"/>`)
parts.push(`<circle cx="${r1(bx)}" cy="${r1(cy)}" r="${r1(r * 0.4)}" fill="#ffffff"/>`)

fs.writeFileSync(out, `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}">\n${parts.join('\n')}\n</svg>\n`)
console.log(`${out}: ${dots.length} dots, pin on ${best.county_label} (${best.ranking_score.toFixed(1)})`)
