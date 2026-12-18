// The climate band: a climatologist's monthly normals chart. For each month a bar runs from the county's normal
// low to its normal high; two dashed lines carry the same for the average of all counties, so a reader sees at a
// glance whether summers run hotter and winters milder than the country's. The chart module has no form for a
// floating range by month, so it is drawn here, to the module's bar: marks labelled directly, a tooltip on hover and
// keyboard focus that the card's `say` turns into a sentence, and a check at phone width.
import * as C from './charts.js'

let tip = null
function showTip(ev, node, lines, d) {
  if (!tip) {
    tip = document.createElement('div')
    tip.className = 'fx-tip'
    tip.setAttribute('role', 'status')
    document.body.append(tip)
  }
  let said = null
  for (let n = node; n && !said; n = n.parentNode) if (typeof n.__say === 'function') said = n.__say(lines, d)
  tip.classList.toggle('fx-tip--said', Boolean(said))
  tip.replaceChildren()
  if (said) {
    const s = document.createElement('span')
    s.className = 'fx-tip__said'
    s.textContent = said
    tip.append(s)
  } else for (const l of lines) tip.append(Object.assign(document.createElement('span'), { textContent: l }))
  const r = node.getBoundingClientRect()
  const x = ev && ev.pageX ? ev.pageX : r.left + scrollX + r.width / 2
  const y = ev && ev.pageY ? ev.pageY : r.top + scrollY
  tip.style.display = 'block'
  const w = tip.offsetWidth
  tip.style.left = `${Math.max(8, Math.min(x + 14, scrollX + innerWidth - w - 8))}px`
  tip.style.top = `${y + 14}px`
}
const hideTip = () => tip && (tip.style.display = 'none')

/**
 * climateBand(el, months, opts): months = [{ month, low, high, refLow, refHigh }] January first, in °F.
 * opts: name (the county's short name), refName (what the dashed lines are), height.
 */
export function climateBand(el, monthsIn, optsIn = {}) {
  el.__args = { months: monthsIn, opts: optsIn }
  const draw = () => {
    const { months, opts } = el.__args
    const { name = 'This county', refName = 'All counties', height } = opts
    const w = Math.max(280, el.clientWidth || 600)
    const narrow = w < 520
    const ht = height || (narrow ? 250 : 290)
    const m = { t: 22, r: narrow ? 12 : 118, b: 26, l: 38 }
    const vals = months.flatMap((d) => [d.low, d.high, d.refLow, d.refHigh]).filter(Number.isFinite)
    const y = d3.scaleLinear().domain([Math.min(0, d3.min(vals) - 4), d3.max(vals) + 6]).nice().range([ht - m.b, m.t])
    const x = d3.scaleBand().domain(months.map((d) => d.month)).range([m.l, w - m.r]).padding(narrow ? 0.38 : 0.45)
    const svg = d3.create('svg').attr('viewBox', `0 0 ${w} ${ht}`).attr('width', w).attr('height', ht).attr('role', 'img')
      .attr('aria-label', `${name}: normal monthly lows and highs, against ${refName.toLowerCase()}`)
    svg.append('g').attr('class', 'fx-grid').selectAll('line').data(y.ticks(5)).join('line')
      .attr('x1', m.l).attr('x2', w - m.r).attr('y1', y).attr('y2', y).attr('stroke', C.token('--grid'))
    svg.append('g').selectAll('text').data(y.ticks(5)).join('text').attr('x', m.l - 6).attr('y', (v) => y(v) + 4)
      .attr('text-anchor', 'end').attr('class', 'fx-axis').attr('fill', C.token('--text-muted')).attr('font-size', 11).text((v) => `${v}°`)
    svg.append('g').selectAll('text').data(months).join('text').attr('x', (d) => x(d.month) + x.bandwidth() / 2).attr('y', ht - 8)
      .attr('text-anchor', 'middle').attr('fill', C.token('--text-muted')).attr('font-size', 11).text((d) => (narrow ? d.month[0] : d.month))
    // The country's average, dashed, under the county's bars.
    const cx = (d) => x(d.month) + x.bandwidth() / 2
    const bw = Math.min(x.bandwidth(), 26)
    for (const [k, label] of [['refHigh', 'highs'], ['refLow', 'lows']]) {
      const pts = months.filter((d) => Number.isFinite(d[k]))
      svg.append('path').attr('d', d3.line().x(cx).y((d) => y(d[k])).curve(d3.curveMonotoneX)(pts))
        .attr('fill', 'none').attr('stroke', C.token('--text-muted')).attr('stroke-width', 1.5).attr('stroke-dasharray', '4 4')
      if (!narrow && pts.length) svg.append('text').attr('x', cx(pts.at(-1)) + bw / 2 + 14).attr('y', y(pts.at(-1)[k]) + 4)
        .attr('fill', C.token('--text-muted')).attr('font-size', 11).text(`All counties, ${label}`)
    }
    const g = svg.append('g').selectAll('g').data(months.filter((d) => Number.isFinite(d.low) && Number.isFinite(d.high))).join('g')
      .attr('tabindex', 0).attr('class', 'climate-month')
      .attr('aria-label', (d) => `${d.month}: ${Math.round(d.low)} to ${Math.round(d.high)} degrees`)
    g.append('rect').attr('x', (d) => cx(d) - bw / 2).attr('width', bw).attr('rx', bw / 2)
      .attr('y', (d) => y(d.high)).attr('height', (d) => Math.max(2, y(d.low) - y(d.high)))
      .attr('fill', C.token('--accent'))
    // Every month's high above its bar and low below it on a wide screen; on a phone, the hottest and coldest only.
    const hot = d3.greatest(months, (d) => d.high)
    const cold = d3.least(months, (d) => d.low)
    const labelled = (d) => !narrow || d === hot || d === cold
    g.filter(labelled).append('text').attr('x', cx).attr('y', (d) => y(d.high) - 5).attr('text-anchor', 'middle')
      .attr('font-size', 11).attr('font-weight', 600).attr('fill', C.token('--text-strong')).text((d) => `${Math.round(d.high)}°`)
    g.filter(labelled).append('text').attr('x', cx).attr('y', (d) => y(d.low) + 14).attr('text-anchor', 'middle')
      .attr('font-size', 11).attr('fill', C.token('--text-muted')).text((d) => `${Math.round(d.low)}°`)
    const lines = (d) => [d.month, `${name}: ${Math.round(d.low)}°F to ${Math.round(d.high)}°F`, `${refName}: ${Math.round(d.refLow)}°F to ${Math.round(d.refHigh)}°F`]
    g.on('mouseenter', function (ev, d) { showTip(ev, this, lines(d), d) }).on('mousemove', function (ev, d) { showTip(ev, this, lines(d), d) })
      .on('mouseleave', hideTip).on('focus', function (ev, d) { showTip(null, this, lines(d), d) }).on('blur', hideTip)
    // The key for the two marks that carry no name of their own.
    const key = d3.create('div').attr('class', 'legend climate-key')
    key.append('span').html(`<i style="background:${C.token('--accent')};border-radius:6px"></i>`).append('span').text(`${name}, normal low to high`)
    key.append('span').html(`<i style="height:0;border-top:2px dashed ${C.token('--text-muted')};background:none"></i>`).append('span').text(`${refName}`)
    el.replaceChildren(svg.node(), key.node())
  }
  draw()
  if (!el.__ro) {
    let last = el.clientWidth
    el.__ro = new ResizeObserver(() => {
      if (Math.abs(el.clientWidth - last) < 4) return
      last = el.clientWidth
      draw()
    })
    el.__ro.observe(el)
  }
  el.__redraw = draw
}
