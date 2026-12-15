// A question: one event across every venue that lists it. Every reader choice is in the URL: #/q/<id>?o=<outcome>&r=<range>.
import { useQuery, type Row } from "../api";
import { href, setParams } from "../route";
import { fmt, venueName, venueColor, catName, toDate, n, today, HORIZON, outcomeName } from "../format";
import { Load, PageHead, Section, Seg, Pick, VenueSources, Legend, Row as SecRow } from "../ui";
import { LineChart, Reliability } from "../charts";
import { RecordStrip, RecordWords, StripKey, recOf, noRecordWhy, nearestHorizon, distanceNote, HORIZON_TOGO, kindOf } from "../record";

const RANGES: [string, string][] = [["30", "30 days"], ["90", "90 days"], ["all", "Since listing"]];
// venues share an outcome only when the table's outcome_key says they are the same contract; doubtful pairs stay apart
const okeyOf = (r: Row) => String(r.outcome_key ?? `${r.venue}:${r.market_id ?? r.outcome_label ?? ""}`);
const byPremium = (a: Row, b: Row) => (n(b.volume_premium) ?? -1) - (n(a.volume_premium) ?? -1) || (n(b.volume_notional) ?? -1) - (n(a.volume_notional) ?? -1);

export function QuestionPage({ id, params }: { id?: string; params: Record<string, string> }) {
  const qs = useQuery("questions");
  const qid = id ?? (qs.rows[0]?.question_id as string | undefined) ?? "";
  const q = qs.rows.find((r) => r.question_id === qid);
  const known = !!q;
  const markets = useQuery("q_markets", { Q: qid }, known);
  const board = useQuery("board");
  const onBoard = board.rows.some((r) => r.question_id === qid);
  const path = useQuery("q_path", { Q: qid }, known);
  const news = useQuery("q_news", { Q: qid }, known);
  const record = useQuery("q_record", { CAT: q?.category ?? "all" }, known);
  const range = params.r ?? "90";
  // a venue row with no price (Manifold lists most questions but has no live prices here) is a listing, not an outcome
  const priced = markets.rows.filter((r) => n(r.price_now) != null);
  const listedOnly = markets.rows.filter((r) => n(r.price_now) == null);
  // outcomes in order of their best rank on any venue; each shown by the label of its busiest venue
  const outMap = new Map<string, Row[]>();
  for (const r of [...priced].sort((a, b) => Number(a.outcome_rank) - Number(b.outcome_rank))) { const k = okeyOf(r); if (!outMap.has(k)) outMap.set(k, []); outMap.get(k)!.push(r); }
  const outs = [...outMap.keys()];
  // two outcomes that share a name (a Yes on each venue, not matched as one contract) are told apart by venue
  const baseLabel = (k: string) => outcomeName(outMap.get(k) ?? []) || "Yes";
  const outLabel = (k: string) => { const l = baseLabel(k); const rs = outMap.get(k) ?? []; return outs.some((o) => o !== k && baseLabel(o) === l) && rs.length === 1 ? `${l}, ${venueName(rs[0].venue)}` : l; };
  // ?o= holds an outcome's label (readable links); a key works too
  const want = params.o == null ? null : outs.includes(params.o) ? params.o : outs.find((k) => (outMap.get(k) ?? []).some((r) => r.outcome_label === params.o) || outLabel(k) === params.o) ?? null;
  const out = want != null && outs.includes(want) ? want : outs[0] ?? "";
  const here = priced.filter((r) => okeyOf(r) === out);
  const lead = [...here].sort(byPremium)[0];
  const cut = range === "all" ? null : new Date(+today() - Number(range) * 86400000);
  const inRange = (d: Date | null) => !!d && (!cut || d >= cut);
  const outName = out ? outLabel(out) : "Yes";

  // the attention peaks marked on the price chart, and the one the explanation reads aloud: the highest
  // every chart in the price section shares the price chart's dates
  const pDays = path.rows.filter((r) => okeyOf(r) === out && inRange(toDate(r.day))).map((r) => +toDate(r.day)!);
  const dom: [Date, Date] | undefined = pDays.length ? [new Date(Math.min(...pDays)), new Date(Math.max(...pDays))] : undefined;
  const inDom = (d: Date | null) => inRange(d) && (!dom || (!!d && d >= dom[0] && d <= dom[1]));
  const att = attentionPeaks(news.rows, inDom);
  const priceOn = (d: Date) => { const ps = path.rows.filter((r) => r.venue === lead?.venue && okeyOf(r) === out && n(r.price) != null && toDate(r.day)! <= d).sort((a, b) => +toDate(b.day)! - +toDate(a.day)!); return ps[0] ? n(ps[0].price) : null; };
  const unit = att.key === "news_articles" ? "articles" : "views";
  const peaks = att.peaks.map((p) => ({ ...p, short: `${fmt.dayShort(p.day)}, ${fmt.int(p.v)} ${unit}` }));
  const top = [...att.peaks].sort((a, b) => b.v - a.v)[0];
  const topPrice = top ? priceOn(top.day) : null;
  const peak = top && lead && topPrice != null ? { day: top.day, venue: lead.venue, price: topPrice, what: att.key === "news_articles" ? "news coverage" : "Wikipedia reading",
    said: att.key === "news_articles" ? `GDELT counted ${fmt.int(top.v)} news articles` : `the article was read ${fmt.int(top.v)} times` } : null;
  // the finding names every venue's dollars paid, so the explanation reads the other columns of one row
  const moneyRow = moneyBy(markets.rows).sort((a, b) => (b.prem ?? -1) - (a.prem ?? -1)).find((r) => r.notional != null);
  const relMark = (() => {
    const hz = lead?.rec_horizon ?? nearestHorizon(n(lead?.days_to_anchor)) ?? "h30";
    const r = record.rows.filter((x) => x.horizon === hz && n(x.bin_lo)! >= 0 && n(x.n)! >= 20).sort((a, b) => Math.abs(n(a.bin_lo)! + 0.05 - 0.5) - Math.abs(n(b.bin_lo)! + 0.05 - 0.5))[0];
    if (!r) return null;
    const lo = Math.round(n(r.bin_lo)! * 100);
    return { y: n(r.yes_rate), band: lo >= 90 ? "90¢ or more" : `${lo} to ${lo + 10}¢` };
  })();
  const picker = (
    <div class="controls">
      <Load q={qs} h={40} stamp={false} soon="The list of tracked questions fills in once the score step has built it.">
        {(rows) => <Pick id="q-pick" label={`Question, one of ${rows.length}`} value={known ? qid : ""} onChange={(v) => { location.hash = href(["q", v]); }}
          options={[...(known ? [] : [["", "Pick a question"] as [string, string]]), ...rows.map((r) => [r.question_id, r.short_title] as [string, string])]} />}
      </Load>
    </div>
  );
  if (qs.status === "ok" && !known) {
    return <>{picker}<PageHead title="No tracked question has this link" lede={<>The app follows {qs.rows.length} questions in the news. Pick one above, or go back to <a href={href(["board"])}>the board</a>.</>} /></>;
  }

  return (
    <>
      {picker}
      {q ? <PageHead kicker={<>{catName(q.category)} · listed to close {fmt.day(q.scheduled_close_ts)}</>} title={q.title} lede={q.blurb ? splitNote(q.blurb)[0] : undefined} /> : <PageHead title="A question" />}

      <Load q={markets} h={180} soon="Prices fill in once the score step has built them." empty="No venue lists this question.">
        {() => (
          <>
            {outs.length > 1 ? (
              <div class="controls">{outs.length <= 4
                ? <Seg label="Outcome" value={out} onChange={(v) => setParams({ o: v === outs[0] ? null : outLabel(v) })} options={outs.map((o) => [o, outLabel(o)] as [string, string])} />
                : <Pick id="q-out" label="Outcome" value={out} onChange={(v) => setParams({ o: v === outs[0] ? null : outLabel(v) })} options={outs.map((o) => [o, `${outLabel(o)}${(outMap.get(o) ?? []).length === 1 ? ` (${venueName(outMap.get(o)![0].venue)} only)` : ""}`] as [string, string])} />}</div>
            ) : null}
            <div class="q-top">
            <div class="q-quotes">
            <div class="quotes">
              {here.map((r) => (
                <div class="qt">
                  <span class="venue"><i class="vdot" style={{ background: venueColor(r.venue) }} />{venueName(r.venue)}</span>
                  <span class="quote big">{fmt.centsNum(r.price_now)}<small>¢</small></span>
                  <span class="qt-sub">{n(r.price_7d_ago) != null ? <>{fmt.move(n(r.price_now)! - n(r.price_7d_ago)!)} this week</> : "New this week"}{r.is_thin ? <span class="tag" title="Under $1,000 paid for contracts so far, too little money to score">under $1,000 traded</span> : null}</span>
                </div>
              ))}
            </div>
            {/\bbp\b/.test(outs.map(outLabel).join(" ")) ? <p class="note">A basis point, bp, is a hundredth of a percentage point. 25 bp is a quarter of a point.</p> : null}
            {listedOnly.length ? <p class="note">Also listed on {[...new Set(listedOnly.map((r) => venueName(r.venue)))].join(" and ")}, which has no live price in this data.</p> : null}
            </div>
            {lead ? (
              <div class="sig">
                <h2>{fmt.cents(lead.price_now)} on {outName}, beside its track record</h2>
                <div class="sig-strip"><RecordStrip rec={{ ...recOf(lead), category: q?.category }} h={36} /></div>
                <StripKey record={lead.rec_yes_rate != null} />
                <p>{recordSentence(lead, record.rows, q?.category)}</p>
                {lead.rec_base_rate != null ? <p class="muted">At that distance, {fmt.outOf(lead.rec_base_rate)} of all {catName(q?.category).toLowerCase().replace(/^us /, "US ")} markets came true, whatever their price.</p> : null}
              </div>
            ) : null}
            </div>
          </>
        )}
      </Load>

      <Section title={`Price on each venue: ${outName}`} finding={pathFinding(path.rows, out, inRange, range)}
        read={peak ? <>Each line is one venue's daily price, and the charts under it share its dates. The upright lines mark the days {peak.what} peaked. On <b>{fmt.day(peak.day)}</b>, {peak.said}, and {venueName(peak.venue)} stood at {fmt.cents(peak.price)}.</> : null}
        method={news.status === "ok" && !news.rows.some((r) => r.news_articles != null) && news.rows.some((r) => r.page_views != null) ? "News articles were counted for only a few questions, so this one shows page views alone." : undefined}>
        <div class="controls"><Seg label="Range" value={range} onChange={(v) => setParams({ r: v === "90" ? null : v })} options={RANGES} /></div>
        <Load q={path} h={300} soon="Price paths fill in once the score step has built them." empty="No daily prices for this question yet.">
          {(rows) => {
            const venues = [...new Set(rows.map((r) => r.venue as string))];
            const series = venues.map((v) => ({
              key: v, label: venueName(v), color: venueColor(v),
              points: rows.filter((r) => r.venue === v && okeyOf(r) === out).map((r) => ({ x: toDate(r.day)!, y: n(r.price) })).filter((p) => inRange(p.x)),
            })).filter((s) => s.points.length);
            return <>
              <LineChart name="q-path" label={`Daily price on each venue for ${q?.title ?? "this question"}`} series={series} yDomain={[0, 1]} yTicks={[0, 0.25, 0.5, 0.75, 1]} h={280} endLabels={false} xDomain={dom} marks={peaks.map((p) => ({ x: p.day, label: p.short }))} />
              <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} />
            </>;
          }}
        </Load>
        <Load q={news} h={140} soon="News and page views fill in once the open-data builder has fetched them." empty="No news counts or page views are tracked for this question.">
          {(rows) => {
            const rs = rows.filter((r) => inDom(toDate(r.day)));
            const hasNews = rs.some((r) => r.news_articles != null);
            const hasViews = rs.some((r) => r.page_views != null);
            return (
              <div class="news-panels">
                {hasNews ? <>
                  <p class="panel-lab">News articles a day, counted by GDELT</p>
                  <LineChart name="q-news" label="News articles a day, counted by GDELT" area endLabels={false} h={80} yFmt={(v) => fmt.int(v)} tipY={(v) => `${fmt.int(v)} articles`} xDomain={dom} marks={peaks.map((p) => ({ x: p.day, label: "" }))}
                    series={[{ key: "news", label: "News articles", color: "var(--ink-3)", width: 1.5, points: rs.map((r) => ({ x: toDate(r.day)!, y: n(r.news_articles) })) }]} />
                </> : null}
                {hasViews ? <>
                  <p class="panel-lab">Wikipedia page views a day{q?.wiki_article ? `, “${String(q.wiki_article).replace(/_/g, " ")}”` : ""}</p>
                  <LineChart name="q-views" label="Wikipedia page views a day" area endLabels={false} h={80} yFmt={(v) => fmt.int(v)} tipY={(v) => `${fmt.int(v)} views`} xDomain={dom} marks={hasNews ? [] : peaks.map((p) => ({ x: p.day, label: "" }))}
                    series={[{ key: "views", label: "Page views", color: "var(--ink-3)", width: 1.5, points: rs.map((r) => ({ x: toDate(r.day)!, y: n(r.page_views) })) }]} />
                </> : null}
                {!hasNews && !hasViews ? <p class="note">This question has neither news counts nor page views in this range.</p> : null}
              </div>
            );
          }}
        </Load>
      </Section>

      <Section title="What each venue settles on" finding={rulesFinding(markets.rows, out, String(q?.blurb ?? ""))}
        method="Similar wording is not always the same contract. Where the rules were checked by hand and differ, it says how.">
        <Load q={markets} h={160} soon="Rules fill in once the score step has built them.">
          {(rows) => (
            <div class="rules">
              {rows.filter((r) => okeyOf(r) === out || n(r.price_now) == null).map((r) => (
                <div class="rule">
                  <h3><i class="vdot" style={{ background: venueColor(r.venue) }} />{venueName(r.venue)}</h3>
                  <p>{r.rules ?? "No rules text in this data."}</p>
                  {r.settles_on ? <p class="muted">Settles on: {/^https?:\/\//.test(String(r.settles_on)) ? <a href={r.settles_on} rel="noopener noreferrer" target="_blank">{new URL(String(r.settles_on)).hostname.replace(/^www\./, "")}</a> : r.settles_on}</p> : null}
                  {r.same_terms === false ? <p class="note warn"><b>Not counted as the same contract.</b> {r.terms_note ? sentences(r.terms_note) : null}</p> : null}
                  {r.url ? <p class="muted"><a href={r.url} rel="noopener noreferrer" target="_blank">This market on {venueName(r.venue)}</a>{n(r.price_now) != null ? ", the source of its price" : ""}</p> : null}
                </div>
              ))}
            </div>
          )}
        </Load>
      </Section>

      <SecRow>
      <Section title="Money on this question, by venue" finding={moneyFinding(markets.rows)}
        read={moneyRow ? <>Read a row left to right. <b>{venueName(moneyRow.venue)}</b> counts the same trades as {fmt.usd(moneyRow.notional)}, because it counts every contract at its $1 payout.{moneyRow.oi != null ? <> {fmt.usd(moneyRow.oi)} is still at stake in contracts that have not settled.</> : null}</> : null}
        method="Each trade is counted once.">
        <Load q={markets} h={120} soon="Volumes fill in once the score step has built them.">
          {(rows) => {
            const by = moneyBy(rows);
            return (
              <div class="tv-scroll"><table class="tbl money-tbl">
                <thead><tr><th>Venue</th><th class="num">Dollars paid</th><th class="num">Volume as venues count it</th><th class="num">Still at stake</th></tr></thead>
                <tbody>{by.map((b) => <tr><td><i class="vdot" style={{ background: venueColor(b.venue) }} />{venueName(b.venue)}</td><td class="num">{fmt.usd(b.prem)}</td><td class="num">{fmt.usd(b.notional)}</td><td class="num">{fmt.usd(b.oi)}</td></tr>)}</tbody>
              </table></div>
            );
          }}
        </Load>
        {(() => { const pm = moneyBy(markets.rows).find((b) => b.venue === "polymarket"); if (!pm) return null;
          return <p class="note">{pm.prem == null ? "This data has no figure for dollars paid on Polymarket for this question." : onBoard ? "Polymarket's dollars paid are complete for this question, as for every question on the board." : "Polymarket's dollars paid here stop on 4 Oct 2026. Later trading is not counted."} Polymarket publishes no figure for money still at stake, so that column shows a dash.</p>; })()}
      </Section>

      <Section title={`How often ${q ? catName(q.category).toLowerCase().replace(/^us /, "US ") : ""} prices came true this far out`}
        read={relMark ? <>Each dot is a 10-cent band of prices. Markets priced <b>{relMark.band}</b> came true {fmt.timesIn(relMark.y)}. The upright line is this question's price now.</> : null}
        method="All venues pooled.">
        <Load q={record} h={360} soon="The track record fills in once the score step has built it.">
          {(rows) => {
            const hz = lead?.rec_horizon ?? nearestHorizon(n(lead?.days_to_anchor)) ?? "h30";
            const dn = lead ? distanceNote({ ...recOf(lead), rec_horizon: hz }) : null; // said in full in the record box above
            const pts = rows.filter((r) => r.horizon === hz && n(r.bin_lo)! >= 0).map((r) => ({ x: n(r.mean_price)!, y: n(r.yes_rate)!, lo: n(r.lo), hi: n(r.hi), n: n(r.n)!, bin: n(r.bin_lo)! }));
            return <>
              <p class="muted small">Prices taken {HORIZON[hz]}{dn ? ", the closest distance to this question's own" : ""}.</p>
              <Reliability name="q-record" label="How often prices came true at this distance from the answer" curves={[{ key: hz, label: catName(q?.category), color: "var(--rec)", points: pts }]}
                marker={lead ? { x: n(lead.price_now)!, label: `${fmt.cents(lead.price_now)} now`, color: "var(--yes)" } : undefined} />
              <ul class="legend"><li><i class="sw dot" style={{ background: "var(--rec)" }} />20 or more markets</li><li><i class="sw hollow-dot" />fewer than 20 markets, too few to read</li><li><i class="sw tick" />this question now</li></ul>
            </>;
          }}
        </Load>
      </Section>
      </SecRow>
      <VenueSources venues={[...new Set(priced.map((r) => r.venue as string))]} extra={[{ name: "GDELT" }, { name: "Wikimedia page views" }]} />
    </>
  );
}


/** A note's first sentence and the rest. A full stop after a lone capital ("H.R. 22") or before a digit ends no sentence. */
export function splitNote(t: unknown): [string, string] {
  const s = String(t ?? "").trim();
  const m = /(?<!\b[A-Z])\.\s+(?=[A-Z])/.exec(s);
  return m ? [s.slice(0, m.index + 1), s.slice(m.index + 1).trim()] : [s, ""];
}

/** a note written before the notes were plain sentences: a semicolon that joins two thoughts ends the first */
const sentences = (t: unknown) => String(t ?? "").replace(/;\s+(\S)/g, (_, c: string) => `. ${c.toUpperCase()}`);

/** each venue that prices this question: dollars paid, volume at $1 a contract and money still at stake */
function moneyBy(rows: Row[]) {
  return [...new Set(rows.map((r) => r.venue as string))].filter((v) => rows.some((r) => r.venue === v && n(r.price_now) != null)).map((v) => {
    const rs = rows.filter((r) => r.venue === v);
    const sum = (k: string) => rs.some((r) => n(r[k]) != null) ? rs.reduce((s, r) => s + (n(r[k]) ?? 0), 0) : null;
    return { venue: v, prem: sum("volume_premium"), notional: sum("volume_notional"), oi: sum("open_interest") };
  });
}

/** the days attention peaked in the range: news articles where they were counted, else page views; the three
 * highest days at least a week apart, each at least twice the range's middle day */
function attentionPeaks(rows: Row[], inRange: (d: Date | null) => boolean) {
  const rs = rows.filter((r) => inRange(toDate(r.day)));
  const key = rs.some((r) => n(r.news_articles) != null) ? "news_articles" : rs.some((r) => n(r.page_views) != null) ? "page_views" : null;
  if (!key) return { key: null, peaks: [] as { day: Date; v: number }[] };
  const vals = rs.map((r) => ({ day: toDate(r.day)!, v: n(r[key]) })).filter((x): x is { day: Date; v: number } => x.v != null);
  const sorted = [...vals].map((x) => x.v).sort((a, b) => a - b);
  const mid = sorted.length ? sorted[Math.floor(sorted.length / 2)] : 0;
  const peaks: { day: Date; v: number }[] = [];
  for (const x of [...vals].sort((a, b) => b.v - a.v)) {
    if (peaks.length >= 3 || x.v < Math.max(1, mid * 2)) break;
    if (peaks.every((p) => Math.abs(+p.day - +x.day) >= 7 * 86400000)) peaks.push(x);
  }
  return { key, peaks: peaks.sort((a, b) => +a.day - +b.day) };
}

function pathFinding(rows: Row[], out: string, inRange: (d: Date | null) => boolean, range: string) {
  const vs = [...new Set(rows.map((r) => r.venue as string))];
  const parts = vs.map((v) => {
    const pts = rows.filter((r) => r.venue === v && okeyOf(r) === out && inRange(toDate(r.day)) && n(r.price) != null);
    return pts.length ? { v, a: n(pts[0].price)!, b: n(pts[pts.length - 1].price)!, d: pts[0].day } : null;
  }).filter(Boolean) as { v: string; a: number; b: number; d: unknown }[];
  if (!parts.length) return null;
  const since = range === "all" ? "since it was listed" : `over ${range} days`;
  if (parts.length === 1) return <>{venueName(parts[0].v)} moved from {fmt.cents(parts[0].a)} to {fmt.cents(parts[0].b)} {since}.</>;
  const gap = Math.abs(parts[0].b - parts[1].b);
  const c = Math.round(gap * 100);
  return <>{parts.map((p, i) => <>{i ? " and " : ""}{venueName(p.v)} went from {fmt.cents(p.a)} to {fmt.cents(p.b)}</>)} {since}. {c < 1 ? "They now sit within a cent of each other" : `They now sit ${c} cent${c === 1 ? "" : "s"} apart`}.</>;
}

/** The box's sentence: the record, or, where there is none, what the band holds at the nearest distance, so the
 * box and the chart below it say the same thing. */
function recordSentence(lead: Row, rows: Row[], category?: string) {
  const rec = { ...recOf(lead), category };
  if (rec.rec_yes_rate != null) return <RecordWords rec={rec} />;
  const hz = nearestHorizon(rec.days);
  const price = n(lead.price_now);
  if (!hz || price == null) return noRecordWhy(rec);
  const bin = Math.min(0.9, Math.floor(price * 10) / 10);
  const r = rows.find((x) => x.horizon === hz && Math.abs(n(x.bin_lo)! - bin) < 1e-6);
  const kind = kindOf(category);
  const band = bin >= 0.9 ? "90¢ or more" : `${Math.round(bin * 100)} to ${Math.round(bin * 100) + 10}¢`;
  const dn = distanceNote({ ...rec, rec_horizon: hz });
  if (!r || !n(r.n)) return <>No past {kind} were priced {band} with {HORIZON_TOGO[hz]}, so there is no record to set beside this price.{dn ? <> {dn}</> : null}</>;
  const k = Math.round(n(r.n)! * n(r.yes_rate)!);
  return <>Too few to call a record. Only {fmt.int(r.n)} past {kind} were priced {band} with {HORIZON_TOGO[hz]}, and {fmt.int(k)} of them came true.{dn ? <> {dn}</> : null} The chart below shows that band as a hollow dot.</>;
}

/** How the venues' rules compare, said once: the question's note past its first sentence (which sits under the title),
 * or, where every venue settles alike, that they do. A venue whose own terms differ says so on its own card. */
function rulesFinding(rows: Row[], out: string, blurb: string) {
  const shown = rows.filter((r) => okeyOf(r) === out || n(r.price_now) == null);
  // the question's whole note sits in blurb; a build from before the notes were whole holds only its first sentence
  // there, and the rest in a differing venue's match_note
  const own = splitNote(blurb)[1];
  if (own) return own;
  const note = sentences(String(shown.find((r) => r.match_note && r.match_note !== r.terms_note)?.match_note ?? "").trim());
  const rest = note && blurb && note.startsWith(blurb) ? note.slice(blurb.length).trim() : note;
  if (rest) return rest;
  const off = shown.filter((r) => r.same_terms === false);
  const rs = shown.filter((r) => n(r.price_now) != null && r.same_terms !== false);
  const names = (xs: Row[]) => [...new Set(xs.map((r) => venueName(r.venue)))].join(" and ");
  if (off.length) return <>{rs.length > 1 ? <>{names(rs)} settle on the same terms. </> : null}{off.length > 1 ? <>The rules of {names(off)} differ, as their cards say below.</> : <>{names(off)}'s rules differ, as its card says below.</>}</>;
  if (rs.length < 2) return null;
  if (rs.every((r) => (r.same_terms ?? r.same_contract) && r.same_contract)) return "We checked by hand, and the venues settle this on the same terms.";
  return "The venues' rules were not confirmed as the same contract. Read both before comparing prices.";
}

function moneyFinding(rows: Row[]) {
  const vs = [...new Set(rows.map((r) => r.venue as string))].map((v) => ({ v, p: rows.filter((r) => r.venue === v).reduce((s, r) => s + (n(r.volume_premium) ?? 0), 0) })).filter((x) => x.p > 0).sort((a, b) => b.p - a.p);
  if (!vs.length) return null;
  return <>Traders have paid {vs.map((x, i) => <>{i ? (i === vs.length - 1 ? " and " : ", ") : ""}{fmt.usd(x.p)} on {venueName(x.v)}</>)} for contracts on this question.</>;
}
