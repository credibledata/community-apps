// The business: what the volume numbers mean, what is traded, where the money sits, and how prices hold together
// across products and venues. URL: #/business?v=
import { useQuery, fact, type Row } from "../api";
import { setParams } from "../route";
import { fmt, venueName, venueColor, toDate, n, GROUP, GROUP_ORDER, today, STACK, STACK_ORDER, stackOf, stackColor } from "../format";
import { Load, Load2, PageHead, Section, Seg, VenueSources, Legend } from "../ui";
import { LineChart, StackedArea, HBars, Columns, StripRows, TableView } from "../charts";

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

  return (
    <>
      <PageHead title="How much is traded, and what" lede={<>Venues report volume by counting every contract at its $1 payout, though most cost far less. This page sets what traders actually paid beside that headline count, shows what they trade and where their money sits, and checks whether the same contract costs the same on two venues.</>} />

      <Section title="Monthly volume, counted at $1 a contract and at the price paid"
        finding={vRows.length ? <>{venueName(v)}: {fmt.usd(tot("notional_usd"))} counted at $1 a contract, {fmt.usd(tot("premium_usd"))} actually paid{v === "polymarket" ? <>, {fmt.usd(tot("premium_ex_wash_usd"))} less trades flagged as wash trading</> : null}, from {fmt.month(chartMonths[0])} to {fmt.month(chartMonths[chartMonths.length - 1])}, the months the chart shows.</> : null}
        how={<>Each trade counted once, on the side of the trader who took the price. {v === "polymarket" ? "Polymarket's dollars paid stop in September 2026. Wash trading: round trips between linked wallets that add volume without anyone changing position." : "Months before trading reached 1% of the busiest month, and the current partial month, are left out of the chart and the totals."}</>}>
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
        finding={gRows.length ? (combosN > 0.01 ? <>Combos, contracts that join several outcomes into one, are {fmt.pct(combosN)} of {venueName(v)}'s volume at $1 a contract but {fmt.pct(combosP)} of what traders paid: they are cheap contracts with large payouts.</> : <>{GROUP[topG.g]} {topG.g === "sports" ? "are" : "is"} {fmt.pct(topG.p)} of what {venueName(v)} traders paid.</>) : null}
        how="The same trades on the same scale. Cheap contracts look large at $1 a contract and shrink to what was paid.">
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
        finding={kPeak && kLast && pLow && pLast ? <>Sports went from {fmt.pct(kPeak.s)} of what Kalshi traders paid ({fmt.month(kPeak.m)}) to {fmt.pct(kLast.s)} ({fmt.month(kLast.m)}), as combos and crypto grew. On Polymarket it rose from {fmt.pct(pLow.s)} ({fmt.month(pLow.m)}) to {fmt.pct(pLast.s)} ({fmt.month(pLast.m)}).</> : null}
        how="Full months with at least $100 million paid. The lines mark court rulings, regulator actions and venue changes.">
        <Load2 a={byG} b={dates} h={280} soon="Fills in once the score step has built monthly volume by category.">
          {() => {
            const series = [["kalshi", ks], ["polymarket", ps]].map(([x, pts]: any) => ({ key: x, label: venueName(x), color: venueColor(x), points: pts.map((p: any) => ({ x: toDate(p.m)!, y: p.s })) }));
            return <><LineChart name="sports-share" label="Sports share of dollars paid by venue" series={series} yDomain={[0, 1]} yFmt={(x) => fmt.pct(x)} marks={marks} tipX={(d) => fmt.month(d)} />
              <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} /></>;
          }}
        </Load2>
      </Section>

      <Section title="Where the money sits, against where the trading is: Kalshi, the last 30 days"
        finding={grp("politics") && grp("crypto") ? <>Politics and world questions drew {fmt.pct(grp("politics")!.share_premium, 1)} of what was paid but hold {fmt.pct(grp("politics")!.share_open_interest, 1)} of the money left in open contracts. Crypto is the reverse: {fmt.pct(grp("crypto")!.share_premium, 1)} of what was paid, {fmt.pct(grp("crypto")!.share_open_interest, 1)} of the money held, and the dollars paid on it in a week came to {Math.round(n(grp("crypto")!.turnover_7d)!)} times the money held.</> : null}
        how="Dark bar: each group's share of dollars paid in the 30 days to the data's end (a different window from the monthly charts above). Grey bar: its share of the money held in contracts that have not settled. Kalshi only: Polymarket publishes no figure for money held.">
        <Load q={mvt} h={240} soon="Fills in once the score step has built it.">
          {(rows) => <HBars name="money-vs-trading" label="Share of dollars paid against share of open interest by category, Kalshi" fmtV={(x) => fmt.pct(x, x > 0 && x < 0.01 ? 1 : 0)} domain={[0, Math.max(...rows.flatMap((r) => [n(r.share_premium) ?? 0, n(r.share_open_interest) ?? 0]))]} labelW={190}
            rows={GROUP_ORDER.map((g) => rows.find((r) => r.category_group === g)).filter(Boolean).map((r: any) => ({ key: r.category_group, text: r.group_label, label: r.group_label, value: n(r.share_premium), value2: n(r.share_open_interest), color: "var(--ink)", color2: "var(--ink-3)",
              tip: <><b>{r.group_label}</b><div>{fmt.pct(r.share_premium, 1)} of dollars paid</div><div>{fmt.pct(r.share_open_interest, 1)} of open interest</div><div>Dollars paid in a week: {fmt.dec(r.turnover_7d, 1)} times the money held</div></> }))}
            legend={<Legend items={[{ label: "Share of dollars paid", color: "var(--ink)", kind: "box" }, { label: "Share of money held", color: "var(--ink-3)", kind: "box" }]} />} />}
        </Load>
      </Section>

      <Section title="Combo prices against the product of their legs' prices"
        finding={legsOf.length ? <>Combos traded above what their legs imply {fmt.pct(above)} of the time ({fmt.int(legsOf.length)} Kalshi combos). The median markup grew with the legs: {legRows.map((r, i) => <>{i ? (i === legRows.length - 1 ? " and " : ", ") : ""}{fmt.times(r.med)} for {r.label.replace(" legs", "")}</>)} legs.</> : null}
        how="A combo joins several outcomes (its legs) into one contract that pays only if all of them happen. Each dot is one combo, its price divided by the product of its legs' prices at the same minute; 1 is fair, and the piles at the two ends hold everything beyond. The dark tick is the median. Most of these trades were takers buying, who pay the ask, so part of the markup is the spread.">
        <Load q={par} h={260} soon="Fills in once the score step has built a sample of combos.">
          {() => <StripRows name="parlays" label="Combo price over the product of its legs, by number of legs" xDomain={[0.25, 16]} xTicks={[0.25, 0.5, 1, 2, 4, 8, 16]} xFmt={(x) => (x < 1 ? `${x}×` : `${x}×`)} refX={{ x: 1, label: "fair" }}
            rows={legRows.map((r) => ({ key: r.label, label: r.label, values: r.xs, median: r.med, note: `${fmt.pct(r.up)} above fair` }))} />}
        </Load>
      </Section>

      <Section title="The same contract, two prices: Kalshi minus Polymarket"
        finding={tpAll ? <>{fmt.pct(tpIn / tpAll)} of {fmt.int(tpAll)} matched prices{tpContracts ? <>, across {fmt.int(tpContracts)} contracts,</> : null} sat within {fee}¢ of each other, less than it costs to trade the gap away.</> : null}
        how="Contracts checked by hand as the same, priced at the same minute. The shaded band is the venues' combined fees and half their spreads. The end bars hold every gap of 20¢ or more.">
        <Load q={tp} h={220} soon="Fills in once the score step has built the matched contracts.">
          {(rows) => (
            <Columns name="two-prices" yTitle="Matched prices" label="Price gap between Kalshi and Polymarket on matched contracts" xFmt={(g) => `${g > 0 ? "+" : g < 0 ? "−" : ""}${Math.abs(g)}¢`} xTicks={[-20, -10, 0, 10, 20]} band={{ x0: -(fee ?? 0), x1: fee ?? 0, label: "Inside fees" }}
              cols={rows.map((r) => ({ x0: n(r.gap_lo)!, x1: n(r.gap_lo)! + 1, y: n(r.n_pairs)!, color: "var(--ink-2)", tip: <><b>{n(r.gap_lo)! <= -20 ? "Kalshi 20¢ or more lower" : n(r.gap_lo)! >= 19 ? "Kalshi 19¢ or more higher" : `Kalshi ${fmt.move(n(r.gap_lo)! / 100)} against Polymarket`}</b><div>{fmt.int(r.n_pairs)} matched prices</div></> }))} />
          )}
        </Load>
      </Section>

      <Section title="When two venues paid out differently on the same question"
        finding={settled ? <>Of {fmt.int(settled.n)} pairs checked as the same contract and settled on both venues, {settled.value === 0 ? "none" : fmt.int(settled.value)} paid out differently. Two near matches with different rules did: the Super Bowl LX halftime show.</> : null}
        how="Paid: what one Yes contract paid at settlement.">
        <Load q={sd} h={140} soon="Fills in once the score step has built the matched contracts." empty="No matched contracts paid out differently.">
          {(rows) => (
            <div class="tv-scroll"><table class="tbl">
              <thead><tr><th>Question</th><th class="num">Kalshi paid</th><th class="num">Polymarket paid</th><th>Why</th></tr></thead>
              <tbody>{rows.map((r) => <tr><td>{r.title}</td><td class="num">{fmt.axisCents(r.venue_a === "kalshi" ? r.settled_a : r.settled_b)}</td><td class="num">{fmt.axisCents(r.venue_a === "kalshi" ? r.settled_b : r.settled_a)}</td><td>{String(r.note ?? "").replace(/\s*\(ledger [^)]*\)/g, "")}</td></tr>)}</tbody>
            </table></div>
          )}
        </Load>
      </Section>
      <TableView caption="Show monthly volume by venue" rows={byV.rows} cols={[{ key: "venue", label: "Venue", fmt: venueName }, { key: "month", label: "Month", fmt: fmt.month }, { key: "notional_usd", label: "At $1 a contract", fmt: fmt.usd, num: true }, { key: "premium_usd", label: "Paid", fmt: fmt.usd, num: true }, { key: "premium_ex_wash_usd", label: "Paid, less wash", fmt: fmt.usd, num: true }]} />
      <VenueSources venues={["kalshi", "polymarket"]} />
    </>
  );
}
