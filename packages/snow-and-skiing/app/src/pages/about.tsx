// About: every source with its licence, what it gives and the date its data runs through; then how the numbers are
// made, in plain words.
import { useQuery } from "../api";
import { fmt, th, units, toU, num, unit, ok } from "../format";
import { Chapter, Load } from "../ui";

export function AboutPage() {
  const credits = useQuery("credits");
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
            <p>For most ski areas in central and eastern Europe, Scandinavia, the Andes, New Zealand, Australia and the rest of Asia, no measuring station nearby checks the snow models, so their depths could be right or badly wrong. In Hokkaido and most of Honshu the check ran and found the models too far off. These pages show only where each day sits among the area's own 1991-2020 winters, which the weather model gets right far more often than the depth. They show no depths, no chance of a good base and no season length, and the planner lists them last, unranked.</p>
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

/** The mountain snow model and its check, region by region, from the held-out scores. The rule, the headline scores and
 *  the two tuned values quoted here are read from mountain_gate, so a retune or a new rule changes the page. */
function MountainModel() {
  const q = useQuery("mountain_gate");
  const us = units() === "us";
  const bias = (cm: number | null | undefined) => (ok(cm) ? `${cm > 0 ? "+" : cm < 0 ? "-" : ""}${num("depth", Math.abs(toU("depth", cm)))} ${unit("depth")}` : "");
  const temp = (c: number) => (us ? `${Math.round(c * 1.8 + 32)} °F` : `${c.toFixed(1)} °C`);
  const g = q.rows[0];
  return (
    <Chapter title="The mountain snow model" dek={`A weather model's ground sits far below most ski areas: Niseko's ${th("dist", 9)} cell lies at ${fmt.elev(334)}, while its lifts run from ${fmt.elev(257)} to ${fmt.elev(1183)}. So its snow reads low. Snowline moves the weather up the mountain, builds the snowpack there, and uses it only where it checks out.`}>
      <Load q={q} h={300} soon="The model, its check and the held-out scores by region.">
        {(rows) => (
          <div class="split even">
            <div>
              <h3>What it is</h3>
              <p>A day-by-day snow model at each area's mid height. It takes ERA5-Land's temperature and moves it up the mountain at {us ? `${(g.lapse_c_per_km * 1.8 * 0.3048).toFixed(1)} °F per 1,000 ft` : `${g.lapse_c_per_km.toFixed(1)} °C per km`}, and ERA5's precipitation, which grows with height up to a cap. Precipitation falls as snow below about {temp(g.tsnow_c - 1)} and as rain above about {temp(g.tsnow_c + 1)}; snow melts by degree-days, faster as the sun climbs, and settles as it ages, which gives a depth.</p>
              <h3>How it was checked</h3>
              <p>Its settings were tuned on {fmt.int(g.all_n)} measuring stations that ski areas link to, in two halves: tuned on one half and scored on the other, then the reverse, so every station scored it without having shaped it. Across them the model's weekly chance of a good base was off by {fmt.int(g.all_p_base_model * 100)} points on average, against {fmt.int(g.all_p_base_raw * 100)} for the raw weather model.</p>
              <p>In each region, a source (the model, or the weather model's own snow) passes when its base-chance error is {fmt.int(g.max_p_base_error * 100)} points or less and its median peak within {bias(g.max_abs_median_peak_bias_cm).replace("+", "")} of the stations'. A region with {fmt.int(g.min_held_out_stations)} or more check stations takes the passing source with the smaller error, unless it ranks today against normal more than {g.rank_tolerance} worse than the other. That choice reaches an area only where {fmt.int(g.min_nearby_stations)} or more of the region's check stations lie within {th("dist", g.max_station_distance_km)}; every other area takes a station below the lifts with a long record, or reads only against its own normal. Every area's page says which way its snow is read.</p>
            </div>
            <div>
              <h3>Held-out scores by region</h3>
              <div class="scrollx">
                <table class="table">
                  <thead><tr><th>Region</th><th class="r">Check stations</th><th class="r">Base-chance error, model / weather model (points)</th><th class="r">Median peak bias, model / weather model</th><th class="r">Rank, model / weather model</th><th>Uses</th></tr></thead>
                  <tbody>{rows.map((r) => <tr><td>{r.gate_region}</td><td class="r">{fmt.int(r.n)}</td><td class="r">{fmt.int(r.p_base_model * 100)} / {fmt.int(r.p_base_raw * 100)}</td><td class="r">{bias(r.peak_bias_model)} / {bias(r.peak_bias_raw)}</td><td class="r">{fmt.dec(r.rank_model, 2)} / {fmt.dec(r.rank_raw, 2)}</td>
                    <td>{r.choice === "model" ? (r.areas_model ? `the model, at ${fmt.int(r.areas_model)} areas` : "the model, at no area (none without a station nearby)") : r.choice === "raw" ? `the weather model's own snow, at ${fmt.int(r.areas_checked_raw)} areas` : "neither"}</td></tr>)}</tbody>
                </table>
              </div>
              <p class="tiny">Base-chance error: the average miss, in percentage points, of the weekly chance of a day with a {th("depth", 75)} base ({th("water", 200)} of snow water at snow pillows). Median peak bias: the source's median season peak minus the stations'. Rank: how well the source orders each date against its own normal, the measure behind "more than in 20 of 30 past winters" (1 is perfect). Regions with no check station (Scandinavia, the Andes, New Zealand, Australia, the rest of Asia) cannot pass.</p>
            </div>
          </div>
        )}
      </Load>
    </Chapter>
  );
}
