// The Fed and the economy: the next meeting's prices, past meetings' price on what happened, and CPI and jobs bracket
// markets against the first print. URL: #/fed?v=&d=&s=
import { useState } from "preact/hooks";
import { scaleLinear } from "d3-scale";
import { useQuery, fact, type Row } from "../api";
import { setParams } from "../route";
import { fmt, venueName, venueColor, toDate, n, outcomeName } from "../format";
import { Load, PageHead, Section, Seg, VenueSources, Legend } from "../ui";
import { LineChart, EventPaths, TableView, useWidth } from "../charts";

// the two outcomes that carry the meeting get the strong colours (hold in ink, a 25 bp hike in brown); the three small
// ones are thin dashed greys, each labelled at its end. None is a venue colour or the up and down colours.
const OUT_COLOR: Record<string, string> = { hold: "var(--fed-hold)", hike_25: "var(--fed-hike)", cut_25: "var(--fed-minor)", cut_50: "var(--fed-minor)", hike_50: "var(--fed-minor)" };
const OUT_MINOR = new Set(["cut_25", "cut_50", "hike_50"]);
const RELEASES = 12;

/** The releases with a first print, newest first, at most RELEASES of them. */
function releases(rows: Row[]) {
  const ms = [...new Set(rows.filter((r) => n(r.first_print) != null).map((r) => String(r.reference_month)))].sort().reverse().slice(0, RELEASES);
  return ms.map((m) => {
    const rs = rows.filter((r) => String(r.reference_month) === m).sort((a, b) => n(a.bracket_lo)! - n(b.bracket_lo)!);
    const fav = [...rs].sort((a, b) => n(b.price_1d)! - n(a.price_1d)!)[0];
    const hit = rs.find((r) => r.has_print);
    return { m, rs, print: n(rs[0].first_print)!, fav, hit, favHeld: !!fav?.has_print };
  });
}

/** One strip per release on a shared value axis: each bracket a cell from its low to its high edge, shaded by its
 * price the day before; the first print is an ink tick. Brackets change from month to month, so cells sit where their
 * values are, never in fixed columns. */
function BracketStrips({ rows, name, label, unit }: { rows: Row[]; name: string; label: string; unit: string }) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<{ r: Row; y: number; x: number } | null>(null);
  const rel = releases(rows);
  const pct = unit === "percent";
  const v = (x: number) => (pct ? `${x.toFixed(1)}%` : `${Math.round(x)}k`);
  const lows = rel.flatMap((g) => g.rs.map((r) => n(r.bracket_lo)!)), highs = rel.flatMap((g) => g.rs.map((r) => n(r.bracket_hi)).filter((x): x is number => x != null));
  const prints = rel.map((g) => g.print);
  const step = pct ? 0.1 : 25;
  const d0 = Math.min(...lows, ...prints) - step, d1 = Math.max(...highs, ...prints) + step;
  const LW = 58, ch = 28, top = 22;
  const x = scaleLinear().domain([d0, d1]).range([LW, Math.max(LW + 40, w - 8)]);
  const H = top + rel.length * ch + 8;
  const ticks = x.ticks(Math.max(3, Math.floor((w - LW) / 70)));
  return (
    <div class="chart" data-chart={name} ref={ref} role="figure" aria-label={label} onMouseLeave={() => setHov(null)}>
      {w > 0 ? (
        <svg width={w} height={H} role="img" aria-label={label}>
          {ticks.map((t) => <g class="axis"><line class="grid" x1={x(t)} x2={x(t)} y1={top - 4} y2={H - 6} /><text x={x(t)} y={12} text-anchor="middle">{v(t)}</text></g>)}
          {rel.map((g, i) => {
            const y0 = top + i * ch;
            return (
              <g>
                <text class="rlab" x={LW - 8} y={y0 + ch / 2} dy="0.32em" text-anchor="end">{fmt.monthShort(g.m)}</text>
                {g.rs.map((r) => {
                  const lo = n(r.bracket_lo)!, hi = n(r.bracket_hi) ?? Math.min(d1, lo + (pct ? 0.4 : 75));
                  const p = n(r.price_1d) ?? 0;
                  const bx = x(lo) + 0.5, bw = Math.max(1, x(hi) - x(lo) - 1);
                  return <rect x={bx} y={y0 + 3} width={bw} height={ch - 6} rx={2} class="bcell" style={{ fill: `color-mix(in oklab, var(--yes) ${Math.round(Math.min(1, p / 0.6) * 88)}%, var(--bg-2))` }}
                    role="img" aria-label={`${fmt.monthShort(g.m)}, ${r.bracket_label}: ${fmt.cents(p)}${r.has_print ? ", the first print landed here" : ""}`}
                    onMouseEnter={() => setHov({ r, y: y0, x: x(lo) })} />;
                })}
                <line class="print-tick" x1={x(g.print + (pct ? 0.05 : 0))} x2={x(g.print + (pct ? 0.05 : 0))} y1={y0} y2={y0 + ch} />
              </g>
            );
          })}
        </svg>
      ) : null}
      {hov ? <div class="tip" style={{ left: `${Math.max(0, Math.min(hov.x, w - 240))}px`, top: `${hov.y + ch + 4}px` }}><b>{fmt.month(hov.r.reference_month)}: {hov.r.bracket_label}</b><div>Priced {fmt.cents(hov.r.price_1d)} the day before the release</div><div>First published number {pct ? `${Number(hov.r.first_print).toFixed(1)}%` : `${fmt.int(hov.r.first_print)}k`}{hov.r.has_print ? ", in this bracket" : ""}</div></div> : null}
    </div>
  );
}

function pastFinding(rows: Row[], d: string) {
  const key = `price_${d}d`;
  const rs = rows.filter((r) => n(r[key]) != null);
  if (!rs.length) return null;
  const meetings = [...new Set(rs.map((r) => String(r.meeting_date)))];
  const sure = meetings.filter((m) => rs.filter((r) => String(r.meeting_date) === m).every((r) => n(r[key])! >= 0.5)).length;
  const low = [...rs].sort((a, b) => n(a[key])! - n(b[key])!)[0];
  const when = d === "1" ? "The day before" : `${d} days before`;
  return <>{when}, the decision the Fed then made was priced at 50¢ or more at {sure} of {meetings.length} meetings. The lowest was {fmt.cents(low[key])} on {venueName(low.venue)}, before the {fmt.day(low.meeting_date)} meeting, where the Fed {String(low.decision_label).toLowerCase()}.</>;
}

export function FedPage({ params }: { params: Record<string, string> }) {
  const next = useQuery("fed_next");
  const past = useQuery("fed_past");
  const macro = useQuery("macro");
  const v = params.v ?? "kalshi";
  const d = params.d ?? "1";
  const s = params.s ?? "cpi_yoy";
  const meeting = next.rows[0]?.meeting_date;
  const lastDay = (venue: string) => { const rs = next.rows.filter((r) => r.venue === venue); const day = rs.map((r) => String(r.day)).sort().pop(); return rs.filter((r) => String(r.day) === day).sort((a, b) => n(b.price)! - n(a.price)!); };
  const nowV = lastDay(v);
  const board = useQuery("board");
  const facts = useQuery("facts");
  const fedBoard = board.rows.filter((r) => r.question_id === "fed-jan-2027" && r.venue === v).sort((a, b) => n(b.price_now)! - n(a.price_now)!);
  const latest = [...past.rows].filter((r) => r.venue === v && n(r.price_1d) != null).sort((a, b) => String(b.meeting_date).localeCompare(String(a.meeting_date)))[0];
  const ms = macro.rows.filter((r) => r.series === s);
  const rel = releases(ms);
  const allRel = (() => { const m = [...new Set(ms.filter((r) => n(r.first_print) != null).map((r) => String(r.reference_month)))]; return m.map((x) => ms.filter((r) => String(r.reference_month) === x)); })();
  const favHeldAll = allRel.filter((g) => [...g].sort((a, b) => n(b.price_1d)! - n(a.price_1d)!)[0]?.has_print).length;
  const sLabel = s === "cpi_yoy" ? "CPI" : "payrolls";
  const naive = fact(facts.rows, `macro_${s}_naive_hits`), same = fact(facts.rows, `macro_${s}_top_bracket_hits_same_releases`);
  // months inside the shown window with no release here (no market, or no published number)
  const ym = (v: unknown) => toDate(v)!.toISOString().slice(0, 7);
  const shownMonths = rel.map((g) => ym(g.m)).sort();
  const gaps: string[] = [];
  if (shownMonths.length > 1) { const d = new Date(shownMonths[0] + "-01T00:00:00Z"); const end = new Date(shownMonths[shownMonths.length - 1] + "-01T00:00:00Z"); while (d < end) { const k = d.toISOString().slice(0, 7); if (!shownMonths.includes(k)) gaps.push(k + "-01"); d.setUTCMonth(d.getUTCMonth() + 1); } }
  // the marks each explanation reads aloud: a minor outcome now, the meeting whose price climbed most, a release the favourite missed
  const minorNow = nowV.filter((r) => OUT_MINOR.has(String(r.outcome))).sort((a, b) => n(b.price)! - n(a.price)!).map((r) => ({ label: String(r.outcome_label), price: r.price }))[0];
  // never the meeting the finding names: the lowest price at the picked distance
  const lowAt = [...past.rows].filter((r) => n(r[`price_${d}d`]) != null).sort((a, b) => n(a[`price_${d}d`])! - n(b[`price_${d}d`])!)[0];
  const climb = past.rows.filter((r) => n(r.price_30d) != null && n(r.price_1d) != null && String(r.meeting_date) !== String(lowAt?.meeting_date)).sort((a, b) => (n(b.price_1d)! - n(b.price_30d)!) - (n(a.price_1d)! - n(a.price_30d)!))[0];
  const miss = rel.find((g) => g.fav && !g.favHeld && g !== rel[0]) ?? rel.find((g) => g.fav && !g.favHeld);
  return (
    <>
      <PageHead title="The Fed and the economy" lede="Rate decisions and data releases settle on a number published on a known day. That makes them the easiest place to check a market's record. This page shows prices for the next Fed meeting, how past meetings were priced, and inflation and jobs markets against the first published number." />
      <Section title={meeting ? `Prices for the ${fmt.day(meeting)} Fed meeting, by outcome` : "Prices for the next Fed meeting, by outcome"}
        finding={fedBoard.length >= 2 || nowV.length >= 2 ? <>On {venueName(v)}, {fedBoard.length >= 2 ? <>“{outcomeName([fedBoard[0]])}” is priced {fmt.cents(fedBoard[0].price_now)} and “{outcomeName([fedBoard[1]])}” {fmt.cents(fedBoard[1].price_now)}, as on the board</> : <>“{nowV[0].outcome_label}” is priced {fmt.cents(nowV[0].price)} and “{nowV[1].outcome_label}” {fmt.cents(nowV[1].price)}</>}.{latest ? <> At the last meeting, on {fmt.day(latest.meeting_date)}, the Fed {String(latest.decision_label).toLowerCase()}. {venueName(latest.venue)} had priced that at {fmt.cents(latest.price_1d)} the day before.</> : null}</> : null}
        read={minorNow ? <>Each line is one outcome's daily price as traded. The thin dashed lines are the outcomes few expect. <b>{minorNow.label}</b> is priced {fmt.cents(minorNow.price)} now.</> : null}
        method="A gap in a line is a day with no price. A basis point, bp, is a hundredth of a percentage point, so 25 bp is a quarter of a point.">
        <div class="controls"><Seg label="Venue" value={v} onChange={(x) => setParams({ v: x === "kalshi" ? null : x })} options={[["kalshi", "Kalshi"], ["polymarket", "Polymarket"]]} /></div>
        <Load q={next} h={280} soon="Fills in once the score step has built it.">
          {(rows) => {
            const outs = [...new Map(rows.map((r) => [r.outcome, r])).values()].sort((a, b) => a.outcome_order - b.outcome_order);
            // every day the venue priced any outcome; a day an outcome has no price is a null, so its line breaks there
            const days = [...new Set(rows.filter((r) => r.venue === v).map((r) => String(r.day)))].sort();
            const series = outs.map((o) => {
              const by = new Map(rows.filter((r) => r.venue === v && r.outcome === o.outcome).map((r) => [String(r.day), n(r.price)]));
              return { key: o.outcome, label: o.outcome_label, color: OUT_COLOR[o.outcome] ?? "var(--fed-minor)", width: OUT_MINOR.has(o.outcome) ? 1.5 : 2.5, dash: OUT_MINOR.has(o.outcome) ? "4 3" : undefined,
                points: days.map((d) => ({ x: toDate(d)!, y: by.has(d) ? by.get(d)! : null })) };
            });
            return <><LineChart name="fed-next" label="Prices for the next Fed meeting by outcome" series={series} endMax={5} yDomain={[0, 1]} yTicks={[0, 0.25, 0.5, 0.75, 1]} xFmt={(x) => fmt.monthShort(x)} />
              <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} /></>;
          }}
        </Load>
      </Section>

      <Section title="How early the market saw each Fed decision coming" finding={past.status === "ok" ? pastFinding(past.rows, d) : null}
        read={climb ? <>Each upright line is one meeting on one venue, running from the price 30 days before to the price the day before. Before the <b>{fmt.day(climb.meeting_date)}</b> meeting, {venueName(climb.venue)} went from {fmt.cents(climb.price_30d)} to {fmt.cents(climb.price_1d)} on what the Fed then did.</> : null}
        method="The filled dot is the distance picked above, and the open ones are the other two. Under the 50¢ line, the decision was not the favourite.">
        <div class="controls"><Seg label="Days before" value={d} onChange={(x) => setParams({ d: x === "1" ? null : x })} options={[["1", "1 day before"], ["7", "7 days"], ["30", "30 days"]]} /></div>
        <Load q={past} h={280} soon="Fills in once the score step has built it.">
          {(rows) => {
            const key = `price_${d}d`;
            const pick = (d === "30" ? 0 : d === "7" ? 1 : 2) as 0 | 1 | 2;
            const ago = (k: string, r: Row) => n(r[k]) == null ? null : <>{fmt.cents(r[k])} {k === "price_30d" ? "30 days out" : k === "price_7d" ? "a week out" : "the day before"}</>;
            const marks = rows.filter((r) => ["price_30d", "price_7d", "price_1d"].some((k) => n(r[k]) != null)).map((r) => {
              const said = ["price_30d", "price_7d", "price_1d"].map((k) => ago(k, r)).filter(Boolean);
              return { key: `${r.meeting_date}|${r.venue}`, x: toDate(r.meeting_date)!, color: venueColor(r.venue), dx: r.venue === "kalshi" ? -3 : 3,
                prices: [n(r.price_30d), n(r.price_7d), n(r.price_1d)] as [number | null, number | null, number | null],
                aria: `${fmt.day(r.meeting_date)}, ${venueName(r.venue)}: ${fmt.cents(r.price_30d)} 30 days before, ${fmt.cents(r.price_7d)} 7 days before, ${fmt.cents(r.price_1d)} the day before, on ${r.decision_label}`,
                tip: <><b>{fmt.day(r.meeting_date)}</b><div>The Fed {String(r.decision_label).toLowerCase()}. {venueName(r.venue)} priced that at {said.map((x, i) => <>{i ? (i === said.length - 1 ? " and " : ", ") : ""}{x}</>)}.</div></> };
            });
            const low = rows.filter((q) => n(q[key]) != null).sort((a, b) => n(a[key])! - n(b[key])!)[0];
            return <><EventPaths name="fed-past" label="Price on the decision that came, 30, 7 and 1 day before each Fed meeting" marks={marks} pick={pick} h={280} xFmt={(x) => fmt.monthShort(x)}
              note={low ? { key: `${low.meeting_date}|${low.venue}`, label: `${fmt.dayShort(low.meeting_date)} ${String(low.meeting_date).slice(0, 4)}: ${String(low.decision_label).toLowerCase()}` } : undefined} />
              <ul class="legend">{[...new Set(rows.map((r) => String(r.venue)))].map((x) => <li><i class="sw dot" style={{ background: venueColor(x) }} />{venueName(x)}</li>)}<li><i class="sw dot" style={{ background: "var(--ink-2)" }} />{d === "1" ? "The day before" : `${d} days before`}, as picked</li><li><i class="sw hollow-dot" />The other two distances</li></ul>
              <TableView rows={rows} cols={[{ key: "meeting_date", label: "Meeting", fmt: fmt.day }, { key: "decision_label", label: "Decision" }, { key: "venue", label: "Venue", fmt: venueName }, { key: "price_1d", label: "1 day", fmt: fmt.cents, num: true }, { key: "price_7d", label: "7 days", fmt: fmt.cents, num: true }, { key: "price_30d", label: "30 days", fmt: fmt.cents, num: true }]} /></>;
          }}
        </Load>
      </Section>

      <Section title={`${s === "cpi_yoy" ? "Inflation, CPI year on year" : "Jobs added, payrolls"}: the market the day before, against the first published number`}
        finding={allRel.length ? <>The {sLabel} range priced highest the day before held the first published number in {favHeldAll} of {allRel.length} Kalshi releases.{naive && same ? <> Guessing last month's number would have been right {fmt.int(naive.value)} times in {fmt.int(naive.n)}. The market was right {fmt.int(same.value)} times in the same {fmt.int(same.n)}.</> : null}</> : null}
        read={miss ? <>Each cell is a range of values, and the stronger its colour, the higher it was priced. The upright tick is the number as first published. In <b>{fmt.month(miss.m)}</b>, the range priced highest was {String(miss.fav.bracket_label)} at {fmt.cents(miss.fav.price_1d)}, and the number landed outside it.</> : null}
        method={<>Kalshi only. The last {RELEASES} releases with a published number, newest first.{gaps.length ? <> {gaps.map((g) => fmt.month(g)).join(" and ")} had no market or no release.</> : null}</>}>
        <div class="controls"><Seg label="Series" value={s} onChange={(x) => setParams({ s: x === "cpi_yoy" ? null : x })} options={[["cpi_yoy", "Inflation"], ["payrolls", "Jobs"]]} /></div>
        <Load q={macro} h={360} soon="Fills in once the score step has built it.">
          {() => <>
            <BracketStrips name="macro" label="Range prices the day before each release, with the first published number" rows={ms} unit={ms[0]?.unit ?? "percent"} />
            <ul class="legend"><li><span class="grad-key">0¢<i class="sw grad" />60¢ or more</span>price the day before</li><li><i class="sw tick" style={{ background: "var(--ink)" }} />First published number</li></ul>
          </>}
        </Load>
      </Section>
      <ReleaseWeek />
      <VenueSources venues={["kalshi", "polymarket"]} extra={[{ name: "Federal Reserve Board" }, { name: "Bureau of Labor Statistics" }]} />
    </>
  );
}

const RW: Record<string, { label: string; color: string; said: string }> = {
  fed: { label: "Fed decisions", color: "var(--fed-hold)", said: "Fed decisions" },
  cpi: { label: "Inflation, CPI", color: "var(--c3)", said: "inflation numbers" },
  payrolls: { label: "Jobs, payrolls", color: "var(--c4)", said: "jobs numbers" },
};
const hoursWords = (h: number) => (h === 0 ? "the last hour" : h % 24 === 0 ? (h === 24 ? "a day" : h === 168 ? "a week" : `${h / 24} days`) : `${h} hours`);

/** The week before a scheduled number: the price on what happened, averaged over releases, at set hours before it. */
function ReleaseWeek() {
  const q = useQuery("release_hours");
  const at = (s: string, h: number) => q.rows.find((r) => r.series === s && n(r.hours_before) === h);
  const order = ["fed", "cpi", "payrolls"].filter((s) => q.rows.some((r) => r.series === s));
  const mark = at("payrolls", 24);
  return (
    <Section id="release-week" title="What the price knew in the week before the number"
      finding={order.length === 3 ? <>Where the outcome was still in doubt a week before the number, what then happened was priced {fmt.cents(at("fed", 168)?.price)} on average before Fed decisions, {fmt.cents(at("cpi", 168)?.price)} before inflation numbers and {fmt.cents(at("payrolls", 168)?.price)} before jobs numbers. In the last hour those were {fmt.cents(at("fed", 0)?.price)}, {fmt.cents(at("cpi", 0)?.price)} and {fmt.cents(at("payrolls", 0)?.price)}. The rest came out with the number.</> : null}
      read={mark ? <>Each line is one kind of number, with the price on what happened averaged over its releases. A day before the jobs number, it stood at <b>{fmt.cents(mark.price)}</b>.</> : null}
      method={<>Kalshi only. Kalshi closes these markets when the number comes out, so the lines stop there. They count only markets still in doubt a week out, priced from 5 to 95¢. That covers {order.map((s, i) => <>{i ? (i === order.length - 1 ? " and " : ", ") : ""}{fmt.int(at(s, 168)?.events)} {RW[s].said}</>)}.</>}>
      <Load q={q} h={300} soon="Fills in once the score step has built it.">
        {(rows) => {
          const series = order.map((s) => ({ key: s, label: RW[s].label, color: RW[s].color,
            points: rows.filter((r) => r.series === s).map((r) => ({ x: -n(r.hours_before)!, y: n(r.price) })).sort((a, b) => a.x - b.x) }));
          return <><LineChart name="release-week" label="Average price on what happened, at set hours in the week before each Fed decision, inflation number and jobs number" series={series}
            yDomain={[0.5, 1]} yTicks={[0.5, 0.6, 0.7, 0.8, 0.9, 1]} h={280} xTicks={[-168, -120, -72, -48, -24, 0]}
            xFmt={(v: number) => (v === 0 ? "release" : `${-v / 24} day${v === -24 ? "" : "s"} before`)} tipX={(v: number) => (v === 0 ? "The last hour before the number" : `${hoursWords(-v)[0].toUpperCase()}${hoursWords(-v).slice(1)} before the number`)} />
            <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} /></>;
        }}
      </Load>
    </Section>
  );
}
