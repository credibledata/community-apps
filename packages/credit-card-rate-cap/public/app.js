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
  const views = { overview, explore, state, records, compare, about, [S.ENTITY.view]: entity }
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
    const [releases, tiers, issuers, states, range, last] = await Promise.all([
      query('run: plans -> { group_by: release; order_by: release }'),
      query('run: plans -> { group_by: tier_label; order_by: tier_label }'),
      query('run: plans -> { where: issuer is not null; group_by: issuer; order_by: issuer }'),
      query('run: complaints -> { where: state is not null; group_by: state; order_by: state }'),
      query('run: rates -> rate_range'),
      query('run: complaints -> { aggregate: last_received is max(date_received) }'),
    ])
    const values = (rows, f) => rows.map((r) => r[f]).filter((v) => v !== null && v !== undefined)
    known.release = values(releases, 'release')
    known.tier = values(tiers, 'tier_label')
    known.entity = values(issuers, 'issuer')
    known.state = values(states, 'state')
    known.rateMonth = monthName(range[0].latest_month)
    known.complaintsDay = String(last[0].last_received).slice(0, 10)
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Survey ${known.release.at(-1)} · Fed rate to ${known.rateMonth}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
}

// ---- Views ----
// Colours: --c1 (the accent) is a plan's or the Fed's rate; --c-bar a plain count; --c2 plans without rewards.

/** A view's head: crumbs, a kicker naming the view (shown by the light headers' looks), its title and lede. */
function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || ''
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const monthName = (d) => `${MONTHS[Number(String(d).slice(5, 7)) - 1]} ${String(d).slice(0, 4)}`
/** An APR, which the model holds in percent: 18.9 is 18.9%. */
const apr = (v, d = 1) => (Number.isFinite(v) ? `${v.toFixed(d)}%` : 'n/a')
const money = (v) => (Number.isFinite(v) ? `$${Math.round(v).toLocaleString('en-US')}` : 'n/a')
const CAP = [{ value: 10, label: '10% cap' }]
const CAP_Y = [{ y: 10, label: '10% cap' }]
const FEE_ORDER = ['No fee', 'Under $100', '$100 to $299', '$300 or more']
const NAME = Object.fromEntries(Object.entries(C.ABBR).map(([name, ab]) => [ab, name]))
const stateName = (ab) => NAME[ab] || ab
const small = () => innerWidth < 640

/** The headline numbers: [label, value, sub] for each. */
const kpis = (items) => h('div', { class: 'kpis' }, ...items.map(([label, value, sub]) =>
  h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), sub ? h('div', { class: 'kpi__sub', text: sub }) : null)))

/** A plain table: cols [{ label, get, num }]. */
function table(body, cols, rows) {
  const wrap = body.appendChild(h('div', { class: 'table-wrap' }))
  wrap.append(h('table', { class: 'plain' },
    h('thead', {}, h('tr', {}, ...cols.map((c) => h('th', { class: c.num ? 'num' : '', text: c.label })))),
    h('tbody', {}, ...rows.map((r) => h('tr', {}, ...cols.map((c) => h('td', { class: c.num ? 'num' : '', text: c.get(r) })))))))
}

const lowestRateCard = (title, sub, cls) => tile({
  title, sub, cls,
  queries: () => ['run: rates -> by_year'],
  explain: ['The Federal Reserve’s average interest rate on credit card accounts at commercial banks, for each year since 1994. The latest year counts only its months so far. The flat line marks the proposed cap.'],
  draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.yr).slice(0, 4)), [{ name: 'Average card rate', values: rows.map((r) => r.card_rate), color: '--c1' }], { refs: CAP_Y, format: (v) => apr(v), height: small() ? 130 : 190, label: 'Average card rate by year, with the 10% cap' }),
  read: ([rows]) => { const lo = rows.reduce((a, r) => (r.card_rate < a.card_rate ? r : a)); const end = rows.at(-1); return ['The line is the average rate on card accounts each year. The flat line is the proposed cap. Its lowest year, ', String(lo.yr).slice(0, 4), ', averaged ', { b: apr(lo.card_rate) }, '. So far in ', String(end.yr).slice(0, 4), ' it is ', { b: apr(end.card_rate) }, '.'] },
  say: ([year, value]) => `In ${year}, card accounts at banks were charged ${value.replace(/^.*: /, '')} a year on average.`,
  terms: ['Card rate', '10% cap', 'APR'],
  matters: 'The cap would be measured against rates like these: no year since 1994 has averaged near it.',
  method: 'An average over all card accounts at commercial banks, including those that pay in full and owe no interest. Rates on accounts that are charged interest run higher.',
  source: 'Federal Reserve Board, G.19 Consumer Credit',
})

function overview() {
  const qK = `run: ${S.HEADLINE} -> kpis`
  const qR = 'run: plans -> by_release'
  const headline = h('h1', { class: 'headline', 'data-query': qK })
  const dek = h('p', { class: 'dek', 'data-query': qK })
  const changed = h('p', { class: 'changed', 'data-query': qR })
  query(qK).then(([k]) => {
    headline.replaceChildren(...prose([{ b: C.fmt(k.plans_above_cap) }, ' of ', { b: C.fmt(k.plans_with_apr) }, ' credit card plans charge more than 10%, even at their lowest rate.']))
    dek.replaceChildren(...prose(['That is the CFPB’s latest survey of card plans, ', S.LATEST, ': ', { b: C.fmt(k.plan_count) }, ' plans from ', { b: C.fmt(k.institution_count) }, ' banks and credit unions. Their average lowest APR is ', { b: apr(k.avg_apr_min) }, '. Senator Sanders and President Trump back a cap on card interest at 10% a year.']))
  })
  query(qR).then((rows) => {
    const a = rows[0], b = rows.at(-1)
    changed.replaceChildren(...prose([`In ${a.release}, the first release here, it was `, { b: C.fmt(a.plans_above_cap) }, ' of ', { b: C.fmt(a.plans_with_apr) }, ': ', { b: C.pct(a.share_above_cap, 0) }, ', against ', { b: C.pct(b.share_above_cap, 0) }, ' now.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Find your card’s issuer' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a bank, such as Chase', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))

  const qa = (question, q, build) => {
    const p = h('p', { 'data-query': q })
    query(q).then((rows) => p.replaceChildren(...prose(build(rows))))
    return h('div', { class: 'qa' }, h('h3', { text: question }), p)
  }
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, changed,
      lowestRateCard('The average card rate since 1994, against the 10% cap', 'Federal Reserve average rate on card accounts, by year.', 'lead'),
      find),
    tile({
      title: 'The latest survey in four numbers', cls: 'numbers',
      queries: () => [qK],
      explain: ['Card plans in the CFPB survey’s latest release, how many have a lowest APR above 10%, and the average rates.'],
      draw: ([[k]], body) => body.append(kpis([
        ['Plans above 10%', C.fmt(k.plans_above_cap), `of ${C.fmt(k.plans_with_apr)} that report a rate`],
        ['Share above 10%', C.pct(k.share_above_cap, 0), 'at the plan’s lowest rate'],
        ['Average lowest APR', apr(k.avg_apr_min), 'what the best-placed borrower pays'],
        ['Great-score APR', apr(k.avg_apr_great), 'offered to scores of 720 or more'],
      ])),
      terms: ['Card plan', 'Lowest APR', '10% cap'],
      method: 'The survey lists plans, not balances: a plan held by millions counts once, like a plan held by a few hundred. Plans that report no rate are left out of the share.',
    }),
    h('section', { class: 'section answers' }, h('div', { class: 'section__head' }, h('h2', { text: 'The questions, answered' }), h('p', { text: 'Each answer comes from the data in this app.' })),
      qa('How many plans charge more than 10%?', qK, ([k]) => [{ b: C.fmt(k.plans_above_cap) }, ' of the ', { b: C.fmt(k.plans_with_apr) }, ' plans that report a rate, ', { b: C.pct(k.share_above_cap, 0) }, '. A 10% cap would cut the rate on every one of them, for every borrower.']),
      qa('How far above 10% is the average card rate?', 'run: rates -> rate_range', ([r]) => ['Since 1994 the Fed’s monthly average has never been lower than ', { b: apr(r.lowest_rate, 2) }, ', and has been as high as ', { b: apr(r.highest_rate, 2) }, '.']),
      qa('Who would a cap reach most?', 'run: plans -> by_rewards', (rows) => { const y = rows.find((r) => r.has_rewards), n = rows.find((r) => !r.has_rewards); return ['Rewards cards. They charge borrowers with great scores ', { b: apr(y.avg_apr_great) }, ' on average, against ', { b: apr(n.avg_apr_great) }, ' on cards without rewards. Free-market groups such as the Cato Institute say a cap would end rewards.'] }),
      qa('What do borrowers complain about?', 'run: complaints -> by_issue', (rows) => [rows[0].issue, ' is the most common complaint since 2023, ', { b: C.fmt(rows[0].complaint_count) }, ' of them. ', 'Fees or interest: ', { b: C.fmt(rows.find((r) => r.issue === 'Fees or interest')?.complaint_count) }, '.']),
      qa('How much card debt is there?', 'run: rates -> by_year', (rows) => ['Americans owed ', { b: `$${C.fmt(Math.round(rows.at(-1).revolving_credit_bn))}` }, ' billion in revolving credit, mostly cards, on average in ', String(rows.at(-1).yr).slice(0, 4), ', against ', { b: `$${C.fmt(Math.round(rows[0].revolving_credit_bn))}` }, ' billion in ', String(rows[0].yr).slice(0, 4), '.'])),
    h('div', { class: 'grid-2' },
      tile({
        title: 'Plans above 10%, by who they are for',
        queries: () => ['run: plans -> by_tier'],
        explain: ['Plans in the latest release by the credit scores they are offered to, and the share whose lowest APR is above 10%.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.tier_label, value: r.share_above_cap })), { horizontal: true, direct: true, format: (v) => C.pct(v, 0), label: 'Share of plans above 10%' }),
        read: ([rows]) => { const r = rows.find((x) => /Poor/.test(x.tier_label)) || rows[0]; return ['Of plans for ', r.tier_label.toLowerCase(), ', ', { b: C.fmt(r.plans_above_cap) }, ' of the ', { b: C.fmt(r.plans_with_apr) }, ' that report a rate start above 10%.'] },
        say: ([tier], d) => `${tier}: ${C.outOf(d.value)} plans start above 10%.`,
        terms: ['Score tier', 'Lowest APR'],
        method: 'Most plans are offered to several tiers at once; the survey does not say how many borrowers fall in each.',
      }),
      tile({
        title: 'Rewards cards charge more at every score',
        queries: () => ['run: plans -> by_rewards'],
        explain: ['The average APR offered to each score tier in the latest release, for plans with and without rewards. The number at the right is the gap in points of APR.'],
        draw: ([rows], body) => { const y = rows.find((r) => r.has_rewards), n = rows.find((r) => !r.has_rewards); C.dumbbell(chartBox(body), [['Great score', 'avg_apr_great'], ['Good score', 'avg_apr_good'], ['Poor score', 'avg_apr_poor']].map(([label, f]) => ({ label, a: y[f], b: n[f] })), { aName: 'Rewards', bName: 'No rewards', aColor: '--c1', bColor: '--c2', format: (v) => apr(v), diff: (r) => `+${(r.a - r.b).toFixed(1)} points`, label: 'APR with and without rewards' }) },
        read: ([rows]) => { const y = rows.find((r) => r.has_rewards), n = rows.find((r) => !r.has_rewards); return ['Each line joins the two averages. For great scores, rewards cards charge ', { b: apr(y.avg_apr_great) }, ' and cards without rewards ', { b: apr(n.avg_apr_great) }, '.'] },
        say: ([label, value]) => `${label}: ${value}.`,
        terms: ['APR', 'Score tier'],
        matters: 'Rewards are paid for partly by interest: the gap is what a cap would squeeze first.',
        method: 'An average across plans, not borrowers. Tiers are averaged over the plans that report them, so tiers compare different sets of plans.',
      })),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Explore every plan →' })))
}

function explore() {
  return h('div', { class: 'view wrap' },
    ...viewHead('Explore the plans', 'Pick a survey, a score tier or rewards cards above; click a bar to filter everything. The address keeps the view.'),
    section('How many start above 10%', 'Every plan’s lowest rate, against the cap.',
      tile({
        title: 'Plans above and below the cap',
        queries: () => [S.tileQuery('totals', scope, known)],
        explain: ['Plans under these filters that report a lowest APR. Each one is counted as above the proposed cap or not.'],
        draw: ([[k]], body) => C.waffle(chartBox(body), [
          { name: 'Above 10%', color: '--c1', share: k.share_above_cap, value: k.plans_above_cap },
          { name: '10% or less', color: '--c-bar', share: 1 - k.share_above_cap, value: k.plans_with_apr - k.plans_above_cap }], { unit: 'plans' }),
        read: ([[k]]) => ['Each square is one in a hundred plans. ', { b: C.fmt(k.plans_above_cap) }, ' of ', { b: C.fmt(k.plans_with_apr) }, ' plans here start above 10%.'],
        terms: ['Card plan', 'Lowest APR'],
        empty: 'No plans match these filters.',
      }),
      tile({
        title: 'Where the lowest rates fall',
        queries: () => [S.tileQuery('spread', scope, known)],
        explain: ['Plans counted by their lowest APR, in bands two points wide. The band marked 18 holds rates from 18 up to 20.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: `${r.apr_band}%`, value: r.plan_count })), { color: '--c1', height: 220, label: 'Plans by lowest APR' }),
        read: ([rows]) => { const top = rows.reduce((a, r) => (r.plan_count > a.plan_count ? r : a)); const below = rows.filter((r) => r.apr_band < 10).reduce((a, r) => a + r.plan_count, 0); return ['Each bar counts plans whose lowest rate is in that band. The tallest, ', `${top.apr_band}% to ${top.apr_band + 2}%`, ', holds ', { b: C.fmt(top.plan_count) }, '. The bands under 10% hold ', { b: C.fmt(below) }, ' in all.'] },
        say: ([band, value]) => `${value.replace(/^.*: /, '')} plans have a lowest APR from ${band}.`,
        terms: ['Lowest APR', '10% cap'],
        empty: 'No plan here reports a rate.',
      })),
    section('Who they are for', 'Score tiers and rewards.',
      tile({
        title: 'Share above 10%, by score tier', sub: 'Click a tier to filter.',
        queries: () => [S.tileQuery('tiers', scope, known)],
        explain: ['Plans by the credit scores they are offered to, and the share whose lowest APR is above 10%.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.tier_label, value: r.share_above_cap })), { horizontal: true, direct: true, format: (v) => C.pct(v, 0), selected: scope.tier, onPick: (t) => toggleScope('tier', t), label: 'Share above 10% by tier' }),
        read: ([rows]) => { const r = rows[Math.floor(rows.length / 2)]; return ['A longer bar means more of the tier’s plans start above 10%. For ', r.tier_label.toLowerCase(), ', ', { b: C.fmt(r.plans_above_cap) }, ' of ', { b: C.fmt(r.plans_with_apr) }, '.'] },
        say: ([tier], d) => `${tier}: ${C.outOf(d.value)} plans start above 10%.`,
        terms: ['Score tier'],
        empty: 'No plans match these filters.',
      }),
      tile({
        title: 'Rewards and the rate', sub: 'Click Rewards to keep only rewards cards.',
        queries: () => [S.tileQuery('rewards', scope, known)],
        explain: ['The average APR offered to borrowers with great scores, for plans with and without rewards.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.rewards_label, value: r.avg_apr_great })), { horizontal: true, direct: true, refs: CAP, format: (v) => apr(v), selected: scope.rewards ? 'Rewards' : null, onPick: (l) => setScope({ rewards: l === 'Rewards' ? !scope.rewards : false }), label: 'Great-score APR by rewards' }),
        read: ([rows]) => { const r = rows[0]; return ['Each bar is the average rate offered to a great score. ', r.rewards_label, ' plans: ', { b: apr(r.avg_apr_great) }, '.'] },
        say: ([label, value]) => `${label}: ${value.replace(/^.*: /, '')} for a great score.`,
        terms: ['Score tier', 'APR'],
        empty: 'No plans match these filters.',
      })),
    section('Fees and reach', 'Annual fees, and where a plan is sold.',
      tile({
        title: 'Lowest rate by annual fee',
        queries: () => [S.tileQuery('fees', scope, known)],
        explain: ['Plans grouped by their annual fee, with the average of their lowest rates.'],
        draw: ([rows], body) => C.bars(chartBox(body), [...rows].sort((a, b) => FEE_ORDER.indexOf(a.fee_band) - FEE_ORDER.indexOf(b.fee_band)).map((r) => ({ label: r.fee_band, value: r.avg_apr_min })), { horizontal: true, direct: true, refs: CAP, format: (v) => apr(v), label: 'Average lowest APR by fee' }),
        read: ([rows]) => { const r = rows.find((x) => x.fee_band === 'No fee') || rows[0]; return ['Each bar is the average lowest rate. ', r.fee_band, ' plans: ', { b: apr(r.avg_apr_min) }, ', across ', { b: C.fmt(r.plan_count) }, ' plans.'] },
        say: ([band, value]) => `${band}: an average lowest APR of ${value.replace(/^.*: /, '')}.`,
        terms: ['Lowest APR'],
        empty: 'No plans match these filters.',
      }),
      tile({
        title: 'Plans sold in one state charge less',
        queries: () => [S.tileQuery('reach', scope, known)],
        explain: ['Plans grouped by where they are sold, with the average of their lowest rates.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.availability, value: r.avg_apr_min })), { horizontal: true, direct: true, refs: CAP, format: (v) => apr(v), label: 'Average lowest APR by reach' }),
        read: ([rows]) => { const r = rows[0]; return [r.availability, ' plans, the most common, start at ', { b: apr(r.avg_apr_min) }, ' on average.'] },
        finding: ([rows]) => { const lo = rows.reduce((a, r) => (r.avg_apr_min < a.avg_apr_min ? r : a)); return [{ b: lo.availability }, ' plans start lowest, mostly from credit unions and small banks.'] },
        say: ([label, value]) => `${label} plans: an average lowest APR of ${value.replace(/^.*: /, '')}.`,
        terms: ['Lowest APR'],
        method: 'Small, local lenders report most single-state plans; the survey does not say how many people hold them.',
        empty: 'No plans match these filters.',
      })),
    section('Over time and by issuer', 'Six survey releases, and the issuers behind the plans.',
      tile({
        title: 'Share above 10%, release by release', sub: 'Click a release to filter.',
        queries: () => [S.tileQuery('releases', scope, known)],
        explain: ['Each survey release, the share of plans whose lowest APR is above 10%.'],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => r.release), [{ name: 'Share above 10%', values: rows.map((r) => r.share_above_cap), color: '--c1' }], { format: (v) => C.pct(v, 0), onPick: (rel) => setScope({ release: rel }), height: 220, label: 'Share above 10% by release' }),
        read: ([rows]) => { const r = rows.at(-1); return ['A higher line means more plans start above 10%. In ', r.release, ', ', { b: C.pct(r.share_above_cap, 0) }, '.'] },
        say: ([rel, value]) => `${rel}: ${value.replace(/^.*: /, '')} of plans started above 10%.`,
        terms: ['Release'],
        method: 'Issuers come and go between releases, so a change can be a different set of plans, not new rates.',
        empty: 'No plans match these filters.',
      }),
      tile({
        title: 'Issuers with the most plans', sub: 'Open an issuer’s page, or add it to compare.',
        queries: () => [S.tileQuery('issuers', scope, known, 'order_by: plan_count desc; limit: 25')],
        explain: ['Issuers by the number of plans they reported under these filters, with each one’s share above 10%.'],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.issuer, name: r.issuer, value: r.plan_count })), { valueLabel: 'Plans', onOpen: openEntity, inCompare, onCompare: toggleCompare }),
        finding: ([rows]) => [{ b: rows[0].issuer }, ` reported the most plans, ${C.fmt(rows[0].plan_count)}, and ${C.pct(rows[0].share_above_cap, 0)} of those with a rate start above 10%.`],
        terms: ['Card plan'],
        empty: 'No plans match these filters.',
      })))
}

const issuerQ = (src, view, id, extra = '') => `run: ${src} -> ${view} + { where: issuer = ${S.lit(id)}${extra ? `; ${extra}` : ''} }`

function entity() {
  const id = route.id
  return h('div', { class: 'view wrap' },
    ...viewHead(id, 'Its card plans in the CFPB survey, and the complaints its cardholders sent the CFPB since 2023.', [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${id}`]),
    h('p', {}, h('button', { class: 'btn', type: 'button', text: inCompare(id) ? 'Open compare' : 'Add to compare', onclick: () => goCompare(inCompare(id) ? picked : [...picked, id]) })),
    h('div', { class: 'grid-2' },
      tile({
        title: 'Its plans in numbers', cls: 'span-2',
        queries: () => [S.entityQuery('totals', id, scope, known)],
        explain: ['This issuer’s plans under the filters above: how many, how many start above 10%, the average lowest APR and the average annual fee.'],
        draw: ([[k]], body) => body.append(kpis([
          ['Plans', C.fmt(k.plan_count), null],
          ['Above 10%', C.fmt(k.plans_above_cap), `of ${C.fmt(k.plans_with_apr)} with a rate`],
          ['Average lowest APR', apr(k.avg_apr_min), null],
          ['Average annual fee', money(k.avg_annual_fee), 'no fee counts as $0'],
        ])),
        terms: ['Card plan', 'Lowest APR'],
        empty: 'This issuer reported no plans under these filters. Try another survey release above.',
      }),
      tile({
        title: 'Its rates by credit score',
        queries: () => [S.entityQuery('totals', id, scope, known)],
        explain: ['The average APR this issuer’s plans offer each score tier.'],
        draw: ([[k]], body) => C.bars(chartBox(body), [['Great score', k.avg_apr_great], ['Good score', k.avg_apr_good], ['Poor score', k.avg_apr_poor]].filter(([, v]) => Number.isFinite(v)).map(([label, value]) => ({ label, value })), { horizontal: true, direct: true, refs: CAP, format: (v) => apr(v), label: 'APR by score tier' }),
        read: ([[k]]) => Number.isFinite(k.avg_apr_great) ? ['A borrower with a great score is offered ', { b: apr(k.avg_apr_great) }, ' on average.'] : ['This issuer reports no rate for great scores; the bars show the tiers it does report.'],
        say: ([label, value]) => `${label}: ${value.replace(/^.*: /, '')}.`,
        terms: ['Score tier', 'APR'],
        empty: 'This issuer reports no rates by score under these filters.',
      }),
      tile({
        title: 'Its lowest rate over time',
        queries: () => [issuerQ('plans', 'by_release', id)],
        explain: ['This issuer’s average lowest APR in each survey release.'],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => r.release), [{ name: id, values: rows.map((r) => r.avg_apr_min), color: '--c1' }], { refs: CAP_Y, format: (v) => apr(v), height: 220, label: 'Average lowest APR by release' }),
        read: ([rows]) => ['In ', rows.at(-1).release, ', its plans started at ', { b: apr(rows.at(-1).avg_apr_min) }, ' on average.'],
        say: ([rel, value]) => `${rel}: ${id}'s plans started at ${value.replace(/^.*: /, '')} on average.`,
        terms: ['Lowest APR', 'Release'],
        empty: 'This issuer reported no rates.',
      }),
      tile({
        title: 'Its plans', cls: 'span-2',
        queries: () => [S.entityQuery('records', id, scope, known)],
        explain: ['This issuer’s plans under the filters above, highest lowest APR first, up to 50.'],
        draw: ([rows], body) => table(body, [
          { label: 'Plan', get: (r) => r.product },
          { label: 'Survey', get: (r) => r.release },
          { label: 'Lowest APR', get: (r) => apr(r.apr_min), num: true },
          { label: 'Highest APR', get: (r) => apr(r.apr_max), num: true },
          { label: 'Annual fee', get: (r) => money(r.annual_fee ?? 0), num: true },
          { label: 'Rewards', get: (r) => (r.has_rewards ? 'Yes' : 'No') },
        ], rows),
        terms: ['Card plan', 'Lowest APR'],
        empty: 'This issuer reported no plans under these filters.',
      }),
      tile({
        title: 'Complaints about its cards, by year',
        queries: () => [issuerQ('complaints', 'by_year', id)],
        explain: ['Credit card complaints the CFPB received about this issuer each year.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: String(r.year_received).slice(0, 4), value: r.complaint_count })), { color: '--c-bar', height: 200, label: 'Complaints by year' }),
        read: ([rows]) => { const r = rows.at(-2) || rows.at(-1); return ['Each bar is a year’s complaints. In ', String(r.year_received).slice(0, 4), ', ', { b: C.fmt(r.complaint_count) }, '.'] },
        say: ([year, value]) => `${year}: ${value.replace(/^.*: /, '')} complaints about ${id}.`,
        terms: ['Complaint'],
        method: 'Big issuers have more cardholders, so more complaints: this is a count, not a rate.',
        empty: `No company in the complaints database is matched to ${id}. Smaller issuers, and those the CFPB names differently, have none here.`,
      }),
      tile({
        title: 'What they complain about',
        queries: () => [issuerQ('complaints', 'by_issue', id)],
        explain: ['This issuer’s complaints since 2023 by the issue the consumer chose, top 15.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 8).map((r) => ({ label: r.issue, value: r.complaint_count })), { horizontal: true, direct: true, color: '--c-bar', label: 'Complaints by issue' }),
        read: ([rows]) => ['Each bar counts complaints. The most common is ', rows[0].issue.toLowerCase(), ', with ', { b: C.fmt(rows[0].complaint_count) }, ' since 2023.'],
        say: ([issue, value]) => `${issue}: ${value.replace(/^.*: /, '')} complaints.`,
        terms: ['Complaint'],
        empty: `No complaints since 2023 are matched to ${id}.`,
      })))
}

function stateView() {
  const st = scope.state
  const pick = h('label', { class: 'find' }, 'Pick a state ',
    h('select', { 'aria-label': 'State', onchange: (e) => setScope({ state: e.target.value || null }) },
      h('option', { value: '', text: 'All states' }),
      ...known.state.map((v) => h('option', { value: v, text: stateName(v), selected: v === st }))))
  const where = st ? ` + { where: state = ${S.lit(st)} }` : ''
  const title = st ? stateName(st) : 'Complaints by state'
  return h('div', { class: 'view wrap' },
    ...viewHead(title, 'Credit card complaints sent to the CFPB since 2023, by the consumer’s state. The survey lists plans, not where their holders live, so this page is complaints only.'),
    h('div', { 'data-redraw': 'state-pick' }, pick),
    h('div', { class: 'grid-2' },
      tile({
        title: 'Complaints since 2023, by state', sub: 'Click a state to open it.', cls: 'span-2',
        queries: () => ['run: complaints -> by_state'],
        explain: ['Credit card complaints since 2023 by the state the consumer gave.'],
        draw: ([rows], body) => C.tileMap(chartBox(body), rows.filter((r) => NAME[r.state]).map((r) => ({ id: NAME[r.state], value: r.complaint_count })), { selected: st ? stateName(st) : null, onPick: (name) => setScope({ state: C.ABBR[name] === st ? null : C.ABBR[name] }), legendTitle: 'Complaints', format: C.fmt, label: 'Complaints by state' }),
        say: (_, d) => `${d.id} sent ${C.fmt(d.value)} card complaints to the CFPB since 2023.`,
        read: ([rows]) => ['A darker square means more complaints. ', stateName(rows[0].state), ' sent the most, ', { b: C.fmt(rows[0].complaint_count) }, '.'],
        terms: ['Complaint'],
        method: 'Bigger states have more cardholders: this is a count, not a rate.',
      }),
      tile({
        title: st ? `Which issuers ${stateName(st)} complains about` : 'Which issuers draw the most complaints',
        queries: () => [`run: complaints -> by_issuer${where}`],
        explain: ['Complaints since 2023 to card issuers, not the credit bureaus, by issuer, top 25.'],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.issuer, name: r.issuer, value: r.complaint_count })), { valueLabel: 'Complaints', onOpen: (i) => known.entity.includes(i) && openEntity(i) }),
        finding: ([rows]) => [{ b: rows[0].issuer }, ` drew the most, ${C.fmt(rows[0].complaint_count)}.`],
        terms: ['Complaint'],
        empty: 'No complaints to issuers from here since 2023.',
      }),
      tile({
        title: 'What they complain about',
        queries: () => [`run: complaints -> by_issue${where}`],
        explain: ['Complaints since 2023, counted by the issue the consumer chose. The 15 most common are kept.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 8).map((r) => ({ label: r.issue, value: r.complaint_count })), { horizontal: true, direct: true, color: '--c-bar', label: 'Complaints by issue' }),
        read: ([rows]) => ['Each bar counts complaints. The most common is ', rows[0].issue.toLowerCase(), ', with ', { b: C.fmt(rows[0].complaint_count) }, '.'],
        say: ([issue, value]) => `${issue}: ${value.replace(/^.*: /, '')} complaints.`,
        terms: ['Complaint'],
        empty: 'No complaints from here since 2023.',
      })))
}
const state = stateView

function records() {
  return h('div', { class: 'view wrap' }, ...viewHead('The plans', 'Plans under the filters above, highest lowest APR first, up to 50. Open an issuer for all of its plans.'),
    tile({
      title: 'Plans with the highest lowest rate',
      queries: () => [S.tileQuery('records', scope, known)],
      explain: ['Plans under the filters, highest lowest APR first, up to 50.'],
      draw: ([rows], body) => table(body, [
        { label: 'Issuer', get: (r) => r.issuer },
        { label: 'Plan', get: (r) => r.product },
        { label: 'Survey', get: (r) => r.release },
        { label: 'Lowest APR', get: (r) => apr(r.apr_min), num: true },
        { label: 'Highest APR', get: (r) => apr(r.apr_max), num: true },
        { label: 'Annual fee', get: (r) => money(r.annual_fee ?? 0), num: true },
      ], rows),
      terms: ['Card plan', 'Lowest APR'],
      empty: 'No plans match these filters.',
    }))
}

function compare() {
  const ids = route.compare
  const chips = h('div', { class: 'chips' },
    ...ids.map((id) => h('span', { class: 'chip' }, id,
      h('button', { type: 'button', 'aria-label': `Remove ${id}`, text: '×', onclick: () => {
        focusNext = '.chip button'
        goCompare(ids.filter((x) => x !== id), { toTop: false })
      } }))))
  const suggest = h('p', {}, 'Try ', ...['Capital One', 'Chase', 'Citi', 'American Express'].filter((x) => known.entity.includes(x) && !ids.includes(x)).flatMap((x, i) => [i ? ', ' : '', h('a', { href: linkTo('compare', null, [...ids, x].slice(-S.COMPARE_MAX)), text: x })]), '.')
  const cards = ids.length ? [
    tile({
      title: 'Lowest rate and fee, side by side', cls: 'span-2',
      queries: () => [S.compareQuery('issuer_profile', ids, scope, known)],
      explain: ['Each issuer’s plans under the filters: count, share above 10%, average APRs and annual fee.'],
      draw: ([rows], body) => table(body, [
        { label: 'Issuer', get: (r) => r.issuer },
        { label: 'Plans', get: (r) => C.fmt(r.plan_count), num: true },
        { label: 'Above 10%', get: (r) => C.pct(r.share_above_cap, 0), num: true },
        { label: 'Lowest APR', get: (r) => apr(r.avg_apr_min), num: true },
        { label: 'Great score', get: (r) => apr(r.avg_apr_great), num: true },
        { label: 'Poor score', get: (r) => apr(r.avg_apr_poor), num: true },
        { label: 'Annual fee', get: (r) => money(r.avg_annual_fee), num: true },
      ], rows),
      terms: ['Lowest APR', 'Score tier'],
      empty: 'None of these issuers reported plans under these filters.',
    }),
    tile({
      title: 'Average lowest APR',
      queries: () => [S.compareQuery('issuer_profile', ids, scope, known)],
      explain: ['Each issuer’s average lowest APR under the filters.'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.issuer, value: r.avg_apr_min })), { horizontal: true, direct: true, refs: CAP, format: (v) => apr(v), label: 'Average lowest APR' }),
      read: ([rows]) => ['Each bar is an issuer’s average lowest rate. ', rows[0].issuer, ': ', { b: apr(rows[0].avg_apr_min) }, '.'],
      say: ([label, value]) => `${label}: ${value.replace(/^.*: /, '')}.`,
      terms: ['Lowest APR', '10% cap'],
    }),
    tile({
      title: 'Complaints since 2023',
      queries: () => [`run: complaints -> by_issuer + { where: (issuer = ${ids.map(S.lit).join(' | ')}) }`],
      explain: ['Credit card complaints the CFPB received about each issuer since 2023.'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.issuer, value: r.complaint_count })), { horizontal: true, direct: true, color: '--c-bar', label: 'Complaints since 2023' }),
      read: ([rows]) => ['Each bar counts complaints. ', rows[0].issuer, ': ', { b: C.fmt(rows[0].complaint_count) }, '.'],
      say: ([label, value]) => `${label}: ${value.replace(/^.*: /, '')} complaints.`,
      terms: ['Complaint'],
      method: 'A count, not a rate: issuers with more cardholders draw more. Issuers the complaints name differently are missing.',
      empty: 'None of these issuers is matched in the complaints database.',
    })] : []
  return h('div', { class: 'view wrap' },
    ...viewHead('Compare issuers', `Up to ${S.COMPARE_MAX} issuers side by side. Add one with the + on a ranked list, or from its page.`),
    h('div', { 'data-redraw': 'picks' }, ids.length ? chips : h('p', { class: 'lede', text: 'Nothing picked yet.' }), suggest),
    h('div', { class: 'grid-2' }, ...cards))
}

function about() {
  const src = (name, href, what, terms) => [h('h3', {}, h('a', { href, target: '_blank', rel: 'noopener', text: name })), h('p', { text: what }), h('p', { class: 'muted', text: terms })]
  return h('div', { class: 'view wrap' }, ...viewHead('About the data', 'Where the numbers come from, how they fit together, and what they cannot tell you.'),
    h('section', { class: 'prose' },
      h('h2', { text: 'Sources' }),
      ...src('CFPB, Terms of Credit Card Plans survey', 'https://www.consumerfinance.gov/data-research/credit-card-data/terms-credit-card-plans-survey/', 'Twice a year the CFPB asks the 25 largest card issuers and a sample of smaller banks and credit unions for the terms of each card plan they offer: APRs by credit score, fees, rewards. Six releases, 2023 H1 to 2025 H2.', 'Terms: "Our data is public, and anyone can use it."'),
      ...src('Federal Reserve, G.19 Consumer Credit', 'https://www.federalreserve.gov/releases/g19/current/default.htm', 'The average interest rate on credit card accounts at commercial banks, and revolving consumer credit outstanding, monthly since 1994.', 'Public domain; cite the Board as the source.'),
      ...src('CFPB, Consumer Complaint Database', 'https://www.consumerfinance.gov/data-research/consumer-complaints/', 'Every complaint about a credit card sent to the CFPB, December 2011 on, with the company, issue and the consumer’s state.', 'Terms: "All complaint data we publish is freely available for anyone to use." Complaints are not a statistical sample.'),
      h('h2', { text: 'How it fits together' }),
      h('p', { text: 'The survey names institutions in full; the complaints name companies, often a holding company. We matched the largest issuers by hand to one short name, such as Chase for JPMorgan Chase Bank and JPMorgan Chase & Co. Smaller issuers keep their own names and may have no complaints here. Credit One Bank is not matched: the complaints database lists no Credit One Bank, and we could not confirm from a public source which company it files under.' }),
      h('h2', { text: 'What it cannot tell you' }),
      h('ul', {},
        h('li', { text: 'The survey lists plans, not balances: it does not say how many people hold a plan or what they owe, so a share of plans is not a share of borrowers.' }),
        h('li', { text: `The latest survey release is ${S.LATEST}; rates have moved since. The Fed's rate runs to ${known.rateMonth}, the complaints to ${known.complaintsDay}.` }),
        h('li', { text: 'A plan’s lowest APR is the rate for its best-placed borrower; most people on the plan pay more.' }),
        h('li', { text: 'A complaint is a consumer’s account, not a finding against the company.' })),
      h('h2', { text: 'The argument' }),
      h('p', { text: 'Senator Bernie Sanders and President Donald Trump both back a 10% cap on card interest. Free-market groups, among them the Cato Institute and commentators on Fox Business, say a cap would end rewards and cut credit for poorer borrowers. This app shows where rates sit today; it does not model what lenders would do under a cap.' }),
      h('p', {}, 'Further reading: ', h('a', { href: 'https://www.factcheck.org/', target: '_blank', rel: 'noopener', text: 'FactCheck.org' }), '.'),
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS || {}).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))))
}
function footer() {
  return h('div', {}, h('h2', { text: 'The 10% card rate cap' }), h('p', { text: 'Sources: CFPB Terms of Credit Card Plans survey; Federal Reserve G.19; CFPB Consumer Complaint Database. An independent app, not produced by the CFPB or the Federal Reserve.' }))
}

boot()
