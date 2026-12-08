// Numbers, dates and the season calendar. A season runs 1 Aug to 31 Jul in the north and 1 Feb to 31 Jan in the
// south, labelled by its start year; dos is the day of season (0 = 1 Aug or 1 Feb).
import { useEffect, useState } from "preact/hooks";
type N = number | null | undefined;
export const ok = (n: N): n is number => typeof n === "number" && Number.isFinite(n);

export function toDate(v: string | Date): Date {
  if (v instanceof Date) return v;
  let s = String(v).trim().replace(" ", "T");
  if (/^\d{4}-\d{2}-\d{2}$/.test(s)) s += "T00:00:00";
  if (!/[zZ]|[+-]\d{2}:?\d{2}$/.test(s)) s += "Z";
  return new Date(s);
}
// ---- units -------------------------------------------------------------------------------------------------------
// The data is metric (m, cm of depth, mm of snow water, km, km²). What the reader sees is US units (ft, in, mi,
// sq mi; the default) or metric, by the switch in the masthead. Only the display changes: every computation reads the
// metric values. The choice is kept in the browser (localStorage), never in the URL, and the page renders without it.
export type Units = "us" | "metric";
/** What a number measures: a height or short length (m), snow depth (cm), snow water (mm), a distance (km), an
 *  area (km²). */
export type Kind = "elev" | "depth" | "water" | "dist" | "area";
const KEY = "snowline-units";
const FACTOR: Record<Kind, number> = { elev: 1 / 0.3048, depth: 1 / 2.54, water: 1 / 25.4, dist: 1 / 1.609344, area: 1 / 2.589988 };
const LABEL: Record<Units, Record<Kind, string>> = {
  us: { elev: "ft", depth: "in", water: "in", dist: "mi", area: "sq mi" },
  metric: { elev: "m", depth: "cm", water: "mm", dist: "km", area: "km²" },
};
let current: Units = (() => { try { return localStorage.getItem(KEY) === "metric" ? "metric" : "us"; } catch { return "us"; } })();
const listeners = new Set<() => void>();
export const units = () => current;
export function setUnits(u: Units) {
  if (u === current) return;
  current = u;
  try { localStorage.setItem(KEY, u); } catch { /* no storage: the choice lasts for this visit */ }
  listeners.forEach((f) => f());
}
/** Re-render a component when the units change. */
export function useUnits(): Units {
  const [, bump] = useState(0);
  useEffect(() => { const f = () => bump((n) => n + 1); listeners.add(f); return () => { listeners.delete(f); }; }, []);
  return current;
}
/** The unit label for a kind of number: "ft" or "m", "in" or "cm". */
export const unit = (k: Kind) => LABEL[current][k];
/** A metric value in the reader's units, as a number (for scales and sorting what is shown). */
export function toU<T extends number | null | undefined>(k: Kind, v: T): T {
  return (ok(v) && current === "us" ? v * FACTOR[k] : v) as T;
}
/** A number already in the reader's units, rounded the way that unit reads: feet to the nearest 10 above 1,000;
 *  inches whole from 10 up and to one decimal below; metric depth, water and heights whole. */
export function num(k: Kind, v: number | null | undefined, d = 1): string {
  if (!ok(v)) return "";
  const us = current === "us";
  if (k === "elev") return (us && Math.abs(v) >= 1000 ? Math.round(v / 10) * 10 : Math.round(v)).toLocaleString("en-US");
  if (k === "depth" || k === "water") {
    if (!us || Math.abs(v) >= 10) return Math.round(v).toLocaleString("en-US");
    const s = v.toFixed(1);
    return s.endsWith(".0") ? s.slice(0, -2) : s;
  }
  if (k === "area") return v.toFixed(1);
  return Math.abs(v) >= 100 ? Math.round(v).toLocaleString("en-US") : v.toFixed(d);
}
/** A metric value shown in the reader's units with its unit: 1,183 m reads "3,880 ft". */
export const show = (k: Kind, v: number | null | undefined, d = 1) => (ok(v) ? `${num(k, toU(k, v), d)} ${unit(k)}` : "");
// Thresholds and round figures in the text read as round numbers in both systems: 75 cm is "30 in", not "29.5 in".
// The computations still use the metric value; only the words change.
const ROUND_US: Record<Kind, Record<string, number>> = {
  elev: { 100: 330, 150: 500, 300: 1000, 500: 1600, 600: 2000, 900: 3000, 1000: 3300, 1200: 4000, 1500: 5000, 2500: 8000 },
  depth: { 2.5: 1, 5: 2, 10: 4, 15: 6, 20: 8, 30: 12, 75: 30, 150: 60 },
  water: { 50: 2, 100: 4, 200: 8, 300: 12 },
  dist: { 4: 2.5, 5: 3, 9: 6, 20: 12, 25: 16, 30: 20, 50: 30, 100: 60, 200: 120 },
  area: {},
};
/** A threshold's number in the reader's units, rounded to the figure that system would use. */
export function thn(k: Kind, metric: number): string {
  if (current === "metric") return k === "depth" || k === "dist" ? String(metric) : metric.toLocaleString("en-US");
  const r = ROUND_US[k][String(metric)];
  return r != null ? r.toLocaleString("en-US") : num(k, metric * FACTOR[k], 0);
}
/** A threshold with its unit: th("depth", 75) is "75 cm" or "30 in". */
export const th = (k: Kind, metric: number) => `${thn(k, metric)} ${unit(k)}`;

export const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export const fmt = {
  int: (n: N) => (ok(n) ? Math.round(n).toLocaleString("en-US") : ""),
  dec: (n: N, d = 1) => (ok(n) ? n.toFixed(d) : ""),
  pct: (s: N) => (ok(s) ? `${Math.round(s * 100)}%` : ""),
  pct0: (p: N) => (ok(p) ? `${Math.round(p)}%` : ""),
  signed: (n: N, d = 0) => (ok(n) ? (n > 0 ? "+" : n < 0 ? "-" : "") + Math.abs(n).toFixed(d) : ""),
  // each takes the metric value and shows it in the reader's units
  elev: (n: N) => show("elev", n),
  dist: (n: N, d = 1) => show("dist", n, d),
  depth: (n: N) => show("depth", n),
  water: (n: N) => show("water", n),
  cover: (n: N) => (ok(n) ? `${(toU("area", n) / 1e6).toFixed(1)} million ${unit("area")}` : ""),
  /** A height difference with its sign: "+1,200 ft". */
  elevSigned: (n: N) => (ok(n) ? `${n > 0 ? "+" : n < 0 ? "-" : ""}${num("elev", Math.abs(toU("elev", n)))} ${unit("elev")}` : ""),
  day: (d: string | Date) => { const t = toDate(d); return `${t.getUTCDate()} ${MONTHS[t.getUTCMonth()]}`; },
  dayYear: (d: string | Date) => { const t = toDate(d); return `${t.getUTCDate()} ${MONTHS[t.getUTCMonth()]} ${t.getUTCFullYear()}`; },
  dayLong: (d: string | Date) => { const t = toDate(d); return `${t.getUTCDate()} ${MONTHS_LONG[t.getUTCMonth()]} ${t.getUTCFullYear()}`; },
  season: (s: N) => (ok(s) ? `${s}-${String((s + 1) % 100).padStart(2, "0")}` : ""),
  deg: (n: N) => (ok(n) ? `${n.toFixed(0)}°` : ""),
};

/** The first day of a season. */
export function seasonStart(season: number, hemi: "north" | "south" = "north"): Date {
  return new Date(Date.UTC(season, hemi === "south" ? 1 : 7, 1));
}
export function dosToDate(season: number, dos: number, hemi: "north" | "south" = "north"): Date {
  return new Date(seasonStart(season, hemi).getTime() + dos * 86400000);
}
/** A day of season as "3 Dec", in a fixed reference season so 29 Feb never shifts labels. */
export function dosLabel(dos: number, hemi: "north" | "south" = "north"): string {
  return fmt.day(dosToDate(2001, dos, hemi));
}
/** Month starts as day-of-season ticks, from one month to another. */
export function monthTicks(fromDos: number, toDos: number, hemi: "north" | "south" = "north"): { dos: number; label: string }[] {
  const out: { dos: number; label: string }[] = [];
  const s = seasonStart(2001, hemi);
  for (let i = 0; i < 13; i++) {
    const d = new Date(Date.UTC(s.getUTCFullYear(), s.getUTCMonth() + i, 1));
    const dos = Math.round((d.getTime() - s.getTime()) / 86400000);
    if (dos >= fromDos && dos <= toDos) out.push({ dos, label: MONTHS[d.getUTCMonth()] });
  }
  return out;
}
// ---- today -------------------------------------------------------------------------------------------------------
// The app's "today" is the date of the newest reading in the data (snow_meta), set once before the first render, so the
// planner's "this week", the outlined week, "This day in history" and "this season" move with each refresh. Until it
// is known (or if the query fails) it is the clock's date.
let todayDate = (() => { const n = new Date(); return new Date(Date.UTC(n.getUTCFullYear(), n.getUTCMonth(), n.getUTCDate())); })();
export const today = () => todayDate;
export function setToday(d: Date) { if (!Number.isNaN(d.getTime())) todayDate = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate())); }

/** Today's day of season. */
export function todayDos(today: Date, hemi: "north" | "south" = "north"): { season: number; dos: number } {
  const y = today.getUTCFullYear();
  const startM = hemi === "south" ? 1 : 7;
  const season = today.getUTCMonth() >= startM ? y : y - 1;
  return { season, dos: Math.round((today.getTime() - seasonStart(season, hemi).getTime()) / 86400000) };
}
export const plural = (n: number, one: string, many = one + "s") => `${fmt.int(n)} ${n === 1 ? one : many}`;

/** 1st, 2nd, 3rd, 4th ... 11th, 12th, 13th, 21st. */
export function ordinal(n: number | null | undefined): string {
  if (!ok(n)) return "";
  const k = Math.round(n), t = k % 100, u = k % 10;
  return `${k}${t >= 11 && t <= 13 ? "th" : u === 1 ? "st" : u === 2 ? "nd" : u === 3 ? "rd" : "th"}`;
}

/** A count of days in words: "about a day" for 1, "no days" for 0, else "12 days". */
export const days = (n: number | null | undefined) => (!ok(n) ? "" : Math.round(n) === 0 ? "no days" : Math.round(n) === 1 ? "about a day" : `${fmt.int(n)} days`);
/** A percentile for today: "lowest on record for the date" at 0, else "37th percentile". */
export const pctText = (p: number | null | undefined) => (!ok(p) ? "" : Math.round(p) === 0 ? "lowest on record for the date" : `${ordinal(p)} percentile`);
