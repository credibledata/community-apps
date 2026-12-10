// Today (home): the globe of every operating ski area, coloured by today's snow against its own normal and sized by
// vertical; the best starts and the ones still waiting; this week's Northern Hemisphere snow cover and its rank; and
// the two-hemisphere year clock.
import { useMemo } from "preact/hooks";
import { useQuery, type Row } from "../api";
import { Globe, YearClock, Ramp, pctileColor, PCTILE_STEPS, realNormal, rankWords, type Dot } from "../charts";
import { fmt, ok, toDate, th, toU, unit, units, today } from "../format";
import { href } from "../route";
import { AreaSearch, Load, Sources, Stat, Chapter } from "../ui";
import { countryName } from "./mountains";


/** A snow reading: depth, or snow water where that is what the record measures. */
export function snowValue(r: Row) {
  return r.unit === "mm" || r.measure === "swe" ? `${fmt.water(r.value)} of snow water` : `${fmt.depth(r.value)} deep`;
}
/** "29 of 30": how many past winters today beats (or trails), for the lists. */
function rankShort(p: number | null | undefined, n?: number | null) {
  if (!ok(p)) return "";
  const N = ok(n) && n > 0 ? n : 30, k = Math.round((p / 100) * N);
  return p >= 50 ? `${k} of ${N}` : `${N - k} of ${N}`;
}
/** At most `per` areas from any one region, so a list is not all one valley. */
function spread(rows: Row[], n: number, per = 2) {
  const seen = new Map<string, number>(), stations = new Set<string>(), out: Row[] = [];
  for (const r of rows) {
    const k = r.ski_region === "other" ? `other:${r.country}` : r.ski_region;
    if ((seen.get(k) ?? 0) >= per) continue;
    // two areas read from one station would repeat the same number: keep the first (the list is in rank order)
    if (r.station_id) { if (stations.has(r.station_id)) continue; stations.add(r.station_id); }
    seen.set(k, (seen.get(k) ?? 0) + 1);
    out.push(r);
    if (out.length >= n) break;
  }
  return out;
}

function AreaTip({ a, now }: { a: Row; now?: Row }) {
  return (
    <div>
      <b>{a.name}</b>
      <div class="t">{[a.ski_region !== "other" ? a.ski_region : null, a.country_name ?? a.country].filter(Boolean).join(", ")}</div>
      {ok(a.vertical_m) ? <div>{fmt.elev(a.vertical_m)} vertical, {fmt.elev(a.base_m)} to {fmt.elev(a.summit_m)}</div> : null}
      {now && ok(now.value) ? <div>Snow on {fmt.day(now.as_of)}: <b>{snowValue(now)}</b>{realNormal(now) && ok(now.pct_of_median) ? `, ${fmt.pct0(now.pct_of_median)} of normal` : ""}{now.provisional ? " (provisional)" : ""}</div> : null}
      {now && !ok(now.value) && now.snow_source === "relative_only" ? <div>Snow on {fmt.day(now.as_of)}: read only against its own normal</div> : null}
      {now && ok(now.percentile) && (now.n_seasons ?? 0) >= 10 ? <div class="t">{rankWords(now.percentile, now.n_seasons)}</div> : null}
    </div>
  );
}

export function TodayPage({ params }: { params: Record<string, string> }) {
  const atlas = useQuery("atlas_areas");
  const now = useQuery("globe_now");
  const meta = useQuery("snow_meta");
  const ski = useQuery("ski_meta");
  const cover = useQuery("nh_meta");
  const nowBy = useMemo(() => new Map(now.rows.map((r) => [String(r.area_id), r])), [now.rows]);
  const live = atlas.rows.filter((a) => !a.is_lost);
  const dots: Dot[] = useMemo(() => live.filter((a) => ok(a.lat) && ok(a.lon)).map((a) => {
    const n = nowBy.get(String(a.area_id));
    return {
      id: String(a.area_id), lon: a.lon, lat: a.lat,
      r: ok(a.vertical_m) ? Math.max(1.6, Math.min(7, Math.sqrt(a.vertical_m) / 6.5)) : 1.6,
      color: now.status === "ok" ? (n && ok(n.percentile) && (n.n_seasons ?? 0) >= 10 ? pctileColor(n.percentile) : "var(--ghost)") : "var(--accent-2)",
      hollow: now.status === "ok" && !(n && ok(n.percentile) && (n.n_seasons ?? 0) >= 10),
      tip: <AreaTip a={a} now={n} />, label: a.name,
    };
  }), [live, nowBy, now.status, units()]);
  const asOf = meta.rows[0]?.as_of;
  const goArea = (id: string) => { location.hash = href(["area", id]); };
  return (
    <>
      <section class="hero">
        <p class="kicker">{asOf ? `Latest snow readings ${fmt.dayLong(asOf)}; each ski area shows its own date` : `Early in the 2026-27 season`}</p>
        <h1>Today's snow at the world's ski areas</h1>
        <p class="dek">Every ski area on earth, its terrain and its snow against its own normal. Spin the globe, or find a resort.</p>
        <div style={{ marginTop: "20px" }}><AreaSearch rows={atlas.rows.filter((a) => !a.is_lost)} placeholder="Find a ski area: Zermatt, Niseko, Alta..." /></div>
      </section>

      <div class="split">
        <div>
          <Load q={atlas} h={560} soon="The ski area atlas.">
            {() => <Globe dots={dots} label="Globe of operating ski areas" onPick={goArea} />}
          </Load>
          {now.status === "ok"
            ? <Ramp steps={PCTILE_STEPS} lo="Less snow than usual on this date" hi="More" />
            : now.status === "pending"
              ? <p class="tiny" style={{ textAlign: "center" }}>Each dot is an operating ski area, sized by its vertical. Colours for today's snow against normal arrive with the snow tables.</p>
              : null}
          {now.status === "ok" ? <p class="tiny" style={{ textAlign: "center", marginTop: "2px" }}>Colour is where today's snow sits among the area's own 1991-2020 winters on this date. Dot size is the area's vertical. Hollow dots have no snow record with 10 or more past winters yet.</p> : null}
          <NhWeek />
        </div>
        <div>
          <BestAndWaiting />
        </div>
      </div>

      <Chapter kicker="The year clock" title="When each hemisphere has snow" dek={`Each ring shades the share of a hemisphere's ski areas that usually have at least ${th("depth", 30)} on the ground on that day, the depth most areas need to open their terrain.`}>
        <YearClockBlock />
      </Chapter>

      <Sources items={[
        { name: "OpenSkiMap (OpenStreetMap contributors, ODbL)", through: ski.rows[0]?.osm_as_of },
        ...(cover.rows[0]?.through ? [{ name: "Rutgers Global Snow Lab snow cover", through: cover.rows[0].through }] : []),
        ...(asOf ? [{ name: "national snow networks, the University of Arizona snow model, Snowline's mountain snow model on ERA5 and ERA5-Land, with ECMWF's forecast model for the latest provisional days (see About)", through: asOf }] : []),
      ]} />
    </>
  );
}

function BestAndWaiting() {
  const best = useQuery("best_starts");
  const wait = useQuery("still_waiting");
  const List = ({ rows, kind }: { rows: Row[]; kind: "best" | "wait" }) => (
    <ol class="arealist">
      {spread(rows, 8).map((r) => (
        <li>
          <span class="sw" style={{ background: pctileColor(r.percentile) }} />
          <span><a href={href(["area", String(r.area_id)])}>{r.name}</a><span class="sub">{r.ski_region === "other" ? countryName(r.country) : r.ski_region}, {r.snow_source === "mountain_model" ? "snow model, " : r.snow_source === "era5_checked" ? "weather model, checked, " : r.station_source === "snowgrid" ? "SNOWGRID model, " : r.below_lifts ? "below the lifts, " : ""}{r.unit === "mm" ? `${fmt.water(r.value)} snow water` : `${fmt.depth(r.value)} deep`}, {fmt.pct0(r.pct_of_median)} of normal</span></span>
          <span class="val">{rankShort(r.percentile, r.n_seasons)}<span class="sub">{kind === "best" ? "past winters had less" : "past winters had more"}</span></span>
        </li>
      ))}
    </ol>
  );
  return (
    <div>
      <h3>Best starts right now</h3>
      <p class="small" style={{ margin: "4px 0 0" }}>Most snow against each area's own 1991-2020 winters on this date, among areas with at least {th("depth", 30)} on the ground (or {th("water", 100)} of snow water) and a normal of at least {th("depth", 20)} (or {th("water", 50)}). At most two per region. "Snow model" marks areas read from Snowline's mountain snow model, run at mid-mountain and checked against stations in its region. The rule needs a depth, so areas read only against their own normal are left out.</p>
      <Load q={{ ...best, rows: best.rows.filter(realNormal) }} h={300} soon="Which areas are off to the best start, from today's snow against each area's own normal.">
        {(rows) => <List rows={rows} kind="best" />}
      </Load>
      <h3 style={{ marginTop: "26px" }}>Still waiting</h3>
      <p class="small" style={{ margin: "4px 0 0" }}>Areas with {th("dist", 20)} of runs or more and a normal of at least {th("depth", 20)} (or {th("water", 50)}) for the date, with the least snow against their own past winters. The rule needs a normal depth, so areas read only against their own normal are left out.</p>
      <Load q={{ ...wait, rows: wait.rows.filter(realNormal) }} h={300} soon="Which big areas are still waiting for snow.">
        {(rows) => <List rows={rows} kind="wait" />}
      </Load>
    </div>
  );
}

function NhWeek() {
  const q = useQuery("nh_week_now");
  return (
    <div style={{ marginTop: "30px" }} class="card">
      <h4>Northern Hemisphere snow cover this week</h4>
      <Load q={q} h={110} soon="This week's Northern Hemisphere snow cover from Rutgers Global Snow Lab and its rank among 61 years.">
        {(rows) => {
          const r = rows.find((x) => x.region === "nh") ?? rows[0];
          const n = r.n_seasons ?? 61;
          return (
            <>
              <div class="stats" style={{ margin: "10px 0 4px" }}>
                <Stat v={fmt.dec(toU("area", r.extent_km2) / 1e6, 1)} unit={`million ${unit("area")}`} label={`week of ${fmt.day(r.week_start)}`} />
                <Stat v={`${r.rank}`} unit={`of ${n}`} label="rank, 1 = most snow" />
              </div>
              <p class="small" style={{ margin: 0 }}>
                {ok(r.anomaly_km2) ? <>That is {fmt.dec(Math.abs(toU("area", r.anomaly_km2)) / 1e6, 1)} million {unit("area")} {r.anomaly_km2 >= 0 ? "more" : "less"} than the 1991-2020 normal for this week. </> : null}
                <a href={href(["winters"])}>Sixty winters of snow cover</a>
              </p>
            </>
          );
        }}
      </Load>
    </div>
  );
}

function YearClockBlock() {
  const q = useQuery("year_clock");
  return (
    <Load q={q} h={360} soon="The year clock, from how often each ski area has a skiable base on each day of the year.">
      {(rows) => {
        // a hemisphere with no checked area (the south, today) has no ring
        const rings = ["north", "south"].filter((h) => rows.some((r) => r.hemisphere === h)).map((h) => ({
          name: h === "north" ? "North" : "South",
          values: rows.filter((r) => r.hemisphere === h).map((r) => ({ doy: Number(r.doy), v: r.share_ge_30 })),
        }));
        const TODAY = today();
        const doy = Math.floor((TODAY.getTime() - Date.UTC(TODAY.getUTCFullYear(), 0, 1)) / 86400000);
        const north = rows.filter((r) => r.hemisphere === "north");
        const usual = north.find((r) => Number(r.doy) === doy);
        // the last day of this season with a value (the season starts on 1 Aug, doy 212)
        const latest = north.filter((r) => ok(r.this_share_ge_30)).reduce<Row | null>((m, r) => (!m || (Number(r.doy) - 212 + 365) % 365 > (Number(m.doy) - 212 + 365) % 365 ? r : m), null);
        const best = (h: string) => rows.filter((r) => r.hemisphere === h).reduce((m, r) => (r.share_ge_30 > m.share_ge_30 ? r : m));
        const day = (d: number) => fmt.day(new Date(Date.UTC(2001, 0, 1 + d)));
        return (
          <div class="split even" style={{ alignItems: "center" }}>
            <YearClock rings={rings} today={TODAY} label={`The year clock: share of ski areas with ${th("depth", 30)} or more, by day of the year`} />
            <div>
              {north.length ? <p class="lede">The northern ring fills from November and peaks around {day(Number(best("north").doy))}, when {fmt.pct(best("north").share_ge_30)} of northern ski areas usually have {th("depth", 30)} or more.{rows.some((r) => r.hemisphere === "south") ? ` The southern ring peaks around ${day(Number(best("south").doy))}.` : " There is no southern ring yet: no ski area in the Andes, the Australian Alps or New Zealand has a snow record that a station checks, so their pages read only against their own normal."}</p> : null}
              {usual ? <p class="small">On {fmt.day(TODAY)} a typical year has {fmt.pct(usual.share_ge_30)} of northern areas at {th("depth", 30)} or more.{latest ? ` This season, on ${day(Number(latest.doy))}, it was ${fmt.pct(latest.this_share_ge_30)}.` : ""}</p> : null}
              <Ramp title={`Share of areas with ${th("depth", 30)} or more:`} steps={[["var(--seq-1)", "under 2%"], ["var(--seq-2)", "2-10%"], ["var(--seq-3)", "10-25%"], ["var(--seq-4)", "25-45%"], ["var(--seq-5)", "45-65%"], ["var(--seq-6)", "over 65%"]]} lo="none" hi="most" />
              <p class="tiny">Each operating area counts once, through the 1991-2020 median of its own snow record for the day: a station, the University of Arizona's snow model, Snowline's mountain snow model or the checked weather model ({fmt.int(Math.max(...north.map((r) => r.n_areas ?? 0)))} northern areas). Areas read only against their own normal have no depth, so they are left out.</p>
            </div>
          </div>
        );
      }}
    </Load>
  );
}

export { toDate };
