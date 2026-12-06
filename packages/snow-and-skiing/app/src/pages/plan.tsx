// Where to go: pick a calendar week, then a country and a state or province, and every ski area is ranked by its
// chance of a good base that week, in bands, then by its chance of a powder day. The areas load once (plan_areas)
// and each week adds only its chances (plan_week), joined, filtered and sorted in the browser like the US page. Both
// ask only for areas with 5 km of runs or more (1,820 of 4,875) unless the reader picks "Any size", since every
// other size choice is a part of that set. Every choice lives in the URL, so a plan can be shared and Back works.
import { useEffect, useMemo, useState } from "preact/hooks";
import { useQuery, type Row } from "../api";
import { DotMap, Ramp, type Dot } from "../charts";
import { fmt, ok, dosLabel, dosToDate, todayDos, MONTHS_LONG, th, units, today } from "../format";
import { href, setParams } from "../route";
import { Load, Sources, Seg } from "../ui";
import { countryName } from "./mountains";

/** Weeks 0-51 of the northern season (week 0 = 1-7 Aug); week 52 holds only 31 Jul and is left out. */
const WEEKS = Array.from({ length: 52 }, (_, w) => w);
/** The northern week holding the data's newest reading. */
const thisWeek = () => Math.floor(todayDos(today(), "north").dos / 7);
export const weekLabel = (w: number) => `week of ${dosLabel(w * 7, "north")}`;
/** The southern week holding the same days: a southern season starts on 1 Feb, 184 days after 1 Aug. */
export const southWeek = (w: number) => Math.floor(((7 * w + 3 + 184) % 365) / 7);
/** Default smallest size: 5 km (3 mi) of runs. Below it sit 63% of areas, most with two or three lifts. The cut
 *  points stay in km, in the URL too, so links keep working; under US units they read 3, 12, 30 and 60 miles. */
const DEFAULT_MIN = 5;
const SIZE_KM = [0, 5, 20, 50, 100];
const sizeLabel = (km: number, first: boolean) => (km === 0 ? "Any size" : first ? `${th("dist", km)} of runs or more` : `${th("dist", km)} or more`);
const sortOptions = (): [string, string][] => [["base", "Good base"], ["powder", "Powder day"], ["runs", units() === "us" ? "Miles of runs" : "Km of runs"], ["vertical", "Vertical"]];
const SORT_KEYS = ["base", "powder", "runs", "vertical"];
/** Bands of the chance of a good base. Chances a few points apart are the same chance in practice (a 93% hill and a
 *  91% resort both nearly always have a base), so the ranking groups them and orders each band by the chance of a
 *  powder day, then by size. The edges sit where past seasons split: most winter weeks pile up at 90% or more and
 *  under 10%, with an even spread between. */
const BANDS: { min: number; name: string; color: string; range: string }[] = [
  { min: 90, name: "Very likely", color: "var(--seq-6)", range: "90% or more" },
  { min: 70, name: "Likely", color: "var(--seq-5)", range: "70-89%" },
  { min: 40, name: "Possible", color: "var(--seq-4)", range: "40-69%" },
  { min: 10, name: "Unlikely", color: "var(--seq-2)", range: "10-39%" },
  // under 10% is grey: the palest ice step vanishes on the light map's land
  { min: 0, name: "Rarely", color: "var(--ghost)", range: "under 10%" },
];
const bandOf = (pct: number | null | undefined) => (ok(pct) ? BANDS.findIndex((b) => pct >= b.min) : -1);
const baseColor = (pct: number | null | undefined) => (ok(pct) ? BANDS[bandOf(pct)].color : "var(--ghost)");
const BASE_STEPS: [string, string][] = [...BANDS].reverse().map((b) => [b.color, `${b.name}, ${b.range}`]);
const PAGE = 50;

const place = (r: Row) => [r.admin_region, countryName(r.country)].filter(Boolean).join(", ");
const desc = (k: string) => (a: Row, b: Row) => (ok(b[k]) ? b[k] : -1) - (ok(a[k]) ? a[k] : -1);
const byBand = (a: Row, b: Row) => (bandOf(a.base_pct) < 0 ? 99 : bandOf(a.base_pct)) - (bandOf(b.base_pct) < 0 ? 99 : bandOf(b.base_pct));
const SORT_FN: Record<string, (a: Row, b: Row) => number> = {
  base: (a, b) => byBand(a, b) || desc("powder_pct")(a, b) || desc("run_km")(a, b) || desc("base_pct")(a, b),
  powder: (a, b) => desc("powder_pct")(a, b) || desc("base_pct")(a, b) || desc("run_km")(a, b),
  runs: (a, b) => desc("run_km")(a, b) || desc("base_pct")(a, b),
  vertical: (a, b) => desc("vertical_m")(a, b) || desc("base_pct")(a, b),
};

function sourceText(r: Row) {
  if (r.snow_source === "mountain_model") return <span class="pill model" title="Snowline's mountain snow model, run at mid-mountain and checked against stations in its region">Snow model</span>;
  if (r.snow_source === "era5_checked") return <span class="pill model" title={`The ${th("dist", 9)} weather model's own snow, checked against measuring stations nearby`}>Weather model, checked</span>;
  if (r.snow_source === "relative_only") return <span class="pill model" title="No measuring station nearby checks the snow models here, or the check found them too far off">No checked record</span>;
  if (r.station_source === "snowgrid") return <span class="pill model" title="GeoSphere Austria's SNOWGRID snow model, at its point on the area">SNOWGRID model{r.station_name ? `: ${r.station_name}` : ""}</span>;
  if (r.snow_source === "ua_swe") return <span class="pill model" title={`Read from the University of Arizona's ${th("dist", 4)} snow model`}>US snow model, {th("dist", 4)}</span>;
  return <>Station{r.station_name ? `: ${r.station_name}` : " nearby"}{r.below_lifts ? ", below the lifts" : ""}</>;
}
function powderFrom(r: Row) {
  if (!ok(r.powder_pct)) return "";
  if (r.powder_source === "nohrsc") return "powder from NOAA's snowfall analysis (NOHRSC)";
  if (r.powder_source === "station" && r.powder_station) return `powder from ${r.powder_station}`;
  return "";
}

export function PlanPage({ params }: { params: Record<string, string> }) {
  const wk = WEEKS.includes(Number(params.wk)) && params.wk !== "" ? Number(params.wk) : thisWeek();
  const country = params.c ?? "";
  const region = params.r ?? "";
  const min = SIZE_KM.includes(Number(params.min)) && params.min !== "" && params.min != null ? Number(params.min) : DEFAULT_MIN;
  // the areas once, and this week's chances joined on area_id; the 5 km set serves every size but "Any size"
  const floor = String(min === 0 ? 0 : DEFAULT_MIN);
  const areas = useQuery("plan_areas", { PLAN_MIN_KM: floor });
  const week = useQuery("plan_week", { PLAN_WEEK: String(wk), PLAN_MIN_KM: floor });
  const q = areas.status !== "ok" ? areas : week;
  const sort = SORT_KEYS.includes(params.sort) ? params.sort : "base";
  const measured = params.measured === "1";
  // every choice is a history entry, so Back undoes it
  const set = (patch: Record<string, string | null>) => setParams(patch);

  const all = useMemo(() => {
    if (areas.status !== "ok" || week.status !== "ok") return [];
    const by = new Map(week.rows.map((w) => [String(w.area_id), w]));
    return areas.rows.map((a) => ({ ...a, ...(by.get(String(a.area_id)) ?? { base_pct: null, powder_pct: null, n_seasons_powder: null }) }));
  }, [areas.rows, week.rows, areas.status, week.status]);
  const countries = useMemo(() => {
    const m = new Map<string, { name: string; n: number }>();
    for (const r of all) { const c = String(r.country ?? ""); if (!c) continue; const e = m.get(c) ?? { name: countryName(c), n: 0 }; e.n++; m.set(c, e); }
    return [...m].sort((a, b) => a[1].name.localeCompare(b[1].name));
  }, [all]);
  const inCountry = useMemo(() => (country ? all.filter((r) => r.country === country) : all), [all, country]);
  const regions = useMemo(() => {
    const m = new Map<string, number>();
    for (const r of inCountry) if (r.admin_region) m.set(r.admin_region, (m.get(r.admin_region) ?? 0) + 1);
    return [...m].sort((a, b) => a[0].localeCompare(b[0]));
  }, [inCountry]);
  const inPlace = useMemo(() => (region ? inCountry.filter((r) => r.admin_region === region) : inCountry), [inCountry, region]);
  const rows = useMemo(() => inPlace
    .filter((r) => (min === 0 || (ok(r.run_km) && r.run_km >= min)) && (!measured || (r.snow_source === "station" && r.station_source !== "snowgrid")))
    .sort(SORT_FN[sort]), [inPlace, min, measured, sort]);
  const [shown, setShown] = useState(PAGE);
  useEffect(() => setShown(PAGE), [wk, country, region, min, measured, sort]);

  const cName = country ? (countries.find(([c]) => c === country)?.[1].name ?? countryName(country)) : "";
  const where = region ? `${region}, ${cName}` : cName || "all countries";
  const sortWords = sort === "base" ? "chance of a good base in bands, then of a powder day, then size" : sort === "powder" ? "chance of a powder day, then of a good base" : sort === "runs" ? (units() === "us" ? "miles of runs" : "km of runs") : "vertical drop";
  const sizeWords = min === 0 ? "" : ` with ${th("dist", min)} of runs or more`;

  return (
    <>
      <section class="hero">
        <p class="kicker">Where to go</p>
        <h1>Where to ski in a given week</h1>
        <p class="dek">Pick a week and a place. Ski areas are grouped by how often past seasons had a good base that week, and within each group ranked by how often a powder day fell.</p>
      </section>

      <div class="card plan-note">
        <p>These are chances from past seasons, not a forecast. They show how often each week had snow, not what this winter will bring.</p>
        <p>Areas marked <span class="pill model">Snow model</span> are read from Snowline's mountain snow model, run at mid-mountain and checked against measuring stations in their region. Areas marked <span class="pill model">No checked record</span> have no chance of a good base: no measuring station nearby checks the snow models there (or the check found them too far off), so they sit in a last group, unranked.</p>
      </div>

      <div class="filters card plan-controls">
        <div class="ctl">
          <label for="plan-week" class="small">Week</label>
          <span class="row">
            <button type="button" class="btn" aria-label="One week earlier" disabled={wk === 0} onClick={() => set({ wk: String(wk - 1) })}>‹</button>
            <select id="plan-week" value={String(wk)} onChange={(e) => set({ wk: (e.target as HTMLSelectElement).value })}>
              {MONTHS_ORDER.map((m) => <optgroup label={MONTHS_LONG[m]}>{WEEKS.filter((w) => dosToDate(2001, w * 7).getUTCMonth() === m).map((w) => <option value={String(w)}>{weekLabel(w)}{w === thisWeek() ? " (this week)" : ""}</option>)}</optgroup>)}
            </select>
            <button type="button" class="btn" aria-label="One week later" disabled={wk === WEEKS.length - 1} onClick={() => set({ wk: String(wk + 1) })}>›</button>
          </span>
        </div>
        <div class="ctl">
          <label for="plan-country" class="small">Country</label>
          <select id="plan-country" value={country} onChange={(e) => set({ c: (e.target as HTMLSelectElement).value || null, r: null })}>
            <option value="">All countries</option>
            {country && !countries.some(([c]) => c === country) ? <option value={country}>{cName}</option> : null}
            {countries.map(([c, v]) => <option value={c}>{v.name} ({fmt.int(v.n)})</option>)}
          </select>
        </div>
        <div class="ctl">
          <label for="plan-region" class="small">State or province</label>
          <select id="plan-region" value={region} disabled={!country} onChange={(e) => set({ r: (e.target as HTMLSelectElement).value || null })}>
            <option value="">{country ? `All of ${cName}` : "Pick a country first"}</option>
            {regions.map(([g, n]) => <option value={g}>{g} ({fmt.int(n)})</option>)}
          </select>
        </div>
        <div class="ctl wide">
          <span class="small">Size</span>
          <Seg label="Smallest size" value={String(min)} options={SIZE_KM.map((k, i) => [String(k), sizeLabel(k, i === 1)] as [string, string])} onChange={(v) => set({ min: Number(v) === DEFAULT_MIN ? null : v })} />
        </div>
        <div class="ctl wide">
          <span class="small">Sort by</span>
          <Seg label="Sort by" value={sort} options={sortOptions()} onChange={(v) => set({ sort: v === "base" ? null : v })} />
        </div>
        <label class="small ctl-check"><input type="checkbox" checked={measured} onChange={(e) => set({ measured: (e.target as HTMLInputElement).checked ? "1" : null })} /> Measured snow only (hide areas read from a model, SNOWGRID's included)</label>
      </div>

      <Load q={q} h={600} soon="">
        {() => (
          <div class="plan-split">
            <div class="plan-list">
              <p class="small" aria-live="polite" style={{ margin: "0 0 4px" }}>
                <b>{fmt.int(rows.length)}</b> {rows.length === 1 ? "area" : "areas"} in {where}{sizeWords}{measured ? ", measured snow only" : ""}, {weekLabel(wk)}, ranked by {sortWords}.
                {rows.length > shown ? ` Showing the first ${fmt.int(shown)}.` : ""}
              </p>
              <Notes rows={rows} wk={wk} country={country} known={!country || countries.some(([c]) => c === country)} cName={cName} region={region} min={min} measured={measured} />
              {rows.length ? <>
                <p class="tiny" style={{ margin: "0 0 6px" }}>Good base: the share of days that week, over past seasons, with {th("depth", 75)} or more on the ground ({th("water", 200)} of snow water where only that is measured). Powder day: the share of past seasons with a day of {th("depth", 15)} or more of new snow that week.{sort === "base" ? " Chances a few points apart are the same in practice, so areas are grouped in bands and each band is ranked by the chance of a powder day (areas with no powder record last), then by size." : ""}</p>
                <div class="planhead" aria-hidden="true"><span /><span>Ski area</span><span>Good base</span><span>Powder day</span><span>Size</span><span>Snow record</span></div>
                <ol class="planlist">
                  {rows.slice(0, shown).map((r, i) => {
                    const b = bandOf(r.base_pct);
                    const head = sort === "base" && (i === 0 || bandOf(rows[i - 1].base_pct) !== b);
                    const band = b >= 0
                      ? <li class="band" aria-hidden="true"><span class="sw" style={{ background: BANDS[b].color }} />{BANDS[b].name}<span class="sub">a good base in {BANDS[b].range} of past seasons</span></li>
                      : <li class="band" aria-hidden="true"><span class="sw" style={{ background: "var(--ghost)" }} />No odds for this area<span class="sub">no chance of a good base on record for this week, mostly where no station checks the snow models ("No checked record"); listed by powder chance, then size</span></li>;
                    return <>{head ? band : null}<PlanRow r={r} i={i} ranked={sort !== "base" || b >= 0} /></>;
                  })}
                </ol>
                {rows.length > shown ? <button type="button" class="btn" style={{ marginTop: "12px" }} onClick={() => setShown((s) => s + PAGE)}>Show {fmt.int(Math.min(PAGE, rows.length - shown))} more</button> : null}
              </> : null}
            </div>
            <div class="plan-map">
              <h3>The same areas on a map</h3>
              <p class="small" style={{ margin: "4px 0 8px" }}>Coloured by the chance of a good base in the {weekLabel(wk)}, sized by {units() === "us" ? "miles" : "km"} of runs. Tap a dot to open the area.</p>
              <PlanMap rows={rows} world={!country} country={country} />
              <Ramp title="Chance of a good base:" steps={BASE_STEPS} lo="under 10%" hi="90% or more" />
            </div>
          </div>
        )}
      </Load>

      <Sources items={[{ name: "OpenSkiMap (OpenStreetMap contributors, ODbL)" }, { name: "national snow networks, NOAA's snowfall analysis, the University of Arizona snow model and Snowline's mountain snow model on ERA5 and ERA5-Land (see About)" }]} />
    </>
  );
}

/** Months in season order (August first), for the week picker's groups. */
const MONTHS_ORDER = [7, 8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 6];

function PlanRow({ r, i, ranked }: { r: Row; i: number; ranked: boolean }) {
  const from = powderFrom(r);
  return (
    <li>
      <span class="rk">{ranked ? i + 1 : ""}</span>
      <div class="who">
        <a href={href(["area", String(r.area_id)])}>{r.name}</a>
        <span class="sub">{place(r)}{r.part_of_name ? `; part of ${r.part_of_name}` : ""}</span>
      </div>
      <div class="v base">
        <span class="sw" style={{ background: baseColor(r.base_pct) }} />
        {ok(r.base_pct) ? <b>{fmt.pct0(r.base_pct)}</b> : <b aria-label="no base record">–</b>}
        <span class="sub"><span class="lab">good base, </span>{ok(r.base_pct) ? BANDS[bandOf(r.base_pct)].name.toLowerCase() : r.snow_source === "relative_only" ? "no odds" : "no record"}{r.swe ? `; ${th("water", 200)} of snow water` : ""}</span>
      </div>
      <div class="v pow">
        {ok(r.powder_pct) ? <b>{fmt.pct0(r.powder_pct)}</b> : <b aria-label="no powder record">–</b>}
        <span class="sub">{ok(r.powder_pct) ? <><span class="lab">powder day, </span>{th("depth", 15)} new</> : "no powder record"}</span>
      </div>
      <div class="size">
        {ok(r.run_km) ? `${fmt.dist(r.run_km, 0)} of runs` : "runs not mapped"}
        <span class="sub">{ok(r.vertical_m) ? `${fmt.elev(r.vertical_m)} vertical` : ""}</span>
      </div>
      <div class="src">
        {sourceText(r)}
        <span class="sub">{ok(r.n_seasons) ? `${fmt.int(r.n_seasons)} seasons` : ""}{from ? `; ${from}${ok(r.n_seasons_powder) ? `, ${fmt.int(r.n_seasons_powder)} seasons` : ""}` : ""}</span>
      </div>
    </li>
  );
}

function PlanMap({ rows, world, country }: { rows: Row[]; world: boolean; country: string }) {
  const dots: Dot[] = useMemo(() => rows.filter((r) => ok(r.lat) && ok(r.lon)).map((r) => ({
    id: String(r.area_id), lon: r.lon, lat: r.lat,
    r: ok(r.run_km) ? Math.max(2, Math.min(7, Math.sqrt(r.run_km) / 1.6)) : 2,
    color: baseColor(r.base_pct), hollow: !ok(r.base_pct),
    tip: <div><b>{r.name}</b><div class="t">{place(r)}</div><div>Good base: {ok(r.base_pct) ? `${fmt.pct0(r.base_pct)}, ${BANDS[bandOf(r.base_pct)].name.toLowerCase()}` : r.snow_source === "relative_only" ? "no odds (no checked record)" : "no record"}; powder day: {ok(r.powder_pct) ? fmt.pct0(r.powder_pct) : "no record"}</div><div class="t">{r.snow_source === "station" ? (r.below_lifts ? "Measured at a station below the lifts" : "Measured at a station") : r.snow_source === "relative_only" ? "No checked record" : "Read from a model"}{ok(r.n_seasons) ? `, ${fmt.int(r.n_seasons)} seasons` : ""}</div></div>,
  })), [rows, units()]);
  if (!dots.length) return <p class="empty">No areas to map.</p>;
  return <DotMap dots={dots} view={world ? "world" : "fit"} detail={country || undefined} label="Map of the listed ski areas coloured by the chance of a good base" onPick={(id) => { location.hash = href(["area", id]); }} />;
}

/** The edge states: an unknown country, everything filtered out, and a week in that hemisphere's summer. */
function Notes({ rows, wk, country, known, cName, region, min, measured }: { rows: Row[]; wk: number; country: string; known: boolean; cName: string; region: string; min: number; measured: boolean }) {
  if (country && !known)
    return (
      <div class="card plan-empty">
        <b>{min > 0 ? `No ski areas in ${cName} with ${th("dist", DEFAULT_MIN)} of runs or more have a snow record.` : `No ski areas with a snow record in ${cName}.`}</b>{" "}
        {min > 0 ? <button type="button" class="btn" onClick={() => setParams({ min: "0" })}>Show every size</button> : null}{" "}
        <button type="button" class="btn" onClick={() => setParams({ c: null, r: null })}>Show all countries</button>
      </div>
    );
  if (!rows.length)
    return (
      <div class="card plan-empty">
        <b>No area here passes these filters.</b>{" "}
        {min > 0 ? <button type="button" class="btn" onClick={() => setParams({ min: "0" })}>Show every size</button> : null}{" "}
        {measured ? <button type="button" class="btn" onClick={() => setParams({ measured: null })}>Include model areas</button> : null}{" "}
        {region ? <button type="button" class="btn" onClick={() => setParams({ r: null })}>All of {cName}</button> : null}
      </div>
    );
  const rated = rows.filter((r) => ok(r.base_pct));
  if (!rated.length && rows.every((r) => r.snow_source === "relative_only"))
    return <p class="small plan-summer">No area here has a chance of a good base to rank: no measuring station checks the snow models in these mountains. Each area's page shows where this season sits against its own past winters.</p>;
  const best = rated.length ? Math.max(...rated.map((r) => r.base_pct)) : 0;
  if (best >= 5) return null;
  const south = rows.every((r) => r.south), north = rows.every((r) => !r.south);
  return (
    <p class="small plan-summer">
      {south ? `The ${weekLabel(wk)} falls in the southern summer, when no area here has held a good base. Southern seasons run from about June to October.`
        : north ? `The ${weekLabel(wk)} falls in the northern summer, when no area here has held a good base. Try a week from December to April.`
        : `No area here has held a good base in the ${weekLabel(wk)}.`}{rated.length < rows.length ? " Areas with no record for the week are listed last." : ""}
    </p>
  );
}
