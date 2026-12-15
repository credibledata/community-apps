// The business: what the volume numbers mean, what is traded, where the money sits, and how prices hold together
// across products and venues. URL: #/business?v=
import { useQuery, fact, type Row } from "../api";
import { setParams } from "../route";
import { fmt, venueName, venueColor, toDate, n, GROUP, GROUP_ORDER, today, STACK, STACK_ORDER, stackOf, stackColor } from "../format";
import { Load, Load2, PageHead, Section, Seg, VenueSources, Legend } from "../ui";
import { LineChart, StackedArea, Slope, Columns, StripRows, TableView, Scatter } from "../charts";

const VENUES: [string, string][] = [["kalshi", "Kalshi"], ["polymarket", "Polymarket"]];
const LEGS: [string, (k: number) => boolean][] = [["2 or 3 legs", (k) => k <= 3], ["4 or 5 legs", (k) => k >= 4 && k <= 5], ["6 to 9 legs", (k) => k >= 6 && k <= 9], ["10 or more legs", (k) => k >= 10]];
const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); const m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };

/** months from the first with at least 1% of the busiest month's dollars paid, leaving out the current partial month */
function shownMonths(rows: Row[], isPartial: (m: unknown) => boolean) {
  const by = sumBy(rows, (r) => String(r.month), rows.some((r) => "premium_usd" in r) ? "premium_usd" : "premium");
  const top = Math.max(0, ...by.values());
  const ms = [...by.keys()].sort().filter((m) => !isPartial(m));
  const first = ms.findIndex((m) => (by.get(m) ?? 0) >= top * 0.01);
  return first < 0 ? ms : ms.slice(first);
}

function sumBy(rows: Row[], keyF: (r: Row) => string, val: string) {
  const out = new Map<string, number>();
  for (const r of rows) { const k = keyF(r); out.set(k, (out.get(k) ?? 0) + (n(r[val]) ?? 0)); }
  return out;
}

export function BusinessPage({ params }: { params: Record<string, string> }) {
  const byV = useQuery("volume_by_venue");
  const byG = useQuery("volume_by_group");
  const mvt = useQuery("money_vs_trading");
  const par = useQuery("parlays");
  const tp = useQuery("two_prices");
  const sd = useQuery("settle_diff");
  const dates = useQuery("dates");
  const facts = useQuery("facts");
  const settled = fact(facts.rows, "same_contract_settled_differently");
  const v = params.v ?? "kalshi";
  const marks = dates.rows.filter((d) => String(d.pages).includes("business")).map((d) => ({ x: toDate(d.day)!, label: d.label }));
  const isPartial = (m: unknown) => { const d = toDate(m); const t = today(); return !!d && d.getUTCFullYear() === t.getUTCFullYear() && d.getUTCMonth() === t.getUTCMonth(); };

  // findings, each read from the rows the chart draws
  const vRows = byV.rows.filter((r) => r.venue === v);
  const chartMonths = shownMonths(vRows, isPartial);
  const inChart = vRows.filter((r) => chartMonths.includes(String(r.month)));
  const tot = (k: string) => inChart.reduce((s, r) => s + (n(r[k]) ?? 0), 0);
  const gRows = byG.rows.filter((r) => r.venue === v);
  const gTot = (g: string, k: string) => gRows.filter((r) => r.category_group === g).reduce((s, r) => s + (n(r[k]) ?? 0), 0);
  const gAll = (k: string) => gRows.reduce((s, r) => s + (n(r[k]) ?? 0), 0);
  const combosN = gAll("notional_usd") ? gTot("combos", "notional_usd") / gAll("notional_usd") : 0, combosP = gAll("premium_usd") ? gTot("combos", "premium_usd") / gAll("premium_usd") : 0;
  const topG = GROUP_ORDER.map((g) => ({ g, p: gAll("premium_usd") ? gTot(g, "premium_usd") / gAll("premium_usd") : 0 })).sort((a, b) => b.p - a.p)[0];
  const sportsShare = (venue: string) => {
    const rs = byG.rows.filter((r) => r.venue === venue && !isPartial(r.month));
    const t = sumBy(rs, (r) => String(r.month), "premium_usd"), sp = sumBy(rs.filter((r) => r.category_group === "sports"), (r) => String(r.month), "premium_usd");
    return [...t.keys()].sort().filter((m) => t.get(m)! >= 1e8).map((m) => ({ m, s: (sp.get(m) ?? 0) / t.get(m)! }));
  };
  const ks = sportsShare("kalshi"), ps = sportsShare("polymarket");
  const kPeak = [...ks].sort((a, b) => b.s - a.s)[0], kLast = ks[ks.length - 1], pLow = [...ps].sort((a, b) => a.s - b.s)[0], pLast = ps[ps.length - 1];
  const grp = (g: string) => mvt.rows.find((r) => r.category_group === g);
  const legsOf = par.rows.map((r) => ({ k: Number(r.n_legs), m: n(r.combo_price)! / n(r.legs_product)! })).filter((x) => isFinite(x.m) && x.m > 0);
  const above = legsOf.length ? legsOf.filter((x) => x.m > 1).length / legsOf.length : 0;
  const legRows = LEGS.map(([label, f]) => { const xs = legsOf.filter((x) => f(x.k)).map((x) => x.m); return { label, xs, med: xs.length ? median(xs) : 1, up: xs.length ? xs.filter((x) => x > 1).length / xs.length : 0 }; });
  const tpAll = tp.rows.reduce((s, r) => s + (n(r.n_pairs) ?? 0), 0), tpIn = tp.rows.filter((r) => r.inside_fee_band).reduce((s, r) => s + (n(r.n_pairs) ?? 0), 0);
  const fee = n(tp.rows[0]?.fee_band_cents);
  const tpContracts = n(tp.rows[0]?.n_contracts);

  // the marks each explanation reads aloud
  const volMark = (() => { const m = chartMonths[chartMonths.length - 1]; if (!m) return null; const rs = inChart.filter((r) => String(r.month) === m); return { m, n: rs.reduce((s, r) => s + (n(r.notional_usd) ?? 0), 0), p: rs.reduce((s, r) => s + (n(r.premium_usd) ?? 0), 0) }; })();
  const mixMark = (() => { const ms = shownMonths(gRows, isPartial); const m = ms[ms.length - 1]; if (!m) return null; const rs = gRows.filter((r) => String(r.month) === m && r.category_group === "sports"); return rs.length ? { m, n: rs.reduce((s, r) => s + (n(r.notional_usd) ?? 0), 0), p: rs.reduce((s, r) => s + (n(r.premium_usd) ?? 0), 0) } : null; })();
  const sportsMark = (() => { const lastK = ks.length ? toDate(ks[ks.length - 1].m)! : null; const alone = (d: { x: Date }) => marks.every((o) => o === d || Math.abs(+o.x - +d.x) > 20 * 86400000); const mk = [...marks].reverse().filter((d) => lastK && d.x <= lastK && alone(d)).find((d) => ks.some((k) => toDate(k.m)!.toISOString().slice(0, 7) === d.x.toISOString().slice(0, 7))); if (!mk) return null; const k = ks.find((q) => toDate(q.m)!.toISOString().slice(0, 7) === mk.x.toISOString().slice(0, 7))!; return { m: k.m, s: k.s, label: String(mk.label) }; })();
  // the first column wholly outside the band: a column holds gaps from gap_lo up to the next cent
  const tpMark = fee != null ? tp.rows.filter((r) => n(r.gap_lo)! >= fee).sort((a, b) => n(a.gap_lo)! - n(b.gap_lo)!)[0] : undefined;
  return (
    <>
      <PageHead title="How much is traded, and what" lede={<>Venues report volume by counting every contract at its $1 payout. Most contracts cost far less. This page sets what traders actually paid beside that headline count. It shows what they trade, where their money sits, and whether the same contract costs the same on two venues.</>} />

      <Section title="Monthly volume, counted at $1 a contract and at the price paid"
        finding={vRows.length ? <>From {fmt.month(chartMonths[0])} to {fmt.month(chartMonths[chartMonths.length - 1])}, {venueName(v)}'s trades come to {fmt.usd(tot("notional_usd"))} counted at $1 a contract. Traders actually paid {fmt.usd(tot("premium_usd"))}.{v === "polymarket" ? <> Less the trades flagged as wash trading, they paid {fmt.usd(tot("premium_ex_wash_usd"))}.</> : null}</> : null}
        read={volMark ? <>The upper line counts every contract at $1. The line under it is what traders paid. In <b>{fmt.month(volMark.m)}</b>, that was {fmt.usd(volMark.n)} against {fmt.usd(volMark.p)}.</> : null}
        method={<>Each trade is counted once, on the side of the trader who took the price. {v === "polymarket" ? "Polymarket's dollars paid stop in September 2026. Wash trading means round trips between linked wallets that add volume without anyone changing position." : "Months before trading reached a hundredth of the busiest month are left out, and so is the month still running."}</>}>
        <div class="controls"><Seg label="Venue" value={v} onChange={(x) => setParams({ v: x === "kalshi" ? null : x })} options={VENUES} /></div>
        <Load q={byV} h={280} soon="Fills in once the score step has built monthly volume.">
          {() => {
            const months = shownMonths(vRows, isPartial);
            const nt = sumBy(vRows, (r) => String(r.month), "notional_usd"), pr = sumBy(vRows, (r) => String(r.month), "premium_usd");
            const ex = sumBy(vRows.filter((r) => r.premium_ex_wash_usd != null), (r) => String(r.month), "premium_ex_wash_usd");
            const series = [
              { key: "n", label: "At $1 a contract", color: "var(--hz-mid)", points: months.map((m) => ({ x: toDate(m)!, y: nt.get(m) ?? null })) },
              { key: "p", label: "Paid", color: "var(--ink)", points: months.map((m) => ({ x: toDate(m)!, y: pr.get(m) ?? null })) },
              ...(v === "polymarket" ? [{ key: "x", label: "Paid, less wash", color: "var(--ink)", dash: "4 3", points: months.map((m) => ({ x: toDate(m)!, y: ex.get(m) ?? null })) }] : []),
            ];
            return <><LineChart name="vol-ways" label="Monthly volume counted at $1 a contract and as dollars paid" series={series} yFmt={fmt.usdAxis} tipY={fmt.usd} tipX={(d) => fmt.month(d)} />
              <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} /></>;
          }}
        </Load>
      </Section>

      <Section title="What is traded, counted at $1 a contract and at the price paid"
        finding={gRows.length ? (combosN > 0.01 ? <>Combos join several outcomes into one contract. They make up {fmt.perDollar(combosN)} of {venueName(v)}'s volume at $1 a contract, and only {fmt.perDollar(combosP)} traders paid. They are cheap contracts with large payouts.</> : <>{GROUP[topG.g]} drew {fmt.perDollar(topG.p)} {venueName(v)} traders paid.</>) : null}
        read={mixMark ? <>Both charts share one scale, so cheap contracts shrink from left to right. In <b>{fmt.month(mixMark.m)}</b>, sports came to {fmt.usd(mixMark.n)} at $1 a contract and {fmt.usd(mixMark.p)} paid.</> : null}>
        <Load q={byG} h={300} soon="Fills in once the score step has built monthly volume by category.">
          {() => {
            const months = shownMonths(gRows, isPartial);
            const keys = STACK_ORDER.filter((g) => gRows.some((r) => stackOf(r.category_group) === g && (n(r.notional_usd) ?? 0) > 0));
            const mk = (k: string) => months.map((m) => ({ x: toDate(m)!, v: Object.fromEntries(keys.map((g) => [g, gRows.filter((r) => String(r.month) === m && stackOf(r.category_group) === g).reduce((s, r) => s + (n(r[k]) ?? 0), 0)])) }));
            const a = mk("notional_usd"), b = mk("premium_usd");
            const top = Math.max(...a.map((r) => Object.values(r.v).reduce((s, x) => s + x, 0)));
            const colors = Object.fromEntries(keys.map((g) => [g, stackColor(g)]));
            return <div class="pair">
              <div><h3>At $1 a contract</h3><StackedArea name="mix-notional" label="Monthly volume at $1 a contract by category" keys={keys} colors={colors} names={STACK} rows={a} yFmt={fmt.usdAxis} yMax={top} endLabels /></div>
              <div><h3>Paid</h3><StackedArea name="mix-premium" label="Monthly dollars paid by category" keys={keys} colors={colors} names={STACK} rows={b} yFmt={fmt.usdAxis} yMax={top} endLabels /></div>
            </div>;
          }}
        </Load>
      </Section>

      <Section title="Sports as a share of what traders paid, by venue"
        finding={kPeak && kLast && pLow && pLast ? <>On Kalshi, sports went from {fmt.perDollar(kPeak.s)} paid in {fmt.month(kPeak.m)} to {Math.round(kLast.s * 100)} cents in {fmt.month(kLast.m)}, as combos and crypto grew. On Polymarket it rose from {Math.round(pLow.s * 100)} cents in {fmt.month(pLow.m)} to {Math.round(pLast.s * 100)} cents in {fmt.month(pLast.m)}.</> : null}
        read={sportsMark ? <>The upright lines mark court rulings, regulator actions and venue changes. In <b>{fmt.month(sportsMark.m)}</b>, the month marked “{sportsMark.label}”, sports drew {fmt.perDollar(sportsMark.s)} Kalshi traders paid.</> : null}
        method="Full months with at least $100 million paid.">
        <Load2 a={byG} b={dates} h={280} soon="Fills in once the score step has built monthly volume by category.">
          {() => {
            const series = [["kalshi", ks], ["polymarket", ps]].map(([x, pts]: any) => ({ key: x, label: venueName(x), color: venueColor(x), points: pts.map((p: any) => ({ x: toDate(p.m)!, y: p.s })) }));
            return <><LineChart name="sports-share" label="Sports share of dollars paid by venue" series={series} yDomain={[0, 1]} yFmt={(x) => fmt.pct(x)} marks={marks} tipX={(d) => fmt.month(d)} />
              <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} /></>;
          }}
        </Load2>
      </Section>

      <Section layout="side" title="Where the money sits, against where the trading is: Kalshi, the last 30 days"
        finding={grp("politics") && grp("crypto") ? <>Politics and world questions drew {fmt.perDollar(grp("politics")!.share_premium)} paid, but they hold {fmt.perDollar(grp("politics")!.share_open_interest)} left in open contracts. Crypto is the reverse. It drew {fmt.perDollar(grp("crypto")!.share_premium)} paid and holds {Math.round(n(grp("crypto")!.share_open_interest)! * 100)} cents of every dollar. In a week, traders paid {Math.round(n(grp("crypto")!.turnover_7d)!)} times the money held on crypto.</> : null}
        read={grp("combos") ? <>Each line runs from a group's share of what was paid, on the left, to its share of the money held, on the right. <b>Combos</b> drew {fmt.perDollar(grp("combos")!.share_premium)} paid and hold {Math.round(n(grp("combos")!.share_open_interest)! * 100)} cents of every dollar.</> : null}
        method="Kalshi only, since Polymarket publishes no figure for money held. The 30 days run to the data's end, a different window from the monthly charts above.">
        <Load q={mvt} h={320} soon="Fills in once the score step has built it.">
          {(rows) => <Slope name="money-vs-trading" label="Share of dollars paid against share of money held, by kind of question, Kalshi" aTitle="Share of dollars paid" bTitle="Share of money held" aShort="Paid" bShort="Held" fmtV={(x) => fmt.pct(x, x > 0 && x < 0.01 ? 1 : 0)}
            rows={GROUP_ORDER.map((g) => rows.find((r) => r.category_group === g)).filter((r: any) => r && n(r.share_premium) != null && n(r.share_open_interest) != null).map((r: any) => ({ key: r.category_group, label: r.group_label, a: n(r.share_premium)!, b: n(r.share_open_interest)!, strong: r.category_group === "politics" || r.category_group === "crypto",
              aria: `${r.group_label}: ${fmt.pct(r.share_premium, 1)} of dollars paid, ${fmt.pct(r.share_open_interest, 1)} of money held`,
              tip: <><b>{r.group_label}</b><div>It drew {fmt.perDollar(r.share_premium)} paid in the 30 days, and holds {fmt.perDollar(r.share_open_interest)} still in open contracts. In a week, traders paid {fmt.dec(r.turnover_7d, 1)} times the money held.</div></> }))} />}
        </Load>
      </Section>

      <Section title="Combo prices against the product of their legs' prices"
        finding={legsOf.length ? <>Of {fmt.int(legsOf.length)} Kalshi combos, {fmt.outOf(above)} traded above what their legs imply. The markup grew with the legs. For the combo in the middle of each row, it went from {fmt.times(legRows[0].med)} with {legRows[0].label.replace(" legs", "")} legs to {fmt.times(legRows[legRows.length - 1].med)} with {legRows[legRows.length - 1].label.replace(" legs", "")}.</> : null}
        read={legRows[1] && legRows[1].xs.length ? <>Each dot is one combo, placed at its price divided by the product of its legs' prices. 1 is fair. In the <b>{legRows[1].label}</b> row, {fmt.outOf(legRows[1].up)} sat above fair.</> : null}
        method="A combo joins several outcomes, its legs, into one contract that pays only if all of them happen. The upright tick marks the middle combo, and the piles at the two ends hold everything beyond the scale. Most of these trades were buyers paying the asking price, so part of the markup is the spread.">
        <Load q={par} h={260} soon="Fills in once the score step has built a sample of combos.">
          {() => <StripRows name="parlays" label="Combo price over the product of its legs, by number of legs" xDomain={[0.25, 16]} xTicks={[0.25, 0.5, 1, 2, 4, 8, 16]} xFmt={(x) => (x < 1 ? `${x}×` : `${x}×`)} refX={{ x: 1, label: "fair" }}
            rows={legRows.map((r) => ({ key: r.label, label: r.label, values: r.xs, median: r.med, note: `${fmt.pct(r.up)} above fair` }))} />}
        </Load>
      </Section>

      <Section title="The same contract, two prices: Kalshi minus Polymarket"
        finding={tpAll ? <>Of {fmt.int(tpAll)} matched prices{tpContracts ? <> across {fmt.int(tpContracts)} contracts</> : null}, {fmt.outOf(tpIn / tpAll)} sat within {fee}¢ of each other. That gap is less than it costs to trade it away.</> : null}
        read={tpMark ? <>Each column counts matched prices with that gap. The shaded band is what fees and half the spreads would take. In <b>{fmt.int(tpMark.n_pairs)}</b> of them, Kalshi was {n(tpMark.gap_lo)} to {n(tpMark.gap_lo)! + 1}¢ higher, just outside the band.</> : null}
        method="Contracts checked by hand as the same, priced at the same minute. The end columns hold every gap of 20¢ or more.">
        <Load q={tp} h={220} soon="Fills in once the score step has built the matched contracts.">
          {(rows) => (
            <Columns name="two-prices" yTitle="Matched prices" label="Price gap between Kalshi and Polymarket on matched contracts" xFmt={(g) => `${g > 0 ? "+" : g < 0 ? "−" : ""}${Math.abs(g)}¢`} xTicks={[-20, -10, 0, 10, 20]} band={{ x0: -(fee ?? 0), x1: fee ?? 0, label: "Inside fees" }}
              cols={rows.map((r) => ({ x0: n(r.gap_lo)!, x1: n(r.gap_lo)! + 1, y: n(r.n_pairs)!, color: "var(--ink-2)", tip: <><b>{n(r.gap_lo)! <= -20 ? "Kalshi 20¢ or more lower" : n(r.gap_lo)! >= 19 ? "Kalshi 19¢ or more higher" : `Kalshi ${fmt.move(n(r.gap_lo)! / 100)} against Polymarket`}</b><div>{fmt.int(r.n_pairs)} matched prices</div></> }))} />
          )}
        </Load>
      </Section>

      <Section title="When two venues paid out differently on the same question"
        finding={settled ? <>Of {fmt.int(settled.n)} pairs checked as the same contract and settled on both venues, {settled.value === 0 ? "none" : fmt.int(settled.value)} paid out differently.{sd.rows.length ? <> {sd.rows.length === 1 ? "One near match" : `${sd.rows.length === 2 ? "Two" : fmt.int(sd.rows.length)} near matches`} with different rules did. {sd.rows.length === 1 ? "It is" : "They are"} in the table below.</> : null}</> : null}
        read={sd.rows[0] ? <>Read a row left to right. <b>{String(sd.rows[0].title).replace(/\?$/, "")}</b> paid {fmt.axisCents(sd.rows[0].venue_a === "kalshi" ? sd.rows[0].settled_a : sd.rows[0].settled_b)} a contract on Kalshi and {fmt.axisCents(sd.rows[0].venue_a === "kalshi" ? sd.rows[0].settled_b : sd.rows[0].settled_a)} on Polymarket.</> : null}
        method="Paid is what one Yes contract paid at settlement.">
        <Load q={sd} h={140} soon="Fills in once the score step has built the matched contracts." empty="No matched contracts paid out differently.">
          {(rows) => (
            <div class="tv-scroll"><table class="tbl">
              <thead><tr><th>Question</th><th class="num">Kalshi paid</th><th class="num">Polymarket paid</th><th>Why</th></tr></thead>
              <tbody>{rows.map((r) => <tr><td>{r.title}</td><td class="num">{fmt.axisCents(r.venue_a === "kalshi" ? r.settled_a : r.settled_b)}</td><td class="num">{fmt.axisCents(r.venue_a === "kalshi" ? r.settled_b : r.settled_a)}</td><td>{String(r.note ?? "").replace(/\s*\(ledger [^)]*\)/g, "").replace(/;\s+(\S)/g, (_, c: string) => `. ${c.toUpperCase()}`)}</td></tr>)}</tbody>
            </table></div>
          )}
        </Load>
      </Section>
      <TableView caption="Show monthly volume by venue" rows={byV.rows} cols={[{ key: "venue", label: "Venue", fmt: venueName }, { key: "month", label: "Month", fmt: fmt.month }, { key: "notional_usd", label: "At $1 a contract", fmt: fmt.usd, num: true }, { key: "premium_usd", label: "Paid", fmt: fmt.usd, num: true }, { key: "premium_ex_wash_usd", label: "Paid, less wash", fmt: fmt.usd, num: true }]} />
      <VenuePairs params={params} />
      <VenueSources venues={["kalshi", "polymarket"]} />
    </>
  );
}

const PAIR_HZ: [string, string][] = [["h30", "30 days"], ["h7", "7 days"], ["h1", "1 day"]];
const PAIR_OUT: Record<string, string> = { h30: "30 days before the answer", h7: "a week before the answer", h1: "a day before the answer" };

/** The same contract on both venues, settled the same way: each venue's price at one distance, and which was closer. */
function VenuePairs({ params }: { params: Record<string, string> }) {
  const hz = params.ph ?? "h7";
  const rows = useQuery("venue_pairs", { HZ: hz });
  const sum = useQuery("venue_pairs_summary");
  const s = sum.rows.find((r) => r.horizon === hz);
  const wide = rows.rows.filter((r) => n(r.gap)! >= 0.05);
  const mark = wide.length > 1 ? wide[Math.floor(wide.length / 2)] : rows.rows[0];
  const cents = (v: unknown) => `${(n(v)! * 100).toFixed(1)} cents`;
  return (
    <Section id="venue-pairs" layout="side" title="The same contract on both venues: whose price was closer to the answer"
      finding={s ? <>On {fmt.int(s.pairs)} contracts both venues listed and settled the same way, their prices {PAIR_OUT[hz]} were {cents(s.gap_avg)} apart on average. Polymarket's price was closer to the answer {fmt.int(s.polymarket_closer)} times and Kalshi's {fmt.int(s.kalshi_closer)} times. Where they were 5 cents or more apart, Polymarket was closer {fmt.int(s.wide_polymarket_closer)} times and Kalshi {fmt.int(s.wide_kalshi_closer)}.</> : null}
      read={mark ? <>Each dot is one contract, placed by its price on each venue, so a dot on the diagonal means they agreed. <b>{String(mark.question)}</b> was {fmt.cents(mark.price_kalshi)} on Kalshi and {fmt.cents(mark.price_polymarket)} on Polymarket, and it {n(mark.y) === 1 ? "came true" : "did not come true"}.</> : null}
      method="Kalshi's price is the average of its trades over the day before, and Polymarket's the middle of its quotes where it has them, so part of a gap is how each venue is priced. Contracts the venues paid out differently are left out, and so are prices with under $1,000 paid before them.">
      <div class="controls"><Seg label="Time before the answer" value={hz} onChange={(x) => setParams({ ph: x === "h7" ? null : x })} options={PAIR_HZ} /></div>
      <Load q={rows} h={420} soon="Fills in once the business builder has matched the two venues." empty="No pairs at this distance.">
        {(rs) => <>
          <Scatter name="venue-pairs" label={`Kalshi's price against Polymarket's on the same contract, ${PAIR_OUT[hz]}`} square diag="agree" xDomain={[0, 1]} yDomain={[0, 1]}
            xFmt={(v) => `${Math.round(v * 100)}¢`} yFmt={(v) => `${Math.round(v * 100)}¢`} xTitle="Kalshi" yTitle="Polymarket"
            dots={rs.map((r) => ({ x: n(r.price_kalshi)!, y: n(r.price_polymarket)!, r: 4, color: n(r.y) === 1 ? "var(--yes)" : "var(--no)",
              label: `${r.question}: ${fmt.cents(r.price_kalshi)} on Kalshi, ${fmt.cents(r.price_polymarket)} on Polymarket, ${n(r.y) === 1 ? "came true" : "did not"}`,
              tip: <>“{String(r.question)}” was {fmt.cents(r.price_kalshi)} on Kalshi and {fmt.cents(r.price_polymarket)} on Polymarket {PAIR_OUT[hz]}. It {n(r.y) === 1 ? "came true" : "did not come true"}{r.closer === "tie" ? "" : `, so ${r.closer === "kalshi" ? "Kalshi" : "Polymarket"} was closer`}.</> }))} />
          <ul class="legend"><li><i class="sw dot" style={{ background: "var(--yes)" }} />Came true</li><li><i class="sw dot" style={{ background: "var(--no)" }} />Did not come true</li><li><i class="sw line" style={{ background: "var(--ink-3)" }} />Where the two prices agree</li></ul>
        </>}
      </Load>
    </Section>
  );
}
