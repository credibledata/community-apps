// About: how a price becomes a record, how many markets get that far, what the data cannot say, why the app is not
// public, and the sources the app shows with their terms.
import { useQuery, fact } from "../api";
import { fmt, venueName } from "../format";
import { Load, PageHead, Section } from "../ui";

const VENUE_OF: Record<string, string> = { Kalshi: "kalshi", Polymarket: "polymarket", "Manifold Markets": "manifold" };
// where each source shows up in the app; a source the app does not show is left out of the table
const USED: [RegExp, string][] = [
  [/^Kalshi$/, "Every page"], [/^Polymarket$/, "Every page"], [/^Manifold/, "Track records (How far to trust a price)"],
  [/^Polymarket on-chain fills/, "How much is traded and Strange trading (dollars paid and wallet patterns)"],
  [/^Board of Governors/, "The Fed and the economy"], [/^U\.S\. Bureau of Labor/, "The Fed and the economy"],
  [/Cleveland/, "The Fed and the economy (inflation numbers as first published)"], [/Philadelphia/, "The Fed and the economy (jobs numbers as first published)"],
  [/^GDELT/, "A question (news articles a day)"], [/^Wikimedia pageviews/, "A question (page views a day)"],
  [/^Wikipedia \(article text\)/, "How far to trust a price (2026 midterm margins)"], [/^midterms2026/, "How far to trust a price (2026 midterms)"],
];
const usedOn = (src: string) => USED.find(([re]) => re.test(src))?.[1] ?? null;
// builder notes stay out of reader-facing text: table names, ledger references, dead links, research notes
const plain = (t: unknown) => String(t ?? "")
  .replace(/\s*\([^)]*\bpm_[\w*]+[^)]*\)/g, "").replace(/\s*\(ledger [^)]*\)/g, "").replace(/\s*\([^)]*\b404\b[^)]*\)/g, "")
  .split(/(?<=\.)\s+/).filter((x) => !/research notes|returned 404/i.test(x)).join(" ").trim()
  .replace(/\bfirst prints?\b/g, "numbers as first published");
const FUNNEL: [string, string][] = [["listed", "Listed"], ["traded", "Ever traded"], ["paid_1k", "$1,000 or more paid"], ["scored_h7", "Scored a week out"], ["thin_h7", "Priced a week out, but thin"]];

export function AboutPage() {
  const credits = useQuery("credits");
  const meta = useQuery("meta");
  const facts = useQuery("facts");
  const fx = (k: string) => fact(facts.rows, k);
  const listedClose = fx("listed_close_h7_markets");
  const through = (src: string, own: unknown) => {
    const v = VENUE_OF[src];
    const m = v ? meta.rows.find((r) => r.venue === v) : null;
    return m ? fmt.dayTime(m.data_through_ts) : own ? fmt.day(own) : "Not dated";
  };
  const venues = ["kalshi", "polymarket", "manifold"].filter((v) => fx(`funnel_${v}_listed`));
  const pRow = fx("funnel_polymarket_listed") && fx("funnel_polymarket_traded") && fx("funnel_polymarket_scored_h7")
    ? { listed: fx("funnel_polymarket_listed")!.value, traded: fx("funnel_polymarket_traded")!.value, scored: fx("funnel_polymarket_scored_h7")!.value } : null;
  return (
    <>
      <PageHead title="About these numbers" lede="How a price is set beside its record, how many markets make it that far, and what the data cannot tell you. Then where the data comes from, the terms it comes under, and why this app is not public." />

      <Section title="How a price becomes a record">
        <dl class="rules-list">
          <dt>A price is not a probability</dt><dd>A contract pays $1 if the answer is Yes. Its price is what someone paid for it. The app says "priced at 70¢" and shows, beside it, how often prices like it came true.</dd>
          <dt>Calibration</dt><dd>Of the markets priced at 70¢, how many came true. Prices are grouped in 10-cent bands, and each band shows its count.</dd>
          <dt>When the answer is due</dt><dd>Distances are counted back from when the answer is fixed, where that is known in advance. That is when the first polls close on US election day, when the Fed's statement comes out, when the CPI is released, or three hours after a sports game starts. Otherwise they count from the venue's listed close. On the board, where the other venue lists the same contract with an earlier close, they count from that earlier close. They never count from the actual settlement, because a "by this date" market can settle Yes early but No only at the date.{listedClose ? <> Counting from the listed close instead would give {fmt.int(listedClose.value)} markets a "week out" price taken much nearer the answer. Most are games listed to close days after the game.</> : null}</dd>
          <dt>Distances</dt><dd>Prices are taken two years, one year, 180, 90, 30, 7 and 1 day before the answer is due, and one week after a market opened. A market counts at a distance only if it was open then, and a price taken after the answer was public is dropped. A record on the board uses the nearest of these distances, and says so when it is not close.</dd>
          <dt>Which price</dt><dd>For scoring, the price is the midpoint between the best offer to buy and the best offer to sell, where there is one. Polymarket's quotes give it, and so do the bids and asks in Kalshi's hourly price history. Otherwise it is the average price of trades over the 24 hours before. Manifold has no offers to buy or sell, so its price is where the market stood after the last trade before that distance. On the board, Kalshi's price now is the average of its last 24 hours of trades, because its live quotes are not in this data. The last trade before the end is never used. By then the answer is often known.</dd>
          <dt>Floors</dt><dd>A scored price needs at least $1,000 paid for contracts before it, and buy and sell offers no more than 10 cents apart where that is known. On Manifold, which is play money, it needs 1,000 mana paid and 10 traders. Markets below a floor are kept and shown apart as thin, never dropped.</dd>
          <dt>A record</dt><dd>A record needs at least 20 past markets of the same kind, priced in the same band at the same distance. Under 30 it is marked as few. Where there are fewer than 20, the app says there is too little history.</dd>
          <dt>Questions with several outcomes</dt><dd>On a question with several candidates, the Yes prices should add up to $1 but rarely do exactly. For scoring they are scaled to add up to $1. The prices the app shows are as traded unless a chart says otherwise.</dd>
          <dt>Outcomes</dt><dd>The value each contract paid, from 0 to $1. Voided markets are left out.</dd>
          <dt>A baseline</dt><dd>Accuracy sits beside the base rate, the share of Yes in that kind of question at that distance. Skill is how much better the prices did than always guessing the base rate. 0 is no better, and 1 is perfect. It is the score this app uses. The one exception compares a fixed set of markets, and shows the average squared error, called the Brier score.</dd>
          <dt>Volume</dt><dd>Each trade is counted once, on the side of the trader who took the price. "At $1 a contract" counts every contract at its payout, the way venues report volume. "Paid" counts what traders spent. Combos, contracts that join several outcomes, are their own category.</dd>
          <dt>Wallets</dt><dd>Polymarket trades carry anonymous wallet ids. The app flags patterns such as round trips and trading after the answer, and never names a wallet or links one to a person.</dd>
          <dt>Missing</dt><dd>Shown as a dash or its own group, never as zero.</dd>
        </dl>
      </Section>

      <Section title="From millions of markets to tens of thousands scored"
        finding={fx("funnel_kalshi_listed") && fx("funnel_kalshi_scored_h7") ? <>Kalshi has listed {fmt.int(fx("funnel_kalshi_listed")!.value)} markets. {fmt.int(fx("funnel_kalshi_scored_h7")!.value)} of them can be scored a week before their answer. Most markets never trade, and most that do live for less than a week, so they have no price a week out.</> : null}
        read={pRow ? <>Read a row left to right. Polymarket listed <b>{fmt.int(pRow.listed)}</b> markets. {fmt.int(pRow.traded)} of them ever traded, and {fmt.int(pRow.scored)} were scored a week out.</> : null}
        method="A market is scored a week out only if it was open and priced 7 days before its answer, had at least $1,000 paid by then, and settled. Thin means priced a week out but below a floor, and shown apart.">
        <Load q={facts} h={160} soon="Fills in once the score step has written its facts table.">
          {() => (
            <div class="tv-scroll"><table class="tbl narrow">
              <thead><tr><th>Venue</th><th>Data through</th>{FUNNEL.map(([, l]) => <th class="num">{l}</th>)}</tr></thead>
              <tbody>{venues.map((v) => {
                const m = meta.rows.find((r) => r.venue === v);
                return <tr><td>{venueName(v)}{v === "manifold" ? <div class="muted">play money: "paid" is in mana</div> : null}</td><td>{m ? fmt.dayTime(m.data_through_ts) : "–"}</td>{FUNNEL.map(([k]) => <td class="num">{fmt.int(fx(`funnel_${v}_${k}`)?.value)}</td>)}</tr>;
              })}</tbody>
            </table></div>
          )}
        </Load>
        {fx("thin_h7_kalshi_premium_under_1000") && fx("thin_h7_polymarket_premium_under_1000") ? <p class="note">The three thin counts are close by chance. Each venue's floor binds for its own reasons. Kalshi: {fmt.int(fx("thin_h7_kalshi_premium_under_1000")!.value)} under $1,000 paid, {fmt.int(fx("thin_h7_kalshi_spread_over_10c")?.value)} with buy and sell offers over 10 cents apart. Polymarket: {fmt.int(fx("thin_h7_polymarket_premium_under_1000")!.value)} under $1,000, {fmt.int(fx("thin_h7_polymarket_premium_unknown_after_dump")?.value)} whose dollars paid are unknown after 4 Oct 2026. Manifold: {fmt.int(fx("thin_h7_manifold_premium_under_1000_mana")?.value)} under 1,000 mana, {fmt.int(fx("thin_h7_manifold_traders_under_10")?.value)} with under 10 traders. A market can fail more than one floor.</p> : null}
      </Section>

      <Section title="What the data cannot say">
        <ul class="plain">
          <li>Manifold has no live prices here. It counts in the track records, as play money, and is not on the board or in the scores that compare venues.</li>
          <li>Polymarket's dollars paid and wallet data stop on 4 Oct 2026, except for about 1,000 markets the app tracks.</li>
          <li>Polymarket US publishes no trades, so it is left out.</li>
          <li>News article counts exist for only a few tracked questions. The rest show Wikipedia page views only.</li>
          <li>Prices that moved before unscheduled news cannot be checked. The data has no announcement times for them.</li>
          <li>Nothing here is advice. Links to a venue's page are there as the source of a price.</li>
        </ul>
      </Section>

      <Section title="Why this app is not public">
        <p class="prose">Kalshi's data terms list "publicly displaying, publishing" its data among uses that are "strictly prohibited". Manifold's terms say its content may not be "publicly displayed ... for any commercial purpose whatsoever, without our express prior written permission". Polymarket's terms bar data use by some professional firms "unless otherwise agreed to in writing". None of the three has been asked for permission. This app is shared only with members of Credible's community organisation and is not listed publicly. The table below quotes each source's terms.</p>
      </Section>

      <Section title="Sources, where the app uses them, and their terms">
        <Load q={credits} h={300} soon="Fills in once the open-data builder has written the credits.">
          {(rows) => (
            <div class="tv-scroll"><table class="tbl credits">
              <thead><tr><th>Source</th><th>Used on</th><th>What it gives</th><th>Terms</th><th>Permission</th><th>Data through</th></tr></thead>
              <tbody>{rows.filter((r) => usedOn(String(r.source))).map((r) => {
                const att = plain(r.attribution);
                const first = String(r.source).split(/[\s,(]+/).find((w) => w.length > 3)?.toLowerCase() ?? "";
                const showAtt = att && !(first && att.toLowerCase().includes(first));
                return <tr><td>{r.link ? <a href={r.link} rel="noopener noreferrer" target="_blank">{r.source}</a> : r.source}{showAtt ? <div class="muted">{att}</div> : null}</td><td>{usedOn(String(r.source))}</td><td>{plain(r.gives)}</td><td>{plain(r.terms)}{r.quote ? <div class="muted">{plain(r.quote)}</div> : null}</td><td>{r.permission ?? "not asked"}</td><td>{through(String(r.source), r.data_runs_through)}</td></tr>;
              })}</tbody>
            </table></div>
          )}
        </Load>
      </Section>
    </>
  );
}
