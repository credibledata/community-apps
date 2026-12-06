// Sixty winters (the climate story): the heat strip of Northern Hemisphere snow cover, seasons ending earlier, the
// snow line climbing, a century of April 1, rain or snow by elevation, where ski areas died, and the US season.
import { useQuery, type Row } from "../api";
import { HeatStrip, Lines, Ramp, RankedDots, DotMap, type Dot } from "../charts";
import { fmt, ok, dosLabel, th, toU, unit } from "../format";
import { setParams } from "../route";
import { Chapter, Load, Sources, Seg } from "../ui";

const REGIONS: [string, string][] = [["nh", "Northern Hemisphere"], ["eurasia", "Eurasia"], ["north_america", "North America"]];

/** Snow-cover anomaly as a share of the week's normal, on the same amber-grey-blue ramp as snow against normal. */
function coverColor(pct: number | null) {
  if (!ok(pct)) return "var(--ghost)";
  if (pct < -0.3) return "var(--less-3)";
  if (pct < -0.15) return "var(--less-2)";
  if (pct < -0.05) return "var(--less-1)";
  if (pct <= 0.05) return "var(--normal)";
  if (pct <= 0.15) return "var(--more-1)";
  if (pct <= 0.3) return "var(--more-2)";
  return "var(--more-3)";
}

export function WintersPage({ params }: { params: Record<string, string> }) {
  const region = REGIONS.some(([k]) => k === params.cover) ? params.cover : "nh";
  const heat = useQuery("nh_heat", { NH: region });
  const meta = useQuery("nh_meta");
  return (
    <>
      <section class="hero">
        <p class="kicker">The climate story</p>
        <h1>Sixty winters</h1>
        <p class="dek">Satellites have mapped the Northern Hemisphere's snow every week since 1966. Stations have measured it for longer. Together they show winters that start later, end earlier, and need more height to hold snow.</p>
      </section>

      <Chapter kicker="Snow cover" title="Every week since 1966" dek="Each row is a season, each cell a week, shaded by snow cover against the 1991-2020 normal for that week. Amber is less snow than normal, blue is more. This winter sits on top.">
        <div style={{ marginBottom: "12px" }}><Seg label="Region" value={region} options={REGIONS} onChange={(v) => setParams({ cover: v === "nh" ? null : v }, true)} /></div>
        <Load q={heat} h={500} soon="The heat strip of weekly snow cover from Rutgers Global Snow Lab.">
          {(rows) => {
            const seasons = [...new Set(rows.map((r) => Number(r.season)))];
            const weeks = [...new Set(rows.map((r) => Number(r.week_of_season)))].filter((w) => w >= 8 && w <= 45).sort((a, b) => a - b);
            const top = Math.max(...seasons);
            return <>
              <HeatStrip rows={seasons} cols={weeks} highlight={top} label="Weekly snow cover against normal, every season since 1966" color={coverColor}
                colLabel={(w) => { const d = dosLabel(w * 7); return d.startsWith("1 ") || d.startsWith("2 ") || d.startsWith("3 ") || d.startsWith("4 ") || d.startsWith("5 ") || d.startsWith("6 ") || d.startsWith("7 ") ? d.split(" ")[1] : null; }}
                cells={rows.filter((r) => weeks.includes(Number(r.week_of_season))).map((r) => ({
                  row: Number(r.season), col: Number(r.week_of_season), v: ok(r.anomaly_km2) && ok(r.normal_km2) && r.normal_km2 > 0 ? r.anomaly_km2 / r.normal_km2 : null,
                  tip: <div><b>Week of {fmt.dayYear(r.week_start)}</b><div>{fmt.cover(r.extent_km2)}</div>{ok(r.anomaly_km2) ? <div>{fmt.signed(toU("area", r.anomaly_km2) / 1e6, 1)} million {unit("area")} against normal</div> : null}{ok(r.rank) ? <div class="t">Rank {r.rank} of {r.n_seasons} for this week (1 = most snow)</div> : null}</div>,
                }))} />
              <Ramp steps={[["var(--less-3)", "over 30% below"], ["var(--less-2)", "15-30% below"], ["var(--less-1)", "5-15% below"], ["var(--normal)", "within 5%"], ["var(--more-1)", "5-15% above"], ["var(--more-2)", "15-30% above"], ["var(--more-3)", "over 30% above"]]} lo="Less snow cover than normal" hi="More" />
              <p class="tiny">Weeks from late September to mid June. Snow cover from NOAA's weekly charts, processed by Rutgers Global Snow Lab{meta.rows[0]?.through ? `, through the week of ${fmt.dayYear(meta.rows[0].through)}` : ""}. A few weeks in the early years were not charted and stay blank.</p>
            </>;
          }}
        </Load>
        <SpringLine region={region} />
      </Chapter>

      <Chapter kicker="Seasons end earlier" title="Melt-out comes sooner" dek="At stations with 30 or more complete seasons, the trend in the day snow first settles and the day it melts out, in days per decade.">
        <MeltTrends />
      </Chapter>

      <Chapter kicker="The snow line climbs" title="How high a season needs to be" dek={`The elevation where a typical season reaches 100 days with at least ${th("depth", 30)} of snow on the ground, decade by decade.`}>
        <Snowline />
      </Chapter>

      <Chapter kicker="A century of April 1" title="The April 1 snowpack, over a century" dek="Snow courses are measured by hand on the same day each spring, some since the 1920s. The 1 April snow water at long-running courses tells the longest story in North America.">
        <April1 />
      </Chapter>

      <Chapter kicker="The skiers" title="US skier visits, season by season" dek="Skier visits to US ski areas by region, every season since 1978-79, from the National Ski Areas Association.">
        <Nsaa />
      </Chapter>

      <p class="note" style={{ marginTop: "28px" }}>For the wider picture: the IPCC's Sixth Assessment finds Northern Hemisphere spring snow cover has very likely shrunk since 1950. Matiu and others (2021) find snow depth falling at most Alpine stations since 1971, most of all at lower sites. François and others (2023) find 53% of 2,234 European ski resorts at very high risk of too little natural snow at 2 °C of warming, and 98% at 4 °C.</p>

      <Sources items={[{ name: "Rutgers Global Snow Lab, NOAA Climate Data Record", through: meta.rows[0]?.through }, { name: "MeteoSwiss, SLF, GeoSphere Austria, Météo-France, NOAA, NRCS, Environment Canada and BC snow surveys (see About)" }, { name: "ERA5-Land (Copernicus)" }, { name: "National Ski Areas Association" }]} />
    </>
  );
}

function SpringLine({ region }: { region: string }) {
  const q = useQuery("nh_spring", { NH: region });
  if (q.status === "pending") return null;
  return (
    <div style={{ marginTop: "26px" }}>
      <h4>Spring snow cover, year by year</h4>
      <p class="small" style={{ margin: "2px 0 8px" }}>Average snow cover in March and April, and in May and June, each season.</p>
      <Load q={q} h={220} soon="">
        {(rows) => <Lines label="Spring snow cover by season" yfmt={(v) => fmt.dec(v / 1e6, 0)} yLabel={`million ${unit("area")}`} from0={false} series={[
          { key: "ma", name: "March and April", color: "var(--accent-2)", pts: rows.map((r) => ({ x: Number(r.season) + 1, y: toU("area", r.mar_apr_km2) })) },
          { key: "mj", name: "May and June", color: "var(--less-2)", pts: rows.map((r) => ({ x: Number(r.season) + 1, y: toU("area", r.may_jun_km2) })) },
        ]} />}
      </Load>
    </div>
  );
}

function MeltTrends() {
  const q = useQuery("melt_trends");
  return (
    <Load q={q} h={420} soon="Melt-out and snow-on trends per station, from the station season tables.">
      {(rows) => {
        const ok2 = rows.filter((r) => ok(r.lat) && ok(r.lon) && ok(r.melt_trend));
        const earlier = ok2.filter((r) => r.melt_trend < 0).length;
        const med = (k: string) => { const v = ok2.map((r) => r[k]).sort((a, b) => a - b); return v[Math.floor(v.length / 2)]; };
        const dots: Dot[] = ok2.map((r) => ({
          id: String(r.station_id), lon: r.lon, lat: r.lat, r: 3,
          color: r.melt_trend < -4 ? "var(--less-3)" : r.melt_trend < -1 ? "var(--less-2)" : r.melt_trend <= 1 ? "var(--normal)" : r.melt_trend <= 4 ? "var(--more-2)" : "var(--more-3)",
          tip: <div><b>{r.name}</b><div class="t">{fmt.elev(r.elev_m)}, {r.first_season} to {r.last_season}</div><div>Melt-out {r.melt_trend < 0 ? `${fmt.dec(-r.melt_trend, 1)} days earlier` : `${fmt.dec(r.melt_trend, 1)} days later`} per decade</div><div>Snow settles {r.on_trend > 0 ? `${fmt.dec(r.on_trend, 1)} days later` : `${fmt.dec(-r.on_trend, 1)} days earlier`} per decade</div><div class="t">{fmt.int(r.n_seasons)} complete seasons</div></div>,
        }));
        return <>
          <p class="lede">At <b>{fmt.int(earlier)} of {fmt.int(ok2.length)}</b> stations, snow now melts out earlier than it used to. The typical station loses {fmt.dec(-med("melt_trend"), 1)} days of spring snow per decade, and its snow settles {fmt.dec(med("on_trend"), 1)} days later in autumn.</p>
          <DotMap dots={dots} label="Melt-out trend per station" />
          <Ramp steps={[["var(--less-3)", "over 4 days earlier"], ["var(--less-2)", "1 to 4 earlier"], ["var(--normal)", "within a day"], ["var(--more-2)", "1 to 4 later"], ["var(--more-3)", "over 4 later"]]} lo="Melts out earlier, per decade" hi="Later" />
          <p class="tiny">Least-squares trend over each station's complete seasons since 1960 (30 or more). Single stations move and change how they observe, so read the pattern, not one dot.</p>
        </>;
      }}
    </Load>
  );
}

function Snowline() {
  const q = useQuery("snowline");
  // the weather model's snow line is shown only for gate regions where its own snow passed the check (era5_checked)
  const gate = useQuery("mountain_gate");
  const checkedRaw = new Set(gate.rows.filter((r) => r.choice === "raw").map((r) => String(r.gate_region)));
  return (
    <Load q={q} h={300} soon="The snow line by decade, from Alpine stations.">
      {(rows) => {
        const palette = ["var(--accent-2)", "var(--less-2)", "var(--green)", "var(--red)", "var(--ink-2)", "var(--more-3)"];
        // only decades the fit marked ok; a series needs 3 or more of them to be drawn
        const okRows = rows.filter((r) => r.status === "ok" && ok(r.elevation_m));
        const nOk = (g: string) => okRows.filter((r) => r.region === g).length;
        const all = [...new Set(rows.map((r) => String(r.region)))];
        const countries = ["Switzerland", "Austria", "France"];
        const st = countries.map((c) => [`${c} (same stations since the 1970s)`, `${c} (stations)`].find((g) => nOk(g) >= 3)).filter(Boolean) as string[];
        const modelAll = [...new Set(rows.filter((r) => r.region_type === "era5_land").map((r) => String(r.region)))];
        const model = modelAll.filter((g) => nOk(g) >= 3 && checkedRaw.has(g));
        const dropped = all.filter((g) => !modelAll.includes(g) && nOk(g) < 3 && !countries.some((c) => g.startsWith(c) && st.some((x) => x.startsWith(c))));
        const series = (names: string[], from: number) => names.map((g, i) => ({ key: g, name: g.replace(" (same stations since the 1970s)", ", same stations since the 1970s").replace(" (stations)", ", all stations"), color: palette[i % palette.length],
          pts: okRows.filter((r) => r.region === g && r.decade >= from).map((r) => ({ x: Number(r.decade), y: toU("elev", r.elevation_m) })) }));
        const ch = okRows.filter((r) => r.region === "Switzerland (same stations since the 1970s)").sort((a, b) => a.decade - b.decade);
        return <>
          {ch.length >= 2 ? <p class="lede">At the same {fmt.int(ch[0].n)} Swiss stations, a typical season reached 100 days of {th("depth", 30)} at about <b>{fmt.elev(ch[0].elevation_m)}</b> in the {ch[0].decade}s and at about <b>{fmt.elev(ch[ch.length - 1].elevation_m)}</b> in the {ch[ch.length - 1].decade}s so far.</p> : null}
          <h4 style={{ marginTop: "14px" }}>Measured at stations</h4>
          <Lines label="Snow line by decade at Alpine stations" yfmt={(v) => fmt.int(v)} yLabel={unit("elev")} from0={false} xfmt={(v) => `${v}s`} series={series(st, 1930)} />
          {model.length ? <>
            <h4 style={{ marginTop: "22px" }}>From the {th("dist", 9)} weather model's own snow, where stations checked it</h4>
            <Lines label="Snow line by decade from ERA5-Land" yfmt={(v) => fmt.int(v)} yLabel={`model ${unit("elev")}`} from0={false} xfmt={(v) => `${v}s`} series={series(model, 1950)} />
          </> : null}
          <p class="tiny">The elevation where a typical season (the decade's median) reaches 100 days with {th("depth", 30)} or more on the ground, from a fit across the sites. The 2020s hold only the seasons so far; a decade counts only when the fit is sound. {model.length ? "The weather model smooths mountains, so its heights are its own and only comparable within a region over time. " : ""}The weather model's snow line is shown only where its snow passed the check against stations in that region{model.length ? ` (${model.join(", ")})` : ""}; elsewhere it failed or nothing checked it, so it is left out.</p>
          {dropped.length ? <p class="tiny">Left out, with fewer than 3 decades where the fit is sound: {dropped.map((g) => g.replace(" (same stations since the 1970s)", ", same stations since the 1970s").replace(" (stations)", ", all stations")).join("; ")}.</p> : null}
        </>;
      }}
    </Load>
  );
}

function April1() {
  const q = useQuery("april1_century");
  const pairs = useQuery("april1_pairs");
  return (
    <Load q={q} h={260} soon="A century of 1 April snow water from the long-running snow courses.">
      {(rows) => {
        const past = rows.filter((r) => r.year < 2026);
        const low = [...past].sort((a, b) => a.pct_of_median - b.pct_of_median).slice(0, 3);
        const y26 = rows.find((r) => r.year === 2026);
        const p15 = pairs.rows.find((r) => r.other_year === 2015);
        return <>
          <Lines label="1 April snow water at long-running snow courses" yfmt={(v) => `${fmt.int(v)}%`} series={[
            { key: "a", name: "The median course, % of its own 1991-2020 median", color: "var(--accent-2)", pts: past.map((r) => ({ x: Number(r.year), y: r.pct_of_median })) },
            { key: "p", name: "2026, provisional", color: "var(--less-3)", width: 3, pts: rows.filter((r) => r.year >= 2025).map((r) => ({ x: Number(r.year), y: r.pct_of_median })) },
            { key: "n", name: "Normal", color: "var(--ink-3)", width: 1, dash: "4 3", pts: rows.map((r) => ({ x: Number(r.year), y: 100 })) },
          ]} />
          {y26 ? <p class="lede">On 1 April 2026 the median course held <b>{fmt.int(y26.pct_of_median)}%</b> of its normal snow water, the lowest in this record, in a severe drought across the West. Before it, the thinnest springs were {low.map((r, i) => <>{i ? (i === low.length - 1 ? " and " : ", ") : ""}{r.year} ({fmt.int(r.pct_of_median)}%)</>)}.</p> : null}
          {p15 ? <p class="small">Course by course: of the {fmt.int(p15.n_courses)} courses surveyed in both 2015 and 2026, 2026 was lower at {fmt.pct(p15.share_2026_lower)}; the median course held {fmt.int(p15.pct_2026)}% of normal in 2026 against {fmt.int(p15.pct_other)}% in 2015. The two droughts hit different mountains: 2015 was worst in the Sierra and Cascades; 2026 reached from California and Oregon to Utah, Colorado and the Southwest.</p> : null}
          <p class="tiny">US snow courses (NRCS), BC manual surveys and Canadian surveys with 60 or more years on record and 25 or more in 1991-2020. 2026 is provisional (NRCS revises its data) and rests on fewer courses than usual ({y26 ? fmt.int(y26.n_courses) : ""} in this set), so each course is compared with its own normal before taking the median. Courses joined over the decades, from {fmt.int(rows[0].n_courses)} in {rows[0].year}, so early years rest on fewer sites.</p>
        </>;
      }}
    </Load>
  );
}

function Nsaa() {
  const q = useQuery("nsaa_visits");
  return (
    <Load q={q} h={260} soon="NSAA skier visits by region, 1978-79 to 2025-26.">
      {(rows: Row[]) => {
        const regions = ["Rocky Mountain", "Pacific West", "Northeast", "Midwest", "Southeast"].filter((g) => rows.some((r) => r.region === g && r.region_level === "region"));
        const palette = ["var(--accent-2)", "var(--less-2)", "var(--green)", "var(--red)", "var(--ink-2)", "var(--more-3)"];
        return <Lines label="US skier visits by region" xfmt={(v) => fmt.season(v)} yfmt={(v) => fmt.dec(v / 1e6, 0)} yLabel="million visits"
          series={regions.map((g, i) => ({ key: g, name: g, color: palette[i % palette.length], pts: rows.filter((r) => r.region === g && r.region_level === "region").map((r) => ({ x: Number(r.season), y: r.visits })) }))} />;
      }}
    </Load>
  );
}

export { RankedDots };
