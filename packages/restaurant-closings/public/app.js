import * as S from './scope.js'
import * as C from './charts.js'
import { cards } from './card.js'

const $ = (sel, root = document) => root.querySelector(sel)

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
  h('section', { class: 'section' }, h('div', { class: 'section__head' }, h('h2', { text: title }), h('p', { text: sub })), h('div', { class: 'grid-2' }, ...cards))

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
      ...values.map((v) => h('option', { value: v, text: v, selected: scope[key] !== null && String(scope[key]) === String(v) })))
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
  // in the lead chart's card (.lead), the explanation under it included, and the headline numbers card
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
  // The first chart a stranger sees teaches its own reading: one real mark in plain words, with its number from the rows.
  else if (![...document.querySelectorAll('#main .lead .card__read :is(strong, b)')].some((n) => /\d/.test(n.textContent))) fails.push('The lead chart has no explanation under it with a number from its rows in bold (the card\'s `read`)')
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
    const [places, k] = await Promise.all([
      query("run: restaurants -> { where: level = 'state' or level = 'county'; group_by: area_fips, place.place_label, level; order_by: level desc, place_label; limit: 5000 }"),
      query('run: restaurants -> kpis'),
    ])
    for (const r of places) if (r.area_fips && r.place_label) S.NAMES[r.area_fips] = r.place_label
    known.entity = places.filter((r) => r.area_fips && r.place_label).map((r) => r.area_fips)
    known.lean = ['blue', 'red']
    known.latest = k[0].latest_period_label
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Data through ${known.latest}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
}

// ---- Views: ADAPT. Each returns one element; tiles inside it load as they near the screen. ----

/** A view's head: crumbs, a kicker naming the view (shown by the light headers' looks), its title and lede. */
function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || ''
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}

// --c3 blue states, --c1 red states, everywhere: the theme's blue and red.
const LEAN = { blue: '--c3', red: '--c1' }
const Lean = (l) => (l === 'blue' ? 'Blue states' : 'Red states')
const signed = (v, d = 1) => `${v < 0 ? '−' : '+'}${C.pct(Math.abs(v), d)}`
const signedN = (v) => `${v < 0 ? '−' : '+'}${C.fmt(Math.abs(v))}`
const byLean = (rows, l) => rows.find((r) => r.lean === l)

// A search box that finds nothing says so, beside the frame's own search, which shows no list then.
function sayNone(input, list = document.getElementById(input.getAttribute('aria-controls'))) {
  const none = h('p', { class: 'search-none', role: 'status', hidden: true })
  input.parentElement.append(none)
  const update = () => queueMicrotask(() => {
    const t = input.value.trim()
    none.hidden = !t || !list.hidden || document.activeElement !== input
    none.textContent = none.hidden ? '' : `Nothing matches “${t}”. Try a county, such as King County, or a state.`
  })
  input.addEventListener('input', update)
  input.addEventListener('blur', update)
}
sayNone($('#search'))

function overview() {
  const qL = `run: ${S.HEADLINE} -> by_lean`
  const qK = `run: ${S.HEADLINE} -> kpis`
  const headline = h('h1', { class: 'headline', 'data-query': qL })
  const dek = h('p', { class: 'dek', 'data-query': qK })
  const changed = h('p', { class: 'changed', 'data-query': qL })
  query(qL).then((rows) => {
    const b = byLean(rows, 'blue'), r = byLean(rows, 'red')
    headline.replaceChildren(...prose(['Blue states gained restaurants too: ', { b: signed(b.change_since_2019) }, ' since 2019, against ', { b: signed(r.change_since_2019) }, ' in red ones.']))
    changed.replaceChildren(...prose(['That is ', { b: signedN(b.net_since_2019) }, ' restaurants in blue states and ', { b: signedN(r.net_since_2019) }, ' in red ones. Restaurant jobs moved ', { b: signed(b.jobs_change_since_2019) }, ' in blue states and ', { b: signed(r.jobs_change_since_2019) }, ' in red.']))
  })
  query(qK).then(([k]) => {
    dek.replaceChildren(...prose([`Every restaurant and bar the Bureau of Labor Statistics counts, 2019 Q2 against ${k.latest_period_label}: `, { b: C.fmt(k.estabs_latest) }, ' nationwide now.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Find your county or state' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a county, such as King County', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  sayNone($('input', find), $('ul', find))
  const trendSeries = (rows) => {
    const labels = [...new Set(rows.map((r) => r.period))]
    const series = ['red', 'blue'].map((l) => ({ name: Lean(l), color: LEAN[l], values: labels.map((p) => rows.find((r) => r.period === p && r.lean === l)?.establishments_total ?? null) }))
    return { labels, series }
  }
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, changed,
      tile({
        title: 'Restaurants open each quarter, red states and blue', cls: 'lead',
        queries: () => [`run: ${S.HEADLINE} -> lean_trend`],
        explain: ['Restaurants and bars open each quarter, summed over the states of each 2024 vote. Washington DC counts as blue.'],
        draw: ([rows], body) => {
          const { labels, series } = trendSeries(rows)
          C.lines(chartBox(body), labels, series, { height: innerWidth < 640 ? 140 : 190, beginAtZero: false, band: { from: labels.find((p) => p.startsWith('2019')), to: labels.at(-1), label: 'Since 2019' }, format: C.fmt })
        },
        read: ([rows]) => {
          const last = rows.at(-1).period
          const v = (l) => rows.find((r) => r.period === last && r.lean === l).establishments_total
          return ['In ' + last + ', red states had ', { b: C.fmt(v('red')) }, ' and blue states ', { b: C.fmt(v('blue')) }, '.']
        },
        say: ([period, ...vals]) => `In ${period}: ${vals.join('; ')} restaurants and bars.`,
        terms: ['QCEW', 'Restaurant', 'Blue state', 'Net change'],
        matters: 'The claim is that blue-state restaurants are dying. A count of every restaurant, quarter by quarter, shows whether there are fewer of them.',
        method: 'Red states hold more people and grew faster, so their line climbs more. Compare each line with its own 2019, not with the other line.',
        limits: 'QCEW counts restaurants open, not openings and closings: a state where many closed and more opened shows growth.',
      }),
      find),
    tile({
      title: 'The nation, then and now', cls: 'numbers',
      queries: () => [qK],
      explain: ['The national totals: restaurants and jobs in the same quarter of 2019 and the latest quarter.'],
      draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
        h('div', { class: 'kpi kpi--accent' }, h('div', { class: 'kpi__label', text: `Restaurants, ${k.latest_period_label}` }), h('div', { class: 'kpi__value', text: C.fmt(k.estabs_latest) }), h('div', { class: 'kpi__sub' }, 'against ', h('strong', { text: C.fmt(k.estabs_2019) }), ' in 2019')),
        h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: 'Change since 2019' }), h('div', { class: 'kpi__value', text: signed(k.change_since_2019) })),
        h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: 'Jobs since 2019' }), h('div', { class: 'kpi__value', text: signed(k.jobs_change_since_2019) })),
        h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: 'Change in a year' }), h('div', { class: 'kpi__value', text: signed(k.change_year) })))),
      terms: ['QCEW', 'Same quarter'],
      method: 'Jobs leave out counties whose jobs BLS withholds in either quarter.',
    }),
    tile({
      title: 'Restaurants for every 10,000 residents', sub: 'Darker states have more restaurants per person. Click a state to open it.',
      queries: () => [`run: ${S.HEADLINE} -> by_state`],
      explain: ['Each state\'s restaurants in the latest quarter for every 10,000 residents.'],
      draw: ([rows], body) => C.tileMap(chartBox(body), rows.map((r) => ({ id: r.state_name, value: r.per_10k_latest })), {
        legendTitle: 'Restaurants per 10,000 residents', format: (v) => v.toFixed(1), legendFormat: (v) => v.toFixed(0),
        onPick: (name) => { const r = rows.find((x) => x.state_name === name); if (r) openEntity(r.area_fips) },
      }),
      read: ([rows]) => { const s = [...rows].sort((a, b) => a.per_10k_latest - b.per_10k_latest); const m = s[Math.floor(s.length / 2)]; return ['A darker tile means more restaurants per person. ', { b: m.state_name }, ' has ', { b: m.per_10k_latest.toFixed(1) }, ' for every 10,000 residents.'] },
      finding: ([rows]) => { const s = [...rows].sort((a, b) => b.per_10k_latest - a.per_10k_latest); return [{ b: s[0].state_name }, ` has the most per person, ${s[0].per_10k_latest.toFixed(1)}; `, { b: s.at(-1).state_name }, ` the fewest, ${s.at(-1).per_10k_latest.toFixed(1)}.`] },
      say: ([name, value]) => `${name}: ${value} restaurants for every 10,000 residents.`,
      terms: ['Per 10,000 residents', 'Restaurant'],
      matters: 'A state can gain restaurants simply because people moved there. Per person shows how well served its residents are.',
      method: 'Tourists and people who work there but live elsewhere eat out too. So a place like Washington DC has far more restaurants than its residents alone would fill.',
    }),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Every state, and what changed →' })))
}

function explore() {
  const lean = scope.lean
  return h('div', { class: 'view wrap' },
    ...viewHead('Explore', 'Every state since the same quarter of 2019. Pick blue or red states above; click a state to open it.'),
    section('Restaurants', 'Where the count rose and where it fell.',
      ...['blue', 'red'].map((l) => tile({
        title: `Change in restaurants since 2019, ${l} states`, sub: 'Same quarter, 2019 against the latest.',
        queries: () => [S.tileQuery('states', scope, known)],
        explain: [`Each ${l} state\'s restaurants in the latest quarter against the same quarter of 2019, as a change.`],
        draw: ([rows], body) => C.divergingBars(chartBox(body), rows.filter((r) => r.lean === l).sort((a, b) => b.change_since_2019 - a.change_since_2019).map((r) => ({ id: r.area_fips, label: r.state_name, value: r.change_since_2019 })), { onPick: openEntity, label: `Change in restaurants since 2019, ${l} states` }),
        read: ([all]) => { const s = all.filter((r) => r.lean === l).sort((a, b) => a.change_since_2019 - b.change_since_2019); const m = s[Math.floor(s.length / 2)]; return m ? [{ b: m.state_name }, ', the middle state, went from ', { b: C.fmt(m.estabs_2019) }, ' to ', { b: C.fmt(m.estabs_latest) }, '.'] : [] },
        finding: ([all]) => { const rows = all.filter((r) => r.lean === l); const fell = rows.filter((r) => r.change_since_2019 < 0); return !rows.length ? [] : fell.length ? [{ b: String(fell.length) }, ` of ${rows.length} ${l} states ${fell.length === 1 ? 'has' : 'have'} fewer restaurants than in 2019: `, fell.map((r) => r.state_name).join(', '), '.'] : [`Every ${l} state has more restaurants than in 2019.`] },
        say: ([name, value]) => `${name}: ${value} restaurants since the same quarter of 2019.`,
        terms: ['Net change', 'Same quarter', 'Blue state'],
        limits: 'A rise is a net rise: closings are hidden inside it.',
        empty: `The filter above leaves out ${l} states.`,
      }))),
    section('Then and now', 'Per person, and the jobs behind the count.',
      tile({
        title: 'Restaurants per 10,000 residents, 2019 and now', sub: 'Above the line, more per person than in 2019.',
        queries: () => [S.tileQuery('states', scope, known)],
        explain: ['Each state\'s restaurants per 10,000 residents in the same quarter of 2019 (x) and the latest quarter (y).'],
        draw: ([rows], body) => C.scatterChange(chartBox(body), rows.map((r) => ({ id: r.area_fips, label: r.state_abbr, x: r.per_10k_2019, y: r.per_10k_latest })), { xTitle: '2019', yTitle: known.latest, format: (v) => v.toFixed(1), corners: { tl: '↖ more per person now', br: 'fewer now ↘' }, onPick: openEntity }),
        read: ([rows]) => { const s = [...rows].sort((a, b) => a.per_10k_latest - b.per_10k_latest); const m = s[Math.floor(s.length / 2)]; return ['Each dot is a state. ', { b: m.state_name }, ' had ', { b: m.per_10k_2019.toFixed(1) }, ' per 10,000 residents in 2019 and ', { b: m.per_10k_latest.toFixed(1) }, ' now.'] },
        say: ([name], d) => `${name}: ${d.x?.toFixed?.(1)} per 10,000 residents in 2019, ${d.y?.toFixed?.(1)} now.`,
        terms: ['Per 10,000 residents'],
        limits: 'Population comes from Census estimates; the newest quarter uses the latest year estimated.',
      }),
      tile({
        title: 'Change in restaurant jobs since 2019', sub: 'Same quarter, most gained first. Blue states are in bold. States whose jobs BLS withholds are left out.',
        queries: () => [S.tileQuery('states', scope, known)],
        explain: ['Each state\'s restaurant and bar jobs in the latest quarter against the same quarter of 2019.'],
        draw: ([rows], body) => C.divergingBars(chartBox(body), rows.filter((r) => r.jobs_change_since_2019 !== null).sort((a, b) => b.jobs_change_since_2019 - a.jobs_change_since_2019).map((r) => ({ id: r.area_fips, label: r.state_name, value: r.jobs_change_since_2019, strong: r.lean === 'blue' })), { onPick: openEntity, label: 'Change in restaurant jobs since 2019' }),
        read: ([rows]) => { const s = rows.filter((r) => r.jobs_change_since_2019 !== null).sort((a, b) => a.jobs_change_since_2019 - b.jobs_change_since_2019); return s.length > 3 ? [{ b: s.at(-1).state_name }, ' and ', { b: s.at(-2).state_name }, ' added the most restaurant jobs for their size. ', { b: s[0].state_name }, ' and ', { b: s[1].state_name }, ' lost the most.'] : [] },
        finding: ([rows]) => { const fell = rows.filter((r) => r.jobs_change_since_2019 < 0); return [{ b: String(fell.length) }, ` of ${rows.filter((r) => r.jobs_change_since_2019 !== null).length} states shown have fewer restaurant jobs than in 2019.`] },
        say: ([name, value]) => `${name}: ${value} restaurant jobs since the same quarter of 2019.`,
        terms: ['Withheld', 'Same quarter'],
        limits: 'Jobs can fall while restaurants rise: smaller places, shorter hours, or more counter service.',
      })),
    section('Wages', 'The minimum wage beside the change.',
      tile({
        title: 'Minimum wage in 2024 and the change in restaurants', sub: 'States with a minimum wage above the federal $7.25, highest first. Blue states are in bold.', cls: 'span-2',
        queries: () => [S.tileQuery('states', scope, known)],
        explain: ['Each state\'s minimum wage on January 1, 2024, and its change in restaurants since the same quarter of 2019.'],
        draw: ([rows], body) => C.divergingBars(chartBox(body), rows.filter((r) => r.min_wage_2024 > 7.25).sort((a, b) => b.min_wage_2024 - a.min_wage_2024 || b.change_since_2019 - a.change_since_2019).map((r) => ({ id: r.area_fips, label: `${r.state_name} · $${r.min_wage_2024?.toFixed(2)}`, value: r.change_since_2019, strong: r.lean === 'blue' })), { onPick: openEntity, label: 'Change in restaurants since 2019, by minimum wage' }),
        read: ([rows]) => { const s = [...rows].sort((a, b) => b.min_wage_2024 - a.min_wage_2024); const r = s[0]; return ['The top bars are the highest minimum wages. ', { b: r.state_name }, `, at $${r.min_wage_2024.toFixed(2)} an hour, went from `, { b: C.fmt(r.estabs_2019) }, ' restaurants to ', { b: C.fmt(r.estabs_latest) }, '.'] },
        finding: ([rows]) => { const hi = rows.filter((r) => r.min_wage_2024 >= 15); const up = hi.filter((r) => r.change_since_2019 > 0); return hi.length ? [{ b: String(up.length) }, ` of the ${hi.length} states with a minimum wage of $15 or more gained restaurants.`] : ['No state shown had a $15 minimum wage.'] },
        say: ([name, value]) => `${name}: ${value} restaurants since 2019.`,
        terms: ['Net change'],
        matters: 'Higher minimum wages are one of the "cuts" blamed for closings. This shows whether high-wage states lost restaurants.',
        method: 'This is a comparison, not a cause: high-wage states differ in many other ways.',
        limits: 'The minimum wage is the state’s on January 1, 2024, the latest year in the Department of Labor table; city minimums, such as Seattle’s, are higher.',
      })))
}

// A place beside its state and the nation: one series per area, from place_trend grouped by area_fips.
const NATION = 'US000'
const stateOf = (id) => `${id.slice(0, 2)}000`
const isState = (id) => id.endsWith('000')
const areaName = (id) => (id === NATION ? 'United States' : S.ENTITY.label(id))
const trendQuery = (ids) => `run: ${S.SOURCE} -> place_trend + { where: (area_fips = ${ids.map(S.lit).join(' | ')}); group_by: area_fips }`
const AREA_COLOURS = ['--accent', '--c2', '--c5', '--c4']
function areaSeries(rows, ids, field) {
  const labels = [...new Set(rows.map((r) => r.period))]
  const series = ids.map((id, i) => {
    const byP = new Map(rows.filter((r) => r.area_fips === id).map((r) => [r.period, r[field]]))
    return { name: areaName(id), color: AREA_COLOURS[i % AREA_COLOURS.length], dashed: i > 0 && ids.length === 3 && i === 2, values: labels.map((p) => byP.get(p) ?? null) }
  })
  return { labels, series }
}
const lastOf = (rows, id, field) => rows.filter((r) => r.area_fips === id && r[field] !== null).at(-1)

function entity() {
  const id = route.id
  const name = S.ENTITY.label(id)
  const state = isState(id) ? null : stateOf(id)
  const ids = [id, ...(state && S.NAMES[state] ? [state] : []), NATION]
  const qT = trendQuery(ids)
  const sumView = isState(id) ? 'by_state' : 'by_county'
  const beside = ids.slice(1).map(areaName).join(' and ')
  return h('div', { class: 'view wrap' },
    ...viewHead(name, `Restaurants and bars in ${name} each quarter since 2014, beside ${beside}.`, [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${name}`]),
    h('p', {}, h('button', { class: 'btn', type: 'button', text: inCompare(id) ? 'Open compare' : 'Add to compare', onclick: () => goCompare(inCompare(id) ? picked : [...picked, id]) }),
      state && S.NAMES[state] ? [' ', h('a', { class: 'btn', href: linkTo(S.ENTITY.view, state), text: `Open ${S.NAMES[state]}` })] : null),
    h('div', { class: 'grid-2' },
      tile({
        title: `${name}, 2019 and now`, cls: 'span-2 numbers',
        queries: () => [S.entityQuery(sumView, id, scope, known)],
        explain: [`${name}'s restaurants in the same quarter of 2019 and the latest quarter, the change, and restaurants per 10,000 residents.`],
        draw: ([[r]], body) => body.append(h('div', { class: 'kpis' },
          h('div', { class: 'kpi kpi--accent' }, h('div', { class: 'kpi__label', text: `Restaurants, ${known.latest}` }), h('div', { class: 'kpi__value', text: C.fmt(r.estabs_latest) }), h('div', { class: 'kpi__sub' }, 'against ', h('strong', { text: C.fmt(r.estabs_2019) }), ' in 2019')),
          h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: 'Change since 2019' }), h('div', { class: 'kpi__value', text: r.change_since_2019 === null ? 'n/a' : signed(r.change_since_2019) })),
          h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: 'Net change' }), h('div', { class: 'kpi__value', text: r.net_since_2019 === null ? 'n/a' : signedN(r.net_since_2019) })),
          h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: 'Per 10,000 residents' }), h('div', { class: 'kpi__value', text: r.per_10k_latest === null ? 'n/a' : r.per_10k_latest.toFixed(1) })))),
        terms: ['Net change', 'Same quarter', 'Per 10,000 residents'],
        method: 'Puerto Rico, the Virgin Islands and Connecticut’s counties for 2020 to 2023 have no Census population, so no rate per person.',
        empty: 'This place has no restaurants counted in the compared quarters.',
      }),
      tile({
        title: 'Restaurants open each quarter', cls: 'span-2',
        queries: () => [qT],
        explain: [`Restaurants and bars open each quarter in ${name}.`],
        draw: ([rows], body) => { const { labels, series } = areaSeries(rows, [id], 'establishments_total'); C.lines(chartBox(body), labels, series, { beginAtZero: false, format: C.fmt, band: { from: labels.find((p) => p.startsWith('2019')), to: labels.at(-1), label: 'Since 2019' } }) },
        read: ([rows]) => { const r = lastOf(rows, id, 'establishments_total'); return r ? [{ b: name }, ' had ', { b: C.fmt(r.establishments_total) }, ' restaurants and bars in ', r.period, ', its latest quarter.'] : [] },
        say: ([period, value]) => `In ${period}, ${name} had ${value.replace(/^.*: /, '')} restaurants and bars.`,
        terms: ['QCEW', 'Restaurant'],
        limits: 'A count of restaurants open, not of openings and closings.',
      }),
      tile({
        title: 'Restaurants per 10,000 residents', sub: `${name} against ${beside}.`,
        queries: () => [qT],
        explain: ['Restaurants per 10,000 residents each quarter, for this place, its state and the nation.'],
        draw: ([rows], body) => { const { labels, series } = areaSeries(rows, ids, 'per_10k'); C.lines(chartBox(body), labels, series, { beginAtZero: false, format: (v) => v.toFixed(1) }) },
        read: ([rows]) => { const r = lastOf(rows, id, 'per_10k'), n = lastOf(rows, NATION, 'per_10k'); return r && n ? [{ b: name }, ' has ', { b: r.per_10k.toFixed(1) }, ' restaurants for every 10,000 residents. The nation has ', { b: n.per_10k.toFixed(1) }, '.'] : [] },
        say: ([period, ...vals]) => `In ${period}: ${vals.join('; ')} restaurants per 10,000 residents.`,
        terms: ['Per 10,000 residents'],
        method: 'Tourists and people who work there but live elsewhere eat out too, so some places have more restaurants than their residents alone would fill.',
      }),
      tile({
        title: 'Average weekly wage of a restaurant job', sub: 'In dollars of each year, before inflation.',
        queries: () => [qT],
        explain: ['Restaurant and bar wages paid in the quarter over average jobs over 13 weeks.'],
        draw: ([rows], body) => { const { labels, series } = areaSeries(rows, ids, 'avg_weekly_wage_calc'); C.lines(chartBox(body), labels, series, { format: (v) => `$${C.fmt(Math.round(v))}` }) },
        read: ([rows]) => { const r = lastOf(rows, id, 'avg_weekly_wage_calc'); return r ? ['In ', r.period, ', a job in ', { b: name }, ' paid ', { b: `$${C.fmt(Math.round(r.avg_weekly_wage_calc))}` }, ' a week on average.'] : [] },
        say: ([period, ...vals]) => `In ${period}: ${vals.join('; ')} a week.`,
        terms: ['Withheld'],
        method: 'Tips reported to employers count as wages; many part-time jobs pull the average down.',
        empty: 'BLS withholds this place’s wages.',
      }),
      tile({
        title: 'Restaurant jobs each quarter', cls: 'span-2',
        queries: () => [qT],
        explain: [`Restaurant and bar jobs in ${name}, the average of each quarter's three months.`],
        draw: ([rows], body) => { const { labels, series } = areaSeries(rows, [id], 'jobs'); C.lines(chartBox(body), labels, series, { beginAtZero: false, format: (v) => C.fmt(Math.round(v)) }) },
        read: ([rows]) => { const r = lastOf(rows, id, 'jobs'); return r ? [{ b: name }, ' had ', { b: C.fmt(Math.round(r.jobs)) }, ' restaurant jobs in ', r.period, '.'] : [] },
        say: ([period, value]) => `In ${period}, ${name} had ${value.replace(/^.*: /, '')} restaurant jobs.`,
        terms: ['Withheld'],
        empty: 'BLS withholds this place’s jobs.',
      })))
}

function records() {
  return about()
}
function compare() {
  const ids = route.compare
  const chips = h('div', { class: 'chips' },
    ...ids.map((id) => h('span', { class: 'chip' }, S.ENTITY.label(id),
      h('button', { type: 'button', 'aria-label': `Remove ${S.ENTITY.label(id)}`, text: '×', onclick: () => {
        focusNext = '.chip button'
        goCompare(ids.filter((x) => x !== id), { toTop: false })
      } }))))
  const q = () => S.compareQuery('place_trend', ids, scope, known, 'group_by: area_fips')
  const card = (title, field, fmt, read, extra = {}) => tile({
    title, cls: 'span-2', queries: () => [q()],
    explain: [`${title}, each quarter, for each place picked.`],
    draw: ([rows], body) => { const { labels, series } = areaSeries(rows, ids, field); C.lines(chartBox(body), labels, series, { beginAtZero: false, format: fmt }) },
    read: ([rows]) => { const last = ids.map((id) => lastOf(rows, id, field)).filter(Boolean); return last.length ? [read, ...last.flatMap((r, i) => [i ? '; ' : '', { b: S.ENTITY.label(r.area_fips) }, ' ', fmt(r[field])]), '.'] : [] },
    say: ([period, ...vals]) => `In ${period}: ${vals.join('; ')}.`,
    ...extra,
  })
  return h('div', { class: 'view wrap' },
    ...viewHead('Compare', `Up to ${S.COMPARE_MAX} counties or states side by side. Add one from its page, or find it in the search box.`),
    h('div', { 'data-redraw': 'picks' }, ids.length ? chips : h('p', { class: 'lede', text: 'Nothing picked yet. Open a county or state and press Add to compare.' })),
    ids.length ? h('div', { class: 'grid-2' },
      card('Restaurants per 10,000 residents', 'per_10k', (v) => v.toFixed(1), 'Latest quarter: ', { terms: ['Per 10,000 residents'] }),
      card('Average weekly wage of a restaurant job', 'avg_weekly_wage_calc', (v) => `$${C.fmt(Math.round(v))}`, 'Latest quarter, a week: ', { terms: ['Withheld'], method: 'Dollars of each year, before inflation.' }),
      card('Restaurants open each quarter', 'establishments_total', C.fmt, 'Latest quarter: ', { terms: ['Restaurant'], method: 'A count, so big places sit high: compare each line with its own past.' })) : null)
}
function about() {
  const src = [
    ['Restaurants, jobs and wages', 'US Bureau of Labor Statistics, Quarterly Census of Employment and Wages (QCEW), industry 722, private ownership, the nation, states and counties, 2014 Q1 to 2026 Q2', 'US government work, public domain', 'https://www.bls.gov/cew/additional-resources/open-data/'],
    ['Residents', 'US Census Bureau, county population estimates (vintages 2020 and 2025), 2014 to 2025; states and nation summed from counties', 'US government work, public domain', 'https://www.census.gov/programs-surveys/popest.html'],
    ['Minimum wage', 'US Department of Labor, Wage and Hour Division, state minimum wage history, 2014 to 2024; the federal $7.25 where a state’s is lower or absent', 'US government work, public domain', 'https://www.dol.gov/agencies/whd/state/minimum-wage/history'],
    ['Blue and red', 'MIT Election Data and Science Lab, 2024 presidential vote by state; blue or red is whichever of Harris and Trump led', 'CC0 per the topic brief; the repository states no licence', 'https://github.com/MEDSL/2024-elections-official'],
  ]
  return h('div', { class: 'view wrap' }, ...viewHead('About the data', 'Where the numbers come from, how they fit together, and what they cannot say.'),
    h('section', { class: 'prose' },
      h('h2', { text: 'Sources' }),
      h('table', { class: 'table' }, h('thead', {}, h('tr', {}, h('th', { text: 'What' }), h('th', { text: 'Source' }), h('th', { text: 'Terms' }))),
        h('tbody', {}, ...src.map(([what, who, terms, url]) => h('tr', {}, h('td', { text: what }), h('td', {}, h('a', { href: url, target: '_blank', rel: 'noopener', text: who })), h('td', { text: terms }))))),
      h('h2', { text: 'How it fits together' }),
      h('p', { text: 'Every quarter of the QCEW is one row per place: the nation, each state and each county, by its five-digit FIPS code. Population joins by place and year (the newest quarter uses the latest year estimated), the minimum wage by state and year, and the 2024 vote by state. Changes compare the same quarter of 2019, the last year before the pandemic, with the latest quarter, so seasons do not move the numbers.' }),
      h('h2', { text: 'What it cannot say' }),
      h('ul', {},
        h('li', { text: 'The QCEW counts restaurants open, not openings and closings. A state where many closed and more opened shows growth. BLS publishes openings and closings for the nation only, so they are left out.' }),
        h('li', { text: 'An establishment is a location: a chain counts once per restaurant. Only privately owned ones are counted.' }),
        h('li', { text: 'Where few employers report, BLS withholds a county’s jobs and wages. Its restaurants still count; its jobs change is left blank, and state and group totals of jobs leave it out of both quarters.' }),
        h('li', { text: 'Connecticut’s counties have no Census population for 2020 to 2023, so they have no rate per person in those years. Puerto Rico and the Virgin Islands have no population or vote here.' }),
        h('li', { text: 'Blue and red are the 2024 presidential vote, a single label for each state; the comparison is a correlation, not a cause.' })),
      h('h2', { text: 'Rebuild it' }),
      h('p', { text: 'The scripts in the package’s pipeline folder fetch each source, shape it and load it into managed tables; the model is restaurant-closings.malloy.' }),
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS || {}).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))))
}
function footer() {
  return h('div', {}, h('h2', { text: 'Restaurants, red and blue' }), h('p', { text: `Source: ${S.SOURCES}. An independent app, not produced by any of them.` }))
}

boot()
