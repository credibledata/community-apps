// Shared pieces of every page: the masthead with the data-through line, the footer, loading, "coming soon", error and
// empty states, the sample-data stamp, a section, the sources line every page ends with, and small controls.
import type { ComponentChildren } from "preact";
import { href, setParams, useRoute } from "./route";
import { useQuery, type Q, type Row } from "./api";
import { fmt, venueName } from "./format";

export type Page = "board" | "question" | "trust" | "fed" | "business" | "strange" | "about" | "";
const NAV: [Page, string, string[]][] = [
  ["board", "The board", ["board"]], ["question", "A question", ["q"]], ["trust", "How far to trust a price", ["trust"]],
  ["fed", "The Fed and the economy", ["fed"]], ["business", "How much is traded", ["business"]], ["strange", "Strange trading", ["strange"]],
  ["about", "About", ["about"]],
];

export function isDark() {
  const t = document.documentElement.dataset.theme;
  return t === "dark" || (!t && matchMedia("(prefers-color-scheme: dark)").matches);
}

/** True when any row in a result came from a stub table. Real tables write is_sample false; tables without it count as real. */
export const sampleOf = (rows: Row[]) => rows.some((r) => r.is_sample === true || Number(r.sample_rows) > 0);

export function Masthead({ current }: { current: Page }) {
  const meta = useQuery("meta");
  const rows = meta.status === "ok" ? meta.rows : [];
  return (
    <header class="mast">
      {/* the way back to the community's other apps; a new tab, since an app in Credible cannot move the page it sits in */}
      <a class="more-apps" href="https://community.credibledata.com/apps/#prediction-markets" target="_blank" rel="noopener">More apps&nbsp;↗</a>
      <div class="mast-top">
        <a class="name" href={href(["board"])}>
          <span class="mark" aria-hidden="true"><i class="y" /><i class="n" /></span>Prediction markets
        </a>
        <p class="through" aria-label="The time each venue's data runs through">
          {rows.length ? <><span>Prices as of</span>{" "}{["kalshi", "polymarket"].map((v) => rows.find((r) => r.venue === v)).filter(Boolean).map((r: any, i) => <>{i ? " · " : ""}<span>{venueName(r.venue)} {fmt.dayTime(r.data_through_ts)}</span></>)}{rows.some((r) => r.venue === "manifold") ? <> · <span class="muted">records include Manifold</span></> : null}</> : <span>&nbsp;</span>}
        </p>
      </div>
      <nav aria-label="Pages">
        {NAV.map(([k, label, parts]) => <a href={href(parts)} aria-current={current === k ? "page" : undefined}>{label}</a>)}
      </nav>
      {rows.length && sampleOf(rows) ? (
        <p class="sample-banner" role="note"><b>Sample data.</b> The tables these pages read have not been built yet. Every price, count and date marked
          <span class="stamp">Sample</span> is invented to lay out the page. Do not quote any of it.</p>
      ) : null}
    </header>
  );
}

export function Footer() {
  const r = useRoute();
  const dark = isDark();
  return (
    <footer class="foot">
      <span>A preview, shared privately for review while the venues' data terms are settled. Built with Malloy on Credible. <a href={href(["about"])}>Sources and methods</a>.</span>
      <span class="foot-ctl">
        <button class="btn" onClick={() => setParams({ theme: dark ? "light" : "dark" })}>{dark ? "Light theme" : "Dark theme"}</button>
        {r.params.theme ? <button class="btn" onClick={() => setParams({ theme: null })}>Follow my setting</button> : null}
      </span>
    </footer>
  );
}

export function Skeleton({ h }: { h: number }) {
  return <div class="skel" role="status" style={{ height: `${h}px` }} aria-busy="true" aria-label="Loading" />;
}

/** A section whose table has not landed yet: a plain note, never an invented number. */
export function Soon({ what, h }: { what: ComponentChildren; h?: number }) {
  return <div class="soon" style={h ? { minHeight: `${Math.min(h, 140)}px` } : undefined}><b>Coming soon.</b> {what}</div>;
}

export const Stamp = () => <span class="stamp" title="Invented numbers for laying out the page">Sample</span>;

/** Loading, coming soon, error and empty in one place, so no chart is ever an empty frame; stub rows get the stamp. */
export function Load({ q, h, soon, empty, children, stamp = true }: { q: Q; h: number; soon: ComponentChildren; empty?: ComponentChildren; children: (rows: Row[]) => ComponentChildren; stamp?: boolean }) {
  if (q.status === "pending") return <Soon what={soon} h={h} />;
  if (q.status === "loading") return <Skeleton h={h} />;
  if (q.status === "error") return <p class="error" role="alert">This part did not load ({q.error ?? "the query failed"}). Reload the page to try again.</p>;
  if (!q.rows.length) return <p class="empty">{empty ?? "No rows for this view."}</p>;
  return stamp && sampleOf(q.rows) ? <div class="is-sample"><Stamp />{children(q.rows)}</div> : <>{children(q.rows)}</>;
}

/** Two queries that draw one thing together */
export function Load2({ a, b, h, soon, empty, children }: { a: Q; b: Q; h: number; soon: ComponentChildren; empty?: ComponentChildren; children: (ra: Row[], rb: Row[]) => ComponentChildren }) {
  const st = [a.status, b.status];
  const q: Q = st.includes("pending") ? { status: "pending", rows: [] } : st.includes("error") ? { status: "error", rows: [], error: a.error ?? b.error }
    : st.includes("loading") ? { status: "loading", rows: [] } : { status: "ok", rows: [...a.rows, ...b.rows] };
  if (q.status === "ok" && !a.rows.length) q.rows = [];
  return <Load q={q} h={h} soon={soon} empty={empty}>{() => children(a.rows, b.rows)}</Load>;
}

/** A section of a page: a title in the reader's words, the finding with its number, the chart, then under it the
 * explanation (`read`: how to read the chart, by reading one real mark aloud, with no label in front) and one plain
 * method line on what the chart leaves out. On a wide screen a "side" section sets its words in a column beside the
 * chart (square charts, short lists), and a "wide" one runs the chart across the page with the explanation and the
 * method side by side under it. Two sections in a Row sit side by side. */
export function Section({ id, title, finding, read, method, children, layout = "wide", kicker }: { id?: string; title: ComponentChildren; finding?: ComponentChildren; read?: ComponentChildren; method?: ComponentChildren; children: ComponentChildren; layout?: "wide" | "side" | "half"; kicker?: ComponentChildren }) {
  return (
    <section class={"sec sec-" + layout} id={id}>
      <div class="sec-head">
        {kicker ? <p class="kicker">{kicker}</p> : null}
        <h2>{title}</h2>
        {finding ? <p class="finding">{finding}</p> : null}
      </div>
      <div class="sec-body">{children}</div>
      {read || method ? (
        <div class="sec-foot">
          {read ? <p class="read">{read}</p> : null}
          {method ? <p class="method">{method}</p> : null}
        </div>
      ) : null}
    </section>
  );
}

/** Two sections side by side on a wide screen, one above the other on a phone. */
export function Row({ children }: { children: ComponentChildren }) {
  return <div class="sec-row">{children}</div>;
}

/** Each page opens with what it answers, in two sentences; a kicker above the title says how current it is. */
export function PageHead({ title, lede, kicker }: { title: ComponentChildren; lede?: ComponentChildren; kicker?: ComponentChildren }) {
  return (
    <header class="page-head">
      {kicker ? <p class="kicker">{kicker}</p> : null}
      <h1>{title}</h1>
      {lede ? <p class="lede">{lede}</p> : null}
    </header>
  );
}

/** A finding stated in words where a chart would have nothing to draw, with its numbers set large. */
export function Stated({ figures, children }: { figures: { v: ComponentChildren; l: ComponentChildren }[]; children: ComponentChildren }) {
  return (
    <div class="stated">
      <dl class="figs">{figures.map((f) => <div><dt>{f.l}</dt><dd>{f.v}</dd></div>)}</dl>
      <div class="stated-text">{children}</div>
    </div>
  );
}

/** The line every page ends with: what the data runs through and where it comes from. */
export function Sources({ items }: { items: { name: ComponentChildren; through?: unknown }[] }) {
  return (
    <p class="sources">
      Sources:{" "}
      {items.map((s, i) => <>{i ? "; " : ""}<b>{s.name}</b>{s.through ? <>, data through {fmt.dayTime(s.through)}</> : null}</>)}.
      {" "}<a href={href(["about"])}>Sources and methods</a>.
    </p>
  );
}

/** Sources with each venue's data-through time read from pm_meta */
export function VenueSources({ venues, extra = [] }: { venues: string[]; extra?: { name: ComponentChildren; through?: unknown }[] }) {
  const meta = useQuery("meta");
  const by = Object.fromEntries((meta.rows ?? []).map((r) => [r.venue, r.data_through_ts]));
  return <Sources items={[...venues.map((v) => ({ name: venueName(v), through: by[v] })), ...extra]} />;
}

export function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div class="seg" role="group" aria-label={label}>
      {options.map(([k, l]) => <button type="button" aria-pressed={value === k} onClick={() => onChange(k)}>{l}</button>)}
    </div>
  );
}

export function Pick({ value, options, onChange, label, id }: { value: string; options: [string, string][]; onChange: (v: string) => void; label: string; id?: string }) {
  return (
    <label class="pick">
      <span>{label}</span>
      <select id={id} value={value} onChange={(e) => onChange((e.target as HTMLSelectElement).value)}>
        {options.map(([k, l]) => <option value={k}>{l}</option>)}
      </select>
    </label>
  );
}

/** A legend: a swatch beside each name; text stays in the ink colour */
export function Legend({ items }: { items: { label: ComponentChildren; color: string; kind?: "line" | "dot" | "box" | "tick" }[] }) {
  return (
    <ul class="legend">
      {items.map((it) => <li><i class={"sw " + (it.kind ?? "line")} style={{ background: it.color, color: it.color }} />{it.label}</li>)}
    </ul>
  );
}
