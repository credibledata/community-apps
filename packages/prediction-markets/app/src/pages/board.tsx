// The board, the app's front door: the open questions in the news, each price beside its track record, then the
// week's biggest moves. The home view shows the two most traded questions of each section; a section's own view
// (?s=) shows all of them, with the venue and order controls. URL: #/board?s=<section>&v=<venue>&sort=<order>
import { useMemo } from "preact/hooks";
import { useQuery, type Row } from "../api";
import { href, setParams } from "../route";
import { fmt, venueName, venueColor, catName, SECTION, SECTION_ORDER, toDate, n, outcomeName } from "../format";
import { Load, Load2, PageHead, Section, Seg, VenueSources } from "../ui";
import { Spark, Ladder, Reliability, DotPlot } from "../charts";
import { RecordStrip, RecordWords, StripKey, recOf, MIN_REC } from "../record";

type P = { params: Record<string, string> };
const HOME_QUESTIONS = 2; // per section on the home view
const HOME_OUTCOMES = 2;
const SECTION_OUTCOMES = 3;
const MOVERS_SHOWN = 10;

function sparkIndex(rows: Row[]) {
  const by = new Map<string, { x: Date; y: number }[]>();
  for (const r of rows) {
    const k = `${r.venue}|${r.market_id}`;
    if (!by.has(k)) by.set(k, []);
    by.get(k)!.push({ x: toDate(r.day)!, y: Number(r.price) });
  }
  for (const v of by.values()) v.sort((a, b) => +a.x - +b.x);
  return by;
}

/** a venue's outcome label, tidied for a line: a whole question as the label loses its "?" */
const outText = (label: unknown) => String(label ?? "").replace(/\?$/, "");

function Move({ v }: { v: unknown }) {
  const m = n(v);
  if (m == null) return <span class="mv" title="No price 7 days ago">new this week</span>;
  const c = Math.round(m * 100);
  const cls = c > 0 ? "up" : c < 0 ? "down" : "flat";
  return <span class={"mv " + cls} title="Change in price over the last 7 days"><i aria-hidden="true">{c > 0 ? "▲" : c < 0 ? "▼" : "•"}</i>{fmt.move(m)}<span class="mv-wk"> this week</span></span>;
}

function Line({ lead, others, spark }: { lead: Row; others: Row[]; spark: Map<string, { x: Date; y: number }[]> }) {
  const name = outcomeName([lead, ...others]);
  const pts = spark.get(`${lead.venue}|${lead.market_id}`) ?? [];
  const at7 = pts.length > 7 ? pts[pts.length - 8].x : undefined;
  const rec = recOf(lead);
  const mv = n(lead.move_7d) ?? 0;
  const label = lead.outcome_label ? outText(name || lead.outcome_label) : "";
  return (
    <div class={"line" + (rec.rec_yes_rate == null ? " quiet" : "")}>
      <div class="l-out">
        {label ? <span class={"out" + (label.length > 34 ? " long" : "")}>{label}</span> : <span class="out yes">Yes</span>}
        <span class="venue">{venueName(lead.venue)}{lead.is_thin ? <span class="tag" title="Under $1,000 paid for contracts so far, too little money to score">under $1,000 traded</span> : null}
          {others.length ? <span class="also">{others.map((o) => <span>, and <b class="num">{fmt.cents(o.price_now)}</b> on {venueName(o.venue)}</span>)}</span> : null}</span>
      </div>
      <div class="l-quote">
        <span class="quote" aria-label={`Priced ${fmt.cents(lead.price_now)}`}>{fmt.centsNum(lead.price_now)}<small>¢</small></span>
        <Move v={lead.move_7d} />
      </div>
      <div class="l-spark" title="Daily price, the last 30 days; the hollow dot is 7 days ago"><Spark points={pts} at7={at7} end={mv > 0.005 ? "var(--yes)" : mv < -0.005 ? "var(--no)" : "var(--ink-2)"} /></div>
      <div class="l-rec">
        <RecordStrip rec={rec} />
        <RecordWords rec={rec} short />
      </div>
    </div>
  );
}

function QuestionCard({ rows, venue, spark, max, extra, home }: { rows: Row[]; venue: string; spark: Map<string, { x: Date; y: number }[]>; max: number; extra?: boolean; home?: boolean }) {
  const q = rows[0];
  // one line per outcome; venues share a line only when the table's outcome_key says they are the same contract
  const keyOf = (r: Row) => String(r.outcome_key ?? `${r.venue}:${r.market_id}`);
  const keys = [...new Set(rows.map(keyOf))];
  const lines = keys.map((k) => {
    const rs = rows.filter((r) => keyOf(r) === k);
    const lead = (venue !== "all" && rs.find((r) => r.venue === venue)) || rs.find((r) => r.is_lead) || rs[0];
    return { lead, others: rs.filter((r) => r !== lead), rank: Math.min(...rs.map((r) => Number(r.outcome_rank))), isLead: rs.some((r) => r.is_lead), price: Math.max(...rs.map((r) => n(r.price_now) ?? 0)) };
  }).sort((a, b) => a.rank - b.rank || Number(b.isLead) - Number(a.isLead) || b.price - a.price);
  const shown = home ? featured(lines).slice(0, max) : lines.slice(0, max);
  const ds = rows.map((r) => n(r.days_to_anchor) ?? n(r.days_to_close)).filter((d): d is number => d != null);
  const pos = ds.filter((d) => d >= 0), lo = pos.length ? Math.min(...pos) : null, hi = pos.length ? Math.max(...pos) : null;
  const when = !pos.length ? fmt.away(Math.min(...ds)) : hi! > lo! * 1.5 + 30 ? `answers due in ${fmt.span(lo)} to ${fmt.span(hi)}` : fmt.away(lo);
  return (
    <li class={"qcard" + (extra ? " home-extra" : "")}>
      <div class="q-head">
        <a class="q-title" href={href(["q", q.question_id])}>{q.title}</a>
        <span class="q-meta">{catName(q.category)} · {when}</span>
      </div>
      <div class="lines">{shown.map((l) => <Line lead={l.lead} others={l.others} spark={spark} />)}</div>
      {lines.length > shown.length ? <a class="q-more" href={href(["q", q.question_id])}>{lines.length - shown.length} more outcome{lines.length - shown.length === 1 ? "" : "s"}, every venue, on the question's page</a> : null}
    </li>
  );
}

const hasRec = (r: Row) => (r.has_record ?? r.rec_yes_rate != null) === true;
const isNew = (r: Row) => (r.is_new ?? r.price_7d_ago == null) === true;
/** a line fit for the front page: not thin, not new */
const featureable = (l: { lead: Row }) => !l.lead.is_thin && !isNew(l.lead);
/** the front page's lines: featureable ones among the question's three leading outcomes, those with a record first */
function featured<T extends { lead: Row }>(lines: T[]): T[] {
  const ok = lines.slice(0, 3).filter(featureable);
  return [...ok.filter((l) => hasRec(l.lead)), ...ok.filter((l) => !hasRec(l.lead))];
}
/** a question's place on the front page: first those whose leading outcome (not thin, not new) has a record, then most traded */
const homeScore = (rs: Row[]) => {
  const lead = rs.filter((r) => !r.is_thin && !isNew(r)).sort((a, b) => Number(a.outcome_rank) - Number(b.outcome_rank) || Number(b.is_lead) - Number(a.is_lead))[0];
  return !lead ? 2 : hasRec(lead) ? 0 : 1;
};

/** a mover's line: the cleaned title, with its outcome joined on when the title ends mid-phrase ("... announced by") */
function moverText(r: Row) {
  const t = String(r.title ?? "").trim();
  const o = String(r.outcome_label ?? "").trim().replace(/^↑\s*/, "reaches ").replace(/^↓\s*/, "falls to ");
  if (!o) return { head: t, tail: "" };
  if (/\b(by|through|before|after|in|on|until)$/i.test(t)) return { head: `${t} ${o}`, tail: "" };
  if (t.toLowerCase().includes(o.toLowerCase())) return { head: t, tail: "" };
  return { head: t, tail: o };
}

export function BoardPage({ params }: P) {
  const board = useQuery("board");
  const spark = useQuery("spark");
  const movers = useQuery("movers");
  const sec = params.s ?? "all";
  const venue = params.v ?? "all";
  const sort = params.sort ?? "news";
  const home = sec === "all";
  const sp = useMemo(() => sparkIndex(spark.rows), [spark.rows]);
  const counts = useMemo(() => {
    const c: Record<string, Set<string>> = {};
    for (const r of board.rows) (c[r.board_section] ??= new Set()).add(r.question_id);
    return Object.fromEntries(Object.entries(c).map(([k, v]) => [k, v.size])) as Record<string, number>;
  }, [board.rows]);
  const big = movers.rows[0];
  const bigText = big ? moverText(big) : null;
  const kN = movers.rows.filter((r) => r.venue === "kalshi").length, pN = movers.rows.filter((r) => r.venue === "polymarket").length;
  // the mover the explanation reads aloud: of the ten shown, the one now nearest an even price, never the week's largest
  const mvMark = (() => { const r = movers.rows.slice(1, MOVERS_SHOWN).filter((x) => n(x.price_now) != null && n(x.price_7d_ago) != null).sort((a, b) => Math.abs(n(a.price_now)! - 0.5) - Math.abs(n(b.price_now)! - 0.5))[0]; if (!r) return null; const t = moverText(r); return { r, text: t.tail ? `${t.tail}, in “${t.head}”` : `“${t.head}”` }; })();

  return (
    <>
      {home ? <Hero /> : <PageHead title={`${SECTION[sec] ?? "A section"}: every open question`} lede="Every tracked question in this section, each outcome's price on Kalshi and Polymarket beside how often past prices like it came true. Pick which venue to show large, and the order." />}
      <nav class="chips" aria-label="Board sections">
        <a href={href(["board"])} aria-current={home ? "page" : undefined}>Top of each</a>
        {SECTION_ORDER.filter((s) => counts[s]).map((s) => <a href={href(["board"], { s })} aria-current={sec === s ? "page" : undefined}>{SECTION[s]} <span class="num">{counts[s]}</span></a>)}
      </nav>
      {!home ? (
        <div class="controls" role="group" aria-label="Board options">
          <Seg label="Venue shown large" value={venue} onChange={(v) => setParams({ v: v === "all" ? null : v })}
            options={[["all", "Busiest venue"], ["kalshi", "Kalshi"], ["polymarket", "Polymarket"]]} />
          <Seg label="Order" value={sort} onChange={(v) => setParams({ sort: v === "news" ? null : v })}
            options={[["news", "Most traded"], ["move", "Biggest move"], ["close", "Soonest answer"]]} />
        </div>
      ) : null}
      {!home ? <StripKey /> : null}
      <Load2 a={board} b={spark} h={600} soon="The board fills in once the score step has built it." empty="No open questions match these filters.">
        {(rows) => {
          const qs = new Map<string, Row[]>();
          for (const r of rows) {
            if (!home && r.board_section !== sec) continue;
            if (!qs.has(r.question_id)) qs.set(r.question_id, []);
            qs.get(r.question_id)!.push(r);
          }
          const days = (rs: Row[]) => Math.min(...rs.map((r) => n(r.days_to_anchor) ?? n(r.days_to_close) ?? 1e9).map((d) => (d < 0 ? 1e8 : d)));
          const val = (rs: Row[]) => home ? homeScore(rs) * 1000 + Math.min(...rs.map((r) => Number(r.section_rank))) : sort === "move" ? -Math.max(...rs.map((r) => Math.abs(n(r.move_7d) ?? 0))) : sort === "close" ? days(rs) : Math.min(...rs.map((r) => Number(r.section_rank)));
          const sections = (home ? SECTION_ORDER : [sec]).map((s) => ({ s, qs: [...qs.values()].filter((rs) => rs[0].board_section === s).sort((a, b) => val(a) - val(b) || String(a[0].question_id).localeCompare(b[0].question_id)) })).filter((x) => x.qs.length);
          if (!sections.length) return <p class="empty">No open questions in this section today.</p>;
          return (
            <div class="board">
              {sections.map(({ s, qs }) => {
                const shown = home ? qs.filter((rs) => homeScore(rs) < 2).slice(0, HOME_QUESTIONS) : qs;
                return (
                  <section class="board-sec" aria-labelledby={`sec-${s}`}>
                    <h2 id={`sec-${s}`} class="sec-label">
                      {home ? <a href={href(["board"], { s })}>{SECTION[s]}</a> : SECTION[s]}
                      {home ? <a class="sec-all" href={href(["board"], { s })}>All {qs.length} →</a> : <span class="sec-count">{qs.length} question{qs.length === 1 ? "" : "s"}</span>}
                    </h2>
                    <ul class="qlist">{shown.map((rs, i) => <QuestionCard rows={rs} venue={venue} spark={sp} max={home ? HOME_OUTCOMES : SECTION_OUTCOMES} extra={home && i > 0} home={home} />)}</ul>
                  </section>
                );
              })}
              {!home ? <p class="sec-back"><a href={href(["board"])}>← Back to the top of each section</a></p> : null}
            </div>
          );
        }}
      </Load2>
      <p class="note board-note">Manifold is a play-money site with no live prices here, so it counts in the track records but is not on the board. {home ? "The front page leaves out markets with under $1,000 traded and those new this week. Each section's own page has them all." : null}</p>

      <VenueGaps />
      <Section id="movers" title="The biggest price moves of the last 7 days"
        finding={big && bigText ? <>The week's largest move was {bigText.tail ? <>{bigText.tail}, in “{bigText.head}”</> : <>“{bigText.head}”</>}. It went from {fmt.cents(big.price_7d_ago)} to {fmt.cents(big.price_now)} on {venueName(big.venue)}.</> : null}
        read={mvMark ? <>Each line runs from the hollow dot, the price 7 days ago, to the price now. <b>{mvMark.text}</b> went from {fmt.cents(mvMark.r.price_7d_ago)} to {fmt.cents(mvMark.r.price_now)}.</> : null}
        method={<>Busy markets only, one line per question, {kN} on Kalshi and {pN} on Polymarket. On Kalshi that means at least $100,000 paid in the week. On Polymarket it means at least 250,000 contracts traded in the week, by Polymarket's own count.</>}>
        <ul class="legend ladder-key"><li><i class="sw hollow-dot" />7 days ago</li><li><i class="sw dot" style={{ background: "var(--yes)" }} />now, after a rise</li><li><i class="sw dot" style={{ background: "var(--no)" }} />now, after a fall</li></ul>
        <Load q={movers} h={640} soon="The week's moves fill in once the score step has built them.">
          {(all) => { const rows = params.m === "all" ? all : all.slice(0, MOVERS_SHOWN); return <>
            <Ladder name="movers" label="The biggest price moves of the last 7 days" fromLabel="7 days ago" toLabel="Now"
              rows={rows.map((r) => {
                const { head, tail } = moverText(r);
                const sub = `${venueName(r.venue)} · ${fmt.compact(r.notional_7d)} contracts this week`;
                return {
                  key: `${r.venue}|${r.market_id}`, text: tail ? `${head}: ${tail}` : head, sub,
                  label: <><span class="rung-t">{r.question_id ? <a href={href(["q", r.question_id])}>{head}</a> : head}{tail ? <>: <b>{tail}</b></> : null}</span><span class="rung-sub">{sub}</span></>,
                  from: n(r.price_7d_ago), to: n(r.price_now),
                  tip: <><b>{head}{tail ? `: ${tail}` : ""}</b><div>{venueName(r.venue)} · {catName(r.category)}</div><div>{fmt.cents(r.price_7d_ago)} to {fmt.cents(r.price_now)}, {fmt.move(r.move_7d)}</div><div>{fmt.int(r.notional_7d)} contracts traded in the week ({r.venue === "polymarket" ? "Polymarket's own count" : "Kalshi's trade record"})</div>{n(r.premium_7d) != null ? <div>{fmt.usd(r.premium_7d)} paid for them</div> : null}</>,
                };
              })} />
            {all.length > MOVERS_SHOWN ? <p class="sec-back">{params.m === "all" ? <a href={href(["board"], { ...params, m: null })}>Show the top {MOVERS_SHOWN}</a> : <a href={href(["board"], { ...params, m: "all" }) + "#movers"} onClick={(e) => { e.preventDefault(); setParams({ m: "all" }); }}>Show all {all.length}</a>}</p> : null}
          </>; }}
        </Load>
      </Section>
      <VenueSources venues={["kalshi", "polymarket"]} />
    </>
  );
}

const bandOf = (lo: number) => { const c = Math.round(lo * 100); return c >= 90 ? "90¢ or more" : `${c} to ${c + 10}¢`; };
const near = (a: unknown, b: number) => Math.abs((n(a) ?? -1) - b) < 1e-6;

/** The front page's first screen: what the board is and how to read a line, and beside it how far prices like these
 * have been worth trusting, from the same lookup the trust page uses (all kinds of question, 7 days out). */
function Hero() {
  const board = useQuery("board");
  const grid = useQuery("track_grid", { CAT: "all" });
  const nq = new Set(board.rows.map((r) => r.question_id)).size;
  const h7 = grid.rows.filter((r) => r.horizon === "h7" && n(r.bin_lo)! >= 0);
  const fav = h7.find((r) => near(r.bin_lo, 0.7) && n(r.n)! >= MIN_REC);
  const mark = h7.find((r) => near(r.bin_lo, 0.2) && n(r.n)! >= MIN_REC);
  return (
    <div class="hero">
      <div class="hero-main">
        <p class="kicker">{nq ? `${nq} open questions in the news` : "Open questions in the news"}</p>
        <h1>What the markets say now, and how far to trust them</h1>
        <p class="lede">Prices from Kalshi and Polymarket on the questions in the news. Each one sits beside how often past markets priced like it came true.</p>
        <div class="howto">
          <p class="howto-h">How to read a line</p>
          <StripKey />
          <p>A price is what traders pay, in cents, for a contract that pays $1 if the answer is Yes. The dot is how often past markets came true when they were the same kind of question, at that price, as far from their answer. Where the price sits inside the dot's range, prices like it have been about right.</p>
        </div>
      </div>
      <aside class="hero-trust" aria-labelledby="hero-trust-h">
        <h2 id="hero-trust-h">How far to trust a price</h2>
        <p class="finding">{fav ? <>Of {fmt.int(fav.n)} past markets priced 70 to 80¢ a week before their answer, {fmt.outOf(fav.yes_rate)} came true.</> : null}</p>
        <Load q={grid} h={260} soon="The track records fill in once the score step has built them.">
          {() => <Reliability name="hero-cal" label="How often prices came true, a week before the answer, all kinds of question" compact maxW={340} h={250}
            curves={[{ key: "h7", label: "All markets, 7 days out", color: "var(--rec)", points: h7.map((r) => ({ x: n(r.mean_price)!, y: n(r.yes_rate)!, lo: n(r.lo), hi: n(r.hi), n: n(r.n)!, bin: n(r.bin_lo)! })) }]} />}
        </Load>
        {mark ? <p class="read">Each dot is a 10-cent band of prices, and a dot on the diagonal means prices there were right. Markets priced <b>{bandOf(n(mark.bin_lo)!)}</b> came true {fmt.timesIn(mark.yes_rate)}.</p> : null}
        <p class="hero-more"><a href={href(["trust"])}>Look up any price, and where prices ran high or low →</a></p>
      </aside>
    </div>
  );
}

const GAPS_SHOWN = 10;

/** Where the two venues price the same outcome differently today: a dot for each venue's price, the widest gaps first. */
function VenueGaps() {
  const gaps = useQuery("venue_gaps");
  const qs = useQuery("questions");
  const short = (id: string) => String(qs.rows.find((q) => q.question_id === id)?.short_title ?? "");
  const name = (r: Row) => outcomeName([{ venue: "polymarket", outcome_label: r.label_polymarket, outcome_key: r.outcome_key }, { venue: "kalshi", outcome_label: r.label_kalshi }]) || "Yes";
  const rows = gaps.rows;
  const top = rows[0];
  const within = rows.filter((r) => n(r.gap)! < 0.02).length;
  const shown = rows.slice(0, GAPS_SHOWN);
  const mark = shown.length > 2 ? shown[Math.floor(shown.length / 2)] : null;
  const label = (r: Row) => `${short(r.question_id) || r.title} · ${name(r)}`;
  return (
    <Section id="venue-gaps" layout="side" title="Where Kalshi and Polymarket disagree now"
      finding={top ? <>{within} of the {rows.length} outcomes both venues list sit within 2 cents of each other. The widest gap is {name(top)} in “{top.title}”, at {fmt.cents(top.price_kalshi)} on Kalshi and {fmt.cents(top.price_polymarket)} on Polymarket.</> : null}
      read={mark ? <>Each row is one outcome both venues list, with a dot for each venue's price. <b>{label(mark)}</b> is {fmt.cents(mark.price_kalshi)} on Kalshi and {fmt.cents(mark.price_polymarket)} on Polymarket.</> : null}
      method="Kalshi's price now is its average over the last day of trades, and Polymarket's is its latest quote, so part of a gap is timing. Outcomes with under $1,000 traded are left out.">
      <Load q={gaps} h={320} soon="Fills in once the board is built." empty="No outcome is listed on both venues today.">
        {() => <DotPlot name="venue-gaps" label="Kalshi's and Polymarket's price on the same outcome, the widest gaps first" xFmt={(v) => `${Math.round(v * 100)}¢`} xTitle="Price now"
          series={[{ key: "kalshi", label: "Kalshi", color: venueColor("kalshi") }, { key: "polymarket", label: "Polymarket", color: venueColor("polymarket") }]}
          rows={shown.map((r) => ({ key: `${r.question_id}|${r.outcome_key}`, label: label(r), vals: { kalshi: { v: n(r.price_kalshi) }, polymarket: { v: n(r.price_polymarket) } },
            say: <>On {name(r)}, in “{r.title}”, Kalshi's price is {fmt.cents(r.price_kalshi)} and Polymarket's is {fmt.cents(r.price_polymarket)}, {Math.round(n(r.gap)! * 100) === 0 ? "less than a cent" : `${Math.round(n(r.gap)! * 100)} cents`} apart.</> }))} />}
      </Load>
    </Section>
  );
}
