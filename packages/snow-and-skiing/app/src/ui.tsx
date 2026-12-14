// Shared pieces of every page: the masthead and footer, the area search, loading and "coming soon" states, the
// stat row and the sources line every page ends with.
import type { ComponentChildren } from "preact";
import { useMemo, useRef, useState } from "preact/hooks";
import { href, setParams, useRoute } from "./route";
import { useQuery, type Q, type Row } from "./api";
import { fmt, setUnits, type Units } from "./format";

export type Page = "today" | "plan" | "season" | "winters" | "mountains" | "us" | "records" | "about" | "";
const NAV: [Page, string, string[]][] = [
  ["today", "Today", ["today"]], ["plan", "Where to go", ["plan"]], ["season", "This season", ["season"]], ["winters", "Sixty winters", ["winters"]],
  ["mountains", "The mountains", ["mountains"]], ["us", "US resorts", ["us"]], ["records", "Records", ["records"]], ["about", "About", ["about"]],
];

const Flake = () => (
  <svg width="26" height="26" viewBox="-12 -12 24 24" aria-hidden="true" style={{ color: "var(--accent)" }}>
    {[0, 60, 120].map((a) => <g transform={`rotate(${a})`} stroke="currentColor" stroke-width="1.6" stroke-linecap="round" fill="none">
      <line x1="0" y1="-10" x2="0" y2="10" /><path d="M-3 -7 L0 -4.5 L3 -7 M-3 7 L0 4.5 L3 7" /></g>)}
  </svg>
);

export function Masthead({ current, units }: { current: Page; units: Units }) {
  return (
    <header class="mast">
      {/* the way back to the community's other apps; a new tab, since an app in Credible cannot move the page it sits in */}
      <a class="more-apps" href="https://community.credibledata.com/apps/#snow-and-skiing" target="_blank" rel="noopener">More apps&nbsp;↗</a>
      <a class="name" href={href(["today"])}><Flake />Snowline</a>
      <nav aria-label="Sections">
        {NAV.map(([k, label, parts]) => <a href={href(parts)} aria-current={current === k ? "page" : undefined}>{label}</a>)}
      </nav>
      <div class="seg units" role="group" aria-label="Units">
        <button type="button" aria-pressed={units === "us"} aria-label="Feet, inches and miles" onClick={() => setUnits("us")}>Feet</button>
        <button type="button" aria-pressed={units === "metric"} aria-label="Metres, centimetres and kilometres" onClick={() => setUnits("metric")}>Metres</button>
      </div>
    </header>
  );
}

export function isDark() {
  const t = document.documentElement.dataset.theme;
  return t === "dark" || (!t && matchMedia("(prefers-color-scheme: dark)").matches);
}

export function Footer() {
  const r = useRoute();
  const dark = isDark();
  return (
    <footer class="foot">
      <span>Snowline shows measured snow, not forecasts. Built with Malloy on Credible. <a href={href(["about"])}>Sources and methods</a>.</span>
      <span>
        <button class="btn" onClick={() => setParams({ theme: dark ? "light" : "dark" })}>{dark ? "Day theme" : "Night theme"}</button>
        {r.params.theme ? <> <button class="btn" onClick={() => setParams({ theme: null })}>Follow my setting</button></> : null}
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

/** Loading, coming soon, error and empty in one place, so no chart is ever an empty frame. */
export function Load({ q, h, soon, empty, children }: { q: Q; h: number; soon: ComponentChildren; empty?: ComponentChildren; children: (rows: Row[]) => ComponentChildren }) {
  if (q.status === "pending") return <Soon what={soon} h={h} />;
  if (q.status === "loading") return <Skeleton h={h} />;
  if (q.status === "error") return <p class="error" role="alert">This part did not load: {q.error ?? "the query failed"}. Reload the page to try again.</p>;
  if (!q.rows.length) return <p class="empty">{empty ?? "Nothing to show here yet."}</p>;
  return <>{children(q.rows)}</>;
}

export function Chapter({ id, kicker, title, dek, children }: { id?: string; kicker?: string; title: ComponentChildren; dek?: ComponentChildren; children: ComponentChildren }) {
  return (
    <section class="chapter" id={id}>
      <header>
        {kicker ? <p class="kicker">{kicker}</p> : null}
        <h2>{title}</h2>
        {dek ? <p class="lede">{dek}</p> : null}
      </header>
      {children}
    </section>
  );
}

export function Stat({ v, unit, label }: { v: ComponentChildren; unit?: string; label: ComponentChildren }) {
  return <div class="stat"><div class="v">{v}{unit ? <small>{unit}</small> : null}</div><div class="l">{label}</div></div>;
}

/** The line every page ends with: what the data runs through and where it comes from. */
export function Sources({ items }: { items: { name: ComponentChildren; through?: string | null }[] }) {
  return (
    <p class="sources">
      Sources:{" "}
      {items.map((s, i) => <>{i ? "; " : ""}<b>{s.name}</b>{s.through ? <>, data through {fmt.dayYear(s.through)}</> : null}</>)}.
      {" "}<a href={href(["about"])}>Licences and methods</a>.
    </p>
  );
}

export function Seg<T extends string>({ value, options, onChange, label }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string }) {
  return (
    <div class="seg" role="group" aria-label={label}>
      {options.map(([k, l]) => <button type="button" aria-pressed={value === k} onClick={() => onChange(k)}>{l}</button>)}
    </div>
  );
}

/** Find any ski area by name, region or country. Reads the atlas rows the page already loaded. */
export function AreaSearch({ rows, placeholder = "Find a ski area", onPick }: { rows: Row[]; placeholder?: string; onPick?: (id: string) => void }) {
  const [q, setQ] = useState("");
  const [sel, setSel] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const norm = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const hits = useMemo(() => {
    const t = norm(q.trim());
    if (t.length < 2) return [];
    const starts: Row[] = [], has: Row[] = [];
    for (const r of rows) {
      const n = norm(String(r.name ?? ""));
      if (n.startsWith(t)) starts.push(r);
      else if (n.includes(t) || norm(String(r.ski_region ?? "")).includes(t)) has.push(r);
      if (starts.length > 12) break;
    }
    const by = (a: Row, b: Row) => (b.vertical_m ?? 0) - (a.vertical_m ?? 0);
    return [...starts.sort(by), ...has.sort(by)].slice(0, 12);
  }, [q, rows]);
  const go = (r: Row) => { if (onPick) onPick(String(r.area_id)); else location.hash = href(["area", String(r.area_id)]); setQ(""); };
  return (
    <div class="search" ref={box}>
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="5" fill="none" stroke="currentColor" stroke-width="1.6" /><line x1="11" y1="11" x2="15" y2="15" stroke="currentColor" stroke-width="1.6" /></svg>
      <input type="search" value={q} placeholder={placeholder} aria-label={placeholder} role="combobox" aria-expanded={hits.length > 0} aria-controls="area-hits"
        onInput={(e) => { setQ((e.target as HTMLInputElement).value); setSel(0); }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setSel((s) => Math.min(s + 1, hits.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setSel((s) => Math.max(s - 1, 0)); }
          if (e.key === "Enter" && hits[sel]) go(hits[sel]);
          if (e.key === "Escape") setQ("");
        }} />
      {hits.length ? (
        <ul id="area-hits" role="listbox">
          {hits.map((r, i) => <li><a role="option" aria-selected={i === sel} href={href(["area", String(r.area_id)])} onClick={(e) => { if (onPick) { e.preventDefault(); go(r); } else setQ(""); }}>{r.name}<span>{[r.ski_region, r.country].filter(Boolean).join(", ")}</span></a></li>)}
        </ul>
      ) : null}
    </div>
  );
}
