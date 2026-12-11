// How far to trust a price: a lookup first, then the evidence, strongest first. URL: #/trust?cat=&hz=&p=&vh=
import { useQuery, fact, type Row } from "../api";
import { setParams } from "../route";
import { fmt, venueName, venueColor, catName, CATEGORY, HORIZON, HORIZON_SHORT, n } from "../format";
import { Load, PageHead, Section, Seg, Pick, VenueSources, Legend } from "../ui";
import { Reliability, HBars, DotPlot } from "../charts";
import { RecordStrip, RecordWords, StripKey, MIN_REC } from "../record";

const CATS = Object.keys(CATEGORY);
const HZ_LOOK: [string, string][] = [["h730", "2 years"], ["h365", "1 year"], ["h180", "180 days"], ["h90", "90 days"], ["h30", "30 days"], ["h7", "7 days"], ["h1", "1 day"]];
// distance from the answer is ordered: a neutral ramp, light far out to dark near (indigo belongs to Kalshi), the far curve dashed
const CAL_HZ = ["h180", "h30", "h1"];
const METHOD: Record<string, string> = { last: "Last trade, never used here", h1: "1 day before the answer", h7: "7 days before", h30: "30 days before", open_plus_7: "A week after opening" };
const HZ_COLOR: Record<string, string> = { h180: "var(--hz-far)", h30: "var(--hz-mid)", h1: "var(--hz-near)" };
const HZ_DASH: Record<string, string | undefined> = { h180: "5 4", h30: undefined, h1: undefined };
const DOLLAR_VENUES = ["kalshi", "polymarket"];
const band = (lo: number) => { const c = Math.round(lo * 100); return c >= 90 ? "90¢ or more" : `${c} to ${c + 10}¢`; };
const kindOf = (cat: string) => (cat === "all" ? "markets" : `${catName(cat).toLowerCase().replace(/^us /, "US ")} markets`);
const relPts = (rows: Row[]) => rows.filter((r) => n(r.bin_lo)! >= 0).map((r) => ({ x: n(r.mean_price)!, y: n(r.yes_rate)!, lo: n(r.lo), hi: n(r.hi), n: n(r.n)!, bin: n(r.bin_lo)! }));

function Lookup({ params }: { params: Record<string, string> }) {
  const cat = params.cat ?? "all";
  const grid = useQuery("track_grid", { CAT: cat });
  const hz = params.hz ?? "h30";
  const p = Math.max(1, Math.min(99, Number(params.p ?? 70)));
  return (
    <section class="lookup" aria-labelledby="lookup-h">
      <h2 id="lookup-h">Look up a price</h2>
      <p class="how">Pick a kind of question, how long before its answer, and a price. The answer is how often past markets like that came true.</p>
      <div class="controls">
        <Pick id="lk-cat" label="Kind of question" value={cat} onChange={(v) => setParams({ cat: v === "all" ? null : v }, true)} options={CATS.map((c) => [c, catName(c)] as [string, string])} />
        <Seg label="Time before the answer" value={hz} onChange={(v) => setParams({ hz: v === "h30" ? null : v }, true)} options={HZ_LOOK} />
        <label class="pick slider"><span>Price <b class="num">{p}¢</b></span>
          <input type="range" min={1} max={99} value={p} aria-label="Price in cents" onInput={(e) => setParams({ p: String((e.target as HTMLInputElement).value) }, true)} /></label>
      </div>
      <Load q={grid} h={120} soon="The lookup works once the score step has built the scored markets.">
        {(rows) => {
          const bin = Math.min(0.9, Math.floor(p / 10) / 10);
          const cell = rows.find((x) => x.horizon === hz && Math.abs(n(x.bin_lo)! - bin) < 1e-6);
          // a record needs MIN_REC markets, as on the board; a smaller cell is named but not read as a record
          const r = cell && n(cell.n)! >= MIN_REC ? cell : undefined;
          const rec = { price: p / 100, rec_horizon: r ? hz : null, rec_bin_lo: bin, rec_n: n(r?.n), rec_yes_rate: n(r?.yes_rate), rec_lo: n(r?.lo), rec_hi: n(r?.hi), rec_base_rate: n(r?.base_rate), days: n(hz.slice(1)), category: cat };
          const gap = r ? n(r.yes_rate)! - n(r.mean_price)! : 0;
          return (
            <div class="answer">
              <p class="big-answer">{r ? <><b>{fmt.pct(r.yes_rate)}</b> came true</> : cell ? <>Too little history</> : <>No scored markets here</>}</p>
              <div class="sig-strip"><RecordStrip rec={rec} h={36} /></div>
              <StripKey />
              <p>{r ? <RecordWords rec={rec} /> : cell ? <>Fewer than {MIN_REC} past {kindOf(cat)} were scored {HORIZON[hz]} at {band(bin)}, too few to say.</> : <>No {kindOf(cat)} were scored {HORIZON[hz]} at {band(bin)}.</>}</p>
              {r ? <p class="muted">{Math.abs(gap) < 0.03 ? <>On this record a {p}¢ price has been about right.</> : gap > 0 ? <>On this record, prices in this band ran low: markets came true more often than priced.</> : <>On this record, prices in this band ran high: markets came true less often than priced.</>} For comparison, {fmt.pct(r.base_rate)} of all {kindOf(cat)} at that distance came true, whatever their price.</p> : null}
            </div>
          );
        }}
      </Load>
    </section>
  );
}

function horizonFinding(rows: Row[], cat: string) {
  const far = rows.filter((r) => r.horizon === "h180" && n(r.n)! >= 100 && n(r.bin_lo)! >= 0);
  if (!far.length) return null;
  const worst = [...far].sort((a, b) => Math.abs(n(b.yes_rate)! - n(b.mean_price)!) - Math.abs(n(a.yes_rate)! - n(a.mean_price)!))[0];
  const near = rows.find((r) => r.horizon === "h1" && n(r.bin_lo) === n(worst.bin_lo));
  const mid = far.filter((r) => n(r.bin_lo)! >= 0.1 && n(r.bin_lo)! <= 0.8);
  const high = mid.filter((r) => n(r.yes_rate)! < n(r.mean_price)!).length, low = mid.filter((r) => n(r.yes_rate)! > n(r.mean_price)!).length;
  const lead = mid.length >= 3 && high >= mid.length * 0.7 ? "Far from the answer, prices ran high. " : mid.length >= 3 && low >= mid.length * 0.7 ? "Far from the answer, prices ran low. " : "";
  return <>{lead}180 days out, {kindOf(cat)} priced {band(n(worst.bin_lo)!)} came true {fmt.pct(worst.yes_rate)} of the time ({fmt.int(worst.n)} markets){near ? <>; a day out, the same band came true {fmt.pct(near.yes_rate)}</> : null}.</>;
}

function venueFinding(rows: Row[], vh: string) {
  const ord = ["kalshi", "polymarket", "manifold"];
  const b = rows.filter((r) => Math.abs(n(r.bin_lo)! - 0.1) < 1e-6).sort((a, b) => ord.indexOf(a.venue) - ord.indexOf(b.venue));
  if (!b.length) return null;
  return <>{HORIZON_SHORT[vh]} out, markets priced 10 to 20¢ came true {b.map((r, i) => <>{i ? (i === b.length - 1 ? " and " : ", ") : ""}{fmt.pct(r.yes_rate, 1)} on {venueName(r.venue)} ({fmt.int(r.n)})</>)}.</>;
}

export function TrustPage({ params }: { params: Record<string, string> }) {
  const cat = params.cat ?? "all";
  const vh = params.vh ?? "h30";
  const byH = useQuery("calibration_by_horizon", { CAT: cat });
  const byV = useQuery("calibration_by_venue", { HZ: vh });
  const grid = useQuery("skill_grid");
  const moneyV = useQuery("money");
  const moneyA = useQuery("money_all");
  // the pooled rows (venue all) come from their own query; the chart and the finding read both as one list
  const money = { status: moneyA.status === "ok" ? moneyV.status : moneyA.status, error: moneyA.error ?? moneyV.error, rows: [...moneyA.rows, ...moneyV.rows] };
  const ls = useQuery("longshot");
  const sc = useQuery("scoring");
  const mid = useQuery("mid_margin");
  const facts = useQuery("facts");
  const listedClose = fact(facts.rows, "listed_close_h7_markets");

  const lsRow = (v: string, lo: number) => ls.rows.find((r) => r.venue === v && Math.abs(n(r.bucket_lo)! - lo) < 1e-6);
  const k0 = lsRow("kalshi", 0), p0 = lsRow("polymarket", 0);
  const mAll = mid.rows.filter((r) => r.venue === "all");
  const mBand = (b: string) => mAll.find((r) => r.band === b);
  const moneyAll = money.rows.filter((r) => r.venue === "all").sort((a, b) => a.band_order - b.band_order);
  const sv = (c: string, v: string) => { const r = grid.rows.find((x) => x.category === c && x.venue === v); return r && n(r.n_markets)! >= 100 ? n(r.skill) : null; };
  const avg = (c: string) => { const xs = DOLLAR_VENUES.map((v) => sv(c, v)).filter((x): x is number => x != null); return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null; };
  const cats = CATS.filter((c) => c !== "all" && avg(c) != null).sort((a, b) => avg(b)! - avg(a)!);
  const sv2 = (v: string, k: string) => sc.rows.find((r) => r.method_key === k && r.venue === v);

  return (
    <>
      <PageHead title="How far to trust a price"
        lede={<>A price of 70¢ is not a 70% chance until a record says so. This page looks up how often settled markets priced like that came true, at fixed distances before their answer, then shows where prices run high or low and which kinds of question the markets forecast best.</>} />
      <Lookup params={params} />

      <Section title="How often prices came true, 180, 30 and 1 day before the answer" finding={byH.status === "ok" ? horizonFinding(byH.rows, cat) : null}
        how="All three venues pooled. On the diagonal, a price was right; below it, markets came true less often than priced. Hollow dots rest on fewer than 20 markets.">
        <div class="controls"><Pick id="cal-cat" label="Kind of question" value={cat} onChange={(v) => setParams({ cat: v === "all" ? null : v })} options={CATS.map((c) => [c, catName(c)] as [string, string])} /></div>
        <Load q={byH} h={420} soon="Calibration fills in once the score step has built it.">
          {(rows) => {
            const curves = CAL_HZ.map((h) => ({ key: h, label: `${HORIZON_SHORT[h]} before`, color: HZ_COLOR[h], dash: HZ_DASH[h], points: relPts(rows.filter((r) => r.horizon === h)) })).filter((c) => c.points.length);
            return <>
              <Reliability name="cal-horizon" label="How often prices came true at 180, 30 and 1 day before the answer" curves={curves} />
              <Legend items={curves.map((c) => ({ label: c.label, color: c.color }))} />
            </>;
          }}
        </Load>
      </Section>

      <Section title="What a dollar spent on Yes returned, by the price paid"
        finding={k0 && p0 ? <>Bought a week before the answer at under 5¢, Yes contracts lost {Math.round(-n(k0.return_before)! * 100)} cents of every dollar on Kalshi ({fmt.int(k0.n)} markets) and {Math.round(-n(p0.return_before)! * 100)} on Polymarket ({fmt.int(p0.n)}) before fees; after fees, {Math.round(-n(k0.return_after)! * 100)} and {Math.round(-n(p0.return_after)! * 100)}.</> : null}
        how="Buying Yes 7 days before the answer and holding to the end, per dollar paid, before fees. Bars left of the line lost money; the sentence above gives the returns after fees.">
        <Load q={ls} h={340} soon="Fills in once the score step has built it.">
          {(rows) => {
            const buckets = [...new Map(rows.map((r) => [n(r.bucket_lo), r])).values()].sort((a, b) => n(a.bucket_lo)! - n(b.bucket_lo)!);
            const at = (v: string, lo: unknown) => rows.find((r) => r.venue === v && n(r.bucket_lo) === n(lo));
            return <HBars name="longshot" label="Return per dollar on Yes by price paid, Kalshi and Polymarket, before fees" fmtV={(x) => fmt.signedPct(x)} labelW={90} domain={[-0.8, 0.1]} even
              rows={buckets.map((b) => { const lab = `${Math.round(b.bucket_lo * 100)} to ${Math.round(b.bucket_hi * 100)}¢`; const k = at("kalshi", b.bucket_lo), pm = at("polymarket", b.bucket_lo); return { key: String(b.bucket_lo), text: lab, label: lab,
                value: n(k?.return_before), value2: n(pm?.return_before), color: venueColor("kalshi"), color2: venueColor("polymarket"),
                tip: <><b>Bought at {lab}</b><div>Kalshi: {fmt.signedPct(k?.return_before)} before fees, {fmt.signedPct(k?.return_after)} after ({fmt.int(k?.n)} markets)</div><div>Polymarket: {fmt.signedPct(pm?.return_before)} before fees, {fmt.signedPct(pm?.return_after)} after ({fmt.int(pm?.n)})</div></> }; })}
              legend={<Legend items={[{ label: "Kalshi", color: venueColor("kalshi"), kind: "box" }, { label: "Polymarket", color: venueColor("polymarket"), kind: "box" }]} />} />;
          }}
        </Load>
      </Section>

      <Section title={`Each venue's record at the same distance: ${HORIZON[vh]}`} finding={byV.status === "ok" ? venueFinding(byV.rows, vh) : null}
        how="All kinds of question pooled. Manifold is play money and lists different questions from the two dollar venues, so its curve is shown for comparison and it is left out of the scores below.">
        <div class="controls"><Seg label="Time before the answer" value={vh} onChange={(v) => setParams({ vh: v === "h30" ? null : v })} options={[["h30", "30 days"], ["h7", "7 days"], ["h1", "1 day"]]} /></div>
        <Load q={byV} h={420} soon="Venue calibration fills in once the score step has built it.">
          {(rows) => {
            const vs = ["kalshi", "polymarket", "manifold"].filter((v) => rows.some((r) => r.venue === v));
            const curves = vs.map((v) => ({ key: v, label: v === "manifold" ? "Manifold (play money)" : venueName(v), color: venueColor(v), dash: v === "manifold" ? "4 3" : undefined, points: relPts(rows.filter((r) => r.venue === v)) }));
            return <>
              <Reliability name="cal-venue" label={`How often prices came true by venue, ${HORIZON[vh]}`} curves={curves} />
              <Legend items={curves.map((c) => ({ label: c.label, color: c.color }))} />
            </>;
          }}
        </Load>
      </Section>

      <Section title="Which kinds of question the markets forecast best, 7 days before the answer"
        finding={cats.length > 1 ? <>On Kalshi and Polymarket, {catName(cats[0]).toLowerCase()} questions scored best (skill {fmt.dec(avg(cats[0]))} on average) and {catName(cats[cats.length - 1]).toLowerCase()} worst ({fmt.dec(avg(cats[cats.length - 1]))}).</> : null}
        how="Skill, the one score on this page: how much better the prices did than always guessing the share that came true. 0 is no better, 1 is perfect. A dot needs at least 100 markets.">
        <Load q={grid} h={460} soon="Skill by kind of question fills in once the score step has built it.">
          {(g) => {
            return <DotPlot name="skill-cat" label="Skill against the base rate by kind of question, Kalshi and Polymarket, 7 days before the answer" xFmt={(v) => v.toFixed(1)} xDomain={[0.3, 0.9]} xTitle="Skill"
              series={DOLLAR_VENUES.map((v) => ({ key: v, label: venueName(v), color: venueColor(v) }))}
              rows={cats.map((c) => ({ key: c, label: catName(c), vals: Object.fromEntries(DOLLAR_VENUES.map((v) => { const r = g.find((x) => x.category === c && x.venue === v); return [v, { v: r && n(r.n_markets)! >= 100 ? n(r.skill) : null, n: n(r?.n_markets) ?? undefined }]; })) }))} />;
          }}
        </Load>
      </Section>

      <Section title="Forecast skill by money paid before the price was taken"
        finding={moneyAll.length >= 5 ? <>Skill rose from {fmt.dec(moneyAll[0].skill)} in markets with under $1,000 paid to {fmt.dec(moneyAll[3].skill)} in those with $100,000 to $1 million, then stopped rising ({fmt.dec(moneyAll[4].skill)} over $1 million).</> : null}
        how="Markets 7 days before the answer, grouped by dollars paid up to then; Kalshi and Polymarket only. Under $1,000 is below the app's floor, shown apart as thin.">
        <Load q={money} h={260} soon="Fills in once the score step has built it.">
          {(rows) => {
            const bands = [...new Map(rows.map((r) => [r.band, r])).values()].sort((a, b) => a.band_order - b.band_order);
            const vs = ["all", "kalshi", "polymarket"].filter((v) => rows.some((r) => r.venue === v));
            return <DotPlot name="money" label="Forecast skill by money paid before the price, 7 days before the answer" xFmt={(v) => v.toFixed(1)} xDomain={[0.3, 0.9]} xTitle="Skill"
              series={vs.map((v) => ({ key: v, label: v === "all" ? "Both venues" : venueName(v), color: v === "all" ? "var(--ink)" : venueColor(v) }))}
              rows={bands.map((b) => ({ key: b.band, label: String(b.band_label), vals: Object.fromEntries(vs.map((v) => { const r = rows.find((x) => x.band === b.band && x.venue === v); return [v, { v: n(r?.skill), n: n(r?.n) ?? undefined }]; })) }))} />;
          }}
        </Load>
      </Section>

      <Section title="The 2026 midterms: how often the favourite won, by the final margin"
        finding={mBand("all") && mBand("0_5") ? <>The favourite (the candidate priced highest at 9 a.m. on election day, on whichever of Kalshi and Polymarket had more money in the race) won {fmt.int(mBand("all")!.fav_wins)} of {fmt.int(mBand("all")!.races)} races ({fmt.pct(mBand("all")!.win_rate)}), but only {fmt.int(mBand("0_5")!.fav_wins)} of {fmt.int(mBand("0_5")!.races)} ({fmt.pct(mBand("0_5")!.win_rate)}) of those decided by under 5 points.</> : null}
        how={<>Most races were not close, which is why the overall share says little. The races were decided on one night and share one national swing, so the favourites who lost are closer to one shared miss than {mBand("all") ? fmt.int(n(mBand("all")!.races)! - n(mBand("all")!.fav_wins)!) : "many"} separate ones. Margins are the latest counts, not certified; races with no final margin yet count only in the total. Race by race, see <a href="../midterms2026/index.html">the 2026 midterms app</a>.</>}>
        <Load q={mid} h={200} soon="Fills in once the score step has built it.">
          {(rows) => (
            <HBars name="mid-margin" label="How often the market favourite won, by final margin" fmtV={(v) => fmt.pct(v, v > 0.99 && v < 1 ? 1 : 0)} domain={[0, 1]} labelW={210}
              rows={rows.filter((r) => r.venue === "all" && r.band !== "all").sort((a, b) => a.band_order - b.band_order).map((r) => ({ key: r.band, text: `${String(r.band_label).replace(/^Won by o/, "O").replace(/^Won by /, "")}: ${fmt.int(r.fav_wins)} of ${fmt.int(r.races)}`,
                label: <>{String(r.band_label).replace(/^Won by o/, "O").replace(/^Won by /, "")} <span class="muted">{fmt.int(r.fav_wins)} of {fmt.int(r.races)}</span></>, value: n(r.win_rate), color: "var(--rec)",
                tip: <><b>{r.band_label}</b><div>Favourite won {fmt.int(r.fav_wins)} of {fmt.int(r.races)} races: {fmt.pct(r.win_rate, 1)}</div></> }))} />
          )}
        </Load>
      </Section>

      <Section title="When the price is taken changes the score"
        finding={sv2("kalshi", "last") && sv2("kalshi", "h7") && sv2("polymarket", "last") && sv2("polymarket", "h7") ? <>Scored at the last trade, Kalshi's markets look {Math.round(n(sv2("kalshi", "h7")!.brier)! / n(sv2("kalshi", "last")!.brier)!)} times more accurate than a week before, and Polymarket's {Math.round(n(sv2("polymarket", "h7")!.brier)! / n(sv2("polymarket", "last")!.brier)!)} times, on the same markets. By then the answer is usually known, which is why this app never scores the last trade.</> : null}
        how="This chart needs a score for one fixed set of markets, which skill cannot give, so it shows the average error itself (the Brier score: the squared gap between price and result; 0 is perfect, lower is better).">
        <Load q={sc} h={260} soon="Fills in once the score step has built it.">
          {(rows) => {
            const ms = ["last", "h1", "h7", "h30", "open_plus_7"].map((k) => rows.find((r) => r.method_key === k)).filter(Boolean) as Row[];
            const vs = DOLLAR_VENUES.filter((v) => rows.some((r) => r.venue === v));
            return <DotPlot name="scoring" label="Average error by when the price was taken, on one common set of markets" xFmt={(v) => v.toFixed(2)} xDomain={[0, 0.2]} xTitle="Average error (lower is better)"
              series={vs.map((v) => ({ key: v, label: venueName(v), color: venueColor(v) }))}
              rows={ms.map((m) => ({ key: m.method_key, label: METHOD[m.method_key] ?? String(m.method_label), vals: Object.fromEntries(vs.map((v) => { const r = rows.find((x) => x.method_key === m.method_key && x.venue === v); return [v, { v: n(r?.brier), n: n(r?.n) ?? undefined }]; })) }))} />;
          }}
        </Load>
      </Section>
      <VenueSources venues={["kalshi", "polymarket", "manifold"]} extra={[{ name: "2026 midterm results (midterms2026 package)" }]} />
    </>
  );
}
