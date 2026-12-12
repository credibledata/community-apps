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
// A month as people say it: "November 2026".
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
    headline.replaceChildren(...prose(['Bots made ', { b: p0(k.bot_share_2026) }, ' of Wikipedia’s page views this year, up from ', { b: p0(k.bot_share_2019) }, ' in 2019.']))
    dek.replaceChildren(...prose(['Views by people fell ', { b: p0(Math.abs(k.user_view_change_pct)) }, '. Edits by people barely moved: ', { b: p1(k.human_edit_change_pct) }, '. Bots read; people still write.']))
    changed.replaceChildren(...prose(['All Wikimedia projects, January to November of each year, through ', mw(k.last_month), '.']))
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
        title: 'Bots’ share of Wikipedia’s views', sub: 'All page views, January to November each year.', cls: 'lead',
        queries: () => [qY],
        explain: ['The share of page views on all Wikimedia projects that came from bots, each year, January to November so 2026 compares fairly.'],
        draw: ([all], body) => { const rows = withViews(all); return C.lines(chartBox(body), rows.map((r) => String(r.cal_year)), [
          { name: 'All bots', values: rows.map((r) => r.bot_view_share), color: '--accent' },
          { name: 'Disguised bots', values: rows.map((r) => (r.cal_year >= 2020 ? r.automated_view_share : null)), color: '--c3', dashed: true },
        ], { height: narrow() ? 130 : 150, format: p0, refs: [{ x: '2020', label: 'New count' }] }) },
        read: ([rows]) => { const r = rows.at(-1); return ['The top line’s last point is ', { b: String(r.cal_year) }, ': ', { b: in100(r.bot_view_share) }, ' page views came from bots. The dashed line is the part Wikimedia caught pretending to be people.'] },
        say: ([year, value]) => `In ${year}, ${value.replace(/^.*: /, '')} of Wikimedia page views (January to November).`,
        terms: ['Bot', 'Spider', 'Automated', 'Page view', 'Partial period'],
        matters: 'Wikimedia is one of the few big sites that publishes its traffic split by people and bots, every month, for anyone to check.',
        method: 'Before April 2020 Wikimedia only counted bots that said they were bots, so the jump that year is partly a change in counting, not in bots. One site is not the whole web.',
      })),
    tile({
      title: 'The headline in four numbers', cls: 'numbers',
      queries: () => [qH],
      explain: ['January to November of 2019 and of 2026, all Wikimedia projects.'],
      draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
        ...[['Bot share of views, 2026', p1(k.bot_share_2026), 'January to November'],
          ['Bot share of views, 2019', p1(k.bot_share_2019), 'same months'],
          ['Change in views by people', p1(k.user_view_change_pct), `${big(k.user_views_2026)} views in 2026`],
          ['Change in edits by people', p1(k.human_edit_change_pct), `${big(k.human_edits_2026)} edits in 2026`]]
          .map(([label, value, sub]) => h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), h('div', { class: 'kpi__sub', text: sub }))))),
      read: ([[k]]) => ['Of every 100 page views in 2026 so far, ', { b: String(Math.round(k.bot_share_2026)) }, ' were bots.'],
      terms: ['Bot', 'Page view', 'Edit'],
      method: 'Views by people are Wikimedia’s "user" agent. Edits by people are registered plus anonymous editors.',
    }),
    h('p', { class: 'answer' }, 'The theory says most of the internet is now bots and AI. Below, domain by domain, what companies report, what open data measures, and whether the claim holds.'),
    webTraffic(), crawlers(), fakeAccounts(), h('div', { class: 'pair' }, aiMusic(), europol()), aiText(), postingLess(),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Explore any Wikipedia →' }), ' · ', h('a', { href: linkTo('about'), text: 'What is missing, and the sources →' })))
}

function webTraffic() {
  const q = 'run: reported -> vendor_bot_shares'
  return section('Web traffic: is most of it bots?', '',
    verdict('Partly true.', 'Some vendors say about half of traffic is bots; others far less. On Wikipedia, measured, bots passed half this year.'),
    tile({
      title: 'What each vendor says', sub: 'Share of traffic that is bots, as each one reports it. Reported figures, not measured here.',
      queries: () => [q],
      explain: ['Each vendor’s headline figure for the share of web traffic that is bots, with the year it covers.'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.filter((r) => ALL_BOTS.test(r.measure_name)).sort((a, b) => b.reported_value - a.reported_value)
        .map((r) => ({ label: `${r.reporter_name}, ${r.period_label.slice(0, 4)}${r.period_label.includes('/') ? '–' + r.period_label.slice(-10, -6) : ''}`, value: r.reported_value })), { horizontal: true, direct: true, format: p1, label: 'Bot share of traffic, as reported' }),
      read: ([rows]) => { const all = rows.filter((r) => ALL_BOTS.test(r.measure_name)); const lo = all.reduce((a, r) => (r.reported_value < a.reported_value ? r : a)); const hi = all.reduce((a, r) => (r.reported_value > a.reported_value ? r : a)); return ['Each bar is one vendor’s figure. They run from ', { b: lo.reporter_name }, '’s ', { b: in100(lo.reported_value) }, ' to ', { b: hi.reporter_name }, '’s ', { b: in100(hi.reported_value) }, ': ', { b: (hi.reported_value / lo.reported_value).toFixed(1) }, ' times as much.'] },
      say: ([label, value]) => `${label}: ${value} of traffic was bots, by its own count.`,
      terms: ['Bot', 'Reported figure'],
      matters: 'The "half the internet is bots" line comes from these reports. Which one you quote decides the answer.',
      method: 'Each vendor sees only its own customers’ sites, and sells bot protection. F5 counts after its own blocking; Cloudflare counts HTML page requests; Imperva counts all requests. Imperva restates earlier years in each new report, so the edition is kept beside each figure.',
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
      draw: ([rows], body) => C.bars(chartBox(body), rows.filter((r) => r.value_unit === 'percent').map((r) => ({ label: `${r.measure_name} (${r.period_label})`, value: r.reported_value })), { horizontal: true, direct: true, format: p1 }),
      read: ([rows]) => { const r = rows.find((x) => /^Anthropic/.test(x.measure_name)); return ['Each bar is one figure. Not shown as a bar: at its peak, Anthropic’s crawler fetched ', { b: C.fmt(r.reported_value) }, ' pages for every visitor it sent back.'] },
      say: ([label, value]) => `${label}: ${value}.`,
      terms: ['AI crawler', 'Reported figure'],
      method: 'Cloudflare sees the sites on its network, a large share of the web but not all of it. Each share is of a different total: verified bots, AI-only crawlers, or HTML requests.',
    }),
    tile({
      title: 'Bots on Wikipedia, by kind', sub: 'Share of page views, January to November.',
      queries: () => ['run: wikimedia -> by_year'],
      explain: ['Declared bots (spiders) and disguised bots (automated) as shares of all Wikimedia page views.'],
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
    tile({
      title: 'What three platforms removed, each quarter', sub: 'Enforcement counts: what was caught, not how many exist.', cls: 'span-2',
      queries: () => ['run: reported -> removals_by_quarter'],
      explain: ['Meta’s fake Facebook accounts actioned, TikTok’s fake accounts removed and YouTube’s channels removed for any reason, per quarter, as each reports.'],
      draw: ([rows], body) => { const labels = [...new Set([...rows].sort((x, y) => String(x.period_first_day).localeCompare(String(y.period_first_day))).map((r) => r.period_label))]; const ser = [['Meta', 'Meta: fake accounts actioned', '--accent'], ['TikTok', 'TikTok: fake accounts removed', '--c2'], ['YouTube', 'YouTube: channels removed', '--c3']].map(([k, name, color]) => { const m = new Map(rows.filter((r) => r.reporter_name === k).map((r) => [r.period_label, r.reported_value])); return { name, values: labels.map((l) => (m.has(l) ? m.get(l) : null)), color } }); return C.lines(chartBox(body), labels, ser, { format: big, height: narrow() ? 220 : 280 }) },
      read: ([rows]) => { const last = (k) => rows.filter((r) => r.reporter_name === k).at(-1); const m = last('Meta'), t = last('TikTok'), y = last('YouTube'); return ['Each line is one platform’s own count. In ', { b: m.period_label }, ' Meta acted on ', { b: big(m.reported_value) }, ' fake accounts and TikTok removed ', { b: big(t.reported_value) }, '. In ', { b: y.period_label }, ' YouTube removed ', { b: big(y.reported_value) }, ' channels. A higher line can mean more fakes or better catching.'] },
      say: ([q, ...vals]) => `${q}: ${vals.join('; ')}.`,
      terms: ['Enforcement count', 'Reported figure'],
      matters: 'These counts are often quoted as proof that platforms are mostly fake. They count what was caught, much of it at sign-up, so they cannot say what share of the accounts you meet are fake.',
      method: 'Meta’s series is read from the data behind its Community Standards Enforcement Report; Meta rounds to one decimal of millions or billions and leaves out sign-ups it blocked. TikTok’s is from its Community Guidelines Enforcement Report data file. YouTube’s counts channels terminated for any rule, from Google’s Transparency Report; in July to September 2026 most were for spam, deceptive practices and scams. LinkedIn’s half-yearly counts are kept in the data.',
    }),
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
      matters: 'A word tells you a writer used a chatbot, not that a paper is fake. The fall since the peak may be fewer tells, not less AI.',
      method: 'Counted with PubMed’s own search, one query per word and year. PubMed has not yet added all of 2026’s abstracts, so its rate may move.',
    }),
    tile({
      title: 'What studies of web pages report', sub: 'Reported figures, each with what it counts.',
      queries: () => ['run: reported -> content_figures'],
      explain: ['Studies of how many new web pages contain AI-written text.'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.filter((r) => r.domain_key === 'ai_text' && r.value_unit === 'percent').map((r) => ({ label: `${r.reporter_name}: ${r.measure_name.replace(/^Share of /, '')}`, value: r.reported_value })), { horizontal: true, direct: true, format: p1 }),
      read: ([rows]) => { const any = rows.find((r) => /any AI/.test(r.measure_name)); const pure = rows.find((r) => /pure AI/.test(r.measure_name)); return ['Ahrefs’ ', { b: p0(any.reported_value) }, ' is pages with any AI text at all. Pages that were wholly AI: ', { b: p1(pure.reported_value) }, '.'] },
      say: ([label, value]) => `${label}: ${value}.`,
      terms: ['Reported figure'],
      method: 'Each study ran an AI detector over a sample of pages. Detectors make mistakes both ways.',
    }))
}

function postingLess() {
  return section('Posting less: have people stopped writing?', '',
    verdict('Mixed.', 'Questions on Stack Overflow collapsed as people asked chatbots instead. Wikipedia’s human editing barely moved.'),
    tile({
      title: 'Questions asked on Stack Overflow', sub: 'January to November of each year.',
      queries: () => ['run: stackoverflow -> by_year_jan_nov'],
      explain: ['New questions per year on Stack Overflow, January to November.'],
      draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: String(r.cal_year), value: r.question_count })), { format: big, height: 160 }),
      read: ([rows]) => { const a = rows.find((r) => r.cal_year === 2019); const b = rows.at(-1); return ['Each bar is a year. In ', { b: String(b.cal_year) }, ' people asked ', { b: C.fmt(b.question_count) }, ' questions, against ', { b: C.fmt(a.question_count) }, ' in 2019.'] },
      say: ([year, value]) => `${year}: ${value} questions, January to November.`,
      terms: ['Partial period'],
      method: 'Counted through the Stack Exchange API. Questions that were deleted are not counted, which lowers every year a little.',
    }),
    tile({
      title: 'Edits by people on Wikipedia', sub: 'All Wikimedia projects, January to November.',
      queries: () => ['run: wikimedia -> by_year'],
      explain: ['Edits by registered and anonymous people, all projects, per year.'],
      draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.cal_year)), [{ name: 'Edits by people', values: rows.map((r) => r.human_edits), color: '--accent' }], { format: big }),
      read: ([rows]) => { const r = rows.at(-1); return ['In ', { b: String(r.cal_year) }, ' people made ', { b: big(r.human_edits) }, ' edits; bots made ', { b: in100(r.bot_edit_share) }, ' of all edits.'] },
      say: ([year, value]) => `${year}: ${value.replace(/^.*: /, '')} edits by people.`,
      terms: ['Edit', 'Bot edit'],
      method: 'Some languages fell sharply; others grew. Explore shows each one.',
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
      method: 'English Wikipedia only, views by people. December 2026 is not over and is left out. The article was created in March 2023.',
    }))
}

function europol() {
  return section('"Europol says 90% of content will be AI by 2026"', '',
    verdict('Not a Europol estimate.', 'A 2022 Europol report repeated a forecast it credited to an author’s 2020 book, then dropped the sentence.'),
    tile({
      title: 'The chain, step by step', sub: 'Each source as published, with a link.',
      queries: () => ['run: reported -> europol_trace'],
      explain: ['The sources of the "90% by 2026" line, oldest first.'],
      draw: ([rows], body) => body.append(h('details', { class: 'fold' }, h('summary', { text: `Show the ${rows.length} sources, oldest first` }), h('ol', { class: 'chain' }, ...rows.map((r) => h('li', {},
        h('strong', { text: r.reporter_name }), ` (${r.published_on ? dw(r.published_on) : 'date not verified'}): `,
        link(r.source_url, r.edition_name), r.source_quote ? h('blockquote', { text: r.source_quote }) : null, h('p', { class: 'muted', text: r.caveat_text }))),
        h('li', {}, 'Later the line was retold as Europol’s own estimate. Europol’s current edition of the report no longer carries the sentence.')))),
      read: ([rows]) => { const e = rows.find((r) => /Europol/.test(r.reporter_name)); return ['Europol’s report said "experts estimate" ', { b: p0(e.reported_value) }, ' by ', { b: e.period_label }, ', and credited it to a book. It was never Europol’s own number.'] },
      terms: ['Reported figure'],
      method: 'Read from the April 2022 PDF in the Internet Archive and the current PDF on europol.europa.eu. The book itself was not checked, and we could not search the web for a page that credits the figure to Europol, so none is linked.',
    }))
}

function gaps() {
  return h('section', { class: 'section prose' }, h('div', { class: 'section__head' }, h('h2', { text: 'What is missing' }), h('p', { text: 'Figures we looked for and could not read, stated rather than filled.' })),
    h('ul', {},
      h('li', { text: 'A page that credits the 90% forecast to Europol: web search was not available to this build, so no example is linked.' }),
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
  const name = pick ? S.ENTITY.label(pick) : 'All Wikimedia projects'
  return h('div', { class: 'view wrap' },
    ...viewHead(`Explore: ${name}`, 'Choose a Wikipedia above to see its own traffic and editing. The address keeps your choice.'),
    section('Who reads it', 'Page views by people and by bots, each month.',
      ...wikiTiles((v) => S.projectQuery(v, scope, known), name)),
    section('Every Wikipedia', 'Edits by people, 2026 against 2019, January to November.',
      tile({
        title: 'Where bots do most of the reading', cls: 'span-2', sub: 'Bots’ share of each Wikipedia’s page views, January to November 2026. The most bot-heavy shown.',
        queries: () => ['run: wikimedia -> projects_2019_vs_2026'],
        explain: ['Each Wikipedia’s page views from declared and disguised bots, as a share of all its views, January to November 2026.'],
        draw: ([rows], body) => C.bars(chartBox(body), [...rows].sort((a, b) => b.bot_view_share_2026 - a.bot_view_share_2026).slice(0, narrow() ? 10 : 15).map((r) => ({ label: r.name, value: r.bot_view_share_2026 })), { horizontal: true, direct: true, format: p0, label: 'Share of page views from bots' }),
        read: ([rows]) => { const r = [...rows].sort((a, b) => b.bot_view_share_2026 - a.bot_view_share_2026)[5]; return ['Each bar is one Wikipedia; a longer bar means more of its readers were bots. On ', { b: r.name }, ', ', { b: in100(r.bot_view_share_2026) }, ' page views came from bots.'] },
        finding: ([rows]) => { const r = rows.reduce((a, x) => (x.bot_view_share_2026 > a.bot_view_share_2026 ? x : a)); return [{ b: r.name }, ` had the most: ${in100(r.bot_view_share_2026)} views from bots.`] },
        say: ([name, value]) => `${name}: ${value} of page views came from bots in 2026 so far.`,
        terms: ['Bot', 'Page view', 'Partial period'],
        matters: 'Where bots make most of the views, a Wikipedia’s traffic says more about crawlers than about readers.',
        method: 'Bots are the ones Wikimedia caught: those that say they are bots, and since April 2020 those it spots pretending to be people. Others still count as people.',
      }),
      tile({
        title: 'Which Wikipedias lost the most human editing', sub: 'Open one to see its page.', cls: 'span-2',
        queries: () => ['run: wikimedia -> projects_2019_vs_2026'],
        explain: ['Each language’s edits by people in January to November 2026, and the change since the same months of 2019.'],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.project_code, name: r.name, value: r.human_edits_2026, change: r.human_edit_change_pct / 100 })), { valueLabel: 'Edits by people, 2026', changeLabel: 'Since 2019', good: 'rise', onOpen: openEntity }),
        read: ([rows]) => { const r = rows[Math.floor(rows.length / 2)]; return ['Each row is one Wikipedia, biggest falls first. On ', { b: r.name }, ' people made ', { b: C.fmt(r.human_edits_2026) }, ' edits from January to November 2026, against ', { b: C.fmt(r.human_edits_2019) }, ' in the same months of 2019.'] },
        finding: ([rows]) => [{ b: rows[0].name }, ` fell most: ${p0(rows[0].human_edit_change_pct)} since 2019.`],
        terms: ['Edit', 'Partial period'],
        method: 'January to November in both years, so 2026’s unfinished December does not count against it.',
      })))
}

function entity() {
  const id = route.id
  const nm = S.ENTITY.label(id)
  const q = (v) => S.entityQuery(v, id, scope, known)
  return h('div', { class: 'view wrap' },
    ...viewHead(nm, 'Its readers and editors, each month, and how 2026 compares with 2019.', [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${nm}`]),
    tile({
      title: `${nm}, 2026 against 2019`, cls: 'numbers', sub: 'January to November of each year.',
      queries: () => [q('projects_2019_vs_2026')],
      explain: [`Edits by people on ${nm} in January to November 2026 and 2019, and the bot shares of its 2026 views and edits.`],
      draw: ([[r]], body) => body.append(h('div', { class: 'kpis' },
        ...[['Edits by people, 2026', C.fmt(r.human_edits_2026), 'January to November'],
          ['Edits by people, 2019', C.fmt(r.human_edits_2019), 'same months'],
          ['Change since 2019', p1(r.human_edit_change_pct), 'edits by people'],
          ['Bot share of views, 2026', p1(r.bot_view_share_2026), `bots made ${p1(r.bot_edit_share_2026)} of edits`]]
          .map(([label, value, sub]) => h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), h('div', { class: 'kpi__sub', text: sub }))))),
      read: ([[r]]) => ['People made ', { b: C.fmt(r.human_edits_2026) }, ' edits so far in 2026, ', { b: p0(Math.abs(r.human_edit_change_pct)) }, r.human_edit_change_pct < 0 ? ' fewer' : ' more', ' than in the same months of 2019.'],
      terms: ['Edit', 'Bot', 'Partial period'],
      method: 'Edits by people are registered plus anonymous editors. January to November in both years.',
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
        h('li', {}, link('https://wikimedia.org/api/rest_v1/', 'Wikimedia Analytics API'), ': page views by agent and edits by editor type, monthly, for all projects and the largest Wikipedias. CC0. Disguised (automated) bots are counted from April 2020 only.'),
        h('li', {}, link('https://pubmed.ncbi.nlm.nih.gov/', 'PubMed'), ' (US National Library of Medicine): yearly counts of abstracts using chosen words, and all abstracts.'),
        h('li', {}, link('https://api.stackexchange.com/', 'Stack Exchange API'), ': questions asked on Stack Overflow each month. CC BY-SA.'),
        h('li', {}, link('https://www.gharchive.org/', 'GH Archive'), ': public GitHub events in one sampled hour a month, and how many came from bot accounts. From 2026 the archive’s public feed changed what it carries, so the trend stops at December 2025.'),
        h('li', {}, 'Monthly views of the English Wikipedia article "Dead Internet theory", from the same Wikimedia API.')),
      h('p', { text: 'All read on 12 December 2026 and reshaped into monthly or yearly tables for this app; the scripts that fetch and shape them are in the package’s pipeline folder. None of these publishers made or checks this app.' }),
      h('h2', { text: 'Reported by others' }),
      h('p', { text: 'Figures published by security vendors, platforms, studies and Europol, each read on the page linked beside it and shown as theirs. Removal counts are enforcement: what a platform caught, never how many fakes exist.' }),
      h('h2', { text: 'Partial periods' }),
      h('p', { text: 'The data was read on 12 December 2026. December 2026 is not over, so yearly comparisons use January to November of every year, and 2026 is marked partial wherever a whole year is shown.' }),
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS || {}).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))),
    gaps())
}
function footer() {
  return h('div', {}, h('h2', { text: 'Is the internet dead?' }), h('p', { text: 'Sources: Wikimedia Analytics API, PubMed, Stack Exchange, GH Archive, and the reports linked beside each reported figure. An independent app, not produced by any of them.' }))
}

boot()
