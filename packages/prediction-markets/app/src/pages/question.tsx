// A question: one event across every venue that lists it. Every reader choice is in the URL: #/q/<id>?o=<outcome>&r=<range>.
import { useQuery, type Row } from "../api";
import { href, setParams } from "../route";
import { fmt, venueName, venueColor, catName, toDate, n, today, HORIZON, HORIZON_SHORT, outcomeName } from "../format";
import { Load, PageHead, Section, Seg, Pick, VenueSources, Legend } from "../ui";
import { LineChart, Reliability } from "../charts";
import { RecordStrip, RecordWords, StripKey, recOf, noRecordWhy, nearestHorizon, distanceNote } from "../record";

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
  const outLabel = (k: string) => outcomeName(outMap.get(k) ?? []) || "Yes";
  // ?o= holds an outcome's label (readable links); a key works too
  const want = params.o == null ? null : outs.includes(params.o) ? params.o : outs.find((k) => (outMap.get(k) ?? []).some((r) => r.outcome_label === params.o) || outLabel(k) === params.o) ?? null;
  const out = want != null && outs.includes(want) ? want : outs[0] ?? "";
  const here = priced.filter((r) => okeyOf(r) === out);
  const lead = [...here].sort(byPremium)[0];
  const cut = range === "all" ? null : new Date(+today() - Number(range) * 86400000);
  const inRange = (d: Date | null) => !!d && (!cut || d >= cut);
  const outName = out ? outLabel(out) : "Yes";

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
      {q ? <PageHead title={q.title} lede={<>{/\b(?:[A-Z]\.){1,3}$/.test(String(q.blurb ?? "").trim()) ? null : q.blurb} <span class="muted">{catName(q.category)}. Listed to close {fmt.day(q.scheduled_close_ts)}.</span></>} /> : <PageHead title="A question" />}

      <Load q={markets} h={180} soon="Prices fill in once the score step has built them." empty="No venue lists this question.">
        {() => (
          <>
            {outs.length > 1 ? (
              <div class="controls">{outs.length <= 4
                ? <Seg label="Outcome" value={out} onChange={(v) => setParams({ o: v === outs[0] ? null : outLabel(v) })} options={outs.map((o) => [o, outLabel(o)] as [string, string])} />
                : <Pick id="q-out" label="Outcome" value={out} onChange={(v) => setParams({ o: v === outs[0] ? null : outLabel(v) })} options={outs.map((o) => [o, `${outLabel(o)}${(outMap.get(o) ?? []).length === 1 ? ` (${venueName(outMap.get(o)![0].venue)} only)` : ""}`] as [string, string])} />}</div>
            ) : null}
            <div class="quotes">
              {here.map((r) => (
                <div class="qt">
                  <span class="venue"><i class="vdot" style={{ background: venueColor(r.venue) }} />{venueName(r.venue)}</span>
                  <span class="quote big">{fmt.centsNum(r.price_now)}<small>¢</small></span>
                  <span class="qt-sub">{n(r.price_7d_ago) != null ? <>{fmt.move(n(r.price_now)! - n(r.price_7d_ago)!)} this week</> : "New this week"}{r.is_thin ? <span class="tag" title="Under $1,000 paid for contracts so far">thin</span> : null}</span>
                </div>
              ))}
            </div>
            {/\bbp\b/.test(outs.map(outLabel).join(" ")) ? <p class="note">bp: basis points. 25 bp is a quarter of a percentage point.</p> : null}
            {listedOnly.length ? <p class="note">Also listed on {[...new Set(listedOnly.map((r) => venueName(r.venue)))].join(" and ")}, which has no live price in this data.</p> : null}
            {lead ? (
              <div class="sig">
                <h2>{fmt.cents(lead.price_now)} on {outName}, beside its track record</h2>
                <div class="sig-strip"><RecordStrip rec={{ ...recOf(lead), category: q?.category }} h={36} /></div>
                <StripKey record={lead.rec_yes_rate != null} />
                <p>{recordSentence(lead, record.rows, q?.category)}</p>
                {lead.rec_base_rate != null ? <p class="muted">At that distance, {fmt.pct(lead.rec_base_rate)} of all {catName(q?.category).toLowerCase().replace(/^us /, "US ")} markets came true, whatever their price.</p> : null}
              </div>
            ) : null}
          </>
        )}
      </Load>

      <Section title={`Price on each venue: ${outName}`} finding={pathFinding(path.rows, out, inRange, range)}
        how="Daily price. Below, on the same dates: news articles a day where they were counted, and Wikipedia page views.">
        <div class="controls"><Seg label="Range" value={range} onChange={(v) => setParams({ r: v === "90" ? null : v })} options={RANGES} /></div>
        <Load q={path} h={300} soon="Price paths fill in once the score step has built them." empty="No daily prices for this question yet.">
          {(rows) => {
            const venues = [...new Set(rows.map((r) => r.venue as string))];
            const series = venues.map((v) => ({
              key: v, label: venueName(v), color: venueColor(v),
              points: rows.filter((r) => r.venue === v && okeyOf(r) === out).map((r) => ({ x: toDate(r.day)!, y: n(r.price) })).filter((p) => inRange(p.x)),
            })).filter((s) => s.points.length);
            return <>
              <LineChart name="q-path" label={`Daily price on each venue for ${q?.title ?? "this question"}`} series={series} yDomain={[0, 1]} yTicks={[0, 0.25, 0.5, 0.75, 1]} h={280} />
              {series.length > 1 ? <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} /> : null}
            </>;
          }}
        </Load>
        <Load q={news} h={140} soon="News and page views fill in once the open-data builder has fetched them." empty="No news counts or page views are tracked for this question.">
          {(rows) => {
            const rs = rows.filter((r) => inRange(toDate(r.day)));
            const hasNews = rs.some((r) => r.news_articles != null);
            const hasViews = rs.some((r) => r.page_views != null);
            return (
              <div class="news-panels">
                {hasNews ? <>
                  <p class="panel-lab">News articles a day (GDELT)</p>
                  <LineChart name="q-news" label="News articles a day (GDELT)" area endLabels={false} h={80} yFmt={(v) => fmt.int(v)} tipY={(v) => `${fmt.int(v)} articles`}
                    series={[{ key: "news", label: "News articles", color: "var(--ink-3)", width: 1.5, points: rs.map((r) => ({ x: toDate(r.day)!, y: n(r.news_articles) })) }]} />
                </> : null}
                {hasViews ? <>
                  <p class="panel-lab">Wikipedia page views a day{q?.wiki_article ? `, “${String(q.wiki_article).replace(/_/g, " ")}”` : ""}</p>
                  <LineChart name="q-views" label="Wikipedia page views a day" area endLabels={false} h={80} yFmt={(v) => fmt.int(v)} tipY={(v) => `${fmt.int(v)} views`}
                    series={[{ key: "views", label: "Page views", color: "var(--ink-3)", width: 1.5, points: rs.map((r) => ({ x: toDate(r.day)!, y: n(r.page_views) })) }]} />
                </> : null}
                {!hasNews ? <p class="note">News articles were counted for 4 of the 43 questions; this one shows {hasViews ? "page views only" : "neither news nor page views in this range"}.</p> : null}
              </div>
            );
          }}
        </Load>
      </Section>

      <Section title="What each venue settles on" finding={rulesFinding(markets.rows, out)}
        how="Similar wording is not always the same contract. Where the rules were checked by hand and differ, it says how.">
        <Load q={markets} h={160} soon="Rules fill in once the score step has built them.">
          {(rows) => (
            <div class="rules">
              {rows.filter((r) => okeyOf(r) === out || n(r.price_now) == null).map((r) => (
                <div class="rule">
                  <h3><i class="vdot" style={{ background: venueColor(r.venue) }} />{venueName(r.venue)}</h3>
                  <p>{r.rules ?? "No rules text in this data."}</p>
                  {r.settles_on ? <p class="muted">Settles on: {/^https?:\/\//.test(String(r.settles_on)) ? <a href={r.settles_on} rel="noopener noreferrer" target="_blank">{new URL(String(r.settles_on)).hostname.replace(/^www\./, "")}</a> : r.settles_on}</p> : null}
                  {r.same_terms === false && r.terms_note ? <p class="note warn"><b>Not the question as asked:</b> {r.terms_note}</p> : null}
                  {r.match_note && r.match_note !== r.terms_note ? <p class="muted"><b>How it differs:</b> {r.match_note}</p> : null}
                  {r.url ? <p class="muted"><a href={r.url} rel="noopener noreferrer" target="_blank">This market on {venueName(r.venue)}</a>{n(r.price_now) != null ? " (the source of its price)" : ""}</p> : null}
                </div>
              ))}
            </div>
          )}
        </Load>
      </Section>

      <Section title="Money on this question, by venue" finding={moneyFinding(markets.rows)}
        how="Dollars paid: what traders spent on contracts, each trade counted once. Volume as venues count it: every contract at its $1 payout. Still at stake: dollars in contracts not yet settled.">
        <Load q={markets} h={120} soon="Volumes fill in once the score step has built them.">
          {(rows) => {
            const by = [...new Set(rows.map((r) => r.venue as string))].filter((v) => rows.some((r) => r.venue === v && n(r.price_now) != null)).map((v) => {
              const rs = rows.filter((r) => r.venue === v);
              const sum = (k: string) => rs.some((r) => n(r[k]) != null) ? rs.reduce((s, r) => s + (n(r[k]) ?? 0), 0) : null;
              return { venue: v, prem: sum("volume_premium"), notional: sum("volume_notional"), oi: sum("open_interest") };
            });
            return (
              <div class="tv-scroll"><table class="tbl money-tbl">
                <thead><tr><th>Venue</th><th class="num">Dollars paid</th><th class="num">Volume as venues count it</th><th class="num">Still at stake</th></tr></thead>
                <tbody>{by.map((b) => <tr><td><i class="vdot" style={{ background: venueColor(b.venue) }} />{venueName(b.venue)}</td><td class="num">{fmt.usd(b.prem)}</td><td class="num">{fmt.usd(b.notional)}</td><td class="num">{fmt.usd(b.oi)}</td></tr>)}</tbody>
              </table></div>
            );
          }}
        </Load>
        {markets.rows.some((r) => r.venue === "polymarket") ? <p class="note">{onBoard ? "Polymarket's dollars paid are complete for this question, as for every question on the board." : "Polymarket's dollars paid here stop on 4 Oct 2026; later trading is not counted."} Polymarket publishes no figure for money still at stake, so that column shows a dash.</p> : null}
      </Section>

      <Section title={`How often ${q ? catName(q.category).toLowerCase().replace(/^us /, "US ") : ""} prices came true at this distance`}
        how="All venues pooled. Each dot is a 10-cent price band; on the diagonal, a price was right. The vertical line is this question's price now.">
        <Load q={record} h={360} soon="The track record fills in once the score step has built it.">
          {(rows) => {
            const hz = lead?.rec_horizon ?? nearestHorizon(n(lead?.days_to_anchor)) ?? "h30";
            const dn = lead ? distanceNote({ ...recOf(lead), rec_horizon: hz }) : null;
            const pts = rows.filter((r) => r.horizon === hz && n(r.bin_lo)! >= 0).map((r) => ({ x: n(r.mean_price)!, y: n(r.yes_rate)!, lo: n(r.lo), hi: n(r.hi), n: n(r.n)!, bin: n(r.bin_lo)! }));
            return <>
              <p class="muted small">Prices taken {HORIZON[hz]}{dn ? <>, {dn}</> : null}.</p>
              <Reliability name="q-record" label="How often prices came true at this distance from the answer" curves={[{ key: hz, label: catName(q?.category), color: "var(--rec)", points: pts }]}
                marker={lead ? { x: n(lead.price_now)!, label: `${fmt.cents(lead.price_now)} now`, color: "var(--yes)" } : undefined} />
              <ul class="legend"><li><i class="sw dot" style={{ background: "var(--rec)" }} />20 or more markets</li><li><i class="sw hollow-dot" />fewer than 20 markets: too few to read</li><li><i class="sw tick" />this question now</li></ul>
            </>;
          }}
        </Load>
      </Section>
      <VenueSources venues={[...new Set(priced.map((r) => r.venue as string))]} extra={[{ name: "GDELT" }, { name: "Wikimedia page views" }]} />
    </>
  );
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
  return <>{parts.map((p, i) => <>{i ? " and " : ""}{venueName(p.v)} {fmt.cents(p.a)} to {fmt.cents(p.b)}</>)} {since}; {c < 1 ? "they now sit within a cent of each other" : `they now sit ${c} cent${c === 1 ? "" : "s"} apart`}.</>;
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
  const kind = category === "all" || !category ? "markets" : `${catName(category).toLowerCase().replace(/^us /, "US ")} markets`;
  const band = bin >= 0.9 ? "90¢ or more" : `${Math.round(bin * 100)} to ${Math.round(bin * 100) + 10}¢`;
  const dn = distanceNote({ ...rec, rec_horizon: hz });
  if (!r || !n(r.n)) return <>No past {kind} were priced {band} at {HORIZON_SHORT[hz]}{dn ? <>, {dn}</> : null}, so there is no record to set beside this price.</>;
  const k = Math.round(n(r.n)! * n(r.yes_rate)!);
  return <>Too few to call a record: only {fmt.int(r.n)} past {kind} were priced {band} at {HORIZON_SHORT[hz]}{dn ? <> ({dn})</> : null}, and {fmt.int(k)} of them came true. The chart below shows that band as a hollow dot.</>;
}

function rulesFinding(rows: Row[], out: string) {
  const shown = rows.filter((r) => okeyOf(r) === out || n(r.price_now) == null);
  const off = shown.filter((r) => r.same_terms === false);
  const rs = shown.filter((r) => n(r.price_now) != null);
  if (off.length) return <>{off.map((r, i) => <>{i ? " " : ""}{r.terms_note ? String(r.terms_note).replace(/\.?$/, ".") : `${venueName(r.venue)}'s listing is not the question as asked.`}</>)}{rs.length > 1 && rs.every((r) => r.same_terms !== false && r.same_contract) ? <> {rs.map((r) => venueName(r.venue)).join(" and ")} settle on the same terms.</> : null}</>;
  if (rs.length < 2) return null;
  const diff = rs.find((r) => r.match_note);
  if (rs.every((r) => (r.same_terms ?? r.same_contract) && r.same_contract) && !diff) return "Checked by hand: the venues settle this on the same terms.";
  return diff ? <>The rules differ: {String(diff.match_note).replace(/\.$/, "")}.</> : "The venues' rules were not confirmed as the same contract; read both before comparing prices.";
}

function moneyFinding(rows: Row[]) {
  const vs = [...new Set(rows.map((r) => r.venue as string))].map((v) => ({ v, p: rows.filter((r) => r.venue === v).reduce((s, r) => s + (n(r.volume_premium) ?? 0), 0) })).filter((x) => x.p > 0).sort((a, b) => b.p - a.p);
  if (!vs.length) return null;
  return <>Traders have paid {vs.map((x, i) => <>{i ? (i === vs.length - 1 ? " and " : ", ") : ""}{fmt.usd(x.p)} on {venueName(x.v)}</>)} for contracts on this question.</>;
}
