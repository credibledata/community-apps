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
    // The lists the scope and search need, as strings with nulls dropped.
    const [k, companies, partners, severities, counties] = await Promise.all([
      query(`run: ${S.SOURCE} -> kpis`),
      query(`run: ${S.SOURCE} -> { group_by: company; order_by: company }`),
      query(`run: ${S.SOURCE} -> { group_by: partner; order_by: partner }`),
      query(`run: ${S.SOURCE} -> { group_by: severity, severity_order; order_by: severity_order }`),
      query(`run: ${S.SOURCE} -> { group_by: county_fips, place.place; where: county_fips is not null; order_by: place }`),
    ])
    const values = (rows, f) => rows.map((r) => r[f]).filter((v) => v !== null && v !== undefined).map(String)
    known.company = values(companies, 'company')
    known.partner = values(partners, 'partner')
    known.severity = values(severities, 'severity')
    for (const r of counties) S.NAMES[r.county_fips] = r.place || r.county_fips
    known.entity = values(counties, 'county_fips')
    known.latest = String(k[0].latest_month).slice(0, 7)
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Crash reports through ${String(known.latest).replace(/^(\d{4})-(\d{2}).*/, (m, y, mo) => `${MONTHS[+mo - 1]} ${y}`)}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
  document.body.dataset.loaded = ''
}

// ---- Views: ADAPT. Each returns one element; tiles inside it load as they near the screen. ----

/** A view's head: crumbs, a kicker naming the view (shown by the light headers' looks), its title and lede. */
function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || ''
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}

/**
 * The forest plot: one row per county, a dot at its percent fewer injury crashes than human drivers and a line across
 * its 95% confidence interval. A bigger dot is more miles. Drawn here with d3, since the chart module has no interval
 * chart. rows: [{ id, label, value, low, high, miles }]. opts: onPick(id), label.
 */
function forest(el, rows, { onPick, label = 'Forest plot' } = {}) {
  const data = rows.filter((r) => Number.isFinite(r.value))
  const draw = () => {
    const w = Math.max(300, el.clientWidth || 600)
    const narrow = w < 520
    const step = 28
    const m = { t: 26, b: 30, l: narrow ? 120 : 190, r: 52 }
    const ht = m.t + step * data.length + m.b
    const lo = Math.min(0, ...data.map((r) => (Number.isFinite(r.low) ? r.low : r.value)))
    const x = d3.scaleLinear([lo, 1], [m.l, w - m.r])
    const size = d3.scaleSqrt([0, d3.max(data, (r) => r.miles || 0) || 1], [3, 9])
    const svg = d3.create('svg').attr('viewBox', `0 0 ${w} ${ht}`).attr('width', w).attr('height', ht).attr('role', 'img').attr('aria-label', label)
    svg.append('g').attr('class', 'fx-ax').attr('transform', `translate(0,${ht - m.b})`)
      .call(d3.axisBottom(x).ticks(narrow ? 3 : 6).tickSize(-(ht - m.t - m.b)).tickFormat((v) => C.pct(v, 0)))
      .call((a) => a.select('.domain').remove())
    svg.append('text').attr('class', 'fx-lab').attr('x', m.l).attr('y', 12).text(narrow ? 'further right is safer →' : '← fewer than human drivers: further right is safer →')
    const g = svg.append('g').selectAll('g').data(data).join('g').attr('transform', (r, i) => `translate(0,${m.t + i * step + step / 2})`)
      .style('cursor', (r) => (onPick && r.pickable ? 'pointer' : null))
      .on('click', (e, r) => onPick && r.pickable && onPick(r.id))
    g.append('title').text((r) => `${r.label}: ${C.pct(r.value, 0)} fewer injury crashes than human drivers` + (Number.isFinite(r.low) ? ` (95% range ${C.pct(r.low, 0)} to ${C.pct(r.high, 0)})` : '') + `, over ${C.fmt(r.miles)} million miles.`)
    g.append('rect').attr('class', 'fx-row').attr('x', 0).attr('y', -step / 2).attr('width', w).attr('height', step).style('fill', 'transparent')
    g.append('text').attr('class', 'fx-lab').attr('x', m.l - 10).attr('dy', '0.35em').attr('text-anchor', 'end').text((r) => (narrow ? r.label.replace(/ County$/, '') : r.label))
    g.filter((r) => Number.isFinite(r.low)).append('line').attr('x1', (r) => x(r.low)).attr('x2', (r) => x(r.high)).style('stroke', 'var(--text-soft)').style('stroke-width', 2)
    g.append('circle').attr('cx', (r) => x(r.value)).attr('r', (r) => size(r.miles || 0)).style('fill', 'var(--c1)')
    g.append('text').attr('class', 'fx-num').attr('x', w - m.r + 8).attr('dy', '0.35em').text((r) => C.pct(r.value, 0))
    el.replaceChildren(svg.node())
  }
  draw()
  el.__ro?.disconnect()
  let lastW = el.clientWidth
  el.__ro = new ResizeObserver(() => { if (Math.abs(el.clientWidth - lastW) > 4) { lastW = el.clientWidth; draw() } })
  el.__ro.observe(el)
}

const forestRows = (rows) => rows.map((r) => ({ id: r.county_fips, label: r.location_label, value: r.pct_fewer, low: r.pct_fewer_low, high: r.pct_fewer_high, miles: r.million_miles, pickable: known.entity.includes(r.county_fips) }))
const byLabel = (rows, re) => rows.find((r) => re.test(r.location_label))

/** Dates as a reader says them: 2019-01-01 becomes January 2019. */
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const spokenDates = (s) => String(s).replace(/(\d{4})-(\d{2})-\d{2}/g, (m, y, mo) => `${MONTHS[+mo - 1]} ${y}`)

function overview() {
  const qC = `run: ${S.HEADLINE} -> by_county`
  const qK = `run: ${S.HEADLINE} -> kpis`
  const headline = h('h1', { class: 'headline', 'data-query': qC })
  const dek = h('p', { class: 'dek', 'data-query': qK })
  const changed = h('p', { class: 'changed', 'data-query': qK })
  query(qC).then((rows) => {
    const la = byLabel(rows, /^Los Angeles/)
    const sf = byLabel(rows, /^San Francisco/)
    headline.replaceChildren(...prose(['In Los Angeles, Waymo had ', { b: C.pct(la.pct_fewer, 0) }, ' fewer injury crashes than human drivers; in San Francisco, ', { b: C.pct(sf.pct_fewer, 0) }, ' fewer.']))
  })
  query(qK).then((rows) => {
    const inj = rows.find((r) => /^Injury/.test(r.outcome_label))
    const ser = rows.find((r) => /^Serious/.test(r.outcome_label))
    dek.replaceChildren(...prose(['Over ', { b: C.fmt(Math.round(inj.million_miles)) }, ' million driverless miles, by Waymo’s own count and benchmark.']))
    changed.replaceChildren(...prose(['Serious injuries: ', { b: C.fmt(ser.waymo_crash_count) }, ' Waymo crashes, against ', { b: C.fmt(Math.round(ser.benchmark_crash_count)) }, ' expected from human drivers.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Find your county' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a county, such as Travis', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, find,
      tile({
        title: 'How much safer, county by county', sub: 'Injury crashes, the five counties with most miles.', cls: 'lead',
        queries: () => [S.tileQuery('forest', S.DEFAULT_SCOPE, known)],
        explain: ['Waymo’s percent fewer injury crashes than its human benchmark in each county it reports, with Waymo’s 95% confidence interval, most miles first.'],
        draw: ([rows], body) => forest(chartBox(body), forestRows(rows.slice(0, 5)), { onPick: openEntity, label: 'Percent fewer injury crashes than human drivers, the five counties with the most miles' }),
        read: ([rows]) => { const r = byLabel(rows, /^Los Angeles/); return ['Each dot is a county. Further right means fewer crashes than people would have had. In ', { b: r.location_label }, ', over ', { b: C.fmt(Math.round(r.million_miles)) }, ' million miles, Waymo had ', { b: C.pct(r.pct_fewer, 0) }, ' fewer, and the line says the true figure is most likely between ', { b: C.pct(r.pct_fewer_low, 0) }, ' and ', { b: C.pct(r.pct_fewer_high, 0) }, '.'] },
        terms: ['Benchmark', 'Percent fewer', 'Confidence interval', 'Rider-only miles', 'Injury crash'],
        matters: 'One national number hides that the gap is far wider in San Francisco’s dense streets than in Phoenix or Los Angeles, where human drivers crash less to begin with.',
        method: 'Waymo’s figures, from its Safety Impact hub: its crash count and a benchmark of human crash rates on the same kinds of roads, both published by Waymo. Every county Waymo reports is on Explore.',
      }), changed),
    tile({
      title: 'Every outcome, all of Waymo’s miles', cls: 'numbers',
      queries: () => [qK],
      explain: ['Each outcome for all of Waymo’s locations and crash types: Waymo’s percent fewer crashes than its human benchmark.'],
      draw: ([rows], body) => body.appendChild(h('div', { class: 'kpis' }, ...rows.map((r, i) => h('div', { class: `kpi${i === 1 ? ' kpi--accent' : ''}` },
        h('div', { class: 'kpi__label', text: r.outcome_label }),
        h('div', { class: 'kpi__value', text: C.pct(r.pct_fewer, 0) }),
        h('div', { class: 'kpi__sub' }, 'fewer: ', h('strong', { text: C.fmt(r.waymo_crash_count) }), ' against ', h('strong', { text: C.fmt(Math.round(r.benchmark_crash_count)) }), ' expected'))))),
      terms: ['Benchmark', 'Percent fewer'],
      method: 'Waymo’s own counts and benchmark, through September 2026.',
    }),
    section('What else the data says', 'Two more ways to see it, and a figure someone else reported.',
      tile({
        title: 'Half the time, the robotaxi was standing still', sub: 'Every company’s crash reports to NHTSA, by whether its vehicle was moving.',
        queries: () => [S.tileQuery('avState', S.DEFAULT_SCOPE, known)],
        explain: ['Crash reports filed under the Standing General Order, by whether the automated vehicle was stopped or moving.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.av_state, value: r.reports })), { horizontal: true, direct: true, label: 'Crash reports by whether the vehicle was moving' }),
        read: ([rows]) => [{ b: C.fmt(rows[0].reports) }, ' reports had the automated vehicle ', { b: rows[0].av_state.toLowerCase() }, '.'],
        terms: ['Standing General Order', 'Crash report'],
        method: 'A report says who was involved, not who was at fault.',
      }),
      tile({
        title: 'What Swiss Re found in insurance claims', sub: 'Reported by Swiss Re, not measured in this app.',
        queries: () => [S.tileQuery('reported', S.DEFAULT_SCOPE, known)],
        explain: ['The figures Swiss Re published about Waymo’s insurance claims, as it reported them.'],
        draw: ([rows], body) => body.appendChild(h('ul', { class: 'reported' }, ...rows.map((r) => h('li', {},
          h('strong', { text: `${r.value} ${r.unit}` }), ` ${r.measure} (${spokenDates(r.period)}). `,
          h('a', { href: r.url, target: '_blank', rel: 'noopener', text: `${r.reporter}, ${spokenDates(String(r.published).slice(0, 10))}` }))))),
        matters: 'Insurance claims are a second, independent count of the same question, from the people who pay for crashes.',
        method: 'These are Swiss Re’s numbers, quoted as published. No rate in this app is computed from them.',
      })),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Explore every crash report →' })))
}

function explore() {
  return h('div', { class: 'view wrap' },
    ...viewHead('Explore', 'Waymo against human drivers, then every company’s crash reports. Click a bar to filter the reports; the address keeps the view.'),
    section('Waymo against human drivers', 'Waymo’s own figures: where its lead is largest and smallest.',
      tile({
        title: 'Every county Waymo reports', sub: 'Injury crashes against human drivers, most miles first. Click a county to open it.', cls: 'span-2',
        queries: () => [S.tileQuery('forest', scope, known)],
        explain: ['Waymo’s percent fewer injury crashes than its human benchmark in every county it reports, with its 95% confidence interval.'],
        draw: ([rows], body) => forest(chartBox(body), forestRows(rows), { onPick: openEntity, label: 'Percent fewer injury crashes than human drivers, by county' }),
        read: ([rows]) => { const r = rows.at(-1); return ['A longer line means fewer miles and less certainty. ', { b: r.location_label }, ' has ', { b: C.fmt(r.waymo_crash_count) }, r.waymo_crash_count === 1 ? ' injury crash' : ' injury crashes', ', so its range runs from ', { b: C.pct(r.pct_fewer_low, 0) }, ' to ', { b: C.pct(r.pct_fewer_high, 0) }, '.'] },
        finding: ([rows]) => { const r = [...rows].filter((x) => x.million_miles > 20).sort((a, b) => b.pct_fewer - a.pct_fewer)[0]; return ['Among counties with over 20 million miles, ', { b: r.location_label }, ' shows the biggest lead, ', { b: C.pct(r.pct_fewer, 0) }, ' fewer.'] },
        terms: ['Benchmark', 'Percent fewer', 'Confidence interval'],
        method: 'Harris and Bexar have no Waymo injury crash yet: 100% fewer so far, which is not proof of none to come.',
      }),
      tile({
        title: 'Which crashes Waymo avoids best', sub: 'Injury crashes by kind, all of Waymo’s miles.',
        queries: () => [S.tileQuery('crashTypes', scope, known)],
        explain: ['Waymo’s percent fewer injury crashes than its human benchmark, for each kind of crash.'],
        draw: ([rows], body) => C.bars(chartBox(body), [...rows].sort((a, b) => b.pct_fewer - a.pct_fewer).map((r) => ({ label: r.crash_type, value: r.pct_fewer })), { horizontal: true, direct: true, color: '--c1', format: (v) => C.pct(v, 0), label: 'Percent fewer injury crashes by kind of crash' }),
        read: ([rows]) => { const r = rows.find((x) => /Pedestrian/.test(x.crash_type)) || rows[0]; return ['A longer bar is a bigger lead over human drivers. In ', { b: r.crash_type.toLowerCase() }, ' crashes, Waymo had ', { b: C.pct(r.pct_fewer, 0) }, ' fewer.'] },
        finding: ([rows]) => { const r = [...rows].sort((a, b) => a.pct_fewer - b.pct_fewer)[0]; return ['The smallest lead: ', { b: r.crash_type }, ', ', { b: C.pct(r.pct_fewer, 0) }, ' fewer.'] },
        terms: ['Benchmark', 'Percent fewer'],
        method: 'V2V is vehicle to vehicle; F2R is front to rear, the robotaxi struck from behind or striking. Waymo’s categories.',
      }),
      tile({
        title: 'Waymo’s crashes, month by month', sub: 'All crashes on Waymo’s hub, and those with an injury.',
        queries: () => [S.tileQuery('waymoMonths', scope, known)],
        explain: ['Waymo’s crashes per month, and those with any injury, from its Safety Impact hub.'],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.crash_month).slice(0, 7)), [
          { name: 'All crashes', values: rows.map((r) => r.crashes), color: '--c-bar' },
          { name: 'Injury crashes', values: rows.map((r) => r.injury_crashes), color: '--c1' }]),
        read: ([rows]) => ['The count grows as the fleet drives more. In ', { b: String(rows.at(-1).crash_month).slice(0, 7) }, ', Waymo listed ', { b: C.fmt(rows.at(-1).crashes) }, ' crashes, ', { b: C.fmt(rows.at(-1).injury_crashes) }, ' with an injury.'],
        terms: ['Injury crash'],
        method: 'A count, not a rate: more miles bring more crashes. The rates are in the county chart.',
      })),
    section('Every company’s crash reports', 'NHTSA’s Standing General Order reports, April 2025 on. Click a bar to filter.',
      tile({
        title: 'Which companies report most', sub: 'Click a company to filter.',
        queries: () => [S.tileQuery('companies', scope, known)],
        explain: ['Crash reports per company under the filters.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 10).map((r) => ({ label: r.company, value: r.reports })), { horizontal: true, selected: scope.company, onPick: (v) => toggleScope('company', v) }),
        say: (lines, d) => `${d.label} filed ${C.fmt(d.value)} crash ${d.value === 1 ? 'report' : 'reports'}. Click to filter.`,
        read: ([rows]) => { const r = rows[Math.min(2, rows.length - 1)]; return ['A longer bar means more reports. ', { b: r.company }, ' filed ', { b: C.fmt(r.reports) }, '.'] },
        finding: ([rows]) => [{ b: rows[0].company }, ' filed the most, ', { b: C.fmt(rows[0].reports) }, ': it drives the most driverless miles.'],
        terms: ['Standing General Order', 'Crash report'],
        method: 'Reports, not rates: only Waymo publishes its miles, so other companies cannot be compared per mile.',
      }),
      tile({
        title: 'What the robotaxis crashed with', sub: 'Click one to filter.',
        queries: () => [S.tileQuery('partners', scope, known)],
        explain: ['Crash reports by what the automated vehicle collided with.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.partner, value: r.reports })), { horizontal: true, selected: scope.partner, onPick: (v) => toggleScope('partner', v) }),
        say: (lines, d) => `In ${C.fmt(d.value)} ${d.value === 1 ? 'report' : 'reports'}, the other party was ${d.label.toLowerCase()}. Click to filter.`,
        read: ([rows]) => { const r = rows.find((x) => /Pedestrian/.test(x.partner)) || rows.at(-1); return [{ b: C.fmt(r.reports) }, ' reports involved a ', { b: r.partner.toLowerCase() }, '. ', { b: C.fmt(r.injury_reports) }, ' of them had an injury.'] },
        terms: ['Crash report'],
      }),
      tile({
        title: 'How badly anyone was hurt', sub: 'Click one to filter.',
        queries: () => [S.tileQuery('severity', scope, known)],
        explain: ['Crash reports by the worst injury reported.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.severity, value: r.reports })), { horizontal: true, selected: scope.severity, onPick: (v) => toggleScope('severity', v) }),
        say: (lines, d) => `${C.fmt(d.value)} ${d.value === 1 ? 'report' : 'reports'} ${d.label === 'No injury reported' ? 'reported no injury' : d.label === 'Unknown' ? 'gave no injury level' : `had a ${d.label.toLowerCase()} injury at worst`}. Click to filter.`,
        read: ([rows]) => { const r = rows.find((x) => x.severity === 'Minor') || rows[0]; return [{ b: C.fmt(r.reports) }, ' reports had a ', { b: r.severity.toLowerCase() }, ' injury at worst.'] },
        terms: ['Crash report', 'Injury crash'],
        method: 'Severity is what the company reported when it filed, often before medical records.',
      }),
      tile({
        title: 'Counties with the most reports', sub: 'Open a county’s page.',
        queries: () => [S.tileQuery('counties', scope, known, 'order_by: reports desc; limit: 12')],
        explain: ['The counties with the most crash reports under the filters.'],
        draw: ([rows], body) => C.rankTable(body, rows.filter((r) => r.county_fips).map((r) => ({ id: r.county_fips, name: S.ENTITY.label(r.county_fips), value: r.reports })), { valueLabel: 'Reports', onOpen: openEntity }),
        finding: ([rows]) => [{ b: S.ENTITY.label(rows[0].county_fips) }, ' has the most reports, ', { b: C.fmt(rows[0].reports) }, '.'],
        terms: ['County', 'Crash report'],
      })),
    section('The roads they share', 'Everyone killed on US roads each year, by any driver.',
      tile({
        title: 'Deaths on US roads, by year', sub: 'All drivers, all US counties (FARS).',
        queries: () => [S.tileQuery('deaths', scope, known)],
        explain: ['People killed in crashes on US public roads each year, and those off freeways.'],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.year)), [
          { name: 'All roads', values: rows.map((r) => r.death_count), color: '--c2' },
          { name: 'Off freeways', values: rows.map((r) => r.street_death_count), color: '--c-bar' }]),
        read: ([rows]) => ['In ', { b: String(rows.at(-1).year) }, ', ', { b: C.fmt(rows.at(-1).death_count) }, ' people died on US roads.'],
        terms: ['FARS'],
        matters: 'This is the toll human drivers set: the number any safer driver would bring down.',
        method: 'FARS counts a death within 30 days of the crash. Its newest year is 2024.',
      })))
}

function entity() {
  const id = route.id
  const name = S.ENTITY.label(id)
  const where = `where: county_fips = ${S.lit(id)}`
  return h('div', { class: 'view wrap' },
    ...viewHead(name, 'Waymo’s own record here against human drivers, every company’s crash reports, and the road deaths of every driver.', [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${name}`]),
    section('Waymo against human drivers here', 'Waymo’s own figures for this county, all of its rider-only miles.',
      tile({
        title: 'How many fewer crashes than human drivers', sub: 'Each kind of outcome, most severe first.', cls: 'span-2',
        queries: () => [`run: waymo_benchmarks -> outcome_by_county + { ${where} }`],
        explain: ['Waymo’s crashes and the crashes human drivers would be expected to have over the same miles in this county, for each outcome.'],
        empty: 'Waymo publishes no figures for this county: it does not run rider-only service here, or groups it with others.',
        draw: ([rows], body) => C.bars(chartBox(body), [...rows[0].outcomes].sort((a, b) => a.outcome_order - b.outcome_order).map((o) => ({ label: o.outcome_label, value: o.pct_fewer })), { horizontal: true, direct: true, color: '--c1', format: (v) => C.pct(v, 0), label: `Percent fewer crashes than human drivers in ${name}` }),
        read: ([rows]) => { const o = rows[0].outcomes.find((x) => x.outcome_order === 2) || rows[0].outcomes[0]; return ['Over ', { b: C.fmt(Math.round(rows[0].million_miles)) }, ' million miles, Waymo had ', { b: C.fmt(o.waymo_crash_count) }, ' ', o.outcome_label.toLowerCase().replace(/crashes$/, o.waymo_crash_count === 1 ? 'crash' : 'crashes'), ' where human drivers would be expected to have ', { b: C.fmt(Math.round(o.benchmark_crash_count)) }, ': ', { b: C.pct(o.pct_fewer, 0) }, ' fewer.'] },
        terms: ['Rider-only miles', 'Benchmark', 'Percent fewer'],
        method: 'Waymo’s figures, measured against its own human benchmark. A county with few miles and no serious crash shows 100% fewer, which is not proof of none to come.',
      })),
    section('Crash reports filed here', 'NHTSA’s Standing General Order reports from every company, under the filters.',
      tile({
        title: 'Which companies filed reports here', sub: 'Reports per company in this county.',
        queries: () => [S.entityQuery('by_company', id, scope, known, 'order_by: reports desc; limit: 10')],
        explain: ['Crash reports per company in this county, under the filters.'],
        empty: 'No company filed a crash report in this county under these filters.',
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.company, value: r.reports })), { horizontal: true, label: `Crash reports by company in ${name}` }),
        read: ([rows]) => [{ b: rows[0].company }, ' filed ', { b: C.fmt(rows[0].reports) }, rows[0].reports === 1 ? ' report' : ' reports', ' here, ', { b: C.fmt(rows[0].injury_reports) }, ' with an injury.'],
        terms: ['Standing General Order', 'Crash report'],
        method: 'Reports, not rates: only Waymo publishes its miles.',
      }),
      tile({
        title: 'Crash reports per month', sub: 'Every company, this county.',
        queries: () => [S.entityQuery('by_month', id, scope, known)],
        explain: ['This county’s crash reports per month under the filters, and those with an injury.'],
        empty: 'No crash reports in this county under these filters.',
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.incident_month).slice(0, 7)), [
          { name: 'All reports', values: rows.map((r) => r.reports), color: '--c-bar' },
          { name: 'With an injury', values: rows.map((r) => r.injury_reports), color: '--c1' }]),
        read: ([rows]) => ['In ', { b: String(rows.at(-1).incident_month).slice(0, 7) }, ', its latest month, ', { b: C.fmt(rows.at(-1).reports) }, rows.at(-1).reports === 1 ? ' report was' : ' reports were', ' filed here.'],
        terms: ['Crash report', 'County'],
        method: 'The latest month is still being filed, so its count is low; a month with no report has no point.',
      })),
    section('Road deaths here', 'Everyone killed on this county’s roads, by any driver (FARS).',
      tile({
        title: 'Deaths on this county’s roads, by year', sub: 'All roads, and off freeways.',
        queries: () => [`run: counties -> deaths_by_year + { ${where} }`],
        explain: ['People killed in crashes on public roads in this county each year, and those off freeways.'],
        empty: 'FARS records no road death in this county in these years.',
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.yr)), [
          { name: 'All roads', values: rows.map((r) => r.death_count), color: '--c2' },
          { name: 'Off freeways', values: rows.map((r) => r.street_death_count), color: '--c-bar' }]),
        read: ([rows]) => ['In ', { b: String(rows.at(-1).yr) }, ', ', { b: C.fmt(rows.at(-1).death_count) }, rows.at(-1).death_count === 1 ? ' person' : ' people', ' died on roads in ', name, '.'],
        terms: ['FARS', 'County'],
        matters: 'The toll human drivers set here: what a safer driver would bring down.',
        method: 'FARS counts a death within 30 days of the crash. Its newest year is 2024; the robotaxi figures are later.',
      })))
}

function records() {
  const cols = [['incident_month', 'Month', (v) => String(v).slice(0, 7)], ['company', 'Company'], ['place', 'Place'], ['partner', 'Crashed with'], ['severity', 'Worst injury'], ['av_movement', 'Robotaxi was'], ['roadway_type', 'Road']]
  return h('div', { class: 'view wrap' }, ...viewHead('Records', 'Every crash report under the filters, newest first. Each row is one report a company filed with NHTSA.'),
    tile({
      title: 'Crash reports', sub: 'The newest 200 under the filters.', cls: 'span-2',
      queries: () => [S.tileQuery('records', scope, known, 'order_by: incident_month desc; limit: 200')],
      explain: ['Crash reports under the filters, newest month first, at most 200.'],
      empty: 'No crash report matches these filters.',
      draw: ([rows], body) => body.append(h('div', { class: 'records' }, h('table', {},
        h('thead', {}, h('tr', {}, ...cols.map(([, label]) => h('th', { scope: 'col', text: label })))),
        h('tbody', {}, ...rows.map((r) => h('tr', {}, ...cols.map(([k, , f]) => h('td', { text: r[k] == null ? '–' : f ? f(r[k]) : String(r[k]) })))))))),
      read: ([rows]) => ['The newest report is from ', { b: rows[0].company }, ' in ', { b: rows[0].place || 'an unnamed place' }, ', ', { b: String(rows[0].incident_month).slice(0, 7) }, '.'],
      terms: ['Crash report', 'Standing General Order'],
      method: 'A report is not a finding of fault: companies must report any crash their vehicle was in, whoever caused it. NHTSA redacts some fields, shown as –.',
    }))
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
    ...viewHead('Compare', `Up to ${S.COMPARE_MAX} counties side by side. Add one with the + on a ranked list, or from its page.`),
    // data-redraw: the frame swaps this in place when the picks change, while the cards update where they are.
    h('div', { 'data-redraw': 'picks' }, ids.length ? chips : h('p', { class: 'lede', text: 'Nothing picked yet.' })),
    // ADAPT: a tile per comparison, each query from S.compareQuery(view, ids, scope, known), one series per id.
  )
}
function about() {
  const p = (...kids) => h('p', {}, ...kids)
  const a = (href, text) => h('a', { href, text, target: '_blank', rel: 'noopener' })
  return h('div', { class: 'view wrap' }, ...viewHead('About the data', 'Three public datasets, joined by county, and one company’s report quoted beside them.'),
    h('section', { class: 'prose' },
      h('h2', { text: 'Sources' }),
      h('dl', {},
        h('dt', {}, a('https://waymo.com/safety/impact/', 'Waymo Safety Impact data hub')),
        h('dd', { text: 'Waymo’s rider-only miles and its crashes against a human benchmark, by county and kind of crash, with 95% confidence intervals; and its list of crashes. Published by Waymo for anyone to use; credited to Waymo. These are the company’s own figures about itself.' }),
        h('dt', {}, a('https://www.nhtsa.gov/laws-regulations/standing-general-order-crash-reporting', 'NHTSA Standing General Order crash reports')),
        h('dd', { text: 'Every crash an automated driving system was in, reported by each company, April 2025 on. A US government work, in the public domain.' }),
        h('dt', {}, a('https://www.nhtsa.gov/research-data/fatality-analysis-reporting-system-fars', 'NHTSA Fatality Analysis Reporting System (FARS)')),
        h('dd', { text: 'Every death on a US public road, 2019 to 2024, by county. A US government work, in the public domain.' }),
        h('dt', { text: 'Swiss Re (reported)' }),
        h('dd', { text: 'Swiss Re’s comparison of Waymo’s insurance claims with human drivers’ is quoted as Swiss Re published it, on the Overview, and marked as reported. This app does not measure it.' })),
      h('h2', { text: 'How they join' }),
      p('All three meet on the county’s five-digit FIPS code. Waymo names its counties; NHTSA gives a city and state, matched to a county through the Census places list; FARS carries the county code. A county page shows what each source holds for that county: Waymo’s figures only where it runs rider-only service.'),
      h('h2', { text: 'Caveats' }),
      h('ul', {},
        h('li', { text: 'The periods differ: Waymo’s figures cover all its rider-only miles, the NHTSA reports start in April 2025, and FARS ends in 2024. No chart adds one to another.' }),
        h('li', { text: 'Waymo’s benchmark is its own: human crash rates on the same kinds of road, built by Waymo and its researchers. The app shows it as published.' }),
        h('li', { text: 'A crash report is not a finding of fault. Companies report every crash their vehicle was in, whoever caused it.' }),
        h('li', { text: 'Only Waymo publishes its miles, so only Waymo’s crashes can be shown as a rate. Other companies’ reports are counts.' }),
        h('li', { text: 'A county with few miles and no crash of a kind shows 100% fewer. The confidence interval says how sure that is.' })),
      h('h2', { text: 'Rebuild it' }),
      p('The package’s pipeline folder fetches and shapes every source; its Malloy model defines every number on the page.'),
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS || {}).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))))
}
function footer() {
  return h('div', {}, h('h2', { text: 'How safe are robotaxis' }), h('p', { text: 'Sources: Waymo Safety Impact data hub; NHTSA Standing General Order crash reports; NHTSA Fatality Analysis Reporting System. Swiss Re’s figures are its own, quoted as published. An independent app, not produced by Waymo, NHTSA or Swiss Re.' }))
}

boot()
