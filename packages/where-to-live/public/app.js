import * as S from './scope.js'
import * as C from './charts.js'
import { cards } from './card.js'
import { climateBand, fitBars } from './climate.js'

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
// Whole views of `match` asked for in the same moment with the same reader settings go as one request that nests
// them: scoring every county is the cost, and one nested query scores them once where three apart score them three
// times. Each card still shows and caches its own query; its rows are the same.
const batches = new Map()
function batched(view, givens, resolve, reject) {
  const key = JSON.stringify(givens)
  if (!batches.has(key)) {
    batches.set(key, new Map())
    queueMicrotask(() => {
      const asks = batches.get(key)
      batches.delete(key)
      const views = [...asks.keys()]
      const opts = givens ? { givens } : undefined
      queue.push(() => views.length === 1
        ? Publisher.query(S.MODEL, `run: match -> ${views[0]}`, opts).then(asks.get(views[0]).resolve, asks.get(views[0]).reject)
        : Publisher.query(S.MODEL, `run: match -> { nest: ${views.join(', ')} }`, opts).then(
          ([row]) => { for (const [v, a] of asks) a.resolve([row[v]].flat().filter(Boolean)) },
          (e) => { for (const a of asks.values()) a.reject(e) }))
      pump()
    })
  }
  batches.get(key).set(view, { resolve, reject })
}
export function query(q) {
  if (!cache.has(q)) {
    const p = new Promise((resolve, reject) => {
      // A match query carries the reader's settings on its last line (scope.js, withGivens): they go as Malloy givens.
      const { text, givens } = S.splitGivens(q)
      const whole = /^run: match -> (\w+)$/.exec(text)
      if (whole) return batched(whole[1], givens, resolve, reject)
      queue.push(() => Publisher.query(S.MODEL, text, givens ? { givens } : undefined).then(resolve, reject))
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

const SCOPED = new Set(['explore'])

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
    controls.push(h('label', {}, sentence ? spec.word ?? key : spec.title ?? key[0].toUpperCase() + key.slice(1), sel))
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

function wireSearch(input = $('#search'), list = $('#search-list'), onChoose = openEntity) {
  let hits = []
  let active = -1
  let none = false
  const close = () => {
    list.hidden = true
    input.setAttribute('aria-expanded', 'false')
    input.setAttribute('aria-activedescendant', '')
    active = -1
  }
  const stateOf = (hit) => (String(hit).startsWith('state:') ? String(hit).slice(6) : null)
  const show = () => {
    list.replaceChildren(...hits.map((id, i) =>
      h('li', { role: 'option', id: `${list.id}-${i}`, 'aria-selected': String(i === active), text: stateOf(id) ? `${stateOf(id)}: all its counties` : S.ENTITY.label(id), onmousedown: (e) => (e.preventDefault(), pick(id)) })),
      ...(none ? [h('li', { class: 'search-none', role: 'presentation', text: 'No county or state by that name. Try a county, like Boulder, or a state, like Colorado.' })] : []))
    list.hidden = !hits.length && !none
    input.setAttribute('aria-expanded', String(!list.hidden))
    input.setAttribute('aria-activedescendant', active >= 0 ? `${list.id}-${active}` : '')
  }
  const pick = (id) => {
    input.value = ''
    none = false
    close()
    if (stateOf(id)) return go({ view: 'explore', id: null, compare: [] }, { ...S.DEFAULT_SCOPE, state: stateOf(id) })
    onChoose(id)
  }
  input.addEventListener('input', () => {
    const t = input.value.trim().toLowerCase()
    // Names that start with what was typed come first: "Ida" should find Idaho before Florida.
    const label = (id) => S.ENTITY.label(id).toLowerCase()
    const starts = t ? known.entity.filter((id) => label(id).startsWith(t) || label(id).includes(` ${t}`)) : []
    // A state typed by its name ("California") lists that state first, then its counties: a label holds only "CA".
    const states = t.length > 1 ? (known.state || []).filter((n) => n.toLowerCase().startsWith(t)) : []
    const inState = states.length ? known.entity.filter((id) => states.includes(known.stateOf?.get(id)) && !starts.includes(id)) : []
    const counties = t ? [...starts, ...inState, ...known.entity.filter((id) => label(id).includes(t) && !starts.includes(id) && !inState.includes(id))] : []
    hits = [...states.map((n) => `state:${n}`), ...counties].slice(0, 8)
    none = Boolean(t) && !hits.length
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
const holdable = (t) => t.closest?.('#main .card') || t.closest?.('#main .controls') || null
addEventListener('pointerdown', (e) => (lastCard = holdable(e.target)), true)
addEventListener('keydown', (e) => (e.key === 'Enter' || e.key === ' ' || /^Arrow/.test(e.key)) && (lastCard = holdable(e.target)), true)
let keeping = null
/** Hold `anchor` at its place on screen as the cards around it draw again; the reader scrolling ends it. */
function keepInView(anchor, ms = 1600) {
  keeping?.()
  const want = anchor.getBoundingClientRect().top
  const stops = ['wheel', 'touchmove', 'keydown', 'pointerdown']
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
    const on = a.dataset.view === route.view
    if (on) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  }
  showPicked()
  // Where the reader's card is, measured before anything above it changes: the scope bar gains or loses a row of chips.
  const here = [...document.querySelectorAll('#main .card')]
  const anchor = !same ? null : (here.includes(lastCard) || lastCard?.matches?.('.controls')) && lastCard.isConnected && lastCard.getBoundingClientRect().bottom > 0 && lastCard.getBoundingClientRect().top < innerHeight ? lastCard : here.find((c) => c.getBoundingClientRect().bottom > 0)
  const want = anchor?.getBoundingClientRect().top
  renderScope()
  const views = { overview, explore, future, moves, records, compare, about, [S.ENTITY.view]: entity }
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
      keepInView(anchor, anchor.matches('.controls') ? 3000 : 1600)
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
  syncControls()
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

// ---- Words and numbers as a person says them ----

const R = Math.round
const ND = 'no data'
const deg = (v) => (v == null ? ND : `${R(v)}°F`)
const usd = (v) => (v == null ? ND : v >= 1e6 ? `$${(v / 1e6).toFixed(2).replace(/0$/, '').replace(/\.0$/, '')} million` : `$${C.fmt(R(v / 1000) * 1000)}`)
const usdShort = (v) => (v == null ? ND : v >= 1e6 ? `$${(v / 1e6).toFixed(1).replace(/\.0$/, '')}M` : v >= 1000 ? `$${R(v / 1000)}k` : `$${R(v)}`)
const dollars = (v) => (v == null ? ND : `$${C.fmt(R(v))}`)
const people = (v) => (v >= 1e6 ? `${(v / 1e6).toFixed(1).replace(/\.0$/, '')} million` : C.fmt(v >= 1e4 ? R(v / 100) * 100 : R(v)))
const of100 = (p) => C.outOf(p / 100)
/** "more than X counties", for a place among counties: at the very top it is nearly all of them. */
const thanCounties = (p) => (p >= 99.5 ? 'nearly every other county' : `${of100(p)} counties`)
const signed = (v, d = 1) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(d)}`
const lc = (s) => String(s || '').charAt(0).toLowerCase() + String(s || '').slice(1)
const uc = (s) => String(s || '').charAt(0).toUpperCase() + String(s || '').slice(1)
const name = (id) => S.ENTITY.label(id)
const short = (label) => String(label || '').replace(/ (County|Parish|Borough|Census Area|City and Borough|Municipality|Planning Region),/, ',')
const monthYear = (iso) => (iso ? new Date(iso).toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' }) : '')
const airportName = (s) => String(s || '').replace(/^[A-Z0-9]{3,4} /, '')
const placeWord = { big_city: 'a big city', suburb: 'a suburb or small city', small_town: 'a small town', rural: 'the countryside' }
const PLACE_NAMES = { grocery: 'Grocery stores', coffee: 'Coffee shops', restaurants: 'Restaurants', bars: 'Bars and breweries', gyms: 'Gyms', parks: 'Parks', trails: 'Trails', libraries: 'Libraries', bookstores: 'Bookstores', pharmacies: 'Pharmacies', hospitals: 'Hospitals and urgent care', farmers_markets: 'Farmers markets', dog_parks: 'Dog parks' }
const reader = () => S.getReader()

// ---- The factors: the question each asks the reader, its target, and how a row is put in words ----

const FACT = {
  summer: { q: 'How warm do you like summers?', name: 'Summer heat', raw: (r) => `July highs averaging ${deg(r.july_high_f)}`, good: (r) => `July highs near ${deg(r.july_high_f)}`, bad: (r) => `July highs of ${deg(r.july_high_f)}` },
  winter: { q: 'How cold do you like winters?', name: 'Winter cold', raw: (r) => `January lows averaging ${deg(r.jan_low_f)}`, good: (r) => `January lows near ${deg(r.jan_low_f)}`, bad: (r) => `January lows of ${deg(r.jan_low_f)}` },
  snow: { q: 'How much snow? None is under 2 inches a year, some is 10 to 40, and lots is 60 or more.', name: 'Snow', raw: (r) => `about ${R(r.annual_snow_in)} inches of snow a year`, good: (r) => (r.annual_snow_in < 2 ? 'almost no snow' : `about ${R(r.annual_snow_in)} inches of snow`), bad: (r) => (r.annual_snow_in < 2 ? 'almost no snow' : `${R(r.annual_snow_in)} inches of snow`) },
  muggy: { q: 'Do sticky summers bother you?', name: 'Muggy summers', raw: (r) => `a July dew point of ${deg(r.july_dewpoint_f)}`, good: () => 'dry summer air', bad: () => 'sticky summers' },
  future_heat: { q: 'Will it get much hotter by mid-century?', name: 'Heat to come', raw: (r) => `about ${R(r.hot_days_95f_added)} more days over 95°F by mid-century`, good: (r) => (r.hot_days_95f_added < 5 ? 'little extra heat ahead' : `only ${R(r.hot_days_95f_added)} more hot days ahead`), bad: (r) => `${R(r.hot_days_95f_added)} more days over 95°F ahead` },
  housing: { q: 'What can you spend on a home?', name: 'Home costs', raw: (r) => (reader().housing === 'rent' ? `rent of about ${dollars(r.housing_cost_usd)} a month` : `homes worth about ${usd(r.housing_cost_usd)}`), good: () => (reader().housing === 'rent' ? 'rent within budget' : 'homes within budget'), bad: () => (reader().housing === 'rent' ? 'rent over your budget' : 'homes over your budget') },
  property_tax: { q: 'Do property taxes matter?', name: 'Property tax', raw: (r) => `property tax of about $${C.fmt(R(r.property_tax_rate * 100000))} a year on a $100,000 home`, good: () => 'low property tax', bad: () => 'high property tax' },
  place: { q: 'City or country?', name: 'City or country', raw: (r) => lc(r.place_type), good: (r) => `a ${lc(r.place_type).replace(/^suburb or small city$/, 'suburb')}`, bad: (r) => `a ${lc(r.place_type).replace(/^suburb or small city$/, 'suburb')}` },
  crowd: { q: 'What kind of crowd?', name: 'Age of neighbours', raw: (r) => `half its people older than ${R(r.median_age)}`, good: (r) => (r.median_age < 39 ? 'a young crowd' : r.median_age > 44 ? 'an older crowd' : 'a mix of ages'), bad: (r) => (r.median_age < 39 ? 'a young crowd' : r.median_age > 44 ? 'an older crowd' : 'a mix of ages') },
  growth: { q: 'Growing or steady?', name: 'Growing or steady', raw: (r) => `${r.net_migration_per_1k_yearly >= 0 ? 'gains' : 'loses'} about ${Math.abs(r.net_migration_per_1k_yearly).toFixed(1)} people per 1,000 a year to moves`, good: (r) => (r.net_migration_per_1k_yearly > 3 ? 'people moving in' : 'a steady population'), bad: (r) => (r.net_migration_per_1k_yearly < 0 ? 'people moving away' : 'fast growth') },
  risk: { q: 'How much do natural disasters worry you?', name: 'Disaster losses', raw: (r) => `disaster losses for its size above ${of100(r.loss_rate_percentile)} counties`, good: () => 'low disaster losses', bad: () => 'heavy disaster losses' },
  air: { q: 'How much does clean air matter?', name: 'Clean air', raw: (r) => (r.air_bad_days_per_year == null ? 'no air monitor' : r.air_bad_days_per_year < 0.5 ? 'almost no unhealthy air days' : `about ${R(r.air_bad_days_per_year)} unhealthy air days a year`), good: () => 'clean air', bad: () => 'smoggy days' },
  doctors: { q: 'A family doctor close by?', name: 'Doctors', raw: (r) => `${R(r.doctors_per_100k)} family doctors per 100,000 people`, good: () => 'plenty of doctors', bad: () => 'few doctors' },
  broadband: { q: 'Need home internet?', name: 'Home internet', raw: (r) => `${C.outOf(r.share_broadband)} homes online`, good: () => 'most homes online', bad: () => 'patchy home internet' },
  commute: { q: 'Short commutes?', name: 'Commute', raw: (r) => `${R(r.mean_commute_min)} minutes to work on average`, good: () => 'short commutes', bad: () => 'long commutes' },
  park: { q: 'Near a National Park?', name: 'National Park', raw: (r) => (r.dist_national_park_mi < 1 ? `inside ${r.nearest_national_park}` : `${R(r.dist_national_park_mi)} miles to ${r.nearest_national_park}`), good: (r) => `near ${r.nearest_national_park}`, bad: () => 'far from a National Park' },
  airport: { q: 'Near a big airport?', name: 'Big airport', raw: (r) => `${R(r.dist_airport_mi)} miles to ${airportName(r.nearest_airport)}`, good: (r) => `close to ${airportName(r.nearest_airport)}`, bad: () => 'far from a big airport' },
  places: { q: 'What do you want nearby?', name: 'Everyday places', raw: (r) => (r.places_fit == null ? 'no places picked' : `more of your picks per person than ${of100(r.places_fit)} counties`), good: () => 'lots of your everyday places', bad: () => 'few of your everyday places' },
}
// Each factor as the wish it stands for, for where a bar shows how well a county fits it. Under the factor's own
// name ("Muggy summers 100") a full bar reads as a lot of the thing.
const WISH = {
  summer: 'The summers you want', winter: 'The winters you want', snow: 'The snow you want', muggy: 'Summers that are not sticky', future_heat: 'Little extra heat by 2050',
  housing: 'A home in your budget', property_tax: 'Low property tax', place: 'City or country, as you chose', crowd: 'The crowd you chose', growth: 'Growing or steady, as you chose',
  risk: 'Few disaster losses', air: 'Clean air', doctors: 'A family doctor nearby', broadband: 'Good home internet', commute: 'A short commute', park: 'A National Park nearby', airport: 'A big airport nearby', places: 'Your everyday places',
}
const GROUPS = [
  ['Climate', ['summer', 'winter', 'snow', 'muggy', 'future_heat'], 'topic-climate'],
  ['Cost', ['housing', 'property_tax'], 'topic-cost'],
  ['Place', ['place', 'crowd', 'growth'], 'topic-place'],
  ['Safety and health', ['risk', 'air', 'doctors'], 'topic-safety'],
  ['Daily life', ['broadband', 'commute', 'park', 'airport', 'places'], 'topic-daily'],
]
const weightOf = (f, r = reader()) => r[`w_${f}`]
const fitOf = (row, f) => row[`${f}_fit`]

/** Why a county fits: the two factors the reader weighed where it does best, and its worst one, from its row.
 *  With the list it sits in (`among`), the two are where it beats the list most, so rows do not all say the same. */
function whyLine(row, among = []) {
  const r = reader()
  const usual = (f) => { const vs = among.map((x) => fitOf(x, f)).filter((v) => v !== null && v !== undefined); return vs.length > 2 ? vs.reduce((a, b) => a + b, 0) / vs.length : 0 }
  const weighed = S.FACTORS.filter((f) => weightOf(f, r) > 0 && fitOf(row, f) !== null && fitOf(row, f) !== undefined)
  // Where it is (city or country, its crowd, its growth) is what the reader asked for, not why it stands out.
  const plain = ['place', 'crowd', 'growth']
  const ranked = [...weighed].filter((f) => fitOf(row, f) >= 75).sort((a, b) => plain.includes(a) - plain.includes(b))
  const strong = ranked.filter((f, i) => !plain.includes(f) || i < 2).sort((a, b) => (fitOf(row, b) - usual(b)) * weightOf(b, r) - (fitOf(row, a) - usual(a)) * weightOf(a, r) || fitOf(row, b) - fitOf(row, a)).slice(0, 2)
  const weak = [...weighed].filter((f) => fitOf(row, f) < 50 && !strong.includes(f)).sort((a, b) => (100 - fitOf(row, b)) * weightOf(b, r) - (100 - fitOf(row, a)) * weightOf(a, r))[0]
  const good = strong.map((f) => FACT[f].good(row))
  const lead = good.length ? uc(good.join(' and ')) : ''
  if (!weak) return lead ? `${lead}.` : ''
  return lead ? `${lead}, but ${FACT[weak].bad(row)}.` : `${uc(FACT[weak].bad(row))}.`
}
/** What the reader weighed that a row has no number for, as words. */
const missingIn = (row, r = reader()) => S.FACTORS.filter((f) => weightOf(f, r) > 0 && (fitOf(row, f) === null || fitOf(row, f) === undefined)).map((f) => FACT[f].name.toLowerCase())

// ---- Presets: four starting points, each a full set of the reader's settings ----

const lot = 1
const some = 0.5
const no = 0
const W = (o) => Object.fromEntries(S.FACTORS.map((f) => [`w_${f}`, o[f] ?? no]))
const PRESETS = [
  { id: 'balanced', label: 'Balanced', reader: { ...S.READER_DEFAULT } },
  { id: 'warm', label: 'Warm and affordable', reader: { ...S.READER_DEFAULT, july: 92, jan: 40, snow: 'none', housing: 'buy', home: 250000, place: 'small_town', places: 'grocery,pharmacies',
    ...W({ summer: lot, winter: lot, snow: lot, future_heat: some, housing: lot, property_tax: lot, place: lot, risk: lot, doctors: lot, places: some }) } },
  { id: 'mountains', label: 'Remote work near mountains', reader: { ...S.READER_DEFAULT, july: 80, jan: 15, snow: 'lots', home: 500000, place: 'small_town', places: 'trails,coffee',
    ...W({ summer: lot, winter: some, snow: lot, muggy: lot, housing: lot, place: lot, risk: some, broadband: lot, park: lot, airport: lot, places: lot }) } },
  { id: 'city', label: 'Big city, mild weather', reader: { ...S.READER_DEFAULT, july: 78, jan: 40, snow: 'none', housing: 'rent', rent: 2500, place: 'big_city', crowd: 'younger', places: 'restaurants,coffee,bars',
    ...W({ summer: lot, winter: lot, snow: lot, muggy: lot, housing: lot, place: lot, airport: lot, places: lot }) } },
]
const activePreset = () => PRESETS.find((p) => Object.entries(p.reader).every(([k, v]) => reader()[k] === v))

/** The reader's settings in a few words, for a headline or a question to Credible. */
function readerWords(r = reader()) {
  const parts = []
  if (weightOf('summer', r)) parts.push(`July highs near ${r.july}°F`)
  if (weightOf('winter', r)) parts.push(`January lows near ${r.jan}°F`)
  if (weightOf('housing', r)) parts.push(r.housing === 'rent' ? `rent up to $${C.fmt(r.rent)}` : `a home up to $${C.fmt(r.home)}`)
  if (weightOf('place', r)) parts.push(placeWord[r.place])
  return parts.length ? parts.join(', ') : 'everything you weighed'
}

/** Change the reader's settings: the address follows, every card on the view draws again, the controls follow. */
function applyReader(patch) {
  clearTimeout(soon)
  pending = {}
  S.setReader(patch)
  go(route, scope, { push: false })
}
/** The same after the reader pauses: a slider held down or several ticks in a row make one change, not one each. */
let soon = null
let pending = {}
function applySoon(patch) {
  pending = { ...pending, ...patch }
  clearTimeout(soon)
  soon = setTimeout(() => applyReader(pending), 350)
}
function setExtra(patch) {
  S.setExtra(patch, known)
  go(route, scope, { push: false })
}
/** Set the controls on the page from the address: after a preset, Back, or a link. */
const syncControls = () => $('#main .controls')?.__sync?.()
/** The reader's best match, once a query has said it: Moves starts from it. */
let bestFips = null

/** A button that asks Credible's agent, shown only inside Credible. */
function askButton(text, prompt, items = []) {
  if (!inCredible()) return null
  // `prompt` is what the reader would type, and it shows in the chat as theirs. Which source and view to run, the
  // county's code and the shape of the answer go in `items`, with the reader's settings, for the agent alone.
  return h('button', { class: 'btn ask', type: 'button', text, onclick: () => askCredible(typeof prompt === 'function' ? prompt() : prompt, {
    scope: { package: decodeURIComponent(location.pathname.match(/\/packages\/([^/]+)/)?.[1] || ''), model: S.MODEL },
    view: { type: 'view', id: route.view, title: text }, entities: [{ kind: 'source', name: 'match' }, { kind: 'source', name: 'county' }],
    items: [{ label: 'reader givens', value: JSON.stringify(S.givens()).slice(0, 900) }, ...items] }) })
}

async function boot() {
  wireSearch()
  // The county shapes download beside the first queries, not after them: Find, 2050 and Explore all open on a map.
  topoReady().catch(() => {})
  try {
    const [counties, facts] = await Promise.all([
      query('run: county -> { select: fips, county_label, state_name, place_type; order_by: fips; limit: 5000 }'),
      query('run: county -> data_facts'),
    ])
    for (const r of counties) S.NAMES.set(r.fips, r.county_label)
    known.entity = counties.map((r) => r.fips)
    known.stateOf = new Map(counties.map((r) => [r.fips, r.state_name]))
    known.state = [...new Set(counties.map((r) => r.state_name).filter(Boolean))].sort()
    known.type = ['Big city', 'Suburb or small city', 'Small town', 'Rural'].filter((t) => counties.some((r) => r.place_type === t))
    known.facts = facts[0]
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Home prices updated to ${monthYear(known.facts.zillow_latest_month)}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
}

// ---- Views ----

function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || (route.view === S.ENTITY.view ? 'County' : '')
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}
const topoReady = () => C.loadTopo('./vendor/maps/counties-2024-albers.json')
const compact = () => innerWidth < 640

// ---- Find: the matcher ----

function overview() {
  const qTop = S.matchQuery('top_matches')
  const qMap = S.matchQuery('map_scores')
  const qK = S.matchQuery('kpis')
  // Asked together, before the cards mount, so the three go as one request (query's batch).
  query(qMap).catch(() => {})
  const headline = h('h1', { class: 'headline', 'data-query': qTop })
  const was = $('#main .headline')
  if (was) headline.replaceChildren(...[...was.childNodes].map((n) => n.cloneNode(true)))
  const dek = h('p', { class: 'dek', 'data-query': qK })
  query(qTop).then(([t]) => {
    if (t && !Object.keys(S.givens()).length) bestFips = bestFips || t.fips
    if (!t) return headline.replaceChildren('Say that something matters to see your matches.')
    headline.replaceChildren(...prose([activePreset() ? 'The best match so far: ' : 'Your best match: ', { b: t.county_label }, ', ', { b: String(R(t.ranking_score)) }, ' out of 100.']))
  }).catch(() => headline.replaceChildren('That change did not load. Try it again.'))
  query(qK).then(([k]) => dek.replaceChildren(
    // The list is scored before the reader has said anything, on a starting set of wishes: the line says which.
    ...prose(['All ', { b: C.fmt(k.county_count) }, ' US counties, scored on what you want from a place to live. Each opens to its weather now and in 2050, home costs, who moves in and out, and where its people have friends. ', activePreset() ? `This list starts from “${activePreset().label}”. Pick another start, or ` : 'This list is scored on what you set. Pick a start, or ']),
    h('a', { href: '#what-matters', text: 'set what you want', onclick: (e) => { e.preventDefault(); $('#what-matters')?.scrollIntoView({ behavior: 'smooth', block: 'start' }) } }), '.'))
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Open a place' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a county or a state', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  const presets = h('div', { class: 'presets', role: 'group', 'aria-label': 'Start from', 'data-redraw': 'presets' },
    h('span', { class: 'presets__label', text: 'Start from' }),
    ...PRESETS.map((p) => h('button', { type: 'button', class: 'btn preset', 'aria-pressed': String(activePreset()?.id === p.id), text: p.label, onclick: () => applyReader(p.reader) })))
  const ask = askButton('Ask Credible’s AI why these match',
    () => { const best = $('#main .headline b')?.textContent; return `Why is ${best || 'the first county on my list'} my best match? What one change to what I asked for would change my list the most?` },
    [{ label: 'where to look', value: 'Run match -> top_matches with the reader givens.' }, { label: 'what the reader asked for', value: readerWords().slice(0, 900) }, { label: 'shape of the answer', value: 'Lead with the answer in two sentences, then at most three short points.' }])
  const lead = tile({
    title: 'How well every county fits you', cls: 'lead',
    sub: compact() ? null : 'Click a county to open its page.',
    queries: () => [qMap],
    explain: ['Every county’s match score for your settings, from the model’s match source.'],
    draw: ([rows], body) => topoReady().then((topo) => {
      const byId = new Map(rows.map((r) => [r.fips, r]))
      body.__rows = byId
      return C.choropleth(chartBox(body, 'map'), topo, new Map(rows.filter((r) => r.ranking_score !== null).map((r) => [r.fips, r.ranking_score])), {
        object: 'counties', borders: 'states', key: (f) => f.id, legendTitle: 'Match, out of 100', format: (v) => `${R(v)} out of 100`,
        legendFormat: (v) => String(R(v)), onPick: openEntity, label: 'Map of every county by how well it fits you',
      })
    }),
    read: ([rows]) => {
      const pickRow = rows.find((r) => r.fips === '06037') || rows[0]
      const top = [...rows].sort((a, b) => b.ranking_score - a.ranking_score)[0]
      const r = pickRow.fips === top.fips ? rows.find((x) => x.fips === '17031') : pickRow
      return ['A stronger colour is a better fit. ', { b: short(r.county_label) }, ' scores ', { b: String(R(r.ranking_score)) }, ' for you.']
    },
    say: (lines, d, results) => {
      const row = (results?.[0] || []).find((r) => r.fips === lines[0])
      return row ? `${row.county_label} scores ${R(row.ranking_score)} out of 100 for what you asked for.` : `No data for this county.`
    },
    terms: ['Match score', 'County'],
    matters: 'It shows whole regions that suit you, not just the few counties at the top of the list.',
    method: 'A county’s score leaves out what was never measured there, such as air where there is no monitor. Colours split the counties shown into five equal groups.',
  })
  const top = tile({
    title: 'The counties that fit best', cls: 'top-list',
    queries: () => [qTop],
    explain: ['The 25 counties that fit you best, ranked by the match score with anything not measured counted as average.'],
    draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.fips, name: r.county_label, sub: whyLine(r, rows), value: r.ranking_score, change: r.hot_days_95f_added })), {
      valueLabel: 'Match', format: (v) => String(R(v)), changeLabel: compact() ? 'Hot days by 2050' : 'More days over 95°F by 2050', changeFormat: (v) => (v === null || v === undefined ? 'no data' : `${R(v)} days`), good: 'fall',
      limit: compact() ? 3 : 10, onOpen: openEntity, href: (id) => linkTo('county', id), inCompare, onCompare: toggleCompare,
    }),
    read: ([rows]) => {
      const r = rows[1] || rows[0]
      return ['Second on your list, ', { b: short(r.county_label) }, ' scores ', { b: String(R(r.ranking_score)) }, '. Its summers gain about ', { b: String(R(r.hot_days_95f_added ?? 0)) }, ' days over 95°F by mid-century.']
    },
    finding: ([rows]) => {
      const shown = rows.slice(0, compact() ? 3 : 10)
      const gaps = shown.filter((x) => missingIn(x).length)
      const what = [...new Set(gaps.flatMap((x) => missingIn(x)))]
      return [{ b: short(rows[0].county_label) }, ' leads. ', whyLine(rows[0], rows), gaps.length ? ` ${gaps.length} of these ${shown.length} have no number for ${what.join(' or ')}.` : '']
    },
    terms: ['Match score', 'Hot day', 'Mid-century', 'No data'],
    matters: 'The line under each county says why it is there and what you would give up.',
    method: 'Where something you care about was never measured, it counts as average for that county.',
  })
  const numbers = tile({
    title: 'How many counties have full data for your wishes', cls: 'numbers',
    queries: () => [qK],
    explain: ['How many counties have data on what you asked for, from the match source’s kpis view.'],
    draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
      kpi('Counties we scored for you', C.fmt(k.counties_scored), 'every county with a number for at least one thing you asked for'),
      kpi('Have a number for everything you asked for', C.fmt(k.counties_fully_covered), `the other ${C.fmt(k.counties_scored - k.counties_fully_covered)} are scored on what was measured there`, true))),
    finding: ([[k]]) => (k.share_fully_covered < 0.5 ? ['Most counties were never measured on something you asked for. A missing number counts as average, so it neither helps nor hurts a county.'] : ['Most counties have data on everything you asked for.']),
    terms: ['Match score', 'Coverage'],
    limits: 'Clean air is measured in about a third of counties, so it is the factor most often missing.',
  })
  const live = h('p', { class: 'live', 'data-redraw': 'live', 'aria-live': 'polite' })
  const wasLive = $('#main .live')
  if (wasLive) live.replaceChildren(...[...wasLive.childNodes].map((n) => n.cloneNode(true)))
  query(qTop).then(([t]) => t && live.replaceChildren(...prose(['Best match now: ', { b: t.county_label }, `, ${R(t.ranking_score)} out of 100.`])))
  const panel = controls(live)
  return h('div', { class: 'view wrap find-view' },
    h('div', { class: 'first' }, h('div', { 'data-redraw': 'headline', class: 'headline-wrap' }, headline), dek, h('div', { class: 'first__row' }, presets, find), h('div', { class: 'stage' }, lead, top, panel)),
    ask && h('p', { 'data-redraw': 'ask' }, ask),
    numbers,
    h('section', { class: 'leads' },
      h('a', { class: 'lead-link', href: linkTo('future') }, h('strong', { text: 'Will it still fit in 2050? →' }), h('span', { text: 'Hot days ahead for your top matches.' })),
      h('a', { class: 'lead-link', href: linkTo('moves') }, h('strong', { text: 'Who is moving where →' }), h('span', { text: 'Where people come from and go.' })),
      h('a', { class: 'lead-link', href: linkTo('explore') }, h('strong', { text: 'What a cheaper home comes with →' }), h('span', { text: 'National patterns, one factor at a time.' }))))
}

function kpi(label, value, sub, accent = false) {
  return h('div', { class: `kpi${accent ? ' kpi--accent' : ''}` }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), sub && h('div', { class: 'kpi__sub', text: sub }))
}

/** The controls: one row per factor, grouped; each asks a plain question, takes a target where it has one, and how
 *  much it matters. Built once per view; syncControls() sets them from the address after a preset or Back. */
function controls(live) {
  const r0 = reader()
  const syncers = []
  const radios = (nameKey, options, label, onPick) => {
    const g = h('div', { class: 'seg', role: 'radiogroup', 'aria-label': label })
    for (const [value, text] of options) {
      const input = h('input', { type: 'radio', name: `${nameKey}`, value, onchange: () => onPick(value) })
      g.append(h('label', {}, input, h('span', { text })))
    }
    syncers.push(() => { for (const i of g.querySelectorAll('input')) i.checked = String(reader()[nameKey.replace(/^c_/, '')]) === i.value || levelName(reader()[nameKey.replace(/^c_/, '')]) === i.value })
    return g
  }
  const levelName = (w) => Object.keys(S.LEVELS).find((k) => S.LEVELS[k] === w)
  const slider = (key, label, fmt, step = 1) => {
    const spec = S.READER[key]
    const out = h('output', {})
    const input = h('input', { type: 'range', min: spec.min, max: spec.max, step, 'aria-label': label,
      oninput: (e) => (out.textContent = fmt(Number(e.target.value))), onchange: (e) => applySoon({ [key]: Number(e.target.value) }) })
    syncers.push(() => { input.value = reader()[key]; out.textContent = fmt(reader()[key]) })
    return h('label', { class: 'target' }, h('span', { class: 'target__text' }, out), input)
  }
  const target = (f) => {
    if (f === 'summer') return slider('july', 'July high you want', (v) => `July afternoons near ${v}°F. Hotter and cooler places both score lower.`)
    if (f === 'winter') return slider('jan', 'January low you can live with', (v) => `January nights near ${v}°F. Colder and milder places both score lower.`)
    if (f === 'snow') return radios('c_snow', [['none', 'None'], ['some', 'Some'], ['lots', 'Lots']], 'How much snow', (v) => applyReader({ snow: v }))
    if (f === 'housing') {
      const rentBox = slider('rent', 'Monthly rent budget', (v) => `Rent up to $${C.fmt(v)} a month`, 50)
      const homeBox = slider('home', 'Home budget', (v) => `A home up to $${C.fmt(v)}`, 25000)
      syncers.push(() => { rentBox.hidden = reader().housing !== 'rent'; homeBox.hidden = reader().housing === 'rent' })
      return h('div', { class: 'stack' }, radios('c_housing', [['rent', 'Rent'], ['buy', 'Buy']], 'Rent or buy', (v) => applyReader({ housing: v })), rentBox, homeBox)
    }
    if (f === 'place') return radios('c_place', [['big_city', 'Big city'], ['suburb', 'Suburb'], ['small_town', 'Small town'], ['rural', 'Rural']], 'City or country', (v) => applyReader({ place: v }))
    if (f === 'crowd') return radios('c_crowd', [['younger', 'Younger'], ['mixed', 'Mixed'], ['older', 'Older']], 'Age of the crowd', (v) => applyReader({ crowd: v }))
    if (f === 'growth') return radios('c_growth', [['growing', 'Growing'], ['steady', 'Steady']], 'Growing or steady', (v) => applyReader({ growth: v }))
    if (f === 'places') {
      const box = h('div', { class: 'picks', role: 'group', 'aria-label': 'Everyday places you want' })
      for (const k of S.PLACE_KEYS) {
        const input = h('input', { type: 'checkbox', value: k, onchange: () => applySoon({ places: [...box.querySelectorAll('input:checked')].map((i) => i.value).join(',') }) })
        box.append(h('label', { class: 'pick' }, input, h('span', { text: PLACE_NAMES[k] })))
      }
      syncers.push(() => { const on = reader().places.split(','); for (const i of box.querySelectorAll('input')) i.checked = on.includes(i.value) })
      return box
    }
    return null
  }
  const groups = GROUPS.map(([g, fs, topic], gi) => {
    const rows = fs.map((f) => {
      const row = h('div', { class: 'factor', 'data-f': f },
        h('p', { class: 'factor__q', text: FACT[f].q }),
        target(f),
        h('div', { class: 'factor__matters' }, h('span', { class: 'factor__label', text: 'Matters' }),
          radios(`w_${f}`, [['no', 'No'], ['some', 'Some'], ['lot', 'A lot']], `How much ${FACT[f].name.toLowerCase()} matters`, (v) => applyReader({ [`w_${f}`]: S.LEVELS[v] }))))
      syncers.push(() => row.classList.toggle('is-off', weightOf(f) === 0))
      return row
    })
    const sum = h('span', { class: 'group__sum' })
    syncers.push(() => { const on = fs.filter((f) => weightOf(f) > 0).map((f) => FACT[f].name); sum.textContent = on.length ? on.join(', ') : 'Nothing here counts' })
    return h('details', { class: `group ${topic}`, open: gi < 2 || !compact() ? true : null }, h('summary', {}, h('span', { class: 'group__name', text: g }), sum), ...rows)
  })
  const copy = h('button', { type: 'button', class: 'btn btn--primary', text: 'Copy link to your list', onclick: () => {
    navigator.clipboard?.writeText(location.href).then(() => { copy.textContent = inCredible() ? 'Copied. It opens the app on its own page.' : 'Link copied'; setTimeout(() => (copy.textContent = 'Copy link to your list'), 2400) }, () => {})
  } })
  const reset = h('button', { type: 'button', class: 'btn', text: 'Start over', onclick: () => applyReader(PRESETS[0].reader) })
  const panel = h('section', { class: 'controls', 'aria-label': 'What you want from a place' },
    h('div', { class: 'controls__head' }, h('h2', { id: 'what-matters', text: 'Set what you want from a place' }), live, h('div', { class: 'controls__btns' }, copy, reset)),
    h('div', { class: 'groups' }, ...groups))
  panel.__sync = () => { for (const s of syncers) s() }
  panel.__sync()
  void r0
  return panel
}

// ---- A county's page ----

function entity() {
  const id = route.id
  const qP = S.profileQuery(id, known)
  const qFit = S.countyFitQuery(id, known)
  const lede = h('div', { class: 'lede county-lede', 'data-redraw': 'lede' })
  Promise.all([query(qP), query(qFit)]).then(([[p], [f]]) => {
    if (!p) return
    const hotter = p.july_high_f_pct == null ? [] : p.july_high_f_pct >= 70 ? ['hotter than ', { b: of100(p.july_high_f_pct) }, ' counties'] : p.july_high_f_pct <= 30 ? ['cooler than ', { b: of100(100 - p.july_high_f_pct) }, ' counties'] : ['near the middle of the country']
    const s = [
      { b: p.county_name }, ` is ${placeWordOf(p.place_type)} of `, { b: people(p.population) }, ` people in ${p.state_name}. `,
      p.july_high_f != null ? ['July highs average ', { b: deg(p.july_high_f) }, ...(hotter.length ? [', ', ...hotter] : []), '. January lows average ', { b: deg(p.jan_low_f) }, '. '] : [],
      p.zillow_value_usd || p.median_home_value_usd ? ['A typical home is worth about ', { b: usd(p.zillow_value_usd || p.median_home_value_usd) }, '. '] : [],
      p.median_gross_rent_usd != null ? ['Rent runs about ', { b: dollars(p.median_gross_rent_usd) }, ' a month. '] : [],
      'Half its people are older than ', { b: String(R(p.median_age)) }, '. ',
      p.net_migration_latest === 0 ? ['As many people came from other US counties as moved to them last year.'] : p.net_migration_latest != null ? [p.net_migration_latest > 0 ? 'More people came from other US counties than moved to them last year, by ' : 'More people moved to other US counties than came from them last year, by ', { b: C.fmt(Math.abs(p.net_migration_latest)) }, '.'] : [],
    ].flat()
    // What it means for this reader comes first, then the place in numbers.
    const verdict = f?.ranking_score != null ? ['For you it scores ', { b: String(R(f.ranking_score)) }, ' out of 100. ', whyLine(f)] : []
    lede.replaceChildren(...(verdict.length ? [h('p', { class: 'county-lede__verdict' }, ...prose(verdict))] : []), h('p', {}, ...prose(s)))
  })
  const ask = askButton(`Ask Credible’s AI about ${name(id)}`, `What is it like to live in ${name(id)}? What would I be giving up?`,
    [{ label: 'where to look', value: `Run county -> profile and match -> county_fit for fips ${id}, with the reader givens.` }, { label: 'shape of the answer', value: 'Lead with two sentences, then at most three short points on its trade-offs.' }])
  const fitCard = tile({
    title: `How well ${short(name(id))} fits each wish on your list`, cls: 'fit-card',
    queries: () => [qFit],
    explain: ['This county’s fit on every factor, beside its own number, for your settings (match -> county_fit).'],
    draw: ([[f]], body) => {
      const groups = GROUPS.map(([name, fs, topic]) => ({ name, topic, rows: fs.filter((k) => weightOf(k) > 0 && fitOf(f, k) !== null).map((k) => ({ label: WISH[k], value: fitOf(f, k), key: k })).sort((a, b) => b.value - a.value) }))
      return fitBars(chartBox(body), groups, { format: (v) => String(R(v)), label: 'Fit on each factor, out of 100, by topic' })
    },
    read: ([[f]]) => {
      const ks = S.FACTORS.filter((k) => weightOf(k) > 0 && fitOf(f, k) !== null).sort((a, b) => fitOf(f, a) - fitOf(f, b))
      const k = ks[Math.floor(ks.length / 2)]
      return k ? ['A longer bar means a better fit for you, not more of the thing. ', { b: WISH[k] }, ' gets ', { b: String(R(fitOf(f, k))) }, ' out of 100', `, with ${FACT[k].raw(f)}.`] : ''
    },
    finding: ([[f]]) => {
      if (f.ranking_score == null) return ['Nothing you asked for counts yet. Say that something matters on the first page, Your matches.']
      const missing = S.FACTORS.filter((k) => weightOf(k) > 0 && fitOf(f, k) === null).map((k) => FACT[k].name.toLowerCase())
      return ['It scores ', { b: String(R(f.ranking_score)) }, ' out of 100 for you. ', missing.length ? `No data here for ${missing.join(' and ')}.` : 'Everything you weighed is measured here.']
    },
    say: (lines, d, [[f]]) => (d?.key ? `${WISH[d.key]}: it fits ${R(fitOf(f, d.key))} out of 100. It has ${FACT[d.key].raw(f)}.` : null),
    terms: ['Fit', 'Match score', 'No data'],
    matters: 'It shows which of your wishes this county meets and which it misses.',
    limits: 'Each factor you said matters at all, set on the first page, Your matches. A factor with no data here counts as average in the score.',
    empty: 'Nothing you asked for counts yet. Say that something matters on the first page, Your matches.',
  })
  const standCard = tile({
    title: `How ${short(name(id))} ranks against every US county`,
    queries: () => [qP],
    explain: ['Where this county sits among all counties on each number, 0 the lowest and 100 the highest (county -> profile).'],
    draw: ([[p]], body) => C.dumbbell(chartBox(body), standRows(p), { aName: 'Typical county', bName: short(p.county_label), aColor: '--c-bar', bColor: '--accent', format: (v) => String(R(v)), diff: (r) => r.text, label: 'Place among counties' }),
    read: ([[p]]) => ['The grey dot is the typical county. Half of all counties sit above it and half below. For home internet, ', { b: short(p.county_label) }, ' sits at ', { b: String(R(p.share_broadband_pct)) }, '.'],
    say: (lines, d) => (d?.label ? `${d.label}: ${d.text}. That puts it above ${of100(d.b)} counties.` : null),
    terms: ['Place among counties', 'Typical county'],
    matters: 'It shows at a glance what is unusual about this place.',
    limits: 'It compares counties, not people. A big city and a tiny county count once each.',
  })
  const climateCard = tile({
    title: `Weather in ${short(name(id))}, month by month`, cls: 'span-2 topic-climate',
    queries: () => [S.longQuery('climate_monthly', 'by_month', id, known, 'fips', 'having: high_f is not null'), 'run: climate_monthly -> by_month'],
    explain: ['This county’s normal low and high for each month, 1991 to 2020.', 'The same, averaged over every county.'],
    draw: ([rows, us], body) => climateBand(chartBox(body), rows.map((r, i) => ({ month: r.month_name, low: r.low_f, high: r.high_f, refLow: us[i]?.low_f, refHigh: us[i]?.high_f })), { name: short(name(id)), refName: 'All counties, averaged', color: '--topic-climate' }),
    read: ([rows]) => {
      const apr = rows.find((r) => r.month_number === 4) || rows[3]
      return ['Each bar runs from a month’s normal low to its normal high. In ', { b: 'April' }, ' that is ', { b: deg(apr.low_f) }, ' to ', { b: deg(apr.high_f) }, '.']
    },
    finding: ([rows, us]) => {
      const jul = rows.find((r) => r.month_number === 7)
      const ujul = us.find((r) => r.month_number === 7)
      const jan = rows.find((r) => r.month_number === 1)
      const ujan = us.find((r) => r.month_number === 1)
      const d1 = jul.high_f - ujul.high_f
      const d2 = jan.low_f - ujan.low_f
      return ['July runs ', { b: `${Math.abs(R(d1))}°F` }, d1 >= 0 ? ' hotter' : ' cooler', ' than the average county, and January nights ', { b: `${Math.abs(R(d2))}°F` }, d2 >= 0 ? ' warmer.' : ' colder.']
    },
    say: (lines, d) => (d ? `${d.month}: from ${R(d.low)}°F at night to ${R(d.high)}°F by day, on a normal year. Across all counties it is ${R(d.refLow)}°F to ${R(d.refHigh)}°F.` : null),
    terms: ['Normal'],
    matters: 'It tells you what each season feels like, not just the extremes.',
    limits: 'These are averages for 1991 to 2020 over the whole county, so a mountain town and its valley share one number.',
    source: 'NOAA NCEI, nClimDiv, 1991-2020 normals',
    empty: 'NOAA has no climate averages for this county.',
  })
  const heatCard = tile({
    title: 'Hot days in recent decades and around 2050', cls: 'topic-climate',
    queries: () => [S.longQuery('heat_future', 'added_vs_now', id, known, 'fips', "where: scenario = 'ssp245' and days_over_95f is not null")],
    explain: ['Days and nights over each line a year, by the average of 16 climate models, for 1991-2020 and 2040-2069 on the middle emissions path.'],
    draw: ([rows], body) => {
      const now = rows.find((r) => r.period === '1991-2020')
      const mid = rows.find((r) => r.period === '2040-2069')
      return C.arrows(chartBox(body), [
        { id: 'd90', label: 'Days over 90°F', a: now.hot_days_90f, b: mid.hot_days_90f, add: mid.days_90f_added },
        { id: 'd95', label: 'Days over 95°F', a: now.hot_days_95f, b: mid.hot_days_95f, add: mid.days_95f_added },
        { id: 'n70', label: 'Nights over 70°F', a: now.warm_nights_70f, b: mid.warm_nights_70f, add: mid.nights_70f_added },
      ], { aName: '1991 to 2020', bName: 'Around 2050', format: (v) => String(R(v)), change: (r) => `+${R(r.add)}`, label: 'Hot days and nights a year' })
    },
    read: ([rows]) => { const mid = rows.find((r) => r.period === '2040-2069'); return ['Each arrow runs from the yearly average for 1991 to 2020 to the one around 2050. Expect about ', { b: String(R(mid.nights_70f_added)) }, R(mid.nights_70f_added) === 1 ? ' more night over 70°F a year.' : ' more nights over 70°F a year.'] },
    finding: ([rows]) => { const mid = rows.find((r) => r.period === '2040-2069'); return ['Expect about ', { b: String(R(mid.days_95f_added)) }, ' more days over 95°F a year than now.'] },
    say: (lines, d) => (d?.label ? `${d.label}: about ${R(d.add)} more a year by mid-century than the same models give for 1991 to 2020.` : null),
    terms: ['Hot day', 'Mid-century', 'Climate models'],
    matters: 'A place that suits you today may have many more scorching days within a mortgage’s life.',
    method: 'Both ends come from climate models, which count a few more hot days than weather stations recorded. Trust the change more than either count.',
    source: 'NOAA Climate Resilience Information System, LOCA2 CMIP6 projections, CC BY 4.0',
    empty: 'The climate models do not cover this county.',
  })
  const riskCard = tile({
    title: 'What natural disasters cost here', cls: 'topic-safety',
    queries: () => [S.longQuery('hazards', 'ranked_for_county', id, known, 'fips', 'where: expected_annual_loss_usd > 0'), qP],
    explain: ['FEMA’s expected yearly loss for each hazard in this county, in dollars, biggest first.', 'The county’s disaster losses for its size, against all counties.'],
    draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 8).map((r) => ({ label: r.hazard, value: r.expected_annual_loss_usd })), { horizontal: true, direct: true, format: usdShort, color: '--topic-safety', label: 'Expected yearly loss by hazard' }),
    finding: ([rows, [p]]) => [{ b: rows[0].hazard }, ' costs most. For its size, the county loses more to disasters than ', { b: of100(p.loss_rate_percentile) }, ' counties.'],
    say: (lines, d) => (d?.label ? `${d.label}: FEMA expects about ${usdShort(d.value)} a year of damage here, averaged over good and bad years.` : null),
    terms: ['Expected yearly loss', 'Disaster losses for its size'],
    matters: 'It tells you which insurance and which preparations matter most here.',
    method: 'Dollar losses grow with how much is built here, so a big county shows big numbers. FEMA meant this for comparing places, not for one house.',
    source: 'FEMA National Risk Index, December 2025 (not endorsed by FEMA)',
    empty: 'FEMA expects no losses from these hazards here.',
  })
  const costCard = tile({
    title: 'What a home costs', cls: 'cost-card topic-cost',
    queries: () => [qP, S.longQuery('home_values', 'value_by_month', id, known)],
    explain: ['Census rent and home value, and the property tax rate, for the county.', 'Zillow’s typical home value each month.'],
    draw: ([[p], rows], body) => {
      body.append(h('div', { class: 'kpis kpis--small' },
        kpi('Typical home', p.zillow_value_usd ? usdShort(p.zillow_value_usd) : usdShort(p.median_home_value_usd), p.zillow_value_usd ? 'Zillow, latest month' : 'Census survey'),
        kpi('Rent', dollars(p.median_gross_rent_usd), 'a month, Census survey'),
        kpi('Property tax', p.property_tax_rate == null ? ND : `$${C.fmt(R(p.property_tax_rate * 100000))}`, 'a year on a $100,000 home')))
      if (!rows.length) return
      return C.lines(chartBox(body), rows.map((r) => monthYear(r.value_month)), [{ name: 'Typical home', values: rows.map((r) => r.home_value_usd), color: '--topic-cost' }], { format: usdShort, beginAtZero: false, height: 180, label: 'Typical home value by month', maxTicks: 5 })
    },
    finding: ([[p]]) => (p.zillow_value_change_1y == null ? ['Zillow has no recent values here.'] : ['Over the past year, home values ', p.zillow_value_change_1y >= 0 ? 'rose ' : 'fell ', { b: C.pct(Math.abs(p.zillow_value_change_1y), 1) }, '. In the typical county they ', p.zillow_value_change_1y_median >= 0 ? 'rose ' : 'fell ', { b: C.pct(Math.abs(p.zillow_value_change_1y_median), 1) }, '.']),
    say: (lines) => `${lines[0]}: a typical home here was worth ${lines[1]?.replace(/^.*: /, '')}.`,
    terms: ['Typical home value', 'Typical county'],
    matters: 'It shows whether prices are running away or settling down.',
    limits: 'Zillow’s estimate is for a middle-priced home, not one you might buy. Rent is the Census survey of 2020 to 2024 and lags today’s prices.',
    source: 'Zillow Home Value Index, Zillow Economic Research; Census ACS 2020-2024',
  })
  const permitCard = tile({
    title: 'New homes being built', cls: 'topic-cost',
    queries: () => [S.longQuery('permits_annual', 'permits_by_year', id, known), qP],
    explain: ['Homes approved for building each year, 2015 to 2025, from the Census building permits survey.', 'Homes approved in the latest 12 months, per 1,000 people.'],
    draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: String(r.permit_year), value: r.homes_permitted })), { format: (v) => C.fmt(R(v)), height: 190, color: '--topic-cost', label: 'Homes approved each year' }),
    finding: ([rows, [p]]) => (p.permits_per_1k_12m == null ? ['The latest year is not complete in the survey here.'] : ['In the last 12 months it approved ', { b: p.permits_per_1k_12m.toFixed(1) }, ' homes per 1,000 people. The typical county approved ', { b: p.permits_per_1k_12m_median.toFixed(1) }, '.']),
    say: (lines, d) => (d?.label ? `In ${d.label}, ${C.fmt(R(d.value))} new homes were approved here.` : null),
    terms: ['Building permits', 'Typical county'],
    matters: 'Places that build more tend to keep prices in check as people arrive.',
    limits: 'A permit is a plan, and some are never built. Small places that report only once a year can look empty in some years.',
    source: 'U.S. Census Bureau, Building Permits Survey',
    empty: 'No building permits are reported for this county.',
  })
  const placesCard = tile({
    title: 'Shops, gyms, parks and cafés, compared with other counties', cls: 'topic-daily',
    queries: () => [S.longQuery('amenities', 'places_in_county', id, known, 'fips', 'where: is_reader_choice')],
    explain: ['For each kind of place, the share of counties with fewer listed per person, and up to five example names (Overture Maps).'],
    draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: PLACE_NAMES[r.category_key] || r.category, value: r.places_pct, examples: (r.examples || []).map((e) => e.place_name) })), { horizontal: true, direct: true, format: (v) => String(R(v)), color: '--topic-daily', refs: [{ value: 50, label: '' }], label: 'Place among counties for each kind of place' }),
    read: ([rows]) => { const r = rows[Math.floor(rows.length / 2)]; return ['The numbers set its places per person against every other county. For ', { b: lc(r.category) }, ' it has more per person than ', { b: thanCounties(r.places_pct) }, '. The line at 50 is the typical county.'] },
    finding: ([rows]) => ['It has more ', { b: lc(rows[0].category) }, ' per person than ', { b: thanCounties(rows[0].places_pct) }, '.'],
    say: (lines, d) => (d?.label ? `${d.label}: more per person than ${thanCounties(d.value)}${d.examples?.length ? `. Listed here: ${d.examples.slice(0, 3).join(', ')}` : ''}.` : null),
    terms: ['Everyday places', 'Place among counties', 'Typical county'],
    matters: 'It hints at daily life: whether a café, a gym or a library is likely to be close.',
    limits: 'Map listings run high and include some closed places, so the app compares counties instead of counting shops. Tiny counties need many listings to rank high.',
    source: 'Overture Maps Foundation, places release 2026-12-16 (data from Meta, Microsoft, Foursquare and others)',
  })
  const span = S.getExtra().span
  const spanBtns = () => h('div', { class: 'seg seg--btns', role: 'group', 'aria-label': 'Which years' },
    ...[['latest', 'Latest year'], ['5yr', 'Five years']].map(([v, t]) => h('button', { type: 'button', class: 'btn btn--small', 'aria-pressed': String(S.getExtra().span === v), text: t, onclick: () => setExtra({ span: v }) })))
  const movesCard = tile({
    title: `Where people move to ${short(name(id))} from, and where they go`, cls: 'span-2 topic-place',
    queries: () => [S.longQuery('moves', span === '5yr' ? 'came_from_5yr' : 'came_from_latest', id, known, 'to_fips'), S.longQuery('moves', span === '5yr' ? 'went_to_5yr' : 'went_to_latest', id, known, 'from_fips')],
    explain: ['Where people who moved here came from, biggest first (IRS tax returns).', 'Where people who left went.'],
    draw: ([inRows, outRows], body) => {
      body.append(spanBtns())
      const two = h('div', { class: 'two-up' })
      body.append(two)
      const col = (title, rows, key, labelKey) => {
        const box = h('div', {}, h('h4', { class: 'mini-title', text: title }))
        two.append(box)
        if (!rows.length) return box.append(h('p', { class: 'state', text: 'Too few movers to report.' }))
        const c = h('div', { class: 'chart' })
        box.append(c)
        return C.bars(c, rows.slice(0, 7).map((r) => ({ label: short(r[labelKey]), value: r.people_moved, id: r[key] })), { horizontal: true, direct: true, format: (v) => C.fmt(R(v)), color: key === 'from_fips' ? '--topic-place' : '--topic-place-2', onPick: (l) => { const r = rows.find((x) => short(x[labelKey]) === l); if (r) openEntity(r[key]) }, label: title })
      }
      col('Came from', inRows, 'from_fips', 'from_label')
      col('Went to', outRows, 'to_fips', 'to_label')
    },
    finding: ([inRows, outRows]) => (inRows[0] && outRows[0] ? (inRows[0].from_fips === outRows[0].to_fips ? ['Its biggest exchange both ways is with ', { b: short(inRows[0].from_label) }, '.'] : ['Most newcomers came from ', { b: short(inRows[0].from_label) }, '. Most leavers went to ', { b: short(outRows[0].to_label) }, '.']) : ''),
    say: (lines, d, results) => {
      const isIn = (results?.[0] || []).some((r) => short(r.from_label) === d?.label)
      return d?.label ? `${C.fmt(R(d.value))} people moved ${isIn ? `here from ${d.label}` : `from here to ${d.label}`}${span === '5yr' ? ' over five years' : ' in the latest year'}. Click to open it.` : null
    },
    terms: ['Net moves'],
    matters: 'People tend to move between places that are alike, so the list hints at where else you might look.',
    method: 'IRS data counts people on tax returns and only pairs of counties with 20 or more returns. Moves from abroad are not in it.',
    source: 'IRS Statistics of Income, county-to-county migration, 2019-2020 to 2023-2024',
    empty: 'Too few people moved in or out to report.',
  })
  const tiesCard = tile({
    title: `Far-off places where people in ${short(name(id))} have Facebook friends`, cls: 'topic-place',
    queries: () => [S.longQuery('friend_ties', 'surprising_ties', id, known)],
    explain: ['Counties more than 100 miles away with the strongest friendship ties for their distance (Meta).'],
    draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 8).map((r) => ({ label: short(r.friend_label), value: r.strength_for_distance, id: r.friend_fips, miles: r.dist_mi })), { horizontal: true, direct: true, format: (v) => `${v.toFixed(1)}×`, color: '--topic-place', onPick: (l) => { const r = rows.find((x) => short(x.friend_label) === l); if (r) openEntity(r.friend_fips) }, label: 'Friendship ties, times the usual for their distance' }),
    read: ([rows]) => { const r = rows[Math.min(2, rows.length - 1)]; return ['These places hold more of its friendships than their distance would suggest. ', { b: short(r.friend_label) }, `, ${R(r.dist_mi)} miles away, has about `, { b: `${r.strength_for_distance.toFixed(1)} times` }, ' as many as is usual that far away.'] },
    finding: ([rows]) => ['Its most surprising friends live in ', { b: short(rows[0].friend_label) }, `, ${R(rows[0].dist_mi)} miles away.`],
    say: (lines, d) => (d?.label ? `${d.label}, ${R(d.miles)} miles away: about ${d.value.toFixed(1)} times as many friendships as its distance would predict. Click to open it.` : null),
    terms: ['Friendship tie'],
    matters: 'Ties like these often follow old moves, colleges and military bases, so they show where people from here already are.',
    limits: 'It counts Facebook friendships only, and only between counties of 10,000 people or more.',
    source: 'Meta Social Connectedness Index, January 2026, via the Humanitarian Data Exchange',
    empty: 'This county is too small for its far-away ties to be read reliably.',
  })
  const likeCard = tile({
    title: `Counties most like ${short(name(id))} in weather, cost and size`, cls: 'span-2',
    queries: () => [S.longQuery('similar_counties', 'most_similar', id, known)],
    explain: ['The 10 counties closest to this one on ten numbers, from climate to home values to disaster losses.'],
    draw: ([rows], body) => body.append(h('ol', { class: 'alike' }, ...rows.map((r) => h('li', {}, h('a', { href: linkTo('county', r.similar_fips), text: r.similar_label }), h('button', { type: 'button', class: 'btn btn--small', 'aria-pressed': String(inCompare(r.similar_fips)), 'aria-label': `Add ${r.similar_label} to compare`, text: inCompare(r.similar_fips) ? '✓' : '+', onclick: (e) => { toggleCompare(r.similar_fips); e.target.textContent = inCompare(r.similar_fips) ? '✓' : '+'; e.target.setAttribute('aria-pressed', String(inCompare(r.similar_fips))) } }))))),
    finding: ([rows]) => ['The most alike is ', { b: rows[0].similar_label }, '.'],
    terms: ['Place among counties'],
    matters: 'If you like this place, these are the next ones to look at.',
    limits: 'Alike on summer and winter temperatures, stickiness, snow, crowding, age, home values, incomes, disaster losses and internet. Not on jobs or culture.',
  })
  return h('div', { class: 'view wrap' },
    ...viewHead(name(id), null, [h('a', { href: linkTo('overview'), text: 'Your matches' }), ` / ${name(id)}`]),
    lede,
    h('p', { class: 'county-actions' },
      h('button', { class: 'btn btn--primary', type: 'button', text: inCompare(id) ? 'Open compare' : 'Add to compare', onclick: () => goCompare(inCompare(id) ? picked : [...picked, id]) }),
      h('a', { class: 'btn', href: linkTo('moves').replace(/\?|$/, (m) => `?c=${id}${m === '?' ? '&' : ''}`), text: 'Who moves in and out' }), ask),
    h('div', { class: 'grid-2' }, fitCard, standCard, climateCard, heatCard, riskCard, costCard, permitCard, placesCard, tiesCard, movesCard, likeCard))
}
const placeWordOf = (t) => ({ 'Big city': 'a big-city county', 'Suburb or small city': 'a county of suburbs and small cities', 'Small town': 'a small-town county', Rural: 'a rural county' })[t] || 'a county'
function standRows(p) {
  const row = (label, pctField, text) => (p[pctField] == null ? null : { id: label, label, a: 50, b: p[pctField], text })
  return [
    row('July high', 'july_high_f_pct', deg(p.july_high_f)),
    row('January low', 'jan_low_f_pct', deg(p.jan_low_f)),
    row('Snow', 'annual_snow_in_pct', `${R(p.annual_snow_in)} in`),
    row('Homes (Census)', 'median_home_value_usd_pct', usdShort(p.median_home_value_usd)),
    row('Household income', 'median_household_income_usd_pct', usdShort(p.median_household_income_usd)),
    row('Age', 'median_age_pct', `half over ${R(p.median_age)}`),
    row('People per sq mi', 'pop_density_per_sqmi_pct', C.fmt(R(p.pop_density_per_sqmi))),
    row('Commute', 'mean_commute_min_pct', `${R(p.mean_commute_min)} min`),
    row('Home internet', 'share_broadband_pct', C.outOf(p.share_broadband)),
    row('Family doctors', 'doctors_per_100k_steadied_pct', `${R(p.doctors_per_100k)} per 100k`),
    p.loss_rate_percentile == null ? null : { id: 'Disaster losses', label: 'Disaster losses', a: 50, b: p.loss_rate_percentile, text: `above ${of100(p.loss_rate_percentile)}` },
  ].filter(Boolean)
}

// ---- Compare ----

function compare() {
  const ids = route.compare
  const chips = h('div', { class: 'chips' },
    ...ids.map((id) => h('span', { class: 'chip' }, name(id),
      h('button', { type: 'button', 'aria-label': `Remove ${name(id)}`, text: '×', onclick: () => { focusNext = '.chip button'; goCompare(ids.filter((x) => x !== id), { toTop: false }) } }))))
  const suggest = h('p', { class: 'suggest' })
  if (!ids.length) query(S.matchQuery('top_matches')).then((rows) => suggest.replaceChildren(
    h('button', { type: 'button', class: 'btn btn--primary', text: 'Compare your top three', onclick: () => goCompare(rows.slice(0, 3).map((r) => r.fips)) })))
  const head = viewHead('Compare', 'Up to four counties side by side, on everything you asked for. Add one with the + on a list, or from its page.')
  if (!ids.length) return h('div', { class: 'view wrap' }, ...head, h('div', { 'data-redraw': 'picks' }, h('p', { class: 'lede', text: 'Nothing picked yet.' }), suggest))
  // The counties' lines are on the climate card, so they wear Climate's two steps, the third and fourth dashed.
  const colours = [['--topic-climate'], ['--topic-climate-2'], ['--topic-climate', true], ['--topic-climate-2', true]]
  return h('div', { class: 'view wrap' }, ...head,
    h('div', { 'data-redraw': 'picks' }, chips),
    h('div', { class: 'grid-2' },
      tile({
        title: 'How each fits what you asked for', cls: 'span-2',
        queries: () => [S.compareFitQuery(ids, known)],
        // The counties in the order they were picked, on every card here.
        explain: ['Each county’s fit on every factor you weighed, for your settings (match -> county_fit).'],
        draw: ([rows], body) => {
          const fs = S.FACTORS.filter((f) => weightOf(f) > 0)
          rows = byPick(rows)
          const cells = rows.flatMap((r) => fs.map((f) => ({ row: FACT[f].name, col: short(r.county_label), value: fitOf(r, f) ?? null }))).filter((c) => c.value !== null)
          const byLabel = new Map(rows.map((r) => [short(r.county_label), r.fips]))
          return C.heatmap(chartBox(body), fs.map((f) => FACT[f].name), rows.map((r) => short(r.county_label)), cells, { format: (v) => String(R(v)), onPick: (row, col) => byLabel.has(col) && openEntity(byLabel.get(col)), label: 'Fit on each factor' })
        },
        read: ([rows]) => { const r = rows[rows.length - 1]; return ['Stronger squares fit you better. Overall, ', { b: short(r.county_label) }, ' scores ', { b: String(R(r.ranking_score)) }, ' out of 100.'] },
        finding: ([rows]) => [{ b: short(rows[0].county_label) }, ' fits you best of these, at ', { b: String(R(rows[0].ranking_score)) }, '.'],
        say: (lines) => { const [row, col] = String(lines[0]).split(/ · | — |, /); return `${col || ''} ${row ? `on ${lc(row)}` : ''}: a fit of ${String(lines.at(-1)).replace(/^.*: /, '')} out of 100. Click to open the county.`.trim() },
        terms: ['Fit', 'Match score'],
        matters: 'It shows exactly where one place beats another for you.',
        limits: 'A blank square is no data. Only factors you said matter are shown.',
      }),
      tile({
        title: 'The numbers behind it', cls: 'span-2',
        queries: () => [S.compareProfileQuery(ids, known)],
        explain: ['Each county’s own numbers (county -> profile).'],
        draw: ([rows], body) => body.append(compareTable(byPick(rows))),
        finding: ([rows]) => { const hot = [...rows].sort((a, b) => b.july_high_f - a.july_high_f)[0]; return [{ b: short(hot.county_label) }, ' has the hottest summers here, with July highs of ', { b: deg(hot.july_high_f) }, '.'] },
        terms: ['Typical home value', 'Disaster losses for its size'],
        limits: 'Rent comes from the Census survey of 2020 to 2024. The typical home is Zillow’s latest month.',
      }),
      tile({
        title: 'Their years side by side', cls: 'span-2 topic-climate',
        queries: () => [S.compareClimateQuery(ids, known)],
        explain: ['Normal high for each month, 1991 to 2020, for each county.'],
        draw: ([rows], body) => {
          const months = [...new Set(rows.map((r) => r.month_name))]
          const fipsOrder = ids.filter((id) => rows.some((r) => r.fips === id))
          return C.lines(chartBox(body), months, fipsOrder.map((id, i) => ({ name: short(name(id)), values: rows.filter((r) => r.fips === id).map((r) => r.high_f), color: colours[i][0], dashed: colours[i][1] })), { format: (v) => `${R(v)}°F`, beginAtZero: false, label: 'Normal daily high by month' })
        },
        say: (lines) => `${lines[0]}: ${lines.slice(1).map((l) => l.replace(': ', ' reaches ')).join(', ')} on a normal day.`,
        terms: ['Normal'],
        limits: 'County-wide averages: a county with mountains and valleys has one line for both.',
        source: 'NOAA NCEI, nClimDiv, 1991-2020 normals',
      })))
}
const byPick = (rows) => route.compare.map((id) => rows.find((r) => r.fips === id)).filter(Boolean)
function compareTable(rows) {
  const lines = [
    ['Kind of place', (r) => r.place_type, 'topic-place'],
    ['People', (r) => people(r.population), 'topic-place'],
    ['July high', (r) => deg(r.july_high_f), 'topic-climate'],
    ['January low', (r) => deg(r.jan_low_f), 'topic-climate'],
    ['Snow a year', (r) => (r.annual_snow_in == null ? ND : `${R(r.annual_snow_in)} in`), 'topic-climate'],
    ['More days over 95°F by mid-century', (r) => (r.hot_days_95f_added == null ? 'no data' : `+${R(r.hot_days_95f_added)}`), 'topic-climate'],
    ['Typical home (Zillow)', (r) => (r.zillow_value_usd ? usdShort(r.zillow_value_usd) : 'no data'), 'topic-cost'],
    ['Rent a month', (r) => dollars(r.median_gross_rent_usd), 'topic-cost'],
    ['Property tax on a $100,000 home', (r) => (r.property_tax_rate == null ? ND : `$${C.fmt(R(r.property_tax_rate * 100000))} a year`), 'topic-cost'],
    ['Half the people are older than', (r) => (r.median_age == null ? ND : String(R(r.median_age))), 'topic-place'],
    ['Disaster losses for its size, out of 100', (r) => (r.loss_rate_percentile == null ? ND : String(R(r.loss_rate_percentile))), 'topic-safety'],
    ['Homes online', (r) => C.outOf(r.share_broadband), 'topic-daily'],
    ['Commute', (r) => `${R(r.mean_commute_min)} min`, 'topic-daily'],
    ['Big airport', (r) => `${R(r.dist_airport_mi)} miles`, 'topic-daily'],
    ['National Park', (r) => `${R(r.dist_national_park_mi)} miles`, 'topic-daily'],
  ]
  return h('div', { class: 'table-wrap' }, h('table', { class: 'compare-table' },
    h('thead', {}, h('tr', {}, h('th', { text: '' }), ...rows.map((r) => h('th', {}, h('a', { href: linkTo('county', r.fips), text: short(r.county_label) }))))),
    h('tbody', {}, ...lines.map(([label, f, topic]) => h('tr', {}, h('th', { scope: 'row', class: topic, text: label }), ...rows.map((r) => h('td', { text: f(r) })))))))
}

// ---- Mid-century ----

function future() {
  const qTop = S.matchQuery('top_matches')
  const lede = h('p', { class: 'lede', 'data-redraw': 'lede' })
  query(qTop).then(([t]) => t && lede.replaceChildren(...prose(['Summers are getting hotter almost everywhere. By mid-century your best match, ', { b: t.county_label }, ', gains about ', { b: String(R(t.hot_days_95f_added ?? 0)) }, ' days over 95°F a year.'])))
  return h('div', { class: 'view wrap' }, ...viewHead('How much hotter each county gets by 2050', null), lede,
    h('div', { class: 'grid-2' },
      tile({
        title: 'How many more hot days each county gets', cls: 'span-2 topic-climate',
        queries: () => [S.layerQuery('hot_days_95f_added', S.DEFAULT_SCOPE, known)],
        explain: ['For every county, days a year over 95°F by mid-century minus the same models’ 1991-2020, on the middle emissions path.'],
        draw: ([rows], body) => topoReady().then((topo) => C.choropleth(chartBox(body, 'map'), topo, new Map(rows.filter((r) => r.value != null).map((r) => [r.fips, r.value])), {
          object: 'counties', borders: 'states', key: (f) => f.id, legendTitle: 'More days over 95°F a year', format: (v) => `+${R(v)} days`, legendFormat: (v) => String(R(v)), onPick: openEntity, label: 'Map of added hot days by county' })),
        read: ([rows]) => { const r = rows.find((x) => x.fips === '17031') || rows[0]; return ['Counties in stronger colours gain more hot days. ', { b: short(r.county_label) }, ' gains about ', { b: String(R(r.value)) }, ' a year.'] },
        finding: ([rows]) => { const top = [...rows].filter((r) => r.value != null).sort((a, b) => b.value - a.value)[0]; return ['The most is in ', { b: short(top.county_label) }, ', about ', { b: String(R(top.value)) }, ' more days a year.'] },
        say: (lines, d, results) => { const r = (results?.[0] || []).find((x) => x.fips === lines[0]); return r && r.value != null ? `${r.county_label}: about ${R(r.value)} more days over 95°F a year by mid-century.` : 'No climate model data for this county.' },
        terms: ['Hot day', 'Mid-century', 'Climate models'],
        matters: 'Heat is the change most places will feel first.',
        method: 'Alaska and Hawaii are not in these projections. Climate models differ from one another, so treat a county’s number as rough and compare the shades.',
        source: 'NOAA Climate Resilience Information System, LOCA2 CMIP6 projections, CC BY 4.0',
      }),
      tile({
        title: 'Hot days in your top counties, in recent decades and around 2050', cls: 'span-2 topic-climate',
        queries: () => [qTop],
        explain: ['Your top matches (match -> top_matches), then each one’s days over 95°F a year by the models for 1991-2020 and 2040-2069 (heat_future).'],
        draw: ([rows], body) => {
          const top = rows.slice(0, 8)
          return query(S.heatThenNowQuery(top.map((r) => r.fips), known)).then((heat) => {
            const byId = new Map(heat.map((x) => [x.fips, x]))
            const data = top.filter((r) => byId.has(r.fips)).map((r) => ({ id: r.fips, label: short(r.county_label), a: byId.get(r.fips).days_now, b: byId.get(r.fips).days_mid, add: r.hot_days_95f_added }))
              .sort((x, y) => (y.add ?? 0) - (x.add ?? 0))
            body.__heat = data
            return C.arrows(chartBox(body), data, { aName: '1991 to 2020', bName: 'Around 2050', format: (v) => String(R(v)), change: (r) => `+${R(r.add)}`, onPick: openEntity, label: 'Days over 95°F a year' })
          })
        },
        read: ([rows]) => { const r = rows[Math.min(3, rows.length - 1)]; return ['Each arrow runs from the models’ past to mid-century. ', { b: short(r.county_label) }, ' gains about ', { b: String(R(r.hot_days_95f_added ?? 0)) }, ' days over 95°F.'] },
        finding: ([rows]) => { const worst = [...rows.slice(0, 8)].sort((a, b) => (b.hot_days_95f_added ?? 0) - (a.hot_days_95f_added ?? 0))[0]; return ['Of your top eight, ', { b: short(worst.county_label) }, ' heats up most, by about ', { b: String(R(worst.hot_days_95f_added ?? 0)) }, ' days.'] },
        say: (lines, d) => (d?.label ? `${d.label}: about ${R(d.a)} days over 95°F a year in the models’ past, about ${R(d.b)} by mid-century. Click to open it.` : null),
        terms: ['Hot day', 'Mid-century', 'Climate models'],
        matters: 'If heat bothers you, say it matters a lot on the first page, Your matches and the list changes.',
        limits: 'Both ends are the models’ own counts, which run hotter than recorded weather. Only the change between them is meant to be read.',
        source: 'NOAA Climate Resilience Information System, LOCA2 CMIP6 projections, CC BY 4.0',
      }),
      tile({
        title: 'The largest counties that heat up most by 2050', cls: 'span-2 topic-climate',
        sub: 'Counties of 100,000 people or more.',
        queries: () => [S.heatGainersQuery()],
        explain: ['Counties of 100,000 people or more with the most added days over 95°F by mid-century.'],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.fips, name: r.county_label, value: r.hot_days_95f_added })), { valueLabel: 'More hot days a year', format: (v) => `+${R(v)}`, limit: 10, onOpen: openEntity, href: (id) => linkTo('county', id), inCompare, onCompare: toggleCompare }),
        finding: ([rows]) => [{ b: short(rows[0].county_label) }, ' adds the most, about ', { b: String(R(rows[0].hot_days_95f_added)) }, ' days a year.'],
        terms: ['Hot day', 'Mid-century'],
        limits: 'Only counties of 100,000 people or more, so a handful of tiny counties do not crowd the list.',
        source: 'NOAA Climate Resilience Information System, LOCA2 CMIP6 projections, CC BY 4.0',
      })))
}

// ---- Moves ----

function moves() {
  const c = S.getExtra().c
  if (!c) {
    // No county chosen: start from the reader's best match.
    query(S.matchQuery('top_matches')).then(([t]) => { if (t) bestFips = t.fips; if (t && route.view === 'moves' && !S.getExtra().c) { S.setExtra({ c: t.fips }, known); go(route, scope, { push: false, toTop: false }) } })
  }
  const span = S.getExtra().span
  const chosen = c ? name(c) : 'your best match'
  const pick = h('div', { class: 'find-pick', role: 'search' },
    h('label', { for: 'pick-county', text: 'Pick a county' }),
    h('input', { id: 'pick-county', type: 'search', placeholder: 'Type a county name', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'pick-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'pick-list', role: 'listbox', hidden: true }))
  wireSearch($('input', pick), $('ul', pick), (id) => setExtra({ c: id }))
  const spanBtns = h('div', { class: 'seg seg--btns', role: 'group', 'aria-label': 'Which years', 'data-redraw': 'span' },
    ...[['latest', 'Latest year'], ['5yr', 'Five years']].map(([v, t]) => h('button', { type: 'button', class: 'btn btn--small', 'aria-pressed': String(span === v), text: t, onclick: () => setExtra({ span: v }) })))
  const qG = 'run: county -> biggest_gainers'
  const qL = 'run: county -> biggest_losers'
  const chosenCards = !c ? [] : [
    tile({
      title: 'Where newcomers came from', cls: 'topic-place',
      queries: () => [S.longQuery('moves', span === '5yr' ? 'came_from_5yr' : 'came_from_latest', c, known, 'to_fips')],
      explain: ['Where people who moved to the chosen county came from, biggest first (IRS).'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 10).map((r) => ({ label: short(r.from_label), value: r.people_moved, id: r.from_fips })), { horizontal: true, direct: true, format: (v) => C.fmt(R(v)), color: '--topic-place', onPick: (l) => { const r = rows.find((x) => short(x.from_label) === l); if (r) openEntity(r.from_fips) }, label: 'People who moved in, by where they came from' }),
      finding: ([rows]) => ['Most came from ', { b: short(rows[0].from_label) }, '.'],
      say: (lines, d) => (d?.label ? `${C.fmt(R(d.value))} people moved from ${d.label} to ${short(chosen)}${span === '5yr' ? ' over five years' : ' in the latest year'}. Click to open ${d.label}.` : null),
      terms: ['Net moves'],
      limits: 'Only pairs of counties with 20 or more tax returns are reported, so small flows are missing.',
      source: 'IRS Statistics of Income, county-to-county migration',
      empty: 'Too few people moved here from any one county to report.',
    }),
    tile({
      title: 'Where leavers went', cls: 'topic-place',
      queries: () => [S.longQuery('moves', span === '5yr' ? 'went_to_5yr' : 'went_to_latest', c, known, 'from_fips')],
      explain: ['Where people who left the chosen county went, biggest first (IRS).'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 10).map((r) => ({ label: short(r.to_label), value: r.people_moved, id: r.to_fips })), { horizontal: true, direct: true, format: (v) => C.fmt(R(v)), color: '--topic-place-2', onPick: (l) => { const r = rows.find((x) => short(x.to_label) === l); if (r) openEntity(r.to_fips) }, label: 'People who moved out, by where they went' }),
      finding: ([rows]) => ['The most went to ', { b: short(rows[0].to_label) }, '.'],
      say: (lines, d) => (d?.label ? `${C.fmt(R(d.value))} people moved from ${short(chosen)} to ${d.label}${span === '5yr' ? ' over five years' : ' in the latest year'}. Click to open ${d.label}.` : null),
      terms: ['Net moves'],
      limits: 'Only pairs of counties with 20 or more tax returns are reported.',
      source: 'IRS Statistics of Income, county-to-county migration',
      empty: 'Too few people left for any one county to report.',
    }),
    tile({
      title: 'Moving in and out, year by year', cls: 'topic-place',
      queries: () => [S.longQuery('move_totals', 'moves_by_year', c, known)],
      explain: ['People who moved in from and out to other US counties, each year span (IRS).'],
      draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => r.year_span.replace('-', ' to ')), [{ name: 'Moved in', values: rows.map((r) => r.moved_in), color: '--topic-place' }, { name: 'Moved out', values: rows.map((r) => r.moved_out), color: '--topic-place-2' }], { format: (v) => C.fmt(R(v)), beginAtZero: false, label: 'People moving in and out a year' }),
      finding: ([rows]) => { const r = rows.at(-1); return ['In the latest year, ', r.net_moved >= 0 ? 'arrivals beat departures by ' : 'departures beat arrivals by ', { b: C.fmt(Math.abs(r.net_moved)) }, '.'] },
      say: (lines) => `From ${lines[0]}: ${lines.slice(1).map((l) => l.replace(': ', ' ')).join(', ')} people.`.replace(/Moved in/, 'moved in').replace(/Moved out/, 'moved out'),
      terms: ['Net moves'],
      method: 'Moves from abroad are not counted, so a big city can look as if it is shrinking when it is not.',
      source: 'IRS Statistics of Income, county-to-county migration',
      empty: 'No yearly totals are reported for this county.',
    }),
    tile({
      title: 'Where people from here are most likely to have a Facebook friend', cls: 'topic-place',
      queries: () => [S.longQuery('friend_ties', 'top_ties', c, known)],
      explain: ['The chosen county’s 15 strongest friendship ties to other counties (Meta).'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.slice(0, 10).map((r) => ({ label: short(r.friend_label), value: r.scaled_sci, id: r.friend_fips, miles: r.dist_mi, rank: r.tie_rank })), { horizontal: true, direct: true, format: () => '', color: '--topic-place', onPick: (l) => { const r = rows.find((x) => short(x.friend_label) === l); if (r) openEntity(r.friend_fips) }, label: 'Friendship ties, by how likely two people are friends' }),
      read: ([rows]) => { const r = rows[Math.min(4, rows.length - 1)]; return ['These are the counties where someone from here is most likely to have a friend. The bars have no unit, so read the order and the gaps. ', { b: short(r.friend_label) }, ` is ${R(r.dist_mi)} miles away.`] },
      finding: ([rows]) => ['The strongest friendships are with ', { b: short(rows[0].friend_label) }, `, ${R(rows[0].dist_mi)} miles away.`],
      say: (lines, d) => (d?.label ? `${d.label}, ${R(d.miles)} miles away, is tie number ${d.rank} for people from ${short(chosen)}. Click to open it.` : null),
      terms: ['Friendship tie'],
      matters: 'Friends and family are where people move next, and where movers already have someone.',
      method: 'Facebook users only. Neighbours always rank high, so a name from far away, when there is one, says the most.',
      source: 'Meta Social Connectedness Index, January 2026, via the Humanitarian Data Exchange',
    }),
  ]
  return h('div', { class: 'view wrap' },
    ...viewHead('Who is moving where', 'People move to places they know. Start with the counties gaining and losing the most, then follow one county’s movers.'),
    h('div', { class: 'grid-2' },
      tile({
        title: 'Counties gaining and losing people', cls: 'span-2',
        queries: () => [qG, qL],
        explain: ['Counties of 20,000 people or more gaining the most from moves within the US in the latest year, per 1,000 residents.', 'The same, losing the most.'],
        // On a phone the bars cut the names off before the state and carry no numbers, so the same rows are a list.
        draw: ([g, l], body) => (compact()
          ? C.rankTable(body, [...g.slice(0, 5), ...l.slice(0, 5).reverse()].map((r) => ({ id: r.fips, name: short(r.county_label), value: r.net_migration_per_1k })), {
            valueLabel: 'Moves, per 1,000 people', format: (v) => signed(v), limit: 10, onOpen: (id) => setExtra({ c: S.getExtra().c === id ? bestFips : id }) })
          : C.divergingBars(chartBox(body), [...g.slice(0, 10), ...l.slice(0, 10).reverse()].map((r) => ({ id: r.fips, label: short(r.county_label), value: r.net_migration_per_1k })), {
            format: (v) => `${signed(v)} per 1,000`, onPick: (id) => setExtra({ c: S.getExtra().c === id ? bestFips : id }), selected: c, label: 'Net moves per 1,000 people' })),
        read: ([g]) => { const r = g[4] || g[0]; return [compact() ? 'The first five gained the most people from moves, and the last five lost the most. ' : 'Bars right of the line gained people, bars left lost them. ', { b: short(r.county_label) }, ' gained ', { b: r.net_migration_per_1k.toFixed(1) }, ' people per 1,000.'] },
        finding: ([g, l]) => [{ b: short(g[0].county_label) }, ' grew fastest from moves. ', { b: short(l[0].county_label) }, ' lost the most.'],
        say: (lines, d, results) => { const r = [...(results?.[0] || []), ...(results?.[1] || [])].find((x) => x.fips === d?.id); return r ? `${r.county_label}: ${r.net_migration_latest >= 0 ? 'gained' : 'lost'} ${C.fmt(Math.abs(r.net_migration_latest))} people to moves last year, ${Math.abs(r.net_migration_per_1k).toFixed(1)} for every 1,000 who live there.` : null },
        sub: 'Click a county to follow its movers below.',
        terms: ['Net moves'],
        matters: 'Where people are heading shows which places are filling up, and often where prices will rise.',
        limits: 'Counties under 20,000 people are left out, since a few families swing their numbers. Moves from abroad are not counted.',
        source: 'IRS Statistics of Income, county-to-county migration, 2023-2024',
      })),
    h('div', { class: 'moves-pick', 'data-redraw': 'pick' }, h('h2', { class: 'moves-pick__title' }, 'Moves in and out of ', h('strong', { text: chosen })), pick, spanBtns),
    h('div', { class: 'grid-2' }, ...chosenCards))
}

// ---- Explore ----

const LAYERS = {
  july_high_f: { name: 'July highs', fmt: deg, topic: 'topic-climate' },
  jan_low_f: { name: 'January lows', fmt: deg, topic: 'topic-climate' },
  july_dewpoint_f: { name: 'Summer stickiness (dew point)', fmt: deg, terms: ['Dew point'], topic: 'topic-climate' },
  annual_snow_in: { name: 'Snow a year', fmt: (v) => (v == null ? ND : `${R(v)} in`), topic: 'topic-climate' },
  hot_days_95f_added: { name: 'Hot days added by mid-century', fmt: (v) => `+${R(v)} days`, terms: ['Hot day', 'Mid-century'], topic: 'topic-climate' },
  median_home_value_usd: { name: 'Home values', fmt: usdShort, topic: 'topic-cost' },
  median_gross_rent_usd: { name: 'Rent a month', fmt: dollars, topic: 'topic-cost' },
  property_tax_rate: { name: 'Property tax on a $100,000 home', fmt: (v) => (v == null ? ND : `$${C.fmt(R(v * 100000))}`), topic: 'topic-cost' },
  median_age: { name: 'Age (half are older than)', fmt: (v) => String(R(v)), topic: 'topic-place' },
  pop_density_per_sqmi: { name: 'People per square mile', fmt: (v) => C.fmt(R(v)), topic: 'topic-place' },
  net_migration_per_1k_yearly: { name: 'Net moves a year, per 1,000 people', fmt: (v) => signed(v), terms: ['Net moves'], topic: 'topic-place' },
  loss_rate_percentile: { name: 'Disaster losses for its size', fmt: (v) => `${R(v)} of 100`, terms: ['Disaster losses for its size'], topic: 'topic-safety' },
  doctors_per_100k_steadied: { name: 'Family doctors per 100,000 people', fmt: (v) => String(R(v)), topic: 'topic-safety' },
  share_broadband: { name: 'Homes with internet', fmt: (v) => C.outOf(v), topic: 'topic-daily' },
  mean_commute_min: { name: 'Commute, minutes', fmt: (v) => `${R(v)} min`, topic: 'topic-daily' },
  dist_airport_mi: { name: 'Miles to a big airport', fmt: (v) => `${R(v)} mi`, topic: 'topic-daily' },
  dist_national_park_mi: { name: 'Miles to a National Park', fmt: (v) => `${R(v)} mi`, topic: 'topic-daily' },
}
const TRADE = [
  ['doctors', 'Family doctors per person', 'doctors_per_100k_steadied'],
  ['internet', 'Homes with internet', 'share_broadband'],
  ['airport', 'Closeness to a big airport', 'dist_airport_mi'],
  ['income', 'Household income', null],
  ['heat', 'July heat', 'july_high_f'],
  ['moving_in', 'People moving in', 'net_migration_per_1k_yearly'],
]

function explore() {
  const layer = S.getExtra().layer
  const L = LAYERS[layer]
  const picker = h('label', { class: 'layer-pick', 'data-redraw': 'layer' }, h('span', { text: 'Show' }),
    h('select', { 'aria-label': 'Factor to map', onchange: (e) => setExtra({ layer: e.target.value }) },
      ...Object.entries(LAYERS).map(([k, l]) => h('option', { value: k, text: l.name, selected: k === layer ? true : null }))),
    h('span', { class: `layer-topic ${L.topic}`, text: GROUPS.find(([, , t]) => t === L.topic)[0] }))
  return h('div', { class: 'view wrap' },
    ...viewHead('Map one thing across every county', 'Pick one thing, such as July heat or home prices, and see it for every county. The filters above narrow it to one state, or to cities, suburbs, small towns or rural counties.'),
    h('section', { class: 'section' },
      h('div', { class: 'section__head' }, h('h2', { text: 'Pick what to map' }), h('p', { text: 'Click a county to narrow everything to its state.' })),
      picker,
      h('div', { class: 'grid-2' },
        tile({
          title: 'Every county, coloured by what you picked', cls: `span-2 ${L.topic}`,
          queries: () => [S.layerQuery(layer, scope, known)],
          explain: [`${L.name} for every county in scope (county source).`],
          draw: ([rows], body) => topoReady().then((topo) => C.choropleth(chartBox(body, 'map'), topo, new Map(rows.filter((r) => r.value != null).map((r) => [r.fips, r.value])), {
            object: 'counties', borders: 'states', key: (f) => f.id, legendTitle: L.name, format: L.fmt, legendFormat: L.fmt,
            onPick: (fips) => toggleScope('state', known.stateOf.get(fips)), label: `Map of ${L.name.toLowerCase()} by county` })),
          read: ([rows]) => { const r = rows.find((x) => x.fips === '17031') || rows[Math.floor(rows.length / 2)]; return ['Counties in stronger colours have more. ', { b: short(r.county_label) }, ' has ', { b: L.fmt(r.value) }, '.'] },
          finding: ([rows]) => { const v = rows.filter((r) => r.value != null).sort((a, b) => b.value - a.value); return v.length ? ['Highest: ', { b: short(v[0].county_label) }, ', at ', { b: L.fmt(v[0].value) }, '. Lowest: ', { b: short(v.at(-1).county_label) }, ', at ', { b: L.fmt(v.at(-1).value) }, '.'] : '' },
          say: (lines, d, results) => { const r = (results?.[0] || []).find((x) => x.fips === lines[0]); return r && r.value != null ? `${r.county_label}: ${lc(L.name)} ${L.fmt(r.value)}. Click to narrow to its state.` : 'No data for this county.' },
          terms: ['County', ...(L.terms || [])],
          matters: 'Patterns that cross state lines show up here, like the cool Pacific coast or the dry West.',
          limits: 'Colours split the counties shown into five equal groups. Each county counts once, whatever its size.',
        }),
        tile({
          title: 'Cities, suburbs, small towns and rural counties compared', cls: L.topic,
          queries: () => [S.layerByTypeQuery(layer, scope, known)],
          explain: [`The average of ${L.name.toLowerCase()} over the counties of each kind, in scope (ignores the kind-of-place filter).`],
          draw: ([rows], body) => C.bars(chartBox(body), known.type.map((t) => rows.find((r) => r.place_type === t)).filter((r) => r && r.avg_value != null).map((r) => ({ label: r.place_type, value: r.avg_value })), { horizontal: true, direct: true, format: L.fmt, selected: scope.type, onPick: (t) => toggleScope('type', t), color: `--${L.topic}`, label: `${L.name} by kind of place` }),
          finding: ([rows]) => { const v = rows.filter((r) => r.avg_value != null).sort((a, b) => b.avg_value - a.avg_value); return [{ b: v[0].place_type }, ' counties have the most, ', { b: L.fmt(v[0].avg_value) }, ' on average.'] },
          say: (lines, d, results) => { const r = (results?.[0] || []).find((x) => x.place_type === d?.label); return r ? `${r.place_type}: ${L.fmt(r.avg_value)} on average over ${C.fmt(r.counties)} counties. Click to show only these.` : null },
          terms: ['County'],
          matters: 'It shows what changes as you move from city to countryside.',
          limits: 'An average of counties, not of people. It ignores the kind-of-place filter, so you can compare.',
          sub: 'Click a bar to show only that kind of place.',
        }),
        tile({
          title: 'The states compared on what you picked', cls: L.topic,
          queries: () => [S.layerByStateQuery(layer, scope, known)],
          explain: [`The average of ${L.name.toLowerCase()} over each state’s counties, in scope (ignores the state filter).`],
          draw: ([rows], body) => C.rankTable(body, rows.filter((r) => r.avg_value != null).map((r) => ({ id: r.state_name, name: r.state_name, sub: `${C.fmt(r.counties)} counties`, value: r.avg_value })), { valueLabel: L.name, format: L.fmt, limit: 6, selected: scope.state, onOpen: (s) => toggleScope('state', s) }),
          finding: ([rows]) => [{ b: rows[0].state_name }, ' ranks first, at ', { b: L.fmt(rows[0].avg_value) }, '.'],
          terms: ['County'],
          limits: 'An average of a state’s counties, so a state with many small counties is pulled toward them.',
          sub: 'Click a state to narrow to it.',
        }),
        tile({
          title: 'The top counties for what you picked', cls: `span-2 ${L.topic}`,
          queries: () => [S.layerTopQuery(layer, scope, known)],
          explain: [`The 15 counties of 10,000 people or more with the most ${L.name.toLowerCase()}, in scope.`],
          draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.fips, name: r.county_label, sub: `${people(r.population)} people`, value: r.value })), { valueLabel: L.name, format: L.fmt, limit: 8, onOpen: openEntity, href: (id) => linkTo('county', id), inCompare, onCompare: toggleCompare }),
          finding: ([rows]) => [{ b: rows[0].county_label }, ' tops the list.'],
          terms: ['County'],
          limits: 'Counties under 10,000 people are left out, so one small place with an odd number does not lead.',
        }))),
    h('section', { class: 'section' },
      h('div', { class: 'section__head' }, h('h2', { text: 'What you give up for a cheaper home' }), h('p', { text: 'Counties split into five groups by home value, from cheapest to priciest.' })),
      h('div', { class: 'grid-2' },
        tile({
          title: 'Cheap homes, fewer doctors and less internet', cls: 'span-2 topic-cost',
          queries: () => [S.tradeoffQuery(scope, known)],
          explain: ['For the cheapest and the priciest fifth of counties by home value, where they sit among all counties on each number, averaged.'],
          draw: ([rows], body) => {
            const lo = rows[0]
            const hi = rows.at(-1)
            return C.dumbbell(chartBox(body), TRADE.map(([k, label, lay]) => ({ id: k, label, a: lo[k], b: hi[k], lay })), {
              aName: 'Cheapest fifth', bName: 'Priciest fifth', aColor: '--topic-cost', bColor: '--topic-cost-2', format: (v) => String(R(v)), diff: () => '',
              selected: TRADE.find(([, , lay]) => lay === layer)?.[0] ?? null,
              onPick: (k) => { const lay = TRADE.find(([id]) => id === k)?.[2]; if (lay) setExtra({ layer: lay === layer ? null : lay }) }, label: 'Place among counties' })
          },
          read: ([rows]) => ['A dot is a place in line among all counties, from 0 for the lowest to 100 for the highest. On income, the cheapest fifth stands at ', { b: String(R(rows[0].income)) }, ' and the priciest at ', { b: String(R(rows.at(-1).income)) }, '. The shaded row is the one on the map above.'],
          finding: ([rows]) => ['The cheapest fifth sits at ', { b: String(R(rows[0].doctors)) }, ' for family doctors and ', { b: String(R(rows[0].internet)) }, ' for home internet. The priciest fifth sits at ', { b: String(R(rows.at(-1).doctors)) }, ' for doctors and ', { b: String(R(rows.at(-1).internet)) }, ' for internet.'],
          say: (lines, d) => (d?.label ? `${d.label}: the cheapest fifth of counties averages ${R(d.a)} on a scale of 0 to 100 among counties, the priciest ${R(d.b)}.${d.lay ? ' Click to map it.' : ''}` : null),
          terms: ['Place among counties'],
          matters: 'A low price often means a longer drive to a doctor or an airport. It helps to know what you are trading.',
          method: 'These are averages over counties, so they hide many cheap counties that do well. The list below names some.',
        }),
        tile({
          title: 'Cheap homes that still have doctors and internet', cls: 'span-2 topic-cost',
          sub: 'Counties of 20,000 people or more where homes cost less than in 6 of 10 counties, and doctors and home internet are better than in most. The biggest come first.',
          queries: () => [S.exceptionsQuery(scope, known)],
          explain: ['Counties of 20,000+ people in the cheaper two fifths by home value that are in the top 30 in 100 for family doctors and the top 40 in 100 for home internet, largest first.'],
          draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.fips, name: r.county_label, sub: `${R(r.doctors_per_100k)} family doctors per 100,000 · ${C.outOf(r.share_broadband)} homes online`, value: r.median_home_value_usd })), { valueLabel: 'Home value', format: usdShort, limit: 10, onOpen: openEntity, href: (id) => linkTo('county', id), inCompare, onCompare: toggleCompare }),
          finding: ([rows]) => ['The one with the most people is ', { b: rows[0].county_label }, '.'],
          terms: ['Place among counties'],
          limits: 'The cut-offs are this app’s choice. Home values are the Census survey of 2020 to 2024.',
          empty: 'No county in this filter is both cheap and well served.',
        }))))
}

// ---- About ----

function about() {
  const src = (title, credit, terms, use) => h('div', { class: 'source' }, h('h3', { text: title }), h('p', { text: credit }), terms && h('p', { class: 'source__terms', text: terms }), use && h('p', { class: 'source__use', text: use }))
  return h('div', { class: 'view wrap' }, ...viewHead('About the data', 'Where every number comes from, how the score is made, and what it cannot tell you.'),
    h('section', { class: 'prose' },
      h('h2', { text: 'How the score is made' }),
      h('p', { text: 'You say what you want and how much each thing matters. For every county, each thing gets a fit from 0 to 100. A summer high within 2°F of yours is a perfect 100, and each degree beyond takes 8 points off. Homes at or under your budget score 100, and each 1% over takes 2 points off. Many factors are simply where the county sits among all counties, such as doctors per person or home internet.' }),
      h('p', { text: 'The match score is the average of those fits, each counted as much as you said it matters. No counts for nothing, some counts half, and a lot counts in full. When something was never measured in a county, it counts as an average 50 there, so a county is neither lifted nor sunk by what nobody measured.' }),
      h('p', { text: 'Disaster risk uses FEMA’s estimate of yearly losses as a share of what is there, so a big county is not marked down for being big. Every rule is written down in the app’s data model. Inside Credible, the AI assistant can read it and explain any county’s score.' })),
    h('section', { class: 'prose' }, h('h2', { text: 'Sources and credits' })),
    h('div', { class: 'sources' },
      src('People, homes, income, commutes, internet', 'Source: U.S. Census Bureau, American Community Survey 2020-2024 5-year estimates.', 'A work of the US government.', 'Population, age, density, rent and home value, property tax, income, commute, remote work, broadband.'),
      src('Kinds of place', 'Source: USDA Economic Research Service, Rural-Urban Continuum Codes 2023.', 'A work of the US government.', 'City or country. This app’s own rule: a big city is a county that has a million people of its own, or 100,000 of its own living 1,000 or more to the square mile, and that sits in a large metro area. A suburb or small city is another metro county with 100,000 people, or with 150 or more to the square mile. A small town is any other county with a town in it. The rest is rural.'),
      src('Climate averages', 'Climate averages 1991-2020: NOAA NCEI, Monthly U.S. Climate Divisional Database (nClimDiv), doi:10.7289/V5M32STR. Snowfall: NOAA NCEI, U.S. Climate Normals 1991-2020, station normals.', 'US government works, with NOAA’s usual no-warranty disclaimer.', 'Summer highs, winter lows, rain and snow.'),
      src('Summer stickiness', 'July dew point: PRISM Group, Oregon State University, https://prism.oregonstate.edu, accessed 18 Dec 2026.', 'PRISM data “may be freely reproduced and distributed” with its name, address and date of access.', 'How muggy July is.'),
      src('Future heat', 'U.S. Federal Government, 2024: Climate Resilience Information System. [Online] https://cris.climate.gov. Accessed 18 Dec 2026. LOCA2 CMIP6 projections, 5th National Climate Assessment.', 'Licensed under Creative Commons Attribution 4.0 (CC BY 4.0).', 'Hot days and warm nights now and by mid-century.'),
      src('Natural disasters', 'Federal Emergency Management Agency (FEMA), National Risk Index Dataset: National Risk Index Counties, December 2025 release (v1.20). Retrieved December 18, 2026.', 'This product uses the Federal Emergency Management Agency’s National Risk Index dataset API or downloadable datasets but is not endorsed by FEMA. The Federal Government or FEMA cannot vouch for the data or analyses derived from these data after the data have been retrieved from the Agency\'s website(s).', 'Disaster losses for each county’s size, and each hazard’s expected yearly loss.'),
      src('Air quality', 'Air quality: U.S. EPA AirData, annual AQI by county, 2023 to 2025.', 'A work of the US government. About a third of counties have a monitor.', 'Unhealthy air days.'),
      src('Doctors', 'Health Resources and Services Administration. (2026). Area Health Resources Files: Physician data from the American Medical Association [Data set]. https://data.hrsa.gov/data/download?data=AHRF', 'HRSA notes that AMA data are subject to copyright restrictions.', 'Family doctors per person.'),
      src('Home values and rents', 'Home values and rents: Zillow Home Value Index and Zillow Observed Rent Index, Zillow Economic Research.', '“Proper and clear attribution of all data to Zillow is required.” Zillow’s public data is free for public use under its Terms of Use.', 'Typical home values and their trend.'),
      src('New homes', 'Building permits: U.S. Census Bureau, Building Permits Survey.', 'A work of the US government.', 'Homes approved each month and year.'),
      src('Moves', 'Source: IRS Statistics of Income, county-to-county migration data, 2019-2020 to 2023-2024.', 'A work of the US government.', 'Where people come from and go, and growing or steady.'),
      src('Friendships', 'Friendship ties: Meta Social Connectedness Index (January 2026), via the Humanitarian Data Exchange.', 'Public domain (CC0). Meta advises against reading it as a time series.', 'Where a county’s friendships reach.'),
      src('Everyday places', 'Places: Overture Maps Foundation, overturemaps.org, release 2026-12-16. Data from Meta, Microsoft, BrightQuery, DAC, Uberall, RenderSEO, Birdeye and PinMeTo, available under CDLA Permissive 2.0. Data from Foursquare. Copyright 2024 Foursquare Labs, Inc. All rights reserved. Available under Apache 2.0. Foursquare data was transformed to the Overture schema. Data from AllThePlaces, available under CC0 1.0.', 'Each record carries its source’s license, as listed.', 'Grocery stores, cafés, parks and the rest, and example names.'),
      src('Parks, airports and population centers', 'Park boundaries: National Park Service Land Resources Division. Boardings: FAA, CY 2025 Commercial Service Enplanements. Airport locations: OurAirports. Population centers: U.S. Census Bureau, 2020 Census.', 'US government works; OurAirports is in the public domain.', 'Distance to a National Park and to an airport with a million or more boardings.'),
      src('County boundaries', 'County boundaries: U.S. Census Bureau, 2024 Cartographic Boundary Files.', 'Free to use with acknowledgement of the Census Bureau; for display, not measurement.', 'The maps.')),
    h('div', { class: 'grid-2 about-cards' },
      tile({
        title: 'How many counties have each number', cls: 'span-2',
        queries: () => ['run: county -> data_coverage'],
        explain: ['For each number, how many of the 3,144 counties have it (county -> data_coverage).'],
        draw: ([[c]], body) => C.bars(chartBox(body), COVER.filter(([k]) => c[`${k}_counties`] != null).map(([k, label]) => ({ label, value: c[`${k}_counties`] })).sort((a, b) => a.value - b.value), { horizontal: true, direct: true, format: (v) => C.fmt(v), color: '--c-bar', label: 'Counties with data' }),
        read: ([[c]]) => ['A full bar is every county. Snow is measured in ', { b: C.fmt(c.annual_snow_in_counties) }, ' of them.'],
        finding: ([[c]]) => ['Clean air is the thinnest, with ', { b: C.fmt(c.air_bad_days_per_year_counties) }, ' counties.'],
        say: (lines, d) => (d?.label ? `${d.label}: measured in ${C.fmt(d.value)} counties.` : null),
        terms: ['No data'],
        limits: 'A county with no value is left out of that factor, never counted as zero.',
      })),
    h('section', { class: 'prose' },
      h('h2', { text: 'What it cannot tell you' }),
      h('ul', {},
        h('li', { text: 'Counties are big. A county’s numbers are averages over towns, suburbs and open land, so your street may differ.' }),
        h('li', { text: 'The Census survey covers 2020 to 2024 and lags today’s rents and prices. Zillow’s values are more recent.' }),
        h('li', { text: 'Climate models run a little hot against recorded weather. The app only shows their change, never their count beside the record.' }),
        h('li', { text: 'Moves count people on US tax returns. Arrivals from abroad are missing, so big cities can look as if they are shrinking.' }),
        h('li', { text: 'Map listings run high and include closed places, so everyday places are compared between counties rather than counted.' }),
        h('li', { text: 'Every threshold and slope in the score is this app’s choice. The model documents each one.' })),
      h('h2', { text: 'For programmers: how to rebuild it' }),
      h('p', { text: 'This part is for someone who wants to build the app again from its sources. The pipeline scripts in the package fetch each source and write one table per area: counties first, then people, climate, housing, risk, places, moves, and the similar-counties table last. The tables load into Credible’s community database with tooling/load_tables.sh, and the Malloy model reads them from there.' }),
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))))
}
const COVER = [
  ['july_high_f', 'July high'], ['jan_low_f', 'January low'], ['july_dewpoint_f', 'Dew point'], ['annual_snow_in', 'Snow'],
  ['hot_days_95f_added', 'Future heat'], ['median_gross_rent_usd', 'Rent'], ['median_home_value_usd', 'Home value'],
  ['property_tax_rate', 'Property tax'], ['zillow_value_change_1y', 'Zillow trend'], ['median_age', 'Age'],
  ['net_migration_per_1k_yearly', 'Moves'], ['permits_per_1k_12m', 'Building permits'], ['loss_rate_percentile', 'Disaster losses'],
  ['air_bad_days_per_year', 'Clean air'], ['doctors_per_100k_steadied', 'Doctors'], ['share_broadband', 'Home internet'],
  ['mean_commute_min', 'Commute'], ['dist_national_park_mi', 'National Park'], ['dist_airport_mi', 'Big airport'],
]
function records() {
  return h('div', { class: 'view wrap' })
}
function footer() {
  return h('div', { class: 'footer-grid' },
    h('div', {}, h('h2', { text: 'Where to live' }), h('p', { text: 'Every US county scored against what you want from a place to live. An independent app built on public data; no source made or endorses it.' })),
    h('div', {}, h('h2', { text: 'Sources' }), h('p', { text: 'Census, NOAA, PRISM, NOAA CRIS, FEMA National Risk Index (not endorsed by FEMA), EPA, HRSA, Zillow, IRS, Meta, Overture Maps, NPS, FAA, USDA.' })),
    h('div', {}, h('h2', { text: 'More' }), h('a', { href: linkTo('about'), text: 'About the data' }), h('a', { href: 'https://community.credibledata.com/apps/#where-to-live', target: '_blank', rel: 'noopener', text: 'More community apps' })))
}

boot()
