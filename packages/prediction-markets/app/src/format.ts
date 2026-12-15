// Every number and label the pages print goes through here, so one rule holds everywhere: prices in cents, missing
// as a dash, money compact with its unit named, and dates in UTC from the data's own "today".

export const DASH = "–";

/** a value from Publisher: a date, a timestamp string or a number; null stays null */
export function toDate(v: unknown): Date | null {
  if (v == null || v === "") return null;
  if (v instanceof Date) return v;
  const s = String(v);
  let t = s.replace(" ", "T");
  if (/^\d{4}-\d{2}-\d{2}$/.test(t)) t += "T00:00:00Z";
  else if (/^\d{4}-\d{2}-\d{2}T[\d:.]+$/.test(t)) t += "Z"; // a timestamp without a zone is UTC
  const d = new Date(t);
  return isNaN(+d) ? null : d;
}

let TODAY: Date | null = null;
export const setToday = (d: Date | null) => { TODAY = d; };
/** the newest timestamp in the data (pm_meta), never the machine clock once it has loaded */
export const today = () => TODAY ?? new Date();

const num = (v: unknown): number | null => (v == null || v === "" || Number.isNaN(Number(v)) ? null : Number(v));

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export const fmt = {
  /** a price 0 to 1 as cents: 71¢; under half a cent "<1¢", over 99.5 ">99¢" */
  cents(v: unknown): string {
    const p = num(v);
    if (p == null) return DASH;
    if (p < 0.005) return "<1¢";
    if (p > 0.995) return ">99¢";
    return `${Math.round(p * 100)}¢`;
  },
  /** an axis tick: plain whole cents, 0¢ to 100¢ */
  axisCents(v: unknown): string {
    const p = num(v);
    return p == null ? DASH : `${Math.round(p * 100)}¢`;
  },
  /** the cents number alone, for the big quote */
  centsNum(v: unknown): string {
    const p = num(v);
    if (p == null) return DASH;
    if (p < 0.005) return "<1";
    if (p > 0.995) return ">99";
    return String(Math.round(p * 100));
  },
  /** a change in price, signed, in cents: +4¢, −12¢, 0¢ */
  move(v: unknown): string {
    const p = num(v);
    if (p == null) return DASH;
    const c = Math.round(p * 100);
    return c === 0 ? "0¢" : `${c > 0 ? "+" : "−"}${Math.abs(c)}¢`;
  },
  /** points, signed */
  pts(v: unknown, d = 0): string {
    const p = num(v);
    if (p == null) return DASH;
    return `${p > 0 ? "+" : p < 0 ? "−" : ""}${Math.abs(p).toFixed(d)} pts`;
  },
  pct(v: unknown, d = 0): string {
    const p = num(v);
    return p == null ? DASH : `${(p * 100).toFixed(d)}%`;
  },
  signedPct(v: unknown, d = 0): string {
    const p = num(v);
    if (p == null) return DASH;
    const s = (p * 100).toFixed(d);
    return Number(s) === 0 ? `0%` : `${p > 0 ? "+" : "−"}${Math.abs(Number(s)).toFixed(d)}%`;
  },
  int(v: unknown): string {
    const n = num(v);
    return n == null ? DASH : Math.round(n).toLocaleString("en-US");
  },
  dec(v: unknown, d = 2): string {
    const n = num(v);
    return n == null ? DASH : n.toFixed(d);
  },
  /** dollars, compact: $1.2B, $340M, $12K, $850 */
  usd(v: unknown): string {
    const n = num(v);
    if (n == null) return DASH;
    const a = Math.abs(n), s = n < 0 ? "−" : "";
    if (a >= 1e9) return `${s}$${(a / 1e9).toFixed(1)}B`;
    if (a >= 1e6) return `${s}$${(a / 1e6).toFixed(a >= 1e7 ? 0 : 1)}M`;
    if (a >= 1e3) return `${s}$${(a / 1e3).toFixed(a >= 1e4 ? 0 : 1)}K`;
    return `${s}$${Math.round(a)}`;
  },
  /** an axis tick in dollars: $100B, $2.5B, $40M, no trailing .0 */
  usdAxis(v: unknown): string {
    return fmt.usd(v).replace(/\.0(?=[BMK])/, "");
  },
  day(v: unknown): string {
    const d = toDate(v);
    return d ? `${d.getUTCDate()} ${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}` : DASH;
  },
  dayShort(v: unknown): string {
    const d = toDate(v);
    return d ? `${d.getUTCDate()} ${MON[d.getUTCMonth()]}` : DASH;
  },
  month(v: unknown): string {
    const d = toDate(v);
    return d ? `${MON[d.getUTCMonth()]} ${d.getUTCFullYear()}` : DASH;
  },
  monthShort(v: unknown): string {
    const d = toDate(v);
    return d ? `${MON[d.getUTCMonth()]} ’${String(d.getUTCFullYear()).slice(2)}` : DASH;
  },
  time(v: unknown): string {
    const d = toDate(v);
    return d ? `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")} UTC` : DASH;
  },
  dayTime(v: unknown): string {
    const d = toDate(v);
    return d ? `${fmt.dayShort(d)}, ${fmt.time(d)}` : DASH;
  },
  /** a span of days in plain words: "22 days", "7 months", "1.9 years" */
  span(days: unknown): string {
    const n = num(days);
    if (n == null) return DASH;
    if (n < 1) return "less than a day";
    if (n < 60) return `${Math.round(n)} day${Math.round(n) === 1 ? "" : "s"}`;
    if (n < 730) return `${Math.round(n / 30.4)} months`;
    return `${(n / 365).toFixed(1)} years`;
  },
  /** when the answer is due, in plain words; negative means the listed close has passed */
  away(days: unknown): string {
    const n = num(days);
    if (n == null) return DASH;
    if (n < 0) return "past its listed close, not settled yet";
    if (n < 1) return "decided within a day";
    return `decided in ${fmt.span(n)}`;
  },
  /** a count, compact: 198K, 2.8M */
  compact(v: unknown): string {
    const n = num(v);
    if (n == null) return DASH;
    const a = Math.abs(n);
    if (a >= 1e6) return `${(n / 1e6).toFixed(1)}M`;
    if (a >= 1e3) return `${Math.round(n / 1e3)}K`;
    return String(Math.round(n));
  },
  /** a chance or a share said as a count, for sentences (axes stay in percent): "57 in 100", "fewer than 1 in 100" */
  outOf(v: unknown): string {
    const p = num(v);
    if (p == null) return DASH;
    if (p > 0 && p < 0.005) return "fewer than 1 in 100";
    if (p < 1 && p >= 0.995) return "more than 99 in 100";
    return `${Math.round(p * 100)} in 100`;
  },
  /** "57 times in 100", for a rate of coming true */
  timesIn(v: unknown): string {
    const p = num(v);
    if (p == null) return DASH;
    if (p === 0) return "never";
    if (p > 0 && p < 0.005) return "less than once in 100";
    if (p < 1 && p >= 0.995) return "more than 99 times in 100";
    const k = Math.round(p * 100);
    return k === 1 ? "once in 100" : `${k} times in 100`;
  },
  /** a share of money said as money: "40 cents of every dollar", "3 dollars in every 1,000" */
  perDollar(v: unknown): string {
    const p = num(v);
    if (p == null) return DASH;
    if (p === 0) return "nothing";
    if (p >= 0.0095) { const c = Math.round(p * 100); return c === 100 ? (p >= 1 ? "every dollar" : "more than 99 cents of every dollar") : `${c} cent${c === 1 ? "" : "s"} of every dollar`; }
    const k = Math.round(p * 1000);
    return k < 1 ? "less than 1 dollar in every 1,000" : `${k} dollar${k === 1 ? "" : "s"} in every 1,000`;
  },
  /** a return per dollar paid as what came back: −0.33 -> "67 cents" */
  cameBack(v: unknown): string {
    const p = num(v);
    if (p == null) return DASH;
    const c = Math.round((1 + p) * 100);
    return c === 100 ? "$1" : c > 100 ? `$${(c / 100).toFixed(2)}` : c === 1 ? "1 cent" : `${c} cents`;
  },
  /** a ratio: "1.07 times" */
  times(v: unknown, d = 2): string {
    const n = num(v);
    return n == null ? DASH : `${n.toFixed(d)} times`;
  },
};

export const VENUE: Record<string, string> = {
  kalshi: "Kalshi", polymarket: "Polymarket", polymarket_us: "Polymarket US", manifold: "Manifold", all: "All venues",
};
export const venueName = (v: unknown) => VENUE[String(v)] ?? String(v ?? DASH);
/** the venue's series colour, as a CSS variable */
export const venueColor = (v: unknown) => ({ kalshi: "var(--v-kalshi)", polymarket: "var(--v-poly)", polymarket_us: "var(--v-polyus)", manifold: "var(--v-manifold)" } as Record<string, string>)[String(v)] ?? "var(--ink-3)";

export const CATEGORY: Record<string, string> = {
  all: "All categories", politics_us: "US politics", elections_us: "US elections", world: "World", economy: "Economy",
  fed: "Fed and rates", markets_finance: "Markets and finance", crypto: "Crypto", sports: "Sports", combos: "Combos",
  weather_climate: "Weather and climate", culture: "Culture", science_tech: "Science and tech", other: "Other",
};
export const catName = (c: unknown) => CATEGORY[String(c)] ?? String(c ?? DASH);

export const HORIZON: Record<string, string> = {
  h730: "two years before the answer", h365: "a year before the answer", h180: "180 days before the answer", h90: "90 days before the answer", h30: "30 days before the answer", h7: "7 days before the answer",
  h1: "1 day before the answer", open_plus_7: "a week after opening",
};
export const HORIZON_SHORT: Record<string, string> = { h730: "two years", h365: "a year", h180: "180 days", h90: "90 days", h30: "30 days", h7: "7 days", h1: "1 day", open_plus_7: "week 1" };
export const HORIZON_DAYS: Record<string, number> = { h730: 730, h365: 365, h180: 180, h90: 90, h30: 30, h7: 7, h1: 1 };

export const SECTION: Record<string, string> = {
  politics: "Politics", elections: "Elections", fed_economy: "The Fed and the economy", world: "World", culture: "Culture", sports: "Sports",
};
export const SECTION_ORDER = ["politics", "elections", "fed_economy", "world", "culture", "sports"];

export const GROUP: Record<string, string> = {
  sports: "Sports", combos: "Combos", politics: "Politics and world", economy: "Economy, Fed and markets", crypto: "Crypto", other: "Everything else",
};
export const GROUP_ORDER = ["sports", "combos", "politics", "economy", "crypto", "other"];
export const groupColor = (g: string) => ({ sports: "var(--c1)", combos: "var(--c2)", politics: "var(--c3)", economy: "var(--c4)", crypto: "var(--c5)", other: "var(--c-other)" } as Record<string, string>)[g] ?? "var(--c-other)";

export const n = num;


/** The business page's stacks fold the three small groups into one, so four bands carry their own palette: green,
 * brown and two neutrals, none of them a venue colour or the up and down colours. */
export const STACK_ORDER = ["sports", "combos", "crypto", "rest"];
export const STACK: Record<string, string> = { sports: "Sports", combos: "Combos", crypto: "Crypto", rest: "Politics, economy and the rest" };
export const stackOf = (g: unknown) => (g === "sports" || g === "combos" || g === "crypto" ? String(g) : "rest");
export const stackColor = (k: string) => ({ sports: "var(--cat-sports)", combos: "var(--cat-combos)", crypto: "var(--cat-crypto)", rest: "var(--cat-other)" } as Record<string, string>)[k] ?? "var(--cat-other)";

/** One name per outcome on every page. Fed rate outcomes are named from the Kalshi ticker the outcome key carries,
 * matching the Fed page ("Hike 25 bp", "Hold"); any other outcome takes Polymarket's label where it has one (often the
 * fuller name), else the venue's own. A label that is a whole question loses its "?". */
const FED_KEY = /^kxfeddecision-[a-z0-9]+-(h|c)(\d+)$/;
export function outcomeName(rows: { venue?: unknown; outcome_label?: unknown; outcome_key?: unknown }[]): string {
  const key = String(rows.find((r) => r.outcome_key)?.outcome_key ?? "");
  const m = FED_KEY.exec(key);
  if (m) {
    const bp = Number(m[2]);
    if (bp === 0) return "Hold";
    const verb = m[1] === "h" ? "Hike" : "Cut";
    return bp > 25 ? `${verb} 50 bp or more` : `${verb} ${bp} bp`;
  }
  const pick = rows.find((r) => r.venue === "polymarket" && r.outcome_label) ?? rows.find((r) => r.outcome_label);
  return pick ? String(pick.outcome_label).replace(/\?$/, "") : "";
}
