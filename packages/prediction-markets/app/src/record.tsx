// The app's signature: a price beside its track record. One 0 to 100 cent track: a Yes-coloured tick where the
// market is priced now, and a neutral dot with its 95% range where markets priced like it have come true. The
// sentence beside it says the same in words, with n, so the strip is never the only way to read it.
import type { Row } from "./api";
import { fmt, catName, HORIZON_SHORT, HORIZON_DAYS, n } from "./format";

export type Rec = { price: number | null; rec_horizon?: string | null; rec_bin_lo?: number | null; rec_n?: number | null; rec_yes_rate?: number | null;
  rec_lo?: number | null; rec_hi?: number | null; rec_base_rate?: number | null; days?: number | null; category?: string; verdict?: string | null };

/** days counts to the anchor: when the answer is due, where that is known in advance, else the listed close */
export const recOf = (r: Row): Rec => ({
  price: n(r.price_now), rec_horizon: r.rec_horizon, rec_bin_lo: n(r.rec_bin_lo), rec_n: n(r.rec_n), rec_yes_rate: n(r.rec_yes_rate),
  rec_lo: n(r.rec_lo), rec_hi: n(r.rec_hi), rec_base_rate: n(r.rec_base_rate), days: n(r.days_to_anchor), category: r.category,
  verdict: r.rec_verdict ?? null,
});

/** The verdict beside a record, from the table's rec_verdict (the price inside, below or above the record's 95% range);
 * where a row has no verdict column the app applies the same test itself. */
export function verdictOf(rec: Rec): string | null {
  const words: Record<string, string> = { about_right: "priced about right", came_true_more: "came true more often than priced", came_true_less: "came true less often than priced" };
  if (rec.verdict) return words[String(rec.verdict)] ?? String(rec.verdict).replace(/_/g, " ");
  if (rec.rec_yes_rate == null || rec.price == null || rec.rec_lo == null || rec.rec_hi == null) return null;
  if (rec.price < rec.rec_lo) return "came true more often than priced";
  if (rec.price > rec.rec_hi) return "came true less often than priced";
  return "priced about right";
}

/** When the record's distance is not this market's own, say so: "the nearest distance we keep to this one's 49 days". */
export function distanceNote(rec: Rec): string | null {
  const hz = rec.rec_horizon ?? nearestHorizon(rec.days);
  if (!hz || rec.days == null || rec.days < 0) return null;
  const d = HORIZON_DAYS[hz];
  if (!d) return null;
  const r = Math.max(rec.days, 0.5) / d;
  if (r > 0.75 && r < 1.34) return null;
  return `the nearest distance we keep to this one's ${fmt.span(rec.days)}`;
}

const FAR = Math.max(...Object.values(HORIZON_DAYS));
export const FEW = 30;
/** a record needs this many markets, as the board's builder requires (MIN_REC_N in pipeline/score/trust/board.py) */
export const MIN_REC = 20;
const binWords = (lo: number | null | undefined) => {
  if (lo == null) return "at this price";
  const c = Math.round(lo * 100);
  return c >= 90 ? "90¢ or more" : `${c} to ${c + 10}¢`;
};

/** the scored distance nearest a number of days, on a log scale, as the record would pick it */
export function nearestHorizon(days: number | null | undefined): string | null {
  if (days == null || days < 0 || days > FAR * 1.5) return null;
  let best: string | null = null, bd = Infinity;
  for (const [h, d] of Object.entries(HORIZON_DAYS)) { const r = Math.abs(Math.log(Math.max(days, 0.5) / d)); if (r < bd) { best = h; bd = r; } }
  return best;
}
const kindOf = (cat?: string) => (cat === "all" || !cat ? "markets" : `${catName(cat).toLowerCase().replace(/^us /, "US ")} markets`);
const outWords = (days: number | null | undefined) => { const h = nearestHorizon(days); return h ? `about ${HORIZON_SHORT[h]} out` : "at this distance"; };

/** why a price has no record, in plain words: the reason the table left it null, not a guess */
export function noRecordWhy(rec: Rec): string {
  if (rec.price == null) return "No price now, so there is no record to set beside it.";
  if (rec.days != null && rec.days < 0) return "No record yet. The answer was due already and the market has not settled.";
  if (rec.days != null && rec.days > FAR * 1.5) return `No record this far out. The answer is due in ${fmt.span(rec.days)}, and records reach two years.`;
  return `No record. Fewer than 20 past ${kindOf(rec.category)} were priced like this ${outWords(rec.days)}, too few to say.`;
}

/** the same reason, split for the board: a short head and one line under it */
export function noRecordShort(rec: Rec): [string, string] {
  if (rec.price == null) return ["No price now", "Nothing to set a record beside."];
  if (rec.days != null && rec.days < 0) return ["No record", "The answer was due already, not settled yet."];
  if (rec.days != null && rec.days > FAR * 1.5) return ["No record this far out", `Due in ${fmt.span(rec.days)}. Records reach two years.`];
  const h = nearestHorizon(rec.days);
  const at = h ? `at ${HORIZON_SHORT[h]}` : "at this distance";
  const dn = distanceNote(rec);
  return ["Too little history", `Fewer than 20 past ${kindOf(rec.category)} were priced like this ${at}${dn ? `, ${dn}` : ""}.`];
}

/** the strip alone; width follows the box (positions in percent, so dots stay round at any width) */
export function RecordStrip({ rec, h = 30, ends = true }: { rec: Rec; h?: number; ends?: boolean }) {
  const x = (v: number) => `${(4 + v * 92).toFixed(2)}%`;
  h = ends ? h + 10 : h;
  const has = rec.rec_yes_rate != null;
  const mid = ends ? (h - 10) / 2 : h / 2;
  const aria = has
    ? `Priced ${fmt.cents(rec.price)}. Of ${fmt.int(rec.rec_n)} markets priced like it, ${fmt.outOf(rec.rec_yes_rate)} came true`
    : `Priced ${fmt.cents(rec.price)}. ${noRecordWhy(rec)}`;
  return (
    <svg class="rstrip" height={h} role="img" aria-label={aria}>
      <line x1={x(0)} x2={x(1)} y1={mid} y2={mid} class="track" />
      {ends ? <><text x={x(0)} y={mid + 15} text-anchor="middle" class="end">0</text><text x={x(1)} y={mid + 15} text-anchor="middle" class="end">100¢</text></> : null}
      {[0, 0.5, 1].map((t) => <line x1={x(t)} x2={x(t)} y1={mid - 3} y2={mid + 3} class="track" />)}
      {has && rec.rec_lo != null && rec.rec_hi != null ? <line x1={x(rec.rec_lo)} x2={x(rec.rec_hi)} y1={mid} y2={mid} class="rec-range" /> : null}
      {has ? <circle cx={x(rec.rec_yes_rate!)} cy={mid} r={5} class={"rec-dot" + ((rec.rec_n ?? 0) < FEW ? " few" : "")} /> : null}
      {rec.price != null ? <line x1={x(rec.price)} x2={x(rec.price)} y1={mid - 9} y2={mid + 9} class="price-tick" /> : null}
    </svg>
  );
}

/** The sentence. Short (the board): "15 in 100 came true / of 88 world markets priced 30 to 40¢, 180 days out".
 * Long (the question and the lookup): short sentences with n, the likely range, the verdict and, when few, a warning. */

export function RecordWords({ rec, short }: { rec: Rec; short?: boolean }) {
  if (rec.rec_yes_rate == null && short) { const [a, b] = noRecordShort(rec); return <span class="rwords none"><span class="rw-main">{a}</span><span class="rw-sub">{b}</span></span>; }
  if (rec.rec_yes_rate == null) return <span class="rwords none">{noRecordWhy(rec)}</span>;
  const kind = kindOf(rec.category);
  const hz = HORIZON_SHORT[rec.rec_horizon!] ?? rec.rec_horizon;
  const few = (rec.rec_n ?? 0) < FEW;
  if (short) {
    return (
      <span class="rwords">
        <span class="rw-main"><b class="num">{fmt.outOf(rec.rec_yes_rate)}</b> came true{verdictOf(rec) ? <span class={"verdict v-" + verdictKey(verdictOf(rec)!)}>{verdictOf(rec)}</span> : null}</span>
        <span class="rw-sub">of {fmt.int(rec.rec_n)} {kind} priced {binWords(rec.rec_bin_lo)}, {hz} out{distanceNote(rec) ? <>, {distanceNote(rec)}</> : null}{few ? ". Few markets: read loosely" : ""}</span>
      </span>
    );
  }
  const dn = distanceNote(rec);
  const v = verdictOf(rec);
  return (
    <span class="rwords">
      Of {fmt.int(rec.rec_n)} {kind} priced {binWords(rec.rec_bin_lo)} {hz} before the answer was due, <b>{fmt.outOf(rec.rec_yes_rate)}</b> came true.
      {dn ? <> {hz[0].toUpperCase() + hz.slice(1)} is {dn}.</> : null}
      {rec.rec_lo != null ? <> The true rate is likely between {Math.round(rec.rec_lo * 100)} and {fmt.outOf(rec.rec_hi)}{v ? <>, so {v === "priced about right" ? "this price looks about right" : <>markets like it {v}</>}</> : null}.</> : null}
      {few ? " That rests on few markets, so read it loosely." : ""}
    </span>
  );
}

const verdictKey = (v: string) => (/more often/.test(v) ? "more" : /less often/.test(v) ? "less" : "right");

/** the strip's key; on the board it also says what the "thin" and "new" tags mean */
export function StripKey({ board, record = true }: { board?: boolean; record?: boolean }) {
  return (
    <ul class="legend strip-key">
      <li><i class="sw tick" />Price now, on a 0 to 100¢ track</li>
      {record ? <li><i class="sw rec" />How often markets priced like it came true, and the range that rate likely sits in</li> : null}
      {board ? <li><span class="tag">thin</span>under $1,000 paid so far</li> : null}
      {board ? <li><b class="also-key">Also</b>the same contract on the other venue</li> : null}
      {board ? <li><span class="mv">new</span>not open a week ago, so no weekly move</li> : null}
    </ul>
  );
}
