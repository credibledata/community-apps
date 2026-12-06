// This season: snowpack against normal at every SNOTEL and BC snow pillow site (map, tap for the site's curve);
// "Is a slow start a bad winter?"; "How high do you need to go?"; the hero long-record stations as fan charts.
import { useMemo } from "preact/hooks";
import { useQuery, type Row } from "../api";
import { DotMap, FanChart, FanLegend, Ramp, Scatter, RankedDots, pctileColor, PCTILE_STEPS, realNormal, rankWords, type Dot, type Pt } from "../charts";
import { netName } from "../ski";
import { fmt, ok, todayDos, th, num, toU, unit, unit as unitOf, units } from "../format";
import { setParams } from "../route";
import { Chapter, Load, Sources, Seg } from "../ui";
import { TODAY } from "./today";

export function SeasonPage({ params }: { params: Record<string, string> }) {
  const sites = useQuery("snowpack_now");
  const meta = useQuery("snow_meta");
  const pick = params.site ?? "";
  const dots: Dot[] = useMemo(() => sites.rows.filter((s) => ok(s.lat) && ok(s.lon)).map((s) => ({
    id: String(s.station_id), lon: s.lon, lat: s.lat, r: 3.6, ring: String(s.station_id) === pick,
    color: pctileColor(s.percentile),
    tip: <div><b>{s.name}</b><div class="t">{fmt.elev(s.elev_m)}, {netName(s.source)}</div>
      <div>{ok(s.swe_mm) ? `${fmt.water(s.swe_mm)} of snow water` : ""}{realNormal({ measure: "swe", median: s.median }) && ok(s.pct_of_median) ? `, ${fmt.pct0(s.pct_of_median)} of normal` : ""}</div>{ok(s.percentile) ? <div class="t">{rankWords(s.percentile)}</div> : null}</div>,
  })), [sites.rows, pick, units()]);
  const asOf = meta.rows[0]?.as_of;
  return (
    <>
      <section class="hero">
        <p class="kicker">{asOf ? `Through ${fmt.dayLong(asOf)}` : "The 2026-27 season"}</p>
        <h1>This season</h1>
        <p class="dek">How this winter's snowpack is building against normal, whether a slow start means a bad winter, and how high you need to go for snow right now.</p>
      </section>

      <Chapter kicker="The snowpack" title="Snow water against normal, site by site" dek="Every automated snow pillow in the western US (SNOTEL) and British Columbia, coloured by where today's snow water sits among the site's own 1991-2020 winters on this date. Snow water is how much water the snowpack holds. Tap a site for its season.">
        <Load q={sites} h={460} soon="The snowpack map: every SNOTEL and BC snow pillow site against its normal for the date.">
          {(rows) => <>
            <DotMap dots={dots} view="na" land="na" label="Snow pillow sites against normal" onPick={(id) => setParams({ site: id }, true)} />
            <Ramp steps={PCTILE_STEPS} lo="Less than usual on this date" hi="More" />
            <p class="tiny">{fmt.int(rows.filter((r) => ok(r.percentile)).length)} sites with 10 or more past winters to compare; {fmt.int(rows.filter((r) => ok(r.percentile) && r.percentile < 25).length)} sit in their bottom quarter for the date and {fmt.int(rows.filter((r) => ok(r.percentile) && r.percentile > 75).length)} in their top quarter.</p>
          </>}
        </Load>
        {pick ? <SiteFan id={pick} /> : null}
      </Chapter>

      <Chapter kicker="Slow starts" title="Is a slow start a bad winter?" dek="How well snow in early December predicts snow on 1 April, region by region. A correlation of 1 would mean December tells you everything; 0 means it tells you nothing.">
        <SlowStart />
      </Chapter>

      <Chapter kicker="Elevation" title="How high do you need to go?" dek="Today's snow at every station in a region against its height. The snow line is where stations start to have snow on the ground.">
        <HowHigh region={params.region ?? "Rockies US"} />
      </Chapter>

      <Chapter kicker="Long records" title="The longest station records" dek="Decades of daily snow at the famous long-record stations of the Alps and North America, each with this season drawn inside its fan. Japan's ski towns join when their records land.">
        <Heroes />
      </Chapter>

      <Sources items={[{ name: "USDA NRCS SNOTEL", through: asOf }, { name: "BC River Forecast Centre snow pillows", through: asOf }, { name: "national weather services' snow stations (see About)" }]} />
    </>
  );
}

function SiteFan({ id }: { id: string }) {
  const one = useQuery("station_one", { STATION: id });
  const clim = useQuery("station_clim", { STATION: id });
  const curve = useQuery("station_curve", { STATION: id });
  const st = one.rows[0];
  const hemi = st?.hemisphere === "south" ? "south" : "north";
  const td = todayDos(TODAY, hemi);
  const unit = clim.rows[0]?.measure === "swe" ? "mm" : "cm";
  const now: Pt[] = curve.rows.filter((r) => r.season === td.season).map((r) => ({ dos: r.dos, v: r.value }));
  const last: Pt[] = curve.rows.filter((r) => r.season === td.season - 1).map((r) => ({ dos: r.dos, v: r.value }));
  return (
    <div style={{ marginTop: "22px" }} class="card">
      <div style={{ display: "flex", justifyContent: "space-between", gap: "12px", alignItems: "baseline", flexWrap: "wrap" }}>
        <h3>{st?.name ?? "Station"}</h3>
        <button class="btn" onClick={() => setParams({ site: null }, true)}>Close</button>
      </div>
      {st ? <p class="small" style={{ margin: "2px 0 8px" }}>{netName(st.source)} at {fmt.elev(st.elev_m)}{realNormal({ measure: st.now_measure, median: st.median }) && ok(st.pct_of_median) ? `; ${fmt.pct0(st.pct_of_median)} of normal on ${fmt.day(st.as_of)}` : ""}{ok(st.percentile) ? `; ${rankWords(st.percentile)}` : ""}. {unit === "mm" ? `Snow water in ${unitOf("water")}.` : `Snow depth in ${unitOf("depth")}.`}</p> : null}
      <Load q={clim} h={300} soon="This site's season inside its history fan." empty="This site has no 1991-2020 normal to draw.">
        {(rows) => <FanChart clim={rows as any} now={now} last={last} unit={unit} hemi={hemi} label={`Snow at ${st?.name ?? id}`} seasonLabel={fmt.season(td.season)} lastLabel={fmt.season(td.season - 1)} />}
      </Load>
    </div>
  );
}

function SlowStart() {
  const q = useQuery("slow_start");
  return (
    <Load q={q} h={220} soon="The correlation of early-December snow with 1 April snow, by region.">
      {(rows) => {
        const all = rows.filter((r) => ok(r.r));
        const low = rows.reduce((a, r) => a + (r.n_low ?? 0), 0), stillLow = rows.reduce((a, r) => a + (r.still_low ?? 0) * (r.n_low ?? 0), 0);
        return <>
          <RankedDots label="Rank correlation of 3 December with 1 April snow water, by region" vfmt={(v) => fmt.dec(v, 2)} zero top={1} nameW={190}
            rows={all.map((r) => ({ key: r.region, name: r.region, v: r.r, color: "var(--accent-2)",
              tip: <div><b>{r.region}</b><div>Correlation over {fmt.int(r.n_seasons)} seasons: {fmt.dec(r.r, 2)}</div><div>Over {fmt.int(r.n_site_seasons)} site-seasons at {fmt.int(r.n_sites)} sites: {fmt.dec(r.r_sites, 2)}</div><div class="t">Seasons {r.first_season} to {r.last_season}</div></div> }))} />
          <p class="lede">Every region sits between {fmt.dec(Math.min(...all.map((r) => r.r)), 2)} and {fmt.dec(Math.max(...all.map((r) => r.r)), 2)}: December says something, not everything. Of the {fmt.int(low)} site-seasons that stood under 70% of normal on 3 December, {fmt.pct(stillLow / low)} were still under 90% on 1 April; the rest caught up.</p>
          <p class="tiny">Snow pillows (SNOTEL and BC) with a complete season and a normal of {th("water", 10)} or more on 3 December. The correlation over seasons uses each season's median site in the region, since one storm hits many sites at once. Spearman rank correlation: 1 means the order of seasons in December is the order in April.</p>
        </>;
      }}
    </Load>
  );
}

function HowHigh({ region }: { region: string }) {
  const regions = useQuery("elev_regions");
  const q = useQuery("elev_now", { REGION: region });
  return (
    <>
      {regions.status === "ok" ? <div style={{ marginBottom: "12px" }}><Seg label="Region" value={region} options={regions.rows.map((r) => [r.ski_region, r.ski_region])} onChange={(v) => setParams({ region: v }, true)} /></div> : null}
      <Load q={q} h={320} soon="Today's snow against elevation, region by region, with the snow line.">
        {(rows) => {
          // the snow line: the lowest height above which three in four stations have 10 cm or more (4 in)
          const sorted = [...rows].filter((r) => ok(r.elev_m) && ok(r.depth_cm)).sort((a, b) => a.elev_m - b.elev_m);
          let line: number | null = null;
          for (let i = 0; i < sorted.length - 4; i++) {
            const above = sorted.slice(i);
            if (above.filter((r) => r.depth_cm >= 10).length / above.length >= 0.75) { line = sorted[i].elev_m; break; }
          }
          const asOf = rows.reduce((m, r) => (String(r.as_of) > m ? String(r.as_of) : m), "");
          return <>
            <Scatter label={`Snow depth against elevation in ${region}`} xLabel={`station height, ${unit("elev")}`} yLabel={unit("depth")} xfmt={(v) => fmt.int(v)} yfmt={(v) => num("depth", v)}
              pts={sorted.map((r: Row) => ({ key: String(r.station_id), x: toU("elev", r.elev_m), y: toU("depth", r.depth_cm), color: (r.n_seasons ?? 0) >= 10 ? pctileColor(r.percentile) : "var(--ghost)",
                tip: <div><b>{r.name}</b><div>{fmt.elev(r.elev_m)}: {fmt.depth(r.depth_cm)} on {fmt.day(r.as_of)}</div>{realNormal(r) && ok(r.pct_of_median) ? <div>{fmt.pct0(r.pct_of_median)} of normal{r.measure === "swe" ? " (snow water)" : ""}</div> : null}{ok(r.percentile) && (r.n_seasons ?? 0) >= 10 ? <div class="t">{rankWords(r.percentile, r.n_seasons)}</div> : null}</div> }))} />
            <p class="small">{line != null ? <>Right now, three in four stations above about <b>{units() === "us" ? `${fmt.int(Math.round(toU("elev", line) / 100) * 100)} ft` : fmt.elev(Math.round(line / 50) * 50)}</b> have {th("depth", 10)} of snow or more.</> : `Fewer than three in four stations have ${th("depth", 10)} of snow at any height yet.`} {fmt.int(sorted.length)} stations, latest readings to {asOf ? fmt.day(asOf) : ""}. Colour is where today sits among each station's own past winters on this date.</p>
          </>;
        }}
      </Load>
    </>
  );
}

function Heroes() {
  const list = useQuery("hero_stations");
  const td = todayDos(TODAY, "north");
  return (
    <Load q={list} h={300} soon="Fan charts for the hero long-record stations.">
      {(rows) => <>
        <FanLegend seasonLabel={fmt.season(td.season)} lastLabel={fmt.season(td.season - 1)} />
        <div class="split even" style={{ marginTop: "14px" }}>{rows.map((s) => <HeroFan s={s} />)}</div>
      </>}
    </Load>
  );
}
function HeroFan({ s }: { s: Row }) {
  const id = String(s.station_id);
  const clim = useQuery("station_clim", { STATION: id });
  const curve = useQuery("station_curve", { STATION: id });
  const hemi = s.lat < 0 ? "south" : "north";
  const td = todayDos(TODAY, hemi);
  const unit = clim.rows[0]?.measure === "swe" ? "mm" : "cm";
  return (
    <div>
      <h3>{s.name}</h3>
      <p class="small" style={{ margin: "2px 0 6px" }}>{fmt.elev(s.elev_m)}, records since {String(s.first_date).slice(0, 4)}. {unit === "mm" ? `Snow water, ${unitOf("water")}.` : `Snow depth, ${unitOf("depth")}.`}</p>
      <Load q={clim} h={240} soon="">
        {(rows) => <FanChart h={240} legend={false} clim={rows as any} unit={unit} hemi={hemi} label={`Snow at ${s.name}`} seasonLabel={fmt.season(td.season)} lastLabel={fmt.season(td.season - 1)}
          now={curve.rows.filter((r) => r.season === td.season).map((r) => ({ dos: r.dos, v: r.value }))} last={curve.rows.filter((r) => r.season === td.season - 1).map((r) => ({ dos: r.dos, v: r.value }))} />}
      </Load>
    </div>
  );
}
