// About: every source with its licence, what it gives and the date its data runs through; then how the numbers are
// made, in plain words.
import { useQuery, type Row } from "../api";
import { fmt, th, units, toU, num, unit, ok } from "../format";
import { Chapter, Load } from "../ui";

// The mountain model's inputs and its gap fill, as the credits read them now; the credits table is built by the data
// builders, and these rows say what each source gives this app since round F.
const GIVES: Record<string, () => string> = {
  era5_land: () => `Hourly air temperature near the ground on a ${th("dist", 9)} grid since 1990, the mountain snow model's temperature, and the snow depth behind areas read only against their own normal`,
  era5: () => `Hourly precipitation on a ${th("dist", 25)} grid since 1990, the mountain snow model's precipitation, and daily snowfall for powder-day odds where no station measures new snow`,
};
const IFS: Row = {
  key: "ecmwf_ifs", source: "ECMWF IFS open data, via Open-Meteo's open data on AWS", link: "https://registry.opendata.aws/open-meteo/",
  gives: "Hourly temperature and precipitation for the days after ERA5-Land's last day, so the mountain snow model reaches yesterday; those days are marked provisional and replaced when ERA5-Land arrives. Only whole past days are used, never forecast hours.",
  licence: "CC BY 4.0", attribution: "Contains modified ECMWF open data (IFS). Data via Open-Meteo.com (open data on AWS).",
};

export function AboutPage() {
  const q = useQuery("credits");
  const paths = useQuery("snow_paths");
  const modelThrough = paths.rows.find((r) => r.snow_source === "mountain_model")?.through ?? null;
  const credits = q.status === "ok" ? { ...q, rows: [...q.rows.map((r) => (GIVES[r.key] ? { ...r, gives: GIVES[r.key]() } : r)), ...(q.rows.some((r) => r.key === "ecmwf_ifs") ? [] : [{ ...IFS, through: modelThrough }])] } : q;
  return (
    <>
      <section class="hero">
        <p class="kicker">About</p>
        <h1>Sources, licences and methods</h1>
        <p class="dek">Snowline is built from open data: volunteer maps of every ski area, national snow networks, satellite snow cover, and a snow model run on a weather model's record. Here is where each number comes from, and how far each source runs.</p>
      </section>
      <Chapter title="Sources">
        <Load q={credits} h={400} soon="The full credits table, built from each data builder's notes. Until then: OpenSkiMap and OpenStreetMap contributors (ODbL) for ski areas, runs and lifts; Wikidata (CC0); Mapzen Terrarium terrain tiles; Natural Earth (public domain) for the maps.">
          {(rows) => (
            <div class="scrollx">
              <table class="table">
                <thead><tr><th>Source</th><th>What it gives</th><th>Licence</th><th class="r">Data through</th></tr></thead>
                <tbody>{rows.map((r) => <tr>
                  <td>{r.link ? <a href={r.link} target="_blank" rel="noopener">{r.source}</a> : r.source}{r.attribution ? <div class="tiny">{r.attribution}{r.key === "meteofrance" && r.through ? ` Last updated ${fmt.dayYear(r.through)}.` : ""}</div> : null}</td>
                  <td>{r.gives}</td><td>{r.licence}</td><td class="r">{r.through ? fmt.dayYear(r.through) : ""}</td></tr>)}</tbody>
              </table>
            </div>
          )}
        </Load>
      </Chapter>
      <Chapter title="How the numbers are made">
        <div class="split even">
          <div>
            <h3>Normal</h3>
            <p>Normal is the median of the 1991-2020 winters for the same day of the season: half of those winters had more snow on that day, half had less. It is never an average of whatever years a station happens to have.</p>
            <h3>Seasons</h3>
            <p>A season runs from 1 August to 31 July in the north and from 1 February to 31 January in the south, named by the year it starts: 2026-27 began on 1 August 2026.</p>
            <h3>Complete seasons only</h3>
            <p>A station's season counts only when at least 90% of its days in the season were measured. A trend uses only stations with 30 or more complete seasons. A missing day stays missing; it is never read as no snow.</p>
          </div>
          <div>
            <h3>Which snow belongs to a ski area</h3>
            <p>Each ski area takes its snow from the nearest good measuring station within {th("dist", 30)} ({th("dist", 50)} in flat country) whose height sits inside the area's base-to-summit range, give or take {th("elev", 300)}. In the US, with no such station, it takes the University of Arizona's {th("dist", 4)} snow model. Elsewhere it takes Snowline's mountain snow model where that passed its check in the area's region (below). Where it did not, the area takes a station below the lifts if one has a long record, marked "measured below the lifts"; failing that, the area is read only against its own normal.</p>
            <h3>Against its own normal only</h3>
            <p>For about 1,500 ski areas (most of Japan, Scandinavia, the Andes, New Zealand, Australia and the rest of Asia) nothing checks the snow models well enough, because the weather model reads too low or too warm there and no station nearby says by how much. Their pages show only where each day sits among the area's own 1991-2020 winters, which the weather model gets right far more often than the depth. They show no depths, no chance of a good base and no season length, and the planner lists them last, unranked.</p>
            <h3>Snow water</h3>
            <p>Snow water is how much water the snowpack holds, in {units() === "us" ? "inches" : "millimetres"}. Snow pillows in the western US and Canada weigh the snow, so they report snow water rather than depth; {th("water", 300)} of snow water is roughly {units() === "us" ? "3 ft" : "a metre"} of settled snow.</p>
            <h3>Measured, not forecast</h3>
            <p>Snowline makes no forecasts; the odds by week are simply how often past seasons had snow that week. ERA5-Land arrives about six days late, so for the days since, the mountain snow model runs on the weather ECMWF's forecast model recorded for those days, never on its forecast. Those days are provisional, drawn dashed, and replaced when the reanalysis arrives.</p>
            <h3>Feet or metres</h3>
            <p>The Feet and Metres switch at the top of every page shows heights, snow and distances in US units or in metric, and this browser remembers the choice. The data and the sums behind it stay metric. Thresholds read as round numbers in each system, so the test for a good base reads 30 inches under Feet and 75 centimetres under Metres; it is the same test.</p>
          </div>
        </div>
      </Chapter>
      <MountainModel />
    </>
  );
}

/** The mountain snow model and its check, region by region, from the held-out scores. */
function MountainModel() {
  const q = useQuery("mountain_gate");
  const us = units() === "us";
  const bias = (cm: number | null | undefined) => (ok(cm) ? `${cm > 0 ? "+" : cm < 0 ? "-" : ""}${num("depth", Math.abs(toU("depth", cm)))} ${unit("depth")}` : "");
  return (
    <Chapter title="The mountain snow model" dek={`A weather model's ground sits far below most ski areas: Niseko's ${th("dist", 9)} cell lies at ${fmt.elev(334)}, while its lifts run from ${fmt.elev(257)} to ${fmt.elev(1183)}. So its snow reads low. Snowline moves the weather up the mountain, builds the snowpack there, and uses it only where it checks out.`}>
      <div class="split even">
        <div>
          <h3>What it is</h3>
          <p>A day-by-day snow model at each area's mid height. It takes ERA5-Land's temperature and moves it up the mountain at {us ? "2.6 °F per 1,000 ft" : "4.8 °C per km"}, and ERA5's precipitation, which grows with height up to a cap. Precipitation falls as snow below about {us ? "29 °F" : "-1.4 °C"} and as rain above about {us ? "33 °F" : "0.6 °C"}; snow melts by degree-days, faster as the sun climbs, and settles as it ages, which gives a depth.</p>
          <h3>How it was checked</h3>
          <p>Its settings were tuned on 1,108 measuring stations that ski areas link to, in two halves: tuned on one half and scored on the other, then the reverse, so every station scored it without having shaped it. Across them the model's weekly chance of a good base was off by 8 points on average, against 18 for the raw weather model.</p>
          <p>A region uses the model only if it has 3 or more check stations, the model's base-chance error there is 15 points or less and its median peak within {us ? "14 in" : "35 cm"} of the stations, and it does better than the raw weather model. Every area's page says which way its snow is read.</p>
        </div>
        <div>
          <h3>Held-out scores by region</h3>
          <Load q={q} h={300} soon="The model's held-out scores by region.">
            {(rows) => (
              <div class="scrollx">
                <table class="table">
                  <thead><tr><th>Region</th><th class="r">Check stations</th><th class="r">Base-chance error, model (points)</th><th class="r">Raw weather model (points)</th><th class="r">Peak, model against stations</th><th>Uses</th></tr></thead>
                  <tbody>{rows.map((r) => <tr><td>{r.gate_region}</td><td class="r">{fmt.int(r.n)}</td><td class="r">{fmt.int(r.p_base_model * 100)}</td><td class="r">{fmt.int(r.p_base_raw * 100)}</td><td class="r">{bias(r.peak_bias_model)}</td>
                    <td>{r.choice === "model" ? "the model" : r.choice === "raw" ? "the weather model" : "neither"}</td></tr>)}</tbody>
                </table>
              </div>
            )}
          </Load>
          <p class="tiny">Base-chance error: the average miss, in percentage points, of the weekly chance of a day with a {th("depth", 75)} base ({th("water", 200)} of snow water at snow pillows). Peak: the median season peak against the stations'. Where a region uses neither, its areas with no good station nearby take a station below the lifts if one has a long record, else only their own normal. Regions with no check station (Scandinavia, the Andes, New Zealand, Australia, the rest of Asia) cannot pass, so their areas are read only against their own normal unless a station below the lifts has a long record.</p>
        </div>
      </div>
    </Chapter>
  );
}
