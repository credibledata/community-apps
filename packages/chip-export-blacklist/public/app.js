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
    const typed = input.value.trim()
    list.replaceChildren(...hits.map((id, i) =>
      h('li', { role: 'option', id: `${list.id}-${i}`, 'aria-selected': String(i === active), text: S.ENTITY.label(id), onmousedown: (e) => (e.preventDefault(), pick(id)) })))
    if (typed && !hits.length) list.append(h('li', { class: 'search-none', role: 'status', text: `No country matches “${typed}”. Try a country name, such as Malaysia.` }))
    list.hidden = !list.children.length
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
    const [years, groups, reasons, policies, countries, latest] = await Promise.all([
      query('run: entity_list -> { where: listed_year is not null; aggregate: lo is min(listed_year), hi is max(listed_year) }'),
      query('run: entity_list -> { group_by: country_group; order_by: country_group }'),
      query('run: entity_list -> { group_by: reason; order_by: reason }'),
      query('run: entity_list -> { group_by: licence_policy; order_by: licence_policy }'),
      query('run: entity_list -> { where: country_iso2 is not null; group_by: country_iso2, country; order_by: country }'),
      query('run: entity_list -> { aggregate: latest_listed }'),
    ])
    known.years = [years[0].lo, years[0].hi]
    const values = (rows, f) => rows.map((r) => r[f]).filter((v) => v !== null && v !== undefined)
    known.group = values(groups, 'country_group')
    known.reason = values(reasons, 'reason')
    known.policy = values(policies, 'licence_policy')
    for (const r of countries) S.names[r.country_iso2] = r.country || r.country_iso2
    known.entity = values(countries, 'country_iso2')
    known.latest = String(latest[0].latest_listed).slice(0, 10)
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Entity List data through ${day(known.latest)}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
}

// ---- Views: ADAPT. Each returns one element; tiles inside it load as they near the screen. ----

/** A view's head: crumbs, a kicker naming the view (shown by the light headers' looks), its title and lede. */
function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || ''
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}

// Colours: --c1 Mainland China (and the advanced chips reason, aimed mostly at China), --c2 Russia (and the Russia and
// Belarus reason), --c3 the transit hubs, --c4 Hong Kong (Pakistan and missiles on the reasons chart), --c5 Iran,
// --c6 everywhere else (other national security), --c-bar anything with no group.
const GROUP_COLOURS = { 'Mainland China': '--c1', Russia: '--c2', 'Transit hubs': '--c3', 'Hong Kong': '--c4', Iran: '--c5', 'Everywhere else': '--c6', 'No country given': '--c-bar' }
const REASON_COLOURS = { 'Russia and Belarus': '--c2', 'Advanced chips and AI': '--c1', 'Pakistan and missiles': '--c4', Iran: '--c5', 'Other national security': '--c6', "China's military": '--c3', 'No matching notice': '--c-bar' }
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
/** A date as a reader says it: 25 Nov 2026. */
const day = (v) => {
  if (v === null || v === undefined || v === '') return ''
  const [y, m, d] = String(v).slice(0, 10).split('-')
  return m && d ? `${Number(d)} ${MONTHS[Number(m) - 1]} ${y}` : String(v)
}
const narrow = () => innerWidth < 640

function overview() {
  const qK = `run: ${S.HEADLINE} -> kpis`
  const headline = h('h1', { class: 'headline', 'data-query': qK })
  const dek = h('p', { class: 'dek', 'data-query': qK })
  const changed = h('p', { class: 'changed', 'data-query': qK })
  query(qK).then(([k]) => {
    headline.replaceChildren(...prose(['Since 2018 the US has blacklisted ', { b: C.fmt(Math.round(k.per_year_2018_2025)) }, ' companies a year, against ', { b: C.fmt(Math.round(k.per_year_2008_2017)) }, ' a year in the decade before.']))
    dek.replaceChildren(...prose(`Every organisation on the Entity List, which bars US chips, through ${day(k.latest_listed)}.`))
    changed.replaceChildren(...prose(['Mainland China has ', { b: C.fmt(k.china_count) }, ' of the ', { b: C.fmt(k.listing_count) }, ' listings, ', { b: C.pct(k.china_share, 1) }, '.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Find a country' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a country, such as Malaysia', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, changed,
      tile({
        title: 'Companies added to the Entity List each year', sub: narrow() ? null : 'Listings by the year they were added, 2007 onward.', cls: 'lead',
        queries: () => [S.viewQuery('by_year', S.DEFAULT_SCOPE, known)],
        explain: ['Entity List listings by the year they were added, 2007 onward: the few earlier listings still on the list, and those with no start date, are left out.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.filter((r) => r.listed_year >= 2007).map((r) => ({ label: String(r.listed_year), value: r.listing_count })), { height: narrow() ? 110 : 160, label: 'Listings added per year' }),
        read: ([rows]) => { const r = rows.find((x) => x.listed_year === 2022) || rows.at(-1); return [narrow() ? 'In ' : 'In ', { b: String(r.listed_year) }, ', the year Russia invaded Ukraine, BIS added ', { b: C.fmt(r.listing_count) }, '.'] },
        say: ([year, value]) => `In ${year}, ${value.replace(/^.*: /, '')} listings were added to the Entity List.`,
        terms: ['Entity List', 'BIS', 'Listing'],
        matters: 'A company on the Entity List cannot get US chips or software without a licence, and most licences are refused.',
        method: 'A listing is one company at one entry. Companies removed from the list are not in today’s file, so earlier years count only the companies still listed.',
        limits: 'The list as published today: companies later removed have dropped out, which makes earlier years look smaller than they were.',
      }),
      find),
    tile({
      title: 'The Entity List in numbers, and China’s share', cls: 'numbers span-2',
      queries: () => [qK],
      explain: ['The Entity List’s headline numbers, with no filter.'],
      draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
        ...[['Listings', C.fmt(k.listing_count), ['on the Entity List today']],
          ['Added since 2018', C.fmt(k.added_2018_on), ['against ', { b: C.fmt(k.added_before_2018) }, ' before']],
          ['A year since 2018', C.fmt(Math.round(k.per_year_2018_2025)), ['2018–2025, against ', { b: C.fmt(Math.round(k.per_year_2008_2017)) }, ' in 2008–2017']],
          ['In mainland China', C.fmt(k.china_count), [{ b: C.pct(k.china_share, 1) }, ' of all listings']],
        ].map(([label, value, sub], i) => h('div', { class: `kpi${i === 2 ? ' kpi--accent' : ''}` }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), h('div', { class: 'kpi__sub' }, ...prose(sub)))))),
      terms: ['Entity List', 'Listing'],
      method: 'Years are the start date the Consolidated Screening List gives each listing; listings with none count in the total only.',
    }),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Where they are and why they were added →' })))
}

function explore() {
  return h('div', { class: 'view wrap' },
    ...viewHead('The Entity List by year, country and reason', 'Click a bar to filter every card. The address keeps the view.'),
    section('How many each year', 'How many companies the US adds to the Entity List each year.',
      tile({
        title: 'Companies added each year', sub: 'Click a year to show only that year.', cls: 'span-2',
        queries: () => [S.tileQuery('years', scope, known)],
        explain: ['Entity List listings by year added, under the filters other than the years.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: String(r.listed_year), value: r.listing_count })), {
          selected: scope.from !== null && scope.from === scope.to ? String(scope.from) : null,
          onPick: (y) => setScope(scope.from === Number(y) && scope.to === Number(y) ? { from: null, to: null } : { from: Number(y), to: Number(y) }),
          label: 'Listings added per year' }),
        read: ([rows]) => { const r = rows.reduce((a, x) => (x.listing_count > a.listing_count ? x : a)); return ['The most were added in ', { b: String(r.listed_year) }, ': ', { b: C.fmt(r.listing_count) }, '.'] },
        say: ([year, value]) => `${year}: ${value.replace(/^.*: /, '')} listings added under these filters.`,
        terms: ['Entity List', 'Listing'],
        limits: 'Listings with no start date are left out of this chart.',
      })),
    section('Which countries', 'The countries the listed companies are in, and how many against the high-tech goods each sells.',
      tile({
        title: 'China, Russia, the chip transit hubs and the rest', sub: 'Click a group to filter.',
        queries: () => [S.tileQuery('groups', scope, known)],
        explain: ['Listings by country group, from the country of each listing’s first address.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.country_group, value: r.listing_count })), { horizontal: true, direct: true, selected: scope.group, onPick: (g) => toggleScope('group', g), label: 'Listings by country group' }),
        read: ([rows]) => { const r = rows.find((x) => x.country_group === 'Transit hubs') || rows[Math.floor(rows.length / 2)]; return [{ b: r.country_group }, ' have ', { b: C.fmt(r.listing_count) }, ' listings, ', { b: C.outOf(r.share_of_listings) }, '.'] },
        finding: ([rows]) => [{ b: rows[0].country_group }, ` has the most listings, ${C.fmt(rows[0].listing_count)}.`],
        say: ([g, value]) => `${g}: ${value.replace(/^.*: /, '')} listings under these filters.`,
        terms: ['Transit hub', 'Listing'],
        method: 'Each listing counts once, in the country of its first address. Transit hubs are Singapore, Malaysia, Thailand and the UAE.',
      }),
      tile({
        title: 'Countries with the most listings', sub: 'Open a country’s page, or + to compare.',
        queries: () => [S.tileQuery('countries', scope, known)],
        explain: ['Listings by the country of their first address, under the filters.'],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.country_iso2, name: r.country, value: r.listing_count, sub: C.pct(r.share_of_listings, 1) })), {
          valueLabel: 'Listings', href: (id) => linkTo(S.ENTITY.view, id), inCompare, onCompare: toggleCompare }),
        finding: ([rows]) => [{ b: rows[0].country }, ` has the most listings, ${C.fmt(rows[0].listing_count)}; `, { b: rows[1]?.country ?? '' }, ` follows with ${C.fmt(rows[1]?.listing_count)}.`],
        terms: ['Listing'],
        limits: 'A company with branches in several countries is counted in the country of its first address.',
      }),
      tile({
        title: 'Each year’s listings by group of countries', sub: 'Each year’s listings, by country group, as a share. Click a group to filter.', cls: 'span-2',
        queries: () => [S.tileQuery('groupYears', scope, known)],
        explain: ['The share of each year’s listings in each country group, 2008 onward.'],
        draw: ([rows], body) => C.stackedShare(chartBox(body), rows.map((r) => ({ x: String(r.listed_year), part: r.country_group, value: r.listing_count })),
          Object.entries(GROUP_COLOURS).map(([name, color]) => ({ name, color })), { selected: scope.group, onPick: (g) => toggleScope('group', g), label: 'Country groups by year' }),
        read: ([rows]) => { const hubs = rows.filter((r) => r.country_group === 'Transit hubs'); const last = hubs.at(-1); return last ? ['The transit hubs’ band is ', { b: String(last.listed_year) }, '’s ', { b: C.fmt(last.listing_count) }, ' listings in Singapore, Malaysia, Thailand and the UAE.'] : [] },
        terms: ['Transit hub'],
        limits: 'Years with few listings swing widely: read the bands against each year’s total in the chart above.',
      }),
      tile({
        title: 'Listings against the high-tech goods a country sells', sub: 'Listings per US$10 billion of yearly high-tech exports. Click a dot to open the country.', cls: 'span-2',
        queries: () => [S.tileQuery('hightech', scope, known)],
        explain: ['For countries with at least 10 listings: listings per US$10 billion of high-tech exports a year, 2020–2024 average, on a log scale.'],
        draw: ([rows], body) => C.beeswarm(chartBox(body), rows.map((r) => ({ id: r.country_iso2, label: r.country, value: r.per_10bn_hightech })), {
          log: true, format: (v) => C.fmt(Math.round(v * 10) / 10), axisTitle: 'Listings per US$10bn of high-tech exports a year', emph: ['CN', 'RU', 'SG', 'MY', 'AE', 'HK'], labelIds: ['PK', 'IR', 'CN', 'RU', 'SG', 'MY', 'AE', 'HK'], onPick: openEntity, label: 'Listings per high-tech exports' }),
        read: ([rows]) => { const r = rows.find((x) => x.country_iso2 === 'SG') || rows.at(-1); return ['Further right means more listings for the high-tech goods a country sells. ', { b: r.country }, ' has ', { b: C.fmt(Math.round(r.per_10bn_hightech * 10) / 10) }, ' listings per US$10 billion.'] },
        finding: ([rows]) => [{ b: rows[0].country }, ' has the most listings for the high-tech goods it sells.'],
        say: ([country, value]) => `${country} has ${value.replace(/^.*: /, '')} listings per US$10 billion of high-tech exports a year.`,
        terms: ['High-tech exports'],
        method: 'Exports are the World Bank’s high-technology exports in current US$, averaged over the years each country reported in 2020–2024. Countries with fewer than 10 listings are left out, so one listing in a tiny exporter does not top the chart.',
      })),
    section('Why they were listed', 'The reasons BIS gives, the rules that added the most, and how a listed company is treated.',
      tile({
        title: 'What the listing rule was about', sub: 'Click a reason to filter.',
        queries: () => [S.tileQuery('reasons', scope, known)],
        explain: ['Listings by the subject of the Federal Register rule each one first cites.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.reason, value: r.listing_count })), { horizontal: true, direct: true, selected: scope.reason, onPick: (g) => toggleScope('reason', g), label: 'Listings by reason' }),
        read: ([rows]) => { const r = rows.find((x) => x.reason === 'Advanced chips and AI') || rows.at(-1); return [{ b: r.reason }, ' rules added ', { b: C.fmt(r.listing_count) }, ' listings.'] },
        finding: ([rows]) => [{ b: rows[0].reason }, ` rules added the most, ${C.outOf(rows[0].share_of_listings)} listings.`],
        say: ([g, value]) => `${g}: ${value.replace(/^.*: /, '')} listings under these filters.`,
        terms: ['Reason', 'Federal Register notice'],
        method: 'The reason is read from the title and summary of the rule a listing first cites; the first matching subject wins, in the order Russia, Iran, chips, China’s military, Pakistan and missiles.',
        limits: 'One rule can list companies for several reasons; each company takes the rule’s main subject.',
      }),
      tile({
        title: 'How often a licence is refused', sub: 'The licence policy. Click one to filter.',
        queries: () => [S.tileQuery('policy', scope, known)],
        explain: ['Listings by the licence policy the list gives them.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.licence_policy, value: r.listing_count })), { horizontal: true, direct: true, selected: scope.policy, onPick: (g) => toggleScope('policy', g), label: 'Listings by licence policy' }),
        read: ([rows]) => { const r = rows.find((x) => x.licence_policy === 'Presumption of denial') || rows[0]; return [{ b: C.fmt(r.listing_count) }, ' listings, ', { b: C.outOf(r.share_of_listings) }, ', have a ', { b: 'presumption of denial' }, '. A licence for them is normally refused.'] },
        say: ([g, value]) => `${g}: ${value.replace(/^.*: /, '')} listings under these filters.`,
        terms: ['Licence policy'],
        limits: 'Grouped from the policy text on each listing. Texts that name another rule fall under Other.',
      }),
      tile({
        title: 'Each year’s listings by what the rule was about', sub: 'Each year’s listings by reason, as a share.', cls: 'span-2',
        queries: () => [S.tileQuery('reasonYears', scope, known)],
        explain: ['The share of each year’s listings by the reason of the rule that added them, 2008 onward.'],
        draw: ([rows], body) => C.stackedShare(chartBox(body), rows.map((r) => ({ x: String(r.listed_year), part: r.reason, value: r.listing_count })),
          Object.entries(REASON_COLOURS).map(([name, color]) => ({ name, color })), { selected: scope.reason, onPick: (g) => toggleScope('reason', g), label: 'Reasons by year' }),
        read: ([rows]) => { const r = rows.filter((x) => x.reason === 'Russia and Belarus' && x.listed_year === 2022)[0]; return r ? ['In ', { b: '2022' }, ', ', { b: C.fmt(r.listing_count) }, ' listings came from Russia and Belarus rules.'] : [] },
        terms: ['Reason'],
      }),
      tile({
        title: 'Every Entity List rule, sized by the companies listed', sub: 'Each circle is one Federal Register rule, sized by the listings that first cite it. Chips and AI rules are in the accent colour.', cls: 'span-2 timeline',
        queries: () => [S.tileQuery('rules', scope, known)],
        explain: ['Every Federal Register rule that Entity List listings first cite, placed by its publication date and sized by those listings, under the filters.'],
        draw: ([rows], body) => drawTimeline(chartBox(body), rows),
        read: ([rows]) => { const chips = rows.filter((r) => r.reason === 'Advanced chips and AI'); return ['Time runs left to right, and a bigger circle is a rule that listed more companies at once. ', { b: C.fmt(chips.length) }, ' of the rules were about advanced chips and AI.'] },
        finding: ([rows]) => { const top = rows.reduce((a, r) => (r.listing_count > a.listing_count ? r : a)); return [{ b: C.fmt(rows.length) }, ' rules added these listings; the biggest, ', { b: top.first_notice_citation }, ` (${day(top.published)}), added ${C.fmt(top.listing_count)}.`] },
        terms: ['Federal Register notice', 'Reason'],
        limits: 'A listing counts under the first rule it cites. Rules before 2008 are left off the axis.',
      }),
      tile({
        title: 'The rules that added the most companies', sub: 'Each Federal Register rule, by the listings that first cite it.', cls: 'span-2',
        queries: () => [S.tileQuery('batches', scope, known)],
        explain: ['The 25 rules that the most listings cite first, under the filters.'],
        draw: ([rows], body) => body.append(h('div', { class: 'table-wrap' }, h('table', { class: 'records' },
          h('thead', {}, h('tr', {}, ...['Rule', 'Published', 'Reason', 'Listings'].map((t) => h('th', { scope: 'col', text: t })))),
          h('tbody', {}, ...rows.slice(0, 10).map((r) => h('tr', {},
            h('td', {}, h('a', { href: r.first_notice_url, target: '_blank', rel: 'noopener', title: r.first_notice_title, text: r.first_notice_citation })),
            h('td', { text: day(r.published) }), h('td', { text: r.reason }), h('td', { class: 'num', text: C.fmt(r.listing_count) }))))))),
        finding: ([rows]) => [{ b: rows[0].first_notice_citation }, ` (${day(rows[0].published)}) added ${C.fmt(rows[0].listing_count)} listings, the most of any rule.`],
        terms: ['Federal Register notice'],
        method: 'A listing counts under the first rule it cites; later rules that amended it are not counted.',
      })))
}

/** The rule timeline: one circle per rule, x by publication date, area by listings; each circle links to its rule. */
function drawTimeline(el, rows) {
  rows = rows.filter((r) => r.published && String(r.published).slice(0, 4) >= '2008').map((r) => ({ ...r, date: new Date(String(r.published).slice(0, 10)) }))
  const w = el.clientWidth || 800, ht = narrow() ? 200 : 240, m = { l: 12, r: 12, t: 46, b: 24 }
  const x = d3.scaleTime().domain([new Date('2008-01-01'), d3.max(rows, (r) => r.date)]).range([m.l, w - m.r])
  const r = d3.scaleSqrt().domain([0, d3.max(rows, (d) => d.listing_count)]).range([0, narrow() ? 16 : 24])
  const mid = (ht - m.b + m.t) / 2
  // A light beeswarm so circles on the same week stay apart.
  const nodes = rows.map((d) => ({ ...d, x: x(d.date), y: mid }))
  const sim = d3.forceSimulation(nodes).force('x', d3.forceX((d) => x(d.date)).strength(1)).force('y', d3.forceY(mid).strength(0.06))
    .force('c', d3.forceCollide((d) => r(d.listing_count) + 0.5)).stop()
  for (let i = 0; i < 120; i++) sim.tick()
  for (const d of nodes) d.y = Math.max(m.t + r(d.listing_count), Math.min(ht - m.b - r(d.listing_count), d.y))
  const svg = d3.select(el).append('svg').attr('viewBox', `0 0 ${w} ${ht}`).attr('role', 'img')
    .attr('aria-label', `Timeline of ${rows.length} Entity List rules since 2008, sized by the listings each added`)
  svg.append('g').attr('transform', `translate(0,${ht - m.b})`).call(d3.axisBottom(x).ticks(narrow() ? 4 : 9).tickSizeOuter(0))
  const a = svg.append('g').selectAll('a').data(nodes.sort((p, q) => q.listing_count - p.listing_count)).join('a')
    .attr('href', (d) => d.first_notice_url).attr('target', '_blank').attr('rel', 'noopener')
    .attr('aria-label', (d) => `${d.first_notice_citation}, ${day(d.published)}, ${d.reason}: ${C.fmt(d.listing_count)} listings`)
  a.append('circle').attr('cx', (d) => d.x).attr('cy', (d) => d.y).attr('r', (d) => Math.max(1.5, r(d.listing_count)))
    .attr('class', (d) => (d.reason === 'Advanced chips and AI' ? 'is-chips' : null))
    .append('title').text((d) => `${d.first_notice_citation} (${day(d.published)})\n${d.first_notice_title}\n${d.reason}: ${C.fmt(d.listing_count)} listings`)
  // The three biggest rules, labelled in a stack above the circles so labels never collide.
  nodes.slice(0, 3).sort((p, q) => p.x - q.x).forEach((d, i) => {
    const ly = 12 + i * 13, right = d.x > w * 0.6
    svg.append('line').attr('x1', d.x).attr('x2', d.x).attr('y1', ly + 3).attr('y2', d.y - r(d.listing_count))
      .attr('stroke', 'currentColor').attr('stroke-opacity', 0.45)
    svg.append('text').attr('class', 'label').attr('x', d.x + (right ? -4 : 4)).attr('y', ly + 3)
      .attr('text-anchor', right ? 'end' : 'start').text(`${d.first_notice_citation} (${day(d.published)}): ${C.fmt(d.listing_count)}`)
  })
}

function entity() {
  const id = route.id
  const name = S.ENTITY.label(id)
  return h('div', { class: 'view wrap' },
    ...viewHead(name, null, [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${name}`]),
    h('p', {}, h('button', { class: 'btn', type: 'button', text: inCompare(id) ? 'Open compare' : 'Add to compare', onclick: () => goCompare(inCompare(id) ? picked : [...picked, id]) })),
    h('div', { class: 'grid-2' },
      tile({
        title: `${name} on the Entity List`, cls: 'numbers span-2',
        queries: () => [S.entityQuery('kpis', id, scope, known)],
        explain: [`${name}'s listings under the filters.`],
        draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
          ...[['Listings', C.fmt(k.listing_count), ['with a first address here']],
            ['Added since 2018', C.fmt(k.added_2018_on), ['against ', { b: C.fmt(k.added_before_2018) }, ' before']],
            ['Latest added', day(k.latest_listed), ['the newest listing’s start date']],
          ].map(([label, value, sub]) => h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), h('div', { class: 'kpi__sub' }, ...prose(sub)))))),
        terms: ['Listing'],
      }),
      tile({
        title: 'Listings added each year', cls: 'span-2',
        queries: () => [S.entityQuery('by_year', id, scope, known)],
        explain: [`${name}'s Entity List listings by year added, under the filters.`],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: String(r.listed_year), value: r.listing_count })), { label: 'Listings added per year' }),
        read: ([rows]) => { const r = rows.reduce((a, x) => (x.listing_count > a.listing_count ? x : a)); return [{ b: name }, ' had the most listings added in ', { b: String(r.listed_year) }, ': ', { b: C.fmt(r.listing_count) }, '.'] },
        say: ([year, value]) => `In ${year}, ${value.replace(/^.*: /, '')} ${name} listings were added.`,
        terms: ['Entity List', 'Listing'],
        method: 'Listings with no start date are left out of this chart.',
      }),
      tile({
        title: `What the rules listing ${name}’s companies were about`,
        queries: () => [S.entityQuery('by_reason', id, scope, known)],
        explain: [`${name}'s listings by the subject of the rule each first cites.`],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.reason, value: r.listing_count })), { horizontal: true, direct: true, label: 'Listings by reason' }),
        finding: ([rows]) => [{ b: rows[0].reason }, ` rules added the most of ${name}'s listings, ${C.fmt(rows[0].listing_count)}.`],
        say: ([g, value]) => `${g}: ${value.replace(/^.*: /, '')} listings.`,
        terms: ['Reason'],
      }),
      tile({
        title: `How often ${name}’s companies are refused a licence`,
        queries: () => [S.entityQuery('by_policy', id, scope, known)],
        explain: [`${name}'s listings by licence policy.`],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.licence_policy, value: r.listing_count })), { horizontal: true, direct: true, label: 'Listings by licence policy' }),
        say: ([g, value]) => `${g}: ${value.replace(/^.*: /, '')} listings.`,
        terms: ['Licence policy'],
      }),
      tile({
        title: 'The companies, newest first', sub: 'Up to 100 listings; Look up has them all.', cls: 'span-2',
        queries: () => [S.entityQuery('records', id, scope, known, 'limit: 100; order_by: listed_on desc')],
        explain: [`${name}'s listings, newest first, up to 100.`],
        draw: ([rows], body) => body.append(recordsTable(rows, false)),
        terms: ['Listing', 'Federal Register notice'],
      })))
}

/** The Entity List's records as a table; `withCountry` adds the country column. */
function recordsTable(rows, withCountry = true) {
  return h('div', { class: 'table-wrap' }, h('table', {},
    h('thead', {}, h('tr', {}, ...['Company', withCountry && 'Country', 'Added', 'Licence policy', 'Reason', 'Rule'].filter(Boolean).map((t) => h('th', { scope: 'col', text: t })))),
    h('tbody', {}, ...rows.map((r) => h('tr', {},
      h('td', { text: r.company }),
      withCountry && h('td', {}, r.country_iso2 && known.entity.includes(r.country_iso2) ? h('a', { href: linkTo(S.ENTITY.view, r.country_iso2), text: r.country }) : r.country || '—'),
      h('td', { class: 'nowrap', text: day(r.listed_on) || '—' }),
      h('td', { text: r.licence_policy }),
      h('td', { text: r.reason }),
      h('td', {}, r.first_notice_url ? h('a', { href: r.first_notice_url, target: '_blank', rel: 'noopener', text: r.first_notice_citation }) : '—'))))))
}

/** A Malloy pattern that finds `t` anywhere in a name, whatever its case. */
const contains = (t) => S.lit(`%${t.toLowerCase().replace(/[%_\\]/g, '')}%`)
let lookup = ''

function records() {
  const input = h('input', { type: 'search', id: 'lookup', value: lookup, placeholder: 'A company name, such as Huawei', autocomplete: 'off' })
  let timer
  const status = h('p', { class: 'lookup__status muted', role: 'status', text: lookup.length >= 2 ? `Looking for “${lookup}”…` : 'Type two letters or more of a company name, such as Huawei or Megaspeed.' })
  input.addEventListener('input', () => {
    clearTimeout(timer)
    const t = input.value.trim()
    status.textContent = t.length >= 2 ? `Looking for “${t}” on all 11 lists… Try part of the name if nothing turns up.` : 'Type two letters or more of a company name, such as Huawei or Megaspeed.'
    timer = setTimeout(() => { lookup = t; render() }, 350)
  })
  const named = () => (lookup.length >= 2 ? `lower(company) ~ ${contains(lookup)} or lower(alt_names) ~ ${contains(lookup)}` : '')
  return h('div', { class: 'view wrap' },
    ...viewHead('Look up a company','Is a company on a list? Search every US export and sanctions list, or read the Entity List newest first.'),
    h('div', { class: 'lookup', role: 'search' }, h('label', { for: 'lookup', text: 'Look up a company' }), input, status),
    h('div', { class: 'grid-2' },
      tile({
        title: 'On any US screening list', sub: 'All 11 lists of the Consolidated Screening List, up to 50 matches.', cls: 'span-2',
        queries: () => [`run: all_lists -> records + { where: ${named() || 'list = \'EL\''}; limit: 50; order_by: company }`],
        explain: ['Organisations on any of the 11 lists whose name or other names hold what you typed; with nothing typed, the first 50 on the Entity List by name.'],
        draw: ([rows], body) => (lookup.length >= 2 && (status.textContent = `${C.fmt(rows.length)}${rows.length >= 50 ? ' or more' : ''} listings match “${lookup}”.`), body.append(h('div', { class: 'table-wrap' }, h('table', {},
          h('thead', {}, h('tr', {}, ...['Company', 'List', 'Country', 'Added', 'Licence policy'].map((t) => h('th', { scope: 'col', text: t })))),
          h('tbody', {}, ...rows.map((r) => h('tr', {},
            h('td', {}, r.company, r.alt_names && h('div', { class: 'muted', text: `Also: ${r.alt_names.slice(0, 140)}${r.alt_names.length > 140 ? '…' : ''}` })),
            h('td', {}, r.source_list_url ? h('a', { href: r.source_list_url, target: '_blank', rel: 'noopener', text: r.list_full_name }) : r.list_full_name),
            h('td', { text: r.country || '—' }), h('td', { class: 'nowrap', text: day(r.listed_on) || '—' }), h('td', { text: r.licence_policy || '—' })))))))),
        empty: () => { status.textContent = `Nothing on any list matches “${lookup}”. Try part of the name, or another spelling.`; return `No organisation on any list matches “${lookup}”. Try part of the name, or another spelling.` },
        terms: ['Consolidated Screening List'],
        limits: 'People are not in this app, and a few companies with bare names were left out with them. A name not found here is not proof a company is clear: check the official screening list search.',
      }),
      tile({
        title: 'The Entity List, newest first', sub: 'Under the filters, up to 200 listings.', cls: 'span-2',
        queries: () => [S.viewQuery('records', scope, known, [], `${named() ? `where: lower(company) ~ ${contains(lookup)}; ` : ''}limit: 200; order_by: listed_on desc`)],
        explain: ['Entity List listings under the filters, newest first, up to 200.'],
        draw: ([rows], body) => body.append(recordsTable(rows)),
        terms: ['Entity List', 'Licence policy', 'Federal Register notice'],
      })))
}

/** Years 2008 onward, one value per year for each compared country. */
function compare() {
  const ids = route.compare
  const chips = h('div', { class: 'chips' },
    ...ids.map((id) => h('span', { class: 'chip' }, S.ENTITY.label(id),
      h('button', { type: 'button', 'aria-label': `Remove ${S.ENTITY.label(id)}`, text: '×', onclick: () => {
        focusNext = '.chip button'
        goCompare(ids.filter((x) => x !== id), { toTop: false })
      } }))))
  const colours = ['--c1', '--c2', '--c3', '--c5']
  return h('div', { class: 'view wrap' },
    ...viewHead('Compare countries', `Up to ${S.COMPARE_MAX} countries side by side. Add one with the + on a ranked list, or from its page.`),
    h('div', { 'data-redraw': 'picks' }, ids.length ? chips : h('p', { class: 'lede', text: 'Nothing picked yet. Try China, Russia, Singapore and Malaysia.' }),
      !ids.length && h('p', {}, h('button', { class: 'btn', type: 'button', text: 'Compare China, Russia, Singapore and Malaysia', onclick: () => goCompare(['CN', 'RU', 'SG', 'MY'].filter((x) => known.entity.includes(x))) }))),
    ids.length && h('div', { class: 'grid-2' },
      tile({
        title: 'Listings added each year', cls: 'span-2',
        queries: () => [S.compareQuery('country_by_year', ids, scope, known)],
        explain: ['Each country’s listings by year added, 2008 onward, under the filters.'],
        draw: ([rows], body) => {
          const years = range(Math.max(2008, d3.min(rows, (r) => r.listed_year)), d3.max(rows, (r) => r.listed_year))
          const series = ids.filter((id) => rows.some((r) => r.country_iso2 === id)).map((id, i) => ({ name: S.ENTITY.label(id), color: colours[i], values: years.map((y) => rows.find((r) => r.country_iso2 === id && r.listed_year === y)?.listing_count ?? 0) }))
          return C.lines(chartBox(body), years.map(String), series, { label: 'Listings added per year by country' })
        },
        say: ([year, ...vals]) => `In ${year}: ${vals.join('; ')}.`,
        terms: ['Listing'],
        method: 'A year with no listing for a country is drawn as zero.',
      }),
      tile({
        title: 'What the rules listing each country’s companies were about', cls: 'span-2',
        queries: () => [S.compareQuery('country_by_reason', ids, scope, known)],
        explain: ['Each country’s listings by reason, as a share.'],
        draw: ([rows], body) => C.stackedShare(chartBox(body), rows.map((r) => ({ x: r.country, part: r.reason, value: r.listing_count })), Object.entries(REASON_COLOURS).map(([name, color]) => ({ name, color })), { label: 'Reasons by country' }),
        terms: ['Reason'],
      }),
      tile({
        title: 'Listings against high-tech exports', cls: 'span-2',
        queries: () => [S.compareQuery('per_hightech', ids, scope, known)],
        explain: ['Listings per US$10 billion of yearly high-tech exports, for the compared countries with at least 10 listings.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.country, value: Math.round(r.per_10bn_hightech * 10) / 10 })), { horizontal: true, direct: true, label: 'Listings per US$10bn of high-tech exports' }),
        terms: ['High-tech exports'],
        empty: 'None of these countries has 10 listings and a World Bank export figure under these filters.',
      })))
}

function about() {
  const src = (name, what, terms) => [h('dt', {}, name), h('dd', {}, what, h('br'), h('span', { class: 'muted', text: terms }))]
  return h('div', { class: 'view wrap' }, ...viewHead('About the data', 'Where the numbers come from, how they were joined, and what they cannot tell you.'),
    h('section', { class: 'prose' },
      h('h2', { text: 'Sources' }),
      h('dl', { class: 'back__terms' },
        ...src(h('a', { href: 'https://www.trade.gov/consolidated-screening-list', target: '_blank', rel: 'noopener', text: 'Consolidated Screening List' }), 'International Trade Administration, US Department of Commerce: every entry on 11 US export and sanctions lists, with start dates, licence policies and the Federal Register rules that listed them. Fetched 2026-12-24.', 'A US government work, in the public domain.'),
        ...src(h('a', { href: 'https://www.federalregister.gov/agencies/industry-and-security-bureau', target: '_blank', rel: 'noopener', text: 'Federal Register' }), 'Every document of the Bureau of Industry and Security, 1994 to 2026: title, summary, citation and pages. Fetched 2026-12-24.', 'A US government work, in the public domain.'),
        ...src(h('a', { href: 'https://data.worldbank.org/indicator/TX.VAL.TECH.CD', target: '_blank', rel: 'noopener', text: 'World Bank, World Development Indicators' }), 'High-technology exports in current US$ (TX.VAL.TECH.CD) by country and year, and the World Bank’s country list. Fetched 2026-12-24.', 'CC BY 4.0, The World Bank.')),
      h('h2', { text: 'How it was put together' }),
      h('p', { text: 'Each listing is one entry on one list. Its country is the two-letter code at the end of its first address; its year is the start date the list gives. Its reason comes from the first Federal Register rule it cites, matched by volume and page, and read from that rule’s title and summary: the first of Russia and Belarus, Iran, advanced chips and AI, China’s military, and Pakistan and missiles that it mentions, else other national security. High-tech exports are each country’s average over the years it reported in 2020–2024.' }),
      h('h2', { text: 'What it cannot tell you' }),
      h('p', { text: 'The list is today’s: companies later removed are not in it, so earlier years count only those still listed. People are left out of this app, along with a few companies whose names look like a person’s. Addresses are cut to their country. A company missing here may still be listed under another name: the official screening list search is the authority.' }),
      h('p', { text: 'The data is small, about 16,000 listings in all, so the app queries it live rather than from stored summaries.' }),
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS || {}).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))))
}
function footer() {
  return h('div', {}, h('h2', { text: 'Who America bars from buying its chips' }), h('p', { text: 'Sources: International Trade Administration, Consolidated Screening List; Federal Register, Bureau of Industry and Security rules; World Bank, World Development Indicators. An independent app, not produced by the US government.' }))
}

boot()
