// Strange trading: patterns, never accusations. No trader, wallet or account is named.
import { useQuery, fact } from "../api";
import { fmt, venueName, venueColor, toDate, n } from "../format";
import { Load, Load2, PageHead, Section, VenueSources, Legend, Stated } from "../ui";
import { LineChart, HBars, Columns } from "../charts";

// two markets on one venue: ink and a mid grey, each labelled at its end (no venue or up/down colour)
const DEPTH_COLOR = ["var(--hz-near)", "var(--hz-mid)"];
const DAY = 86400000;
const TOP_AFTER = 10;
const short = (t: string, max = 64) => (t.length > max ? t.slice(0, max - 1).replace(/\s+\S*$/, "") + "…" : t);
const median = (xs: number[]) => { const s = [...xs].sort((a, b) => a - b); const m = s.length >> 1; return s.length ? (s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2) : null; };
function corr(xs: number[], ys: number[]) {
  const k = xs.length; if (k < 3) return null;
  const mx = xs.reduce((a, b) => a + b, 0) / k, my = ys.reduce((a, b) => a + b, 0) / k;
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < k; i++) { sxy += (xs[i] - mx) * (ys[i] - my); sxx += (xs[i] - mx) ** 2; syy += (ys[i] - my) ** 2; }
  return sxy / Math.sqrt(sxx * syy);
}

export function StrangePage() {
  const aa = useQuery("after_answer");
  const ww = useQuery("wash_week");
  const wh = useQuery("whale_2024");
  const dp = useQuery("depth");
  const dates = useQuery("dates");
  const facts = useQuery("facts");
  const fx = (k: string) => fact(facts.rows, k);
  const nStat = fx("led_news_n_fomc_statements"), nCpi = fx("led_news_n_cpi_releases"), nKf = fx("led_news_n_kalshi_fomc"), nKc = fx("led_news_n_kalshi_cpi"), nPf = fx("led_news_n_polymarket_fomc"), nPc = fx("led_news_n_polymarket_cpi");
  const maxDetail = fx("led_news_max_move_detail");
  // "the 22.0-point move: kalshi, <title> (<series>) (<question>), cpi announcement at 2025-12-18 13:30 UTC"
  const maxText = (() => {
    const m = maxDetail ? /move:\s*(\w+),\s*([^()]+?)\s*\(.*?announcement at (\d{4}-\d{2}-\d{2})/.exec(maxDetail.note) : null;
    return m ? `on ${venueName(m[1])}'s “${m[2].replace(/\?$/, "")}” market, the day before the ${fmt.day(m[3])} release` : null;
  })();
  const after = fx("poly_share_after_answer"), nChk = fx("led_news_n_checked"), nOver = fx("led_news_n_over_30"), maxMv = fx("led_news_max_move_pts"), medMv = fx("led_news_median_move_pts");

  const yr = (y: number) => { const rs = ww.rows.filter((r) => toDate(r.week)?.getUTCFullYear() === y); const p = rs.reduce((s, r) => s + (n(r.premium) ?? 0), 0); return p ? rs.reduce((s, r) => s + (n(r.premium_wash) ?? 0), 0) / p : null; };
  const peak = [...ww.rows].sort((a, b) => (n(b.share_wash) ?? 0) - (n(a.share_wash) ?? 0))[0];
  const latestYear = Math.max(...ww.rows.map((r) => toDate(r.week)?.getUTCFullYear() ?? 0));
  const whaleDays = wh.rows.filter((r) => toDate(r.day)! <= new Date("2024-11-05T23:59:59Z"));
  const whaleDom: [Date, Date] | undefined = whaleDays.length ? [new Date(+toDate(whaleDays[0].day)! - DAY / 2), new Date(+toDate(whaleDays[whaleDays.length - 1].day)! + DAY / 2)] : undefined;
  const whaleTicks = whaleDays.map((r) => toDate(r.day)!).filter((d) => d.getUTCDay() === 1);
  const whaleNet = whaleDays.reduce((s, r) => s + (n(r.whale_net_buy) ?? 0), 0);
  const gapRows = wh.rows.filter((r) => n(r.gap) != null);
  const meanGap = gapRows.length ? gapRows.reduce((s, r) => s + n(r.gap)!, 0) / gapRows.length : null;
  const maxGap = gapRows.length ? Math.max(...gapRows.map((r) => n(r.gap)!)) : null;
  const rho = corr(gapRows.map((r) => n(r.gap)!), gapRows.map((r) => n(r.whale_net_buy) ?? 0));
  const topAfter = [...aa.rows].sort((a, b) => (n(b.premium_after) ?? 0) - (n(a.premium_after) ?? 0)).slice(0, TOP_AFTER);
  const minShare = aa.rows.length ? Math.min(...aa.rows.map((r) => n(r.share_after)!)) : null;
  // the two 2024 markets run from listing to the answer; the 2026 ones are shown in words
  const depthKeys = [...new Map(dp.rows.map((r) => [r.market_key, r])).values()].filter((k) => String(k.market_key).endsWith("_2024"));
  const early = (k: string) => median(dp.rows.filter((r) => r.market_key === k && Number(r.week) < 4).map((r) => n(r.impact_cents_per_100k)!).filter((x) => x != null));
  const late = (k: string) => { const rs = dp.rows.filter((r) => r.market_key === k); const mx = Math.max(...rs.map((r) => Number(r.week))); return median(rs.filter((r) => Number(r.week) > mx - 4).map((r) => n(r.impact_cents_per_100k)!).filter((x) => x != null)); };
  const tr = depthKeys.find((k) => k.market_key === "trump_2024");

  // the marks each explanation reads aloud
  const washMark = [...ww.rows].filter((r) => n(r.share_wash) != null).sort((a, b) => +toDate(b.week)! - +toDate(a.week)!)[0];
  const afterMark = topAfter[2] ?? topAfter[0];
  const whaleMark = [...gapRows].filter((r) => toDate(r.day)! <= new Date("2024-11-05T23:59:59Z")).sort((a, b) => (n(b.whale_net_buy) ?? 0) - (n(a.whale_net_buy) ?? 0))[0];
  const depthMark = (() => { const rs = dp.rows.filter((r) => r.market_key === "trump_2024" && (n(r.impact_cents_per_100k) ?? 0) > 0).sort((a, b) => Number(a.week) - Number(b.week)); const r = rs[Math.floor(rs.length / 2)]; return r ? { week: Number(r.week), v: n(r.impact_cents_per_100k)! } : null; })();
  return (
    <>
      <PageHead title="Strange trading" lede="A headline volume number hides some patterns in the trading. Some trades change nothing. Some come after the answer was public. Some buyers are large enough to move a price. These are patterns in the data, and no person, wallet or account is named." />

      <Section title="Share of Polymarket's dollars flagged as wash trading, week by week"
        finding={peak ? <>Round trips between linked wallets made up {fmt.perDollar(yr(2024))} paid on Polymarket in 2024. In the week of {fmt.day(peak.week)} they reached {Math.round(n(peak.share_wash)! * 100)} cents. In {latestYear} so far they are {fmt.perDollar(yr(latestYear))}.</> : null}
        read={washMark ? <>The shaded area is the share flagged each week. In the week of <b>{fmt.day(washMark.week)}</b>, the latest here, it was {fmt.perDollar(washMark.share_wash)}.</> : null}
        method="Wash trading is the same wallet, or wallets that trade with each other, buying and selling within a short window. It adds volume without anyone changing position. Only pairs are caught, so this is a floor. Polymarket only, because its trades carry wallet ids.">
        <Load2 a={ww} b={dates} h={260} soon="Fills in once the Polymarket builder has flagged wallets.">
          {(rows, ds) => <LineChart name="wash" label="Weekly share of Polymarket dollars flagged as wash trading" area endLabels={false} yFmt={(x) => fmt.pct(x)} yDomain={[0, 0.5]} tipX={(d) => `Week of ${fmt.day(d)}`}
            marks={ds.filter((d) => String(d.pages).includes("strange")).map((d) => ({ x: toDate(d.day)!, label: d.label }))}
            series={[{ key: "w", label: "Flagged share", color: "var(--ink-2)", points: rows.filter((r) => toDate(r.week)! >= new Date("2024-01-01T00:00:00Z")).map((r) => ({ x: toDate(r.week)!, y: n(r.share_wash) })) }]} />}
        </Load2>
      </Section>

      <Section title="Dollars paid after the price passed 99¢ for good"
        finding={after ? <>Of the dollars paid on Polymarket, {fmt.perDollar(after.value)} came after a market's price passed 99¢ and stayed there. That is the app's sign that the answer was known. In the {fmt.int(aa.rows.length)} markets of $100,000 or more where that share was highest, it was {Math.round(minShare! * 100)} cents of every dollar or more.</> : null}
        read={afterMark ? <>A longer bar means more money paid after the answer was known. <b>{short(String(afterMark.title).replace(/\?$/, ""), 60)}</b> drew {fmt.usd(afterMark.premium_after)} after its price passed 99¢ on {fmt.day(afterMark.answer_ts)}.</> : null}
        method={`The ${TOP_AFTER} of those markets with the most dollars paid after that point, with the month it came. Past 99¢, a buyer pays 99 cents or more for $1 on a question already decided. On-chain trades run to 4 Oct 2026.`}>
        <Load q={aa} h={400} soon="Fills in once the score step has built it.">
          {() => <HBars name="after-answer" label="Dollars paid after the price passed 99¢ for good" fmtV={fmt.usd} labelW={440} wrap
            rows={topAfter.map((r) => ({ key: r.market_id, text: `${r.title} (${fmt.month(r.answer_ts)})`, label: <>{r.title} <span class="muted">{fmt.month(r.answer_ts)}</span></>, value: n(r.premium_after), color: venueColor(r.venue),
              tip: <><b>{r.title}</b><div>{fmt.usd(r.premium_after)} of {fmt.usd(r.premium_total)} paid after the price passed 99¢ on {fmt.day(r.answer_ts)}</div><div>Traded for {fmt.int(r.days_after)} more days</div></> }))} />}
        </Load>
      </Section>

      <Section title="October 2024: two venues' price for a Trump win, and four wallets' buying"
        finding={whaleNet ? <>Four wallets put a net {fmt.usd(whaleNet)} on Trump from 1 Oct to 5 Nov 2024. Polymarket priced him {meanGap != null ? (meanGap * 100).toFixed(1) : "–"} cents above Kalshi on average, and up to {maxGap != null ? (maxGap * 100).toFixed(1) : "–"} cents. On days they bought more, the gap tended to be wider.</> : null}
        read={whaleMark ? <>The top chart is each venue's daily price for a Trump win. The bars under it are the four wallets' net buying that day. On <b>{fmt.day(whaleMark.day)}</b>, they bought {fmt.usd(whaleMark.whale_net_buy)} net, and Polymarket sat {(n(whaleMark.gap)! * 100).toFixed(1)} cents above Kalshi.</> : null}
        method={<>The link between the buying and the gap is loose. Its correlation is {rho != null ? rho.toFixed(2) : "–"} over {gapRows.length} days, where 1 would mean they moved in step. It does not show that the buying set the price.</>}>
        <Load q={wh} h={380} soon="Fills in once the Polymarket builder has built it.">
          {() => <>
            <LineChart name="whale-price" label="Polymarket and Kalshi price for a Trump win, October 2024" h={220} endLabels={false} yDomain={[0.45, 0.7]} yTicks={[0.45, 0.5, 0.55, 0.6, 0.65, 0.7]} xFmt={(d) => fmt.dayShort(d)} xDomain={whaleDom} xTicks={whaleTicks}
              series={[{ key: "p", label: "Polymarket", color: venueColor("polymarket"), points: whaleDays.map((r) => ({ x: toDate(r.day)!, y: n(r.poly_price) })) },
                { key: "k", label: "Kalshi", color: venueColor("kalshi"), points: whaleDays.map((r) => ({ x: toDate(r.day)!, y: n(r.kalshi_price) })) }]} />
            <Columns name="whale-buys" label="Net buying by the four most active wallets, by day" h={130} xFmt={(t) => fmt.dayShort(new Date(t))} yFmt={fmt.usd} xDomain={whaleDom} xTicks={whaleTicks.map((d) => +d)}
              cols={whaleDays.map((r) => { const t = +toDate(r.day)!; return { x0: t - 43200000, x1: t + 43200000, y: n(r.whale_net_buy)!, color: n(r.whale_net_buy)! >= 0 ? "var(--yes)" : "var(--no)", tip: <><b>{fmt.day(r.day)}</b><div>Net {n(r.whale_net_buy)! >= 0 ? "buying" : "selling"} {fmt.usd(Math.abs(n(r.whale_net_buy)!))}</div><div>Polymarket {r.gap != null ? fmt.move(r.gap) : "–"} against Kalshi</div></> }; })} />
            <Legend items={[{ label: "Polymarket", color: venueColor("polymarket") }, { label: "Kalshi", color: venueColor("kalshi") }, { label: "Net buying", color: "var(--yes)", kind: "box" }, { label: "Net selling", color: "var(--no)", kind: "box" }]} />
          </>}
        </Load>
      </Section>

      <Section layout="side" title="Prices that moved before scheduled news"
        finding={nChk && nOver && maxMv ? <>In the 24 hours before {nStat && nCpi ? <>{fmt.int(nStat.value)} Fed statements and {fmt.int(nCpi.value)} CPI releases</> : "scheduled Fed statements and CPI releases"}, {nOver.value === 0 ? "no price" : `${fmt.int(nOver.value)} prices`} moved more than 30 cents toward the result. The largest move, {fmt.int(maxMv.value)} cents, was {maxText ?? "on one release"}.{medMv ? <> Half the moves were {fmt.int(medMv.value)} cent{medMv.value === 1 ? "" : "s"} or less.</> : null}</> : null}
        method={<>Each check is one venue's market on one release, priced 24 hours before and just before.{nKf && nKc && nPf && nPc ? <> Kalshi had {fmt.int(nKf.value)} on Fed statements and {fmt.int(nKc.value)} on CPI, and Polymarket {fmt.int(nPf.value)} and {fmt.int(nPc.value)}.</> : null} A move over 30 cents is big enough to suggest someone knew early. Unscheduled news, such as an arrest or a prize, needs an announcement time this data does not have, so it is left out.</>}>
        <Load q={facts} h={120} soon="Fills in once the score step has written its facts table." empty="The facts table has no rows.">
          {() => nChk && nOver && maxMv ? (
            <Stated figures={[{ v: fmt.int(nChk.value), l: "Market checks before a release" }, { v: fmt.int(nOver.value), l: "Moved over 30¢ first" }, { v: `${fmt.int(maxMv.value)}¢`, l: "Largest move" }]}>
              {null}
            </Stated>
          ) : <p class="empty">The facts table lacks the prices-before-the-news numbers.</p>}
        </Load>
      </Section>

      <Section title="How far $100,000 of buying moved the price, by week since the market opened"
        finding={tr && early("trump_2024") != null ? <>In the 2024 Trump market, $100,000 of net buying moved the price {early("trump_2024")!.toFixed(1)} cents in its first four weeks and {late("trump_2024")!.toFixed(2)} in its last four. Early weeks are thin, so those first numbers are rough.</> : null}
        read={depthMark ? <>Each gridline is ten times the one below. In week <b>{depthMark.week}</b> of the Trump market, $100,000 of buying moved the price {depthMark.v.toFixed(2)} cents.</> : null}
        method={<>Each point is the middle hour's price change per $100,000 of net buying in that week. A gap is a week with too little buying to measure. Polymarket only. The 2026 markets had too few trades in their first weeks to measure. In their latest four weeks, $100,000 moved {["house_2026", "senate_2026", "texas_senate_2026"].filter((k) => late(k) != null).map((k, i, all) => <>{i ? (i === all.length - 1 ? " and " : ", ") : ""}{String(dp.rows.find((r) => r.market_key === k)?.market_label ?? k).replace(/, 2026$/, "")} {late(k)!.toFixed(2)} cents</>)}.</>}>
        <Load q={dp} h={280} soon="Fills in once the score step has built it.">
          {(rows) => {
            const series = depthKeys.map((k, i) => {
              const rs = rows.filter((r) => r.market_key === k.market_key);
              const by = new Map(rs.map((r) => [Number(r.week), n(r.impact_cents_per_100k)]));
              const last = Math.max(...rs.map((r) => Number(r.week)));
              const pts = Array.from({ length: last + 1 }, (_, w) => ({ x: w, y: (by.get(w) ?? 0) > 0 ? by.get(w)! : null }));
              return { key: k.market_key, label: String(k.market_label).replace(/ wins, 2024$/, ", 2024"), color: DEPTH_COLOR[i % 2], points: pts };
            });
            return <><LineChart name="depth" label="Price change per $100,000 of net buying by week since listing" series={series} yLog yDomain={[0.01, 100]} yFmt={(y) => `${y >= 1 ? Math.round(y) : y}¢`} xFmt={(w) => `wk ${w}`} tipX={(w) => `Week ${w} since listing`} tipY={(y) => `${y.toFixed(2)}¢`} />
              <Legend items={series.map((s) => ({ label: s.label, color: s.color }))} /></>;
          }}
        </Load>
      </Section>
      <VenueSources venues={["polymarket", "kalshi"]} />
    </>
  );
}
