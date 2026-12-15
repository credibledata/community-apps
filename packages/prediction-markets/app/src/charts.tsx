// The chart forms, drawn in SVG with d3 scales: thin marks, hairline axes, direct labels where they fit, and a hover
// layer on every chart (a crosshair on lines and areas, a tip on each mark). Colours come in as CSS variables, so
// light and dark switch without a redraw. Every chart sits in a [data-chart] box the checks walk.
import type { ComponentChildren } from "preact";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "preact/hooks";
import { scaleLinear, scaleLog, scaleTime, scaleSqrt } from "d3-scale";
import { line as d3line, area as d3area, curveMonotoneX, curveLinear } from "d3-shape";
import { bisector, extent, max, min } from "d3-array";
import { fmt } from "./format";

// ---------------------------------------------------------------------------------------------------------------
// frame, width and tooltip

export function useWidth(): [preact.RefObject<HTMLDivElement>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    setW(el.clientWidth);
    const ro = new ResizeObserver(() => setW(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

type Tip = { x: number; y: number; body: ComponentChildren } | null;

function Frame({ name, label, h, children, tip, onLeave, refEl, foot }: {
  name: string; label: string; h: number; children: ComponentChildren; tip: Tip; onLeave?: () => void;
  refEl: preact.RefObject<HTMLDivElement>; foot?: ComponentChildren;
}) {
  const w = refEl.current?.clientWidth ?? 0;
  let left = 0, top = 0;
  if (tip) {
    left = Math.max(0, Math.min(tip.x + 14, w - 240));
    if (tip.x + 14 + 240 > w && tip.x - 254 >= 0) left = tip.x - 254;
    top = Math.max(0, tip.y - 10);
  }
  return (
    <div class="chart" data-chart={name} ref={refEl} onMouseLeave={onLeave} role="figure" aria-label={label}>
      <div style={{ minHeight: `${h}px` }}>{children}</div>
      {tip ? <div class="tip" style={{ left: `${left}px`, top: `${top}px` }}>{tip.body}</div> : null}
      {foot}
    </div>
  );
}

const ticksFor = (w: number, per = 80) => Math.max(2, Math.min(8, Math.floor(w / per)));

function YAxis({ y, w, left, fmtY, ticks = 5, values }: { y: any; w: number; left: number; fmtY: (v: number) => string; ticks?: number; values?: number[] }) {
  const ts: number[] = values ?? y.ticks(ticks);
  return (
    <g class="axis y">
      {ts.map((t) => (
        <g transform={`translate(0,${y(t)})`}>
          <line x1={left} x2={w} class="grid" />
          <text x={left - 6} dy="0.32em" text-anchor="end">{fmtY(t)}</text>
        </g>
      ))}
    </g>
  );
}

function XAxis({ x, h, fmtX, ticks, values }: { x: any; h: number; fmtX: (v: any) => string; ticks: number; values?: any[] }) {
  // keep only ticks whose labels clear the last kept one by 10px (d3 picks a time interval near, not at, the count)
  const est = (t: any) => fmtX(t).length * 6.6;
  const ts: any[] = [];
  for (const t of values ?? x.ticks(ticks)) {
    const last = ts[ts.length - 1];
    if (last === undefined || x(t) - x(last) >= (est(last) + est(t)) / 2 + 10) ts.push(t);
  }
  const [r0, r1] = x.range();
  // an end label near the right edge is drawn right-aligned, so it needs its whole width clear of the one before
  if (ts.length > 1 && r1 - x(ts[ts.length - 1]) < 24 && x(ts[ts.length - 1]) - x(ts[ts.length - 2]) < est(ts[ts.length - 2]) / 2 + est(ts[ts.length - 1]) + 10) ts.splice(ts.length - 2, 1);
  if (ts.length > 1 && x(ts[0]) - r0 < 24 && x(ts[1]) - x(ts[0]) < est(ts[0]) + est(ts[1]) / 2 + 10) ts.splice(1, 1);
  return (
    <g class="axis x" transform={`translate(0,${h})`}>
      <line x1={r0} x2={r1} class="base" />
      {ts.map((t, i) => {
        const px = x(t);
        const anchor = i === 0 && px - r0 < 24 ? "start" : i === ts.length - 1 && r1 - px < 24 ? "end" : "middle";
        return <text x={px} y={16} text-anchor={anchor}>{fmtX(t)}</text>;
      })}
    </g>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// line chart over time (or any number), crosshair hover

export type Pt = { x: Date | number; y: number | null };
export type Series = { key: string; label: string; color: string; points: Pt[]; width?: number; faint?: boolean; dash?: string };
export type Mark = { x: Date | number; label: string };

export function LineChart({ name, label, series, h = 260, yDomain, yFmt = fmt.axisCents, xFmt, tipX, yTicks, marks = [],
  endLabels = true, area = false, refY, band, tipY, yLog, xTicks, endMax = 4, xDomain, dots = false, straight = false }: {
  name: string; label: string; series: Series[]; h?: number; yDomain?: [number, number]; yFmt?: (v: number) => string;
  xFmt?: (v: any) => string; tipX?: (v: any) => string; yTicks?: number[]; marks?: Mark[]; endLabels?: boolean; area?: boolean;
  refY?: number; band?: [number, number]; tipY?: (v: number) => string; yLog?: boolean; xTicks?: any[]; endMax?: number; xDomain?: [any, any];
  dots?: boolean; straight?: boolean;
}) {
  const [ref, w] = useWidth();
  const [hx, setHx] = useState<number | null>(null);
  const isTime = series.some((s) => s.points.some((p) => p.x instanceof Date));
  const all = series.flatMap((s) => s.points.filter((p) => p.y != null));
  const labelW = endLabels && series.length && series.length <= endMax ? Math.min(150, Math.max(...series.map((s) => s.label.length * 6.6 + 14))) : 8;
  const narrow = w < 520;
  const showEnd = endLabels && series.length > 0 && series.length <= endMax && !narrow;
  const m = { t: 10, r: showEnd ? labelW : 12, b: 26, l: 44 };
  const iw = Math.max(10, w - m.l - m.r), ih = h - m.t - m.b;
  const xs = all.map((p) => +p.x);
  const x: any = ((isTime ? scaleTime() : scaleLinear()) as any).domain((xDomain ?? [min(xs) ?? 0, max(xs) ?? 1]) as any).range([m.l, m.l + iw]);
  const yd = yDomain ?? (() => { const e = extent(all, (p) => p.y as number) as [number, number]; const pad = (e[1] - e[0]) * 0.08 || 1; return [Math.min(0, e[0] - pad), e[1] + pad] as [number, number]; })();
  const y: any = yLog ? scaleLog().domain(yDomain ?? [Math.max(1e-3, min(all, (p) => p.y as number) ?? 0.01), max(all, (p) => p.y as number) ?? 1]).range([m.t + ih, m.t]).nice() : scaleLinear().domain(yd).range([m.t + ih, m.t]).nice();
  const span = ((max(xs) ?? 0) - (min(xs) ?? 0)) / 86400000;
  const xf = xFmt ?? (isTime ? (span < 120 ? (d: Date) => fmt.dayShort(d) : (d: Date) => fmt.monthShort(d)) : (v: number) => String(v));
  const tx = tipX ?? (isTime ? (d: Date) => fmt.day(d) : (v: number) => String(v));
  const ty = tipY ?? (yFmt === fmt.axisCents ? fmt.cents : yFmt);
  const gen = d3line<Pt>().defined((p) => p.y != null).x((p) => x(+p.x as any)).y((p) => y(p.y as number)).curve(straight ? curveLinear : curveMonotoneX);
  const xsU = useMemo(() => [...new Set(xs)].sort((a, b) => a - b), [series]);
  // end labels: at each series' last value, pushed apart to 14px with a leader line
  const ends = showEnd ? series.map((s) => { const last = [...s.points].reverse().find((p) => p.y != null); return last ? { s, y0: y(last.y as number), y: y(last.y as number), x: x(+last.x as any) } : null; }).filter(Boolean) as any[] : [];
  ends.sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 16) ends[i].y = ends[i - 1].y + 16;
  // event marks: every mark is labelled on the chart, set along its own line so labels never collide; marks closer
  // than 12px share one line and one label. No label lives only in a tooltip.
  const markPos: { m: Mark; px: number; text: string }[] = [];
  const maxChars = Math.max(8, Math.floor((ih - 6) / 6.1));
  for (const mk of [...marks].sort((a, b) => +a.x - +b.x)) {
    const px = x(+mk.x as any);
    if (px < m.l - 1 || px > m.l + iw + 1) continue;
    const last = markPos[markPos.length - 1];
    if (last && px - last.px < 14) { last.text = `${last.text} · ${mk.label}`; continue; }
    markPos.push({ m: mk, px, text: mk.label });
  }
  for (const mp of markPos) if (mp.text.length > maxChars) mp.text = mp.text.slice(0, maxChars - 1).trimEnd() + "…";
  let tip: Tip = null;
  if (hx != null) {
    const xv = xsU[Math.max(0, Math.min(xsU.length - 1, bisector((d: number) => d).center(xsU, +x.invert(hx))))];
    const rows = series.map((s) => { const p = s.points.find((q) => +q.x === xv); return { s, v: p?.y ?? null }; }).filter((r) => r.v != null);
    const near = markPos.filter((mp) => Math.abs(mp.px - x(xv as any)) < 4).map((mp) => ({ m: { ...mp.m, label: mp.text } }));
    tip = { x: x(xv as any), y: m.t, body: <><b>{(tx as any)(isTime ? new Date(xv) : xv)}</b>{near.map((mp) => <div class="tip-mark">{mp.m.label}</div>)}
      {rows.sort((a, b) => (b.v as number) - (a.v as number)).map((r) => <div class="tip-row"><i style={{ background: r.s.color }} />{r.s.label}<span>{ty(r.v as number)}</span></div>)}</> };
  }
  const onMove = (e: MouseEvent) => { const b = (e.currentTarget as SVGElement).getBoundingClientRect(); const px = e.clientX - b.left; setHx(px >= m.l && px <= m.l + iw ? px : null); };
  return (
    <Frame name={name} label={label} h={h} tip={tip} onLeave={() => setHx(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={w} height={h} onMouseMove={onMove as any} role="img" aria-label={label}>
          {band ? <rect x={m.l} width={iw} y={y(band[1])} height={Math.max(0, y(band[0]) - y(band[1]))} class="band" /> : null}
          <YAxis y={y} w={m.l + iw} left={m.l} fmtY={yFmt} values={yTicks ?? (yLog ? y.ticks().filter((t: number) => [1, 10, 100, 1000].some((k) => Math.abs(Math.log10(t) - Math.round(Math.log10(t))) < 1e-9)) : undefined)} ticks={Math.max(3, Math.floor(ih / 50))} />
          <XAxis x={x} h={m.t + ih} fmtX={xf} ticks={ticksFor(iw, isTime ? 90 : 60)} values={xTicks} />
          {refY != null ? <line class="ref" x1={m.l} x2={m.l + iw} y1={y(refY)} y2={y(refY)} /> : null}
          {markPos.map((mp) => (
            <g class="evmark">
              <line x1={mp.px} x2={mp.px} y1={m.t} y2={m.t + ih} />
              <text class="evlab" x={mp.px - 3} y={m.t + 2} text-anchor="end" transform={`rotate(-90 ${mp.px - 3} ${m.t + 2})`}>{mp.text}</text>
            </g>
          ))}
          {area && series[0] ? <path d={d3area<Pt>().defined((p) => p.y != null).x((p) => x(+p.x as any)).y0(y.range()[0]).y1((p) => y(p.y as number)).curve(curveMonotoneX)(series[0].points) ?? ""} style={{ fill: series[0].color }} class="wash" /> : null}
          {series.map((s) => <path d={gen(s.points) ?? ""} class={"ln" + (s.faint ? " faint" : "")} style={{ stroke: s.color, strokeWidth: s.width ?? 2, strokeDasharray: s.dash }} />)}
          {dots ? series.filter((s) => !s.faint).map((s) => s.points.filter((p) => p.y != null).map((p) => <circle cx={x(+p.x as any)} cy={y(p.y as number)} r={3.5} class="ringed" style={{ fill: s.color }} />)) : null}
          {ends.map((e) => (
            <g class="endlab">
              <circle cx={e.x} cy={e.y0} r={3.5} style={{ fill: e.s.color }} class="ringed" />
              {Math.abs(e.y - e.y0) > 2 ? <line x1={e.x + 4} x2={e.x + 9} y1={e.y0} y2={e.y} class="leader" /> : null}
              <text x={e.x + 10} y={e.y} dy="0.32em">{e.s.label}</text>
            </g>
          ))}
          {hx != null && tip ? <line class="cross" x1={tip.x} x2={tip.x} y1={m.t} y2={m.t + ih} /> : null}
          {hx != null && tip ? series.map((s) => { const xv = +x.invert(tip!.x); const p = s.points.find((q) => Math.abs(+q.x - xv) < 1e-6 || +q.x === +x.invert(tip!.x)); return p && p.y != null ? <circle cx={tip!.x} cy={y(p.y)} r={4} style={{ fill: s.color }} class="ringed" /> : null; }) : null}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// sparkline: thirty days, no axes, the end dot in the move's colour; a hollow mark at seven days ago

export function Spark({ points, w = 96, h = 28, color = "var(--ink-2)", end = "var(--ink)", at7 }: { points: { x: Date; y: number }[]; w?: number; h?: number; color?: string; end?: string; at7?: Date }) {
  if (points.length < 2) return <svg width={w} height={h} class="spark" aria-hidden="true"><line x1={0} x2={w} y1={h / 2} y2={h / 2} class="grid" /></svg>;
  const x = scaleTime().domain(extent(points, (p) => p.x) as [Date, Date]).range([2, w - 4]);
  const e = extent(points, (p) => p.y) as [number, number];
  const pad = Math.max(0.02, (e[1] - e[0]) * 0.15);
  const y = scaleLinear().domain([e[0] - pad, e[1] + pad]).range([h - 3, 3]);
  const d = d3line<{ x: Date; y: number }>().x((p) => x(p.x)).y((p) => y(p.y))(points) ?? "";
  const last = points[points.length - 1];
  const p7 = at7 ? points.find((p) => +p.x === +at7) : undefined;
  return (
    <svg width={w} height={h} class="spark" aria-hidden="true">
      <path d={d} style={{ stroke: color }} />
      {p7 ? <circle cx={x(p7.x)} cy={y(p7.y)} r={2.5} class="hollow" style={{ stroke: color }} /> : null}
      <circle cx={x(last.x)} cy={y(last.y)} r={3} style={{ fill: end }} />
    </svg>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// reliability diagram: price against how often it came true, the diagonal is "priced right"

export type RelPt = { x: number; y: number; lo?: number | null; hi?: number | null; n: number; bin: number };
export type RelCurve = { key: string; label: string; color: string; points: RelPt[]; dash?: string };

export function Reliability({ name, label, curves, h, marker, minN = 20, maxW = 560, compact }: {
  name: string; label: string; curves: RelCurve[]; h?: number; marker?: { x: number; label: string; color: string }; minN?: number; maxW?: number; compact?: boolean;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<{ c: RelCurve; p: RelPt } | null>(null);
  const size = Math.min(w, maxW);
  const H = h ?? Math.max(240, Math.min(size, 440));
  const m = { t: marker ? 26 : 14, r: 14, b: 36, l: 44 };
  const x = scaleLinear().domain([0, 1]).range([m.l, size - m.r]);
  const y = scaleLinear().domain([0, 1]).range([H - m.b, m.t]);
  // "priced right" sits on the diagonal's upper side, clear of the marker's label, which sits above the plot
  const tip: Tip = hov ? {
    x: x(hov.p.x), y: y(hov.p.y), body: <><b>{hov.c.label}</b>
      <div>{fmt.int(hov.p.n)} markets were priced {hov.p.bin >= 0.9 ? "90¢ or more" : `${Math.round(hov.p.bin * 100)} to ${Math.round(hov.p.bin * 100) + 10}¢`}, {fmt.cents(hov.p.x)} on average. <b>{fmt.outOf(hov.p.y)}</b> came true.
        {hov.p.lo != null ? <> The true rate likely sits between {Math.round(hov.p.lo * 100)} and {fmt.outOf(hov.p.hi)}.</> : null}{hov.p.n < minN ? " That is too few markets to read." : ""}</div></>,
  } : null;
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref}
      foot={compact ? undefined : <ul class="legend diag-key"><li><i class="sw line diag-sw" />The diagonal: prices that came true exactly as often as priced</li></ul>}>
      {w > 0 ? (
        <svg width={size} height={H} role="img" aria-label={label}>
          <YAxis y={y} w={size - m.r} left={m.l} fmtY={(v) => fmt.pct(v)} values={[0, 0.25, 0.5, 0.75, 1]} />
          <XAxis x={x} h={H - m.b} fmtX={(v) => `${Math.round(v * 100)}¢`} ticks={5} values={[0, 0.25, 0.5, 0.75, 1]} />
          <text class="axis-title" x={size - m.r} y={H - 4} text-anchor="end">Price</text>
          <text class="axis-title" x={m.l + 4} y={m.t + 10}>{compact ? "" : "Came true"}</text>
          <line class="diag" x1={x(0)} y1={y(0)} x2={x(1)} y2={y(1)} />
          {marker ? (
            <g class="marker">
              <line x1={x(marker.x)} x2={x(marker.x)} y1={m.t - 4} y2={H - m.b} style={{ stroke: marker.color }} />
              <text x={Math.max(m.l, Math.min(size - m.r, x(marker.x)))} y={m.t - 10} text-anchor={marker.x < 0.15 ? "start" : marker.x > 0.85 ? "end" : "middle"}>{marker.label}</text>
            </g>
          ) : null}
          {curves.map((c) => {
            const pts = c.points.filter((p) => p.y != null);
            return (
              <g>
                {pts.map((p) => p.lo != null && p.hi != null ? <line class="whisk" x1={x(p.x)} x2={x(p.x)} y1={y(p.lo)} y2={y(p.hi)} style={{ stroke: c.color }} /> : null)}
                <path class="ln" d={d3line<RelPt>().x((p) => x(p.x)).y((p) => y(p.y))(pts) ?? ""} style={{ stroke: c.color, strokeDasharray: c.dash }} />
                {pts.map((p) => (
                  <circle cx={x(p.x)} cy={y(p.y)} r={hov && hov.p === p ? 6.5 : 4.5} class={"ringed" + (p.n < minN ? " thin" : "")} style={p.n < minN ? { stroke: c.color } : { fill: c.color }}
                    role="img" aria-label={`${c.label}: priced ${Math.round(p.bin * 100)} to ${Math.round(p.bin * 100) + 10} cents, came true ${fmt.pct(p.y)}, ${fmt.int(p.n)} markets`}
                    onMouseEnter={() => setHov({ c, p })} />
                ))}
                {pts.map((p) => <circle cx={x(p.x)} cy={y(p.y)} r={11} class="hit" onMouseEnter={() => setHov({ c, p })} />)}
              </g>
            );
          })}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// horizontal bars, ranked, value at the tip; a second, thinner bar under each for a paired value

export type BarRow = { key: string; label: ComponentChildren; text: string; value: number | null; color?: string; value2?: number | null;
  color2?: string; tip?: ComponentChildren; note?: string; href?: string };

export function HBars({ name, label, rows, fmtV, domain, legend, zero = 0, labelW = 200, even = false, wrap = false }: {
  name: string; label: string; rows: BarRow[]; fmtV: (v: number) => string; domain?: [number, number]; legend?: ComponentChildren; zero?: number; labelW?: number;
  even?: boolean; wrap?: boolean;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const stacked = w < 560; // labels above the bar on a phone
  const LW = stacked ? 0 : Math.min(labelW, w * 0.38);
  const pair = rows.some((r) => r.value2 != null);
  const rowH = (stacked ? (pair ? 52 : 40) : (pair ? (even ? 40 : 36) : 24)) + (wrap && !stacked ? 14 : 0) + (wrap && stacked ? 16 : 0);
  const vals = rows.flatMap((r) => [r.value, r.value2]).filter((v): v is number => v != null);
  const d = domain ?? [Math.min(zero, min(vals) ?? 0), Math.max(zero, max(vals) ?? 1)];
  const valW = 56;
  const x = scaleLinear().domain(d).range([LW + (d[0] < zero ? valW : 0), w - valW]);
  const H = rows.length * rowH + 8;
  const tip: Tip = hov != null ? { x: Math.min(x(rows[hov].value ?? zero), w - 30), y: hov * rowH + rowH, body: rows[hov].tip ?? <><b>{rows[hov].text}</b><div>{rows[hov].value != null ? fmtV(rows[hov].value!) : "–"}</div></> } : null;
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref} foot={legend}>
      {w > 0 ? (
        <svg width={w} height={H} role="img" aria-label={label}>
          <line class="base" x1={x(zero)} x2={x(zero)} y1={0} y2={H - 4} />
          {rows.map((r, i) => {
            const top = i * rowH + (stacked ? (wrap ? 32 : 16) : 0);
            const bh = pair ? (even ? 9 : 10) : 12;
            const bar = (v: number | null, yy: number, hh: number, color: string, cls = "") => {
              if (v == null) return <text x={x(zero) + 4} y={yy + hh / 2} dy="0.32em" class="val muted">–</text>;
              const x0 = Math.min(x(zero), x(v)), bw = Math.max(1, Math.abs(x(v) - x(zero)));
              const neg = v < zero;
              return (
                <g>
                  <path d={roundBar(x0, yy, bw, hh, neg ? "left" : "right")} style={{ fill: color }} class={cls} />
                  <text x={neg ? x0 - 5 : x0 + bw + 5} y={yy + hh / 2} dy="0.32em" text-anchor={neg ? "end" : "start"} class="val">{fmtV(v)}</text>
                </g>
              );
            };
            return (
              <g class="hrow">
                {stacked ? <foreignObject x={0} y={top - (wrap ? 34 : 18)} width={w} height={wrap ? 34 : 18}><div class={"rlab-html" + (wrap ? "" : " one")} title={r.text}>{r.label}</div></foreignObject> : <foreignObject x={0} y={top - 2} width={LW - 8} height={rowH}><div class="rlab-html" title={r.text}>{r.label}</div></foreignObject>}
                {bar(r.value, top + 2, bh, r.color ?? "var(--ink-2)")}
                {pair ? bar(r.value2 ?? null, top + 2 + bh + (even ? 4 : 5), even ? bh : 6, r.color2 ?? "var(--ink-3)", "second") : null}
                <rect x={0} y={top - (stacked ? 16 : 2)} width={w} height={rowH} class="hit" role="img" aria-label={`${r.text}: ${r.value != null ? fmtV(r.value) : "no value"}`} onMouseEnter={() => setHov(i)} />
              </g>
            );
          })}
        </svg>
      ) : null}
    </Frame>
  );
}

/** a bar with 4px rounded data end, square at the baseline */
function roundBar(x: number, y: number, w: number, h: number, end: "right" | "left" | "top") {
  const r = Math.min(4, w / 2, h / 2);
  if (end === "right") return `M${x},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h - r}Q${x + w},${y + h} ${x + w - r},${y + h}H${x}Z`;
  if (end === "left") return `M${x + w},${y}H${x + r}Q${x},${y} ${x},${y + r}V${y + h - r}Q${x},${y + h} ${x + r},${y + h}H${x + w}Z`;
  return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
}

// ---------------------------------------------------------------------------------------------------------------
// a ladder of prices: from a hollow dot (before) to a filled one (now) on one 0 to 100 cent track per row

export type RungRow = { key: string; label: ComponentChildren; text: string; from: number | null; to: number | null; sub?: string; tip?: ComponentChildren; href?: string };

export function Ladder({ name, label, rows, fromLabel, toLabel }: { name: string; label: string; rows: RungRow[]; fromLabel: string; toLabel: string }) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const stacked = w < 640;
  const LW = stacked ? 0 : Math.min(380, w * 0.42);
  const rowH = stacked ? 80 : 56;
  const x = scaleLinear().domain([0, 1]).range([LW + 14, w - 18]);
  const H = rows.length * rowH + 28;
  const tip: Tip = hov != null ? { x: x(rows[hov].to ?? 0.5), y: hov * rowH + 20 + rowH, body: rows[hov].tip } : null;
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={w} height={H} role="img" aria-label={label}>
          <g class="axis x" transform="translate(0,14)">
            {[0, 0.25, 0.5, 0.75, 1].map((t) => <text x={x(t)} y={0} text-anchor={t === 0 ? "start" : t === 1 ? "end" : "middle"}>{Math.round(t * 100)}¢</text>)}
          </g>
          {[0, 0.25, 0.5, 0.75, 1].map((t) => <line class="grid" x1={x(t)} x2={x(t)} y1={20} y2={H} />)}
          {rows.map((r, i) => {
            const top = 22 + i * rowH;
            const cy = top + (stacked ? 62 : rowH / 2);
            const up = (r.to ?? 0) >= (r.from ?? 0);
            const col = up ? "var(--yes)" : "var(--no)";
            return (
              <g class="rung">
                {i > 0 ? <line class="rung-sep" x1={0} x2={w} y1={top - 3} y2={top - 3} /> : null}
                <foreignObject x={0} y={top + 2} width={stacked ? w : LW - 8} height={stacked ? 54 : rowH - 2}><div class="rlab-html rung-lab" title={r.text}>{r.label}</div></foreignObject>
                {r.from != null && r.to != null ? (
                  <>
                    <line x1={x(r.from)} x2={x(r.to)} y1={cy} y2={cy} style={{ stroke: col }} class="rung-ln" />
                    <circle cx={x(r.from)} cy={cy} r={4} class="hollow" style={{ stroke: col }} />
                    <circle cx={x(r.to)} cy={cy} r={5} class="ringed" style={{ fill: col }} />
                  </>
                ) : null}
                <rect x={0} y={top} width={w} height={rowH} class="hit" role="img" aria-label={`${r.text}: ${fmt.cents(r.from)} to ${fmt.cents(r.to)}`} onMouseEnter={() => setHov(i)} />
              </g>
            );
          })}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// columns over a numeric x (a histogram), with an optional shaded band and a reference line

export type Col = { x0: number; x1: number; y: number; color?: string; tip?: ComponentChildren };

export function Columns({ name, label, cols, h = 220, xFmt, yFmt = (v) => fmt.int(v), band, refX, xTicks, small, yTitle, xDomain }: {
  name: string; label: string; cols: Col[]; h?: number; xFmt: (v: number) => string; yFmt?: (v: number) => string; yTitle?: string; xDomain?: [any, any];
  band?: { x0: number; x1: number; label: string }; refX?: { x: number; label: string }; xTicks?: number[]; small?: boolean;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const m = { t: band || refX || yTitle ? 22 : 10, r: 12, b: 26, l: small ? 34 : 44 };
  const x = scaleLinear().domain(xDomain ? [+xDomain[0], +xDomain[1]] : [min(cols, (c) => c.x0) ?? 0, max(cols, (c) => c.x1) ?? 1]).range([m.l, w - m.r]);
  const y = scaleLinear().domain([Math.min(0, min(cols, (c) => c.y) ?? 0), max(cols, (c) => c.y) ?? 1]).range([h - m.b, m.t]).nice();
  const tip: Tip = hov != null ? { x: x((cols[hov].x0 + cols[hov].x1) / 2), y: y(cols[hov].y), body: cols[hov].tip } : null;
  return (
    <Frame name={name} label={label} h={h} tip={tip} onLeave={() => setHov(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={w} height={h} role="img" aria-label={label}>
          {band ? <><rect class="band" x={x(band.x0)} width={x(band.x1) - x(band.x0)} y={m.t} height={h - m.b - m.t} /><text class="band-lab" x={(x(band.x0) + x(band.x1)) / 2} y={m.t - 6} text-anchor="middle">{band.label}</text></> : null}
          <YAxis y={y} w={w - m.r} left={m.l} fmtY={yFmt} ticks={small ? 3 : 4} />
          {yTitle ? <text class="axis-title" x={m.l - 40} y={m.t - 8}>{yTitle}</text> : null}
          <XAxis x={x} h={h - m.b} fmtX={xFmt} ticks={ticksFor(w - m.l, small ? 60 : 70)} values={xTicks} />
          {y.domain()[0] < 0 ? <line class="base" x1={m.l} x2={w - m.r} y1={y(0)} y2={y(0)} /> : null}
          {cols.map((c, i) => {
            const x0 = x(c.x0) + 1, bw = Math.max(1, x(c.x1) - x(c.x0) - 2);
            return <g>
              {c.y > 0 ? <path d={roundBar(x0, y(c.y), bw, y(0) - y(c.y), "top")} style={{ fill: c.color ?? "var(--ink-2)" }} /> : null}
              {c.y < 0 ? <rect x={x0} y={y(0)} width={bw} height={y(c.y) - y(0)} rx={1} style={{ fill: c.color ?? "var(--ink-2)" }} /> : null}
              <rect class="hit" x={x0} width={bw} y={m.t} height={h - m.b - m.t} role="img" aria-label={`${xFmt(c.x0)}: ${yFmt(c.y)}`} onMouseEnter={() => setHov(i)} />
            </g>;
          })}
          {refX ? <g class="evmark"><line x1={x(refX.x)} x2={x(refX.x)} y1={m.t - 2} y2={h - m.b} /><text x={x(refX.x)} y={m.t - 6} text-anchor="middle">{band ? "" : refX.label}</text></g> : null}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// scatter (and a strip over time when x is a date), with an optional diagonal

export type Dot = { x: number | Date; y: number; r?: number; color: string; label: string; tip?: ComponentChildren; hollow?: boolean };

export function Scatter({ name, label, dots, h = 320, xFmt, yFmt, xDomain, yDomain, diag, xLog, xTitle, yTitle, refY, square, notes = [] }: {
  name: string; label: string; dots: Dot[]; h?: number; xFmt: (v: any) => string; yFmt: (v: number) => string; xDomain?: [any, any];
  yDomain?: [number, number]; diag?: string; xLog?: boolean; xTitle?: string; yTitle?: string; refY?: number; square?: boolean;
  notes?: { x: number | Date; y: number; label: string }[];
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const W = square ? Math.min(w, 520) : w;
  const H = square ? Math.max(260, Math.min(W, 460)) : h;
  const m = { t: 18, r: 14, b: 36, l: 48 };
  const isTime = dots.some((d) => d.x instanceof Date);
  const xd = xDomain ?? (extent(dots, (d) => +d.x) as [number, number]);
  const x: any = ((isTime ? scaleTime() : xLog ? scaleLog() : scaleLinear()) as any).domain(xd as any).range([m.l, W - m.r]);
  if (!xLog && !isTime && !xDomain) (x as any).nice();
  const y = scaleLinear().domain(yDomain ?? (extent(dots, (d) => d.y) as [number, number])).range([H - m.b, m.t]);
  if (!yDomain) y.nice();
  const order = dots.map((_, i) => i).sort((a, b) => (dots[b].r ?? 4) - (dots[a].r ?? 4));
  const tip: Tip = hov != null ? { x: x(+dots[hov].x as any), y: y(dots[hov].y), body: dots[hov].tip ?? dots[hov].label } : null;
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={W} height={H} role="img" aria-label={label}>
          <YAxis y={y} w={W - m.r} left={m.l} fmtY={yFmt} ticks={5} />
          <XAxis x={x} h={H - m.b} fmtX={xFmt} ticks={ticksFor(W - m.l, isTime ? 90 : 70)} />
          {xTitle ? <text class="axis-title" x={W - m.r} y={H - 4} text-anchor="end">{xTitle}</text> : null}
          {yTitle ? <text class="axis-title" x={m.l + 4} y={m.t - 6}>{yTitle}</text> : null}
          {diag ? <><line class="diag" x1={x(xd[0])} y1={y(xd[0])} x2={x(xd[1])} y2={y(xd[1])} /></> : null}
          {refY != null ? <line class="ref" x1={m.l} x2={W - m.r} y1={y(refY)} y2={y(refY)} /> : null}
          {notes.map((nt) => { const px = x(+nt.x as any), py = y(nt.y); const right = px < W * 0.6; return <text class="note-lab" x={px + (right ? 10 : -10)} y={py} dy="0.32em" text-anchor={right ? "start" : "end"}>{nt.label}</text>; })}
          {order.map((i) => { const d = dots[i]; return (
            <circle cx={x(+d.x as any)} cy={y(d.y)} r={d.r ?? 4} class={"ringed" + (d.hollow ? " thin" : "")} style={d.hollow ? { stroke: d.color } : { fill: d.color }}
              role="img" aria-label={d.label} onMouseEnter={() => setHov(i)} />
          ); })}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// stacked area over time (share or total), 2px surface gaps between layers, crosshair hover

export function StackedArea({ name, label, keys, colors, names, rows, h = 260, share, yFmt, yMax, endLabels = false }: {
  name: string; label: string; keys: string[]; colors: Record<string, string>; names: Record<string, string>;
  rows: { x: Date; v: Record<string, number> }[]; h?: number; share?: boolean; yFmt: (v: number) => string; yMax?: number; endLabels?: boolean;
}) {
  const [ref, w] = useWidth();
  const [hx, setHx] = useState<number | null>(null);
  const m = { t: 10, r: 12, b: 26, l: 48 };
  const data = rows.map((r) => {
    const tot = keys.reduce((s, k) => s + (r.v[k] ?? 0), 0) || 1;
    let acc = 0;
    const seg: Record<string, [number, number]> = {};
    for (const k of keys) { const v = (r.v[k] ?? 0) / (share ? tot : 1); seg[k] = [acc, acc + v]; acc += v; }
    return { x: r.x, seg, tot };
  });
  const x = scaleTime().domain(extent(rows, (r) => r.x) as [Date, Date]).range([m.l, w - m.r]);
  const y = scaleLinear().domain([0, share ? 1 : yMax ?? max(data, (d) => d.seg[keys[keys.length - 1]][1]) ?? 1]).range([h - m.b, m.t]);
  if (!share && !yMax) y.nice();
  let tip: Tip = null;
  if (hx != null && data.length) {
    const i = bisector((d: { x: Date }) => +d.x).center(data, +x.invert(hx));
    const d = data[i], r = rows[i];
    tip = { x: x(d.x), y: m.t, body: <><b>{fmt.month(d.x)}</b>{[...keys].reverse().map((k) => <div class="tip-row"><i style={{ background: colors[k] }} />{names[k]}<span>{share ? fmt.pct(d.seg[k][1] - d.seg[k][0]) : yFmt(r.v[k] ?? 0)}</span></div>)}</> };
  }
  return (
    <Frame name={name} label={label} h={h} tip={tip} onLeave={() => setHx(null)} refEl={ref}
      foot={<ul class="legend">{keys.map((k) => <li><i class="sw box" style={{ background: colors[k] }} />{names[k]}</li>)}</ul>}>
      {w > 0 ? (
        <svg width={w} height={h} role="img" aria-label={label} onMouseMove={(e: any) => { const b = e.currentTarget.getBoundingClientRect(); const px = e.clientX - b.left; setHx(px >= m.l && px <= w - m.r ? px : null); }}>
          <YAxis y={y} w={w - m.r} left={m.l} fmtY={share ? (v) => fmt.pct(v) : yFmt} ticks={4} />
          <XAxis x={x} h={h - m.b} fmtX={(d) => fmt.monthShort(d)} ticks={ticksFor(w - m.l, 80)} />
          {keys.map((k) => (
            <path class="stack" style={{ fill: colors[k] }} d={d3area<typeof data[0]>().x((d) => x(d.x)).y0((d) => y(d.seg[k][0])).y1((d) => y(d.seg[k][1]))(data) ?? ""} />
          ))}
          {endLabels && data.length ? keys.map((k) => { const d = data[data.length - 1]; const [a, b] = d.seg[k]; const hh = y(a) - y(b); return hh >= 13 ? <text class="stack-lab" x={x(d.x) - 6} y={(y(a) + y(b)) / 2} dy="0.32em" text-anchor="end">{names[k]}</text> : null; }) : null}
          {tip ? <line class="cross" x1={tip.x} x2={tip.x} y1={m.t} y2={h - m.b} /> : null}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// heatmap: rows by columns, a diverging fill around zero, blank (a dash) where the sample is too small

export function Heatmap({ name, label, rows, cols, cell, rowNames, colNames, fmtV, minN = 100, legend }: {
  name: string; label: string; rows: string[]; cols: string[]; cell: (r: string, c: string) => { v: number | null; n: number } | null;
  rowNames: Record<string, string>; colNames: Record<string, string>; fmtV: (v: number) => string; minN?: number; legend?: ComponentChildren;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<[number, number] | null>(null);
  const LW = Math.min(150, w * 0.36);
  const cw = Math.min(120, Math.max(36, (w - LW) / cols.length));
  const ch = 30;
  const H = rows.length * ch + 26;
  const vals = rows.flatMap((r) => cols.map((c) => cell(r, c))).filter((x) => x && x.v != null && x.n >= minN).map((x) => Math.abs(x!.v as number));
  const lim = max(vals) ?? 0.1;
  const fill = (v: number) => {
    const t = Math.min(1, Math.abs(v) / lim);
    return `color-mix(in oklab, ${v >= 0 ? "var(--yes)" : "var(--no)"} ${Math.round(12 + t * 78)}%, var(--bg))`;
  };
  let tip: Tip = null;
  if (hov) {
    const [ri, ci] = hov, c = cell(rows[ri], cols[ci]);
    tip = { x: LW + ci * cw + cw / 2, y: 26 + ri * ch, body: <><b>{rowNames[rows[ri]]}, {colNames[cols[ci]]}</b><div>{c && c.v != null && c.n >= minN ? <>Skill {fmtV(c.v)}</> : "Too few markets to score"}</div><div>{fmt.int(c?.n ?? 0)} markets</div></> };
  }
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref} foot={legend}>
      {w > 0 ? (
        <svg width={Math.min(w, LW + cw * cols.length)} height={H} role="img" aria-label={label}>
          {cols.map((c, ci) => <text class="col-lab" x={LW + ci * cw + cw / 2} y={14} text-anchor="middle">{colNames[c]}</text>)}
          {rows.map((r, ri) => (
            <g>
              <text class="rlab" x={LW - 8} y={26 + ri * ch + ch / 2} dy="0.32em" text-anchor="end">{rowNames[r]}</text>
              {cols.map((c, ci) => {
                const v = cell(r, c);
                const ok = v && v.v != null && v.n >= minN;
                const bx = LW + ci * cw + 1, by = 26 + ri * ch + 1;
                return (
                  <g>
                    <rect x={bx} y={by} width={cw - 2} height={ch - 2} rx={3} style={{ fill: ok ? fill(v!.v as number) : "transparent" }} class={ok ? "" : "cell-empty"} />
                    <text x={bx + (cw - 2) / 2} y={by + (ch - 2) / 2} dy="0.32em" text-anchor="middle" class={"cell-v" + (ok && Math.abs(v!.v as number) / lim > 0.6 ? " on-dark" : "")}>{ok ? fmtV(v!.v as number) : "–"}</text>
                    <rect x={bx} y={by} width={cw - 2} height={ch - 2} class="hit" role="img" aria-label={`${rowNames[r]}, ${colNames[c]}: ${ok ? fmtV(v!.v as number) : "too few markets"}`} onMouseEnter={() => setHov([ri, ci])} />
                  </g>
                );
              })}
            </g>
          ))}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// dot plot: one row per item, one dot per series on a shared x

export function DotPlot({ name, label, rows, series, xFmt, xDomain, xTitle, refX }: {
  name: string; label: string; rows: { key: string; label: string; vals: Record<string, { v: number | null; n?: number }>; say?: ComponentChildren }[];
  series: { key: string; label: string; color: string }[]; xFmt: (v: number) => string; xDomain?: [number, number]; xTitle?: string;
  refX?: { x: number; label: string };
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<[number, string] | null>(null);
  const stacked = w < 560;
  const LW = stacked ? 0 : Math.min(250, w * 0.4);
  // a label too long for one line takes two, and its row grows to hold them
  const two = !stacked && rows.some((r) => r.label.length * 6.6 > LW - 10);
  const rowH = stacked ? 44 : two ? 40 : 30;
  const all = rows.flatMap((r) => Object.values(r.vals).map((x) => x.v)).filter((v): v is number => v != null);
  const lo0 = Math.min(min(all) ?? 0, refX?.x ?? Infinity), hi0 = Math.max(max(all) ?? 1, refX?.x ?? -Infinity), pad = (hi0 - lo0) * 0.08 || 0.1;
  const x = scaleLinear().domain(xDomain ?? [lo0 >= 0 && lo0 - pad < 0 ? 0 : lo0 - pad, hi0 + pad]).range([LW + 8, w - 16]).nice();
  const H = rows.length * rowH + 30 + (xTitle ? 16 : 0);
  const axisY = rows.length * rowH + 4;
  let tip: Tip = null;
  if (hov) {
    const r = rows[hov[0]], s = series.find((q) => q.key === hov[1])!, v = r.vals[hov[1]];
    tip = { x: x(v?.v ?? 0), y: hov[0] * rowH + rowH, body: r.say ? <div>{r.say}</div> : <><b>{r.label}</b><div class="tip-row"><i style={{ background: s.color }} />{s.label}<span>{v?.v != null ? xFmt(v.v) : "–"}</span></div>{v?.n != null ? <div>{fmt.int(v.n)} markets</div> : null}</> };
  }
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref}
      foot={<ul class="legend">{series.map((s) => <li><i class="sw dot" style={{ background: s.color }} />{s.label}</li>)}</ul>}>
      {w > 0 ? (
        <svg width={w} height={H} role="img" aria-label={label}>
          <XAxis x={x} h={axisY} fmtX={xFmt} ticks={ticksFor(w - LW, 70)} />
          {xTitle ? <text class="axis-title" x={w - 16} y={axisY + 34} text-anchor="end">{xTitle}</text> : null}
          {refX ? <g class="evmark"><line x1={x(refX.x)} x2={x(refX.x)} y1={0} y2={axisY} /></g> : null}
          {rows.map((r, i) => {
            const top = i * rowH;
            const cy = top + (stacked ? 30 : rowH / 2);
            const vs = series.map((s) => r.vals[s.key]?.v).filter((v): v is number => v != null);
            return (
              <g class={hov && hov[0] !== i ? "dimmed" : undefined}>
                {stacked ? <text class="rlab" x={0} y={top + 13}>{r.label}</text>
                  : two ? <foreignObject x={0} y={top + 2} width={LW - 10} height={rowH - 4}><div class="rlab-html dot-lab" title={r.label}>{r.label}</div></foreignObject>
                  : <text class="rlab" x={LW - 4} y={cy} dy="0.32em" text-anchor="end">{r.label}</text>}
                <line class="grid" x1={LW + 8} x2={w - 16} y1={cy} y2={cy} />
                {vs.length > 1 ? <line class="span" x1={x(min(vs)!)} x2={x(max(vs)!)} y1={cy} y2={cy} /> : null}
                {series.map((s) => { const v = r.vals[s.key]?.v; return v == null ? null : (
                  <g>
                    <circle cx={x(v)} cy={cy} r={hov && hov[0] === i && hov[1] === s.key ? 6.5 : 5} class="ringed" style={{ fill: s.color }} />
                    <circle cx={x(v)} cy={cy} r={11} class="hit" role="img" aria-label={`${r.label}, ${s.label}: ${xFmt(v)}`} onMouseEnter={() => setHov([i, s.key])} />
                  </g>
                ); })}
              </g>
            );
          })}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// a table view under a chart, collapsed by default: every value readable without hover

export function TableView({ cols, rows, caption }: { cols: { key: string; label: string; fmt?: (v: any, r: any) => ComponentChildren; num?: boolean }[]; rows: any[]; caption?: string }) {
  const [open, setOpen] = useState(false);
  useEffect(() => {}, []);
  return (
    <details class="tableview" open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary>{caption ?? "Show the numbers"}</summary>
      {open ? (
        <div class="tv-scroll">
          <table>
            <thead><tr>{cols.map((c) => <th class={c.num ? "num" : ""}>{c.label}</th>)}</tr></thead>
            <tbody>{rows.map((r) => <tr>{cols.map((c) => <td class={c.num ? "num" : ""}>{c.fmt ? c.fmt(r[c.key], r) : r[c.key] ?? "–"}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : null}
    </details>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// strip rows: one row per group, every item a faint dot on a shared (log) x, the median a dark tick, labelled at right

export type StripRow = { key: string; label: string; values: number[]; median: number; note: string };

export function StripRows({ name, label, rows, xDomain, xTicks, xFmt, refX, color = "var(--ink-2)" }: {
  name: string; label: string; rows: StripRow[]; xDomain: [number, number]; xTicks: number[]; xFmt: (v: number) => string; refX?: { x: number; label: string }; color?: string;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const stacked = w < 560;
  const LW = stacked ? 0 : 150, RW = stacked ? 0 : 150;
  const rowH = stacked ? 58 : 40, top = 22;
  const x = scaleLog().domain(xDomain).range([LW + 8, w - RW - 8]).clamp(true);
  const H = top + rows.length * rowH + 8;
  const tip: Tip = hov != null ? { x: x(rows[hov].median), y: top + hov * rowH + rowH, body: <><b>{rows[hov].label}</b><div>Median {xFmt(rows[hov].median)}</div><div>{rows[hov].note}</div></> } : null;
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={w} height={H} role="img" aria-label={label}>
          {xTicks.map((t, i) => <g class="axis"><line class="grid" x1={x(t)} x2={x(t)} y1={top - 4} y2={H - 4} /><text x={x(t)} y={12} text-anchor={i === 0 && x(t) < 24 ? "start" : i === xTicks.length - 1 && w - x(t) < 24 ? "end" : "middle"}>{xFmt(t)}</text></g>)}
          {refX ? <line class="ref" x1={x(refX.x)} x2={x(refX.x)} y1={top - 4} y2={H - 4} /> : null}
          {rows.map((r, i) => {
            const y0 = top + i * rowH, cy = y0 + (stacked ? 38 : rowH / 2);
            return (
              <g>
                {stacked ? <text class="rlab" x={0} y={y0 + 14}>{r.label}<tspan class="val muted" dx="8">{r.note}</tspan></text>
                  : <><text class="rlab" x={LW - 4} y={cy} dy="0.32em" text-anchor="end">{r.label}</text><text class="val muted" x={w - RW + 4} y={cy} dy="0.32em">{r.note}</text></>}
                {r.values.map((v, j) => <circle cx={x(v)} cy={cy + (((j * 7919) % 13) - 6) * 0.9} r={2.2} class="strip-dot" style={{ fill: color }} />)}
                <line class="strip-med" x1={x(r.median)} x2={x(r.median)} y1={cy - 11} y2={cy + 11} />
                <rect class="hit" x={0} y={y0} width={w} height={rowH} role="img" aria-label={`${r.label}: median ${xFmt(r.median)}, ${r.note}`} onMouseEnter={() => setHov(i)} />
              </g>
            );
          })}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// arrows: one value before and after something (fees), a hollow dot where it started and a head where it ended,
// in groups of rows (a price band, one row per venue)

export type ArrowItem = { key: string; color: string; from: number | null; to: number | null; tip: ComponentChildren; aria: string };
export type ArrowGroup = { key: string; label: string; items: ArrowItem[] };

export function Arrows({ name, label, groups, domain, fmtV, ticks, refX = 0, refLabel, legend, valueTitle }: {
  name: string; label: string; groups: ArrowGroup[]; domain: [number, number]; fmtV: (v: number) => string; ticks: number[];
  refX?: number; refLabel?: string; legend?: ComponentChildren; valueTitle?: string;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<[number, number] | null>(null);
  const stacked = w < 560;
  const LW = stacked ? 0 : 96;
  // each arrow's end value sits in its own column at the right, in the arrow's colour, so no number lands on a mark
  const VW = 52;
  const itemH = 16, gap = stacked ? 24 : 12, top = 28;
  const ys: number[][] = [];
  let yy = top;
  for (const g of groups) { yy += stacked ? 16 : 0; ys.push(g.items.map((_, j) => yy + j * itemH + itemH / 2)); yy += g.items.length * itemH + gap; }
  const H = yy + (refLabel ? 14 : 0);
  const x = scaleLinear().domain(domain).range([LW + 10, Math.max(LW + 100, w - VW - 14)]);
  const tip: Tip = hov ? { x: x(groups[hov[0]].items[hov[1]].to ?? refX), y: ys[hov[0]][hov[1]] + 6, body: groups[hov[0]].items[hov[1]].tip } : null;
  return (
    <Frame name={name} label={label} h={H} tip={tip} onLeave={() => setHov(null)} refEl={ref} foot={legend}>
      {w > 0 ? (
        <svg width={w} height={H} role="img" aria-label={label}>
          <g class="axis x">{ticks.map((t) => <g><line class="grid" x1={x(t)} x2={x(t)} y1={top - 8} y2={H - 6} /><text x={x(t)} y={12} text-anchor="middle">{fmtV(t)}</text></g>)}</g>
          {valueTitle ? <text class="axis-title" x={w} y={12} text-anchor="end">{valueTitle}</text> : null}
          <line class="base" x1={x(refX)} x2={x(refX)} y1={top - 8} y2={H - 6} />
          {refLabel ? <text class="note-lab" x={x(refX)} y={H - 2} text-anchor="middle">{refLabel}</text> : null}
          {groups.map((g, i) => (
            <g class={hov && hov[0] !== i ? "dimmed" : undefined}>
              {i > 0 ? <line class="rung-sep" x1={0} x2={w} y1={ys[i][0] - itemH / 2 - gap / 2 - (stacked ? 16 : 0)} y2={ys[i][0] - itemH / 2 - gap / 2 - (stacked ? 16 : 0)} /> : null}
              <text class="rlab" x={stacked ? 0 : LW - 8} y={stacked ? ys[i][0] - itemH / 2 - 6 : (ys[i][0] + ys[i][ys[i].length - 1]) / 2} dy="0.32em" text-anchor={stacked ? "start" : "end"}>{g.label}</text>
              {g.items.map((it, j) => {
                const y = ys[i][j];
                if (it.from == null || it.to == null) return null;
                const x0 = x(it.from), x1 = x(it.to), dir = x1 >= x0 ? 1 : -1, long = Math.abs(x1 - x0) > 7;
                return (
                  <g>
                    {long ? <line x1={x0} x2={x1 - dir * 5} y1={y} y2={y} class="arrow-ln" style={{ stroke: it.color }} /> : null}
                    {long ? <path d={`M${x1},${y}L${x1 - dir * 7},${y - 4}L${x1 - dir * 7},${y + 4}Z`} style={{ fill: it.color }} /> : <circle cx={x1} cy={y} r={3.5} style={{ fill: it.color }} />}
                    <circle cx={x0} cy={y} r={3.5} class="hollow" style={{ stroke: it.color }} />
                    <text class="val arrow-val" x={w} y={y} dy="0.32em" text-anchor="end" style={{ fill: it.color }}>{fmtV(it.to)}</text>
                    <rect class="hit" x={0} y={y - itemH / 2} width={w} height={itemH} role="img" aria-label={it.aria} onMouseEnter={() => setHov([i, j])} />
                  </g>
                );
              })}
            </g>
          ))}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// a flow: each group on the left (the favourite 30 days out stayed, or changed) splits into its outcomes on the right
// (the favourite a day out was right, or wrong), bands as tall as their count, each named with its count

export type FlowLink = { from: string; to: string; value: number; color: string; tip: ComponentChildren; aria: string };

export function Flow({ name, label, froms, tos, links, fmtV = (v) => fmt.int(v), h = 260, leftTitle, rightTitle }: {
  name: string; label: string; froms: { key: string; label: string }[]; tos: { key: string; label: string }[]; links: FlowLink[];
  fmtV?: (v: number) => string; h?: number; leftTitle?: string; rightTitle?: string;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const narrow = w < 560;
  const top = 22, gapPx = 18, nodeW = 12;
  const LW = narrow ? 112 : 190, RW = narrow ? 112 : 190;
  const total = links.reduce((a, l) => a + l.value, 0) || 1;
  const usable = h - top - 8 - gapPx * Math.max(froms.length, tos.length) ;
  // a group too small to see still gets 8px, so its band and its label can be found
  const px = (v: number) => Math.max(8, (v / total) * usable);
  const place = (nodes: { key: string }[], side: "from" | "to") => {
    let yy = top; const out: Record<string, { y0: number; y1: number; v: number }> = {};
    for (const nd of nodes) { const v = links.filter((l) => l[side] === nd.key).reduce((a, l) => a + l.value, 0); const hh = px(v); out[nd.key] = { y0: yy, y1: yy + hh, v }; yy += hh + gapPx; }
    return out;
  };
  const L = place(froms, "from"), R = place(tos, "to");
  const xa = LW, xb = Math.max(LW + 60, w - RW);
  const offL: Record<string, number> = {}, offR: Record<string, number> = {};
  const bands = links.map((l) => {
    const hh = Math.max(2, (l.value / Math.max(1, L[l.from].v)) * (L[l.from].y1 - L[l.from].y0));
    const hr = Math.max(2, (l.value / Math.max(1, R[l.to].v)) * (R[l.to].y1 - R[l.to].y0));
    const a0 = L[l.from].y0 + (offL[l.from] ?? 0), b0 = R[l.to].y0 + (offR[l.to] ?? 0);
    offL[l.from] = (offL[l.from] ?? 0) + hh; offR[l.to] = (offR[l.to] ?? 0) + hr;
    const xm = (xa + nodeW + xb) / 2;
    const d = `M${xa + nodeW},${a0}C${xm},${a0} ${xm},${b0} ${xb},${b0}L${xb},${b0 + hr}C${xm},${b0 + hr} ${xm},${a0 + hh} ${xa + nodeW},${a0 + hh}Z`;
    return { l, d, ym: (a0 + hh / 2 + b0 + hr / 2) / 2 };
  });
  const tip: Tip = hov != null ? { x: (xa + xb) / 2, y: bands[hov].ym, body: links[hov].tip } : null;
  return (
    <Frame name={name} label={label} h={h} tip={tip} onLeave={() => setHov(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={w} height={h} role="img" aria-label={label}>
          {leftTitle ? <text class="axis-title" x={0} y={12}>{leftTitle}</text> : null}
          {rightTitle ? <text class="axis-title" x={w} y={12} text-anchor="end">{rightTitle}</text> : null}
          {bands.map((b, i) => <path d={b.d} class={"flow-band" + (hov != null && hov !== i ? " dimmed" : "")} style={{ fill: b.l.color }} role="img" aria-label={b.l.aria} onMouseEnter={() => setHov(i)} />)}
          {froms.map((nd) => { const p = L[nd.key]; return <g><rect x={xa} y={p.y0} width={nodeW} height={p.y1 - p.y0} class="flow-node" />
            <text class="rlab" x={xa - 8} y={(p.y0 + p.y1) / 2 - 7} dy="0.32em" text-anchor="end">{nd.label}</text>
            <text class="val muted" x={xa - 8} y={(p.y0 + p.y1) / 2 + 8} dy="0.32em" text-anchor="end">{fmtV(p.v)}</text></g>; })}
          {tos.map((nd) => { const p = R[nd.key]; return <g><rect x={xb} y={p.y0} width={nodeW} height={p.y1 - p.y0} class="flow-node" />
            <text class="rlab" x={xb + nodeW + 8} y={(p.y0 + p.y1) / 2 - 7} dy="0.32em">{nd.label}</text>
            <text class="val muted" x={xb + nodeW + 8} y={(p.y0 + p.y1) / 2 + 8} dy="0.32em">{fmtV(p.v)}</text></g>; })}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// a slope: each group's line from one share (left) to another (right), the value at both ends and the name on the
// right, labels pushed apart so none overlaps

export type SlopeRow = { key: string; label: string; a: number; b: number; strong?: boolean; tip: ComponentChildren; aria: string };

export function Slope({ name, label, rows, aTitle, bTitle, aShort, bShort, fmtV, h = 320, maxW = 680 }: {
  name: string; label: string; rows: SlopeRow[]; aTitle: string; bTitle: string; aShort?: string; bShort?: string; fmtV: (v: number) => string; h?: number; maxW?: number;
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const W = Math.min(w, maxW);
  const narrow = W < 520;
  // the right-hand labels carry the names, so they get the width the longest one needs
  const RW = Math.min(230, Math.max(...rows.map((r) => r.label.length * 6.8 + 52))), LW = narrow ? 52 : 200, top = 34, bot = 14;
  const xa = LW, xb = Math.max(LW + 80, W - RW);
  const hi = Math.max(...rows.flatMap((r) => [r.a, r.b]), 0.01);
  const y = scaleLinear().domain([0, hi]).range([h - bot, top]);
  // labels at each end, pushed apart to 15px and kept inside the chart
  const spread = (vals: { i: number; y: number }[]) => {
    const s = [...vals].sort((p, q) => p.y - q.y);
    for (let k = 1; k < s.length; k++) if (s[k].y - s[k - 1].y < 15) s[k].y = s[k - 1].y + 15;
    const over = s.length ? s[s.length - 1].y - (h - 4) : 0;
    if (over > 0) { s[s.length - 1].y -= over; for (let k = s.length - 2; k >= 0; k--) if (s[k + 1].y - s[k].y < 15) s[k].y = s[k + 1].y - 15; }
    return Object.fromEntries(s.map((v) => [v.i, v.y]));
  };
  const la = spread(rows.map((r, i) => ({ i, y: y(r.a) }))), lb = spread(rows.map((r, i) => ({ i, y: y(r.b) })));
  const tip: Tip = hov != null ? { x: (xa + xb) / 2, y: (y(rows[hov].a) + y(rows[hov].b)) / 2, body: rows[hov].tip } : null;
  return (
    <Frame name={name} label={label} h={h} tip={tip} onLeave={() => setHov(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={W} height={h} role="img" aria-label={label}>
          <text class="axis-title" x={xa} y={14} text-anchor="middle">{narrow ? aShort ?? aTitle : aTitle}</text>
          <text class="axis-title" x={xb} y={14} text-anchor="middle">{narrow ? bShort ?? bTitle : bTitle}</text>
          <line class="base" x1={xa} x2={xa} y1={top - 8} y2={h - bot} />
          <line class="base" x1={xb} x2={xb} y1={top - 8} y2={h - bot} />
          {rows.map((r, i) => {
            const cls = "slope-ln" + (r.strong ? " strong" : "") + (hov != null && hov !== i ? " dim" : "");
            return (
              <g class={cls}>
                <line x1={xa} x2={xb} y1={y(r.a)} y2={y(r.b)} />
                <circle cx={xa} cy={y(r.a)} r={3.5} />
                <circle cx={xb} cy={y(r.b)} r={3.5} />
                {Math.abs(la[i] - y(r.a)) > 2 ? <line class="leader" x1={xa - 4} x2={xa - 8} y1={y(r.a)} y2={la[i]} /> : null}
                {Math.abs(lb[i] - y(r.b)) > 2 ? <line class="leader" x1={xb + 4} x2={xb + 8} y1={y(r.b)} y2={lb[i]} /> : null}
                {narrow ? <text class="val" x={xa - 10} y={la[i]} dy="0.32em" text-anchor="end">{fmtV(r.a)}</text>
                  : <text class="slope-lab" x={xa - 10} y={la[i]} dy="0.32em" text-anchor="end">{r.label}{"  "}<tspan class="val">{fmtV(r.a)}</tspan></text>}
                <text class="slope-lab" x={xb + 10} y={lb[i]} dy="0.32em"><tspan class="val">{fmtV(r.b)}</tspan>{"  "}{r.label}</text>
                <line class="hit-ln" x1={xa} x2={xb} y1={y(r.a)} y2={y(r.b)} role="img" aria-label={r.aria} onMouseEnter={() => setHov(i)} />
              </g>
            );
          })}
        </svg>
      ) : null}
    </Frame>
  );
}

// ---------------------------------------------------------------------------------------------------------------
// price paths before a dated event: for each event and venue, the price 30 days, 7 days and 1 day before, joined
// on one upright line at the event's date, so a line that climbs is a market that saw it coming

export type PathMark = { key: string; x: Date; color: string; prices: [number | null, number | null, number | null]; tip: ComponentChildren; aria: string; dx?: number };

export function EventPaths({ name, label, marks, pick, h = 280, xFmt, refY = 0.5, note }: {
  name: string; label: string; marks: PathMark[]; pick: 0 | 1 | 2; h?: number; xFmt: (v: Date) => string; refY?: number;
  note?: { key: string; label: string };
}) {
  const [ref, w] = useWidth();
  const [hov, setHov] = useState<number | null>(null);
  const m = { t: 14, r: 14, b: 28, l: 44 };
  const xs = marks.map((d) => +d.x);
  const pad = 20 * 86400000;
  const x = scaleTime().domain([new Date(Math.min(...xs) - pad), new Date(Math.max(...xs) + pad)]).range([m.l, w - m.r]);
  const y = scaleLinear().domain([0, 1]).range([h - m.b, m.t]);
  const px = (d: PathMark) => x(d.x) + (d.dx ?? 0);
  const tip: Tip = hov != null ? { x: px(marks[hov]), y: y(marks[hov].prices[pick] ?? 0.5), body: marks[hov].tip } : null;
  const noted = note ? marks.find((d) => d.key === note.key) : undefined;
  return (
    <Frame name={name} label={label} h={h} tip={tip} onLeave={() => setHov(null)} refEl={ref}>
      {w > 0 ? (
        <svg width={w} height={h} role="img" aria-label={label}>
          <YAxis y={y} w={w - m.r} left={m.l} fmtY={fmt.axisCents} values={[0, 0.25, 0.5, 0.75, 1]} />
          <XAxis x={x} h={h - m.b} fmtX={xFmt} ticks={ticksFor(w - m.l, 90)} />
          <line class="ref" x1={m.l} x2={w - m.r} y1={y(refY)} y2={y(refY)} />
          {marks.map((d, i) => {
            const pts = d.prices.map((p, k) => (p == null ? null : { k, y: y(p) })).filter(Boolean) as { k: number; y: number }[];
            if (!pts.length) return null;
            const cx = px(d);
            return (
              <g class={"epath" + (hov != null && hov !== i ? " dim" : "")}>
                {pts.length > 1 ? <polyline points={pts.map((p) => `${cx},${p.y}`).join(" ")} style={{ stroke: d.color }} /> : null}
                {pts.map((p) => p.k === pick
                  ? <circle cx={cx} cy={p.y} r={4.5} class="ringed" style={{ fill: d.color }} />
                  : <circle cx={cx} cy={p.y} r={p.k === 0 ? 3 : 2.2} class="hollow" style={{ stroke: d.color }} />)}
                <rect class="hit" x={cx - 5} width={10} y={Math.min(...pts.map((p) => p.y)) - 6} height={Math.max(12, Math.max(...pts.map((p) => p.y)) - Math.min(...pts.map((p) => p.y)) + 12)} role="img" aria-label={d.aria} onMouseEnter={() => setHov(i)} />
              </g>
            );
          })}
          {noted && noted.prices[pick] != null ? (() => { const cx = px(noted), right = cx < w * 0.6; return <text class="note-lab" x={cx + (right ? 10 : -10)} y={y(noted.prices[pick]!)} dy="0.32em" text-anchor={right ? "start" : "end"}>{note!.label}</text>; })() : null}
        </svg>
      ) : null}
    </Frame>
  );
}

export { scaleSqrt };
