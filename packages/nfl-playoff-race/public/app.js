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
// The card itself is card.js, shared and copied whole: never a tile() of the app's own.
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
  // An automated browser (a full-page screenshot) never scrolls, so it loads every card at once.
  { rootMargin: navigator.webdriver ? '100000px' : '400px' }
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

const SCOPED = new Set(['explore', 'picks'])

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
  const views = { overview, explore, picks, records, compare, about, [S.ENTITY.view]: entity }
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
    ...[...document.querySelectorAll('#main [data-query]')].map((n) => ({ nodes: [...n.querySelectorAll('strong, b')], qs: n.dataset.query.split('\n') })),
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
    const [teams, season, run] = await Promise.all([
      query('run: teams -> { group_by: team, team_name, conference, division; order_by: team_name }'),
      query('run: games -> season_kpis'),
      query('run: finished_runs -> latest'),
    ])
    const values = (rows, f) => [...new Set(rows.map((r) => r[f]).filter((v) => v !== null && v !== undefined))].sort()
    for (const r of teams) S.NAMES[r.team] = r.team_name
    known.conference = values(teams, 'conference')
    known.division = values(teams, 'division')
    known.entity = teams.map((r) => r.team)
    known.season = season[0]
    known.run = run[0]
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Data through ${known.run.data_through}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
}

// ---- Views. Each returns one element; tiles inside it load as they near the screen. ----

/** A view's head: crumbs, a kicker naming the view (shown by the light headers' looks), its title and lede. */
function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || ''
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}

const nick = (name) => String(name || '').split(' ').slice(-1)[0]
/** A team by the name a fan says: SEA -> Seahawks. */
const teamOf = (code) => nick(S.ENTITY.label(code))
/** A game as a reader says it: "NYG @ SEA" -> "Giants at Seahawks". The team at home is second. */
const gameName = (matchup) => String(matchup || '').split(' @ ').map(teamOf).join(' at ')
const sides = (matchup) => { const [away, home] = String(matchup || '').split(' @ '); return { away, home } }
const DAY = new Intl.DateTimeFormat('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' })
/** A date as a reader says it: 2026-12-13 -> Sun, Dec 13. */
const day = (iso) => DAY.format(new Date(`${String(iso).slice(0, 10)}T00:00:00Z`))
/** A change in a chance, as times in 100: 0.27 -> "+27". */
const moved = (v) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.round(Math.abs(v) * 100)}`
/** A chance as a person says it: 0.56 -> "56 times in 100". */
const times = (v) => { const t = C.outOf(v); return /^\d/.test(t) ? t.replace(' in ', ' times in ') : `${t} times` }
/** A part of one playoff place in words: 0.71 -> "about three quarters". */
const partWords = (v) => (v >= 0.9 ? 'nearly all' : v >= 0.7 ? 'about three quarters' : v >= 0.58 ? 'about two thirds' : v >= 0.42 ? 'about half' : v >= 0.29 ? 'about a third' : v >= 0.2 ? 'about a quarter' : v >= 0.08 ? 'about a tenth' : 'a small part')
/** The row a reading line teaches with: the one nearest an even chance, where the number takes some judging. */
const nearEven = (rows, k) => rows.reduce((a, r) => (Math.abs(r[k] - 0.5) < Math.abs(a[k] - 0.5) ? r : a))
const odds = (v) => (v >= 0.9995 ? '>99.9%' : v > 0 && v < 0.0005 ? '<0.1%' : C.pct(v, 1))
const STATUS = { Clinched: 'clinched', Eliminated: 'out', 'Controls own fate': 'controls', 'Needs help': 'help' }
const SHORT = { Clinched: 'In', Eliminated: 'Out', 'Controls own fate': 'Controls', 'Needs help': 'Help' }
const badge = (s, short = false) => h('span', { class: `status status--${STATUS[s] || 'help'}`, text: short ? SHORT[s] || s : s, title: s })

/** The scope as filters on a source joined to teams as `t` (swings, seeds). */
/** The side a team needs to win a game: the one that leaves it the better playoff chance. */
const good = (r) => teamOf(sides(r.matchup)[r.p_playoffs_if_home_wins >= r.p_playoffs_if_away_wins ? 'home' : 'away'])
const tScope = (ignore = []) => S.scopeClauses(scope, known, ignore).map((c) => `t.${c}`)
const where = (clauses) => (clauses.length ? `where: ${clauses.join(' and ')}; ` : '')

/** A plain table: cols are [label, row => text or node, class]. Rows open a team's page when they carry `team`. */
function table(body, rows, cols, limit = Infinity) {
  const tb = h('tbody', {}, ...rows.map((r, i) => {
    const tr = h('tr', { class: r.team ? 'is-link' : '' }, ...cols.map(([, f, cls]) => {
      const v = f(r)
      return h('td', { class: cls || '' }, v instanceof Node ? v : String(v ?? ''))
    }))
    if (r.team) {
      tr.tabIndex = 0
      tr.onclick = () => openEntity(r.team)
      tr.onkeydown = (e) => e.key === 'Enter' && openEntity(r.team)
    }
    if (i >= limit) tr.hidden = true
    return tr
  }))
  body.append(h('div', { class: 'table-wrap' }, h('table', { class: 'odds' }, h('thead', {}, h('tr', {}, ...cols.map(([l, , cls]) => h('th', { class: cls || '', text: l })))), tb)))
  if (rows.length > limit) {
    const more = h('button', { type: 'button', class: 'btn rt-more', text: `Show all ${rows.length}` })
    more.onclick = () => {
      const all = more.textContent.startsWith('Show all')
      ;[...tb.children].forEach((tr, i) => (tr.hidden = !all && i >= limit))
      more.textContent = all ? `Show the top ${limit}` : `Show all ${rows.length}`
    }
    body.append(more)
  }
}

const oddsCols = [
  ['Team', (r) => h('span', {}, h('strong', { text: r.team_name }), h('small', { text: ` ${r.record}` }))],
  ['Playoffs', (r) => h('span', {}, odds(r.playoff_odds), ' ', badge(r.playoff_status)), 'num'],
  ['Division', (r) => h('span', {}, odds(r.division_odds), ' ', badge(r.division_status)), 'num'],
  ['#1 seed (bye)', (r) => h('span', {}, odds(r.bye_odds), ' ', badge(r.bye_status)), 'num'],
]

function overview() {
  // The first screen: the week's biggest game and what rides on it, the data's coverage, the per-team swings, and the
  // box that finds the reader's team. Every number comes from bare views named in data-query.
  const qTop = `run: ${S.HEADLINE} -> top_game_swings`
  const qSeason = 'run: games -> season_kpis'
  const qSims = 'run: picks -> matching'
  const headline = h('h1', { class: 'headline', 'data-query': qTop })
  const dek = h('p', { class: 'dek', 'data-query': qSeason })
  const changed = h('p', { class: 'changed', 'data-query': qTop })
  query(qTop).then((rows) => {
    const g = rows[0]
    const own = rows.filter((r) => r.plays_in_game).sort((a, b) => Math.abs(b.playoff_swing) - Math.abs(a.playoff_swing))[0]
    const home = own.team === g.home_team
    const win = home ? own.p_playoffs_if_home_wins : own.p_playoffs_if_away_wins
    const lose = home ? own.p_playoffs_if_away_wins : own.p_playoffs_if_home_wins
    headline.replaceChildren(...prose([`${gameName(g.matchup)} is week ${g.week}’s biggest game. The ${nick(own.team_name)} make the playoffs `, { b: times(win) }, ' if they win and ', { b: C.outOf(lose) }, ' if they lose.']))
    changed.replaceChildren(...prose('No other game this week moves the playoff race as much.'))
  })
  dek.dataset.query = `${qSeason}\n${qSims}`
  Promise.all([query(qSeason), query(qSims)]).then(([[k], [n]]) => {
    dek.replaceChildren(...prose(['We played the rest of the season out ', { b: C.fmt(n.seasons) }, ' times on a computer. ', { b: C.fmt(k.played_count) }, ' of ', { b: C.fmt(k.game_count) }, ' games have been played so far.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Find your team' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a team, e.g. Bears', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  const few = innerWidth < 640 ? 4 : 6
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, changed,
      tile({
        title: 'What rides on this week’s biggest game', cls: 'lead',
        queries: () => [qTop],
        explain: ['For the next week’s game that moves the most, each team’s playoff chance in the seasons we played out the team at home won, minus those the visiting team won, as times in 100. Bold names play in the game.'],
        draw: ([rows], body) => {
          const top = [...rows].sort((a, b) => Math.abs(b.playoff_swing) - Math.abs(a.playoff_swing)).slice(0, few).sort((a, b) => b.playoff_swing - a.playoff_swing)
          return C.divergingBars(chartBox(body), top.map((r) => ({ id: r.team, label: innerWidth < 640 ? nick(r.team_name) : r.team_name, value: r.playoff_swing, strong: r.plays_in_game })), { format: moved, label: 'Times in 100 it makes the playoffs, more or fewer', onPick: openEntity, rowH: innerWidth < 640 ? 16 : 20 })
        },
        read: ([rows]) => {
          // The headline reads the team in the game, so this reads the bar that needs explaining: a team that is not playing.
          const g = rows[0]
          const r = rows.filter((x) => !x.plays_in_game).sort((a, b) => Math.abs(b.playoff_swing) - Math.abs(a.playoff_swing))[0]
          const winner = teamOf(r.playoff_swing > 0 ? g.home_team : g.away_team)
          return [`Teams on the right want the ${teamOf(g.home_team)} to win. Teams on the left want the ${teamOf(g.away_team)}. The `, { b: nick(r.team_name) }, ` aren’t playing, but a ${winner} win lifts their playoff chance by `, { b: `${Math.round(Math.abs(r.playoff_swing) * 100)} in 100` }, '.']
        },
        say: (lines, d, [rows]) => {
          const r = rows.find((x) => x.team === d.id)
          return r && `${r.team_name}: in the playoffs ${C.outOf(r.p_playoffs_if_home_wins)} times if the ${teamOf(r.home_team)} win this game, ${C.outOf(r.p_playoffs_if_away_wins)} if the ${teamOf(r.away_team)} do.`
        },
        terms: ['Playoff chance', 'Playing the season out'],
        matters: 'One game can change the picture for several teams, even ones that aren’t playing.',
        method: 'These chances come from this season’s results only. They don’t know about injuries, trades or betting lines. Teams in bold are playing in the game.',
      }),
      find),
    tile({
      title: 'The race in numbers', cls: 'numbers',
      queries: () => ['run: teams -> kpis'],
      explain: ['Teams by playoff status: clinched, controlling their own fate, needing help, eliminated.'],
      draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
        ...[['Control their own fate', k.controls_count, 'win out and they are in'], ['Need help', k.needs_help_count, 'can still make it'], ['Eliminated', k.eliminated_count, 'out in every scenario'], ['Clinched', k.clinched_count, 'in whatever happens']].map(([l, v, sub]) =>
          h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: l }), h('div', { class: 'kpi__value', text: C.fmt(v) }), h('div', { class: 'kpi__sub', text: sub }))))),
      method: 'We test “controls its own fate” and “eliminated” by playing the season out 4,000 times for each team. That is a strong test, but it isn’t a proof, so a very rare path could be missed.',
      terms: ['Controls own fate', 'Needs help', 'Playing the season out'],
      matters: 'A team that controls its own fate only has to win. A team that needs help also has to hope other results go its way.',
    }),
    section('Who is going to make it?', 'Every team’s chance of making the playoffs, best first. Click a team to see the games that decide its season.',
      tile({
        title: 'Every team’s chance of making the playoffs', cls: 'span-2',
        queries: () => [S.viewQuery('standings', S.DEFAULT_SCOPE, known)],
        explain: ['Every team’s share of the seasons we played out that end with it in seeds 1 to 7.'],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.team, name: r.team_name, sub: `${r.record} · ${r.playoff_status}`, value: r.playoff_odds })), { valueLabel: 'Playoff chance', format: odds, limit: 14, onOpen: openEntity }),
        finding: ([rows]) => ['The ', { b: nick(rows[0].team_name) }, ' are almost certain to make it. ', { b: String(rows.filter((r) => r.playoff_odds > 0.05 && r.playoff_odds < 0.95).length) }, ' teams are still in real doubt.'],
        read: ([rows]) => { const r = nearEven(rows, 'playoff_odds'); return ['A longer bar means a better chance. The ', { b: r.team_name }, ' are the closest call. They make the playoffs ', { b: times(r.playoff_odds) }, '.'] },
        terms: ['Playoff chance', 'Playing the season out', 'Controls own fate', 'Needs help'],
        matters: 'Fourteen of the 32 teams make the playoffs. A team’s record doesn’t show who it still has to play, or who it is competing with. These chances do.',
        method: 'These chances come from this season’s results only. They don’t know about injuries, trades or betting lines.',
      })),
    section('Who can win it all?', 'Each time we play the season out, we play the playoffs too. So every team also has a chance of winning its conference and the Super Bowl.',
      tile({
        title: 'Who wins the conference, and the Super Bowl', cls: 'span-2',
        queries: () => [S.viewQuery('bracket_odds', S.DEFAULT_SCOPE, known)],
        explain: ['Every team’s share of the seasons we played out in which it makes the playoffs, wins its conference and wins the Super Bowl. The first round is seed 2 against 7, 3 against 6 and 4 against 5, at the higher seed’s ground, while seed 1 rests; the next round pairs the best seed left with the worst; the Super Bowl is on neutral ground.'],
        draw: ([rows], body) => table(body, rows.filter((r) => r.playoff_odds > 0), [
          ['Team', (r) => h('span', {}, h('strong', { text: r.team_name }), h('small', { text: ` ${r.record}` }))],
          ...(innerWidth < 600 ? [] : [['Playoffs', (r) => odds(r.playoff_odds), 'num']]),
          ['Wins conference', (r) => odds(r.conference_odds), 'num'],
          ['Wins Super Bowl', (r) => odds(r.super_bowl_odds), 'num']], 10),
        read: ([rows]) => { const r = rows[1] || rows[0]; return ['The ', { b: r.team_name }, ' win their conference ', { b: times(r.conference_odds) }, '. They go on to win the Super Bowl ', { b: times(r.super_bowl_odds) }, '.'] },
        finding: ([rows]) => ['Even the favourites, the ', { b: nick(rows[0].team_name) }, ', win it all fewer than ', { b: `${Math.ceil(rows[0].super_bowl_odds * 10)} times in 10` }, '. One loss in the playoffs and a team is out.'],
        terms: ['Wins the conference', 'Wins the Super Bowl', 'Seed', 'Bye'],
        matters: 'Getting into the playoffs is only the start. This shows who is likely to keep winning once there.',
        method: 'Playoff games are played out the same way as the regular season. They don’t allow for injuries, or for a rested team meeting a tired one. Teams that never made the playoffs are left off.',
      })),
    section('Which game this weekend matters most?', 'This week’s games, ranked by how much each one matters to the playoff race.',
      tile({
        title: `Week ${known.season.next_week}’s games, by how much rides on each`, cls: 'span-2',
        queries: () => ['run: swings -> this_week'],
        explain: ['Each of the next week’s games: add up how far every team’s playoff chance moves between its two results, and halve it.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: `${gameName(r.matchup)} · ${day(r.gameday)}`, value: r.total_playoff_swing })), { horizontal: true, direct: true, format: (v) => v.toFixed(2), label: 'Playoff places that move on the result' }),
        read: ([rows]) => { const r = rows[Math.min(2, rows.length - 1)]; return ['A longer bar means more is riding on the game. ', { b: gameName(r.matchup) }, ' decides ', { b: r.total_playoff_swing.toFixed(2) }, ` of one playoff place, or ${partWords(r.total_playoff_swing)}.`] },
        say: ([game, value]) => `${game} decides ${value} of one playoff place.`,
        terms: ['Playoff places that move', 'Playoff chance'],
        matters: 'It tells you which games to watch this weekend, even if your own team isn’t playing. You can choose the results yourself under Your picks.',
        method: 'This shows which games matter. It can’t tell you who will win them. Games already played this week drop off at the next update.',
      })),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Explore by conference and division, fate and seeds →' })))
}

function explore() {
  const conf = scope.conference ? `the ${scope.conference}` : 'the league'
  return h('div', { class: 'view wrap' },
    ...viewHead('Explore the race', 'Pick a conference or a division to narrow every chart. The address keeps your choice, so you can share it.'),
    section('Every team’s chances', `Each team’s chance of making the playoffs, winning its division and taking the #1 seed in ${conf}. A tag shows whether it can get there without help.`,
      tile({
        title: 'Each team’s three goals, and whether it controls them', cls: 'span-2',
        sub: '“Controls own fate” means the team gets there if it wins every game it has left. “Needs help” means it also needs other results to go its way.',
        queries: () => [S.tileQuery('standings', scope, known)],
        explain: ['Every team in scope with its record, its three chances and its status for each.'],
        draw: ([rows], body) => table(body, rows, oddsCols, innerWidth < 640 ? 12 : 16),
        finding: ([rows]) => ['The ', { b: nick(rows[0].team_name) }, ` have the best playoff chance in ${conf}. They get in `, { b: times(rows[0].playoff_odds) }, '.'],
        read: ([rows]) => { const r = nearEven(rows, 'playoff_odds'); return ['The ', { b: r.team_name }, ' make the playoffs ', { b: times(r.playoff_odds) }, ' and win their division ', { b: times(r.division_odds) }, '. The tag next to each number shows whether the team can get there by winning its own games.'] },
        terms: ['Playoff chance', 'Seed', 'Bye', 'Controls own fate', 'Needs help'],
        matters: 'Winning the division guarantees a home playoff game. The #1 seed also gets a week off.',
      })),
    section('Who controls their own fate?', 'Teams that reach a goal just by winning every game they have left.',
      tile({
        title: 'Teams that only need to keep winning', cls: 'span-2',
        queries: () => [S.tileQuery('fate', scope, known)],
        explain: ['Teams tagged as controlling their playoff, division or #1 seed fate: they reached it in every one of 4,000 seasons we played out, in which they won every game left.'],
        draw: ([rows], body) => table(body, rows, [
          ['Team', (r) => h('span', {}, h('strong', { text: r.team_name }), h('small', { text: ` ${r.record}` }))],
          ...(innerWidth < 600 ? [] : [['Games left', (r) => r.games_left, 'num']]),
          ['Playoffs', (r) => badge(r.playoff_status, innerWidth < 600)], ['Division', (r) => badge(r.division_status, innerWidth < 600)], [innerWidth < 600 ? 'Bye' : '#1 seed', (r) => badge(r.bye_status, innerWidth < 600)]]),
        method: (innerWidth < 600 ? '“Controls” is short for controls own fate, and “Help” for needs help. ' : '') + 'Each tag comes from playing the season out 4,000 times with that team winning every game it has left. If it reached the goal every time, it controls its own fate. This is a test, so a very rare path could be missed.',
        terms: ['Controls own fate', 'Needs help', 'Seed', 'Bye'],
        matters: 'These teams don’t need help from anyone. They just have to keep winning.',
      })),
    section('Which remaining games decide it?', `Every game left, ranked by how much it matters to the playoff race in ${conf}.`,
      tile({
        title: 'The biggest games left', cls: 'span-2',
        queries: () => [`run: swings -> biggest_games + { ${where(tScope())}order_by: total_playoff_swing desc; limit: 12 }`],
        explain: ['Each remaining game: add up how far the playoff chance of every team shown moves between its two results, and halve it.'],
        sub: 'Click a game to open the page of the team playing at home.',
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: `Week ${r.week} · ${gameName(r.matchup)}`, value: r.total_playoff_swing })), { horizontal: true, direct: true, format: (v) => v.toFixed(2), label: 'Playoff places that move on the result', onPick: (label) => openEntity(rows.find((r) => `Week ${r.week} · ${gameName(r.matchup)}` === label)?.home_team) }),
        finding: ([rows]) => [{ b: gameName(rows[0].matchup) }, ` in week ${rows[0].week} matters most. It decides `, { b: rows[0].total_playoff_swing.toFixed(2) }, ' of one playoff place.'],
        read: ([rows]) => { const r = rows[Math.floor(rows.length / 2)]; return ['A longer bar means more is riding on the game. ', { b: gameName(r.matchup) }, ` in week ${r.week} decides `, { b: r.total_playoff_swing.toFixed(2) }, ` of one playoff place, or ${partWords(r.total_playoff_swing)}.`] },
        say: ([game, value]) => `${game} decides ${value} of one playoff place.`,
        terms: ['Playoff places that move', 'Playoff chance'],
        method: 'This shows which games matter. It can’t tell you who will win them.',
        matters: 'A few late games decide more than whole weeks of others.',
      })),
    section('Where they could finish', 'How often each team finishes in each playoff seed. Seed 1 skips the first round. Seeds 2 to 4 are the other division winners, and 5 to 7 are the best of the rest.',
      tile({
        title: 'Which seed each team gets', cls: 'span-2',
        sub: 'Click a team’s row to open its page.',
        queries: () => [`run: seeds -> seed_grid + { ${where(tScope())}order_by: team, seed }`, S.tileQuery('standings', scope, known)],
        explain: ['Each team’s share of the seasons we played out that end with it in each playoff seed.', 'The teams shown, by playoff chance, for the order of the rows.'],
        draw: ([cells, order], body) => C.heatmap(chartBox(body), order.filter((r) => r.playoff_odds > 0).map((r) => S.ENTITY.label(r.team)), ['1', '2', '3', '4', '5', '6', '7'], cells.map((c) => ({ row: S.ENTITY.label(c.team), col: String(c.seed), value: c.seed_share })), { format: (v) => C.pct(v, 0), label: 'How often each team ends in each seed', onPick: (name) => openEntity(Object.keys(S.NAMES).find((k) => S.NAMES[k] === name)) }),
        read: ([cells]) => { const c = nearEven(cells, 'seed_share'); return ['A darker square means a more likely finish. The ', { b: teamOf(c.team) }, ' finish as seed ', { b: String(c.seed) }, ' ', { b: times(c.seed_share) }, '.'] },
        say: ([where, value]) => { const [team, seed] = where.split(', '); return `${team} finish as seed ${seed} about ${value} of the time.` },
        method: 'Teams that never made the playoffs are left off.',
        terms: ['Seed', 'Bye', 'Playing the season out'],
        matters: 'A higher seed means more home games in the playoffs. Only the #1 seed skips the first round.',
      })),
    section('Who is racing for the first pick?', 'For teams out of the race, the same season play-outs decide next spring’s draft order. The worst record picks first.',
      tile({
        title: 'Who gets the first pick in the draft', cls: 'span-2',
        queries: () => [S.tileQuery('draft', scope, known)],
        explain: ['Teams with at least a 0.1% chance of a top-five pick: their chance of the first pick, of a top-five pick, and their average pick.'],
        draw: ([rows], body) => table(body, rows, [
          ['Team', (r) => h('span', {}, h('strong', { text: r.team_name }), h('small', { text: ` ${r.record}` }))],
          ['First pick', (r) => odds(r.first_pick_odds), 'num'],
          ['Top-five pick', (r) => odds(r.top5_pick_odds), 'num'],
          ...(innerWidth < 600 ? [] : [['Average pick', (r) => r.avg_draft_pick.toFixed(1), 'num']])], 10),
        read: ([rows]) => { const r = nearEven(rows, 'first_pick_odds'); return ['The ', { b: r.team_name }, ' get the first pick ', { b: times(r.first_pick_odds) }, '. They get one of the first five picks ', { b: times(r.top5_pick_odds) }, '.'] },
        terms: ['First pick', 'Top-five pick', 'Playing the season out'],
        matters: 'For a team out of the race, the rest of the season decides where it picks next spring.',
        method: 'When teams finish with the same record, we separate them by who had the easier schedule, then by a coin flip. The NFL has finer rules that we leave out, so teams close together can swap places in the real order.',
      })))
}

function entity() {
  const id = route.id
  const name = S.ENTITY.label(id)
  const q = `'${id}'`
  return h('div', { class: 'view wrap' },
    ...viewHead(name, null, [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${name}`]),
    h('div', { class: 'grid-2' },
      tile({
        title: 'Where the season stands', cls: 'span-2',
        queries: () => [S.entityQuery('standings', id, S.DEFAULT_SCOPE, known)],
        explain: ['This team’s record, its three chances and its status for each.'],
        draw: ([[r]], body) => body.append(h('div', { class: 'kpis kpis--3' },
          ...[['Playoffs', r.playoff_odds, r.playoff_status], ['Division title', r.division_odds, r.division_status], ['#1 seed (bye)', r.bye_odds, r.bye_status]].map(([l, v, st]) =>
            h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: l }), h('div', { class: 'kpi__big', text: odds(v === 0 && st !== 'Eliminated' ? 0.0001 : v) }), h('div', { class: 'kpi__sub' }, badge(st)))))),
        finding: ([[r]]) => [`The ${nick(name)} are ${r.record} with ${r.games_left} games left, and on course for about `, { b: String(Math.round(r.expected_wins)) }, ' wins. They win their conference ', { b: times(r.conference_odds) }, ' and the Super Bowl ', { b: times(r.super_bowl_odds) }, '.'],
        terms: ['Playoff chance', 'Bye', 'Controls own fate', 'Needs help', 'Wins the conference', 'Wins the Super Bowl'],
        matters: 'These are the three things a team plays for in the regular season. The tag under each shows whether the team can do it without help.',
      }),
      tile({
        title: 'Its playoff chance, week by week', cls: 'span-2',
        sub: 'Each point uses only the games played up to that week.',
        queries: () => [`run: team_history -> by_week + { where: team = ${q}; order_by: as_of_week }`],
        explain: ['This team’s chances as they stood after each completed week, each recomputed from only the games played by then.'],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => `Week ${r.as_of_week}`), [
          { name: 'Playoffs', values: rows.map((r) => r.playoff_odds), width: 3, color: '--c1' },
          { name: 'Division', values: rows.map((r) => r.division_odds), color: '--c2' },
          { name: 'Super Bowl', values: rows.map((r) => r.super_bowl_odds), dashed: true, color: '--c3' }], { format: (v) => C.pct(v, 0), label: 'Chance by week' }),
        read: ([rows]) => {
          // The week that moved it most: the step that teaches what a rise or a fall in the line means.
          let k = 1
          for (let i = 2; i < rows.length; i++) if (Math.abs(rows[i].playoff_odds - rows[i - 1].playoff_odds) > Math.abs(rows[k].playoff_odds - rows[k - 1].playoff_odds)) k = i
          if (rows.length < 2) return ['The thick line is the team’s playoff chance. So far it stands at ', { b: times(rows[0].playoff_odds) }, '.']
          return ['The thick line is the team’s playoff chance after each week. The biggest change came in week ', { b: String(rows[k].as_of_week) }, ', when it went from ', { b: C.outOf(rows[k - 1].playoff_odds) }, ' to ', { b: C.outOf(rows[k].playoff_odds) }, '.']
        },
        say: (lines, d) => `After ${String(d.label).replace('Week', 'week')}, the team made the playoffs ${times(d.values[0])}, won the division ${times(d.values[1])} and won the Super Bowl ${times(d.values[2])}.`,
        terms: ['Playoff chance', 'Playing the season out'],
        matters: 'It shows which weeks made or broke the season. Each point only uses what was known at the time.',
      }),
      tile({
        title: 'The games that decide it', cls: 'span-2',
        sub: `The games that matter most to the ${nick(name)}, including ones they don’t play in. Blue is their playoff chance if the game goes their way. Grey is their chance if it doesn’t.`,
        queries: () => [`run: swings -> deciding_games + { where: team = ${q}; order_by: playoff_swing_abs desc; limit: 10 }`],
        explain: ['The remaining games that move this team’s playoff chance most, with its chance under each of the game’s two results.'],
        draw: ([rows], body) => C.dumbbell(chartBox(body), rows.map((r) => ({ id: r.matchup, label: `Week ${r.week} · ${gameName(r.matchup)}`, a: Math.min(r.p_playoffs_if_away_wins, r.p_playoffs_if_home_wins), b: Math.max(r.p_playoffs_if_away_wins, r.p_playoffs_if_home_wins) })), { aName: 'If it goes against them', bName: 'If it goes their way', format: (v) => C.pct(v, 0), diff: (r) => `${Math.round((r.b - r.a) * 100)} in 100`, label: 'Playoff chance under each result' }),
        finding: ([rows]) => { const r = rows[0]; const w = good(r); return [{ b: gameName(r.matchup) }, ` in week ${r.week} matters most. The ${nick(name)} get in `, { b: times(Math.max(r.p_playoffs_if_home_wins, r.p_playoffs_if_away_wins)) }, ` if the ${w} win and `, { b: C.outOf(Math.min(r.p_playoffs_if_home_wins, r.p_playoffs_if_away_wins)) }, ' if they lose.'] },
        read: ([rows]) => {
          const r = rows.find((x) => !x.plays_in_game) || rows[rows.length - 1]
          return ['The wider the gap between the two dots, the more the game matters. ', r.plays_in_game ? '' : `The ${nick(name)} don’t play in `, { b: gameName(r.matchup) }, r.plays_in_game ? ' moves their chance by ' : ', but it still moves their chance by ', { b: `${Math.round(r.playoff_swing_abs * 100)} in 100` }, `. They need the ${good(r)} to win.`]
        },
        say: (lines, d, [rows]) => { const r = rows.find((x) => x.matchup === d.id); const w = r && good(r); const l = r && teamOf(sides(r.matchup)[w === teamOf(sides(r.matchup).home) ? 'away' : 'home']); return r && `${gameName(r.matchup)} in week ${r.week}. The ${nick(name)} get in ${times(d.b)} if the ${w} win and ${C.outOf(d.a)} if the ${l} win.` },
        terms: ['Playoff chance', 'Playing the season out'],
        matters: 'Some of the games that matter most to a team are ones it doesn’t play in.',
        method: 'This shows which games matter. It can’t tell you who will win them. Games that barely move the team’s chance are left out.',
      }),
      tile({
        title: 'Where it could finish',
        queries: () => [`run: seeds -> { where: team = ${q}; group_by: seed; aggregate: seed_share; order_by: seed }`],
        explain: ['The share of the seasons we played out that end with the team in each seed; “Out” is no playoff place.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.seed === 0 ? 'Out' : `Seed ${r.seed}`, value: r.seed_share })), { horizontal: true, direct: true, format: (v) => C.pct(v, 1), label: 'How often the season ends here' }),
        read: ([rows]) => { const r = rows.reduce((a, x) => (x.seed_share > a.seed_share ? x : a)); return ['Each bar is one way the season could end. The most likely is ', { b: r.seed === 0 ? 'missing the playoffs' : `finishing as seed ${r.seed}` }, ', which happens ', { b: times(r.seed_share) }, '.'] },
        say: ([where, value]) => `${where === 'Out' ? 'They miss the playoffs' : `They finish as ${where.toLowerCase()}`} about ${value} of the time.`,
        terms: ['Seed', 'Bye', 'Playing the season out'],
        matters: 'The seed decides who a team plays in the playoffs, and where.',
      }),
      tile({
        title: 'Its place in the draft',
        queries: () => [S.entityQuery('draft_odds', id, S.DEFAULT_SCOPE, known)],
        explain: ['This team’s chance of the first pick and of a top-five pick next spring, if it has at least a 0.1% chance of a top-five pick.'],
        draw: ([rows], body) => rows.length
          ? body.append(h('div', { class: 'kpis' }, ...[['First pick', odds(rows[0].first_pick_odds)], ['Top-five pick', odds(rows[0].top5_pick_odds)], ['Average pick', rows[0].avg_draft_pick.toFixed(1)]].map(([l, v]) =>
            h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: l }), h('div', { class: 'kpi__value', text: v })))))
          : body.append(h('p', { class: 'note', text: `The ${nick(name)} aren’t in the race for a top draft pick.` })),
        empty: `The ${nick(name)} aren’t in the race for a top draft pick. Their record is too good for that.`,
        terms: ['First pick', 'Top-five pick'],
        matters: 'For a team out of the race, the rest of the season decides where it picks.',
        method: 'When teams finish level, we separate them by who had the easier schedule, then by a coin flip. The NFL’s finer rules are left out.',
      }),
      tile({
        title: 'Schedule and results',
        queries: () => [`run: games -> { where: home_team = ${q} or away_team = ${q}; group_by: \`week\`, gameday, matchup, away_score, home_score, winner; order_by: \`week\` }`],
        explain: ['This team’s games, with the score once played.'],
        draw: ([rows], body) => table(body, rows, [['Week', (r) => r.week, 'num'], ['Game', (r) => gameName(r.matchup)], ['Result', (r) => { const home = sides(r.matchup).home === id; return r.winner === null ? day(r.gameday) : `${r.winner === id ? 'Won' : r.winner === 'TIE' ? 'Tied' : 'Lost'} ${home ? r.home_score : r.away_score}–${home ? r.away_score : r.home_score}` }]]),
      })))
}

// ---- Pick the winners: the reader settles up to five of this week's games; every chance is read again, live, from
// only the stored simulated seasons in which those games went that way. Picks live in memory, keyed by slot column. ----
const MAX_PICKS = 5
const FEW_SEASONS = 1000
const chosen = new Map() // slot_col -> 1 (home won) | 0 (away won)
let pickable = null

function setPick(col, v) {
  if (chosen.get(col) === v) chosen.delete(col)
  else if (chosen.has(col) || chosen.size < MAX_PICKS) chosen.set(col, v)
  render()
}

const pickWhere = () => [...chosen].filter(([c]) => /^g\d\d$/.test(c)).map(([c, v]) => `${c} = ${v ? 1 : 0}`)

function picker() {
  const box = h('div', { class: 'picker', 'data-redraw': 'picker' })
  const draw = (rows) => {
    const full = chosen.size >= MAX_PICKS
    box.replaceChildren(
      h('p', { class: 'picker__count' }, ...prose([{ b: `${chosen.size} of ${MAX_PICKS}` }, ' games picked. Tap a team to make it the winner. Tap it again to undo.'])),
      h('ul', { class: 'picker__games' }, ...rows.map((g) => {
        const pick = chosen.get(g.slot_col)
        const btn = (team, v, p) => {
          const b = h('button', { type: 'button', class: `btn pick${pick === v ? ' is-on' : ''}`, 'aria-pressed': String(pick === v), text: `${S.ENTITY.label(team)} ${C.pct(p, 0)}` })
          b.disabled = full && pick === undefined
          b.onclick = () => setPick(g.slot_col, v)
          return b
        }
        return h('li', { class: 'picker__game' }, h('small', { text: day(g.gameday) }), btn(g.away_team, 0, 1 - g.p_home_win), h('span', { class: 'at', text: 'at' }), btn(g.home_team, 1, g.p_home_win))
      })),
      chosen.size ? Object.assign(h('button', { type: 'button', class: 'btn', text: 'Clear picks' }), { onclick: () => { chosen.clear(); render() } }) : '')
  }
  if (pickable) draw(pickable)
  else loadPickable().then(draw)
  return box
}

let pickableP = null
const loadPickable = () => (pickableP ??= query('run: week_games -> pickable').then((rows) => (pickable = rows)))

// The picker's heading names the week, since week_games holds only its unplayed games: late in a week, maybe one.
function pickHead() {
  const title = h('h2', { text: 'This week’s games' })
  const name = (rows) => { if (rows[0]) title.textContent = `Week ${rows[0].week}’s remaining games` }
  if (pickable) name(pickable)
  else loadPickable().then(name)
  return h('div', { class: 'section__head' }, title,
    h('p', { text: 'Games already played this week are counted in the standings and chances. When these are played too, the next update shows next week’s games.' }),
    h('p', { text: 'The number beside each team is how often it wins this game, out of 100.' }))
}

function picks() {
  const w = pickWhere()
  const team = S.scopeClauses(scope, known)
  const qPicked = `run: picks -> team_chances${w.length || team.length ? ` + { where: ${[...w, ...team].join(' and ')} }` : ''}`
  const qBase = `run: picks -> team_chances${team.length ? ` + { where: ${team.join(' and ')} }` : ''}`
  const qMatch = `run: picks -> matching${w.length ? ` + { where: ${w.join(' and ')} }` : ''}`
  const delta = (r, base, k) => {
    const b = base.get(r.team)?.[k] ?? r[k]
    const d = r[k] - b
    return h('span', {}, odds(r[k]), Math.abs(d) >= 0.005 ? h('small', { class: d > 0 ? 'up' : 'down', text: ` ${moved(d)}` }) : '')
  }
  return h('div', { class: 'view wrap' },
    ...viewHead('Pick the winners', 'Choose the winner of up to five of this week’s games. We then count every team’s chances again, using only the times your picks came true.'),
    h('section', { class: 'section' }, pickHead(), picker()),
    section('What your picks do', 'Every team’s chances if your picks come true. The small number shows how far each one moved.',
      tile({
        title: 'Chances after your picks', cls: 'span-2',
        queries: () => [qPicked, qBase, qMatch],
        explain: ['Every team’s chances over the stored seasons that match the picks.', 'The same over all stored seasons, for the change.', 'How many stored seasons match the picks.'],
        draw: ([rows, baseRows, [m]], body) => {
          const base = new Map(baseRows.map((r) => [r.team, r]))
          if (m.seasons < FEW_SEASONS) body.append(h('p', { class: 'warn', role: 'status' }, ...prose(['Your picks came true only ', { b: C.fmt(m.seasons) }, ' times, so these chances are rough. Undo a pick to get a steadier answer.'])))
          table(body, rows, [
            ['Team', (r) => h('strong', { text: r.team_name })],
            ['Playoffs', (r) => delta(r, base, 'p_playoffs'), 'num'],
            ['Division', (r) => delta(r, base, 'p_division'), 'num'],
            ...(innerWidth < 600 ? [] : [['#1 seed', (r) => delta(r, base, 'p_bye'), 'num'], ['Super Bowl', (r) => delta(r, base, 'p_super_bowl'), 'num']])], 16)
        },
        read: ([rows, baseRows]) => {
          // The team the picks moved most: the row that shows what the small number means.
          const base = new Map(baseRows.map((r) => [r.team, r.p_playoffs]))
          const r = rows.reduce((a, x) => (Math.abs(x.p_playoffs - (base.get(x.team) ?? x.p_playoffs)) > Math.abs(a.p_playoffs - (base.get(a.team) ?? a.p_playoffs)) ? x : a))
          const d = r.p_playoffs - (base.get(r.team) ?? r.p_playoffs)
          if (!chosen.size || Math.abs(d) < 0.005) { const e = nearEven(rows, 'p_playoffs'); return ['With no picks made, the ', { b: e.team_name }, ' make the playoffs ', { b: times(e.p_playoffs) }, '. Pick a winner above to see how far each team’s chance moves.'] }
          return ['Your picks moved the ', { b: r.team_name }, ' the most. They now make the playoffs ', { b: times(r.p_playoffs) }, `, which is ${Math.round(Math.abs(d) * 100)} ${d > 0 ? 'more' : 'fewer'} than before.`]
        },
        finding: ([, , [m]]) => (chosen.size ? ['Your ', chosen.size > 1 ? `${chosen.size} picks` : 'pick', ' came true ', { b: C.fmt(m.seasons) }, ' times when we played the season out.'] : ['You haven’t picked anything yet, so these are every team’s chances as they stand.']),
        terms: ['Playing the season out', 'Playoff chance', 'Bye', 'Wins the Super Bowl'],
        matters: 'It answers a fan’s question. What if my team wins and our rival loses?',
        method: 'Nothing new is played out here. We only count the times your picks happened. If your picks are unlikely, few times match and the chances get rough.',
      })))
}

// No records or compare view in this app: the frame keeps the functions, the nav and VIEWS leave them out.
function records() {
  return h('div', { class: 'view wrap' })
}
function compare() {
  return h('div', { class: 'view wrap' })
}

function about() {
  const p = (t) => h('p', {}, ...prose(t))
  const k = known.season
  return h('div', { class: 'view wrap' }, ...viewHead('How the chances are made', 'The sources, how the season is played out, and what that leaves out.'),
    h('div', { class: 'prose' },
      h('h2', { text: 'What the words mean' }),
      h('dl', { class: 'back__terms' }, ...Object.entries(S.TERMS).flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })])),
      h('h2', { text: 'The data' }),
      p(`Every 2026 regular-season game, played and scheduled, from nflverse's schedules release, with results through ${known.run.data_through} (${k.played_count} of ${k.game_count} games). Conferences and divisions from nflverse's teams release. Both are licensed CC BY 4.0; data reshaped. Last rebuilt ${day(known.run.built_at)}.`),
      h('h2', { text: 'The simulation' }),
      p('Each team gets a rating, in points against an average team on a neutral field, from a ridge regression of every 2026 game margin so far, with a fitted home-field edge. Each simulated season draws its ratings from the regression’s uncertainty, so a team that might be better or worse than its record says gets both. A game’s chance is the normal curve of the rating gap.'),
      p('The rest of the season is played out 100,000 times with a fixed random seed. In each, every remaining game is decided by its chance, the standings are ranked with the NFL’s tiebreakers, and seeds 1–7 are given in each conference. Then the bracket is played: wild card 2 v 7, 3 v 6 and 4 v 5 at the higher seed, the #1 seed resting; the divisional round reseeds; the conference finals at the higher seed; the Super Bowl on a neutral field. A team’s chance is its share of those seasons.'),
      p('The 18 teams that miss the playoffs get the draft’s first 18 picks, worst record first, ties broken by lower strength of schedule and then a coin flip.'),
      p('A game’s swing splits the seasons by its result and compares each team’s playoff chance between the two halves. Pick the winners does the same for up to five games at once: it keeps only the stored seasons in which your picks came true and reads every chance again from them.'),
      p('The week-by-week line on each team’s page is recomputed for each completed week: the ratings refitted on only the games played by then and 20,000 seasons played from there, so it shows what was knowable at the time.'),
      p('“Controls own fate” comes from 4,000 more simulations per team in which it wins every remaining game: if it reaches the goal in all of them, it controls its fate. “Clinched” means it reached the goal in every simulated season and in the win-out runs of every rival; “Eliminated” means it never did, even winning out.'),
      h('h2', { text: 'Caveats' }),
      h('ul', {},
        h('li', { text: 'Fate, clinch and elimination flags are simulation tests, not proofs: a path in fewer than about 1 in 4,000 seasons can be missed. A team at 0.0% that still shows “Needs help” has a path the simulation never drew.' }),
        h('li', { text: 'Tiebreakers follow the NFL order: head-to-head, division record, common games (four or more), conference record, strength of victory, strength of schedule. Net points and touchdowns are skipped, and a coin flip settles what is left.' }),
        h('li', { text: 'The draft order skips the NFL’s division and conference draft tiebreaks, so near-ties for a pick can come out differently from the real order.' }),
        h('li', { text: 'No ties are simulated in remaining games; ties already played count as half a win.' }),
        h('li', { text: 'Ratings do not move within a simulated season: no injuries, rest or weather.' }),
        h('li', { text: 'A game with no result in the data when it was fetched counts as unplayed, and as part of “this week” if it is in the next week.' })),
      h('h2', { text: 'Refresh' }),
      p('The app rebuilds itself on Monday, Tuesday and Friday at 15:00 UTC: after Sunday’s games, after Monday night, and after Thursday night. Each run fetches the nflverse files, refits the ratings, plays the season out again and writes a new set of tables; the app reads the newest run.')))
}

function footer() {
  return h('div', {}, h('h2', { text: 'NFL playoff race 2026' }), h('p', { text: 'Data: nflverse schedules and teams (CC BY 4.0), reshaped. Chances from playing the season and its playoffs out 100,000 times on a computer. An independent app, not affiliated with the NFL.' }))
}

boot()
