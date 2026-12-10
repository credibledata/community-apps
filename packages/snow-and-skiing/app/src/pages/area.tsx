// Ski area (the bookmark page, #/area/<id>): the fingerprint of the mountain, then its snow: this season inside
// the history fan, seasons that started like this one, when to book, the powder calendar, snow stripes and the
// stations behind it. Compare puts a second area beside it on a shared elevation axis (?vs=<id>).
import { useMemo } from "preact/hooks";
import { useQuery, type Row } from "../api";
import { AspectRose, BaseSummit, FanChart, Profile, ShareBar, SnowStripes, WeekCalendar, Legend, pctileColor, realNormal, rankWords, type Pt } from "../charts";
import { fmt, ok, dosLabel, todayDos, th, num, toU, unit, today } from "../format";
import { href, setParams } from "../route";
import { AreaSearch, Chapter, Load, Sources, Stat } from "../ui";
import { LIFTS, LIFT_COLOR, local, runParts, shape, placeLine, DIFF_NAME, CONV_NAME, conv, netName } from "../ski";

const DIRS = ["n", "ne", "e", "se", "s", "sw", "w", "nw"];
const DIR_WORD = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"];

export function AreaPage({ id, params }: { id: string; params: Record<string, string> }) {
  const g = { AREA: id };
  const card = useQuery("area_card", g);
  const atlas = useQuery("atlas_areas");
  const ski = useQuery("ski_meta");
  const snow = useQuery("area_now_one", g);
  const a = card.rows[0];
  if (card.status === "ok" && !a) return <section class="hero"><h1>No ski area here</h1><p class="dek">This link does not match a ski area. <a href={href(["today"])}>Back to today</a>.</p></section>;
  return (
    <>
      <section class="hero">
        {a ? <>
          <p class="kicker">{[a.ski_region !== "other" ? a.ski_region : null, a.country_name].filter(Boolean).join(" · ")}{a.is_lost ? " · lost ski area" : ""}</p>
          <h1>{a.name}</h1>
          <p class="dek">{placeLine(a)}{a.full_name !== a.name ? <span class="small"> (also {a.full_name.split(",").map((s: string) => s.trim()).filter((s: string) => s !== a.name).slice(0, 2).join(", ")})</span> : null}</p>
          <div class="stats">
            {ok(a.vertical_m) ? <Stat v={num("elev", toU("elev", a.vertical_m))} unit={unit("elev")} label="vertical" /> : null}
            {ok(a.summit_m) ? <Stat v={num("elev", toU("elev", a.summit_m))} unit={unit("elev")} label="summit" /> : null}
            {ok(a.base_m) ? <Stat v={num("elev", toU("elev", a.base_m))} unit={unit("elev")} label="base" /> : null}
            {ok(a.run_km) ? <Stat v={fmt.int(toU("dist", a.run_km))} unit={unit("dist")} label={`of runs, ${fmt.int(a.n_runs)} in all`} /> : null}
            {ok(a.n_lifts) ? <Stat v={fmt.int(a.n_lifts)} label="lifts" /> : null}
          </div>
        </> : <div class="skel" style={{ height: "180px" }} />}
      </section>

      {a ? <SnowNow a={a} /> : null}
      {a ? <Fingerprint a={a} params={params} atlas={atlas.rows} /> : null}
      {a ? <Runs a={a} /> : null}
      {a ? <SnowHistory a={a} /> : null}

      <Sources items={[{ name: "OpenSkiMap (OpenStreetMap contributors, ODbL)", through: ski.rows[0]?.osm_as_of }, { name: "Wikidata (CC0)" }, ...(snow.rows[0] ? [{ name: sourceName(snow.rows[0]), through: snow.rows[0].as_of }, ...(snow.rows[0].provisional ? [{ name: "ECMWF IFS open data (CC BY 4.0), via Open-Meteo, for the provisional days" }] : []), ...(a?.hemisphere !== "south" ? [{ name: "NOAA IMS satellite snow map" }] : [])] : [])]} />
    </>
  );
}

// ---- the mountain ---------------------------------------------------------------------------------------------------
function Fingerprint({ a, params, atlas }: { a: Row; params: Record<string, string>; atlas: Row[] }) {
  const vs = params.vs ?? "";
  const other = useQuery("area_card2", { AREA2: vs }, !!vs);
  const b = vs ? other.rows[0] : null;
  const parts = runParts(a);
  const lifts = LIFTS.map(([k, n]) => ({ name: n, v: a[`lifts_${k}`] ?? 0, color: LIFT_COLOR[k] }));
  const shares = DIRS.map((d) => a[`share_${d}`] as number | null);
  const top: number = shares.reduce((bi: number, v, i) => ((v ?? 0) > (shares[bi] ?? 0) ? i : bi), 0);
  const northish = (shares[7] ?? 0) + (shares[0] ?? 0) + (shares[1] ?? 0);
  const spans = [a, ...(b ? [b] : [])].map((x, i) => ({
    id: String(x.area_id), name: x.name, base: x.base_m, summit: x.summit_m, color: i ? "var(--last)" : "var(--accent-2)",
    tip: <div><b>{x.name}</b><div>{fmt.elev(x.base_m)} to {fmt.elev(x.summit_m)}</div><div>{fmt.elev(x.vertical_m)} vertical</div></div>,
  }));
  return (
    <Chapter kicker="The mountain" title="Its terrain" dek="Where the lifts start and stop, how the runs split by difficulty in this area's own colours, how you get up, and which way the slopes face.">
      <div class="split">
        <div>
          <h4>Base to summit{b ? `, beside ${b.name}` : ""}</h4>
          {ok(a.base_m) ? <BaseSummit spans={spans} label="Base to summit" h={300} /> : <p class="empty">No elevations are mapped for this area yet.</p>}
          <div style={{ marginTop: "10px" }}>
            {b ? <p class="small">Comparing with <a href={href(["area", String(b.area_id)])}>{b.name}</a>. <button class="btn" onClick={() => setParams({ vs: null })}>Clear</button></p>
              : <><p class="small" style={{ margin: "0 0 6px" }}>Compare with another ski area on the same elevation axis:</p>
                <AreaSearch rows={atlas.filter((x) => !x.is_lost && String(x.area_id) !== String(a.area_id))} placeholder="Compare with..." onPick={(v) => setParams({ vs: v })} /></>}
          </div>
          {b ? <CompareTable a={a} b={b} /> : null}
        </div>
        <div>
          {parts.length ? <>
            <h4>Runs by difficulty</h4>
            <p class="small" style={{ margin: "2px 0 8px" }}>{fmt.int(toU("dist", a.run_km))} {unit("dist")} of downhill runs, in the {CONV_NAME[conv(a.convention)]} colours.</p>
            <ShareBar parts={parts.map((p) => ({ name: p.name, v: toU("dist", p.v), color: p.color }))} label="Run length by difficulty" unit={` ${unit("dist")}`} />
            <div class="legend">
              {parts.map((p) => <span class="diff"><i class={shape(a.convention, p.key)} style={{ background: p.color }} />{p.short} <span class="tiny">{DIFF_NAME[p.key].toLowerCase()}, {fmt.dist(p.v, 1)}</span></span>)}
            </div>
          </> : <p class="empty">No runs are mapped for this area.</p>}
          {a.n_lifts ? <>
            <h4 style={{ marginTop: "22px" }}>How you get up</h4>
            <p class="small" style={{ margin: "2px 0 8px" }}>{fmt.int(a.n_lifts)} lifts, {fmt.dist(a.lift_km)} of cable and track{ok(a.longest_lift_m) ? `; the longest runs ${fmt.dist(a.longest_lift_m / 1000)}` : ""}.</p>
            <ShareBar parts={lifts} label="Lifts by kind" />
            <Legend items={lifts.filter((l) => l.v > 0).map((l) => ({ color: l.color, label: `${l.name} ${l.v}` }))} />
          </> : null}
          {shares.some((v) => ok(v) && v > 0) ? (
            <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 200px) minmax(0, 1fr)", gap: "16px", alignItems: "center", marginTop: "22px" }}>
              <AspectRose shares={shares} label="Which way the runs face" size={200} />
              <div>
                <h4>Which way it faces</h4>
                <p class="small">Most run length faces {DIR_WORD[top]}. {fmt.pct(northish)} faces north, northeast or northwest{a.hemisphere === "south" ? ", the sunny side south of the equator" : ", the shady side that holds snow longest"}.</p>
                {ok(a.lit_km) && a.lit_km > 0 ? <p class="small"><b>Night skiing:</b> {fmt.dist(a.lit_km)} of lit runs.</p> : null}
                {ok(a.snowmaking_km) && a.snowmaking_km > 0 ? <p class="small"><b>Snowmaking</b> mapped on {fmt.dist(a.snowmaking_km)}.</p> : null}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </Chapter>
  );
}

function CompareTable({ a, b }: { a: Row; b: Row }) {
  const rows: [string, (x: Row) => string][] = [
    ["Vertical", (x) => fmt.elev(x.vertical_m)], ["Base", (x) => fmt.elev(x.base_m)], ["Summit", (x) => fmt.elev(x.summit_m)],
    ["Runs", (x) => fmt.dist(x.run_km, 0)], ["Lifts", (x) => fmt.int(x.n_lifts)],
    ["Advanced and expert", (x) => fmt.dist((x.km_advanced ?? 0) + (x.km_expert ?? 0), 0)],
  ];
  return (
    <table class="table" style={{ marginTop: "14px" }}>
      <thead><tr><th></th><th class="r">{a.name}</th><th class="r">{b.name}</th></tr></thead>
      <tbody>{rows.map(([k, f]) => <tr><td>{k}</td><td class="r">{f(a)}</td><td class="r">{f(b)}</td></tr>)}</tbody>
    </table>
  );
}

// ---- notable runs ---------------------------------------------------------------------------------------------------
function Runs({ a }: { a: Row }) {
  const runs = useQuery("area_runs", { AREA: String(a.area_id) });
  const prof = useQuery("area_profiles", { AREA: String(a.area_id) });
  const byRun = useMemo(() => {
    const m = new Map<string, { d: number; e: number }[]>();
    for (const r of prof.rows) { const k = String(r.run_id); if (!m.has(k)) m.set(k, []); m.get(k)!.push({ d: r.distance_m, e: r.elev_m }); }
    return m;
  }, [prof.rows]);
  if (runs.status === "ok" && !runs.rows.length) return null;
  if (runs.status === "pending") return null;
  const pick = (role: string) => runs.rows.find((r) => String(r.role ?? "").includes(role));
  const descent = pick("biggest descent");
  const steep = pick("steepest");
  const picks = [descent ? { r: descent, title: "The biggest descent" } : null, steep && steep.run_id !== descent?.run_id ? { r: steep, title: "The steepest run" } : null].filter(Boolean) as { r: Row; title: string }[];
  if (runs.status === "ok" && !picks.length) return null;
  const lo = Math.min(...picks.flatMap((p) => (byRun.get(String(p.r.run_id)) ?? []).map((x) => x.e)));
  const hi = Math.max(...picks.flatMap((p) => (byRun.get(String(p.r.run_id)) ?? []).map((x) => x.e)));
  const far = Math.max(...picks.flatMap((p) => (byRun.get(String(p.r.run_id)) ?? []).map((x) => x.d)));
  return (
    <Chapter kicker={picks.length > 1 ? "Two runs" : "One run"} title={picks.length > 1 ? "The biggest drop, and the steepest run" : picks[0]?.title ?? "Notable runs"} dek={picks.length > 1 ? "Each run's profile from top to bottom, from the map's lines and a terrain model. Both are drawn on one scale, so the steeper line is the steeper run." : "The run's profile from top to bottom, from the map's lines and a terrain model."}>
      <Load q={runs} h={200} soon="">
        {() => (
          <div class="split even">
            {picks.map(({ r, title }) => {
              const l = local(r.convention, r.difficulty ?? "unrated");
              const pts = byRun.get(String(r.run_id)) ?? [];
              return (
                <div>
                  <h4>{title}</h4>
                  <h3 style={{ marginTop: "4px" }}>{r.name || "Unnamed run"} <span class="diff small"><i class={shape(r.convention, r.difficulty ?? "")} style={{ background: l.colour }} />{l.name}</span></h3>
                  <p class="small" style={{ margin: "4px 0 8px" }}>{fmt.dist(r.length_m / 1000)} long, drops {fmt.elev(r.descent_m)}, average pitch {fmt.deg(r.avg_pitch_deg)} ({fmt.int(r.avg_pitch_pct)}%){ok(r.max_pitch_pct) ? `, steepest stretch ${fmt.int(r.max_pitch_pct)}%` : ""}.</p>
                  {pts.length > 2 ? <Profile pts={pts} label={`Profile of ${r.name || "the run"}`} color={l.colour === "var(--black)" ? "var(--ink-2)" : l.colour} yDomain={[lo, hi]} dMax={picks.length > 1 ? far : undefined} /> : <p class="empty">No profile for this run.</p>}
                </div>
              );
            })}
          </div>
        )}
      </Load>
    </Chapter>
  );
}

// ---- the snow -------------------------------------------------------------------------------------------------------
// Each area reads its snow one of five ways (area_now.snow_source): a station near the lifts, or below them
// (below_lifts); the University of Arizona's 4 km snow model (US); Snowline's mountain snow model, run at the area's
// mid height and kept only where it beat the raw weather model on stations it was not tuned on (mountain_model); the
// raw ERA5-Land cell's own snow where that checked better (era5_checked); or, where nothing checked out, only where
// this season sits against the area's own past winters (relative_only: no depths, no base odds). A check counts for an
// area only with 3 or more of its region's held-out stations within 200 km (check_stations).
const isModel = (n?: Row) => n?.snow_source === "mountain_model";
const isRelative = (n?: Row) => n?.snow_source === "relative_only";
/** GeoSphere Austria's SNOWGRID points are a snow model, not a measurement. */
export const isSnowgrid = (n?: Row) => n?.snow_source === "station" && n?.station_source === "snowgrid";
/** How a model was checked: "checked against 12 measuring stations within 120 mi that it was not tuned on". */
const checkedLine = (n: Row) => (ok(n.check_stations) ? `checked against ${fmt.int(n.check_stations)} measuring stations within ${th("dist", 200)} that it was not tuned on` : "checked against measuring stations nearby that it was not tuned on");
const regionName = (g: string) => (g.startsWith("other ") ? `the rest of ${g.slice(6)}` : g.startsWith("Western") || g.startsWith("Eastern") ? `the ${g}` : g);
/** Why an area shows no depths: one plain line. Only where the check ran and failed is the model said to be off. */
function relativeWhy(n: Row) {
  if (n.gate_basis === "region_failed" && ok(n.gate_n))
    return `Checked against ${fmt.int(n.gate_n)} measuring stations in ${regionName(n.gate_region)}, neither the weather model nor Snowline's mountain snow model came close enough on depth, and no station near the area has a long enough record. So this page shows only where this season sits against the area's own past winters.`;
  return "No measuring station near this area checks the snow models, so their depths here could be right or badly wrong. This page shows only where this season sits against the area's own past winters.";
}
function sourceName(n: Row) {
  if (isSnowgrid(n)) return `${n.station_name}, GeoSphere Austria's SNOWGRID snow model`;
  if (n.snow_source === "station") return `${n.station_name}, ${netName(n.station_source)}`;
  if (n.snow_source === "ua_swe") return `University of Arizona daily ${th("dist", 4)} snow (UA SWE)`;
  if (isModel(n)) return "Snowline's mountain snow model, on ERA5 and ERA5-Land weather (Copernicus Climate Change Service), via Open-Meteo";
  return "ERA5-Land (Copernicus Climate Change Service), via Open-Meteo";
}
function sourceLine(n: Row) {
  if (isSnowgrid(n)) return <>from GeoSphere Austria's SNOWGRID snow model at its point {n.station_name}, at {fmt.elev(n.station_elev_m)} (a model run from Austria's station network, not a measurement)</>;
  if (n.snow_source === "station") return <>from {n.station_name}, a {netName(n.station_source)} {fmt.dist(n.distance_km, 0)} away, {n.below_lifts ? "below the lifts " : ""}at {fmt.elev(n.station_elev_m)}</>;
  if (n.snow_source === "ua_swe") return <>from the University of Arizona's snow model for the {th("dist", 4)} square around the area (no measuring station with a long enough record sits close enough)</>;
  if (isModel(n)) return <>from a snow model run at mid-mountain, {fmt.elev(n.model_height_m ?? n.station_elev_m)}, on the weather of the {th("dist", 9)} ERA5-Land cell around the area, {checkedLine(n)}</>;
  if (n.snow_source === "era5_checked") return <>from the {th("dist", 9)} weather model's own snow (ERA5-Land's cell around the area, at about {fmt.elev(n.station_elev_m)}), {checkedLine(n)}</>;
  return <>from a source Snowline could not name</>;
}
const PROVISIONAL = "provisional, from ECMWF's forecast model; replaced when the reanalysis arrives";

/** Where today sits, in words: "well below normal" to "well above normal". */
const normalWord = (p: number) => (p < 10 ? "well below normal" : p < 40 ? "below normal" : p <= 60 ? "about normal" : p <= 90 ? "above normal" : "well above normal");

function SnowNow({ a }: { a: Row }) {
  const q = useQuery("area_now_one", { AREA: String(a.area_id) });
  const ims = useQuery("ims_now_one", { AREA: String(a.area_id) });
  const n = q.rows[0];
  const sat = ims.rows[0];
  // the satellite square sits at the area's map point, often its base village: in a deep valley it can stay bare while
  // the lifts above hold a base, so say so when the two disagree
  const hasBase = n && ok(n.value) && (n.unit === "mm" ? n.value >= 100 : n.value >= 30);
  const satLine = sat && sat.snow_today != null
    ? <>Satellites (NOAA's daily snow map, {th("dist", 4)} squares) {sat.snow_today ? "see snow" : "see no snow"} on the square at the area's map point on {fmt.day(sat.as_of)}{ok(sat.days_seen) && sat.days_seen > 0 ? `, and saw snow on ${fmt.int(sat.days_snow)} of ${fmt.int(sat.days_seen)} days since 1 October` : ""}.{!sat.snow_today && hasBase ? " That square is often the base village, which in a deep valley stays bare longer than the slopes above it." : ""}</> : null;
  const drv = useQuery("area_driver_one", { AREA: String(a.area_id) }).rows[0];
  // a station area whose station has not reported for two weeks has no row in area_now: say so rather than say nothing
  const silent = !n && q.status === "ok" && drv && drv.snow_source === "station" ? <>No reading from {drv.station_name} in the last two weeks. The normals and odds below rest on its past seasons.</> : null;
  if (!n && !satLine && !silent) return null;
  const relative = isRelative(n);
  const rank = n && ok(n.percentile) && (n.n_seasons ?? 0) >= 10 ? rankWords(n.percentile, n.n_seasons) : "";
  const amount = n && ok(n.value) ? `${n.unit === "mm" ? fmt.water(n.value) : fmt.depth(n.value)} ${n.unit === "mm" ? "of snow water" : "of snow"}` : "";
  return (
    <div class="card" style={{ marginTop: "8px" }}>
      {n ? <div style={{ display: "flex", gap: "14px", alignItems: "center", flexWrap: "wrap" }}>
        <span class="sw" style={{ background: pctileColor(n.percentile), width: "16px", height: "16px", borderRadius: "8px" }} />
        {relative
          ? <span style={{ fontFamily: "var(--cond)", fontSize: "20px" }}>Snow on {fmt.day(n.as_of)}: <b>{rank ? `${normalWord(n.percentile)}, ${rank}` : "no ranking against past winters"}</b></span>
          : <span style={{ fontFamily: "var(--cond)", fontSize: "20px" }}>
            <b>{amount}</b> on {fmt.day(n.as_of)}
            {realNormal(n) && ok(n.pct_of_median) ? <>, <b>{fmt.pct0(n.pct_of_median)}</b> of normal for the date</> : null}
            {rank ? <>: {rank}</> : null}
          </span>}
      </div> : null}
      {n ? <p class="small" style={{ margin: "6px 0 0" }}>{relative
        ? <>{relativeWhy(n)} The ranking reads ERA5-Land's {th("dist", 9)} cell around the area against its own 1991-2020 winters.</>
        : <>{n.snow_source === "station" && !isSnowgrid(n) ? "Measured" : "Read"} {sourceLine(n)}.{n.provisional ? ` The reading for ${fmt.day(n.as_of)} is ${PROVISIONAL}.` : ""}{ok(n.last_season_value) ? ` On the same date last season: ${n.unit === "mm" ? fmt.water(n.last_season_value) : fmt.depth(n.last_season_value)}.` : ""}{n.unit === "mm" ? ` Snow water is how much water the snowpack holds; about ${th("depth", 10)} of settled snow holds ${fmt.water(30)}.` : ""}</>}</p> : null}
      {silent ? <p style={{ fontFamily: "var(--cond)", fontSize: "18px", margin: 0 }}>{silent}</p> : null}
      {satLine ? <p class="small" style={{ margin: "4px 0 0" }}>{satLine}</p> : null}
    </div>
  );
}

function SnowHistory({ a }: { a: Row }) {
  const g = { AREA: String(a.area_id) };
  const nowQ = useQuery("area_now_one", g);
  const curve = useQuery("area_curve", g);
  const clim = useQuery("area_clim", g);
  const odds = useQuery("area_odds", g);
  const stripes = useQuery("area_stripes", g);
  const analogs = useQuery("area_analogs", g);
  const stations = useQuery("area_stations", g);
  const drv = useQuery("area_driver_one", g).rows[0];
  const n = nowQ.rows[0];
  const hemi = a.hemisphere === "south" ? "south" : "north";
  const td = todayDos(today(), hemi);
  const unit = (clim.rows[0]?.measure ?? n?.measure) === "swe" ? "mm" : "cm";
  const curNow: Pt[] = curve.rows.filter((r) => r.season === td.season).map((r) => ({ dos: r.dos, v: r.value }));
  const curLast: Pt[] = curve.rows.filter((r) => r.season === td.season - 1).map((r) => ({ dos: r.dos, v: r.value }));
  const from = hemi === "south" ? 90 : 61, to = hemi === "south" ? 300 : 335;
  const provFrom = curve.rows.filter((r) => r.season === td.season && r.provisional).reduce((m: number | null, r) => (m == null || r.dos < m ? r.dos : m), null);
  if (isRelative(n))
    return (
      <>
        <Chapter kicker="The snow" title="Against its own normal only" dek="No depths, no chance of a good base and no season length for this area, only where each day sits among its own past winters.">
          <p class="small" style={{ maxWidth: "62ch" }}>Without a check, a depth or a chance of a good base here could be badly wrong, so the page leaves them out. The stations below are the ones near the area; none has a long enough record to stand in.</p>
        </Chapter>
        {odds.rows.some((r) => ok(r.p_powder)) ? <PowderOnly rows={odds.rows} hemi={hemi} from={from} to={to} td={td} /> : null}
        <Stations n={n ?? drv} q={stations} />
      </>
    );
  if (clim.status === "ok" && !clim.rows.length && stations.status !== "loading")
    return (
      <Chapter kicker="The snow" title="No snow record for this area" dek={a.is_lost ? "This ski area has closed. Snowline keeps snow records for operating areas only." : "No measuring station with a long enough record sits close to this area, and no snow model covers it."}>
        {stations.rows.length ? <p class="small" style={{ marginTop: "10px" }}>Nearby stations without a 1991-2020 normal: {stations.rows.map((r) => r.name).join(", ")}.</p> : null}
      </Chapter>
    );
  return (
    <>
      <Chapter kicker="The snow" title="This season against every season" dek={n ? <>{unit === "mm" ? "Snow water" : "Snow on the ground"} each day {sourceLine(n)}. The shaded fan holds the 1991-2020 winters; the dotted lines are the lowest and highest on record.</> : "This season's snow on the ground, inside the fan of every winter on record."}>
        <Load q={clim} h={300} soon="This season's curve inside the history fan, from the best nearby station or the area's ERA5-Land grid cell.">
          {(rows) => <FanChart clim={rows as any} now={curNow} last={curLast} unit={unit} hemi={hemi} from={from} to={to} provisionalFrom={provFrom}
            label={`Snow ${unit === "mm" ? "water" : "depth"} this season against the history fan`} seasonLabel={fmt.season(td.season)} lastLabel={fmt.season(td.season - 1)} />}
        </Load>
      </Chapter>

      <Chapter kicker="Similar seasons" title="Seasons that started like this one" dek="The five past winters closest to this one so far, day by day, and how each of them ended.">
        <Load q={analogs} h={180} soon="The five past seasons that started most like this one, and how they ended.">
          {(rows) => (
            <table class="table">
              <thead><tr><th>Season</th><th class="r">Peak</th><th class="r">Peak on</th><th class="r">Melted out</th><th class="r">How close</th></tr></thead>
              <tbody>{rows.map((r) => <tr><td>{fmt.season(r.season)}</td><td class="r">{unit === "mm" ? fmt.water(r.peak) : fmt.depth(r.peak)}</td><td class="r">{r.peak_date ? fmt.day(r.peak_date) : ""}</td><td class="r">{r.melt_out ? fmt.day(r.melt_out) : "not recorded"}</td><td class="r">{unit === "mm" ? fmt.water(r.rmse) : fmt.depth(r.rmse)} apart</td></tr>)}</tbody>
            </table>
          )}
        </Load>
        <p class="note">A slow start is a weak signal: see <a href={href(["season"])}>how often a slow December ends in a poor April</a>.</p>
      </Chapter>

      <Chapter kicker="When to book" title="The chance of a good base, and of a powder day, by week" dek={`Each week's share of past seasons with a skiable base (${unit === "mm" ? `${th("water", 200)} of snow water, about ${th("depth", 75)} of snow` : `${th("depth", 75)} or more`}) and with at least one day of ${th("depth", 15)} or more of new snow.`}>
        <Load q={odds} h={140} soon="The weekly odds of a skiable base and of a powder day.">
          {(rows) => {
            const weeks = rows.map((r) => Number(r.week_of_season)).filter((w) => w * 7 >= from && w * 7 <= to).sort((x, y) => x - y);
            const base = new Map(rows.map((r) => [Number(r.week_of_season), r.p_base as number | null]));
            const pow = new Map(rows.map((r) => [Number(r.week_of_season), r.p_powder as number | null]));
            return <>
              <WeekCalendar weeks={weeks} hemi={hemi} todayWeek={Math.floor(td.dos / 7)} label="Weekly odds of a good base and a powder day"
                rows={[{ name: "A skiable base", values: base, edges: [0.1, 0.3, 0.5, 0.7, 0.9] }, ...(rows.some((r) => ok(r.p_powder)) ? [{ name: `At least one powder day (${th("depth", 15)} or more)`, values: pow, edges: [0.1, 0.2, 0.35, 0.5, 0.7] }] : [])]} />
              <p class="tiny">Numbers are percent. The base row rests on {fmt.int(Math.max(...rows.map((r) => r.n_seasons ?? 0)))} past seasons{unit === "mm" ? ` of snow water (${th("water", 200)} is about a ${th("depth", 75)} base)` : ""}. {(() => { const p = rows.find((r) => r.powder_source); if (!p) return n?.snow_source === "mountain_model" || n?.snow_source === "era5_checked" ? "Powder odds need a nearby station; the snow models miss heavy snowfall." : "No nearby record measures new snow, so there are no powder odds."; return p.powder_source === "station" ? `Powder odds come from ${p.powder_station}, which measures new snow (${fmt.int(Math.max(...rows.map((r) => r.n_seasons_powder ?? 0)))} seasons).` : `Powder odds come from NOAA's daily snowfall analysis at the area since 2008 (${fmt.int(Math.max(...rows.map((r) => r.n_seasons_powder ?? 0)))} seasons), an estimate from stations and radar.`; })()} The outlined week is this week.</p>
            </>;
          }}
        </Load>
      </Chapter>

      <Chapter kicker="Every winter" title="Each winter's snow season since records began" dek="One bar per season, from the day snow settled for good to the day it melted out, shaded by that season's deepest snow.">
        <Load q={stripes} h={220} soon="Snow stripes: one bar per season from snow-on to melt-out, coloured by peak.">
          {(rows) => {
            const peaks = rows.map((r) => r.peak).filter(ok).sort((x, y) => x - y);
            const q = (p: number) => peaks[Math.floor(p * (peaks.length - 1))] ?? 0;
            const edges = [q(0.15), q(0.35), q(0.55), q(0.75), q(0.9)];
            return <>
              <SnowStripes hemi={hemi} edges={edges} label="Snow stripes" rows={rows.map((r) => ({ season: r.season, on: r.on_dos, off: r.off_dos, peak: r.peak,
                tip: <div><b>{fmt.season(r.season)}</b><div>Snow settled {ok(r.on_dos) ? dosLabel(r.on_dos, hemi) : "?"}, melted out {ok(r.off_dos) ? dosLabel(r.off_dos, hemi) : "?"}</div><div>Peak {unit === "mm" ? fmt.water(r.peak) : fmt.depth(r.peak)}</div></div> }))} />
              <Legend items={[{ color: "var(--seq-2)", label: "shallow peak" }, { color: "var(--seq-4)", label: "typical" }, { color: "var(--seq-6)", label: "deep peak" }]} />
            </>;
          }}
        </Load>
      </Chapter>

      <Stations n={n ?? drv} q={stations} />
    </>
  );
}

function Stations({ n, q }: { n?: Row; q: ReturnType<typeof useQuery> }) {
  const modelWord = n?.snow_source === "ua_swe" ? `the University of Arizona's ${th("dist", 4)} snow model` : isModel(n) ? "Snowline's mountain snow model" : isRelative(n) ? "only a ranking against its own past winters" : `ERA5-Land's ${th("dist", 9)} cell`;
  return (
      <Chapter kicker="Weather stations" title="The stations nearby" dek={`Measuring stations within ${th("dist", 30)} (${th("dist", 50)} in flat country) and inside the area's elevation range, plus or minus ${th("elev", 300)}. ${n?.snow_source === "station" ? "The one marked drives this page." : `None has a long enough record to set a normal, so this page reads ${modelWord} instead.`}`}>
        <Load q={q} h={120} soon="The stations near this area, with distance and elevation difference." empty={`No measuring station is close enough; this page uses ${modelWord}.`}>
          {(rows) => (
            <table class="table">
              <thead><tr><th>Station</th><th>Network</th><th class="r">Distance</th><th class="r">Elevation</th><th class="r">Against the base</th></tr></thead>
              <tbody>{rows.map((r) => <tr><td>{r.name}{n && String(r.station_id) === String(n.station_id) ? <b> (this page)</b> : null}</td><td>{netName(r.station_source)}</td><td class="r">{fmt.dist(r.distance_km, 0)}</td><td class="r">{fmt.elev(r.elev_m)}</td><td class="r">{ok(r.delta_elev_m) ? fmt.elevSigned(r.delta_elev_m) : "on the area"}</td></tr>)}</tbody>
            </table>
          )}
        </Load>
      </Chapter>
  );
}

/** Powder odds alone, for an area read only against its own normal: they come from a station or NOAA's snowfall
 *  analysis, never from the weather model. */
function PowderOnly({ rows, hemi, from, to, td }: { rows: Row[]; hemi: "north" | "south"; from: number; to: number; td: { dos: number } }) {
  const weeks = rows.map((r) => Number(r.week_of_season)).filter((w) => w * 7 >= from && w * 7 <= to).sort((x, y) => x - y);
  const p = rows.find((r) => r.powder_source);
  return (
    <Chapter kicker="When to book" title="The chance of a powder day, by week" dek={`Each week's share of past seasons with at least one day of ${th("depth", 15)} or more of new snow. There is no chance of a good base here: that needs a depth this page cannot give.`}>
      <WeekCalendar weeks={weeks} hemi={hemi} todayWeek={Math.floor(td.dos / 7)} label="Weekly odds of a powder day"
        rows={[{ name: `At least one powder day (${th("depth", 15)} or more)`, values: new Map(rows.map((r) => [Number(r.week_of_season), r.p_powder as number | null])), edges: [0.1, 0.2, 0.35, 0.5, 0.7] }]} />
      <p class="tiny">Numbers are percent. {p?.powder_source === "station" ? `Powder odds come from ${p.powder_station}, which measures new snow` : "Powder odds come from NOAA's daily snowfall analysis at the area since 2008, an estimate from stations and radar"} ({fmt.int(Math.max(...rows.map((r) => r.n_seasons_powder ?? 0)))} seasons). The outlined week is this week.</p>
    </Chapter>
  );
}
