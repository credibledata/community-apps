// The mountains (the atlas): every ski area alive and lost; what a black run really means; the vertical ladder; how
// the world gets uphill; the hall of fame; night skiing; where the snow is deepest and lightest.
import { useMemo } from "preact/hooks";
import { useQuery, type Row } from "../api";
import { DotMap, Legend, Profile, RankedDots, ShareBar, HBars, type Dot } from "../charts";
import { fmt, ok, th, num, toU, unit, units } from "../format";
import { href } from "../route";
import { Chapter, Load, Sources, Stat, Seg } from "../ui";
import { setParams } from "../route";
import { CONV_NAME, DIFF_NAME, LIFTS, LIFT_COLOR, colourVar, conv, shape } from "../ski";

const names = new Intl.DisplayNames(["en"], { type: "region" });
export const countryName = (iso: string) => { try { return names.of(iso) ?? iso; } catch { return iso; } };

export function MountainsPage({ params }: { params: Record<string, string> }) {
  const atlas = useQuery("atlas_areas");
  const meta = useQuery("ski_meta");
  const m = meta.rows[0];
  const show = params.show === "lost" ? "lost" : params.show === "living" ? "living" : "all";
  const dots: Dot[] = useMemo(() => atlas.rows.filter((a) => ok(a.lat) && ok(a.lon) && (show === "all" || (show === "lost") === !!a.is_lost)).map((a) => ({
    id: String(a.area_id), lon: a.lon, lat: a.lat,
    r: a.is_lost ? 1.8 : ok(a.vertical_m) ? Math.max(1.5, Math.min(5.5, Math.sqrt(a.vertical_m) / 8)) : 1.5,
    color: a.is_lost ? "var(--less-2)" : "var(--accent-2)",
    tip: <div><b>{a.name}</b><div class="t">{[a.ski_region !== "other" ? a.ski_region : null, a.country_name].filter(Boolean).join(", ")}</div>
      <div>{a.is_lost ? "Lost: closed or abandoned" : "Operating"}{ok(a.vertical_m) ? `, ${fmt.elev(a.vertical_m)} vertical` : ""}</div>{ok(a.base_m) ? <div>{fmt.elev(a.base_m)} to {fmt.elev(a.summit_m)}</div> : null}</div>,
  })), [atlas.rows, show, units()]);
  return (
    <>
      <section class="hero">
        <p class="kicker">The atlas</p>
        <h1>The mountains</h1>
        <p class="dek">Every ski area on the map, the ones still turning and the ones that closed. What the colours of a run really mean, how high the lifts go, and how the world gets uphill.</p>
        {m ? <div class="stats">
          <Stat v={fmt.int(m.operating)} label="operating ski areas" />
          <Stat v={fmt.int(m.lost)} label="lost ski areas" />
          <Stat v={fmt.int(toU("dist", m.total_run_km))} unit={unit("dist")} label="of mapped downhill runs" />
        </div> : null}
      </section>

      <Chapter kicker="Open and closed" title="Ski areas still open, and those that closed" dek="Blue dots are operating ski areas, sized by vertical. Amber dots are areas that closed and were abandoned or left unused, as mapped by volunteers. Tap a dot to open its page.">
        <div style={{ marginBottom: "10px" }}><Seg label="Show" value={show} options={[["all", "All"], ["living", "Operating"], ["lost", "Lost"]]} onChange={(v) => setParams({ show: v === "all" ? null : v }, true)} /></div>
        <Load q={atlas} h={480} soon="">
          {() => <DotMap dots={dots} view="world" label="Map of ski areas alive and lost" onPick={(id) => { location.hash = href(["area", id]); }} />}
        </Load>
        <Legend items={[{ color: "var(--accent-2)", label: "Operating", kind: "dot" }, { color: "var(--less-2)", label: "Lost", kind: "dot" }]} />
        <AliveLost />
      </Chapter>

      <Chapter kicker="Difficulty" title="What does a black run really mean?" dek={`The average pitch of runs over ${th("elev", 300)} long, by difficulty, in the colours each part of the world uses. The dot is the median run; the bar holds the middle half. A North American black diamond is about as steep as a European black.`}>
        <Pitch />
      </Chapter>

      <Chapter kicker="Vertical" title="Vertical drop, area by area" dek="The forty biggest drops from top lift to bottom lift. Each bar runs from base to summit on one elevation scale.">
        <Ladder />
      </Chapter>

      <Chapter kicker="Lifts" title="Lifts by type" dek="Lifts by kind in each country with at least 100 lifts. Drag lifts still outnumber chairs in much of Europe; Japan and North America ride chairs.">
        <LiftMix />
      </Chapter>

      <Chapter kicker="Records" title="The longest, the biggest, the steepest" dek={`Runs from the map that stand out worldwide: the longest pistes, the biggest single descents, and the steepest runs over ${th("elev", 300)}.`}>
        <Hall />
      </Chapter>

      <Chapter kicker="Size" title="The biggest and the highest">
        <Biggest />
      </Chapter>

      <Chapter kicker="After dark" title="Night skiing" dek="Ski areas with lit runs, and the countries that light the most. Lit runs are mapped by volunteers, so small hills may be missing.">
        <Night />
      </Chapter>

      <Chapter kicker="Snow" title="Where the snow is deepest in January, and where it is lightest" dek="Regions ranked by typical January snow depth, and by how light their new snow falls: light, dry snow is what skiers call champagne powder.">
        <DeepAndLight />
      </Chapter>

      <Sources items={[{ name: "OpenSkiMap (OpenStreetMap contributors, ODbL)", through: m?.osm_as_of }, { name: "Mapzen Terrarium terrain tiles for elevations the map lacks" }, { name: "Wikidata (CC0)" }]} />
    </>
  );
}

function AliveLost() {
  const q = useQuery("region_alive_lost");
  return (
    <Load q={q} h={300} soon="">
      {(rows) => {
        const cmp = rows.filter((r) => r.lost_with_base >= 5 && ok(r.living_base) && ok(r.lost_base));
        const lower = cmp.filter((r) => r.lost_base < r.living_base).length;
        return (
        <div style={{ marginTop: "22px" }}>
          <h4>In {lower} of {cmp.length} regions, the lost areas sat lower</h4>
          <p class="small" style={{ margin: "2px 0 10px" }}>The median base of living and lost areas in each region. Lost areas often have no lifts left on the map, so n says how many lost areas have a known base.</p>
          <div class="scrollx">
            <table class="table">
              <thead><tr><th>Region</th><th class="r">Operating</th><th class="r">Lost</th><th class="r">Median base, operating</th><th class="r">Median base, lost</th></tr></thead>
              <tbody>{rows.map((r) => <tr><td>{r.ski_region}</td><td class="r">{fmt.int(r.living)}</td><td class="r">{fmt.int(r.lost)}</td><td class="r">{fmt.elev(r.living_base)}</td>
                <td class="r">{r.lost_with_base >= 5 ? <>{fmt.elev(r.lost_base)} <span class="tiny">n={r.lost_with_base}</span></> : <span class="tiny">too few ({r.lost_with_base})</span>}</td></tr>)}</tbody>
            </table>
          </div>
        </div>
        );
      }}
    </Load>
  );
}

function Pitch() {
  const q = useQuery("pitch_by_difficulty");
  return (
    <Load q={q} h={420} soon="">
      {(rows) => {
        const order = ["north_america", "europe", "japan"];
        const sorted = [...rows].filter((r) => r.difficulty !== "extreme").sort((a, b) => order.indexOf(a.convention) - order.indexOf(b.convention) || a.difficulty_rank - b.difficulty_rank);
        const deg = (pct: number) => (Math.atan(pct / 100) * 180) / Math.PI;
        const top = Math.max(...sorted.map((r) => r.p75_pct ?? 0));
        return <>
          {order.map((c) => {
            const part = sorted.filter((r) => r.convention === c);
            if (!part.length) return null;
            return <div style={{ marginBottom: "14px" }}>
              <h4>{CONV_NAME[conv(c)]}</h4>
              <RankedDots label={`Average pitch by difficulty, ${CONV_NAME[conv(c)]}`} vfmt={(v) => `${Math.round(v)}%`} axisLabel="grade" nameW={170} zero rowH={24}
                top={top}
                rows={part.map((r) => ({
                  key: `${r.convention}-${r.difficulty}`, name: r.local_name, v: r.median_pct, lo: r.p25_pct, hi: r.p75_pct,
                  color: colourVar(r.local_colour),
                  tip: <div><b>{r.local_name}</b> <span class="t">({CONV_NAME[conv(r.convention)]}, {DIFF_NAME[r.difficulty]?.toLowerCase()})</span>
                    <div>Median pitch {Math.round(r.median_pct)}% grade, {fmt.deg(deg(r.median_pct))}</div><div>Middle half: {Math.round(r.p25_pct)}% to {Math.round(r.p75_pct)}%</div><div class="t">{fmt.int(r.n_runs)} runs</div></div>,
                }))} />
            </div>;
          })}
          <p class="tiny">Grade is drop over distance: a 30% grade drops 30 {unit("elev")} in 100 {unit("elev")}, about 17 degrees. Each panel runs from 0 to the same top, so the three can be read against each other.</p>
        </>;
      }}
    </Load>
  );
}

function Ladder() {
  const q = useQuery("vertical_ladder");
  return (
    <><Load q={q} h={900} soon="">
      {(rows) => <RankedDots label="Vertical drop, area by area" zero={false} barW={9} nameW={210} vfmt={(v) => fmt.int(v)} axisLabel={unit("elev")}
        rows={rows.map((r) => ({
          key: String(r.area_id), name: r.name, v: null, lo: toU("elev", r.base_m), hi: toU("elev", r.summit_m), text: fmt.elev(r.vertical_m), color: "var(--accent-2)",
          tip: <div><b>{r.name}</b><div class="t">{countryName(r.country)}</div><div>{fmt.elev(r.base_m)} to {fmt.elev(r.summit_m)}</div><div>{fmt.elev(r.vertical_m)} vertical</div>{r.n_member_areas > 0 ? <div class="t">A lift-linked group of {r.n_member_areas + 1} areas</div> : null}</div>,
          go: () => { location.hash = href(["area", String(r.area_id)]); },
        }))} />}
    </Load>
    <p class="tiny">Lift-linked groups such as Les Trois Vallées count once, and the resorts inside them are left out, so no summit is counted twice.</p></>
  );
}

function LiftMix() {
  const q = useQuery("lift_mix");
  return (
    <Load q={q} h={500} soon="">
      {(rows) => {
        const by = new Map<string, Row[]>();
        for (const r of rows) { if (!by.has(r.country)) by.set(r.country, []); by.get(r.country)!.push(r); }
        const countries = [...by.entries()].sort((a, b) => b[1][0].country_lifts - a[1][0].country_lifts).slice(0, 16);
        return <>
          <div style={{ display: "grid", gridTemplateColumns: "minmax(0, 150px) minmax(0, 1fr)", gap: "6px 14px", alignItems: "center" }}>
            {countries.map(([c, rs]) => <>
              <div class="small" style={{ color: "var(--ink-2)" }}>{countryName(c)} <span class="tiny">{fmt.int(rs[0].country_lifts)}</span></div>
              <ShareBar h={20} label={`Lifts in ${countryName(c)}`} parts={LIFTS.map(([k, n]) => ({ name: n, v: rs.find((r) => r.lift_group === k)?.n_lifts ?? 0, color: LIFT_COLOR[k] }))} />
            </>)}
          </div>
          <Legend items={LIFTS.map(([k, n]) => ({ color: LIFT_COLOR[k], label: n }))} />
        </>;
      }}
    </Load>
  );
}

function Hall() {
  const q = useQuery("hall_of_fame");
  const prof = useQuery("hall_profiles");
  const byRun = useMemo(() => {
    const m = new Map<string, { d: number; e: number }[]>();
    for (const r of prof.rows) { const k = String(r.run_id); if (!m.has(k)) m.set(k, []); m.get(k)!.push({ d: r.distance_m, e: r.elev_m }); }
    return m;
  }, [prof.rows]);
  return (
    <Load q={q} h={600} soon="">
      {(rows) => {
        const cats: [string, string, string, (r: Row) => string][] = [
          ["hall of fame longest", "Longest runs", "length_m", (r) => fmt.dist(r.length_m / 1000)],
          ["hall of fame descent", "Biggest single descents", "descent_m", (r) => `${fmt.elev(r.descent_m)} drop`],
          ["hall of fame steepest long run", `Steepest runs over ${th("elev", 300)}`, "avg_pitch_deg", (r) => `${fmt.deg(r.avg_pitch_deg)} average`],
        ];
        return <div class="cols-3">
          {cats.map(([key, title, by, val]) => {
            const list = rows.filter((r) => String(r.profile_reason).includes(key)).sort((a, b) => (b[by] ?? 0) - (a[by] ?? 0)).slice(0, 6);
            const first = list[0];
            const pts = first ? byRun.get(String(first.run_id)) ?? [] : [];
            return <div>
              <h4>{title}</h4>
              {first && pts.length > 2 ? <div style={{ marginTop: "8px" }}><Profile pts={pts} h={120} label={`Profile of ${first.name || "the run"}`} color={colourVar(first.local_colour) === "var(--black)" ? "var(--ink-2)" : colourVar(first.local_colour)} /></div> : null}
              <ol class="arealist">
                {list.map((r) => <li>
                  <span class={`diff`}><i class={shape(r.convention, r.difficulty ?? "")} style={{ background: colourVar(r.local_colour) }} /></span>
                  <span>{r.name || "Unnamed run"}<span class="sub"><a href={href(["area", String(r.area_id)])}>{r.area_name}</a>, {countryName(r.country)}</span></span>
                  <span class="val">{val(r)}</span>
                </li>)}
              </ol>
            </div>;
          })}
        </div>;
      }}
    </Load>
  );
}

function Biggest() {
  const big = useQuery("biggest_areas");
  const high = useQuery("highest_areas");
  const go = (r: Row) => () => { location.hash = href(["area", String(r.area_id)]); };
  return (
    <div class="split even">
      <div>
        <h4>Most {unit("dist") === "mi" ? "miles" : "km"} of runs</h4>
        <Load q={big} h={380} soon="">
          {(rows) => <HBars label="Ski areas with the most run length" vfmt={(v) => `${fmt.int(v)} ${unit("dist")}`} rows={rows.map((r) => ({ key: String(r.area_id), name: r.name, v: toU("dist", r.run_km), go: go(r), tip: <div><b>{r.name}</b><div>{fmt.dist(r.run_km, 0)} of runs, {fmt.int(r.n_lifts)} lifts</div>{r.n_member_areas > 0 ? <div class="t">A lift-linked group of {r.n_member_areas + 1} areas</div> : null}</div> }))} />}
        </Load>
        <p class="tiny">Lift-linked groups such as Dolomiti Superski count as one area, and the resorts inside them are left out.</p>
      </div>
      <div>
        <h4>Highest lifts</h4>
        <Load q={high} h={380} soon="">
          {(rows) => <HBars label="Ski areas with the highest summits" vfmt={(v) => `${num("elev", v)} ${unit("elev")}`} rows={rows.map((r) => ({ key: String(r.area_id), name: r.name, v: toU("elev", r.summit_m), color: "var(--seq-5)", go: go(r), tip: <div><b>{r.name}</b><div class="t">{countryName(r.country)}</div><div>Summit {fmt.elev(r.summit_m)}, base {fmt.elev(r.base_m)}</div></div> }))} />}
        </Load>
      </div>
    </div>
  );
}

function Night() {
  const areas = useQuery("night_skiing");
  const countries = useQuery("night_by_country");
  return (
    <div class="split even">
      <div>
        <h4>Most lit runs</h4>
        <Load q={areas} h={480} soon="">
          {(rows) => <HBars label="Ski areas with the most lit run length" vfmt={(v) => `${fmt.dec(v, 1)} ${unit("dist")}`} rows={rows.slice(0, 15).map((r) => ({ key: String(r.area_id), name: r.name, v: toU("dist", r.lit_km), color: "var(--orange)", go: () => { location.hash = href(["area", String(r.area_id)]); }, tip: <div><b>{r.name}</b><div class="t">{countryName(r.country)}</div><div>{fmt.dist(r.lit_km)} lit of {fmt.dist(r.run_km, 0)}</div></div> }))} />}
        </Load>
      </div>
      <div>
        <h4>Share of areas with lit runs</h4>
        <Load q={countries} h={480} soon="">
          {(rows) => <HBars label="Share of each country's ski areas with lit runs" vfmt={(v) => fmt.pct(v)} rows={[...rows].sort((a, b) => b.lit_areas / b.areas_with_runs - a.lit_areas / a.areas_with_runs).map((r) => ({ key: r.country, name: countryName(r.country), v: r.lit_areas / r.areas_with_runs, color: "var(--orange)", tip: <div><b>{countryName(r.country)}</b><div>{fmt.int(r.lit_areas)} of {fmt.int(r.areas_with_runs)} areas light a run</div><div>{fmt.dist(r.lit_km, 0)} lit in all</div></div> }))} />}
        </Load>
      </div>
    </div>
  );
}

function DeepAndLight() {
  const deep = useQuery("region_january");
  const light = useQuery("region_density");
  return (
    <div class="split even">
      <div>
        <h4>Deepest in January</h4>
        <p class="small" style={{ margin: "2px 0 8px" }}>One number per ski area: the 1991-2020 median depth on 15 January at the area's own station at mid-mountain or higher. The region figure is the median over its areas (5 or more).</p>
        <Load q={deep} h={300} soon="Regions ranked by typical January snow depth, from the station tables.">
          {(rows) => <RankedDots label="Typical January snow depth by region" vfmt={(v) => `${num("depth", v)} ${unit("depth")}`} rows={rows.map((r) => ({ key: r.ski_region, name: `${r.ski_region} (${r.n_areas})`, v: toU("depth", r.jan_depth_cm), color: "var(--more-2)", tip: <div><b>{r.ski_region}</b><div>Median January depth {fmt.depth(r.jan_depth_cm)}</div><div class="t">The median over {fmt.int(r.n_areas)} ski areas</div></div> }))} />}
        </Load>
      </div>
      <div>
        <h4>Champagne powder</h4>
        <p class="small" style={{ margin: "2px 0 8px" }}>How much water fresh snow holds, in kg per cubic metre. Lower is lighter and drier; 100 is the old rule of thumb, 10 {unit("depth") === "in" ? "inches" : "cm"} of snow to 1 {unit("depth") === "in" ? "inch" : "cm"} of water.</p>
        <Load q={light} h={300} soon="New-snow density by region, from stations that measure both new snow and precipitation.">
          {(rows) => <RankedDots label="New-snow density by region" vfmt={(v) => `${fmt.int(v)} kg/m³`} rows={rows.map((r) => ({ key: r.ski_region, name: `${r.ski_region} (${r.n_areas})`, v: r.density, color: "var(--accent-2)", tip: <div><b>{r.ski_region}</b><div>{fmt.int(r.density)} kg per cubic metre</div><div class="t">The median over {fmt.int(r.n_areas)} ski areas, {fmt.int(r.n_days)} snowy days</div></div> }))} />}
        </Load>
        <p class="tiny">From days with {th("depth", 5)} or more of new snow and a high of {units() === "us" ? "36 °F" : "2 °C"} or below, November to March, at each area's own station that measures both new snow and precipitation (mostly North America so far). The number after each region is how many ski areas stand behind it.</p>
      </div>
    </div>
  );
}

export { Stat };
