// Chart components, SVG drawn by Preact with d3 for scales, shapes and projections; the globe and the dense maps
// draw to canvas. Colours come from CSS tokens, so the SVG charts follow the theme with no redraw and the canvases
// redraw when the theme changes. Every mark that carries a value shows a tooltip on hover or focus.
import type { ComponentChildren } from "preact";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { scaleBand, scaleLinear, scaleSqrt } from "d3-scale";
import { area, line, curveMonotoneX, curveLinear, arc } from "d3-shape";
import { max, min, extent } from "d3-array";
import { geoArea, geoDistance, geoEqualEarth, geoGraticule10, geoOrthographic, geoPath, geoConicEqualArea, geoMercator, geoAlbersUsa } from "d3-geo";
import { feature, mesh } from "topojson-client";
import { fmt, monthTicks, dosLabel, ok, toU, unit as unitOf, num, th, units } from "./format";

// ---- shared ---------------------------------------------------------------------------------------------------
export function useWidth(): [preact.RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  useLayoutEffect(() => {
    if (!ref.current) return;
    const measure = () => ref.current && setW(Math.floor(ref.current.getBoundingClientRect().width));
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

type TipState = { x: number; y: number; body: ComponentChildren } | null;
export function useTip() {
  const [tip, setTip] = useState<TipState>(null);
  const box = useRef<HTMLDivElement>(null);
  const at = (clientX: number, clientY: number, body: ComponentChildren) => {
    const host = box.current?.getBoundingClientRect();
    if (!host) return;
    const x = clientX - host.left, y = clientY - host.top;
    const left = x + 14 + 220 > host.width ? Math.max(4, x - 14 - 220) : x + 14;
    setTip({ x: left, y: y + 14, body });
  };
  const show = (e: MouseEvent | FocusEvent, body: ComponentChildren) => {
    const t = (e.target as Element).getBoundingClientRect();
    if (e instanceof MouseEvent) at(e.clientX, e.clientY, body);
    else at(t.left + t.width / 2, t.top, body);
  };
  const hide = () => setTip(null);
  const el = tip ? <div class="tip" style={{ left: `${tip.x}px`, top: `${tip.y}px` }} role="tooltip">{tip.body}</div> : null;
  return { box, show, at, hide, el };
}
type T = ReturnType<typeof useTip>;

function mark(t: T, body: ComponentChildren, label: string, go?: () => void) {
  return {
    tabIndex: go ? 0 : -1, role: (go ? "link" : "img") as "link" | "img", "aria-label": label,
    onMouseEnter: (e: MouseEvent) => t.show(e, body), onMouseMove: (e: MouseEvent) => t.show(e, body), onMouseLeave: t.hide,
    onFocus: (e: FocusEvent) => t.show(e, body), onBlur: t.hide, class: go ? "go" : undefined,
    onClick: go, onKeyDown: (e: KeyboardEvent) => { if (go && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); go(); } },
  };
}

export function Frame({ h, label, children }: { h: number; label: string; children: (w: number, t: T) => ComponentChildren }) {
  const [ref, w] = useWidth();
  const t = useTip();
  return (
    <div class="chart" ref={(n) => { (ref as any).current = n; (t.box as any).current = n; }} style={{ minHeight: `${h}px` }} data-chart={label} aria-label={label} role="figure">
      {w > 0 ? children(w, t) : null}
      {t.el}
    </div>
  );
}

/** Bumps when the theme changes, so canvases redraw in the new colours. */
export function useThemeTick() {
  const [n, setN] = useState(0);
  useEffect(() => {
    const bump = () => setN((x) => x + 1);
    const mo = new MutationObserver(bump);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const mq = matchMedia("(prefers-color-scheme: dark)");
    mq.addEventListener("change", bump);
    return () => { mo.disconnect(); mq.removeEventListener("change", bump); };
  }, []);
  return n;
}
export const cssVar = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const resolve = (c: string) => (c.startsWith("var(") ? cssVar(c.slice(4, -1)) : c);

// ---- colour by job ----------------------------------------------------------------------------------------------
/** Snow against normal (percent of the 1991-2020 median for the day): amber less, grey normal, blue more. */
export function anomColor(pct: number | null | undefined): string {
  if (!ok(pct)) return "var(--ghost)";
  if (pct < 25) return "var(--less-3)";
  if (pct < 50) return "var(--less-2)";
  if (pct < 80) return "var(--less-1)";
  if (pct <= 125) return "var(--normal)";
  if (pct <= 175) return "var(--more-1)";
  if (pct <= 250) return "var(--more-2)";
  return "var(--more-3)";
}
export const ANOM_STEPS: [string, string][] = [["var(--less-3)", "under 25%"], ["var(--less-2)", "25-50%"], ["var(--less-1)", "50-80%"], ["var(--normal)", "80-125%"], ["var(--more-1)", "125-175%"], ["var(--more-2)", "175-250%"], ["var(--more-3)", "over 250%"]];
/** Today's snow against the same date in past winters (its percentile among the 1991-2020 seasons). */
export function pctileColor(p: number | null | undefined): string {
  if (!ok(p)) return "var(--ghost)";
  if (p < 10) return "var(--less-3)";
  if (p < 25) return "var(--less-2)";
  if (p < 40) return "var(--less-1)";
  if (p <= 60) return "var(--normal)";
  if (p <= 75) return "var(--more-1)";
  if (p <= 90) return "var(--more-2)";
  return "var(--more-3)";
}
export const PCTILE_STEPS: [string, string][] = [["var(--less-3)", "less than in 9 of 10 winters"], ["var(--less-2)", "bottom quarter"], ["var(--less-1)", "below the middle"], ["var(--normal)", "middle"], ["var(--more-1)", "above the middle"], ["var(--more-2)", "top quarter"], ["var(--more-3)", "more than in 9 of 10 winters"]];
/** True when the normal for the date is big enough for a percent of it to mean something: 20 cm of depth or 50 mm
 *  of snow water. */
export const realNormal = (r: { measure?: string; median?: number | null }) => ok(r.median) && (r.measure === "swe" ? r.median >= 50 : r.median >= 20);
/** Where today sits among past winters on this date, in words. */
export function rankWords(p: number | null | undefined, n?: number | null): string {
  if (!ok(p)) return "";
  const N = ok(n) && n > 0 ? n : 30;
  const k = Math.round((p / 100) * N);
  if (k === 0 && p < 50) return "the lowest on record for the date";
  if (p >= 50) return `more than in ${k} of ${N} past winters on this date`;
  return `less than in ${N - k} of ${N} past winters on this date`;
}

/** A share or depth on the ice ramp: six steps, each edge given. */
export function seqColor(v: number | null | undefined, edges: number[]): string {
  if (!ok(v)) return "var(--ghost)";
  let i = 0;
  while (i < edges.length && v >= edges[i]) i++;
  return `var(--seq-${Math.min(6, i + 1)})`;
}
export function Ramp({ steps, lo, hi, title }: { steps: [string, string][]; lo?: string; hi?: string; title?: string }) {
  return (
    <div class="ramp" aria-hidden="true">
      {title ? <span>{title}</span> : null}
      {lo ? <span>{lo}</span> : null}
      <span class="bar">{steps.map(([c, l]) => <i style={{ background: c }} title={l} />)}</span>
      {hi ? <span>{hi}</span> : null}
    </div>
  );
}
export function Legend({ items }: { items: { color: string; label: ComponentChildren; kind?: "line" | "dot" | "box" | "dash"; opacity?: number }[] }) {
  return (
    <div class="legend">
      {items.map((it) => <span>{it.kind === "dash"
        ? <svg width="18" height="6"><line x1="0" y1="3" x2="18" y2="3" style={{ stroke: it.color }} stroke-width="2" stroke-dasharray="4 3" /></svg>
        : <i class={it.kind === "line" ? "line" : it.kind === "dot" ? "dot" : ""} style={{ background: it.color, opacity: it.opacity ?? 1 }} />}{it.label}</span>)}
    </div>
  );
}

// ---- maps: shared land ----------------------------------------------------------------------------------------
let worldP: Promise<any> | null = null;
export const loadWorld = () => (worldP ??= fetch("geo/world-50m.json").then((r) => r.json()));
let naP: Promise<any> | null = null;
export const loadNA = () => (naP ??= fetch("geo/na-adm1.json").then((r) => r.json()));

// Finer land (Natural Earth 1:10m, one file per country) for a map zoomed to one country: the 1:50m outline turns to
// straight lines at that zoom (Hokkaido's coast was hard to recognise). Neighbours stay at 1:50m; their borders with
// the country come from its finer file.
const fineP = new Map<string, Promise<any>>();
/** Finer land is drawn when the map spans less than this many degrees of longitude. */
const FINE_SPAN = 60;
function useFineLand(iso: string | null) {
  const [fine, setFine] = useState<Map<string, any>>(new Map());
  useEffect(() => {
    if (!iso) { setFine(new Map()); return; }
    let live = true;
    if (!fineP.has(iso)) fineP.set(iso, fetch(`geo/fine/${iso}.json`).then((r) => (r.ok ? r.json() : null)).catch(() => null));
    fineP.get(iso)!.then((t) => { if (live) setFine(t ? new Map([[iso, t]]) : new Map()); });
    return () => { live = false; };
  }, [iso]);
  return fine;
}

export type Dot = { id: string; lon: number; lat: number; r: number; color: string; ring?: boolean; hollow?: boolean; tip: ComponentChildren; label?: string };

function nearest(dots: { x: number; y: number; d: Dot }[], x: number, y: number, maxD = 10) {
  let best: { x: number; y: number; d: Dot } | null = null, bd = maxD * maxD;
  for (const p of dots) {
    const dd = (p.x - x) ** 2 + (p.y - y) ** 2;
    if (dd <= Math.max(bd, 0) && dd <= (Math.max(p.d.r, 4) + 4) ** 2) { bd = dd; best = p; }
  }
  return best;
}

function useCanvas(w: number, h: number) {
  const ref = useRef<HTMLCanvasElement>(null);
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  useLayoutEffect(() => {
    const c = ref.current;
    if (!c) return;
    c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    c.style.width = `${w}px`; c.style.height = `${h}px`;
  }, [w, h, dpr]);
  return { ref, dpr };
}

/** The globe: ski areas as dots on a d3 orthographic globe. Drag to spin; arrow keys turn it; a dot opens its
 *  area. Only the facing side is drawn. It turns slowly on its own until the reader touches it, unless the reader
 *  asked for less motion. Zoom with the + and - buttons, a pinch, or Ctrl or Cmd with the scroll wheel; plain
 *  scrolling still scrolls the page. Zoomed in, dots grow far more slowly than the map and the bigger areas are named. Zoom stops at 40 times,
 *  about 0.6 km a pixel on a 560 px globe, where the densest Alpine valleys come apart. */
const ZOOM_MAX = 40;
const LABEL_FONT = `12px "Plex Cond", "IBM Plex Sans Condensed", "Arial Narrow", sans-serif`;
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);
export function Globe({ dots, label, onPick, start = [10, 35], size: want = 560 }: { dots: Dot[]; label: string; onPick?: (id: string) => void; start?: [number, number]; size?: number }) {
  const [world, setWorld] = useState<any>(null);
  useEffect(() => { loadWorld().then(setWorld); }, []);
  const theme = useThemeTick();
  const [ref, w] = useWidth();
  const t = useTip();
  const size = Math.max(200, Math.min(w || want, want));
  const { ref: cv, dpr } = useCanvas(size, size);
  const rot = useRef<[number, number]>([-start[0], -start[1]]);
  const drag = useRef<{ x: number; y: number; r: [number, number]; moved: boolean } | null>(null);
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const spin = useRef(!reduce);
  const placed = useRef<{ x: number; y: number; d: Dot }[]>([]);
  const zoom = useRef(1);
  const [zoomNow, setZoomNow] = useState(1);
  const pointers = useRef(new Map<number, [number, number]>());
  const pinch = useRef<{ d: number; z: number } | null>(null);
  const pinched = useRef(false);
  const anim = useRef(0);
  const [hint, setHint] = useState(false);
  const hintT = useRef(0);
  const widths = useRef(new Map<string, number>());
  const land = useMemo(() => (world ? feature(world, world.objects.countries) : null), [world]);
  const borders = useMemo(() => (world ? mesh(world, world.objects.countries, (a: any, b: any) => a !== b) : null), [world]);
  const sorted = useMemo(() => [...dots].sort((a, b) => Number(!!b.hollow) - Number(!!a.hollow) || b.r - a.r), [dots]);

  const project = () => {
    const p = geoOrthographic().rotate(rot.current).fitExtent([[8, 8], [size - 8, size - 8]], { type: "Sphere" } as any).clipAngle(90);
    if (zoom.current !== 1) p.scale(p.scale() * zoom.current);
    return p.clipExtent([[0, 0], [size, size]]);
  };
  const draw = () => {
    const c = cv.current;
    if (!c || !land) return;
    const ctx = c.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size, size);
    const proj = project();
    const path = geoPath(proj, ctx);
    const [cx, cy] = proj.translate(), R = proj.scale();
    // the sphere, with a soft light from the upper left
    const g = ctx.createRadialGradient(cx - R * 0.35, cy - R * 0.4, R * 0.1, cx, cy, R);
    g.addColorStop(0, cssVar("--bg-3")); g.addColorStop(1, cssVar("--sea"));
    ctx.beginPath(); path({ type: "Sphere" } as any); ctx.fillStyle = g; ctx.fill();
    ctx.beginPath(); path(geoGraticule10()); ctx.strokeStyle = cssVar("--hair"); ctx.lineWidth = 0.5; ctx.stroke();
    ctx.beginPath(); path(land as any); ctx.fillStyle = cssVar("--land"); ctx.fill();
    ctx.beginPath(); path(borders as any); ctx.strokeStyle = cssVar("--land-line"); ctx.lineWidth = 0.5; ctx.stroke();
    ctx.beginPath(); path({ type: "Sphere" } as any); ctx.strokeStyle = cssVar("--rule"); ctx.lineWidth = 1; ctx.stroke();
    const center: [number, number] = [-rot.current[0], -rot.current[1]];
    const z = zoom.current, grow = Math.pow(z, 0.15);
    const out: { x: number; y: number; d: Dot }[] = [];
    const cache = new Map<string, string>();
    const col = (c: string) => { if (!cache.has(c)) cache.set(c, resolve(c)); return cache.get(c)!; };
    const ringC = cssVar("--bg");
    for (const d of sorted) {
      if (geoDistance([d.lon, d.lat], center) > Math.PI / 2 - 0.02) continue;
      const p = proj([d.lon, d.lat]);
      if (!p || p[0] < -10 || p[0] > size + 10 || p[1] < -10 || p[1] > size + 10) continue;
      // dots grow far more slowly than the map (zoom to the power 0.15), so a dense valley spreads apart as you zoom in
      out.push({ x: p[0], y: p[1], d: z === 1 ? d : { ...d, r: Math.min(10, d.r * grow) } });
    }
    for (const p of out) {
      ctx.beginPath(); ctx.arc(p.x, p.y, p.d.hollow ? Math.min(p.d.r, 2.5 * grow) : p.d.r, 0, Math.PI * 2);
      if (p.d.hollow) { ctx.lineWidth = 0.8; ctx.strokeStyle = col(p.d.color); ctx.globalAlpha = 0.8; ctx.stroke(); ctx.globalAlpha = 1; continue; }
      ctx.fillStyle = col(p.d.color); ctx.globalAlpha = 0.92; ctx.fill(); ctx.globalAlpha = 1;
      ctx.lineWidth = 0.6; ctx.strokeStyle = ringC; ctx.stroke();
      if (p.d.ring) { ctx.beginPath(); ctx.arc(p.x, p.y, p.d.r + 3, 0, Math.PI * 2); ctx.strokeStyle = cssVar("--ink"); ctx.lineWidth = 1.5; ctx.stroke(); }
    }
    if (z >= 1.8) drawLabels(ctx, out, z);
    placed.current = out;
  };
  /** Names for the bigger dots, biggest first, each placed beside its dot where it overlaps no other name or named
   *  dot; a name that fits nowhere is left out. The size needed to be named falls as the zoom rises. */
  const drawLabels = (ctx: CanvasRenderingContext2D, out: { x: number; y: number; d: Dot }[], z: number) => {
    const minR = 7.5 / Math.sqrt(z);
    const cand = out.filter((p) => p.d.label && p.d.r >= minR * Math.pow(z, 0.15)).sort((a, b) => b.d.r - a.d.r).slice(0, 400);
    const boxes: [number, number, number, number][] = cand.map((p) => [p.x - p.d.r, p.y - p.d.r, p.x + p.d.r, p.y + p.d.r]);
    const hit = (b: [number, number, number, number]) => boxes.some((o) => b[0] < o[2] && b[2] > o[0] && b[1] < o[3] && b[3] > o[1]);
    ctx.font = LABEL_FONT;
    ctx.lineJoin = "round";
    const ink = cssVar("--ink"), halo = cssVar("--bg");
    let n = 0;
    for (const p of cand) {
      if (n >= 120) break;
      const text = p.d.label!;
      let tw = widths.current.get(text);
      if (tw == null) { tw = ctx.measureText(text).width; widths.current.set(text, tw); }
      const r = p.d.r + 3, h = 13;
      const tries: [number, number][] = [[p.x + r, p.y - h / 2], [p.x - r - tw, p.y - h / 2], [p.x - tw / 2, p.y - r - h], [p.x - tw / 2, p.y + r]];
      for (const [x, y] of tries) {
        const b: [number, number, number, number] = [x - 1, y - 1, x + tw + 1, y + h + 1];
        // inside the canvas, and clear of the zoom buttons in the top right corner
        if (b[0] < 2 || b[2] > size - 2 || b[1] < 2 || b[3] > size - 2 || (b[2] > size - 56 && b[1] < 130)) continue;
        if (hit(b)) continue;
        boxes.push(b);
        ctx.lineWidth = 3; ctx.strokeStyle = halo; ctx.strokeText(text, x, y + 10);
        ctx.fillStyle = ink; ctx.fillText(text, x, y + 10);
        n++;
        break;
      }
    }
  };
  useEffect(() => { draw(); }, [land, size, theme, sorted, dpr]);
  useEffect(() => {
    if (!spin.current) return;
    let raf = 0, last = performance.now();
    const step = (now: number) => {
      if (!spin.current) return;
      rot.current = [rot.current[0] + (now - last) * 0.004, rot.current[1]];
      last = now;
      draw();
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [land, size, theme, sorted]);

  const clampLat = (v: number) => Math.max(-75, Math.min(75, v));
  /** Set the zoom, keeping the place under `at` (a canvas point) where it is; the centre when no point is given. */
  const zoomTo = (zz: number, at?: [number, number]) => {
    const z1 = Math.max(1, Math.min(ZOOM_MAX, zz));
    if (Math.abs(z1 - zoom.current) < 1e-6) return;
    spin.current = false;
    t.hide();
    const before = at ? project().invert!(at) : null;
    zoom.current = z1;
    const after = at ? project().invert!(at) : null;
    if (before && after && [...before, ...after].every(Number.isFinite)) {
      const dl = ((after[0] - before[0] + 540) % 360) - 180;
      rot.current = [rot.current[0] + dl, clampLat(rot.current[1] + (after[1] - before[1]))];
    }
    setZoomNow(z1);
    draw();
  };
  /** The buttons and keys: a smooth step, or a jump when the reader asked for less motion. */
  const stepZoom = (to: number) => {
    cancelAnimationFrame(anim.current);
    const z0 = zoom.current, z1 = Math.max(1, Math.min(ZOOM_MAX, to));
    if (reduce) { zoomTo(z1); return; }
    const t0 = performance.now();
    const tick = (now: number) => {
      const f = Math.min(1, (now - t0) / 220);
      zoomTo(z0 * Math.pow(z1 / z0, f));
      if (f < 1) anim.current = requestAnimationFrame(tick);
    };
    anim.current = requestAnimationFrame(tick);
  };
  const reset = () => {
    cancelAnimationFrame(anim.current);
    spin.current = false;
    zoom.current = 1; setZoomNow(1);
    rot.current = [-start[0], -start[1]];
    draw();
  };
  const localXY = (x: number, y: number): [number, number] => { const b = cv.current!.getBoundingClientRect(); return [x - b.left, y - b.top]; };
  // the wheel zooms only with Ctrl or Cmd (a trackpad pinch arrives as Ctrl and wheel); plain scrolling scrolls the
  // page and shows a hint. Safari's own pinch events are handled too, unless a touch pinch is already under way.
  useEffect(() => {
    const c = cv.current;
    if (!c) return;
    const wheel = (e: WheelEvent) => {
      if (!(e.ctrlKey || e.metaKey)) {
        setHint(true); clearTimeout(hintT.current); hintT.current = window.setTimeout(() => setHint(false), 1400);
        return;
      }
      e.preventDefault();
      setHint(false);
      const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
      zoomTo(zoom.current * Math.exp(-Math.max(-60, Math.min(60, dy)) * 0.01), localXY(e.clientX, e.clientY));
    };
    let g0 = 1;
    const gStart = (e: any) => { if (pointers.current.size) return; e.preventDefault(); g0 = zoom.current; };
    const gChange = (e: any) => { if (pointers.current.size) return; e.preventDefault(); zoomTo(g0 * e.scale, localXY(e.clientX, e.clientY)); };
    c.addEventListener("wheel", wheel, { passive: false });
    c.addEventListener("gesturestart", gStart as any);
    c.addEventListener("gesturechange", gChange as any);
    return () => { c.removeEventListener("wheel", wheel); c.removeEventListener("gesturestart", gStart as any); c.removeEventListener("gesturechange", gChange as any); clearTimeout(hintT.current); };
  }, [land, size]);

  const k = () => 90 / (size / 2) / zoom.current;
  const local = (e: PointerEvent) => localXY(e.clientX, e.clientY);
  const spread = () => { const [a, b] = [...pointers.current.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
  return (
    <div class="chart globe-wrap" ref={(n) => { (ref as any).current = n; (t.box as any).current = n; }} style={{ minHeight: `${size + 28}px` }} data-chart={label}>
      <div style={{ position: "relative", width: `${size}px`, height: `${size}px` }}>
        <canvas ref={cv} role="img" tabIndex={0} aria-label={`${label}. Drag or use the arrow keys to turn the globe; plus and minus zoom, 0 resets.`}
          onPointerDown={(e) => {
            spin.current = false;
            pointers.current.set(e.pointerId, local(e));
            if (pointers.current.size === 2) { drag.current = null; pinch.current = { d: spread(), z: zoom.current }; pinched.current = true; t.hide(); return; }
            if (e.button === 0 && pointers.current.size === 1) drag.current = { x: e.clientX, y: e.clientY, r: [...rot.current] as [number, number], moved: false };
          }}
          onPointerMove={(e) => {
            if (pointers.current.has(e.pointerId)) pointers.current.set(e.pointerId, local(e));
            if (pinch.current && pointers.current.size === 2) {
              const [a, b] = [...pointers.current.values()];
              zoomTo(pinch.current.z * spread() / Math.max(1, pinch.current.d), [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]);
              return;
            }
            const d = drag.current;
            if (d) {
              const dx = e.clientX - d.x, dy = e.clientY - d.y;
              if (!d.moved && Math.hypot(dx, dy) < 4) return;
              if (!d.moved) { d.moved = true; t.hide(); (e.currentTarget as Element).setPointerCapture(e.pointerId); }
              rot.current = [d.r[0] + dx * k(), clampLat(d.r[1] - dy * k())];
              requestAnimationFrame(draw);
              return;
            }
            const [x, y] = local(e);
            const hit = nearest(placed.current, x, y);
            if (hit) t.at(e.clientX, e.clientY, hit.d.tip); else t.hide();
            (e.currentTarget as HTMLElement).style.cursor = hit && onPick ? "pointer" : "grab";
          }}
          onPointerUp={(e) => {
            pointers.current.delete(e.pointerId);
            if (pointers.current.size < 2) pinch.current = null;
            const d = drag.current;
            drag.current = null;
            if (pinched.current) { if (!pointers.current.size) pinched.current = false; return; }
            if (d && !d.moved && onPick) { const [x, y] = local(e); const hit = nearest(placed.current, x, y); if (hit) onPick(hit.d.id); }
          }}
          onPointerCancel={(e) => { pointers.current.delete(e.pointerId); if (pointers.current.size < 2) pinch.current = null; if (!pointers.current.size) pinched.current = false; drag.current = null; }}
          onPointerLeave={() => { if (!drag.current) t.hide(); }}
          onKeyDown={(e) => {
            const s = (e.shiftKey ? 30 : 10) / zoom.current;
            const m: Record<string, [number, number]> = { ArrowLeft: [s, 0], ArrowRight: [-s, 0], ArrowUp: [0, -s], ArrowDown: [0, s] };
            if (m[e.key]) { e.preventDefault(); spin.current = false; rot.current = [rot.current[0] + m[e.key][0], clampLat(rot.current[1] + m[e.key][1])]; draw(); }
            else if (e.key === "+" || e.key === "=") { e.preventDefault(); stepZoom(zoom.current * 2); }
            else if (e.key === "-" || e.key === "_") { e.preventDefault(); stepZoom(zoom.current / 2); }
            else if (e.key === "0") { e.preventDefault(); reset(); }
          }} />
        <div class="globe-zoom">
          <button type="button" class="btn" aria-label="Zoom in" disabled={zoomNow >= ZOOM_MAX} onClick={() => stepZoom(zoom.current * 2)}>+</button>
          <button type="button" class="btn" aria-label="Zoom out" disabled={zoomNow <= 1} onClick={() => stepZoom(zoom.current / 2)}>−</button>
          <button type="button" class="btn reset" aria-label="Reset the globe" onClick={reset}>Reset</button>
        </div>
        {hint ? <div class="globe-hint" role="status">Hold {IS_MAC ? "⌘" : "Ctrl"} and scroll to zoom</div> : null}
      </div>
      <p class="tiny" style={{ margin: "6px 0 0", textAlign: "center" }}>Drag to spin. Pinch, or hold Ctrl or ⌘ and scroll, to zoom. Tap a dot to open that ski area.</p>
      {t.el}
    </div>
  );
}

/** A flat map with dots: fitted to the dots, or to a named view. Canvas, so thousands of dots stay quick. */
export function DotMap({ dots, label, onPick, h: hWant, view = "fit", land: landKind = "world", detail }: { dots: Dot[]; label: string; onPick?: (id: string) => void; h?: number; view?: "fit" | "world" | "na" | "us"; land?: "world" | "na"; detail?: string }) {
  const [world, setWorld] = useState<any>(null);
  const [na, setNa] = useState<any>(null);
  useEffect(() => { loadWorld().then(setWorld); if (landKind === "na" || view === "us") loadNA().then(setNa); }, [landKind, view]);
  const theme = useThemeTick();
  const [ref, w] = useWidth();
  const t = useTip();
  // the projection, and a height that fits the dots: the box is as tall as the map it draws
  const { proj, h } = useMemo(() => {
    const W = w || 800;
    const pts = { type: "MultiPoint", coordinates: dots.map((d) => [d.lon, d.lat]) } as any;
    if (view === "world") { const H = hWant ?? Math.round(W * 0.5); return { h: H, proj: geoEqualEarth().fitExtent([[4, 4], [W - 4, H - 4]], { type: "Sphere" } as any) }; }
    let p: any;
    if (view === "us") p = geoAlbersUsa();
    else if (view === "na") p = geoConicEqualArea().parallels([35, 55]).rotate([115, 0]);
    else {
      const [x0, x1] = extent(dots, (d) => d.lon) as [number, number];
      p = (x1 ?? 0) - (x0 ?? 0) > 150 ? geoEqualEarth() : geoMercator();
    }
    // one area, or a few in one valley, would fit to a single point: give the box at least a degree each way
    const [lo0, lo1] = extent(dots, (d) => d.lon) as [number, number], [la0, la1] = extent(dots, (d) => d.lat) as [number, number];
    const tiny = dots.length > 0 && lo1 - lo0 < 1 && la1 - la0 < 1;
    const box = tiny ? { type: "MultiPoint", coordinates: [[(lo0 + lo1) / 2 - 0.5, (la0 + la1) / 2 - 0.5], [(lo0 + lo1) / 2 + 0.5, (la0 + la1) / 2 + 0.5]] } : pts;
    // the US map shows the whole country, not only where the dots are
    const obj = view === "us" && na ? usLand(na) : dots.length ? box : ({ type: "Sphere" } as any);
    const m = 14;
    if (hWant) return { h: hWant, proj: p.fitExtent([[m, m], [W - m, hWant - m]], obj) };
    p.fitWidth(W - 2 * m, obj);
    const [[, y0], [, y1]] = geoPath(p).bounds(obj);
    let H = Math.round(y1 - y0 + 2 * m);
    const lo = 220, hi = Math.round(Math.min(620, W * 0.75));
    if (!Number.isFinite(H)) H = Math.round(W * 0.55);
    H = Math.max(lo, Math.min(hi, H));
    return { h: H, proj: p.fitExtent([[m, m], [W - m, H - m]], obj) };
  }, [w, dots, view, hWant, na]);
  const { ref: cv, dpr } = useCanvas(w || 1, h);
  const placed = useRef<{ x: number; y: number; d: Dot }[]>([]);
  // the country's finer outline, when the map shows a small enough part of the world
  const zoomed = useMemo(() => {
    if (view !== "fit" || !detail || !w || !proj.invert) return false;
    const a = proj.invert([0, 0]), b = proj.invert([w, h]);
    return !!a && !!b && [...a, ...b].every(Number.isFinite) && b[0] > a[0] && b[0] - a[0] < FINE_SPAN;
  }, [proj, w, h, view, detail]);
  const fine = useFineLand(zoomed ? detail! : null);
  useEffect(() => {
    const c = cv.current;
    if (!c || !world || !w || ((landKind === "na" || view === "us") && !na)) return;
    const ctx = c.getContext("2d")!;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    const land = feature(world, world.objects.countries) as any;
    const path = geoPath(proj, ctx);
    if (view === "us") {
      // Albers USA draws only the states (Alaska and Hawaii as insets), so the land is the states themselves
      const states = { type: "GeometryCollection", geometries: na.objects.regions.geometries.filter((g: any) => g.properties.iso2 === "US") };
      ctx.beginPath(); path(usLand(na)); ctx.fillStyle = cssVar("--land"); ctx.fill();
      ctx.beginPath(); path(mesh(na, states as any) as any); ctx.strokeStyle = cssVar("--land-line"); ctx.lineWidth = 0.6; ctx.stroke();
    } else {
      // on a zoomed-in Mercator, Antarctica's ring around the pole winds the other way and cancels the land's fill
      // (Australia drew as sea): leave it out of every view but the world
      // countries drawn from the finer outline are left out of the coarse one, borders included
      const fill = view === "world" ? land : { type: "FeatureCollection", features: land.features.filter((f: any) => f.properties?.iso2 !== "AQ" && !fine.has(f.properties?.iso2)) };
      ctx.beginPath(); path(fill); ctx.fillStyle = cssVar("--land"); ctx.fill();
      ctx.beginPath(); path(mesh(world, world.objects.countries, (a: any, b: any) => !fine.has(a.properties?.iso2) && !fine.has(b.properties?.iso2)) as any); ctx.strokeStyle = cssVar("--land-line"); ctx.lineWidth = 0.7; ctx.stroke();
      for (const t of fine.values()) {
        ctx.beginPath(); path(feature(t, t.objects.regions) as any); ctx.fillStyle = cssVar("--land"); ctx.fill();
        ctx.beginPath(); path(mesh(t, t.objects.regions, (a: any, b: any) => a !== b) as any); ctx.strokeStyle = cssVar("--land-line"); ctx.globalAlpha = 0.45; ctx.lineWidth = 0.5; ctx.stroke(); ctx.globalAlpha = 1;
        ctx.beginPath(); path(mesh(t, t.objects.regions, (a: any, b: any) => a === b) as any); ctx.strokeStyle = cssVar("--land-line"); ctx.lineWidth = 0.7; ctx.stroke();
      }
    }
    if (na && view !== "us") { ctx.beginPath(); path(mesh(na, na.objects.regions, (a: any, b: any) => a !== b) as any); ctx.strokeStyle = cssVar("--land-line"); ctx.lineWidth = 0.5; ctx.stroke(); }
    const out: { x: number; y: number; d: Dot }[] = [];
    const cache = new Map<string, string>();
    const col = (c: string) => { if (!cache.has(c)) cache.set(c, resolve(c)); return cache.get(c)!; };
    const ringC = cssVar("--bg");
    for (const d of [...dots].sort((a, b) => Number(!!b.hollow) - Number(!!a.hollow) || b.r - a.r)) {
      const p = proj([d.lon, d.lat]);
      if (!p || p[0] < -5 || p[0] > w + 5 || p[1] < -5 || p[1] > h + 5) continue;
      out.push({ x: p[0], y: p[1], d });
      ctx.beginPath(); ctx.arc(p[0], p[1], d.r, 0, Math.PI * 2);
      if (d.hollow) { ctx.lineWidth = 1; ctx.strokeStyle = col(d.color); ctx.stroke(); continue; }
      ctx.fillStyle = col(d.color); ctx.fill();
      ctx.lineWidth = 0.5; ctx.strokeStyle = ringC; ctx.stroke();
      if (d.ring) { ctx.beginPath(); ctx.arc(p[0], p[1], d.r + 3, 0, Math.PI * 2); ctx.strokeStyle = cssVar("--ink"); ctx.lineWidth = 1.5; ctx.stroke(); }
    }
    placed.current = out;
  }, [world, na, w, h, dots, theme, view, dpr, proj, fine]);
  const local = (e: PointerEvent) => { const b = cv.current!.getBoundingClientRect(); return [e.clientX - b.left, e.clientY - b.top]; };
  return (
    <div class="chart" ref={(n) => { (ref as any).current = n; (t.box as any).current = n; }} style={{ minHeight: `${h}px` }} data-chart={label}>
      <canvas ref={cv} role="img" aria-label={label} style={{ display: "block" }}
        onPointerMove={(e) => { const [x, y] = local(e); const hit = nearest(placed.current, x, y); if (hit) t.at(e.clientX, e.clientY, hit.d.tip); else t.hide(); (e.currentTarget as HTMLElement).style.cursor = hit && onPick ? "pointer" : "default"; }}
        onPointerLeave={t.hide}
        onClick={(e) => { if (!onPick) return; const [x, y] = local(e as any); const hit = nearest(placed.current, x, y); if (hit) onPick(hit.d.id); }} />
      {t.el}
    </div>
  );
}

/** The US states as land. A few polygons in the file wind the other way round, which on a sphere means "everything
 *  but this piece" and filled the whole frame: each of those is turned back. */
function usLand(na: any) {
  const fc = feature(na, { type: "GeometryCollection", geometries: na.objects.regions.geometries.filter((g: any) => g.properties.iso2 === "US") } as any) as any;
  const right = (poly: number[][][]) => (geoArea({ type: "Polygon", coordinates: poly } as any) > 2 * Math.PI ? poly.map((ring) => [...ring].reverse()) : poly);
  return { type: "FeatureCollection", features: fc.features.map((f: any) => ({ ...f, geometry: f.geometry.type === "Polygon" ? { ...f.geometry, coordinates: right(f.geometry.coordinates) } : { ...f.geometry, coordinates: f.geometry.coordinates.map(right) } })) } as any;
}

// ---- the fan chart ------------------------------------------------------------------------------------------------
export type ClimRow = { dos: number; p10?: number | null; p25?: number | null; p50?: number | null; p75?: number | null; p90?: number | null; min?: number | null; max?: number | null; min_season?: number | null; max_season?: number | null };
export type Pt = { dos: number; v: number | null };
/** This season's curve inside the history fan: p10 to p90 and p25 to p75 bands, the median, the record low and
 *  high, last season. Hover shows every value on that day. */
export function FanChart({ clim, now, last, unit, hemi = "north", label, h = 300, from = 61, to = 335, seasonLabel = "This season", lastLabel = "Last season", legend = true, provisionalFrom }: {
  clim: ClimRow[]; now: Pt[]; last?: Pt[]; unit: "cm" | "mm"; hemi?: "north" | "south"; label: string; h?: number; from?: number; to?: number; seasonLabel?: string; lastLabel?: string; legend?: boolean;
  /** The first day of this season that is provisional (filled from a forecast model until the reanalysis arrives): from it on the line is dashed. */
  provisionalFrom?: number | null;
}) {
  const [hover, setHover] = useState<number | null>(null);
  const c = clim.filter((r) => r.dos >= from && r.dos <= to).sort((a, b) => a.dos - b.dos);
  const n = now.filter((r) => r.dos >= from && r.dos <= to && ok(r.v)).sort((a, b) => a.dos - b.dos);
  const l = (last ?? []).filter((r) => r.dos >= from && r.dos <= to).sort((a, b) => a.dos - b.dos);
  const kind = unit === "cm" ? "depth" : "water";
  const u = unit === "cm" ? fmt.depth : fmt.water;
  // drawn in the reader's units, so the axis ticks fall on round inches or centimetres; the tooltips read the data
  const cu: ClimRow[] = c.map((r) => ({ ...r, p10: toU(kind, r.p10), p25: toU(kind, r.p25), p50: toU(kind, r.p50), p75: toU(kind, r.p75), p90: toU(kind, r.p90), min: toU(kind, r.min), max: toU(kind, r.max) }));
  const nu: Pt[] = n.map((r) => ({ dos: r.dos, v: toU(kind, r.v) }));
  const lu: Pt[] = l.map((r) => ({ dos: r.dos, v: toU(kind, r.v) }));
  const top = max([...cu.map((r) => r.max ?? r.p90 ?? 0), ...nu.map((r) => r.v ?? 0), ...lu.map((r) => r.v ?? 0), 1]) as number;
  return (
    <>
      <Frame h={h} label={label}>
        {(w, t) => {
          const m = { l: 44, r: 12, t: 22, b: 26 };
          const x = scaleLinear().domain([from, to]).range([m.l, w - m.r]);
          const y = scaleLinear().domain([0, top * 1.05]).nice(5).range([h - m.b, m.t]);
          const band = (lo: keyof ClimRow, hi: keyof ClimRow) => area<ClimRow>().defined((r) => ok(r[lo] as number) && ok(r[hi] as number)).x((r) => x(r.dos)).y0((r) => y(r[lo] as number)).y1((r) => y(r[hi] as number)).curve(curveMonotoneX)(cu) ?? "";
          const ln = (key: keyof ClimRow) => line<ClimRow>().defined((r) => ok(r[key] as number)).x((r) => x(r.dos)).y((r) => y(r[key] as number)).curve(curveMonotoneX)(cu) ?? "";
          const pl = (pts: Pt[]) => line<Pt>().defined((r) => ok(r.v)).x((r) => x(r.dos)).y((r) => y(r.v as number)).curve(curveLinear)(pts) ?? "";
          const ticks = monthTicks(from, to, hemi);
          const end = nu[nu.length - 1];
          const hv = hover != null ? { n: nu.find((r) => r.dos === hover) } : null;
          const onMove = (e: MouseEvent) => {
            const b = (e.currentTarget as SVGElement).getBoundingClientRect();
            const d = Math.round(x.invert(e.clientX - b.left));
            if (d < from || d > to) return;
            setHover(d);
            const cc = c.find((r) => r.dos === d), nn = n.find((r) => r.dos === d), ll = l.find((r) => r.dos === d);
            t.at(e.clientX, e.clientY, <div><b>{dosLabel(d, hemi)}</b>
              {nn ? <div>{seasonLabel}: <b>{u(nn.v)}</b>{ok(provisionalFrom) && d >= provisionalFrom ? " (provisional)" : ""}</div> : null}
              {ll && ok(ll.v) ? <div>{lastLabel}: {u(ll.v)}</div> : null}
              {cc ? <div class="t">Normal (median) {u(cc.p50)}; half of winters between {u(cc.p25)} and {u(cc.p75)}; 8 in 10 between {u(cc.p10)} and {u(cc.p90)}</div> : null}
              {cc && ok(cc.max) ? <div class="t">Record high {u(cc.max)}{cc.max_season ? ` (${fmt.season(cc.max_season)})` : ""}</div> : null}</div>);
          };
          return (
            <svg width={w} height={h} onMouseMove={onMove} onMouseLeave={() => { setHover(null); t.hide(); }} role="img" aria-label={label}>
              <g class="grid">{y.ticks(5).map((v) => <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} />)}</g>
              {y.ticks(5).map((v) => <text x={m.l - 6} y={y(v) + 4} text-anchor="end">{num(kind, v)}</text>)}
              <text x={m.l - 6} y={10} text-anchor="end">{unitOf(kind)}</text>
              {ticks.map((tk) => <text x={x(tk.dos)} y={h - 8} text-anchor="middle">{tk.label}</text>)}
              <path d={band("p10", "p90")} style={{ fill: "var(--band-1)" }} />
              <path d={band("p25", "p75")} style={{ fill: "var(--band-2)" }} />
              <path d={ln("max")} style={{ fill: "none", stroke: "var(--ink-4)" }} stroke-width={1} stroke-dasharray="2 3" />
              <path d={ln("min")} style={{ fill: "none", stroke: "var(--ink-4)" }} stroke-width={1} stroke-dasharray="2 3" />
              <path d={ln("p50")} style={{ fill: "none", stroke: "var(--median)" }} stroke-width={1.4} stroke-dasharray="5 4" />
              {lu.length ? <path d={pl(lu)} style={{ fill: "none", stroke: "var(--last)" }} stroke-width={1.5} /> : null}
              {ok(provisionalFrom) ? <>
                <path d={pl(nu.filter((r) => r.dos < provisionalFrom))} style={{ fill: "none", stroke: "var(--this)" }} stroke-width={3} stroke-linejoin="round" />
                <path d={pl(nu.filter((r) => r.dos >= provisionalFrom - 1))} style={{ fill: "none", stroke: "var(--this)", opacity: 0.75 }} stroke-width={2.2} stroke-dasharray="4 3" />
              </> : <path d={pl(nu)} style={{ fill: "none", stroke: "var(--this)" }} stroke-width={3} stroke-linejoin="round" />}
              {end ? <circle cx={x(end.dos)} cy={y(end.v as number)} r={4.5} style={{ fill: "var(--this)", stroke: "var(--bg)" }} stroke-width={2} /> : null}
              {hover != null ? <line x1={x(hover)} x2={x(hover)} y1={m.t} y2={h - m.b} style={{ stroke: "var(--ink-3)" }} stroke-width={1} /> : null}
              {hv?.n ? <circle cx={x(hover!)} cy={y(hv.n.v as number)} r={3.5} style={{ fill: "var(--this)" }} /> : null}
            </svg>
          );
        }}
      </Frame>
      {legend ? <FanLegend seasonLabel={seasonLabel} lastLabel={last && last.length ? lastLabel : undefined} provisional={ok(provisionalFrom)} /> : null}
    </>
  );
}

export function FanLegend({ seasonLabel, lastLabel, provisional }: { seasonLabel: string; lastLabel?: string; provisional?: boolean }) {
  return (
    <>
      <Legend items={[
        { color: "var(--this)", label: seasonLabel, kind: "line" },
        ...(provisional ? [{ color: "var(--this)", label: "Provisional days, from ECMWF's forecast model until the reanalysis arrives", kind: "dash" as const }] : []),
        ...(lastLabel ? [{ color: "var(--last)", label: lastLabel, kind: "line" as const }] : []),
        { color: "var(--median)", label: "Normal (1991-2020 median)", kind: "dash" },
        { color: "var(--band-2)", label: "Middle half of winters" },
        { color: "var(--band-1)", label: "8 in 10 winters" },
        { color: "var(--ink-4)", label: "Record low and high", kind: "dash" },
      ]} />
    </>
  );
}

// ---- heat strip -------------------------------------------------------------------------------------------------
export type HeatCell = { row: number; col: number; v: number | null; tip: ComponentChildren };
/** Rows of seasons by columns of weeks, coloured on the diverging ramp; the newest season sits on top. */
export function HeatStrip({ cells, rows, cols, colLabel, color, label, cellH = 7, highlight }: { cells: HeatCell[]; rows: number[]; cols: number[]; colLabel: (c: number) => string | null; color: (v: number | null) => string; label: string; cellH?: number; highlight?: number }) {
  const ordered = [...rows].sort((a, b) => b - a);
  const h = ordered.length * cellH + 40;
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: 44, r: 6, t: 4, b: 24 };
        const x = scaleBand<number>().domain(cols).range([m.l, w - m.r]).paddingInner(0.04);
        const y = scaleBand<number>().domain(ordered).range([m.t, m.t + ordered.length * cellH]).paddingInner(0.12);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            {cells.map((c) => {
              const xx = x(c.col), yy = y(c.row);
              if (xx == null || yy == null) return null;
              return <rect x={xx} y={yy} width={x.bandwidth()} height={y.bandwidth()} style={{ fill: color(c.v) }} {...mark(t, c.tip, `${c.row} week ${c.col}`)} />;
            })}
            {ordered.filter((r) => r % 10 === 0 || r === highlight).map((r) => <text x={m.l - 6} y={(y(r) ?? 0) + y.bandwidth() / 2 + 4} text-anchor="end" class={r === highlight ? "strong" : ""}>{r === highlight ? fmt.season(r) : r}</text>)}
            {highlight != null && y(highlight) != null ? <rect x={m.l - 2} y={(y(highlight) ?? 0) - 1.5} width={w - m.l - m.r + 4} height={y.bandwidth() + 3} style={{ fill: "none", stroke: "var(--ink)" }} stroke-width={1.2} rx={2} /> : null}
            {cols.map((c) => { const lb = colLabel(c); return lb ? <text x={(x(c) ?? 0) + x.bandwidth() / 2} y={h - 8} text-anchor="middle">{lb}</text> : null; })}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- snow stripes -----------------------------------------------------------------------------------------------
export type Stripe = { season: number; on: number | null; off: number | null; peak: number | null; complete?: boolean; tip: ComponentChildren };
/** One bar per season from the day snow settled to melt-out, coloured by that season's peak. */
export function SnowStripes({ rows, edges, label, hemi = "north", h = 220 }: { rows: Stripe[]; edges: number[]; label: string; hemi?: "north" | "south"; h?: number }) {
  const seasons = rows.map((r) => r.season);
  const [s0, s1] = [min(seasons) ?? 0, max(seasons) ?? 0];
  const all: number[] = [];
  for (let s = s0; s <= s1; s++) all.push(s);
  const lo = Math.max(30, (min(rows, (r) => r.on ?? 999) ?? 60) - 10), hi = Math.min(364, (max(rows, (r) => r.off ?? 0) ?? 330) + 10);
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: 36, r: 6, t: 6, b: 22 };
        const x = scaleBand<number>().domain(all).range([m.l, w - m.r]).paddingInner(0.12);
        const y = scaleLinear().domain([lo, hi]).range([m.t, h - m.b]);
        const ticks = monthTicks(lo, hi, hemi);
        // season labels on round years
        const need = all.length / Math.max(2, Math.floor((w - m.l) / 60)), step = [1, 2, 5, 10, 20, 50].find((v) => v >= need) ?? 50;
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            <g class="grid">{ticks.map((tk) => <line x1={m.l} x2={w - m.r} y1={y(tk.dos)} y2={y(tk.dos)} />)}</g>
            {ticks.map((tk) => <text x={m.l - 5} y={y(tk.dos) + 4} text-anchor="end">{tk.label}</text>)}
            {rows.map((r) => ok(r.on) && ok(r.off) ? <rect x={x(r.season)} width={x.bandwidth()} y={y(r.on)} height={Math.max(1, y(r.off) - y(r.on))} rx={Math.min(2, x.bandwidth() / 2)}
              style={{ fill: seqColor(r.peak, edges) }} {...mark(t, r.tip, fmt.season(r.season))} /> : null)}
            {all.filter((s) => s % step === 0).map((s) => <text x={(x(s) ?? 0) + x.bandwidth() / 2} y={h - 6} text-anchor="middle">{s}</text>)}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- the year clock -----------------------------------------------------------------------------------------------
export type ClockRing = { name: string; values: { doy: number; v: number | null }[] };
/** A year as a clock: one ring per hemisphere, each day shaded by the share of ski areas with a skiable base. The
 *  hand points at today. */
export function YearClock({ rings, today, label, size: want = 360 }: { rings: ClockRing[]; today: Date; label: string; size?: number }) {
  return (
    <Frame h={Math.min(want, 360)} label={label}>
      {(w, t) => {
        const size = Math.min(w, want);
        const R = size / 2 - 26, inner = R * 0.36, ringW = (R - inner) / rings.length;
        const ang = (doy: number) => (doy / 365) * Math.PI * 2;
        const startOfYear = Date.UTC(today.getUTCFullYear(), 0, 1);
        const tdoy = Math.floor((today.getTime() - startOfYear) / 86400000);
        const a = ang(tdoy);
        const months = Array.from({ length: 12 }, (_, i) => ({ i, doy: Math.floor((Date.UTC(2001, i, 1) - Date.UTC(2001, 0, 1)) / 86400000) }));
        return (
          <svg width={size} height={size} role="img" aria-label={label} style={{ margin: "0 auto" }}>
            <g transform={`translate(${size / 2},${size / 2})`}>
              {rings.map((ring, ri) => {
                const r0 = inner + ri * ringW + 1, r1 = inner + (ri + 1) * ringW - 1;
                const byDay = new Map(ring.values.map((v) => [v.doy, v.v]));
                return <g>
                  {Array.from({ length: 73 }, (_, k) => {
                    const d = k * 5;
                    const vals = [0, 1, 2, 3, 4].map((j) => byDay.get(d + j)).filter(ok) as number[];
                    const v = vals.length ? vals.reduce((s, x) => s + x, 0) / vals.length : null;
                    const p = arc()({ innerRadius: r0, outerRadius: r1, startAngle: ang(d), endAngle: ang(d + 5) + 0.004 } as any) ?? "";
                    return <path d={p} style={{ fill: seqColor(v, [0.02, 0.1, 0.25, 0.45, 0.65]) }}
                      {...mark(t, <div><b>{ring.name}</b><div>{fmt.day(new Date(Date.UTC(2001, 0, 1 + d)))}: {ok(v) ? `${fmt.pct(v)} of ski areas usually have ${th("depth", 30)} or more` : "no data"}</div></div>, `${ring.name} ${d}`)} />;
                  })}
                  <text x={4} y={-(r0 + r1) / 2 + 4} class="lbl halo" style={{ fontSize: "11px" }}>{ring.name}</text>
                </g>;
              })}
              {months.map((mo) => {
                const aa = ang(mo.doy) - Math.PI / 2;
                return <g>
                  <line x1={Math.cos(aa) * (inner - 4)} y1={Math.sin(aa) * (inner - 4)} x2={Math.cos(aa) * (R + 4)} y2={Math.sin(aa) * (R + 4)} style={{ stroke: "var(--bg)" }} stroke-width={1} />
                  <text x={Math.cos(ang(mo.doy + 15) - Math.PI / 2) * (R + 14)} y={Math.sin(ang(mo.doy + 15) - Math.PI / 2) * (R + 14) + 4} text-anchor="middle">{["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"][mo.i]}</text>
                </g>;
              })}
              <line x1={0} y1={0} x2={Math.sin(a) * (R + 6)} y2={-Math.cos(a) * (R + 6)} style={{ stroke: "var(--ink)" }} stroke-width={2.2} stroke-linecap="round" />
              <circle r={4} style={{ fill: "var(--ink)" }} />
              <text x={0} y={inner * 0.55} text-anchor="middle" class="strong" style={{ fontSize: "12px" }}>you are here</text>
              <text x={0} y={inner * 0.55 + 15} text-anchor="middle" style={{ fontSize: "12px" }}>{fmt.day(today)}</text>
            </g>
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- aspect rose --------------------------------------------------------------------------------------------------
const DIRS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const DIR_NAMES = ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"];
/** Which way the runs face: eight petals, each the share of run length facing that way. */
export function AspectRose({ shares, label, size = 200 }: { shares: (number | null)[]; label: string; size?: number }) {
  const top = Math.max(0.01, ...(shares.filter(ok) as number[]));
  return (
    <Frame h={size} label={label}>
      {(w, t) => {
        const s = Math.min(w, size), R = s / 2 - 22;
        const r = scaleSqrt().domain([0, top]).range([0, R]);
        return (
          <svg width={s} height={s} role="img" aria-label={label}>
            <g transform={`translate(${s / 2},${s / 2})`}>
              {[0.33, 0.66, 1].map((k) => <circle r={R * k} style={{ fill: "none", stroke: "var(--hair)" }} />)}
              {shares.map((v, i) => {
                const a0 = ((i - 0.42) / 8) * Math.PI * 2, a1 = ((i + 0.42) / 8) * Math.PI * 2;
                const p = arc()({ innerRadius: 0, outerRadius: r(v ?? 0), startAngle: a0, endAngle: a1 } as any) ?? "";
                return <path d={p} style={{ fill: i === 0 || i === 1 || i === 7 ? "var(--more-2)" : "var(--seq-3)" }} {...mark(t, <div><b>Facing {DIR_NAMES[i]}</b><div>{fmt.pct(v)} of run length</div></div>, `${DIRS[i]} ${fmt.pct(v)}`)} />;
              })}
              {DIRS.map((d, i) => { const a = (i / 8) * Math.PI * 2; return <text x={Math.sin(a) * (R + 12)} y={-Math.cos(a) * (R + 12) + 4} text-anchor="middle" class={i === 0 ? "strong" : ""}>{d}</text>; })}
            </g>
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- elevation profile ------------------------------------------------------------------------------------------
/** A run from top to bottom: elevation against distance, with the steepest stretch marked. */
export function Profile({ pts, label, h = 150, color = "var(--accent)", yDomain, dMax }: { pts: { d: number; e: number }[]; label: string; h?: number; color?: string; yDomain?: [number, number];
  /** The length the x axis spans, in metres: given the same for two profiles side by side, both are drawn on one scale. */
  dMax?: number }) {
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: 44, r: 8, t: 18, b: 22 };
        // drawn in the reader's units: heights in feet or metres; distance along the run in feet, or miles once the
        // run passes a mile, or metres and kilometres
        const us = units() === "us";
        const dmaxM = dMax ?? max(pts, (p) => p.d) ?? 1;
        const miles = us && dmaxM >= 1609.344;
        const dx = (d: number) => (us ? (miles ? d / 1609.344 : toU("elev", d)) : d);
        const dl = (v: number) => (us ? (miles ? `${+v.toFixed(2)} mi` : `${fmt.int(v)} ft`) : v >= 1000 ? `${(v / 1000).toFixed(1)} km` : `${v} m`);
        const pu = pts.map((p) => ({ d: dx(p.d), e: toU("elev", p.e) }));
        const dmax = dx(dmaxM);
        const [e0, e1] = yDomain ? [toU("elev", yDomain[0]), toU("elev", yDomain[1])] : [min(pu, (p) => p.e) ?? 0, max(pu, (p) => p.e) ?? 1];
        const pad = toU("elev", 20);
        const x = scaleLinear().domain([0, dmax]).range([m.l, w - m.r]);
        const y = scaleLinear().domain([e0 - pad, e1 + pad]).nice().range([h - m.b, m.t]);
        const ar = area<{ d: number; e: number }>().x((p) => x(p.d)).y0(h - m.b).y1((p) => y(p.e))(pu) ?? "";
        const ln = line<{ d: number; e: number }>().x((p) => x(p.d)).y((p) => y(p.e))(pu) ?? "";
        return (
          <svg width={w} height={h} role="img" aria-label={label}
            onMouseMove={(e) => {
              const b = (e.currentTarget as SVGElement).getBoundingClientRect();
              const d = x.invert(e.clientX - b.left);
              let best = pts[0];
              for (const p of pts) if (Math.abs(dx(p.d) - d) < Math.abs(dx(best.d) - d)) best = p;
              if (best) t.at(e.clientX, e.clientY, <div>{fmt.elev(best.d)} along the run<div><b>{fmt.elev(best.e)}</b> above sea level</div></div>);
            }} onMouseLeave={t.hide}>
            <g class="grid">{y.ticks(3).map((v) => <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} />)}</g>
            {y.ticks(3).map((v) => <text x={m.l - 5} y={y(v) + 4} text-anchor="end">{fmt.int(v)}</text>)}
            <text x={m.l - 5} y={9} text-anchor="end">{unitOf("elev")}</text>
            <path d={ar} style={{ fill: color, opacity: 0.18 }} />
            <path d={ln} style={{ fill: "none", stroke: color }} stroke-width={2} />
            {x.ticks(4).filter((v) => x(v) <= w - m.r - 18).map((v) => <text x={x(v)} y={h - 6} text-anchor="middle">{dl(v)}</text>)}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- base to summit -------------------------------------------------------------------------------------------------
export type Span = { id: string; name: string; base: number | null; summit: number | null; color?: string; ticks?: { e: number; label: string }[]; tip: ComponentChildren; go?: () => void };
/** Areas as vertical bars from base to summit on one shared elevation axis, with optional station ticks and a line
 *  (such as the snow line). */
export function BaseSummit({ spans, label, h = 280, line: hline, yDomain }: { spans: Span[]; label: string; h?: number; line?: { e: number; label: string } | null; yDomain?: [number, number] }) {
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: 48, r: 8, t: 24, b: spans.length > 6 ? 8 : 40 };
        // heights are drawn in the reader's units, so the ticks fall on round feet or metres
        const lo = toU("elev", yDomain?.[0] ?? (min(spans, (s) => s.base ?? Infinity) ?? 0));
        const hi = toU("elev", yDomain?.[1] ?? (max(spans, (s) => s.summit ?? 0) ?? 1000));
        const pad = toU("elev", 150);
        const yu = scaleLinear().domain([Math.max(0, lo - pad), hi + pad]).nice().range([h - m.b, m.t]);
        const y = (v: number) => yu(toU("elev", v));
        const x = scaleBand<string>().domain(spans.map((s) => s.id)).range([m.l, w - m.r]).padding(spans.length > 6 ? 0.25 : 0.5);
        const bw = Math.min(x.bandwidth(), 56);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            <g class="grid">{yu.ticks(5).map((v) => <line x1={m.l} x2={w - m.r} y1={yu(v)} y2={yu(v)} />)}</g>
            {yu.ticks(5).map((v) => <text x={m.l - 6} y={yu(v) + 4} text-anchor="end">{fmt.int(v)}</text>)}
            <text x={m.l - 6} y={10} text-anchor="end">{unitOf("elev")}</text>
            {hline ? <g><line x1={m.l} x2={w - m.r} y1={y(hline.e)} y2={y(hline.e)} style={{ stroke: "var(--less-2)" }} stroke-width={1.5} stroke-dasharray="6 4" />
              <text x={w - m.r} y={y(hline.e) - 5} text-anchor="end" class="lbl halo">{hline.label}</text></g> : null}
            {spans.map((s) => {
              if (!ok(s.base) || !ok(s.summit)) return null;
              const cx = (x(s.id) ?? 0) + x.bandwidth() / 2;
              return <g>
                <rect x={cx - bw / 2} y={y(s.summit)} width={bw} height={Math.max(2, y(s.base) - y(s.summit))} rx={3} style={{ fill: s.color ?? "var(--seq-3)" }} {...mark(t, s.tip, s.name, s.go)} />
                {(s.ticks ?? []).map((tk) => <g><line x1={cx - bw / 2 - 6} x2={cx + bw / 2 + 6} y1={y(tk.e)} y2={y(tk.e)} style={{ stroke: "var(--ink)" }} stroke-width={1.5} />
                  <text x={cx + bw / 2 + 8} y={y(tk.e) + 4} class="lbl halo">{tk.label}</text></g>)}
                {spans.length <= 6 ? <text x={cx} y={h - m.b + 16} text-anchor="middle" class="lbl">{s.name.length > 22 ? s.name.slice(0, 21) + "…" : s.name}</text> : null}
              </g>;
            })}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- week calendar ------------------------------------------------------------------------------------------------
/** The season as weeks: one row per measure, each week shaded by its chance, with the chance written in the cell
 *  when it fits. */
export function WeekCalendar({ rows, weeks, label, hemi = "north", todayWeek }: { rows: { name: string; values: Map<number, number | null>; edges: number[] }[]; weeks: number[]; label: string; hemi?: "north" | "south"; todayWeek?: number }) {
  const rowH = 30;
  const h = rows.length * (rowH + 22) + 26;
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: 4, r: 4 };
        const x = scaleBand<number>().domain(weeks).range([m.l, w - m.r]).paddingInner(0.08);
        // a week holding the 1st of a month carries that month's name
        const firstIn = (wk: number) => { for (let k = 0; k < 7; k++) { const d = dosLabel(wk * 7 + k, hemi); if (d.startsWith("1 ")) return d.split(" ")[1]; } return null; };
        const ticks = weeks.filter((wk) => firstIn(wk) != null);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            {rows.map((r, ri) => {
              const y0 = ri * (rowH + 22) + 16;
              return <g>
                <text x={m.l} y={y0 - 4} class="lbl">{r.name}</text>
                {weeks.map((wk) => {
                  const v = r.values.get(wk);
                  const xx = x(wk) ?? 0;
                  return <g>
                    <rect x={xx} y={y0} width={x.bandwidth()} height={rowH} rx={2} style={{ fill: seqColor(v, r.edges), stroke: wk === todayWeek ? "var(--ink)" : "none" }} stroke-width={1.5}
                      {...mark(t, <div><b>Week of {dosLabel(wk * 7, hemi)}</b><div>{ok(v) ? `${fmt.pct(v)} chance` : "not enough years"}</div><div class="t">{r.name}</div></div>, `${r.name} week of ${dosLabel(wk * 7, hemi)}`)} />
                    {x.bandwidth() > 26 && ok(v) ? <text x={xx + x.bandwidth() / 2} y={y0 + rowH / 2 + 4} text-anchor="middle" style={{ fill: (v ?? 0) >= r.edges[2] ? "var(--bg)" : "var(--ink)", fontSize: "11px", pointerEvents: "none" }}>{Math.round((v ?? 0) * 100)}</text> : null}
                  </g>;
                })}
              </g>;
            })}
            {ticks.map((wk) => <text x={(x(wk) ?? 0)} y={h - 4}>{firstIn(wk)}</text>)}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- ranked dot plot ------------------------------------------------------------------------------------------------
export type RankRow = { key: string; name: string; sub?: string; v: number | null; v2?: number | null; color2?: string; lo?: number | null; hi?: number | null; color?: string; text?: string; tip: ComponentChildren; go?: () => void; muted?: boolean };
/** Names ranked by one value: a dot on a shared axis (and a whisker when a range is given). */
export function RankedDots({ rows, label, vfmt = fmt.int, axisLabel, zero = true, rowH = 26, nameW = 170, ref: refLine, barW = 3, top }: { top?: number; rows: RankRow[]; label: string; vfmt?: (n: number) => string; axisLabel?: string; zero?: boolean; rowH?: number; nameW?: number; ref?: { v: number; label: string }; barW?: number }) {
  const h = rows.length * rowH + 30;
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const nw = Math.min(nameW, w * 0.42);
        const m = { l: nw + 8, r: 64, t: 4, b: 24 };
        const vals = rows.flatMap((r) => [r.v, r.v2, r.lo, r.hi]).filter(ok) as number[];
        const lo = zero ? Math.min(0, min(vals) ?? 0) : (min(vals) ?? 0), hi = Math.max(max(vals) ?? 1, top ?? -Infinity);
        const x = scaleLinear().domain([lo, hi === lo ? lo + 1 : hi]).nice().range([m.l, w - m.r]);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            <g class="grid">{x.ticks(w < 420 ? 2 : w < 520 ? 3 : 4).map((v) => <line x1={x(v)} x2={x(v)} y1={m.t} y2={h - m.b} />)}</g>
            {x.ticks(w < 420 ? 2 : w < 520 ? 3 : 4).map((v, i, all) => <text x={x(v)} y={h - 6} text-anchor="middle">{vfmt(v)}{axisLabel && i === all.length - 1 && (w >= 480 || axisLabel.length <= 6) ? ` ${axisLabel}` : ""}</text>)}
            {refLine ? <g><line x1={x(refLine.v)} x2={x(refLine.v)} y1={m.t} y2={h - m.b} style={{ stroke: "var(--ink-3)" }} stroke-dasharray="4 3" /></g> : null}
            {rows.map((r, i) => {
              const cy = m.t + i * rowH + rowH / 2;
              const nm = r.name.length * 6.6 > nw ? r.name.slice(0, Math.floor(nw / 6.6) - 1) + "…" : r.name;
              return <g {...mark(t, r.tip, `${r.name} ${ok(r.v) ? vfmt(r.v) : ""}`, r.go)}>
                <rect x={0} y={cy - rowH / 2} width={w} height={rowH} style={{ fill: "transparent" }} />
                <text x={0} y={cy + 4} class="lbl">{nm}</text>
                <line x1={m.l} x2={w - m.r} y1={cy} y2={cy} style={{ stroke: "var(--hair)" }} />
                {ok(r.lo) && ok(r.hi) ? <line x1={x(r.lo)} x2={x(r.hi)} y1={cy} y2={cy} style={{ stroke: r.color ?? "var(--accent)", opacity: barW > 3 ? 0.9 : 0.45 }} stroke-width={barW} stroke-linecap={barW > 3 ? "butt" : "round"} /> : null}
                {ok(r.v) && ok(r.v2) ? <line x1={x(r.v)} x2={x(r.v2)} y1={cy} y2={cy} style={{ stroke: "var(--ink-4)" }} stroke-width={2} /> : null}
                {ok(r.v2) ? <circle cx={x(r.v2)} cy={cy} r={5.5} style={{ fill: r.color2 ?? "var(--less-2)", stroke: "var(--bg)", opacity: r.muted ? 0.35 : 1 }} stroke-width={1.5} /> : null}
                {ok(r.v) ? <circle cx={x(r.v)} cy={cy} r={5.5} style={{ fill: r.color ?? "var(--accent)", stroke: "var(--bg)", opacity: r.muted ? 0.35 : 1 }} stroke-width={1.5} /> : null}
                {ok(r.v) || r.text ? <text x={x(Math.max(r.v ?? -Infinity, r.hi ?? -Infinity)) + 9} y={cy + 4} class="lbl">{r.text ?? vfmt(r.v as number)}</text> : null}
              </g>;
            })}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- lines over years -----------------------------------------------------------------------------------------------
export type Series = { key: string; name: string; color: string; pts: { x: number; y: number | null }[]; width?: number; dash?: string; end?: string };
/** A few series over years (or any number line) on one axis, with a legend and a hover readout. A series with `end`
 *  is also named at its last point, where there is room; a series of a dozen points or fewer shows each point. */
export function Lines({ series, label, h = 240, yfmt = fmt.int, xfmt = (v: number) => String(v), from0 = true, yLabel, gap, endRoom }: { series: Series[]; label: string; h?: number; yfmt?: (n: number) => string; xfmt?: (n: number) => string; from0?: boolean; yLabel?: string; gap?: number;
  /** Room kept at the right for the end names, in characters: two charts stacked on one x axis give the same. */
  endRoom?: number }) {
  // with gap set, points further apart than gap on x are not joined (a missing year stays a break)
  if (gap != null) series = series.map((s) => { const pts: { x: number; y: number | null }[] = []; const sorted = [...s.pts].sort((a, b) => a.x - b.x); sorted.forEach((p, i) => { if (i && p.x - sorted[i - 1].x > gap) pts.push({ x: (p.x + sorted[i - 1].x) / 2, y: null }); pts.push(p); }); return { ...s, pts }; });
  const [hx, setHx] = useState<number | null>(null);
  const xs = series.flatMap((s) => s.pts.filter((p) => ok(p.y)).map((p) => p.x));
  const ys = series.flatMap((s) => s.pts.map((p) => p.y)).filter(ok) as number[];
  const real = (s: Series) => s.pts.filter((p) => ok(p.y)) as { x: number; y: number }[];
  return (
    <>
      <Frame h={h} label={label}>
        {(w, t) => {
          const mt = 24, mb = 24;
          const y = scaleLinear().domain([from0 ? Math.min(0, min(ys) ?? 0) : (min(ys) ?? 0), max(ys) ?? 1]).nice(4).range([h - mb, mt]);
          const all = [...new Set(xs)].sort((a, b) => a - b);
          // names at the line ends. Those that end at the right edge are kept apart; when that would pull one away
          // from its line, the legend alone names them and the chart takes the room back
          const xEnd = all[all.length - 1];
          let ends = (w >= 560 ? series.filter((s) => s.end && real(s).length) : []).map((s) => { const p = real(s)[real(s).length - 1]; return { s, p, ly: y(p.y) }; }).sort((a, b) => a.ly - b.ly);
          const edge = ends.filter((e) => e.p.x === xEnd);
          for (let i = 1; i < edge.length; i++) if (edge[i].ly - edge[i - 1].ly < 14) edge[i].ly = edge[i - 1].ly + 14;
          if (edge.some((e) => Math.abs(e.ly - y(e.p.y)) > 16)) ends = [];
          const endW = ends.length ? Math.min(200, Math.max(endRoom ?? 0, max(ends.map((e) => e.s.end!.length)) ?? 0) * 6.6 + 24) : 0;
          const m = { l: 48, r: 12 + endW, t: mt, b: mb };
          const x = scaleLinear().domain(extent(xs) as [number, number]).range([m.l, w - m.r]);
          // a tick sits only on a value the axis has: each one when they are few (decades), whole numbers otherwise
          const room = Math.max(2, Math.floor((w - m.l - m.r) / 90));
          const every = Math.ceil(all.length / room);
          const xt = all.length <= 12 ? all.filter((_, i) => (all.length - 1 - i) % every === 0) : x.ticks(room).filter((v) => Number.isInteger(v));
          return (
            <svg width={w} height={h} role="img" aria-label={label}
              onMouseMove={(e) => {
                const b = (e.currentTarget as SVGElement).getBoundingClientRect();
                const v = x.invert(e.clientX - b.left);
                let best = all[0];
                for (const a of all) if (Math.abs(a - v) < Math.abs(best - v)) best = a;
                setHx(best);
                t.at(e.clientX, e.clientY, <div><b>{xfmt(best)}</b>{series.map((s) => { const p = s.pts.find((q) => q.x === best); return p && ok(p.y) ? <div><span class="sw" style={{ background: s.color }} /> <b>{yfmt(p.y)}</b> <span class="t">{s.name}</span></div> : null; })}</div>);
              }} onMouseLeave={() => { setHx(null); t.hide(); }}>
              <g class="grid">{y.ticks(4).map((v) => <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} />)}</g>
              {y.ticks(4).map((v) => <text x={m.l - 6} y={y(v) + 4} text-anchor="end">{yfmt(v)}</text>)}
              {yLabel ? <text x={4} y={10} text-anchor="start">{yLabel}</text> : null}
              {xt.map((v) => <text x={x(v)} y={h - 6} text-anchor="middle">{xfmt(v)}</text>)}
              {hx != null ? <line x1={x(hx)} x2={x(hx)} y1={m.t} y2={h - m.b} style={{ stroke: "var(--ink-4)" }} /> : null}
              {series.map((s) => <path d={line<{ x: number; y: number | null }>().defined((p) => ok(p.y)).x((p) => x(p.x)).y((p) => y(p.y as number))(s.pts) ?? ""}
                style={{ fill: "none", stroke: s.color }} stroke-width={s.width ?? 2} stroke-dasharray={s.dash} stroke-linejoin="round" stroke-linecap="round" />)}
              {series.filter((s) => !s.dash && real(s).length >= 3 && real(s).length <= 12).map((s) => real(s).map((p) => <circle cx={x(p.x)} cy={y(p.y)} r={3.5} style={{ fill: s.color, stroke: "var(--bg)" }} stroke-width={2} />))}
              {ends.map((e) => <g>
                <circle cx={x(e.p.x)} cy={y(e.p.y)} r={4} style={{ fill: e.s.color, stroke: "var(--bg)" }} stroke-width={2} />
                {Math.abs(e.ly - y(e.p.y)) > 2 ? <line x1={x(e.p.x) + 5} x2={x(e.p.x) + 9} y1={y(e.p.y)} y2={e.ly} style={{ stroke: "var(--ink-4)" }} /> : null}
                <circle cx={x(e.p.x) + 14} cy={e.ly} r={3} style={{ fill: e.s.color }} />
                <text x={x(e.p.x) + 21} y={e.ly + 4} text-anchor="start" class="lbl">{e.s.end}</text>
              </g>)}
              {hx != null ? series.map((s) => { const p = s.pts.find((q) => q.x === hx); return p && ok(p.y) && !s.dash ? <circle cx={x(hx)} cy={y(p.y)} r={4} style={{ fill: s.color, stroke: "var(--bg)" }} stroke-width={2} /> : null; }) : null}
            </svg>
          );
        }}
      </Frame>
      {series.length > 1 ? <Legend items={series.map((s) => ({ color: s.color, label: s.name, kind: s.dash ? "dash" as const : "line" as const }))} /> : null}
    </>
  );
}

// ---- one value a year -----------------------------------------------------------------------------------------------
/** One thin column a year on a year axis, for a value with no thread from one year to the next (the depth on one
 *  date). One year can be picked out, and the median is ruled across. */
export function YearBars({ rows, label, from, to, h = 132, vfmt = fmt.int, tfmt = fmt.int, pick, top, yLabel }: { rows: { year: number; v: number | null }[]; label: string; from: number; to: number; h?: number; vfmt?: (n: number) => string; tfmt?: (n: number) => string; pick?: number; top?: number; yLabel?: string }) {
  const real = rows.filter((r) => ok(r.v)) as { year: number; v: number }[];
  const sorted = real.map((r) => r.v).sort((a, b) => a - b);
  const med = sorted.length ? (sorted[Math.floor((sorted.length - 1) / 2)] + sorted[Math.ceil((sorted.length - 1) / 2)]) / 2 : null;
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: 34, r: w >= 420 ? 92 : 8, t: 18, b: 22 };
        const x = scaleLinear().domain([from - 0.5, to + 0.5]).range([m.l, w - m.r]);
        const y = scaleLinear().domain([0, Math.max(top ?? 0, max(real.map((r) => r.v)) ?? 0) || 1]).nice(3).range([h - m.b, m.t]);
        const slot = x(1) - x(0), bw = Math.max(1, Math.min(6, slot - 1));
        const per = (to - from) / Math.max(2, Math.floor((w - m.l - m.r) / 52)), step = per > 20 ? 40 : per > 10 ? 20 : 10;
        const yt = y.ticks(3);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            <g class="grid">{yt.map((v) => <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} />)}</g>
            {yt.map((v) => <text x={m.l - 6} y={y(v) + 4} text-anchor="end">{tfmt(v)}</text>)}
            {Array.from({ length: to - from + 1 }, (_, i) => from + i).filter((v) => v % step === 0).map((v) => <text x={x(v)} y={h - 6} text-anchor="middle">{v}</text>)}
            {real.map((r) => <g {...mark(t, <div><b>{r.year}</b><div>{vfmt(r.v)}</div></div>, `${r.year}: ${vfmt(r.v)}`)}>
              <rect x={x(r.year) - slot / 2} y={m.t} width={slot} height={h - m.b - m.t} style={{ fill: "transparent" }} />
              <rect x={x(r.year) - bw / 2} y={Math.min(y(r.v), y(0) - 1)} width={bw} height={Math.max(1, y(0) - y(r.v))} rx={Math.min(2, bw / 2)} style={{ fill: r.year === pick ? "var(--this)" : "var(--more-1)" }} />
            </g>)}
            {ok(med) ? <g><line x1={m.l} x2={w - m.r} y1={y(med)} y2={y(med)} style={{ stroke: "var(--median)" }} stroke-dasharray="5 4" />{w >= 420 ? <text x={w - m.r + 6} y={y(med) + 4} text-anchor="start" class="lbl">Median {vfmt(med)}</text> : null}</g> : null}
            <line x1={m.l} x2={w - m.r} y1={y(0)} y2={y(0)} style={{ stroke: "var(--rule)" }} />
            {yLabel ? <text x={m.l - 6} y={10} text-anchor="end">{yLabel}</text> : null}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- change by category, either side of zero -------------------------------------------------------------------------
/** One bar a row, growing from a zero line to the left (less) or the right (more), its value at the tip. */
export function ChangeBars({ rows, label, vfmt, rowH = 28, nameW = 44, up = "var(--more-2)", down = "var(--less-2)" }: { rows: { key: string; name: string; v: number; tip: ComponentChildren }[]; label: string; vfmt: (n: number) => string; rowH?: number; nameW?: number;
  /** The fills of a bar above and below zero: the snow ramp's blue and amber unless the chart's subject is something else. */
  up?: string; down?: string }) {
  const h = rows.length * rowH + 8;
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: nameW + 52, r: 52, t: 4, b: 4 };
        const lo = Math.min(0, min(rows.map((r) => r.v)) ?? 0), hi = Math.max(0, max(rows.map((r) => r.v)) ?? 0);
        const x = scaleLinear().domain([lo, hi === lo ? lo + 1 : hi]).range([m.l, w - m.r]);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            {rows.map((r, i) => {
              const cy = m.t + i * rowH + rowH / 2, x0 = x(0), x1 = x(r.v), bh = Math.min(16, rowH - 10);
              const len = Math.max(1, Math.abs(x1 - x0)), rr = Math.min(4, len);
              // square at the zero line, rounded at the value
              const d = r.v >= 0
                ? `M${x0},${cy - bh / 2}h${len - rr}a${rr},${rr} 0 0 1 ${rr},${rr}v${bh - 2 * rr}a${rr},${rr} 0 0 1 ${-rr},${rr}h${-(len - rr)}z`
                : `M${x0},${cy - bh / 2}h${-(len - rr)}a${rr},${rr} 0 0 0 ${-rr},${rr}v${bh - 2 * rr}a${rr},${rr} 0 0 0 ${rr},${rr}h${len - rr}z`;
              return <g {...mark(t, r.tip, `${r.name} ${vfmt(r.v)}`)}>
                <rect x={0} y={cy - rowH / 2} width={w} height={rowH} style={{ fill: "transparent" }} />
                <text x={0} y={cy + 4} class="lbl">{r.name}</text>
                <path d={d} style={{ fill: r.v >= 0 ? up : down }} />
                <text x={r.v >= 0 ? x1 + 6 : x1 - 6} y={cy + 4} text-anchor={r.v >= 0 ? "start" : "end"} class="strong">{vfmt(r.v)}</text>
              </g>;
            })}
            <line x1={x(0)} x2={x(0)} y1={m.t} y2={h - m.b} style={{ stroke: "var(--ink-3)" }} />
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- one season against the range of the others -------------------------------------------------------------------
export type BandRow = { x: number; lo: number; hi: number; p10: number; p90: number; mid: number };
/** This season's line over the range every other season covered at the same point of the year. */
export function SeasonBand({ band, now, label, h = 280, yfmt, yLabel, ticks, tip, nowLabel, midLabel, allLabel }: { band: BandRow[]; now: { x: number; v: number }[]; label: string; h?: number; yfmt: (n: number) => string; yLabel: string; ticks: { x: number; label: string }[]; tip: (x: number) => ComponentChildren; nowLabel: string; midLabel: string; allLabel: string }) {
  const [hx, setHx] = useState<number | null>(null);
  return (
    <>
      <Frame h={h} label={label}>
        {(w, t) => {
          const m = { l: 44, r: 12, t: 22, b: 26 };
          const x = scaleLinear().domain(extent(band.map((r) => r.x)) as [number, number]).range([m.l, w - m.r]);
          const y = scaleLinear().domain([0, max(band.map((r) => r.hi)) ?? 1]).nice().range([h - m.b, m.t]);
          const fill = (lo: "lo" | "p10", hi: "hi" | "p90") => area<BandRow>().x((r) => x(r.x)).y0((r) => y(r[lo])).y1((r) => y(r[hi])).curve(curveMonotoneX)(band) ?? "";
          const end = now[now.length - 1];
          const at = hx != null ? now.find((r) => r.x === hx) : null;
          return (
            <svg width={w} height={h} role="img" aria-label={label}
              onMouseMove={(e) => {
                const b = (e.currentTarget as SVGElement).getBoundingClientRect();
                const v = x.invert(e.clientX - b.left);
                let best = band[0].x;
                for (const r of band) if (Math.abs(r.x - v) < Math.abs(best - v)) best = r.x;
                setHx(best);
                t.at(e.clientX, e.clientY, tip(best));
              }} onMouseLeave={() => { setHx(null); t.hide(); }}>
              <g class="grid">{y.ticks(4).map((v) => <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} />)}</g>
              {y.ticks(4).map((v) => <text x={m.l - 6} y={y(v) + 4} text-anchor="end">{yfmt(v)}</text>)}
              <text x={4} y={10} text-anchor="start">{yLabel}</text>
              {ticks.map((tk) => <text x={x(tk.x)} y={h - 8} text-anchor="middle">{tk.label}</text>)}
              <path d={fill("lo", "hi")} style={{ fill: "var(--band-1)" }} />
              <path d={fill("p10", "p90")} style={{ fill: "var(--band-2)" }} />
              <path d={line<BandRow>().x((r) => x(r.x)).y((r) => y(r.mid)).curve(curveMonotoneX)(band) ?? ""} style={{ fill: "none", stroke: "var(--median)" }} stroke-width={1.4} stroke-dasharray="5 4" />
              {hx != null ? <line x1={x(hx)} x2={x(hx)} y1={m.t} y2={h - m.b} style={{ stroke: "var(--ink-4)" }} /> : null}
              {now.length ? <path d={line<{ x: number; v: number }>().x((r) => x(r.x)).y((r) => y(r.v))(now) ?? ""} style={{ fill: "none", stroke: "var(--this)" }} stroke-width={3} stroke-linejoin="round" stroke-linecap="round" /> : null}
              {end ? <circle cx={x(end.x)} cy={y(end.v)} r={4.5} style={{ fill: "var(--this)", stroke: "var(--bg)" }} stroke-width={2} /> : null}
              {end ? <text x={x(end.x) > w - 70 ? x(end.x) - 9 : x(end.x) + 9} y={(band.find((r) => r.x === end.x)?.mid ?? 0) > end.v && y(end.v) + 18 < h - m.b - 4 ? y(end.v) + 18 : y(end.v) - 10} text-anchor={x(end.x) > w - 70 ? "end" : "start"} class="strong">{nowLabel}</text> : null}
              {at ? <circle cx={x(at.x)} cy={y(at.v)} r={4} style={{ fill: "var(--this)", stroke: "var(--bg)" }} stroke-width={2} /> : null}
            </svg>
          );
        }}
      </Frame>
      <Legend items={[
        ...(now.length ? [{ color: "var(--this)", label: nowLabel, kind: "line" as const }] : []),
        { color: "var(--median)", label: midLabel, kind: "dash" },
        { color: "var(--band-2)", label: "8 in 10 seasons" },
        { color: "var(--band-1)", label: allLabel },
      ]} />
    </>
  );
}

// ---- scatter ------------------------------------------------------------------------------------------------------
export type ScatterPt = { key: string; x: number; y: number; color?: string; r?: number; tip: ComponentChildren; go?: () => void; label?: string };
export function Scatter({ pts, label, h = 300, xLabel, yLabel, xfmt = fmt.int, yfmt = fmt.int, hline, fit }: { pts: ScatterPt[]; label: string; h?: number; xLabel: string; yLabel: string; xfmt?: (n: number) => string; yfmt?: (n: number) => string; hline?: { y: number; label: string }; fit?: { x0: number; y0: number; x1: number; y1: number } }) {
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const m = { l: 50, r: 12, t: 24, b: 36 };
        const x = scaleLinear().domain(extent(pts, (p) => p.x) as [number, number]).nice().range([m.l, w - m.r]);
        const y = scaleLinear().domain([Math.min(0, min(pts, (p) => p.y) ?? 0), max(pts, (p) => p.y) ?? 1]).nice().range([h - m.b, m.t]);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            <g class="grid">{y.ticks(4).map((v) => <line x1={m.l} x2={w - m.r} y1={y(v)} y2={y(v)} />)}</g>
            {y.ticks(4).map((v) => <text x={m.l - 6} y={y(v) + 4} text-anchor="end">{yfmt(v)}</text>)}
            {x.ticks(Math.max(2, Math.floor(w / 100))).map((v) => <text x={x(v)} y={h - 18} text-anchor="middle">{xfmt(v)}</text>)}
            <text x={w - m.r} y={h - 3} text-anchor="end">{xLabel}</text>
            <text x={4} y={10} text-anchor="start">{yLabel}</text>
            {hline ? <g><line x1={m.l} x2={w - m.r} y1={y(hline.y)} y2={y(hline.y)} style={{ stroke: "var(--ink-3)" }} stroke-dasharray="4 3" /><text x={m.l + 4} y={y(hline.y) - 4} class="lbl halo">{hline.label}</text></g> : null}
            {fit ? <line x1={x(fit.x0)} x2={x(fit.x1)} y1={y(fit.y0)} y2={y(fit.y1)} style={{ stroke: "var(--ink-2)" }} stroke-width={1.5} /> : null}
            {pts.map((p) => <circle cx={x(p.x)} cy={y(p.y)} r={p.r ?? 4} style={{ fill: p.color ?? "var(--accent)", stroke: "var(--bg)", opacity: 0.9 }} stroke-width={1} {...mark(t, p.tip, p.key, p.go)} />)}
            {(() => {
              // direct labels, skipping any that would collide with one already placed
              const boxes: [number, number, number, number][] = [];
              return pts.filter((p) => p.label).slice(0, w < 520 ? 3 : 8).map((p) => {
                // beside the dot on the side with room for the whole name
                const tw = p.label!.length * 6.4, off = (p.r ?? 4) + 4;
                const fitsRight = x(p.x) + off + tw <= w - 2, fitsLeft = x(p.x) - off - tw >= 0;
                const right = fitsRight && (x(p.x) < w * 0.7 || !fitsLeft) ? true : fitsLeft ? false : x(p.x) < w * 0.7;
                const x0 = right ? x(p.x) + off : x(p.x) - off - tw, y0 = y(p.y) - 9;
                const b: [number, number, number, number] = [x0, y0, x0 + tw, y0 + 14];
                if (boxes.some((o) => o[0] < b[2] && o[2] > b[0] && o[1] < b[3] && o[3] > b[1])) return null;
                boxes.push(b);
                return <text x={right ? x(p.x) + off : x(p.x) - off} y={y(p.y) + 4} text-anchor={right ? "start" : "end"} class="lbl halo" style={{ pointerEvents: "none" }}>{p.label}</text>;
              });
            })()}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- stacked share bar ----------------------------------------------------------------------------------------------
/** One bar split into parts (run km by difficulty, the lift mix), each part labelled when it fits. */
/** White or near-black, whichever reads on a fill given as a CSS colour or a var(--token). */
function inkOn(color: string): string {
  const v = color.startsWith("var(") ? cssVar(color.slice(4, -1)) : color;
  const h = /^#([0-9a-f]{6})$/i.exec(v)?.[1];
  if (!h) return "var(--ink)";
  const [r, g, b] = [0, 2, 4].map((i) => { const c = parseInt(h.slice(i, i + 2), 16) / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.19 ? "#fff" : "#0c1a2c";
}
export function ShareBar({ parts, label, h = 34, unit = "" }: { parts: { name: string; v: number; color: string; pattern?: boolean }[]; label: string; h?: number; unit?: string }) {
  useThemeTick();
  const total = parts.reduce((s, p) => s + (p.v || 0), 0) || 1;
  return (
    <Frame h={h + 4} label={label}>
      {(w, t) => {
        let x0 = 0;
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            {parts.filter((p) => p.v > 0).map((p) => {
              const pw = (p.v / total) * w;
              const g = <g {...mark(t, <div><b>{p.name}</b><div>{fmt.dec(p.v, p.v < 10 ? 1 : 0)}{unit}, {fmt.pct(p.v / total)}</div></div>, `${p.name} ${fmt.pct(p.v / total)}`)}>
                <rect x={x0} y={0} width={Math.max(0, pw - 1.5)} height={h} rx={2} style={{ fill: p.color, stroke: "var(--black-line)", strokeOpacity: p.color === "var(--black)" ? 0.6 : 0 }} />
                {pw > 44 ? <text x={x0 + 6} y={h / 2 + 4} style={{ fill: inkOn(p.color), fontSize: "12px", pointerEvents: "none" }}>{fmt.pct(p.v / total)}</text> : null}
              </g>;
              x0 += pw;
              return g;
            })}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- simple horizontal bars -----------------------------------------------------------------------------------------
export type BarRow = { key: string; name: string; v: number | null; color?: string; tip: ComponentChildren; go?: () => void; note?: string };
export function HBars({ rows, label, vfmt = fmt.int, rowH = 24, nameW = 170 }: { rows: BarRow[]; label: string; vfmt?: (n: number) => string; rowH?: number; nameW?: number }) {
  const h = rows.length * rowH + 6;
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const nw = Math.min(nameW, w * 0.45);
        const x = scaleLinear().domain([0, max(rows, (r) => r.v ?? 0) || 1]).range([0, w - nw - 64]);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            {rows.map((r, i) => {
              const y = i * rowH;
              const nm = r.name.length * 6.6 > nw ? r.name.slice(0, Math.floor(nw / 6.6) - 1) + "…" : r.name;
              return <g {...mark(t, r.tip, `${r.name} ${ok(r.v) ? vfmt(r.v) : ""}`, r.go)}>
                <rect x={0} y={y} width={w} height={rowH} style={{ fill: "transparent" }} />
                <text x={0} y={y + rowH / 2 + 4} class="lbl">{nm}</text>
                <rect x={nw} y={y + 4} width={Math.max(1, x(r.v ?? 0))} height={rowH - 8} rx={2} style={{ fill: r.color ?? "var(--seq-4)" }} />
                <text x={nw + x(r.v ?? 0) + 6} y={y + rowH / 2 + 4} class="lbl">{ok(r.v) ? vfmt(r.v) : ""}{r.note ? ` ${r.note}` : ""}</text>
              </g>;
            })}
          </svg>
        );
      }}
    </Frame>
  );
}

// ---- range bars over the season ------------------------------------------------------------------------------------
export type RangeRow = { key: string; name: string; lo: number | null; hi: number | null; spreadLo?: number | null; spreadHi?: number | null; muted?: boolean; tip: ComponentChildren };
/** One bar per row on a day-of-season axis: from lo to hi (medians), with a lighter bar for the spread. */
export function RangeBars({ rows, label, hemi = "north", nameW = 170, rowH = 30 }: { rows: RangeRow[]; label: string; hemi?: "north" | "south"; nameW?: number; rowH?: number }) {
  const h = rows.length * rowH + 28;
  const all = rows.flatMap((r) => [r.lo, r.hi, r.spreadLo, r.spreadHi]).filter(ok) as number[];
  const from = Math.max(0, (min(all) ?? 60) - 10), to = Math.min(364, (max(all) ?? 330) + 10);
  return (
    <Frame h={h} label={label}>
      {(w, t) => {
        const nw = Math.min(nameW, w * 0.4);
        const x = scaleLinear().domain([from, to]).range([nw + 8, w - 10]);
        const ticks = monthTicks(from, to, hemi);
        return (
          <svg width={w} height={h} role="img" aria-label={label}>
            <g class="grid">{ticks.map((tk) => <line x1={x(tk.dos)} x2={x(tk.dos)} y1={0} y2={h - 22} />)}</g>
            {ticks.map((tk) => <text x={x(tk.dos)} y={h - 6} text-anchor="middle">{tk.label}</text>)}
            {rows.map((r, i) => {
              const cy = i * rowH + rowH / 2;
              return <g {...mark(t, r.tip, r.name)} style={{ opacity: r.muted ? 0.4 : 1 }}>
                <rect x={0} y={cy - rowH / 2} width={w} height={rowH} style={{ fill: "transparent" }} />
                <text x={0} y={cy + 4} class="lbl">{r.name}</text>
                {ok(r.spreadLo) && ok(r.spreadHi) ? <rect x={x(r.spreadLo)} y={cy - 9} width={Math.max(1, x(r.spreadHi) - x(r.spreadLo))} height={18} rx={3} style={{ fill: "var(--seq-2)" }} /> : null}
                {ok(r.lo) && ok(r.hi) ? <rect x={x(r.lo)} y={cy - 5} width={Math.max(1, x(r.hi) - x(r.lo))} height={10} rx={2} style={{ fill: "var(--seq-5)" }} /> : null}
              </g>;
            })}
          </svg>
        );
      }}
    </Frame>
  );
}
