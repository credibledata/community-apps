import * as S from './scope.js'
import * as C from './charts.js'
import { cards } from './card.js'

const $ = (sel, root = document) => root.querySelector(sel)

// Straight segments between points on every line chart: the shared charts smooth a series of 24 points or more,
// and a smoothed curve draws values the data does not hold.
d3.curveMonotoneX = d3.curveLinear

/** h('div', { class: 'x', text: 'y', onclick }, ...children): a small element builder. */
function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag)
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue
    if (k === 'text') el.textContent = v
    else if (k === 'class') el.className = v
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v)
    else el.setAttribute(k, v === true ? '' : v)
  }
  el.append(...kids.flat().filter((k) => k !== null && k !== undefined && k !== false))
  return el
}

// ---- State: the route and the scope, both in the address ----

const known = {} // filled by boot() from distinct-value queries
let route = { view: 'overview', id: null, compare: [] }
let scope = { ...S.DEFAULT_SCOPE }

// ---- Theme and mode: the app's theme is data-theme on <html>; data-mode fixes light or dark, else the reader's
// system setting decides. ?theme= and ?mode= in the address override both, for a preview or a screenshot. ----
{
  const p = new URLSearchParams(location.search)
  if (p.get('theme')) document.documentElement.dataset.theme = p.get('theme')
  if (['light', 'dark'].includes(p.get('mode'))) document.documentElement.dataset.mode = p.get('mode')
}
// The host's mode. Credible, or Publisher's own viewer, shows the app in a frame and tells it which mode its reader
// chose (publisher:color-scheme, on load and on every change). The frame follows it unless the address fixes one (?mode=),
// and answers publisher:color-scheme-applied, so the host knows this app draws dark itself and stops holding its
// frame light. It also asks once on start, in case the host spoke before the frame was listening.
if (window.parent !== window) {
  const fixed = ['light', 'dark'].includes(new URLSearchParams(location.search).get('mode'))
  addEventListener('message', (e) => {
    const d = e.data
    if (e.source !== window.parent || !d || d.type !== 'publisher:color-scheme' || !['light', 'dark'].includes(d.mode)) return
    if (!fixed && document.documentElement.dataset.mode !== d.mode) document.documentElement.dataset.mode = d.mode // the same mode again redraws nothing
    e.source.postMessage({ type: 'publisher:color-scheme-applied', mode: fixed ? document.documentElement.dataset.mode : d.mode }, e.origin === 'null' ? '*' : e.origin)
  })
  // The request carries nothing; it goes to the host's own origin where the browser says it, else to any.
  window.parent.postMessage({ type: 'publisher:color-scheme-request' }, location.ancestorOrigins?.[0] || '*')
}
/** Charts read their colours when they draw, so a new theme or mode draws every loaded card again, in place. */
function recolour() {
  for (const c of document.querySelectorAll('#main article.card')) if (c.__loaded && c.__spec) c.__update?.(c.__spec)
}
matchMedia('(prefers-color-scheme: dark)').addEventListener('change', recolour)
new MutationObserver(recolour).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'data-mode'] })

// ---- Queries: one request per distinct text, at most four in flight ----

const cache = new Map()
const queue = []
let inFlight = 0
function pump() {
  while (inFlight < 4 && queue.length) {
    const job = queue.shift()
    inFlight++
    job().finally(() => {
      inFlight--
      pump()
    })
  }
}
export function query(q) {
  if (!cache.has(q)) {
    const p = new Promise((resolve, reject) => {
      queue.push(() => Publisher.query(S.MODEL, q).then(resolve, reject))
      pump()
    })
    p.catch(() => cache.delete(q))
    cache.set(q, p)
  }
  return cache.get(q)
}

// ---- Navigation ----

function go(nextRoute, nextScope = scope, { push = true, toTop = push } = {}) {
  route = nextRoute
  scope = nextScope
  const hash = S.buildHash(route, scope)
  if (hash !== location.hash) history[push ? 'pushState' : 'replaceState'](null, '', hash)
  render({ toTop })
}
const setScope = (patch) => go(route, { ...scope, ...patch }, { push: false })
const toggleScope = (key, value) => setScope({ [key]: scope[key] === value ? S.DEFAULT_SCOPE[key] : value })
const openEntity = (id) => go({ view: S.ENTITY.view, id, compare: [] })
const linkTo = (view, id = null, compare = []) => S.buildHash({ view, id, compare }, scope)

// ---- Compare: the entities picked to set side by side, kept until the page reloads. The header's Compare link
// carries and counts them, so a + on a ranked list shows where it went. The Compare view shows what its own address
// holds, so Back and Forward show each step; opening it with picks in the address makes them the picks. Pass
// `inCompare` and `onCompare: toggleCompare` to every ranked list of entities. ----

let picked = []
/** The picks a control on this view acts on: the Compare view's own, elsewhere the kept ones. */
const current = () => (route.view === 'compare' ? route.compare : picked)
const inCompare = (id) => current().some((x) => String(x) === String(id))
/** A control to focus once the next view is drawn, such as the next × after one is pressed. */
let focusNext = null
/** Open Compare with `ids`; past the limit the oldest picks go, as with the +. Changing the picks on Compare itself
 *  keeps the reader's place (`toTop: false`). */
function goCompare(ids, { toTop = true } = {}) {
  picked = ids.slice(-S.COMPARE_MAX)
  go({ view: 'compare', id: null, compare: picked }, scope, { toTop })
}
function toggleCompare(id) {
  const ids = inCompare(id) ? current().filter((x) => String(x) !== String(id)) : [...current(), id]
  if (route.view === 'compare') goCompare(ids, { toTop: false })
  else {
    picked = ids.slice(-S.COMPARE_MAX)
    showPicked()
  }
}
/** The header's Compare link, and the + on every ranked list on the page, not only the one clicked. */
function showPicked() {
  const a = $('.app-nav a[data-view="compare"]')
  if (a) {
    a.href = linkTo('compare', null, picked)
    // The count is drawn by the stylesheet, so the link's own text stays "Compare" for whatever reads it.
    if (picked.length) a.dataset.count = picked.length
    else delete a.dataset.count
    a.setAttribute('aria-label', picked.length ? `Compare, ${picked.length} picked` : 'Compare')
  }
  for (const b of document.querySelectorAll('#main .rt__act button')) {
    const on = inCompare(b.closest('tr')?.dataset.id)
    const name = (b.getAttribute('aria-label') || '').replace(/^(Add|Remove) /, '').replace(/ (to|from) compare$/, '')
    b.textContent = on ? '✓' : '+'
    b.setAttribute('aria-pressed', String(on))
    b.setAttribute('aria-label', `${on ? 'Remove' : 'Add'} ${name} ${on ? 'from' : 'to'} compare`)
  }
}

window.addEventListener('popstate', () => {
  ;({ route, scope } = S.parseHash(location.hash, known))
  render({ toTop: true })
})

// ---- Tiles: a card that loads its queries when it comes near the screen ----
// The card itself is card.js, shared and copied whole: never a tile() of the app's own (reference/app-frame.md).
const { tile, shareView, askCredible, inCredible } = cards({ query, linkTo, state: () => ({ scope, route, known }), epoch: () => epoch })

let epoch = 0
const io = new IntersectionObserver(
  (entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue
      io.unobserve(e.target)
      e.target.__load()
    }
  },
  { rootMargin: '400px' }
)

/**
 * Prose with bold entities: prose(['', { b: 'Idaho' }, ' grew fastest']) or a plain string. A lede or a finding is a
 * sentence built from the data, and the entity it names is bold.
 */
const prose = (parts) =>
  !parts ? [] : typeof parts === 'string' ? [parts] : parts.map((p) => (p && typeof p === 'object' ? h('strong', { text: String(p.b ?? '') }) : String(p ?? '')))

/**
 * A box for a chart from the chart module, which sizes itself to the box's width and redraws when it changes. A card
 * drawn again in place reuses its boxes in order, so its charts move rather than redraw.
 */
const chartBox = (body, size = '') => {
  const reuse = body.__pool?.shift()
  if (!reuse) return body.appendChild(h('div', { class: `chart ${size}` }))
  reuse.className = `chart ${size}`
  return body.appendChild(reuse)
}

const section = (title, sub, ...cards) =>
  h('section', { class: 'section' }, h('div', { class: 'section__head' }, h('h2', { text: title }), sub && h('p', { text: sub })), h('div', { class: 'grid-2' }, ...cards))

// ---- The scope bar: shown on every view that the scope filters ----

const SCOPED = new Set(['explore', 'records', 'compare', S.ENTITY.view])

function renderScope() {
  const bar = $('#scope')
  bar.hidden = !SCOPED.has(route.view)
  if (bar.hidden) return
  // The sentence look reads "Showing <select> in <select>": each SCOPE entry's `word` goes before its select.
  const sentence = document.body.dataset.filters === 'sentence'
  // An entity's page and Compare pick the entity themselves: a scope key on its field would read "All" beside it.
  const skip = S.skipFor(route.view)
  const controls = []
  for (const [key, spec] of Object.entries(S.SCOPE)) {
    if (skip.includes(key)) continue
    if (spec.type === 'flag') {
      controls.push(h('button', { class: 'btn', type: 'button', 'aria-pressed': String(scope[key]), text: spec.label(true), onclick: () => setScope({ [key]: !scope[key] }) }))
      continue
    }
    const values = spec.type === 'pick' ? known[key] : range(...known[spec.range])
    const sel = h('select', { 'aria-label': key, onchange: (e) => setScope({ [key]: parse(spec, e.target.value) }) },
      h('option', { value: '', text: spec.type === 'pick' ? `All` : spec.type === 'from' ? 'Earliest' : 'Latest' }),
      ...values.map((v) => h('option', { value: v, text: spec.type === 'pick' ? spec.label(v) : v, selected: scope[key] !== null && String(scope[key]) === String(v) })))
    controls.push(h('label', {}, sentence ? spec.word ?? key : key[0].toUpperCase() + key.slice(1), sel))
  }
  const had = new Set([...document.querySelectorAll('#scope-bar .chip')].map((c) => c.dataset.label))
  const chips = h('div', { class: 'chips' }, ...S.scopeChips(scope, skip).map((c) =>
    h('span', { class: `chip${had.has(c.label) || !C.MOTION ? '' : ' is-new'}`, 'data-label': c.label }, c.label, h('button', { type: 'button', 'aria-label': `Clear ${c.label}`, text: '×', onclick: () => setScope(c.clear) }))))
  const end = h('div', { class: 'scope__end' },
    h('button', { class: 'btn', type: 'button', text: 'Reset', onclick: () => setScope({ ...S.DEFAULT_SCOPE }) }),
    h('button', { class: 'btn btn--primary', type: 'button', text: 'Copy link', onclick: () => navigator.clipboard?.writeText(location.href) }))
  $('#scope-bar').replaceChildren(...controls, chips, end)
}
const range = (lo, hi) => Array.from({ length: hi - lo + 1 }, (_, i) => lo + i)
const parse = (spec, v) => (v === '' ? null : spec.type === 'pick' ? v : Number(v))

// ---- Search: find an entity by name or id, open its page. The header's box, and the first screen's "find yours". ----

function wireSearch(input = $('#search'), list = $('#search-list')) {
  let hits = []
  let active = -1
  const close = () => {
    list.hidden = true
    input.setAttribute('aria-expanded', 'false')
    input.setAttribute('aria-activedescendant', '')
    active = -1
  }
  const show = () => {
    list.replaceChildren(...hits.map((id, i) =>
      h('li', { role: 'option', id: `${list.id}-${i}`, 'aria-selected': String(i === active), text: S.ENTITY.label(id), onmousedown: (e) => (e.preventDefault(), pick(id)) })))
    list.hidden = !hits.length
    input.setAttribute('aria-expanded', String(!list.hidden))
    input.setAttribute('aria-activedescendant', active >= 0 ? `${list.id}-${active}` : '')
  }
  const pick = (id) => {
    input.value = ''
    close()
    openEntity(id)
  }
  input.addEventListener('input', () => {
    const t = input.value.trim().toLowerCase()
    // Names that start with what was typed come first: "Ida" should find Idaho before Florida.
    const label = (id) => S.ENTITY.label(id).toLowerCase()
    const starts = t ? known.entity.filter((id) => label(id).startsWith(t) || label(id).includes(` ${t}`)) : []
    hits = t ? [...starts, ...known.entity.filter((id) => label(id).includes(t) && !starts.includes(id))].slice(0, 8) : []
    active = hits.length ? 0 : -1
    show()
  })
  input.addEventListener('keydown', (e) => {
    if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && hits.length) {
      e.preventDefault()
      active = (active + (e.key === 'ArrowDown' ? 1 : -1) + hits.length) % Math.max(1, hits.length)
      show()
    } else if (e.key === 'Enter' && hits[active] !== undefined) pick(hits[active])
    else if (e.key === 'Escape') close()
  })
  input.addEventListener('blur', close)
}

// ---- Keeping the reader's place: what they clicked stays where it was on screen while cards around it change ----

let lastCard = null
addEventListener('pointerdown', (e) => (lastCard = e.target.closest?.('#main .card') || null), true)
addEventListener('keydown', (e) => (e.key === 'Enter' || e.key === ' ') && (lastCard = e.target.closest?.('#main .card') || null), true)
let keeping = null
/** Hold `anchor` at its place on screen as the cards around it draw again; the reader scrolling ends it. */
function keepInView(anchor, ms = 1600) {
  keeping?.()
  const want = anchor.getBoundingClientRect().top
  const stops = ['wheel', 'touchmove', 'keydown']
  let live = true
  const stop = (keeping = () => {
    live = false
    keeping = null
    for (const t of stops) removeEventListener(t, stop, true)
  })
  for (const t of stops) addEventListener(t, stop, { capture: true, passive: true })
  const t0 = performance.now()
  const hold = () => {
    if (!live || !anchor.isConnected) return
    const off = anchor.getBoundingClientRect().top - want
    if (Math.abs(off) > 0.5) scrollBy(0, off)
    if (performance.now() - t0 < ms) requestAnimationFrame(hold)
    else stop()
  }
  requestAnimationFrame(hold)
}

// ---- Render: a new scope on the same view draws its cards again in place; another view fades in ----

let shown = null
function render({ toTop = false } = {}) {
  const here = `${route.view}|${route.id ?? ''}`
  const same = shown === here
  const first = shown === null
  shown = here
  if (!same && !first && C.MOTION && document.startViewTransition) document.startViewTransition(() => paint(toTop, same))
  else paint(toTop, same)
}

function paint(toTop, same) {
  epoch++
  io.disconnect()
  if (route.view === 'compare' && route.compare.length) picked = [...route.compare]
  for (const a of document.querySelectorAll('.app-nav a')) {
    a.href = linkTo(a.dataset.view)
    const on = a.dataset.view === route.view || (a.dataset.view === 'explore' && route.view === S.ENTITY.view)
    if (on) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  }
  showPicked()
  // Where the reader's card is, measured before anything above it changes: the scope bar gains or loses a row of chips.
  const here = [...document.querySelectorAll('#main .card')]
  const anchor = !same ? null : here.includes(lastCard) && lastCard.getBoundingClientRect().bottom > 0 && lastCard.getBoundingClientRect().top < innerHeight ? lastCard : here.find((c) => c.getBoundingClientRect().bottom > 0)
  const want = anchor?.getBoundingClientRect().top
  renderScope()
  const views = { overview, explore, records, compare, about, [S.ENTITY.view]: entity }
  const next = views[route.view]()
  // The same view: every card stays where it is in the page and is drawn again with its new spec. Moving a card out
  // of the document, even for a moment, drops the focus a click gave a mark and lets the browser move the scroll.
  const fresh = [...next.querySelectorAll('.card')]
  const byKey = new Map(here.map((c) => [c.dataset.key, c]))
  if (same && fresh.length === here.length && fresh.every((c) => c.__spec && byKey.has(c.dataset.key))) {
    for (const c of fresh) {
      const old = byKey.get(c.dataset.key)
      if (old.__loaded) old.__update(c.__spec)
      else old.__respec(c.__spec)
    }
    // Parts of a view that are not cards but follow the address, such as Compare's picks, marked data-redraw.
    for (const el of next.querySelectorAll('[data-redraw]')) $(`#main [data-redraw="${el.dataset.redraw}"]`)?.replaceWith(el)
    if (anchor) {
      scrollBy(0, anchor.getBoundingClientRect().top - want)
      keepInView(anchor)
    }
  } else {
    const y = scrollY
    $('#main').replaceChildren(next)
    if (!toTop) scrollTo(0, y)
  }
  document.querySelectorAll('#main .card').forEach((c) => c.__load && !c.__loaded && io.observe(c)) // only tile() cards load
  if (toTop) {
    $('.app-header').scrollIntoView({ block: 'start' })
    $('#main').focus({ preventScroll: true })
  }
  if (focusNext) {
    ;($(focusNext) || $('#main')).focus({ preventScroll: true })
    focusNext = null
  }
  shareView()
}

// ---- The headline check: open the app at ?check=1#/ and the page says whether its headline is the model's ----

async function selfCheck() {
  // Each number in bold in a first-screen sentence is checked against the view its data-query names, and each number
  // in the lead chart's card (.lead), its "Read it like this" line included, and the headline numbers card
  // (cls: 'numbers') against that card's own views.
  // Every wait has one deadline: a card or query that fails or has not answered in 20 s fails the check.
  const deadline = Date.now() + 20000
  const late = 'no answer in 20 s'
  const within = (p) => Promise.race([p, new Promise((_, no) => setTimeout(() => no(new Error(late)), Math.max(0, deadline - Date.now())))])
  const fails = []
  // Every card on the Overview is loaded and waited for, so headline numbers outside a checked card are seen.
  const all = [...document.querySelectorAll('#main article.card')]
  for (const c of all) if (c.__load && !c.__loaded) { io.unobserve(c); c.__load() }
  const checked = all.filter((c) => c.matches('.lead, .numbers'))
  const waiting = () => [...($('#main .headline:empty') ? ['the headline'] : []), ...all.filter((c) => c.__load && !c.dataset.loaded).map((c) => `the card "${c.__spec?.title}"`)]
  await new Promise((done) => {
    const look = () => (!waiting().length || Date.now() > deadline ? done() : setTimeout(look, 200))
    look()
  })
  if (waiting().length) fails.push(`Not loaded in 20 s: ${waiting().join(', ')}`)
  const groups = [
    ...[...document.querySelectorAll('#main [data-query]')].map((n) => ({ nodes: [...n.querySelectorAll('strong, b')], qs: [n.dataset.query] })),
    ...checked.filter((c) => c.dataset.loaded).map((c) => ({ nodes: [...c.querySelectorAll('.kpi__value, .kpi__sub strong, .card__read :is(strong, b), .card__finding :is(strong, b)')], qs: c.__spec.queries() })),
  ]
  const qs = [...new Set(groups.flatMap((g) => g.qs))]
  // The answer's sentences name no view of their own: their numbers are checked against all of these.
  groups.push({ nodes: [...document.querySelectorAll('#main .answer :is(strong, b)')].filter((n) => !n.closest('[data-query]')), qs })
  for (const q of qs) if (!/^run: \w+ -> \w+$/.test(q)) fails.push(`A headline number comes from a view with more added: ${q}`)
  const answers = new Map(await Promise.all(qs.map((q) => within(query(q)).then(
    (rows) => [q, rows],
    (err) => (fails.push(`A headline query ${err.message === late ? 'did not answer in 20 s' : 'failed'}: ${q}`), [q, []])))))
  // A number shown agrees with a value when the value, or its percentage, rounds to it at the shown decimals.
  const agrees = (t, values) => {
    const m = /([−-]?)([\d,]*\.?\d+)/.exec(t)
    const n = Number(m[2].replace(/,/g, '')) * (m[1] ? -1 : 1)
    const d = (m[2].split('.')[1] || '').length
    const near = (v) => Math.abs(v - n) <= 0.5 * 10 ** -d + 1e-9 || Math.abs(Math.abs(v) - Math.abs(n)) <= 0.5 * 10 ** -d + 1e-9
    return values.some((v) => near(v) || near(v * 100))
  }
  let shown = 0
  for (const g of groups) {
    const values = g.qs.flatMap((q) => answers.get(q) || []).flatMap((r) => Object.values(r)).filter((v) => typeof v === 'number')
    for (const t of g.nodes.map((n) => n.textContent)) {
      if (/\bn\/a\b/i.test(t)) fails.push(`A headline number shows "${t}": its value is missing`)
      if (!/\d/.test(t)) continue
      shown++
      if (!agrees(t, values)) fails.push(`"${t}" is not a value its own view returns (${g.qs.join(', ')})`)
    }
  }
  if ([...document.querySelectorAll('#main .kpi__value')].some((n) => !n.closest('.lead, .numbers'))) fails.push("Headline numbers sit outside a card with cls: 'numbers', so they are not checked")
  for (const n of document.querySelectorAll('#main :is(.headline, .dek, .changed):not([data-query])')) if (/\d/.test(n.textContent)) fails.push(`A first-screen line names no view in data-query: "${n.textContent.slice(0, 60)}"`)
  const text = document.body.innerText
  for (const bad of [/\bundefined\b/, /\bNaN\b/, /\bTODO\b/, /placeholder/i, /returned no text/i]) if (bad.test(text)) fails.push(`The page says ${bad}`)
  if (!shown) fails.push('No headline number to check')
  // The first screen: the headline, the lead chart and the find control are all in view before any scrolling.
  if (!$('#main .headline')) fails.push('The Overview has no .headline')
  else if (![...document.querySelectorAll('#main .headline :is(strong, b)')].some((n) => /\d/.test(n.textContent))) fails.push('The headline has no number from the model in bold')
  if (!$('#main .lead .chart')) fails.push('The Overview has no lead chart (a .lead card with a chart)')
  // The first chart a stranger sees teaches its own reading: one real mark read aloud, with its number from the rows.
  else if (![...document.querySelectorAll('#main .lead .card__read :is(strong, b)')].some((n) => /\d/.test(n.textContent))) fails.push('The lead chart has no "Read it like this" line with a number from its rows in bold (the card\'s `read`)')
  for (const [sel, what] of [['#main .headline', 'the headline'], ['#main .lead .chart', 'the lead chart'], ['#main .find', 'the find control']]) {
    const n = $(sel)
    if (n && n.getBoundingClientRect().bottom + scrollY > innerHeight) fails.push(`${what} ends ${Math.round(n.getBoundingClientRect().bottom + scrollY)} px down, below the first screen (${innerHeight} px)`)
  }
  checkBanner(fails, `Headline check passed: ${shown} numbers from ${qs.length} bare views of the model, and the first screen fits ${innerWidth} x ${innerHeight}.`)
}

function checkBanner(fails, passed) {
  document.body.dataset.check = fails.length ? 'fail' : 'ok'
  document.body.prepend(h('pre', { class: 'self-check', text: fails.length ? `Headline check failed:\n${fails.join('\n')}` : passed }))
}

async function boot() {
  wireSearch()
  try {
    // ADAPT: one query per list the scope and search need. Keep the values as strings, and drop nulls:
    // a null in a list becomes a blank option that matches "nothing selected".
    const [projects, [k]] = await Promise.all([
      query("run: projects -> { where: project_kind != 'all'; group_by: project_code, name; order_by: name }"),
      query(`run: ${S.HEADLINE} -> headline`),
    ])
    for (const r of projects) if (r.project_code && r.name) S.NAMES[r.project_code] = r.name
    known.project = projects.map((r) => r.project_code).filter((v) => v !== null && v !== undefined)
    known.entity = known.project
    known.through = String(k.last_month).slice(0, 7)
    known.year = String(k.latest_year)
    const m = new Date(`${known.through}-01T00:00:00Z`).toLocaleString('en-US', { month: 'long', timeZone: 'UTC' })
    known.range = m === 'January' ? 'January' : `January to ${m}`
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Data through ${mw(known.through)}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
}

// ---- Views: ADAPT. Each returns one element; tiles inside it load as they near the screen. ----

/** A view's head: crumbs, a kicker naming the view (shown by the light headers' looks), its title and lede. */
function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || ''
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}

// Shares in the model are percentages (0 to 100). Charts and bar labels show them as percent; sentences as counts.
const p1 = (v) => (Number.isFinite(v) ? `${v.toFixed(1)}%` : 'n/a')
const p0 = (v) => (Number.isFinite(v) ? `${Math.round(v)}%` : 'n/a')
const in100 = (v) => C.outOf(v / 100)
const ym = (d) => String(d).slice(0, 7)
// A month as people say it, with its year.
// A chart's month label: "Apr 2020".
const ms = (d) => new Date(`${ym(d)}-01T00:00:00Z`).toLocaleString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' })
const mw = (d) => new Date(`${ym(d)}-01T00:00:00Z`).toLocaleString('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' })
// A published date as people say it: "9 April 2018"; a bare year or month stays as given.
const dw = (d) => { const t = String(d).slice(0, 10); if (t.length === 4) return t; if (t.length === 7) return mw(t); return new Date(`${t}T00:00:00Z`).toLocaleString('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }) }
const big = (v) => (Math.abs(v) >= 1e9 ? `${(v / 1e9).toFixed(1)} billion` : Math.abs(v) >= 1e6 ? `${(v / 1e6).toFixed(1)} million` : C.fmt(v))
const link = (href, text) => h('a', { href, text, rel: 'noopener', target: '_blank' })
const narrow = () => innerWidth < 640
// Page views by agent start in 2016; edits go back further, so view charts keep 2016 on.
const withViews = (rows) => rows.filter((r) => r.cal_year >= 2016)

/** Rows of one query split into one series per value of `key`, on one shared list of months. */
function pivot(rows, key, value) {
  const labels = [...new Set(rows.map((r) => ym(r.month_start)))].sort()
  const at = new Map(labels.map((l, i) => [l, i]))
  const groups = new Map()
  for (const r of rows) {
    if (!groups.has(r[key])) groups.set(r[key], Array(labels.length).fill(null))
    groups.get(r[key])[at.get(ym(r.month_start))] = r[value]
  }
  return { labels: labels.map(ms), groups }
}
// What each Wikimedia agent means, and its colour: people in the accent, bots in the theme's other series colours.
const AGENTS = { user: ['People', '--accent'], spider: ['Declared bots (spiders)', '--c2'], automated: ['Disguised bots (automated)', '--c3'] }
const EDITORS = { user: ['Registered people', '--accent'], anonymous: ['Anonymous people', '--c4'], 'name-bot': ['Bots by name', '--c2'], 'group-bot': ['Registered bots', '--c3'] }

/** A verdict line above a domain's cards: the word, then why, in the reader's words. */
const verdict = (word, why) => h('p', { class: 'verdict' }, h('span', { class: 'verdict__word', text: word }), ' ', ...prose(why))

/** A plain table from rows: cols are [heading, (row) -> text or element]. */
function table(body, rows, cols) {
  body.append(h('div', { class: 'table-wrap' }, h('table', {},
    h('thead', {}, h('tr', {}, ...cols.map(([t]) => h('th', { text: t })))),
    h('tbody', {}, ...rows.map((r) => h('tr', {}, ...cols.map(([, f]) => { const v = f(r); return h('td', {}, v instanceof Node ? v : String(v ?? '')) })))))))
}

// Which reported web-traffic figures are a share of ALL traffic that is bots (the vendors' headline), not a slice.
const ALL_BOTS = /^(Automated \(all bot\) share|Bot share of (overall web traffic|HTTP requests)|Share of HTTP requests that were bots|Non-AI bot share)/

function overview() {
  const qH = `run: ${S.HEADLINE} -> headline`
  const headline = h('h1', { class: 'headline', 'data-query': qH })
  const dek = h('p', { class: 'dek', 'data-query': qH })
  const changed = h('p', { class: 'changed', 'data-query': qH })
  query(qH).then(([k]) => {
    headline.replaceChildren(...prose(['Bots made ', { b: in100(k.bot_share_latest) }, ' page views on Wikipedia and its sister sites ', 'in ', String(k.latest_year), '. In 2021 it was ', { b: in100(k.bot_share_2021) }, '.']))
    dek.replaceChildren(...prose(['Views by people fell by ', { b: p0(Math.abs(k.user_view_change_pct)) }, ' over those years. Edits by people ', k.human_edit_change_pct < 0 ? 'fell by ' : 'rose by ', { b: p0(Math.abs(k.human_edit_change_pct)) }, '.']))
    changed.replaceChildren(...prose([`${known.range} of each year, through `, mw(k.last_month), '. Both years count bots the same way.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Look up your language’s Wikipedia' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a language, such as Spanish', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  const qY = `run: ${S.HEADLINE} -> by_year`
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, changed, find,
      tile({
        title: 'How many page views come from bots?', sub: `Wikipedia and its sister sites, ${known.range} each year.`, cls: 'lead',
        queries: () => [qY],
        explain: [`The share of page views on Wikipedia and its sister sites that came from bots. Each year counts ${known.range}, so ${known.year} compares fairly.`],
        draw: ([all], body) => { const rows = withViews(all); return C.lines(chartBox(body), rows.map((r) => String(r.cal_year)), [
          { name: 'All bots', values: rows.map((r) => r.bot_view_share), color: '--accent' },
          { name: 'Disguised bots', values: rows.map((r) => (r.cal_year >= 2020 ? r.automated_view_share : null)), color: '--c3', dashed: true },
        ], { height: narrow() ? 110 : 100, format: p0, refs: [{ x: '2020', label: 'New count' }] }) },
        read: ([rows]) => { const r = rows.at(-1); return ['In ', { b: String(r.cal_year) }, ', ', { b: in100(r.bot_view_share) }, ' page views came from bots. The dashed line shows bots posing as people.'] },
        say: ([year, value]) => `In ${year}, ${value.replace(/^.*: /, '')} of Wikimedia page views (${known.range}).`,
        terms: ['Bot', 'Spider', 'Automated', 'Page view', 'Partial period'],
        matters: 'Wikimedia is one of the few big sites that publishes its traffic split by people and bots, every month, for anyone to check.',
        method: 'Before April 2020 Wikimedia had no class for bots posing as people. It counted them as people. So years before 2021 show too few bots. The headline starts at 2021 for that reason. One group of sites is not the whole web.',
      })),
    tile({
      title: `What changed between 2021 and ${known.year}?`, cls: 'numbers',
      queries: () => [qH],
      explain: [`${known.range} of 2021 and of ${known.year}, on Wikipedia and its sister sites.`],
      draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
        ...[[`Bot share of views, ${k.latest_year}`, p1(k.bot_share_latest), known.range],
          ['Bot share of views, 2021', p1(k.bot_share_2021), 'same months'],
          ['Change in views by people', p1(k.user_view_change_pct), `${big(k.user_views_latest)} views in ${k.latest_year}`],
          ['Change in edits by people', p1(k.human_edit_change_pct), `${big(k.human_edits_latest)} edits in ${k.latest_year}`]]
          .map(([label, value, sub]) => h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), h('div', { class: 'kpi__sub', text: sub }))))),
      read: ([[k]]) => [`So far in ${k.latest_year}, bots made `, { b: in100(k.bot_share_latest) }, ' page views.'],
      terms: ['Bot', 'Page view', 'Edit'],
      method: 'Views by people are what Wikimedia labels "user". Edits by people are those by registered and logged-out editors. Wikidata holds more than a third of these edits.',
    }),
    h('p', { class: 'answer' }, 'The theory says most of the internet is now bots and AI. Below, domain by domain, what companies report, what open data measures, and whether the claim holds.'),
    webTraffic(), crawlers(), fakeAccounts(), aiMusic(), europol(), aiText(), postingLess(),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Explore any Wikipedia →' }), ' · ', h('a', { href: linkTo('about'), text: 'What is missing, and the sources →' })))
}

function webTraffic() {
  const q = 'run: reported -> vendor_bot_shares'
  return section('Web traffic: is most of it bots?', '',
    verdict('Partly true.', 'Some vendors say about half of traffic is bots; others far less. Measured on Wikipedia and its sister sites, bots now make about half of page views.'),
    tile({
      title: 'What each vendor says for the same year', sub: 'Share of traffic that is bots, as each one reports for its own customers. Reported figures.',
      queries: () => ['run: trends -> vendor_year'],
      explain: ['Each vendor’s figure for the share of web traffic that is bots, grouped by the year it covers. Only years with two or more vendors are drawn.'],
      draw: ([rows], body) => { for (const y of [...new Set(rows.map((r) => r.data_year))].filter((y) => new Set(rows.filter((r) => r.data_year === y).map((r) => r.reporter_name)).size > 1).sort((a, b) => b - a)) { body.append(h('p', { class: 'caps', text: String(y) })); C.bars(chartBox(body), rows.filter((r) => r.data_year === y).sort((a, b) => b.reported_value - a.reported_value).map((r) => ({ label: rows.filter((x) => x.data_year === y && x.reporter_name === r.reporter_name).length > 1 ? `${r.reporter_name}, ${new Date(String(r.statement_date).slice(0, 7) + '-01T00:00:00Z').toLocaleString('en-US', { month: 'short', timeZone: 'UTC' })}` : r.reporter_name, value: r.reported_value })), { horizontal: true, direct: true, format: p0, height: 130, label: `Bot share of traffic, ${y}` }) } },
      read: ([rows]) => { const y = rows.filter((r) => r.data_year === 2025); const lo = y.reduce((a, r) => (r.reported_value < a.reported_value ? r : a)); const hi = y.reduce((a, r) => (r.reported_value > a.reported_value ? r : a)); return ['For 2025, ', { b: hi.reporter_name }, ' says ', { b: in100(hi.reported_value) }, ' requests were bots and ', { b: lo.reporter_name }, ' says ', { b: in100(lo.reported_value) }, '. Same year, different customers, different counts.'] },
      say: ([label, value]) => `${label}: ${value} of its traffic was bots, by its own count.`,
      terms: ['Bot', 'Reported figure'],
      matters: 'The "half the internet is bots" line comes from these reports. Which one you quote decides the answer.',
      method: 'Each vendor sees only its own customers’ sites and sells bot protection. Imperva counts all requests; Cloudflare counts HTTP or HTML requests; DataDome’s year runs July to June. A figure is put in the year its period starts.',
    }),
    tile({
      title: 'Imperva’s yearly split of web traffic', sub: 'Bad bots, good bots and people, as shares of all traffic Imperva sees. Dashed: the years as its 2026 report redid them. Reported figures.', cls: 'span-2',
      queries: () => ['run: trends -> imperva_mix'],
      explain: ['Imperva’s yearly shares from each Bad Bot Report. Solid lines are each year as first published; dashed lines are the same years as its April 2026 report restated them.'],
      draw: ([rows], body) => { const years = [...new Set(rows.map((r) => r.period_label))].sort(); const v = (part, re) => { const m = new Map(rows.filter((r) => r.part === part && r.is_restatement === re).map((r) => [r.period_label, r.reported_value])); return years.map((y) => (m.has(y) ? m.get(y) : null)) }; return C.lines(chartBox(body), years, [
        ['bad', 'Bad bots', '--accent'], ['good', 'Good bots', '--c2'], ['human', 'People', '--c3']].flatMap(([k, n, color]) => [{ name: n, values: v(k, false), color }, { name: `${n}, 2026`, values: v(k, true), color, dashed: true }]), { format: p0, height: narrow() ? 240 : 300 }) },
      read: ([rows]) => { const at = (part, y, re) => rows.find((r) => r.part === part && r.period_label === y && r.is_restatement === re); const h21 = at('human', '2021', true), h25 = at('human', '2025', true), b25 = at('bad', '2025', true); return ['In its 2026 report, Imperva puts people at ', { b: in100(h21.reported_value) }, ' requests in 2021 and ', { b: in100(h25.reported_value) }, ' in 2025. Bad bots made ', { b: in100(b25.reported_value) }, ' in 2025.'] },
      say: ([year, ...vals]) => `${year}: ${vals.join('; ')}.`,
      terms: ['Bot', 'Reported figure', 'Restated'],
      matters: 'Imperva is the source of most "bots passed half" headlines. Each new report changes earlier years, so a figure needs its edition.',
      method: 'First-published values come from the report for the year after. The 2026 report restates 2015 to 2025, rounded to whole numbers. 2023 good bots were not printed in the 2024 report. Imperva sells bot protection.',
    }),
    tile({
      title: 'Who counts, how, and what they sell', sub: 'Every web-traffic figure, with the report it came from.',
      queries: () => [q],
      explain: ['Every reported web-traffic figure, with the vendor, what it measures, its edition and a link.'],
      draw: ([rows], body) => { const d = h('details', { class: 'fold' }, h('summary', { text: `Show all ${rows.length} figures` })); body.append(d); table(d, rows, [['Vendor', (r) => r.reporter_name], ['What they sell', (r) => r.what_reporter_sells], ['What it counts', (r) => r.measure_name], ['Period', (r) => r.period_label], ['Figure', (r) => p1(r.reported_value)], ['Edition', (r) => link(r.source_url, r.edition_name)]]) },
      read: ([rows]) => ['Each row is one figure as a vendor published it; ', { b: String(rows.length) }, ' figures from ', { b: String(new Set(rows.map((r) => r.reporter_name)).size) }, ' vendors.'],
      terms: ['Reported figure'],
      method: 'Read from each report on the page linked. A figure given as a range (Cloudflare 2022) is stored as its midpoint, and says so in its caveat.',
    }))
}

function crawlers() {
  return section('AI crawlers: are bots taking more of the web?', '',
    verdict('True, and rising.', 'Declared and disguised bots both grew on Wikipedia; Cloudflare reports AI crawlers taking more and sending back little.'),
    tile({
      title: 'What Cloudflare reports about AI crawlers', sub: 'Shares as Cloudflare reports them. Reported figures.',
      queries: () => ['run: reported -> crawler_figures'],
      explain: ['Cloudflare’s figures for AI crawlers, as shares of the traffic it names.'],
      draw: ([rows], body) => { for (const [re, head, strip] of [[/HTML/, 'Of HTML page requests, 2025', / share of HTML requests/], [/Verified Bot/, 'Of verified bots, 2025', / share of Verified Bot traffic/], [/AI-only/, 'Of AI crawler requests, May', / share of AI-only crawler traffic/]]) { const g = rows.filter((r) => r.value_unit === 'percent' && re.test(r.measure_name)); body.append(h('p', { class: 'caps', text: head })); C.bars(chartBox(body), g.map((r) => ({ label: r.measure_name.replace(strip, '') + (/AI-only/.test(r.measure_name) ? `, ${r.period_label.slice(0, 4)}` : ''), value: r.reported_value })), { horizontal: true, direct: true, format: p1, height: 30 + g.length * 26, label: head }) } },
      read: ([rows]) => { const r = rows.find((x) => /^Anthropic/.test(x.measure_name)); return ['Each bar is one figure. Not shown as a bar: at its peak, Anthropic’s crawler fetched ', { b: C.fmt(r.reported_value) }, ' pages for every visitor it sent back.'] },
      say: ([label, value]) => `${label}: ${value}.`,
      terms: ['AI crawler', 'Reported figure'],
      method: 'Cloudflare sees the sites on its network, a large share of the web but not all of it. Each group is a share of a different total, so compare bars only within a group.',
    }),
    tile({
      title: 'Bots on Wikipedia, by kind', sub: `Share of page views, ${known.range}.`,
      queries: () => ['run: wikimedia -> by_year'],
      explain: ['Declared bots (spiders) and disguised bots (automated) as shares of all page views on Wikipedia and its sister sites.'],
      draw: ([all], body) => { const rows = withViews(all); return C.lines(chartBox(body), rows.map((r) => String(r.cal_year)), [
        { name: 'Declared bots', values: rows.map((r) => r.spider_view_share), color: '--c2' },
        { name: 'Disguised bots', values: rows.map((r) => (r.cal_year >= 2020 ? r.automated_view_share : null)), color: '--c3' },
      ], { format: p0, refs: [{ x: '2020', label: 'New count' }] }) },
      read: ([rows]) => { const r = rows.at(-1); return ['In ', { b: String(r.cal_year) }, ', ', { b: in100(r.automated_view_share) }, ' page views were bots pretending to be people, and ', { b: in100(r.spider_view_share) }, ' were bots that said so.'] },
      say: ([year, value]) => `${year}: ${value.replace(/^.*: /, '')} of page views.`,
      terms: ['Spider', 'Automated', 'Partial period'],
      method: 'Wikimedia does not say which bots are AI crawlers; the rise since 2023 matches what Cloudflare reports, but this chart cannot prove the cause.',
    }))
}

function fakeAccounts() {
  const q = 'run: reported -> fake_accounts_by_period'
  return section('Fake accounts: are social platforms mostly bots?', '',
    verdict('Not measurable from open data.', 'Removal counts say what was caught, not how many fakes exist. The only share a platform published, Meta’s, is years old.'),
    ...[['Meta', 'Fake Facebook accounts Meta acted on', 'fake accounts acted on', '--accent', 'Meta leaves out sign-ups it blocked and rounds to one decimal of millions or billions. Read from the data behind its Community Standards Enforcement Report.'],
      ['TikTok', 'Fake accounts TikTok removed', 'fake accounts removed', '--c2', 'From the data file of TikTok’s Community Guidelines Enforcement Report.'],
      ['YouTube', 'Channels YouTube removed', 'channels removed, for any rule', '--c3', 'Channels ended for any rule, from Google’s Transparency Report. In July to September 2026 most were for spam, deceptive practices and scams.']].map(([k, title, what, color, method]) => tile({
      title, sub: 'Each quarter, as the platform reports. What was caught, not how many exist.',
      queries: () => ['run: reported -> removals_by_quarter'],
      explain: [`${k}’s own count of ${what}, each quarter.`],
      draw: ([all], body) => { const rows = all.filter((r) => r.reporter_name === k).sort((x, y) => String(x.period_first_day).localeCompare(String(y.period_first_day))); return C.lines(chartBox(body), rows.map((r) => r.period_label), [{ name: title, values: rows.map((r) => r.reported_value), color }], { format: big, height: 180 }) },
      read: ([all]) => { const r = all.filter((x) => x.reporter_name === k).sort((x, y) => String(x.period_first_day).localeCompare(String(y.period_first_day))).at(-1); return ['In ', { b: r.period_label }, ', ', { b: big(r.reported_value) }, ' ', what, '. A higher count can mean more fakes or better catching.'] },
      say: ([q, value]) => `${q}: ${value.replace(/^.*: /, '')}.`,
      terms: ['Enforcement count', 'Reported figure'],
      matters: k === 'Meta' ? 'Counts like these are quoted as proof that platforms are mostly fake. Much is caught at sign-up, so they cannot say how many accounts you meet are fake.' : undefined,
      method,
    })),
    tile({
      title: 'Meta’s own estimate of fake Facebook accounts', sub: 'False accounts as a share of monthly users, from Meta’s annual filings.',
      queries: () => ['run: reported -> meta_false_share'],
      explain: ['Each annual filing’s estimate of false accounts among Facebook’s worldwide monthly active users.'],
      draw: ([rows], body) => C.bars(chartBox(body), [...rows].reverse().map((r) => ({ label: r.period_label, value: r.reported_value })), { direct: true, format: p1, height: 150 }),
      read: ([rows]) => { const r = rows[0]; return ['The newest estimate we found is ', { b: p1(r.reported_value) }, ' for ', { b: r.period_label }, ', in Meta’s ', { b: r.edition_name }, ', published ', { b: dw(r.published_on) }, '. Quote "about 5% fake" only with its date.'] },
      say: ([period, value]) => `${period}: Meta estimated ${value} of Facebook’s monthly users were false accounts.`,
      terms: ['Reported figure'],
      method: 'Meta’s estimate comes from a sample its own reviewers check. No later filing with the figure was found.',
    }),
    tile({
      title: 'Links on Twitter posted by suspected bots', sub: 'One study of links in 2017, published 2018. Reported figure.',
      queries: () => ['run: reported -> pew_bot_links'],
      explain: ['Pew Research Center’s share of tweeted links to popular websites that came from accounts it judged likely to be bots.'],
      draw: ([rows], body) => { const r = rows[0]; body.append(h('div', { class: 'stat' }, h('div', { class: 'stat__label', text: r.measure_name }), h('div', { class: 'stat__value', text: in100(r.reported_value) }), h('div', { class: 'stat__sub' }, link(r.source_url, `${r.reporter_name}, ${dw(r.published_on)}`)))) },
      read: ([rows]) => { const r = rows[0]; return ['In tweets from six weeks starting ', { b: mw(r.period_first_day) }, ', Pew found ', { b: in100(r.reported_value) }, ' links to popular sites came from suspected bots. It counts links, not accounts or people, and it is from before Twitter became X.'] },
      terms: ['Reported figure', 'Bot'],
      matters: 'It is often quoted as if most Twitter users were bots. A few busy accounts can post most links, so it says nothing about how many accounts are fake today.',
      method: 'From Pew Research Center’s summary published 9 April 2018. Pew judged accounts with a bot-detection tool; Twitter has since closed the access such studies used.',
    }))
}

function aiMusic() {
  return section('AI music: are the streaming services filling with it?', '',
    verdict('Uploads yes, listening no.', 'Deezer reports a flood of fully AI uploads but a small share of listening. The figure most quoted, Spotify’s, counts spam tracks removed, not AI music.'),
    tile({
      title: 'What Spotify removed', sub: 'An enforcement count. Reported figure.',
      queries: () => ['run: reported -> content_figures'],
      explain: ['Spotify’s count of spam tracks removed in the year to September 2025.'],
      draw: ([rows], body) => { const r = rows.find((x) => x.domain_key === 'ai_music'); body.append(h('div', { class: 'stat' }, h('div', { class: 'stat__label', text: r.measure_name }), h('div', { class: 'stat__value', text: big(r.reported_value) }), h('div', { class: 'stat__sub' }, link(r.source_url, `${r.reporter_name}, ${r.period_label}`)))) },
      read: ([rows]) => { const r = rows.find((x) => x.domain_key === 'ai_music'); return [{ b: big(r.reported_value) }, ' spam tracks: uploads gaming the royalty system, such as very short or duplicate tracks. Spotify does not say how many were made by AI.'] },
      terms: ['Enforcement count', 'Reported figure'],
      method: 'From Spotify’s own announcement of September 2025.',
    }),
    tile({
      title: 'What Deezer detects as fully AI-made', sub: 'Uploads against listening, as Deezer reports. Reported figures.',
      queries: () => ['run: reported -> content_figures'],
      explain: ['Deezer’s count of fully AI-generated tracks delivered each day, their share of uploads on peak days, and their share of streams.'],
      draw: ([rows], body) => { const d = rows.filter((x) => x.reporter_name === 'Deezer'); const f = (r) => (r.value_unit === 'percent' ? in100(r.reported_value) : big(r.reported_value)); body.append(...d.map((r) => h('div', { class: 'stat' }, h('div', { class: 'stat__label', text: r.measure_name }), h('div', { class: 'stat__value', text: f(r) }), h('div', { class: 'stat__sub' }, link(r.source_url, `Deezer, ${mw(r.period_label)}`))))) },
      read: ([rows]) => { const d = rows.filter((x) => x.reporter_name === 'Deezer'); const day = d.find((r) => /per day/.test(r.measure_name)); const up = d.find((r) => /deliveries/.test(r.measure_name)); const st = d.find((r) => /streams/.test(r.measure_name)); return ['Deezer says nearly ', { b: big(day.reported_value) }, ' fully AI tracks arrive each day, more than ', { b: in100(up.reported_value) }, ' of uploads on peak days. Yet they get at most ', { b: in100(st.reported_value) }, ' of streams. The uploads are flooding in; the listening is not.'] },
      terms: ['Reported figure'],
      matters: 'Deezer sells its AI detection as a feature, and the figures come from its own tool. It also says most streams of these tracks were fraudulent, so even the small share of listening is partly bots.',
      method: 'From Deezer’s newsroom, 15 October 2026. Deezer gives the share of streams as 1 to 3 in 100; the card shows the upper end.',
    }),
    tile({
      title: 'Fully AI tracks Deezer receives each day', sub: 'Each dated statement from Deezer. Reported figures.', cls: 'span-2',
      queries: () => ['run: trends -> deezer_daily'],
      explain: ['Each time Deezer said how many fully AI-made tracks it receives a day, by the date it said it.'],
      draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => dw(r.statement_date)), [{ name: 'AI tracks a day', values: rows.map((r) => r.reported_value), color: '--accent' }], { format: big, points: rows.map((r, i) => (r.is_restatement ? { series: 0, index: i, text: 'Said again' } : null)).filter(Boolean) }),
      read: ([rows]) => { const a = rows[0], b = rows.filter((r) => !r.is_restatement).at(-1); return ['Deezer said ', { b: `${a.qualifier} ${big(a.reported_value)}` }, ' a day on ', { b: dw(a.statement_date) }, ' and ', { b: `${b.qualifier} ${big(b.reported_value)}` }, ' on ', { b: dw(b.statement_date) }, '.'] },
      say: ([date, value]) => `${date}: ${value.replace(/^.*: /, '')} AI tracks a day.`,
      terms: ['Reported figure'],
      method: 'Each point is a statement in Deezer’s newsroom or a report quoting it. Marked points repeat an earlier figure rather than give a new one. The counts come from Deezer’s own detector.',
    }))
}

function aiText() {
  return section('AI text: is the web written by machines?', '',
    verdict('Some truth, often overstated.', 'Most new pages have some AI text; few are wholly AI. In science papers, an AI tell rose and is now falling.'),
    tile({
      title: 'How often medical papers say "delve"', sub: 'PubMed abstracts using the word, per 10,000 published that year.',
      queries: () => ['run: pubmed -> rates_by_year'],
      explain: ['Abstracts in PubMed that use "delve" or "intricate", for every 10,000 abstracts that year.'],
      draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.pub_year) + (r.is_partial_year ? '*' : '')), [
        { name: '"delve"', values: rows.map((r) => r.delve_per_10k), color: '--accent' },
        { name: '"intricate"', values: rows.map((r) => r.intricate_per_10k), color: '--c2' },
      ], { format: (v) => v.toFixed(1), refs: [{ x: '2022', label: 'ChatGPT, November 2022' }] }),
      read: ([rows]) => { const pk = rows.reduce((a, r) => (r.delve_per_10k > a.delve_per_10k ? r : a)); const r19 = rows.find((r) => r.pub_year === 2019); return ['"delve" peaked in ', { b: String(pk.pub_year) }, ' at ', { b: pk.delve_per_10k.toFixed(1) }, ' per 10,000 abstracts, against ', { b: r19.delve_per_10k.toFixed(1) }, ' in 2019. The plain word "examine" stayed near ', { b: String(Math.round(pk.examine_per_10k)) }, '. * 2026 is partial.'] },
      say: ([year, value]) => `${year}: ${value.replace(/^.*: /, '')} abstracts per 10,000.`,
      terms: ['Per 10,000 abstracts', 'Partial period'],
      matters: 'A word tells you a writer used an AI tool, not that a paper is fake. The fall since the peak may be fewer tells, not less AI.',
      method: 'Counted with PubMed’s own search, one query per word and year. PubMed has not yet added all of 2026’s abstracts, so its rate may move.',
    }),
    tile({
      title: 'New web pages with AI text', sub: 'Ahrefs, April 2025: 900,000 new English pages. Reported figures.',
      queries: () => ['run: reported -> content_figures'],
      explain: ['Ahrefs’ share of new pages with any AI text, and of pages that were wholly AI.'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.filter((r) => r.reporter_name === 'Ahrefs').map((r) => ({ label: /pure AI/.test(r.measure_name) ? 'Wholly AI' : 'Any AI text', value: r.reported_value })), { horizontal: true, direct: true, format: p1, height: 90 }),
      read: ([rows]) => { const any = rows.find((r) => /any AI/.test(r.measure_name)); const pure = rows.find((r) => /pure AI/.test(r.measure_name)); return ['Ahrefs’ ', { b: p0(any.reported_value) }, ' is pages with any AI text at all. Pages that were wholly AI: ', { b: p1(pure.reported_value) }, '.'] },
      say: ([label, value]) => `${label}: ${value}.`,
      terms: ['Reported figure'],
      method: 'Ahrefs ran its own AI detector over one page per site. Detectors make mistakes both ways.',
    }),
    tile({
      title: 'AI share of new articles, by month', sub: 'Graphite, new English web articles. Reported figures.', cls: 'span-2',
      queries: () => ['run: trends -> graphite', 'run: trends -> graphite_notes'],
      explain: ['Graphite’s monthly share of new English articles its detector judged AI-written (2025 study), and its 2026 redo with three detectors, by quarter.'],
      draw: ([rows], body) => { const m = rows.filter((r) => r.series_key === 'graphite_monthly'); return C.lines(chartBox(body), m.map((r) => ms(r.period_first_day)), [{ name: 'AI share of new articles', values: m.map((r) => r.reported_value), color: '--accent' }], { format: p0, refs: [{ x: 'Nov 2022', label: 'ChatGPT' }] }) },
      read: ([rows, notes]) => { const m = rows.filter((r) => r.series_key === 'graphite_monthly'); const pk = m.reduce((a, r) => (r.reported_value > a.reported_value ? r : a)); const q = rows.filter((r) => r.series_key === 'graphite_quarterly').at(-1); const gap = notes.find((r) => r.series_key === 'graphite_redo_gap'); return ['The monthly share peaked at ', { b: p0(pk.reported_value) }, ' in ', { b: mw(pk.period_first_day) }, '. Graphite’s 2026 redo gives ', { b: p0(q.reported_value) }, ' for ', { b: q.period_label }, ', and runs ', { b: gap.reported_value.toFixed(1) }, ' points lower on average.'] },
      say: ([month, value]) => `${month}: ${value.replace(/^.*: /, '')} of new articles judged AI.`,
      terms: ['Reported figure'],
      matters: 'Graphite sells AI search services. Its "more articles are now made by AI than people" headline rests on this line.',
      method: 'Graphite sampled articles from Common Crawl and ran the Surfer detector. Surfer calls 4.2 in 100 articles from before ChatGPT AI, so a few points of every month are false alarms.',
    }),
    tile({
      title: 'AI share of crawled web pages, by domain', sub: 'Pew Research Center, each half-year. One panel per domain: each is a share of that domain’s pages.',
      queries: () => ['run: trends -> pew_pages'],
      explain: ['Pew’s share of crawled pages with clear signs of AI writing, for .com, .org, .edu and .gov pages, each half-year.'],
      draw: ([rows], body) => { const p = rows.filter((r) => r.series_key === 'pew_pages'); return C.multiples(chartBox(body), ['.com', '.org', '.edu', '.gov'].map((d, i) => { const g = p.filter((r) => r.part === d); return { title: d, xs: g.map((r) => r.period_label), values: g.map((r) => r.reported_value), accent: i === 0 } }), { format: p1 }) },
      read: ([rows]) => { const p = rows.filter((r) => r.series_key === 'pew_pages' && r.part === '.com'); const a = p[0], b = p.at(-1); const l = rows.filter((r) => r.series_key === 'pew_latest'); const all = l.find((r) => r.part === 'all pages'), aft = l.find((r) => r.part !== 'all pages'); return ['On .com pages the share went from ', { b: p1(a.reported_value) }, ' in ', { b: a.period_label }, ' to ', { b: p1(b.reported_value) }, ' in ', { b: b.period_label }, '. In the ', { b: all.period_label }, ', Pew found AI text on ', { b: in100(all.reported_value) }, ' pages, and ', { b: in100(aft.reported_value) }, ' pages dated after ChatGPT.'] },
      say: ([d, value]) => `${d}: ${value}.`,
      terms: ['Reported figure'],
      method: 'Pew ran an AI detector over pages from Common Crawl, grouped by the half-year each page is dated. It counts clear signs of AI writing or editing, not wholly AI pages.',
    }),
    tile({
      title: 'News sites NewsGuard found run by AI', sub: 'Running count, by the date NewsGuard updated it. Reported figures.',
      queries: () => ['run: trends -> newsguard_sites'],
      explain: ['NewsGuard’s running count of news websites it found that are mostly written by AI with little human oversight.'],
      draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => ms(r.statement_date)), [{ name: 'Sites found', values: rows.map((r) => r.reported_value), color: '--accent' }], { format: C.fmt, points: rows.map((r, i) => (i > 0 && r.qualifier !== rows[i - 1].qualifier && rows[i - 1].qualifier ? { series: 0, index: i, text: 'Renamed' } : null)).filter(Boolean) }),
      read: ([rows]) => { const a = rows[0], b = rows.at(-1); return ['NewsGuard counted ', { b: C.fmt(a.reported_value) }, ' sites on ', { b: dw(a.statement_date) }, ' and ', { b: C.fmt(b.reported_value) }, ' on ', { b: dw(b.statement_date) }, '. It is a count of sites found so far, not sites still running.'] },
      say: ([date, value]) => `${date}: ${value.replace(/^.*: /, '')} sites.`,
      terms: ['Reported figure'],
      matters: 'NewsGuard sells ratings of news sites. A rising count shows more sites found, which can also mean more searching.',
      method: 'Read from NewsGuard’s tracking page and its copies in the Internet Archive. NewsGuard renamed the category twice, to "Undisclosed AI-Generated News" and then "AI Content Farm"; the marks show where.',
    }))
}

function postingLess() {
  return section('Posting less: have people stopped writing?', '',
    verdict('Mixed.', 'Questions on Stack Overflow fell sharply. Edits by people on the large Wikipedias fell, but by much less.'),
    tile({
      title: 'Questions asked on Stack Overflow', sub: `${known.range} of each year.`,
      queries: () => ['run: stackoverflow -> by_year_to_date'],
      explain: [`New questions per year on Stack Overflow, ${known.range}.`],
      draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: String(r.cal_year), value: r.question_count })), { format: big, height: 160 }),
      read: ([rows]) => { const a = rows.find((r) => r.cal_year === 2019); const b = rows.at(-1); return ['Each bar is a year. In ', { b: String(b.cal_year) }, ' people asked ', { b: C.fmt(b.question_count) }, ' questions, against ', { b: C.fmt(a.question_count) }, ' in 2019.'] },
      say: ([year, value]) => `${year}: ${value} questions, ${known.range}.`,
      terms: ['Partial period'],
      method: 'Counted through the Stack Exchange API. Questions that were deleted are not counted, which lowers every year a little.',
    }),
    tile({
      title: 'Edits by people: Wikipedia and Wikidata', sub: `Edits each year, ${known.range}.`,
      queries: () => ['run: wikimedia -> human_edits_by_part'],
      explain: ['Edits by registered and logged-out people per year: all of Wikipedia and its sister sites, then Wikidata alone, then the 52 largest language Wikipedias together.'],
      draw: ([rows], body) => { C.lines(chartBox(body), rows.map((r) => String(r.cal_year)), [
        { name: 'Wikipedia + sister sites', values: rows.map((r) => r.all_projects), color: '--accent' },
        { name: 'Wikidata', values: rows.map((r) => r.wikidata), color: '--c2' },
        { name: '52 language Wikipedias', values: rows.map((r) => r.wikipedias_52), color: '--c3' },
      ], { format: big }); body.append(h('p', { class: 'muted' }, 'See one language: ', h('a', { href: linkTo(S.ENTITY.view, 'de.wikipedia'), text: 'German Wikipedia →' }))) },
      read: ([rows]) => { const a = rows.find((r) => r.cal_year === 2018), b = rows.find((r) => r.cal_year === 2019), c = rows.find((r) => r.cal_year === 2021), d = rows.at(-1); return ['The total jumped from ', { b: big(a.all_projects) }, ' in 2018 to ', { b: big(b.all_projects) }, ' in 2019 because Wikidata edits doubled, from ', { b: big(a.wikidata) }, ' to ', { b: big(b.wikidata) }, '. The 52 Wikipedias went from ', { b: big(c.wikipedias_52) }, ' in 2021 to ', { b: big(d.wikipedias_52) }, ' in ', { b: String(d.cal_year) }, '.'] },
      say: ([year, ...vals]) => `${year}: ${vals.join('; ')}.`,
      terms: ['Edit'],
      matters: 'Wikidata is a database of facts, edited in bulk with tools. Its edits swing the total, so the Wikipedias alone say more about people writing.',
      method: 'Wikidata edits by people include many made with semi-automatic tools by logged-in editors; Wikimedia counts them as people. The 52 Wikipedias are the ones this app tracks. Explore shows each one.',
    }),
    tile({
      title: 'How much of GitHub’s public activity is bots', sub: 'One sampled hour a month, January 2015 to December 2025.',
      queries: () => ['run: gharchive -> by_month_kept'],
      explain: ['Public GitHub events in one hour a month (the 15th, noon UTC), and the share made by accounts that are bots by name.'],
      draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => ms(r.month_start)), [{ name: 'Bot share of events', values: rows.map((r) => r.bot_event_share), color: '--accent' }], { format: p0, height: 160 }),
      read: ([rows]) => { const a = rows.find((r) => ym(r.month_start) === '2019-01'); const b = rows.at(-1); return ['Each point is one sampled hour. In ', { b: mw(a.month_start) }, ' bots made ', { b: in100(a.bot_event_share) }, ' public events; in ', { b: mw(b.month_start) }, ', ', { b: in100(b.bot_event_share) }, '.'] },
      say: ([month, value]) => `${month}: bots made ${value.replace(/^.*: /, '')} of public GitHub events in the sampled hour.`,
      terms: ['Bot'],
      matters: 'Code is where automated accounts are welcome: tools that update, test and label are counted here as bots.',
      method: 'Only accounts named as bots are counted; a script under a person’s name counts as a person. One hour a month swings a lot. 2026 is left out: from January, events by bot apps fell from about a third of all events to under a tenth while total events held steady, and from September the archive’s files hold far fewer events. That looks like a change in what GitHub’s public feed carries, not bots leaving.',
    }),
    tile({
      title: 'How often people read about the theory', sub: 'Views of the English Wikipedia article "Dead Internet theory", each month.',
      queries: () => ['run: article_views -> by_month'],
      explain: ['Monthly views by people of the article, both title spellings added together.'],
      draw: ([rows], body) => { const k = rows.filter((r) => !r.partial_month); C.lines(chartBox(body), k.map((r) => ms(r.month_start)), [{ name: 'Article views', values: k.map((r) => r.article_view_count), color: '--c2' }], { format: big, height: 160 }) },
      read: ([rows]) => { const k = rows.filter((r) => !r.partial_month); const b = k.at(-1); const a = k.find((r) => ym(r.month_start) === ym(b.month_start).replace(/^\d{4}/, (y) => String(+y - 1))); return ['Each point is a month. In ', { b: mw(b.month_start) }, ' people read the article ', { b: C.fmt(b.article_view_count) }, ' times', ...(a ? [', against ', { b: C.fmt(a.article_view_count) }, ' a year earlier'] : []), '.'] },
      say: ([month, value]) => `${month}: the article was read ${value.replace(/^.*: /, '')} times.`,
      terms: ['Page view'],
      matters: 'It shows when the theory was in the news, not whether it is true.',
      method: 'English Wikipedia only, views by people. The month under way is left out. The article was created in March 2023.',
    }))
}

function europol() {
  return section('"Europol says 90% of content will be AI by 2026"', '',
    verdict('Not a Europol estimate.', 'A 2022 Europol report repeated a guess it credited to a 2020 book. Europol later took the sentence out. It is still quoted as Europol’s.'),
    tile({
      title: 'How the line travelled', sub: 'Each source as published, oldest first, with a link.',
      queries: () => ['run: trends -> chain_90'],
      explain: ['Every source we read for the "90% by 2026" line, oldest first: what it claimed, for when, and what it rested on. Forecasts often quoted beside it are marked.'],
      draw: ([rows], body) => body.append(h('ol', { class: 'chain' }, ...rows.map((r) => h('li', { class: r.part === 'withdrawal' ? 'is-accent' : r.part === 'beside' ? 'muted' : '' },
        h('strong', { text: r.part === 'withdrawal' ? `${r.reporter_name}: withdrawn` : r.part === 'beside' ? `Beside it: ${r.reporter_name}` : r.reporter_name }), ` (${dw(r.statement_date)}): `,
        r.claim_text === 'none' ? '' : `${r.claim_text}${r.period_label === 'not applicable' ? '' : `, ${r.period_label}`}. `, h('span', { class: 'muted', text: r.scope_text }), ' ', link(r.source_url, 'Source'), r.checked !== 'VERIFIED' ? h('small', { text: ' Read second-hand.' }) : null)))),
      read: ([rows]) => { const s = rows.filter((r) => r.part === 'step'); const e = rows.find((r) => r.part === 'step' && /Europol/.test(r.reporter_name)); const w = rows.find((r) => r.part === 'withdrawal'); const last = s.at(-1); return ['It started as ', { b: s[0].claim_text }, ', said in ', { b: dw(s[0].statement_date) }, '. Europol wrote ', { b: e.claim_text }, ' in ', { b: dw(e.statement_date) }, ', and its ', { b: mw(w.statement_date) }, ' version drops it. Sources still credited it to Europol in ', { b: mw(last.statement_date) }, '.'] },
      terms: ['Reported figure'],
      matters: 'The line is quoted as proof the theory came true in 2026. No one measured it; it was a guess about video that grew into "all content".',
      method: 'Read from each page linked, including the April 2022 report in the Internet Archive and Europol’s current version. Rows marked second-hand were read through another writer’s account. The withdrawn version is dated by its January 2024 cover.',
    }))
}

function gaps() {
  return h('section', { class: 'section prose' }, h('div', { class: 'section__head' }, h('h2', { text: 'What is missing' }), h('p', { text: 'Figures we looked for and could not read, stated rather than filled.' })),
    h('ul', {},
            h('li', { text: 'YouTube: it reports channels removed, not how many fake accounts or AI videos it has.' }),
      h('li', { text: 'Barracuda, Arkose Labs, HUMAN and Fastly bot reports were not gathered: their figures sit behind sign-up forms or pages we could not read.' })))
}

/** The three monthly cards for one project; `q(view)` builds each card's query. */
const wikiTiles = (q, name) => [
      tile({
        title: `Who views ${name}`, sub: 'Page views each month, by kind of visitor.', cls: 'span-2',
        queries: () => [q('views_by_agent')],
        explain: [`Page views per month on ${name}, split into people, declared bots and disguised bots.`],
        draw: ([rows], body) => { const { labels, groups } = pivot(rows, 'agent_type', 'views'); return C.lines(chartBox(body), labels, [...groups].filter(([k]) => AGENTS[k]).map(([k, v]) => ({ name: AGENTS[k][0], values: v, color: AGENTS[k][1] })), { format: big, refs: [{ x: 'Apr 2020', label: 'Disguised bots counted from here' }], height: narrow() ? 220 : 300 }) },
        read: ([rows]) => { const last = ym(rows.at(-1).month_start); const u = rows.find((r) => ym(r.month_start) === last && r.agent_type === 'user'); return ['Each line is one kind of visitor. In ', { b: mw(last) }, ', people viewed ', { b: name }, ' ', { b: big(u ? u.views : 0) }, ' times.'] },
        say: ([month, ...vals]) => `${month}: ${vals.join('; ')}.`,
        terms: ['Page view', 'Spider', 'Automated'],
        method: 'From the Wikimedia Analytics API, monthly. The disguised-bot line starts in April 2020, when Wikimedia began counting it; before then those views were counted as people.',
      }),
      tile({
        title: 'Bots’ share of views and edits', sub: 'Each month.',
        queries: () => [q('bot_shares_by_month')],
        explain: [`The share of ${name}'s page views and edits made by bots, each month.`],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => ms(r.month_start)), [
          { name: 'Views by bots', values: rows.map((r) => r.bot_view_share), color: '--accent' },
          { name: 'Edits by bots', values: rows.map((r) => r.bot_edit_share), color: '--c2' },
        ], { format: p0, refs: [{ x: 'Apr 2020', label: 'Disguised bots counted' }] }),
        read: ([rows]) => { const r = rows.at(-1); return ['In ', { b: mw(r.month_start) }, ', ', { b: in100(r.bot_view_share) }, ' views and ', { b: in100(r.bot_edit_share) }, ' edits were by bots.'] },
        say: ([month, ...vals]) => `${month}: ${vals.join('; ')}.`,
        terms: ['Bot', 'Bot edit'],
      }),
      tile({
        title: 'Who edits it', sub: 'Edits each month, by kind of editor.',
        queries: () => [q('edits_by_type')],
        explain: [`Edits per month on ${name} by registered people, anonymous people and bots.`],
        draw: ([rows], body) => { const { labels, groups } = pivot(rows, 'agent_type', 'edits'); return C.lines(chartBox(body), labels, [...groups].filter(([k]) => EDITORS[k]).map(([k, v]) => ({ name: EDITORS[k][0], values: v, color: EDITORS[k][1] })), { format: big }) },
        read: ([rows]) => { const last = ym(rows.at(-1).month_start); const u = rows.find((r) => ym(r.month_start) === last && r.agent_type === 'user'); return ['In ', { b: mw(last) }, ', registered people made ', { b: big(u ? u.edits : 0) }, ' edits.'] },
        say: ([month, ...vals]) => `${month}: ${vals.join('; ')}.`,
        terms: ['Edit', 'Bot edit'],
      }),
]

function explore() {
  const pick = scope.project
  const name = pick ? S.ENTITY.label(pick) : 'Wikipedia and its sister sites'
  return h('div', { class: 'view wrap' },
    ...viewHead(`Explore: ${name}`, 'Choose a Wikipedia above to see its own traffic and editing. The address keeps your choice.'),
    section('Who reads it', 'Page views by people and by bots, each month.',
      ...wikiTiles((v) => S.projectQuery(v, scope, known), name)),
    section('Every Wikipedia', `Edits by people, ${known.year} against 2019, ${known.range}.`,
      tile({
        title: 'Where bots do most of the reading', cls: 'span-2', sub: `Bots’ share of each Wikipedia’s page views, ${known.range} ${known.year}. The most bot-heavy shown.`,
        queries: () => ['run: wikimedia -> projects_vs_2019'],
        explain: [`Each Wikipedia’s page views from declared and disguised bots, as a share of all its views, ${known.range} ${known.year}.`],
        draw: ([rows], body) => C.bars(chartBox(body), [...rows].sort((a, b) => b.bot_view_share_latest - a.bot_view_share_latest).slice(0, narrow() ? 10 : 15).map((r) => ({ label: r.name, value: r.bot_view_share_latest })), { horizontal: true, direct: true, format: p0, label: 'Share of page views from bots' }),
        read: ([rows]) => { const r = [...rows].sort((a, b) => b.bot_view_share_latest - a.bot_view_share_latest)[5]; return ['Each bar is one Wikipedia. A longer bar means more of its readers were bots. On ', { b: r.name }, ', ', { b: in100(r.bot_view_share_latest) }, ' page views came from bots.'] },
        finding: ([rows]) => { const r = rows.reduce((a, x) => (x.bot_view_share_latest > a.bot_view_share_latest ? x : a)); return [{ b: r.name }, ` had the most: ${in100(r.bot_view_share_latest)} views from bots.`] },
        say: ([name, value]) => `${name}: ${value} of page views came from bots in ${known.year} so far.`,
        terms: ['Bot', 'Page view', 'Partial period'],
        matters: 'Where bots make most of the views, a Wikipedia’s traffic says more about crawlers than about readers.',
        method: 'Bots are the ones Wikimedia caught. Those are the ones that say they are bots, and since April 2020 the ones it spots pretending to be people. Others still count as people.',
      }),
      tile({
        title: 'Which Wikipedias lost the most human editing', sub: 'Open one to see its page.', cls: 'span-2',
        queries: () => ['run: wikimedia -> projects_vs_2019'],
        explain: [`Each language’s edits by people in ${known.range} ${known.year}, and the change since the same months of 2019.`],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.project_code, name: r.name, value: r.human_edits_latest, change: r.human_edit_change_pct / 100 })), { valueLabel: `Edits by people, ${known.year}`, changeLabel: 'Since 2019', good: 'rise', onOpen: openEntity }),
        read: ([rows]) => { const r = rows[Math.floor(rows.length / 2)]; return ['Each row is one Wikipedia, biggest falls first. On ', { b: r.name }, ' people made ', { b: C.fmt(r.human_edits_latest) }, ` edits in ${known.range} ${known.year}, against `, { b: C.fmt(r.human_edits_2019) }, ' in the same months of 2019.'] },
        finding: ([rows]) => [{ b: rows[0].name }, ` fell most: ${p0(rows[0].human_edit_change_pct)} since 2019.`],
        terms: ['Edit', 'Partial period'],
        method: `${known.range} in both years, so the months of ${known.year} still to come do not count against it.`,
      })))
}

function entity() {
  const id = route.id
  const nm = S.ENTITY.label(id)
  const q = (v) => S.entityQuery(v, id, scope, known)
  return h('div', { class: 'view wrap' },
    ...viewHead(nm, `Its readers and editors, each month, and how ${known.year} compares with 2019.`, [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${nm}`]),
    tile({
      title: `${nm}, ${known.year} against 2019`, cls: 'numbers', sub: `${known.range} of each year.`,
      queries: () => [q('projects_vs_2019')],
      explain: [`Edits by people on ${nm} in ${known.range} ${known.year} and 2019, and the bot shares of its ${known.year} views and edits.`],
      draw: ([[r]], body) => body.append(h('div', { class: 'kpis' },
        ...[[`Edits by people, ${known.year}`, C.fmt(r.human_edits_latest), known.range],
          ['Edits by people, 2019', C.fmt(r.human_edits_2019), 'same months'],
          ['Change since 2019', p1(r.human_edit_change_pct), 'edits by people'],
          [`Bot share of views, ${known.year}`, p1(r.bot_view_share_latest), `bots made ${p1(r.bot_edit_share_latest)} of edits`]]
          .map(([label, value, sub]) => h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), h('div', { class: 'kpi__sub', text: sub }))))),
      read: ([[r]]) => ['People made ', { b: C.fmt(r.human_edits_latest) }, ` edits so far in ${known.year}, `, { b: p0(Math.abs(r.human_edit_change_pct)) }, r.human_edit_change_pct < 0 ? ' fewer' : ' more', ' than in the same months of 2019.'],
      terms: ['Edit', 'Bot', 'Partial period'],
      method: `Edits by people are registered plus anonymous editors. ${known.range} in both years.`,
    }),
    section('Month by month', 'Page views by kind of visitor, the bot shares, and edits by kind of editor.',
      ...wikiTiles(q, nm)))
}

function records() {
  return h('div', { class: 'view wrap' }, ...viewHead('Records', 'Every complaint in scope, newest first.'))
}
function compare() {
  const ids = route.compare
  const chips = h('div', { class: 'chips' },
    ...ids.map((id) => h('span', { class: 'chip' }, S.ENTITY.label(id),
      h('button', { type: 'button', 'aria-label': `Remove ${S.ENTITY.label(id)}`, text: '×', onclick: () => {
        focusNext = '.chip button'
        goCompare(ids.filter((x) => x !== id), { toTop: false })
      } }))))
  return h('div', { class: 'view wrap' },
    ...viewHead('Compare', `Up to ${S.COMPARE_MAX} ZIP codes side by side. Add one with the + on a ranked list, or from its page.`),
    // data-redraw: the frame swaps this in place when the picks change, while the cards update where they are.
    h('div', { 'data-redraw': 'picks' }, ids.length ? chips : h('p', { class: 'lede', text: 'Nothing picked yet.' })),
    // ADAPT: a tile per comparison, each query from S.compareQuery(view, ids, scope, known), one series per id.
  )
}
function about() {
  return h('div', { class: 'view wrap' }, ...viewHead('About the data', 'Where each number comes from, what it can and cannot say, and what is missing.'),
    h('section', { class: 'prose' },
      h('h2', { text: 'Measured here' }),
      h('ul', {},
        h('li', {}, link('https://wikimedia.org/api/rest_v1/', 'Wikimedia Analytics API'), ': page views by agent and edits by editor type, monthly, for Wikipedia and its sister sites together and for the largest Wikipedias. CC0. Disguised (automated) bots are counted from April 2020 only.'),
        h('li', {}, link('https://pubmed.ncbi.nlm.nih.gov/', 'PubMed'), ' (US National Library of Medicine): yearly counts of abstracts using chosen words, and all abstracts.'),
        h('li', {}, link('https://api.stackexchange.com/', 'Stack Exchange API'), ': questions asked on Stack Overflow each month. CC BY-SA.'),
        h('li', {}, link('https://www.gharchive.org/', 'GH Archive'), ': public GitHub events in one sampled hour a month, and how many came from bot accounts. From 2026 the archive’s public feed changed what it carries, so the trend stops at December 2025.'),
        h('li', {}, 'Monthly views of the English Wikipedia article "Dead Internet theory", from the same Wikimedia API.')),
      h('p', { text: 'Wikimedia, Stack Overflow and the article’s views are read again each month (the header says how far they reach); the rest was read on 12 December 2026. All are reshaped into monthly or yearly tables for this app; the scripts that fetch and shape them are in the package’s pipeline folder. None of these publishers made or checks this app.' }),
      h('h2', { text: 'Reported by others' }),
      h('p', { text: 'Figures published by security vendors, platforms, studies and Europol, each read on the page linked beside it and shown as theirs. Removal counts are enforcement: what a platform caught, never how many fakes exist.' }),
      h('h2', { text: 'Partial periods' }),
      h('p', { text: `The newest whole month is ${mw(known.through)}. ${known.year} is not over, so yearly comparisons use ${known.range} of every year, and ${known.year} is marked partial wherever a whole year is shown.` }),
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS || {}).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))),
    gaps())
}
function footer() {
  return h('div', {}, h('h2', { text: 'Is the internet dead?' }), h('p', { text: 'Sources: Wikimedia Analytics API, PubMed, Stack Exchange, GH Archive, and the reports linked beside each reported figure. An independent app, not produced by any of them.' }))
}

boot()
