// US resorts: one table of every US ski area (us_area_facts), loaded once and filtered in the browser, so every
// filter and chart answers at once. Each chart carries a finding worked out from the filtered rows.
import { useMemo, useState } from "preact/hooks";
import { useQuery, type Row } from "../api";
import { ChangeBars, DotMap, Scatter, RangeBars, RankedDots, ShareBar, HBars, Lines, Legend, Ramp, pctileColor, seqColor, PCTILE_STEPS, type Dot } from "../charts";
import { fmt, ok, dosLabel, ordinal, days, pctText, th, thn, num, toU, unit } from "../format";
import { href, setParams } from "../route";
import { Chapter, Load, Sources, Seg } from "../ui";
import { LIFTS, LIFT_COLOR } from "../ski";

const REGIONS = ["Rockies US", "Sierra and Cascades", "Northeast US", "Midwest US", "Southeast US", "Alaska", "Other US"];
// the cut points stay in metres (and in the URL keys); the labels read as round numbers in the reader's units
const e = (m: number) => thn("elev", m);
const SIZES: [string, () => string, (v: number) => boolean][] = [["all", () => "Any size", () => true], ["s", () => `Under ${th("elev", 300)}`, (v) => v < 300], ["m", () => `${e(300)}-${th("elev", 600)}`, (v) => v >= 300 && v < 600], ["l", () => `${e(600)}-${th("elev", 1000)}`, (v) => v >= 600 && v < 1000], ["xl", () => `Over ${th("elev", 1000)}`, (v) => v >= 1000]];
const BASES: [string, () => string, (v: number) => boolean][] = [["all", () => "Any base", () => true], ["b1", () => `Base under ${th("elev", 500)}`, (v) => v < 500], ["b2", () => `${e(500)}-${th("elev", 1500)}`, (v) => v >= 500 && v < 1500], ["b3", () => `${e(1500)}-${th("elev", 2500)}`, (v) => v >= 1500 && v < 2500], ["b4", () => `Over ${th("elev", 2500)}`, (v) => v >= 2500]];
const MIN_N = 5;

const median = (xs: number[]) => { const v = xs.filter(ok).sort((a, b) => a - b); if (!v.length) return null; const m = Math.floor(v.length / 2); return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
const quant = (xs: number[], q: number) => { const v = xs.filter(ok).sort((a, b) => a - b); if (!v.length) return null; return v[Math.min(v.length - 1, Math.max(0, Math.round(q * (v.length - 1))))]; };
const groupBy = (rows: Row[], k: string) => { const m = new Map<string, Row[]>(); for (const r of rows) { const g = String(r[k] ?? ""); if (!m.has(g)) m.set(g, []); m.get(g)!.push(r); } return m; };
const go = (r: Row) => () => { location.hash = href(["area", String(r.area_id)]); };
const nums = (rows: Row[], k: string) => rows.map((r) => r[k]).filter(ok) as number[];

function Finding({ children }: { children: preact.ComponentChildren }) {
  return <p class="lede" style={{ marginTop: 0 }}>{children}</p>;
}

export function UsPage({ params }: { params: Record<string, string> }) {
  const q = useQuery("us_area_facts");
  const seasons = useQuery("us_region_season");
  const regions = (params.rg ?? "").split(",").filter(Boolean);
  const state = params.st ?? "";
  const size = params.sz ?? "all";
  const base = params.bs ?? "all";
  const source = params.src === "station" ? "station" : "all";
  const showLost = params.lost === "1";
  const set = (k: string, v: string | null) => setParams({ [k]: v }, true);

  // every filter except the lost switch: the lost-areas chapter needs both
  const pass = (r: Row) =>
    (!regions.length || regions.includes(r.us_region)) && (!state || r.state === state)
    && (size === "all" || (ok(r.vertical_m) && SIZES.find((s) => s[0] === size)![2](r.vertical_m)))
    && (base === "all" || (ok(r.base_m) && BASES.find((s) => s[0] === base)![2](r.base_m)))
    && (source === "all" || r.snow_source === "station" || r.is_lost);
  const all = q.rows;
  const both = useMemo(() => all.filter(pass), [all, params]);
  const rows = useMemo(() => both.filter((r) => showLost || !r.is_lost), [both, showLost]);
  const live = rows.filter((r) => !r.is_lost);
  const states = useMemo(() => [...new Set(all.map((r) => String(r.state)))].filter((s) => s && s !== "null").sort(), [all]);
  const toggleRegion = (g: string) => set("rg", (regions.includes(g) ? regions.filter((x) => x !== g) : [...regions, g]).join(",") || null);

  return (
    <>
      <section class="hero">
        <p class="kicker">United States</p>
        <h1>US ski resorts</h1>
        <p class="dek">Every US ski area on the map, operating and lost: how big and steep it is, how long its snow usually lasts, how this season is going, and how its seasons are changing. Filter, then hover or tap any dot.</p>
      </section>

      <div class="filters card" style={{ display: "flex", flexWrap: "wrap", gap: "10px 18px", alignItems: "center" }}>
        <div class="seg" role="group" aria-label="Region">
          {REGIONS.map((g) => <button type="button" aria-pressed={regions.includes(g)} onClick={() => toggleRegion(g)}>{g.replace(" US", "")}</button>)}
        </div>
        <label class="small">State{" "}
          <select value={state} onChange={(e) => set("st", (e.target as HTMLSelectElement).value || null)} style={{ background: "var(--bg-2)", border: "1px solid var(--rule)", borderRadius: "6px", padding: "3px 6px" }}>
            <option value="">All states</option>
            {states.map((s) => <option value={s}>{s}</option>)}
          </select>
        </label>
        <Seg label="Size" value={size} options={SIZES.map(([k, l]) => [k, l()] as [string, string])} onChange={(v) => set("sz", v === "all" ? null : v)} />
        <Seg label="Base elevation" value={base} options={BASES.map(([k, l]) => [k, l()] as [string, string])} onChange={(v) => set("bs", v === "all" ? null : v)} />
        <Seg label="Snow source" value={source} options={[["all", "All snow sources"], ["station", "Stations only"]]} onChange={(v) => set("src", v === "all" ? null : v)} />
        <label class="small"><input type="checkbox" checked={showLost} onChange={(e) => set("lost", (e.target as HTMLInputElement).checked ? "1" : null)} /> Show lost areas</label>
        {(regions.length || state || size !== "all" || base !== "all" || source !== "all" || showLost) ? <button class="btn" onClick={() => setParams({ rg: null, st: null, sz: null, bs: null, src: null, lost: null }, true)}>Clear filters</button> : null}
      </div>
      <p class="small" aria-live="polite" style={{ marginTop: "8px" }}>Showing <b>{fmt.int(rows.length)}</b> of {fmt.int(all.length)} areas{showLost ? "" : `; ${fmt.int(both.filter((r) => r.is_lost).length)} lost areas hidden`}.</p>

      <Load q={q} h={600} soon="">
        {() => <>
          <MapBlock rows={rows} params={params} />
          <Reliable rows={live} />
          <Window rows={live} />
          <Steep rows={live} />
          <Lost rows={both} />
          <Shorter rows={live} />
          <Uphill rows={live} />
          <Visits q={seasons.rows} status={seasons.status} />
          <TableBlock rows={rows} />
        </>}
      </Load>
      <Sources items={[{ name: "OpenSkiMap (OpenStreetMap contributors, ODbL)" }, { name: "NRCS SNOTEL, NOAA GHCN-Daily, University of Arizona snow model, ERA5-Land (see About)" }, { name: "National Ski Areas Association" }]} />
    </>
  );
}

// ---- 1. the map -------------------------------------------------------------------------------------------------------
const METRICS: Record<string, { label: string; get: (r: Row) => number | null; color: (v: number | null) => string; steps: [string, string][] | (() => [string, string][]); fmt: (v: number) => string }> = {
  season: { label: "Natural snow days", get: (r) => r.season_days_30cm, color: (v) => seqColor(v, [10, 40, 80, 120, 160]), steps: [["var(--seq-1)", "under 10 days"], ["var(--seq-2)", "10-40"], ["var(--seq-3)", "40-80"], ["var(--seq-4)", "80-120"], ["var(--seq-5)", "120-160"], ["var(--seq-6)", "over 160 days"]], fmt: (v) => days(v) },
  now: { label: "This season", get: (r) => r.percentile_now, color: (v) => pctileColor(v), steps: PCTILE_STEPS, fmt: (v) => pctText(v) },
  vertical: { label: "Vertical", get: (r) => r.vertical_m, color: (v) => seqColor(v, [150, 300, 600, 900, 1200]), steps: () => [["var(--seq-1)", `under ${th("elev", 150)}`], ["var(--seq-2)", `${e(150)}-${e(300)}`], ["var(--seq-3)", `${e(300)}-${e(600)}`], ["var(--seq-4)", `${e(600)}-${e(900)}`], ["var(--seq-5)", `${e(900)}-${e(1200)}`], ["var(--seq-6)", `over ${th("elev", 1200)}`]], fmt: (v) => fmt.elev(v) },
  steep: { label: "Steep share", get: (r) => r.steep_share, color: (v) => seqColor(v, [0.1, 0.2, 0.3, 0.4, 0.5]), steps: [["var(--seq-1)", "under 10%"], ["var(--seq-2)", "10-20%"], ["var(--seq-3)", "20-30%"], ["var(--seq-4)", "30-40%"], ["var(--seq-5)", "40-50%"], ["var(--seq-6)", "over 50%"]], fmt: (v) => fmt.pct(v) },
};

function regionStat(rows: Row[], get: (r: Row) => number | null) {
  return [...groupBy(rows, "us_region")].map(([g, rs]) => ({ g, n: rs.filter((r) => ok(get(r))).length, m: median(rs.map(get) as number[]) })).filter((x) => x.n >= MIN_N && ok(x.m));
}

function MapBlock({ rows, params }: { rows: Row[]; params: Record<string, string> }) {
  const metric = METRICS[params.metric] ? params.metric : "season";
  const M = METRICS[metric];
  const dots: Dot[] = rows.filter((r) => ok(r.lat) && ok(r.lon)).map((r) => {
    const v = M.get(r);
    return {
      id: String(r.area_id), lon: r.lon, lat: r.lat, r: r.is_lost ? 2.2 : ok(r.vertical_m) ? Math.max(2, Math.min(7, Math.sqrt(r.vertical_m) / 5)) : 2,
      color: r.is_lost ? "var(--ghost)" : ok(v) ? M.color(v) : "var(--ghost)", hollow: r.is_lost || !ok(v),
      tip: <div><b>{r.name}</b><div class="t">{r.state_name}, {r.us_region}{r.is_lost ? ", lost" : ""}</div>{!r.is_lost ? <div>{M.label}: {ok(v) ? M.fmt(v) : "not known"}{metric === "season" && ok(v) ? ` (median of ${r.season_days_n} winters)` : ""}</div> : null}{ok(r.vertical_m) ? <div class="t">{fmt.elev(r.vertical_m)} vertical</div> : null}</div>,
    };
  });
  const st = regionStat(rows.filter((r) => !r.is_lost), M.get).sort((a, b) => (b.m ?? 0) - (a.m ?? 0));
  return (
    <Chapter kicker="The map" title="Where they are" dek="Every area that passes the filters, sized by vertical. Hollow dots are lost areas, or areas with no value for the measure picked.">
      {st.length >= 2 ? <Finding>{metric === "now"
        ? <>This season is going best in {st[0].g}, where the median area sits at the {ordinal(st[0].m)} percentile of its past winters on this date, and worst in {st[st.length - 1].g} ({ordinal(st[st.length - 1].m)}).</>
        : <>The median area in {st[0].g} has {M.label.toLowerCase()} of {M.fmt(st[0].m!)}, against {M.fmt(st[st.length - 1].m!)} in {st[st.length - 1].g} (n = {st[0].n} and {st[st.length - 1].n}).{metric === "season" ? " Natural snow only: most eastern and Midwest areas make snow, so their ski seasons run far longer than this." : ""}</>}</Finding> : null}
      <div style={{ marginBottom: "10px" }}><Seg label="Colour by" value={metric} options={Object.entries(METRICS).map(([k, m]) => [k, m.label] as [string, string])} onChange={(v) => setParams({ metric: v === "season" ? null : v }, true)} /></div>
      <DotMap dots={dots} view="us" label={`Map of US ski areas coloured by ${M.label.toLowerCase()}`} onPick={(id) => { location.hash = href(["area", id]); }} />
      {(() => { const steps = typeof M.steps === "function" ? M.steps() : M.steps; return <Ramp steps={steps} title={`${M.label}:`} lo={steps[0][1]} hi={steps[steps.length - 1][1]} />; })()}
      <p class="tiny">Natural snow days: the days a typical winter holds {th("depth", 30)} of natural snow (the median over complete 1991-2020 winters; {th("water", 100)} of snow water at snow pillows and the University of Arizona model). Natural snow only. Most eastern and Midwest areas make snow, so their ski seasons run far longer than this. This season: where today's snow sits among the area's own past winters on this date. Steep share: run length rated black diamond or harder, including off-piste.</p>
    </Chapter>
  );
}

// ---- 2. where the snow is reliable ---------------------------------------------------------------------------------------
function Reliable({ rows }: { rows: Row[] }) {
  const pts = rows.filter((r) => ok(r.vertical_m) && ok(r.season_days_30cm));
  if (!pts.length) return null;
  const big = pts.filter((r) => r.vertical_m >= 600), small = pts.filter((r) => r.vertical_m < 600);
  const top = new Set([...pts].sort((a, b) => b.season_days_30cm - a.season_days_30cm).slice(0, 4).map((r) => r.area_id));
  [...pts].sort((a, b) => b.vertical_m - a.vertical_m).slice(0, 2).forEach((r) => top.add(r.area_id));
  return (
    <Chapter kicker="Reliability" title="Where the snow is reliable" dek={`Vertical against natural snow days: the days a typical winter holds ${th("depth", 30)} of natural snow. Dot size is run length; tap a dot to open the area.`}>
      {big.length >= MIN_N && small.length >= MIN_N ? <Finding>Areas with {th("elev", 600)} of vertical or more hold {th("depth", 30)} of natural snow for <b>{days(median(nums(big, "season_days_30cm")))}</b> in the median winter (n = {big.length} areas); smaller areas, {days(median(nums(small, "season_days_30cm")))} (n = {small.length}). Most of the smaller areas are in the East and Midwest, where snowmaking, not natural snow, sets the season.</Finding> : null}
      <Scatter label="Vertical against natural snow days" h={380} xLabel={`vertical, ${unit("elev")}`} yLabel="natural snow days" xfmt={(v) => fmt.int(v)}
        pts={pts.map((r) => ({ key: String(r.area_id), x: toU("elev", r.vertical_m), y: r.season_days_30cm, r: ok(r.run_km) ? Math.max(2.5, Math.min(11, Math.sqrt(r.run_km) * 1.2)) : 2.5, color: "var(--accent-2)", go: go(r), label: top.has(r.area_id) ? r.name : undefined,
          tip: <div><b>{r.name}</b><div class="t">{r.state_name}</div><div>{fmt.elev(r.vertical_m)} vertical, base {fmt.elev(r.base_m)}</div><div>{days(r.season_days_30cm)} of {th("depth", 30)} natural snow in the median winter (of {r.season_days_n})</div><div class="t">{fmt.dist(r.run_km, 0)} of runs; snow from {r.snow_source === "station" ? `${r.station_name}${r.below_lifts ? ", measured below the lifts" : ""}` : r.snow_source === "ua" ? "the UA snow model" : r.snow_source === "mountain_model" ? "Snowline's mountain snow model" : "ERA5-Land"}</div></div> }))} />
      <p class="tiny">Natural snow only. Most eastern and Midwest areas make snow, so their ski seasons run far longer than this.</p>
    </Chapter>
  );
}

// ---- 3. season window by region --------------------------------------------------------------------------------------------
function Window({ rows }: { rows: Row[] }) {
  const st = [...groupBy(rows.filter((r) => ok(r.snow_on_dos) && ok(r.melt_out_dos)), "us_region")].map(([g, rs]) => ({
    g, n: rs.length, on: median(nums(rs, "snow_on_dos")), off: median(nums(rs, "melt_out_dos")),
    on25: quant(nums(rs, "snow_on_dos"), 0.25), off75: quant(nums(rs, "melt_out_dos"), 0.75), on75: quant(nums(rs, "snow_on_dos"), 0.75), off25: quant(nums(rs, "melt_out_dos"), 0.25),
  })).sort((a, b) => (a.on ?? 0) - (b.on ?? 0));
  const shown = st.filter((x) => x.n >= MIN_N);
  if (!st.length) return null;
  const longest = [...shown].sort((a, b) => (b.off! - b.on!) - (a.off! - a.on!))[0];
  const shortest = [...shown].sort((a, b) => (a.off! - a.on!) - (b.off! - b.on!))[0];
  return (
    <Chapter kicker="The season" title="Season window by region" dek="From the median day snow settles for good to the median day it melts out, 1991-2020. The pale bar runs from the earliest quarter of starts to the latest quarter of finishes.">
      {shown.length >= 2 ? <Finding>{longest.g} has the longest window, from about {dosLabel(Math.round(longest.on!))} to {dosLabel(Math.round(longest.off!))} (n = {longest.n}). {shortest.g} has the shortest natural window: {dosLabel(Math.round(shortest.on!))} to {dosLabel(Math.round(shortest.off!))} (n = {shortest.n}).{/Midwest|Southeast|Northeast/.test(shortest.g) ? " Natural snow only: most eastern and Midwest areas make snow, so their ski seasons run far longer than this." : ""}</Finding> : null}
      <RangeBars label="Season window by region" rows={st.map((x) => ({ key: x.g, name: `${x.g} (${x.n})`, lo: x.on, hi: x.off, spreadLo: x.on25, spreadHi: x.off75, muted: x.n < MIN_N,
        tip: <div><b>{x.g}</b><div>Snow settles around {ok(x.on) ? dosLabel(Math.round(x.on!)) : "?"}, melts out around {ok(x.off) ? dosLabel(Math.round(x.off!)) : "?"}</div><div class="t">{x.n} areas{x.n < MIN_N ? "; too few to compare" : ""}</div></div> }))} />
      <p class="tiny">The number after each region is how many areas have both dates. Regions with fewer than {MIN_N} are greyed out.</p>
    </Chapter>
  );
}

// ---- 4. steepest terrain ----------------------------------------------------------------------------------------------------
const DIFF_PARTS: [string, string, string[]][] = [["Green circle", "var(--green)", ["km_novice", "km_easy"]], ["Blue square", "var(--blue)", ["km_intermediate"]], ["Black and double black", "var(--black)", ["km_advanced", "km_expert"]], ["Off-piste and extreme", "var(--orange)", ["km_freeride", "km_extreme"]]];
function Steep({ rows }: { rows: Row[] }) {
  const g = [...groupBy(rows.filter((r) => ok(r.run_km)), "us_region")].filter(([, rs]) => rs.length >= MIN_N);
  if (!g.length) return null;
  const share = (rs: Row[]) => { const tot = rs.reduce((s, r) => s + (r.run_km ?? 0), 0); const steep = rs.reduce((s, r) => s + (r.steep_share ?? 0) * (r.run_km ?? 0), 0); return tot ? steep / tot : 0; };
  const sorted = g.sort((a, b) => share(b[1]) - share(a[1]));
  const topArea = [...rows].filter((r) => ok(r.steep_share) && (r.run_km ?? 0) >= 20).sort((a, b) => b.steep_share - a.steep_share)[0];
  return (
    <Chapter kicker="Terrain" title="Who has the steepest terrain" dek="Run length by difficulty, each region adding up to 100%, in the North American colours.">
      <Finding>{fmt.pct(share(sorted[0][1]))} of run length in {sorted[0][0]} is black diamond or harder, against {fmt.pct(share(sorted[sorted.length - 1][1]))} in {sorted[sorted.length - 1][0]}.{topArea ? <> Among areas with {th("dist", 20)} of runs or more, {topArea.name} is the steepest, at {fmt.pct(topArea.steep_share)}.</> : null}</Finding>
      <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 170px) minmax(0, 1fr)", gap: "6px 14px", alignItems: "center" }}>
        {sorted.map(([name, rs]) => <>
          <div class="small" style={{ color: "var(--ink-2)" }}>{name} <span class="tiny">({rs.length})</span></div>
          <ShareBar h={22} unit={` ${unit("dist")}`} label={`Difficulty mix in ${name}`} parts={DIFF_PARTS.map(([n, c, ks]) => ({ name: n, color: c, v: toU("dist", rs.reduce((s, r) => s + ks.reduce((t, k) => t + (r[k] ?? 0), 0), 0)) }))} />
        </>)}
      </div>
      <Legend items={DIFF_PARTS.map(([n, c]) => ({ color: c, label: n }))} />
      <p class="tiny">The number after each region is how many areas have mapped runs; regions with fewer than {MIN_N} are left out. Run lengths are as volunteers mapped them; unrated runs are not shown.</p>
    </Chapter>
  );
}

// ---- 5. lost ski areas -------------------------------------------------------------------------------------------------------
function Lost({ rows }: { rows: Row[] }) {
  const byState = [...groupBy(rows, "state")].map(([s, rs]) => ({ s, name: rs[0].state_name, live: rs.filter((r) => !r.is_lost).length, lost: rs.filter((r) => r.is_lost).length })).filter((x) => x.live + x.lost >= MIN_N && x.s !== "null").sort((a, b) => b.lost - a.lost).slice(0, 16);
  const byRegion = [...groupBy(rows, "us_region")].map(([g, rs]) => ({ g, n: rs.length, lost: rs.filter((r) => r.is_lost).length, liveBase: median(nums(rs.filter((r) => !r.is_lost), "base_m")), lostBase: median(nums(rs.filter((r) => r.is_lost), "base_m")), nLost: nums(rs.filter((r) => r.is_lost), "base_m").length, nLive: nums(rs.filter((r) => !r.is_lost), "base_m").length })).sort((a, b) => b.n - a.n);
  const pick = (g: string) => byRegion.find((x) => x.g === g);
  const mw = pick("Midwest US"), ne = pick("Northeast US"), rk = pick("Rockies US");
  if (!rows.some((r) => r.is_lost)) return null;
  return (
    <Chapter kicker="Lost" title="Lost ski areas" dek="Areas that closed and were abandoned or left unused, against those still turning, as mapped by volunteers (mostly from Skimap.org's records of lost areas). This chapter counts lost areas whatever the switch above says.">
      <Finding>{mw && ne && mw.n >= MIN_N && ne.n >= MIN_N ? <>{fmt.pct(mw.lost / mw.n)} of the ski areas ever mapped in the Midwest are gone ({fmt.int(mw.lost)} of {fmt.int(mw.n)}), and {fmt.pct(ne.lost / ne.n)} in the Northeast ({fmt.int(ne.lost)} of {fmt.int(ne.n)}){rk && rk.n >= MIN_N ? `, against ${fmt.pct(rk.lost / rk.n)} in the Rockies` : ""}.{ne && ok(ne.lostBase) && ok(ne.liveBase) ? ` In the Northeast the lost areas' median base sat at ${fmt.elev(ne.lostBase)}, against ${fmt.elev(ne.liveBase)} for those still open.` : ""}</> : <>Lost areas in the filtered set: {fmt.int(rows.filter((r) => r.is_lost).length)}.</>}</Finding>
      <div class="split even">
        <div>
          <h4>Lost and operating, by state</h4>
          <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 130px) minmax(0, 1fr)", gap: "5px 12px", alignItems: "center", marginTop: "8px" }}>
            {byState.map((x) => <>
              <div class="small" style={{ color: "var(--ink-2)" }}>{x.name} <span class="tiny">({x.live + x.lost})</span></div>
              <ShareBar h={18} label={`Lost and operating areas in ${x.name}`} parts={[{ name: "Operating", v: x.live, color: "var(--accent-2)" }, { name: "Lost", v: x.lost, color: "var(--less-2)" }]} />
            </>)}
          </div>
          <Legend items={[{ color: "var(--accent-2)", label: "Operating" }, { color: "var(--less-2)", label: "Lost" }]} />
        </div>
        <div>
          <h4>Base elevation, lost against living</h4>
          <p class="small" style={{ margin: "2px 0 8px" }}>How much lower or higher the median lost area's base sat than the median operating area's, by region.</p>
          <ChangeBars label="Median base of lost areas against operating areas, by region" nameW={150} up="var(--ink-3)" down="var(--ink-3)" vfmt={(v) => `${v > 0 ? "+" : v < 0 ? "-" : ""}${num("elev", Math.abs(v))} ${unit("elev")}`}
            rows={byRegion.filter((x) => x.nLost >= MIN_N && x.nLive >= MIN_N && ok(x.lostBase) && ok(x.liveBase)).map((x) => ({ key: x.g, name: `${x.g} (${x.n})`, v: toU("elev", (x.lostBase as number) - (x.liveBase as number)),
              tip: <div><b>{x.g}</b><div><b>{fmt.elev(x.lostBase)}</b> <span class="t">lost, median base (n = {x.nLost})</span></div><div><b>{fmt.elev(x.liveBase)}</b> <span class="t">operating, median base (n = {x.nLive})</span></div></div> }))} />
          <p class="tiny">Lost areas' heights come from a terrain model around their mapped point, so they are rough. Many closed for business reasons, not snow.</p>
        </div>
      </div>
    </Chapter>
  );
}

// ---- 6. is the season getting shorter ----------------------------------------------------------------------------------------
function Shorter({ rows }: { rows: Row[] }) {
  const tr = rows.filter((r) => ok(r.melt_trend));
  if (!tr.length) return null;
  const st = [...groupBy(tr, "us_region")].map(([g, rs]) => ({ g, n: rs.length, m: median(nums(rs, "melt_trend")), lo: quant(nums(rs, "melt_trend"), 0.25), hi: quant(nums(rs, "melt_trend"), 0.75) })).sort((a, b) => (a.m ?? 0) - (b.m ?? 0));
  const earlier = tr.filter((r) => r.melt_trend < 0).length;
  return (
    <Chapter kicker="Trend" title="Is the season getting shorter?" dek="The trend in the day snow melts out, in days per decade, at areas whose station has 30 or more complete seasons. The dot is the region's median area; the bar holds the middle half.">
      <Finding>At <b>{fmt.int(earlier)} of {fmt.int(tr.length)}</b> areas with long station records, snow now melts out earlier than it used to; the median area loses {fmt.dec(-(median(nums(tr, "melt_trend")) ?? 0), 1)} days of spring snow per decade.</Finding>
      <RankedDots label="Melt-out trend by region" vfmt={(v) => `${fmt.signed(v, 1)}`} axisLabel="days per decade" nameW={190} rows={st.map((x) => ({ key: x.g, name: `${x.g} (n = ${x.n})`, v: x.m, lo: x.lo, hi: x.hi, muted: x.n < MIN_N, color: (x.m ?? 0) < 0 ? "var(--less-2)" : "var(--more-2)",
        tip: <div><b>{x.g}</b><div>Median {(x.m ?? 0) < 0 ? `${fmt.dec(-(x.m ?? 0), 1)} days earlier` : `${fmt.dec(x.m, 1)} days later`} per decade</div><div class="t">{x.n} areas{x.n < MIN_N ? "; too few to compare" : ""}</div></div> }))} />
      <p class="tiny">Least-squares trend over each station's complete seasons since 1960. Negative means melt-out comes earlier. Stations move and change how they observe, so read the regions, not single areas.</p>
    </Chapter>
  );
}

// ---- 7. how America gets uphill ----------------------------------------------------------------------------------------------
function Uphill({ rows }: { rows: Row[] }) {
  const g = [...groupBy(rows.filter((r) => ok(r.n_lifts)), "us_region")].filter(([, rs]) => rs.length >= MIN_N).sort((a, b) => b[1].length - a[1].length);
  if (!g.length) return null;
  const tot = (rs: Row[], k: string) => rs.reduce((s, r) => s + (r[k] ?? 0), 0);
  const night = [...groupBy(rows, "us_region")].map(([name, rs]) => ({ name, n: rs.length, lit: tot(rs, "lit_km"), litAreas: rs.filter((r) => (r.lit_km ?? 0) > 0).length })).filter((x) => x.n >= MIN_N).sort((a, b) => b.lit - a.lit);
  const chairShare = (rs: Row[]) => tot(rs, "lifts_chair") / Math.max(1, tot(rs, "n_lifts"));
  const byChair = [...g].sort((a, b) => chairShare(b[1]) - chairShare(a[1]));
  return (
    <Chapter kicker="Lifts" title="US lifts by type" dek="Lifts by kind in each region, and the run length lit for night skiing.">
      <Finding>{byChair[0][0]} rides chairlifts most ({fmt.pct(chairShare(byChair[0][1]))} of its lifts); {byChair[byChair.length - 1][0]} leans most on other lifts, mostly drag lifts and carpets ({fmt.pct(1 - chairShare(byChair[byChair.length - 1][1]))}).{night[0] ? <> {night[0].name} lights the most runs: {fmt.dist(night[0].lit, 0)} at {night[0].litAreas} areas.</> : null}</Finding>
      <div class="split">
        <div>
          <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 170px) minmax(0, 1fr)", gap: "6px 14px", alignItems: "center" }}>
            {g.map(([name, rs]) => <>
              <div class="small" style={{ color: "var(--ink-2)" }}>{name} <span class="tiny">({fmt.int(tot(rs, "n_lifts"))} lifts)</span></div>
              <ShareBar h={20} label={`Lifts in ${name}`} parts={LIFTS.map(([k, n]) => ({ name: n, v: tot(rs, `lifts_${k}`), color: LIFT_COLOR[k] }))} />
            </>)}
          </div>
          <Legend items={LIFTS.map(([k, n]) => ({ color: LIFT_COLOR[k], label: n }))} />
        </div>
        <div>
          <h4>Night skiing</h4>
          <p class="small" style={{ margin: "2px 0 8px" }}>Lit run length by region; hover for how many areas light a run.</p>
          <HBars label="Lit run length by region" vfmt={(v) => `${fmt.int(v)} ${unit("dist")}`} nameW={150} rows={night.map((x) => ({ key: x.name, name: x.name, v: toU("dist", x.lit), color: "var(--orange)", tip: <div><b>{x.name}</b><div>{fmt.dist(x.lit, 0)} of lit runs</div><div>{x.litAreas} of {x.n} areas light a run</div></div> }))} />
        </div>
      </div>
    </Chapter>
  );
}

// ---- 8. the season in visits ----------------------------------------------------------------------------------------------------
function Visits({ q, status }: { q: Row[]; status: string }) {
  if (status !== "ok") return null;
  const regions = ["Rocky Mountain", "Pacific West", "Northeast", "Midwest", "Southeast"];
  const lines = regions.map((g) => {
    const rs = q.filter((r) => r.nsaa_region === g);
    const both = rs.filter((r) => ok(r.visits) && ok(r.snow_index));
    const low = both.filter((r) => r.snow_index < 70), med = median(nums(both, "visits"));
    const lowMed = median(nums(low, "visits"));
    return { g, rs, low, med, lowMed };
  });
  return (
    <Chapter kicker="Visits" title="The season in visits" dek="Skier visits by NSAA region every season since 1978-79, beside a snow index: the median area's season peak as a percent of its own normal. Two small charts per region, each on its own scale.">
      <Finding>{(() => { const pw = lines.find((l) => l.g === "Pacific West"); return pw && ok(pw.lowMed) && ok(pw.med) && pw.low.length >= 3 ? <>In the Pacific West, the {pw.low.length} seasons with snow under 70% of normal drew a median of {fmt.dec(pw.lowMed! / 1e6, 1)} million visits, against {fmt.dec(pw.med! / 1e6, 1)} million in a typical season.</> : null; })()}</Finding>
      {lines.map((l) => (
        <div style={{ marginTop: "16px" }}>
          <h4>{l.g}</h4>
          <div class="split even">
            <Lines h={150} label={`Skier visits, ${l.g}`} yfmt={(v) => fmt.dec(v / 1e6, 0)} yLabel="million visits" xfmt={(v) => String(v)}
              series={[{ key: "v", name: "Visits", color: "var(--accent-2)", pts: l.rs.map((r) => ({ x: Number(r.season), y: r.visits })) }]} />
            <Lines h={150} label={`Snow index, ${l.g}`} yfmt={(v) => `${fmt.int(v)}%`} yLabel="snow, % of normal peak" xfmt={(v) => String(v)} from0
              series={[{ key: "s", name: "Snow index", color: "var(--less-2)", pts: l.rs.map((r) => ({ x: Number(r.season), y: r.snow_index })) }]} />
          </div>
          <p class="tiny">Snow index from a median of {fmt.int(median(nums(l.rs, "n_areas")))} areas a season. Snowline assigns states to NSAA's regions{l.g === "Southeast" ? " (Pennsylvania, New Jersey and the mid-Atlantic here)" : l.g === "Pacific West" ? " (California, Nevada, Oregon, Washington and Alaska)" : ""}; NSAA's own state lists may differ slightly.</p>
        </div>
      ))}
    </Chapter>
  );
}

// ---- 9. the table ----------------------------------------------------------------------------------------------------------------
/** How each area's snow is read, in a word or two (us_area_facts.snow_source). */
const SOURCE_SHORT: Record<string, (r: Row) => string> = {
  station: (r) => (r.below_lifts ? "station below the lifts" : "station"), ua: () => "UA model", ua_swe: () => "UA model",
  mountain_model: () => "snow model", era5_checked: () => "weather model, checked", relative_only: () => "own normal only",
};
const COLS: [string, string, (r: Row) => string, boolean][] = [
  ["name", "Area", (r) => r.name, false], ["state", "State", (r) => r.state ?? "", false],
  ["vertical_m", "Vertical", (r) => fmt.elev(r.vertical_m), true], ["base_m", "Base", (r) => fmt.elev(r.base_m), true],
  ["run_km", "Runs", (r) => (ok(r.run_km) ? fmt.dist(r.run_km, 0) : ""), true], ["steep_share", "Steep", (r) => (ok(r.steep_share) ? fmt.pct(r.steep_share) : ""), true],
  ["season_days_30cm", "Natural snow days", (r) => (ok(r.season_days_30cm) ? `${fmt.int(r.season_days_30cm)} d` : ""), true],
  ["powder_days", "Powder days", (r) => (ok(r.powder_days) ? fmt.int(r.powder_days) : ""), true],
  ["percentile_now", "Now", (r) => (ok(r.percentile_now) && Math.round(r.percentile_now) === 0 ? "lowest" : ordinal(r.percentile_now)), true],
  ["melt_trend", "Melt-out trend", (r) => (ok(r.melt_trend) ? `${fmt.signed(r.melt_trend, 1)} d/dec` : ""), true],
  ["snow_source", "Snow from", (r) => (r.is_lost ? "lost" : SOURCE_SHORT[r.snow_source]?.(r) ?? ""), false],
];
function TableBlock({ rows }: { rows: Row[] }) {
  const [sort, setSort] = useState<{ k: string; dir: 1 | -1 }>({ k: "vertical_m", dir: -1 });
  const [all, setAll] = useState(false);
  const sorted = useMemo(() => [...rows].sort((a, b) => {
    const x = a[sort.k], y = b[sort.k];
    if (x == null && y == null) return 0; if (x == null) return 1; if (y == null) return -1;
    return (typeof x === "string" ? x.localeCompare(y) : x - y) * sort.dir;
  }), [rows, sort]);
  const shown = all ? sorted : sorted.slice(0, 40);
  return (
    <Chapter kicker="Every area" title="The table behind the charts" dek="Every area that passes the filters. Tap a column to sort it; tap a name to open the area.">
      <div class="scrollx">
        <table class="table">
          <thead><tr>{COLS.map(([k, l, , num]) => <th class={num ? "r" : ""}><button class="sortbtn" aria-sort={sort.k === k ? (sort.dir === 1 ? "ascending" : "descending") : "none"} onClick={() => setSort((s) => ({ k, dir: s.k === k ? (s.dir === 1 ? -1 : 1) : (num ? -1 : 1) }))}>{l}{sort.k === k ? (sort.dir === 1 ? " ↑" : " ↓") : ""}</button></th>)}</tr></thead>
          <tbody>{shown.map((r) => <tr>{COLS.map(([k, , f, num]) => <td class={num ? "r" : ""}>{k === "name" ? <a href={href(["area", String(r.area_id)])}>{f(r)}</a> : f(r)}</td>)}</tr>)}</tbody>
        </table>
      </div>
      {sorted.length > 40 ? <p><button class="btn" onClick={() => setAll(!all)}>{all ? "Show the first 40" : `Show all ${fmt.int(sorted.length)}`}</button></p> : null}
      <p class="tiny">Natural snow days: days a typical 1991-2020 winter holds {th("depth", 30)} of natural snow ({th("water", 100)} of snow water). Natural snow only. Most eastern and Midwest areas make snow, so their ski seasons run far longer than this. Now "lowest": the lowest on record for the date. Powder days: the median winter's days with {th("depth", 15)} or more of new snow, only where a nearby station measures new snow. Now: this season's percentile among the area's own winters on this date. Melt-out trend: days per decade, only where the area's station has 30 or more complete seasons.</p>
    </Chapter>
  );
}
