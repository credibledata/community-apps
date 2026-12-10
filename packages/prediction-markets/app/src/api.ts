// The query client. Every query a page runs is a named query in index.malloy; the page passes its state as givens.
// A query the model does not hold yet (its table has not landed) reports "pending", so the page shows a plain
// "coming soon" note instead of an error. Results are cached by name and givens, at most four requests at a time.
import { useEffect, useState } from "preact/hooks";
import modelText from "../../index.malloy?raw";

export const MODEL = "index.malloy";
export type Row = Record<string, any>;
export type Givens = Record<string, string>;

declare global {
  interface Window {
    Publisher?: { query: (model: string, q: string, opts?: Record<string, unknown>) => Promise<Row[]> };
    __pm?: { rows: Record<string, { givens: Givens; rows: Row[] }>; timings: { name: string; ms: number; cached: boolean }[]; inflight: number };
  }
}

/** The named queries the model holds, read from index.malloy at build time. */
export const READY = new Set([...(modelText as string).matchAll(/^query:\s+(\w+)\s+is/gm)].map((m) => m[1]));
export const ready = (...names: string[]) => names.every((n) => READY.has(n));

const cache = new Map<string, Promise<Row[]>>();
const waiting: (() => void)[] = [];
let running = 0;
const LIMIT = 4;
const debug = (window.__pm = window.__pm ?? { rows: {}, timings: [], inflight: 0 });

function slot(): Promise<void> {
  if (running < LIMIT) { running++; return Promise.resolve(); }
  return new Promise((res) => waiting.push(() => { running++; res(); }));
}
function release() { running--; const next = waiting.shift(); if (next) next(); }

export const keyOf = (name: string, givens: Givens) =>
  name + "?" + Object.keys(givens).sort().map((k) => `${k}=${givens[k]}`).join("&");

export function query(name: string, givens: Givens = {}): Promise<Row[]> {
  const key = keyOf(name, givens);
  const hit = cache.get(key);
  if (hit) {
    debug.timings.push({ name, ms: 0, cached: true });
    return hit.then((rows) => { debug.rows[name] = { givens, rows }; return rows; });
  }
  debug.inflight++;
  const p = (async () => {
    await slot();
    const t0 = performance.now();
    try {
      if (!window.Publisher) throw new Error("The Publisher runtime did not load.");
      const rows = await window.Publisher.query(MODEL, "", { queryName: name, givens });
      debug.timings.push({ name, ms: Math.round(performance.now() - t0), cached: false });
      debug.rows[name] = { givens, rows };
      return rows;
    } finally {
      release();
      debug.inflight--;
    }
  })();
  cache.set(key, p);
  p.catch(() => cache.delete(key));
  return p;
}

/** the facts table as a lookup: fact(rows, key) gives { value, n, note } or null */
export const fact = (rows: Row[], key: string) => { const r = rows.find((x) => x.fact_key === key); return r ? { value: Number(r.value), n: Number(r.n), note: String(r.note ?? "") } : null; };

export type Q = { status: "loading" | "ok" | "error" | "pending"; rows: Row[]; error?: string };

/** Run one named query for a component; re-runs when the givens change. "pending" when the model lacks it. */
export function useQuery(name: string, givens: Givens = {}, enabled = true): Q {
  const key = keyOf(name, givens);
  const has = READY.has(name);
  const [state, setState] = useState<Q & { key?: string }>({ status: "loading", rows: [] });
  useEffect(() => {
    if (!enabled || !has) return;
    let live = true;
    setState({ status: "loading", rows: [], key });
    query(name, givens).then(
      (rows) => live && setState({ status: "ok", rows, key }),
      (e) => live && setState({ status: "error", rows: [], error: String(e?.response?.message ?? e?.message ?? e), key }),
    );
    return () => { live = false; };
  }, [key, enabled, has]);
  if (!has) return { status: "pending", rows: [] };
  return state.key === key ? state : { status: "loading", rows: [] };
}
