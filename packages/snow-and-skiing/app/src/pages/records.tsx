// Records: storms of record (biggest 24 h and 3-day snowfalls, deepest snowpacks, against a human silhouette); this
// day in history at the long-record stations; white Christmas odds.
import { useQuery, type Row } from "../api";
import { RankedDots, YearBars } from "../charts";
import { fmt, ok, todayDos, th, num, toU, unit, units, today } from "../format";
import { netName } from "../ski";
import { countryName } from "./mountains";
import { Chapter, Load, Sources } from "../ui";

/** A stack of snow beside a person 1.8 m (6 ft) tall: the depth reads at human scale. */
const personTall = () => (units() === "us" ? "6 ft" : "1.8 m");
function Silhouette({ cm, label }: { cm: number; label: string }) {
  const H = 200, T = 20, scale = H / Math.max(cm, 200), ground = H + T;
  const person = 180 * scale, snow = cm * scale, r = Math.min(4, snow / 2);
  return (
    <svg width={132} height={ground + 2} style={{ flex: "none", display: "block" }} role="img" aria-label={`${label}: ${fmt.depth(cm)} of snow beside a person ${personTall()} tall`}>
      <path d={`M6,${ground}v${-(snow - r)}a${r},${r} 0 0 1 ${r},${-r}h${56 - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${snow - r}z`} style={{ fill: "var(--more-1)" }} />
      <text x={34} y={ground - snow - 6} text-anchor="middle" style={{ fontFamily: "var(--cond)", fontSize: "13px", fontWeight: 600, fill: "var(--ink)" }}>{fmt.depth(cm)}</text>
      <g transform={`translate(96, ${ground - person}) scale(${person / 180})`} style={{ fill: "var(--ink-3)" }}>
        <circle cx={0} cy={12} r={11} /><rect x={-13} y={26} width={26} height={70} rx={10} /><rect x={-12} y={90} width={10} height={90} rx={5} /><rect x={2} y={90} width={10} height={90} rx={5} />
      </g>
      <line x1={0} x2={132} y1={ground + 0.5} y2={ground + 0.5} style={{ stroke: "var(--rule)" }} />
    </svg>
  );
}

export function RecordsPage({ params: _ }: { params: Record<string, string> }) {
  const storms = useQuery("storms_of_record");
  const day = useQuery("this_day", { DOS: String(todayDos(today()).dos) });
  const xmas = useQuery("white_christmas");
  return (
    <>
      <section class="hero">
        <p class="kicker">Records</p>
        <h1>The biggest storms, the deepest snow</h1>
        <p class="dek">The most snow to fall in a day and in three days, the deepest snowpacks ever measured, what today has looked like for a century, and the odds of a white Christmas.</p>
      </section>

      <Chapter kicker="Storms of record" title="The most snow in a day, and in three days" dek={`Each station's own record, checked: a big snowfall counts only when the snow on the ground rose the same day, and a deep snowpack only when the days around it agree. A day over ${th("depth", 150)} counts as confirmed only when a station within ${th("dist", 30)} recorded at least half as much that day or the next; the others are marked reported, unconfirmed. The person beside each stack is ${personTall()} tall.`}>
        <Load q={storms} h={420} soon="Storms of record from the station records table, checked for quality.">
          {(rows) => {
            const kinds: [string, string][] = [["24h", "Most in 24 hours"], ["3day", "Most in three days"], ["depth", "Deepest snow on the ground"]];
            return <div class="cols-3">{kinds.map(([k, title]) => {
              const list = rows.filter((r) => r.kind === k).sort((a, b) => b.value_cm - a.value_cm).slice(0, 8);
              const top = list.find((r) => r.confirmed !== false);
              return <div>
                <h4>{title}</h4>
                {top ? <div style={{ margin: "12px 0 14px" }}><Silhouette cm={top.value_cm} label={title} /><p class="small" style={{ margin: "8px 0 0" }}><b>{fmt.depth(top.value_cm)}</b> at {top.name}, {countryName(top.country)}, {k === "3day" && top.end_date ? `${fmt.day(top.date)} to ${fmt.dayYear(top.end_date)}` : fmt.dayYear(top.date)}</p></div> : null}
                <RankedDots label={title} vfmt={(v) => `${num("depth", v)} ${unit("depth")}`} nameW={150} rows={list.map((r: Row) => ({ key: `${r.station_id}-${r.date}`, name: r.confirmed === false ? `${r.name} (unconfirmed)` : r.name, v: toU("depth", r.value_cm), color: r.confirmed === false ? "var(--ghost)" : "var(--more-2)",
                  tip: <div><b>{r.name}</b><div>{fmt.depth(r.value_cm)} on {fmt.dayYear(r.date)}</div>{r.confirmed === false ? <div>Reported, unconfirmed: no station within {th("dist", 30)} recorded even half of it that day or the next.</div> : null}<div class="t">{netName(r.source)}, {fmt.elev(r.elev_m)}, {countryName(r.country)}</div></div> }))} />
              </div>;
            })}</div>;
          }}
        </Load>
      </Chapter>

      <Chapter kicker="This day in history" title={`${fmt.day(today())}, every year`} dek="Snow on the ground on today's date at the longest-record stations, every year they measured it. Each column is a year.">
        <Load q={day} h={260} soon="Today's date in every year at the long-record stations.">
          {(rows) => {
            const by = new Map<string, Row[]>();
            for (const r of rows) { if (!by.has(r.name)) by.set(r.name, []); by.get(r.name)!.push(r); }
            const pick = [...by.entries()].filter(([, v]) => v.length >= 40).sort((a, b) => b[1].length - a[1].length).slice(0, 4).map(([k]) => k);
            const yr = today().getUTCFullYear(), from = Math.min(...pick.flatMap((n) => by.get(n)!.map((r) => Number(r.year))));
            // one panel a station, on one year axis: a single date's depth has no thread from year to year, so each
            // year is a column, and each station keeps its own scale
            return <div class="split even" style={{ gap: "28px 40px" }}>{pick.map((n) => {
              const v = by.get(n)!, now = v.find((r) => Number(r.year) === yr), deep = [...v].sort((a, b) => b.depth_cm - a.depth_cm)[0];
              const bare = v.filter((r) => r.depth_cm < 1).length;
              const d = v.map((r) => Number(r.depth_cm)).sort((a, b) => a - b), med = (d[Math.floor((d.length - 1) / 2)] + d[Math.ceil((d.length - 1) / 2)]) / 2;
              return <div>
                <h4>{n}</h4>
                <p class="small" style={{ margin: "2px 0 6px" }}>{now ? `${fmt.depth(now.depth_cm)} this year. ` : ""}Deepest on this date: {fmt.depth(deep.depth_cm)}, in {deep.year}. Median {fmt.depth(med)}; bare in {bare} of {v.length} years.</p>
                <YearBars label={`Snow depth on today's date at ${n}, by year`} from={from} to={yr} pick={yr} yLabel={unit("depth")} vfmt={(x) => `${num("depth", x)} ${unit("depth")}`} rows={v.map((r) => ({ year: Number(r.year), v: toU("depth", r.depth_cm) }))} />
              </div>;
            })}</div>;
          }}
        </Load>
      </Chapter>

      <Chapter kicker="25 December" title="White Christmas odds" dek={`The chance of at least ${th("depth", 2.5)} of snow on the ground on Christmas morning, 1991-2020, at the station nearest each of the biggest ski areas. US figures are NOAA's own normals; elsewhere they are counted from the station's daily record.`}>
        <Load q={xmas} h={420} soon="White Christmas odds by station.">
          {(rows) => <RankedDots label="White Christmas odds" vfmt={(v) => fmt.pct(v)} nameW={200} top={1} rows={[...rows].sort((a, b) => b.p_white - a.p_white || a.area_name.localeCompare(b.area_name)).map((r) => ({ key: String(r.area_id), name: r.area_name, v: r.p_white, color: "var(--accent-2)",
            tip: <div><b>{r.area_name}</b><div>{fmt.pct(r.p_white)} of Christmases white, {fmt.int(r.n_years)} years</div><div class="t">At {r.station_name}, {fmt.elev(r.elev_m)}</div></div> }))} />}
        </Load>
      </Chapter>

      <Sources items={[{ name: "NOAA GHCN-Daily and U.S. Climate Normals" }, { name: "NRCS SNOTEL" }, { name: "Environment Canada" }, { name: "MeteoSwiss, SLF, Météo-France, GeoSphere Austria, DWD" }]} />
    </>
  );
}

export { ok };
