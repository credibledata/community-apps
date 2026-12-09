import * as S from './scope.js'
import * as C from './charts.js'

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

let epoch = 0
let backs = 0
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
 * tile({ title, sub, cls, queries: () => [q...], explain: [what each query counts, in plain words],
 *        draw: (results, body) => void or a promise, finding: (results) => sentence or prose() parts,
 *        method: what the card leaves out and why, note })
 * Once loaded, a card is drawn again in place when the scope changes: its chart stays, dimmed, until the new rows
 * arrive, then its marks move, its numbers count, and its body eases to its new height.
 */
function tile(spec) {
  const { title, sub, cls = '', note } = spec
  let current = spec
  const body = h('div', { class: 'card__body' }, h('div', { class: 'state state--loading', text: 'Loading' }))
  const found = h('p', { class: 'card__finding' })
  const methodEl = h('p', { class: 'card__method', text: spec.method || '' })
  let results = []
  // The info mark turns the card over to how it is made: what it covers and leaves out, each query with what it
  // counts and its rows, and, inside Credible, a question to Credible's agent about it.
  const backId = `back-${++backs}`
  const back = h('div', { class: 'card__back', id: backId, role: 'region', 'aria-label': `How “${title}” is made`, hidden: true })
  const info = h('button', { type: 'button', class: 'card__info', 'aria-expanded': 'false', 'aria-controls': backId, 'aria-label': `How “${title}” is made`, title: 'How it’s made' }, infoIcon())
  let status = 'loading' // 'loading', 'ok', or the error's message: what the back says about the rows
  const fill = () => back.replaceChildren(...howMade(current, results, found.textContent, title, status))
  // The back opens as a circle growing out of the info mark and closes back into it; the card keeps its height.
  let turning = null
  const flip = (open) => {
    // Closing with focus inside the back would drop it to the page: it goes back to the info mark first.
    if (!open && back.contains(document.activeElement)) info.focus()
    const head = card.querySelector('.card__head')
    const front = [...card.children].filter((el) => el !== head && el !== back)
    turning?.cancel()
    turning = null
    if (open) {
      const top = head.offsetTop + head.offsetHeight
      back.style.setProperty('--back-top', `${top}px`)
      back.classList.toggle('card__back--float', card.offsetHeight - top < 240)
      fill()
      back.hidden = false
      back.scrollTop = 0
    }
    card.classList.toggle('card--back', open)
    info.setAttribute('aria-expanded', String(open))
    info.setAttribute('aria-label', open ? `Close how “${title}” is made` : `How “${title}” is made`)
    info.title = open ? 'Close' : 'How it’s made'
    for (const el of front) el.inert = open
    const done = () => {
      if (!open) back.hidden = true
    }
    if (!C.MOTION) return done()
    const r = info.getBoundingClientRect()
    const box = back.getBoundingClientRect()
    const cx = r.left + r.width / 2 - box.left
    const cy = r.top + r.height / 2 - box.top
    const rad = Math.ceil(Math.hypot(Math.max(cx, box.width - cx), Math.max(cy, box.height - cy)))
    const small = `circle(0px at ${cx}px ${cy}px)`
    const big = `circle(${rad}px at ${cx}px ${cy}px)`
    turning = back.animate({ clipPath: open ? [small, big] : [big, small] }, { duration: open ? 420 : 280, easing: open ? 'cubic-bezier(.2,.7,.3,1)' : 'cubic-bezier(.4,0,.7,.2)' })
    turning.onfinish = () => {
      turning = null
      done()
    }
  }
  const isOpen = () => info.getAttribute('aria-expanded') === 'true'
  info.onclick = () => flip(!isOpen())
  const card = h(
    'article',
    { class: `card ${cls}`, 'data-key': `${cls}|${title}` },
    h('div', { class: 'card__head' }, h('h3', { class: 'card__title', text: title }), info),
    back,
    sub && h('p', { class: 'card__sub', text: sub }),
    body,
    found,
    spec.method && methodEl,
    note && h('div', { class: 'card__foot' }, h('span', { text: note }))
  )
  card.__spec = spec
  card.addEventListener('keydown', (e) => e.key === 'Escape' && isOpen() && flip(false))
  const run = (updating) => {
    const mine = epoch
    const s = current
    card.__loaded = true
    status = 'loading'
    if (updating) card.classList.add('is-updating')
    return Promise.all(s.queries().map(query))
      .then((rs) => {
        if (mine !== epoch) return
        results = rs
        const was = updating ? snapshot(body) : null
        if (updating) {
          // Emptying the body while a mark in it has focus lets the browser lay out a shorter page and move the
          // scroll: the focus goes first, and the body keeps its height until the new chart is in.
          if (body.contains(document.activeElement)) document.activeElement.blur()
          body.style.minHeight = `${was.height}px`
          body.__pool = [...body.querySelectorAll('.chart')]
        }
        body.replaceChildren()
        if (!results[0]?.length) {
          body.style.minHeight = ''
          body.append(h('div', { class: 'state', text: 'Nothing matches these filters.' }))
          return
        }
        // The chart first: a finding that cannot be written for this scope leaves its line empty, never the card.
        const drawn = s.draw(results, body)
        try {
          if (s.finding) found.replaceChildren(...prose(s.finding(results)))
        } catch (err) {
          found.replaceChildren()
          console.error(`[${title}] finding`, err)
        }
        return Promise.resolve(drawn).then(() => {
          body.__pool = null
          body.style.minHeight = ''
          if (was) settleInPlace(body, was)
        })
      })
      .then(() => {
        if (mine !== epoch) return
        status = 'ok'
        card.dataset.loaded = '1'
        if (!back.hidden) {
          // Opened while loading: now it has the rows. Focus inside the back goes to the info mark first.
          if (back.contains(document.activeElement)) info.focus()
          fill()
        }
      })
      .finally(() => mine === epoch && card.classList.remove('is-updating'))
      .catch((err) => {
        if (mine !== epoch) return
        body.replaceChildren(h('div', { class: 'state state--error', text: `Could not load: ${err.message}` }))
        status = err.message || 'an error'
        results = []
        if (!back.hidden) fill()
        console.error(`[${title}]`, err)
      })
  }
  card.__load = () => run(false)
  const respec = (next) => {
    current = card.__spec = next
    if (next.method) methodEl.textContent = next.method
  }
  card.__respec = respec // not loaded yet: it draws with the new scope when it comes into view
  card.__update = (next) => {
    respec(next)
    flip(false)
    return run(true)
  }
  return card
}

/** What a card body showed before it is drawn again: its height, its headline numbers, where each ranked row sat. */
function snapshot(body) {
  const rows = new Map()
  for (const tr of body.querySelectorAll('tr[data-id]')) {
    const bar = tr.querySelector('.rt__bar i')
    rows.set(tr.dataset.id, { top: tr.getBoundingClientRect().top, bar: bar?.getBoundingClientRect().width, num: tr.querySelector('.rt__bar span')?.textContent })
  }
  return { height: body.offsetHeight, numbers: [...body.querySelectorAll('.kpi__value')].map((n) => n.textContent), rows }
}

/** After a card is drawn again: its height eases to the new one, numbers count, rows slide to their new places. */
function settleInPlace(body, was) {
  if (!C.MOTION) return
  const ease = { duration: C.DUR, easing: 'cubic-bezier(.2,.7,.3,1)' }
  const height = body.offsetHeight
  if (Math.abs(height - was.height) > 4) body.animate([{ height: `${was.height}px`, overflow: 'hidden' }, { height: `${height}px`, overflow: 'hidden' }], ease)
  ;[...body.querySelectorAll('.kpi__value')].forEach((n, i) => was.numbers[i] !== undefined && C.countTo(n, was.numbers[i], n.textContent))
  for (const tr of body.querySelectorAll('tr[data-id]')) {
    const old = was.rows.get(tr.dataset.id)
    if (!old) {
      tr.animate([{ opacity: 0 }, { opacity: 1 }], ease)
      continue
    }
    const dy = old.top - tr.getBoundingClientRect().top
    if (Math.abs(dy) > 1) tr.animate([{ transform: `translateY(${dy}px)` }, { transform: 'none' }], ease)
    const bar = tr.querySelector('.rt__bar i')
    if (bar && old.bar !== undefined) bar.animate([{ width: `${old.bar}px` }, { width: `${bar.getBoundingClientRect().width}px` }], ease)
    const num = tr.querySelector('.rt__bar span')
    if (num && old.num) C.countTo(num, old.num, num.textContent)
  }
}

function infoIcon() {
  const ns = 'http://www.w3.org/2000/svg'
  const svg = document.createElementNS(ns, 'svg')
  svg.setAttribute('viewBox', '0 0 16 16')
  svg.setAttribute('aria-hidden', 'true')
  // The ring stays; inside it the i turns into a cross while the card shows its back (styles.css).
  const glyph = (cls, parts) => {
    const g = document.createElementNS(ns, 'g')
    if (cls) g.setAttribute('class', cls)
    for (const [tag, attrs] of parts) {
      const el = document.createElementNS(ns, tag)
      for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v)
      g.append(el)
    }
    return g
  }
  svg.append(
    glyph(null, [['circle', { cx: 8, cy: 8, r: 6.5 }]]),
    glyph('i', [['path', { d: 'M8 7.2v4' }], ['circle', { cx: 8, cy: 4.9, r: 0.6, class: 'dot' }]]),
    glyph('x', [['path', { d: 'M5.9 5.9l4.2 4.2M10.1 5.9l-4.2 4.2' }]])
  )
  return svg
}

/** The back of a card: how it is made. */
function howMade(spec, results, finding, title, status = 'ok') {
  const part = (head, ...kids) => h('section', { class: 'back__part' }, h('h4', { text: head }), ...kids)
  // What the card's own queries apply, read from the queries themselves: a filter whose clause is in none of them
  // (the card ignores it, or always shows the whole) is said to be left out, never claimed.
  const qs = spec.queries()
  const keys = Object.keys(S.SCOPE || {})
  const applied = (key) => {
    const [clause] = S.scopeClauses(scope, known, keys.filter((k) => k !== key))
    if (!clause) return false
    // The clause as a whole expression, never part of a longer name or after a "not".
    const re = new RegExp(`(?<!not\\s)(?<![\\w.])${clause.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?![\\w.])`)
    return qs.some((q) => re.test(q))
  }
  const set = S.scopeChips(scope)
  const chips = set.filter((c) => applied(c.key)).map((c) => c.label)
  // An entity's page, or Compare, narrows every query to its entities before any filter.
  if (S.ENTITY && route.view === S.ENTITY.view && route.id != null) chips.unshift(S.ENTITY.label(route.id))
  if (route.view === 'compare' && route.compare?.length) chips.unshift(route.compare.map((id) => (S.ENTITY ? S.ENTITY.label(id) : id)).join(' against '))
  const ignored = set.filter((c) => !applied(c.key)).map((c) => c.label)
  return [
    spec.sub && part('What it shows', h('p', { text: spec.sub })),
    part('What it covers', h('p', { text: `${chips.length ? `${chips.join(', ')}.` : 'All of the data.'}${ignored.length ? ` It does not apply the filter${ignored.length > 1 ? 's' : ''} ${ignored.join(', ')}.` : ''}` })),
    spec.method && part('What it leaves out', h('p', { text: spec.method })),
    part('How it is counted', working(qs, spec.explain || [], results, status)),
    inCredible() && h('button', { type: 'button', class: 'btn back__ask', text: 'Ask Credible about this', onclick: () => askCredible(
      `${document.title}, "${title}": ${finding ? `${finding} ` : ''}What is behind this, and what should I look at next?`,
      { scope: { package: decodeURIComponent(location.pathname.match(/\/packages\/([^/]+)/)?.[1] || ''), model: S.MODEL }, view: { type: 'card', id: title, title },
        entities: [{ kind: 'source', name: S.SOURCE }], items: [{ label: 'what it covers', value: chips.join(', ') || 'everything' }, ...qs.slice(0, 3).map((q, i) => ({ label: `query ${i + 1}`, value: q.slice(0, 900) }))] }) }),
  ].filter(Boolean)
}

/** True inside Credible's viewer: in a frame, on a Credible data host ("data" or "<env>-data"). */
function inCredible(loc = location) {
  const parts = loc.host.split('.')
  const plane = parts[1] || ''
  return window.parent !== window && parts.length >= 3 && (plane === 'data' || plane.endsWith('-data'))
}
/** Credible's own address, the app host beside this data host: the only origin it accepts a message from us at. */
function credibleOrigin() {
  const parts = location.host.split('.')
  parts[1] = parts[1].replace(/data$/, 'app')
  return `${location.protocol}//${parts.join('.')}`
}
/** Tells Credible's agent what the reader is looking at: the view, its entity and the filters set. Credible keeps it
 *  for every question asked after it, typed into its own chat as well as sent from a card, until the next one. */
let sharedView = ''
function shareView() {
  if (!inCredible()) return
  const title = $('#main .view-title')?.textContent || document.title
  const filters = S.scopeChips(scope, S.skipFor(route.view)).map((c) => c.label)
  const c = { scope: { package: decodeURIComponent(location.pathname.match(/\/packages\/([^/]+)/)?.[1] || ''), model: S.MODEL },
    view: { type: 'view', id: `${route.view}${route.id != null ? `/${route.id}` : ''}`.slice(0, 200), title: title.slice(0, 200) },
    entities: [{ kind: 'source', name: S.SOURCE }],
    items: [{ label: 'filters', value: (filters.join(', ') || 'none').slice(0, 900) },
      ...(route.compare?.length ? [{ label: 'comparing', value: route.compare.join(', ').slice(0, 900) }] : [])] }
  const text = JSON.stringify(c)
  if (text === sharedView) return
  sharedView = text
  window.parent.postMessage({ type: 'credible:chat-context', context: c }, credibleOrigin())
}
/** Opens Credible's chat with `prompt`, after attaching `context`; Credible drops a context over 8,000 characters. */
function askCredible(prompt, context) {
  const text = String(prompt ?? '').trim().slice(0, 4000)
  if (!text || !inCredible()) return false
  const origin = credibleOrigin()
  sharedView = ''
  let c = context
  while (JSON.stringify(c).length > 7800 && (c.items || []).length > 1) c = { ...c, items: c.items.slice(0, -1) }
  if (JSON.stringify(c).length > 7800) c = { scope: c.scope, view: { ...c.view, id: String(c.view.id).slice(0, 200), title: String(c.view.title).slice(0, 200) } }
  window.parent.postMessage({ type: 'credible:chat-context', context: c }, origin)
  window.parent.postMessage({ type: 'credible:chat-message', prompt: text }, origin)
  return true
}

/** The working behind a card: for each query, what it counts, the query itself, and the rows it returned. */
function working(qs, explain, results, status = 'ok') {
  // A date comes back as midnight UTC (2020-10-03T00:00:00.000Z): show the day; a time of day stays as it came.
  const cell = (v) => (v === null || v === undefined ? '∅' : typeof v === 'number' ? String(Number.isInteger(v) ? v : Number(v.toPrecision(4))) : /^\d{4}-\d\d-\d\dT00:00:00(\.000)?Z$/.test(v) ? String(v).slice(0, 10) : String(v))
  return h('div', { class: 'working' }, ...qs.map((q, i) => {
    // Rows only from an answer to this query: while it loads, or when it failed, there are none to show.
    const rows = status === 'ok' ? results[i] || [] : []
    const cols = rows.length ? Object.keys(rows[0]) : []
    const said = status === 'loading' ? 'Loading.' : status !== 'ok' ? `Could not load: ${status}` : `${rows.length} row${rows.length === 1 ? '' : 's'}${rows.length > 100 ? ', the first 100 shown' : ''}`
    return h('div', { class: 'working__item' },
      explain[i] && h('p', { text: explain[i] }),
      h('pre', { text: q }),
      h('span', { class: status !== 'ok' && status !== 'loading' ? 'state--error' : null, text: said }),
      cols.length > 0 && h('button', { type: 'button', class: 'btn btn--small', text: 'Download CSV', onclick: () => downloadCsv(rows, cols, i) }),
      cols.length > 0 && h('div', { class: 'working__rows' }, h('table', {},
        h('thead', {}, h('tr', {}, ...cols.map((c) => h('th', { text: c })))),
        h('tbody', {}, ...rows.slice(0, 100).map((r) => h('tr', {}, ...cols.map((c) => h('td', { class: typeof r[c] === 'number' ? 'num' : null, text: cell(r[c]) }))))))))
  }))
}

/** Every row a query returned, as a CSV file the reader saves: the numbers behind a card, unrounded. */
function downloadCsv(rows, cols, i) {
  // Quoted where a spreadsheet would split or run it: commas, quotes, line breaks, a leading = + - @.
  const cell = (v) => {
    const t = v === null || v === undefined ? '' : String(v)
    return /[",\n\r]|^[=+\-@]/.test(t) ? `"${(/^[=+\-@]/.test(t) ? `'${t}` : t).replace(/"/g, '""')}"` : t
  }
  const text = [cols, ...rows.map((r) => cols.map((c) => r[c]))].map((r) => r.map(cell).join(',')).join('\r\n')
  const a = h('a', { href: URL.createObjectURL(new Blob([text], { type: 'text/csv' })), download: `${document.title.replace(/\W+/g, '-').toLowerCase()}-${i + 1}.csv` })
  document.body.append(a)
  a.click()
  setTimeout(() => (URL.revokeObjectURL(a.href), a.remove()), 0)
}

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
  // in the lead chart's card (.lead) and the headline numbers card (cls: 'numbers') against that card's own views.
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
    ...checked.filter((c) => c.dataset.loaded).map((c) => ({ nodes: [...c.querySelectorAll('.kpi__value, .kpi__sub strong, .card__finding :is(strong, b)')], qs: c.__spec.queries() })),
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
    const [years, industries, firms] = await Promise.all([
      query('run: company_quarters -> { aggregate: lo is min(yr), hi is max(yr), latest is max(quarter_label) }'),
      query('run: companies -> { group_by: industry; where: industry is not null; order_by: industry }'),
      query('run: companies -> { group_by: cik_id, short_name; order_by: short_name }'),
    ])
    known.years = [years[0].lo, years[0].hi]
    known.latest = years[0].latest
    const values = (rows, f) => rows.map((r) => r[f]).filter((v) => v !== null && v !== undefined)
    known.industry = values(industries, 'industry')
    known.entity = firms.map((r) => String(r.cik_id))
    for (const r of firms) S.NAMES.set(String(r.cik_id), r.short_name)
  } catch (err) {
    $('#main').replaceChildren(h('div', { class: 'wrap state state--error', text: `Could not reach the model: ${err.message}` }))
    if (new URLSearchParams(location.search).has('check')) checkBanner([`Could not reach the model: ${err.message}`])
    return
  }
  ;({ route, scope } = S.parseHash(location.hash, known))
  history.replaceState(null, '', S.buildHash(route, scope))
  $('#footer').replaceChildren(footer())
  $('#data-through').textContent = `Filings through ${known.latest}`
  render()
  if (new URLSearchParams(location.search).has('check')) selfCheck()
}

// ---- Views: ADAPT. Each returns one element; tiles inside it load as they near the screen. ----

/** A view's head: crumbs, a kicker naming the view (shown by the light headers' looks), its title and lede. */
function viewHead(title, lede, crumbs) {
  const kicker = $(`.app-nav a[data-view="${route.view}"]`)?.textContent || ''
  return [crumbs && h('p', { class: 'crumbs' }, ...crumbs), h('p', { class: 'kicker', text: kicker }), h('h1', { class: 'view-title', text: title }), lede && h('p', { class: 'lede' }, ...prose(lede))]
}

function overview() {
  // The first screen: what a stranger who opens the app from a post sees before scrolling, on a phone as on a
  // desktop. The headline is the strongest true finding, a sentence with its number and what it is compared with;
  // under it, what the data is and what changed in its latest period; the one chart that shows the headline; and the
  // box that finds the reader's own entity. Every word comes from the rows of bare views of the headline source, which
  // each sentence names in data-query, so the headline check (?check=1) can test each number and that all of it fits.
  const qK = `run: ${S.HEADLINE} -> kpis`
  const headline = h('h1', { class: 'headline', 'data-query': qK })
  const dek = h('p', { class: 'dek', 'data-query': qK })
  const changed = h('p', { class: 'changed', 'data-query': qK })
  query(qK).then(([k]) => {
    headline.replaceChildren(...prose(['The five biggest cloud companies spent ', { b: bn(k.capex_latest_bn, 0) }, ` on capex in ${k.latest_label}, more than the `, { b: bn(k.ocf_latest_bn, 0) }, ' their operations brought in.']))
    dek.replaceChildren(...prose(['As AI stocks and AI debt sell off: Microsoft, Alphabet, Amazon, Meta and Oracle, from their SEC filings through ', k.latest_label, '.']))
    changed.replaceChildren(...prose([`${k.latest_label}: capex up `, { b: C.pct(k.capex_yoy, 0) }, ` on ${k.year_before_label}, revenue up `, { b: C.pct(k.revenue_yoy, 0) }, '.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Find a company' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a name, such as Nvidia', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  const qCash = `run: ${S.HEADLINE} -> cash_by_quarter`
  // The Oracle card states what capex_ranking returns, so its claim follows the data.
  const oracleLead = leadin('Oracle', ['Capex against revenue over the latest four quarters'], linkTo('company', '1341439'))
  query(`run: ${S.SOURCE} -> capex_ranking`).then((rows) => {
    const o = rows.find((r) => String(r.cik) === '1341439')
    if (!o || !Number.isFinite(o.capex_to_revenue)) return
    const pc = Math.round(o.capex_to_revenue * 100)
    $('.kicker', oracleLead).textContent = pc >= 100 ? 'Capex above revenue' : 'Capex against revenue'
    $('.leadin__text', oracleLead).replaceChildren(...prose(['Oracle spent ', { b: `${pc}%` }, ' of its revenue on capex over the latest four quarters']))
  })
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, changed,
      tile({
        title: 'Big Five capex against operating cash flow, US$bn a quarter', cls: 'lead',
        queries: () => [qCash],
        explain: ['The five companies\' capex and operating cash flow each calendar quarter, summed.'],
        draw: ([rows], body) => {
          rows = rows.filter((r) => r.qtr >= '2019')
          C.lines(chartBox(body), rows.map((r) => r.quarter_label), [
            { name: 'Capex', values: rows.map((r) => r.capex_bn), color: '--accent', width: 3 },
            { name: 'Operating cash flow', values: rows.map((r) => r.ocf_bn), color: '--text-muted' },
          ], { height: innerWidth < 640 ? 140 : 170, format: (v) => bn(v, 0), maxTicks: 6 })
        },
        finding: ([rows]) => {
          const last = rows[rows.length - 1]
          return [last.quarter_label, ': capex ', { b: bn(last.capex_bn, 1) }, ', operating cash flow ', { b: bn(last.ocf_bn, 1) }, '.']
        },
        method: 'From 2019. Oracle\'s fiscal quarters end a month before the calendar quarter they are counted in.',
      }),
      find),
    h('div', { class: 'answer' },
      tile({
        title: 'The Big Five, latest quarter', cls: 'numbers span-2',
        queries: () => [qK],
        explain: ['Capex, revenue, operating cash flow and free cash flow of the five, in the latest calendar quarter all five have reported, against the same quarter a year earlier and the 2015–2022 average.'],
        draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
          kpi('Capex', bn(k.capex_latest_bn, 1), ['against ', { b: bn(k.capex_year_before_bn, 1) }, ` in ${k.year_before_label}`], true),
          kpi('Free cash flow', bn(k.fcf_latest_bn, 1), ['against ', { b: bn(k.fcf_year_before_bn, 1) }, ` in ${k.year_before_label}`]),
          kpi('Capex per $ of operating cash', num(k.capex_to_ocf_latest, 2), ['operating cash flow ', { b: bn(k.ocf_latest_bn, 1) }]),
          kpi('Capex, average quarter 2015–2022', bn(k.avg_2015_2022_bn, 1), ['before the AI buildout; ', { b: bn(k.capex_latest_bn, 1) }, ' now']))),
        method: 'Free cash flow is operating cash flow minus capex; finance-lease payments are not subtracted.',
      })),
    questions(qK),
    h('section', { class: 'section' }, h('div', { class: 'section__head' }, h('h2', { text: 'Start here' }), h('p', { text: 'Three ways into the filings.' })),
      h('div', { class: 'leadins' },
        leadin('The biggest spender', ['Amazon, the most capex of any company over the latest four quarters'], linkTo('company', '1018724')),
        oracleLead,
        leadin('Four of the five side by side', ['Microsoft, Alphabet, Amazon and Meta in Compare'], S.buildHash({ view: 'compare', id: null, compare: FIVE.slice(0, 4) }, scope)))),
    news(),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Explore the data →' })))
}

/** The brief's questions, each in a line with its answer from a bare view of the headline source, and where the app shows it. */
function questions(qK) {
  const qF = `run: ${S.HEADLINE} -> financing_by_year`
  const qR = `run: ${S.HEADLINE} -> real_economy_by_quarter`
  const line = (q, where, href) => {
    const a = h('span', { class: 'q-answer' })
    const el = h('li', { 'data-query': where }, h('strong', { class: 'q-q', text: q }), ' ', a, ' ', h('a', { href, text: 'See it →' }))
    return [el, a]
  }
  const [l1, a1] = line('How much are they spending?', `run: ${S.HEADLINE} -> kpis`, linkTo('explore'))
  const [l2, a2] = line('Can they afford it?', `run: ${S.HEADLINE} -> kpis`, linkTo('explore'))
  const [l3, a3] = line('How is it paid for?', qF, linkTo('explore'))
  const [l4, a4] = line('What does it build?', qR, linkTo('explore'))
  query(qK).then(([k]) => {
    a1.replaceChildren(...prose([{ b: bn(k.capex_latest_bn, 1) }, ` in ${k.latest_label}, against an average of `, { b: bn(k.avg_2015_2022_bn, 1) }, ' a quarter in 2015–2022.']))
    a2.replaceChildren(...prose(['Not from operations alone any more: ', { b: num(k.capex_to_ocf_latest, 2) }, ` of capex per dollar of operating cash in ${k.latest_label}, and free cash flow of `, { b: bn(k.fcf_latest_bn, 1) }, ' against ', { b: bn(k.fcf_year_before_bn, 1) }, ` in ${k.year_before_label}.`]))
  })
  query(qF).then((rows) => {
    const l = rows[rows.length - 1], p = rows[rows.length - 2]
    a3.replaceChildren(...prose(['More with debt: net debt issued ', { b: bn(l.net_debt_issued_bn, 1) }, ` in ${l.yr} to September, against `, { b: bn(p.net_debt_issued_bn, 1) }, ` in all of ${p.yr}; buybacks fell to `, { b: bn(l.buybacks_bn, 1) }, '.']))
  })
  query(qR).then((rows) => {
    const l = rows[rows.length - 1], y = rows[rows.length - 5]
    a4.replaceChildren(...prose(['US data-center construction ran at ', { b: bn(l.dc_construction_bn, 1) }, ` in ${l.quarter_label}, against `, { b: bn(y.dc_construction_bn, 1) }, ` in ${y.quarter_label}.`]))
  })
  return h('section', { class: 'section' }, h('div', { class: 'section__head' }, h('h2', { text: 'The questions' }), h('p', { text: 'What a reader asks about the buildout, answered from the filings.' })),
    h('ul', { class: 'questions' }, l1, l2, l3, l4))
}

function leadin(kicker, text, href) {
  return h('a', { class: 'leadin card', href }, h('span', { class: 'kicker', text: kicker }), h('span', { class: 'leadin__text' }, ...prose(text)), h('span', { class: 'leadin__go', text: '→' }))
}

/** The articles the app responds to: outlet, date and headline as the brief gives them. The brief gave no links. */
function news() {
  const items = [
    ['Markets', '7 December 2026', 'Nvidia shares fell sharply.'],
    ['Yahoo Finance', '6 December 2026', 'Strategists debate whether the AI trade is a bubble that is “deflating, not bursting”.'],
    ['Morningstar', '4 December 2026', 'Strong demand keeps the big cloud companies building.'],
    ['Reuters', '2 December 2026', 'An AI debt selloff over how the buildout is paid for.'],
  ]
  return h('section', { class: 'section' }, h('div', { class: 'section__head' }, h('h2', { text: 'In the news' }), h('p', { text: 'The reports this app responds to.' })),
    h('ul', { class: 'news' }, ...items.map(([o, d, t]) => h('li', {}, h('span', { class: 'news__meta', text: `${o} · ${d}` }), h('span', { class: 'news__title', text: t })))))
}

/** A number at fixed decimals, with thousands separators. */
/** US$ billions, with the minus sign before the dollar sign. */
const bn = (v, d = 1) => `${v < 0 ? '−' : ''}$${num(Math.abs(v), d)}bn`
const num = (v, d = 0) => (Number.isFinite(v) ? v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }) : 'n/a')

function kpi(label, value, sub, accent = false) {
  return h('div', { class: `kpi${accent ? ' kpi--accent' : ''}` }, h('div', { class: 'kpi__label', text: label }), h('div', { class: 'kpi__value', text: value }), h('div', { class: 'kpi__sub' }, ...prose(sub)))
}

/** Click a year or quarter on a time axis: the scope narrows to that year, and a second click clears it. */
const pickYear = (label) => {
  const y = Number(String(label).slice(0, 4))
  if (!Number.isInteger(y)) return
  setScope(scope.from === y && scope.to === y ? { from: null, to: null } : { from: y, to: y })
}
/** Drag across a time axis: the scope narrows to the years the drag covers; a click outside it clears them. */
const brushYears = (a, b) => setScope(a === null ? { from: null, to: null } : { from: Number(String(a).slice(0, 4)), to: Number(String(b).slice(0, 4)) })
/** The years in scope as a band over a time axis, from its first label in the from-year to its last in the to-year. */
const yearBand = (labels) => {
  if (scope.from === null && scope.to === null) return undefined
  const inYears = labels.filter((l) => (scope.from === null || Number(String(l).slice(0, 4)) >= scope.from) && (scope.to === null || Number(String(l).slice(0, 4)) <= scope.to))
  return inYears.length ? { from: inYears[0], to: inYears[inYears.length - 1] } : undefined
}
const yearSel = () => (scope.from !== null && scope.from === scope.to ? scope.from : null)
const FIVE = ['789019', '1652044', '1018724', '1326801', '1341439']

function explore() {
  const T = (id, extra = '') => S.tileQuery(id, scope, known, extra)
  return h('div', { class: 'view wrap' },
    ...viewHead('Explore', 'Capex, cash and financing for every large US-listed company, from its SEC filings. Click or drag across years, click an industry or a company, to narrow every card.'),
    section('The Big Five doubled their capex in a year', 'Each company’s capex per calendar quarter, and its last four quarters against the four before.',
      tile({
        title: 'Capex per quarter, US$bn', sub: 'From 2019; each panel on its own scale.', cls: 'span-2',
        queries: () => [T('multiples', 'where: companies.is_big_five and qtr >= @2019-01-01')],
        explain: ['Each of the five companies\' capex in each calendar quarter.'],
        draw: ([rows], body) => {
          const by = d3.group(rows, (r) => r.short_name)
          C.multiples(chartBox(body), [...by].map(([name, rs]) => ({ title: name, xs: rs.map((r) => r.quarter_label), values: rs.map((r) => r.capex_bn), accent: true })), { format: (v) => bn(v) })
        },
        finding: ([rows]) => {
          const last = d3.max(rows, (r) => r.quarter_label)
          const top = rows.filter((r) => r.quarter_label === last).sort((a, b) => b.capex_bn - a.capex_bn)[0]
          return top ? [`In ${last}, `, { b: top.short_name }, ' spent the most: ', { b: bn(top.capex_bn) }, '.'] : 'No quarters in this scope.'
        },
        method: 'Oracle\'s fiscal quarters end a month before the calendar quarter they are counted in. A quarter a company has not filed is missing, not zero.',
      }),
      tile({
        title: 'Capex growth against revenue growth', sub: 'Latest four quarters on the four before, the 15 biggest spenders that filed all eight.',
        queries: () => [T('growth', 'order_by: capex_latest_bn desc; limit: 15')],
        explain: ['Capex and revenue over 2025-Q4 to 2026-Q3, each against 2024-Q4 to 2025-Q3.'],
        draw: ([rows], body) => C.dumbbell(chartBox(body), rows.map((r) => ({ id: String(r.cik), label: r.short_name, a: r.revenue_growth, b: r.capex_growth })), {
          aName: 'Revenue', bName: 'Capex', aColor: '--text-muted', bColor: '--accent', format: (v) => C.pct(v, 0), onPick: openEntity,
          diff: (r) => `${r.b >= r.a ? "+" : "−"}${Math.abs(Math.round((r.b - r.a) * 100))} pts`,
        }),
        finding: ([rows]) => {
          const faster = rows.filter((r) => r.capex_growth > r.revenue_growth).length
          return [{ b: String(faster) }, ' of ', { b: String(rows.length) }, ' grew capex faster than revenue.']
        },
        method: 'Growth is the ratio of the two four-quarter totals, minus one. The period is fixed, so the year filters do not apply.',
      }),
      tile({
        title: 'Change in free cash flow, US$bn', sub: 'Latest four quarters against the four before, the 20 biggest spenders.',
        queries: () => [T('growth', 'order_by: capex_latest_bn desc; limit: 20')],
        explain: ['Operating cash flow minus capex, 2025-Q4 to 2026-Q3, less the same for 2024-Q4 to 2025-Q3.'],
        draw: ([rows], body) => C.divergingBars(chartBox(body), rows.map((r) => ({ id: String(r.cik), label: r.short_name, value: r.fcf_latest_bn - r.fcf_prior_bn, strong: r.is_big_five }))
          .sort((a, b) => a.value - b.value), { format: (v) => `${v >= 0 ? '+' : '−'}${bn(Math.abs(v))}`, good: 'rise', onPick: openEntity }),
        finding: ([rows]) => {
          const fell = rows.filter((r) => r.fcf_latest_bn < r.fcf_prior_bn).length
          return [{ b: String(fell) }, ' of the ', { b: String(rows.length) }, ' biggest spenders kept less free cash than a year before.']
        },
        method: 'Finance-lease payments are not subtracted, so free cash flow is if anything overstated for companies that lease data centers.',
      })),
    section('Capex now outruns operating cash', 'Capex per dollar of operating cash flow, quarter by quarter: the Big Five against every company in scope.',
      tile({
        title: 'Capex per $1 of operating cash flow', sub: 'Above 1, capex exceeds the cash operations bring in. Drag across quarters to narrow the other cards to their years.', cls: 'span-2',
        queries: () => [S.tileQuery('ratio', scope, known, 'where: companies.is_big_five', ['big5', 'industry']), T('ratio')],
        explain: ['Total capex over total operating cash flow each quarter, over company-quarters reporting both: the Big Five, then every company in scope.'],
        draw: ([five, all], body) => {
          const m = new Map(all.map((r) => [r.quarter_label, r.capex_to_ocf]))
          five = five.filter((r) => r.qtr >= '2017')
          C.lines(chartBox(body), five.map((r) => r.quarter_label), [
            { name: 'Big Five', values: five.map((r) => r.capex_to_ocf), color: '--accent', width: 3 },
            { name: 'All companies in scope', values: five.map((r) => m.get(r.quarter_label) ?? null), color: '--text-muted' },
          ], { format: (v) => num(v, 2), refs: [{ y: 1, label: 'Capex = cash from operations' }], onBrush: brushYears, band: yearBand(five.map((r) => r.quarter_label)), maxTicks: 6 })
        },
        finding: ([five]) => {
          const l = five[five.length - 1]
          return l ? [l.quarter_label, ': the Big Five spent ', { b: num(l.capex_to_ocf, 2) }, ' on capex for each dollar of operating cash, capex up ', { b: C.pct(l.capex_yoy, 0) }, ' on a year before.'] : 'No quarters in this scope.'
        },
        method: 'From 2017. The year-on-year change compares with four rows back, which is the same quarter a year earlier when every quarter is present.',
      })),
    section('Debt now pays for the buildout, not buybacks', 'The five companies’ capex and how it was paid for, each calendar year. The filters do not apply here; the years chosen are shaded.',
      tile({
        title: 'Big Five capex, operating cash, net debt and buybacks, US$bn a year', sub: '2026 is January–September. Drag across years to narrow the other cards to them.', cls: 'span-2',
        queries: () => [S.tileQuery('financing', scope, known, 'where: companies.is_big_five', ['big5', 'industry'])],
        explain: ['Yearly sums of capex, operating cash flow, debt issued minus repaid, buybacks and dividends.'],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.yr)), [
          { name: 'Capex', values: rows.map((r) => r.capex_bn), color: '--accent', width: 3 },
          { name: 'Operating cash flow', values: rows.map((r) => r.ocf_bn), color: '--text-muted' },
          { name: 'Net debt issued', values: rows.map((r) => r.net_debt_issued_bn), color: '--c2' },
          { name: 'Buybacks', values: rows.map((r) => r.buybacks_bn), color: '--text-muted', dashed: true },
        ], { format: (v) => bn(v, 0), onBrush: brushYears, band: yearBand(rows.map((r) => String(r.yr))), beginAtZero: true }),
        finding: ([rows]) => {
          const l = rows[rows.length - 1]
          return l ? [`${l.yr}${l.yr === 2026 ? ' so far' : ''}: net debt issued `, { b: bn(l.net_debt_issued_bn) }, ', buybacks ', { b: bn(l.buybacks_bn) }, '.'] : 'No years in this scope.'
        },
        method: 'Alphabet and Meta report buybacks of 0 for every 2026 quarter and Oracle 0 since 2025-Q4; Amazon does not tag buybacks. Net debt is issuance minus repayment where a company reports issuance.',
      })),
    section('Who spends most', 'Capex over the four calendar quarters 2025-Q4 to 2026-Q3.',
      tile({
        title: 'Capex, latest four quarters', cls: 'span-2',
        queries: () => [T('ranking')],
        explain: ['Capex per company over 2025-Q4 to 2026-Q3.'],
        draw: ([rows], body) => C.rankTable(body, rows.slice(0, 25).map((r) => ({ id: String(r.cik), name: r.short_name, sub: r.industry, value: Math.round(r.capex / 1e8) / 10 })), {
          valueLabel: 'Capex, US$bn', onOpen: openEntity, inCompare, onCompare: toggleCompare,
        }),
        finding: ([rows]) => rows.length ? [{ b: rows[0].short_name }, ' spent the most, ', { b: bn(rows[0].capex / 1e9) }, ' over four quarters.'] : 'No companies in this scope.',
        method: 'A company that has not filed all four quarters shows the ones it has. The period is fixed, so the year filters do not apply.',
      }),
      tile({
        title: 'Capex by industry, US$bn', sub: 'Latest four quarters. Click an industry to narrow every card to it.',
        queries: () => [T('industry', 'order_by: capex_bn desc; limit: 12')],
        explain: ['Capex summed by the SEC industry code of each company, 2025-Q4 to 2026-Q3.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.industry, value: r.capex_bn })), {
          horizontal: true, direct: true, format: (v) => bn(v, 0), selected: scope.industry, onPick: (l) => toggleScope('industry', l),
        }),
        finding: ([rows]) => rows.length ? [{ b: rows[0].industry }, ': ', { b: bn(rows[0].capex_bn, 0) }, ` across ${rows[0].companies_reporting} companies.`] : 'No industries in this scope.',
        method: 'Industries are SEC SIC codes: Amazon files as a mail-order retailer, Alphabet and Meta as data processing.',
      }),
      tile({
        title: 'Capex per dollar of revenue', sub: 'Every company, latest four quarters; the Big Five named.',
        queries: () => [T('ranking')],
        explain: ['Capex over revenue, 2025-Q4 to 2026-Q3, for each company reporting both.'],
        draw: ([rows], body) => C.beeswarm(chartBox(body), rows.filter((r) => r.capex_to_revenue > 0 && r.capex_to_revenue < 2).map((r) => ({ id: String(r.cik), label: r.short_name, value: r.capex_to_revenue })), {
          format: (v) => C.pct(v, 0).replace('+', ''), emph: FIVE, labelIds: FIVE, onPick: openEntity, axisTitle: 'Capex as a share of revenue',
        }),
        finding: ([rows]) => {
          const o = rows.find((r) => String(r.cik) === '1341439')
          return o ? ['Oracle spent ', { b: `${Math.round(o.capex_to_revenue * 100)}%` }, ' of its revenue on capex.'] : 'Companies with a share above 200% are left out.'
        },
        method: 'Companies with no revenue tagged, or a share above 200% (start-ups and miners), are left out.',
      })),
    section('What it builds in the US', 'Census, EIA and BLS series beside capex, by calendar quarter.',
      tile({
        title: 'Capex and the real economy', sub: 'From 2019; each panel on its own scale.', cls: 'span-2',
        queries: () => [T('real', 'where: qtr >= @2019-01-01')],
        explain: ['Capex of the companies in scope; US private data-center construction (Census C30, not seasonally adjusted, summed over the quarter); commercial electricity sales (EIA-861M); producer prices for data hosting (BLS PPI); jobs in data hosting (BLS CES, thousands).'],
        draw: ([rows], body) => {
          const xs = rows.map((r) => r.quarter_label)
          C.multiples(chartBox(body), [
            { title: 'Capex, US$bn', xs, values: rows.map((r) => r.capex / 1e9), accent: true },
            { title: 'Data-center construction, US$bn', xs, values: rows.map((r) => r.dc_construction / 1e9), accent: true },
            { title: 'Commercial electricity, TWh', xs, values: rows.map((r) => r.commercial_twh) },
            { title: 'Data-hosting prices, index', xs, values: rows.map((r) => r.hosting_ppi) },
            { title: 'Data-hosting jobs, thousands', xs, values: rows.map((r) => r.hosting_jobs_k) },
          ], { format: (v) => num(v, 1) })
        },
        finding: ([rows]) => {
          const l = rows[rows.length - 1], y = rows.find((r) => r.quarter_label === `${Number(l?.quarter_label.slice(0, 4)) - 1}${l?.quarter_label.slice(4)}`)
          return l && y ? [l.quarter_label, ': data-center construction ', { b: bn(l.dc_construction_bn) }, ' against ', { b: bn(y.dc_construction_bn) }, ' a year before.'] : 'No quarters in this scope.'
        },
        method: 'The national series do not change with the company filters. Electricity is seasonal; compare a quarter with the same one a year before.',
      }),
      tile({
        title: 'US imports of computers and chips, US$bn a year', sub: 'Census, by end-use category; annual only. Drag across years to narrow the other cards to them.', cls: 'span-2',
        queries: () => ['run: imports -> tech_by_year'],
        explain: ['US imports from all countries (the World Total row) of four end-use categories, by year.'],
        draw: ([rows], body) => {
          const years = [...new Set(rows.map((r) => String(r.year)))]
          const groups = ['Semiconductors', 'Telecommunications equipment', 'Computer accessories', 'Computers']
          const short = { 'Telecommunications equipment': 'Telecom', 'Computer accessories': 'Accessories' }
          const v = (g, y) => (rows.find((r) => r.tech_group === g && String(r.year) === y)?.imports_value ?? 0) / 1e9
          C.area(chartBox(body), years, groups.map((g, i) => ({ name: short[g] || g, values: years.map((y) => v(g, y)), color: i === 3 ? '--accent' : `--c${i + 2}` })), { format: (x) => bn(x, 0), onBrush: brushYears, band: yearBand(years) })
        },
        finding: ([rows]) => {
          const c = (y) => (rows.find((r) => r.tech_group === 'Computers' && r.year === y)?.imports_value ?? NaN) / 1e9
          return ['Computer imports: ', { b: bn(c(2025)) }, ' in 2025, against ', { b: bn(c(2024)) }, ' in 2024.']
        },
        method: 'Annual figures, 2016–2025. The years in scope are shaded; the series itself does not change with the company filters.',
      })))
}

function entity() {
  const id = route.id
  const name = S.ENTITY.label(id)
  const E = (view, extra = '') => S.entityQuery(view, id, scope, known, extra)
  const qAll = `run: ${S.SOURCE} -> latest_four`, qFive = `run: ${S.HEADLINE} -> latest_four`
  const share = (v) => (Number.isFinite(v) ? `${Math.round(v * 100)}%` : 'n/a')
  return h('div', { class: 'view wrap' },
    ...viewHead(name, 'Capex, cash and financing from this company’s SEC filings, against the Big Five and every company in the data.', [h('a', { href: linkTo('explore'), text: 'Explore' }), ` / ${name}`]),
    h('p', {}, h('button', { class: 'btn', type: 'button', text: inCompare(id) ? 'Open compare' : 'Add to compare', onclick: () => goCompare(inCompare(id) ? picked : [...picked, id]) })),
    h('div', { class: 'grid-2' },
      tile({
        title: 'Latest four quarters, against the rest', cls: 'numbers span-2', sub: '2025-Q4 to 2026-Q3.',
        queries: () => [E('latest_four'), qFive, qAll],
        explain: [`${name}'s totals over the four quarters.`, 'The same for the Big Five together.', 'The same for every company in the data.'],
        draw: ([[c], [f], [a]], body) => body.append(h('div', { class: 'kpis' },
          kpi('Capex', bn(c.capex_bn, 1), ['Big Five ', { b: bn(f.capex_bn, 0) }, ', all companies ', { b: bn(a.capex_bn, 0) }], true),
          kpi('Free cash flow', bn(c.fcf_bn, 1), ['operating cash flow ', { b: bn(c.ocf_bn, 1) }]),
          kpi('Capex per $ of revenue', share(c.capex_to_revenue), ['Big Five ', { b: share(f.capex_to_revenue) }, ', all ', { b: share(a.capex_to_revenue) }]),
          kpi('Capex per $ of operating cash', num(c.capex_to_ocf, 2), ['Big Five ', { b: num(f.capex_to_ocf, 2) }, ', all ', { b: num(a.capex_to_ocf, 2) }]))),
        method: 'Totals over the quarters the company filed; a ratio counts only quarters reporting both figures. Free cash flow is operating cash flow minus capex.',
      }),
      tile({
        title: 'From operating cash to free cash flow, US$bn', sub: 'Latest four quarters.',
        queries: () => [E('latest_four')],
        explain: [`${name}'s operating cash flow, less capex, gives free cash flow.`],
        draw: ([[c]], body) => C.waterfall(chartBox(body), [{ label: 'Capex', delta: -c.capex_matched_bn }], {
          startLabel: 'Operating cash flow', start: c.ocf_matched_bn, endLabel: 'Free cash flow', end: c.fcf_bn, format: (v) => bn(v, 1), deltaFormat: (v) => `${v < 0 ? '−' : '+'}${bn(Math.abs(v), 1)}`, good: 'rise',
        }),
        finding: ([[c]]) => c && Number.isFinite(c.fcf_bn) && Number.isFinite(c.ocf_matched_bn)
          ? [c.ocf_matched_bn < 0 ? 'Operations used ' : 'Operations brought in ', { b: bn(Math.abs(c.ocf_matched_bn), 1) }, ', capex took ', { b: bn(c.capex_matched_bn, 1) }, ', leaving free cash flow of ', { b: bn(c.fcf_bn, 1) }, '.']
          : 'No quarters with both figures.',
        method: 'Over quarters that report both capex and operating cash flow.',
      }),
      tile({
        title: 'How it was paid for, US$bn a year', sub: '2026 is January–September.',
        queries: () => [E('financing_by_year')],
        explain: [`${name}'s yearly capex, operating cash flow, net debt issued, buybacks and dividends.`],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => String(r.yr)), [
          { name: 'Capex', values: rows.map((r) => r.capex_bn), color: '--accent', width: 3 },
          { name: 'Operating cash flow', values: rows.map((r) => r.ocf_bn), color: '--text-muted' },
          { name: 'Net debt issued', values: rows.map((r) => r.net_debt_issued_bn), color: '--c2' },
          { name: 'Buybacks', values: rows.map((r) => r.buybacks_bn), color: '--text-muted', dashed: true },
        ], { format: (v) => bn(v, 1), maxTicks: 6 }),
        finding: ([rows]) => { const l = rows[rows.length - 1]; return l ? [`${l.yr}: net debt issued `, { b: bn(l.net_debt_issued_bn, 1) }, ', buybacks ', { b: bn(l.buybacks_bn, 1) }, '.'] : 'No years in this scope.' },
        method: 'A company that does not tag debt issuance or buybacks shows 0 for them.',
      }),
      tile({
        title: 'Capex against operating cash flow, per quarter', cls: 'span-2', sub: 'US$ billions.',
        queries: () => [E('by_quarter')],
        explain: [`${name}'s capex and operating cash flow each calendar quarter.`],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => r.quarter_label), [
          { name: 'Capex', values: rows.map((r) => r.capex / 1e9), color: '--accent', width: 3 },
          { name: 'Operating cash flow', values: rows.map((r) => r.operating_cash_flow / 1e9), color: '--text-muted' },
        ], { format: (v) => bn(v, 1), maxTicks: 6, onPick: pickYear }),
        finding: ([rows]) => { const l = rows[rows.length - 1]; return l ? [l.quarter_label, ': capex ', { b: bn(l.capex / 1e9, 1) }, ', operating cash flow ', { b: bn(l.operating_cash_flow / 1e9, 1) }, '.'] : 'No quarters in this scope.' },
        method: 'Quarters a company did not report are missing, not zero.',
      }),
      tile({
        title: 'Latest filings', cls: 'span-2', sub: 'The eight newest quarters.',
        queries: () => [E('records', 'order_by: qtr desc; limit: 8')],
        explain: [`${name}'s company-quarters, newest first.`],
        draw: ([rows], body) => body.append(recordTable(rows, false)),
        method: '"derived" means the quarter was found by subtracting year-to-date or annual figures.',
      })))
}

function recordTable(rows, withName = true) {
  return h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
    h('thead', {}, h('tr', {}, ...[...(withName ? ['Company'] : []), 'Quarter', 'Capex, $bn', 'Revenue, $bn', 'Op. cash flow, $bn', 'How capex was found'].map((t) => h('th', { text: t })))),
    h('tbody', {}, ...rows.map((r) => h('tr', {},
      ...(withName ? [h('td', {}, h('a', { href: linkTo('company', String(r.cik)), text: r.short_name }))] : []),
      h('td', { text: r.quarter_label }),
      ...[r.capex_usd, r.revenue_usd, r.ocf_usd].map((v) => h('td', { class: 'num', text: v === null ? '—' : num(v / 1e9, 2) })),
      h('td', { text: r.capex_method || '—' }))))))
}

function records() {
  return h('div', { class: 'view wrap' }, ...viewHead('Records', 'Company-quarters in scope, newest first.'),
    tile({
      title: 'Company-quarters', cls: 'span-2',
      queries: () => [S.tileQuery('records', scope, known, 'limit: 50; order_by: qtr desc')],
      explain: ['One row per company and calendar quarter, with how its capex figure was found.'],
      draw: ([rows], body) => body.append(recordTable(rows)),
      method: 'The 50 newest rows; "derived" means the quarter was found by subtracting year-to-date figures.',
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
  const Q = (view, extra = '') => S.compareQuery(view, ids, scope, known, extra)
  const colour = (i) => (i === 0 ? '--accent' : `--c${i + 1}`)
  const cards = !ids.length ? [] : [
    tile({
      title: 'Capex per quarter, US$bn', cls: 'span-2', sub: 'From 2019. Click a quarter to narrow to its year.',
      queries: () => [Q('capex_by_company_quarter', 'where: qtr >= @2019-01-01')],
      explain: ['Each picked company\'s capex in each calendar quarter.'],
      draw: ([rows], body) => {
        const labels = [...new Set(rows.map((r) => r.quarter_label))].sort()
        C.lines(chartBox(body), labels, ids.map((id, i) => {
          const m = new Map(rows.filter((r) => String(r.cik) === id).map((r) => [r.quarter_label, r.capex_bn]))
          return { name: S.ENTITY.label(id), values: labels.map((l) => m.get(l) ?? null), color: colour(i), width: i === 0 ? 3 : 2 }
        }), { format: (v) => bn(v, 1), maxTicks: 6, onPick: pickYear })
      },
      finding: ([rows]) => {
        const last = d3.max(rows, (r) => r.quarter_label)
        const top = rows.filter((r) => r.quarter_label === last).sort((a, b) => b.capex_bn - a.capex_bn)[0]
        return top ? [`In ${last}, `, { b: top.short_name }, ' spent the most: ', { b: bn(top.capex_bn) }, '.'] : 'No quarters in this scope.'
      },
      method: 'A quarter a company has not filed is missing, not zero.',
    }),
    tile({
      title: 'Latest four quarters, side by side', cls: 'span-2', sub: '2025-Q4 to 2026-Q3.',
      queries: () => [Q('latest_four', 'group_by: cik, companies.short_name; order_by: capex_bn desc')],
      explain: ['Each picked company\'s totals over the four quarters.'],
      draw: ([rows], body) => body.append(h('div', { class: 'table-wrap' }, h('table', { class: 'table' },
        h('thead', {}, h('tr', {}, ...['Company', 'Capex, $bn', 'Revenue, $bn', 'Op. cash flow, $bn', 'Free cash flow, $bn', 'Capex / revenue', 'Capex / op. cash'].map((t) => h('th', { text: t })))),
        h('tbody', {}, ...rows.map((r) => h('tr', {},
          h('td', {}, h('a', { href: linkTo('company', String(r.cik)), text: r.short_name })),
          ...[r.capex_bn, r.revenue_bn, r.ocf_bn, r.fcf_bn].map((v) => h('td', { class: 'num', text: Number.isFinite(v) ? (v < 0 ? '−' : '') + num(Math.abs(v), 1) : '—' })),
          h('td', { class: 'num', text: Number.isFinite(r.capex_to_revenue) ? `${Math.round(r.capex_to_revenue * 100)}%` : '—' }),
          h('td', { class: 'num', text: Number.isFinite(r.capex_to_ocf) ? num(r.capex_to_ocf, 2) : '—' }))))))),
      method: 'Totals over the quarters each company filed; a ratio counts only quarters reporting both figures.',
    }),
    tile({
      title: 'Capex growth against revenue growth', sub: 'Latest four quarters on the four before.',
      queries: () => [Q('growth_by_company')],
      explain: ['Capex and revenue over 2025-Q4 to 2026-Q3, each against 2024-Q4 to 2025-Q3, for companies that filed all eight quarters.'],
      draw: ([rows], body) => C.dumbbell(chartBox(body), rows.map((r) => ({ id: String(r.cik), label: r.short_name, a: r.revenue_growth, b: r.capex_growth })), {
        aName: 'Revenue', bName: 'Capex', aColor: '--text-muted', bColor: '--accent', format: (v) => C.pct(v, 0), onPick: openEntity,
        diff: (r) => `${r.b >= r.a ? '+' : '−'}${Math.abs(Math.round((r.b - r.a) * 100))} pts`,
      }),
      finding: ([rows]) => rows.length ? [{ b: String(rows.filter((r) => r.capex_growth > r.revenue_growth).length) }, ' of ', { b: String(rows.length) }, ' grew capex faster than revenue.'] : 'None of the picks filed all eight quarters.',
      method: 'A company missing any of the eight quarters is left out.',
    }),
    tile({
      title: 'Capex per $1 of operating cash flow', sub: 'Each year. Above 1, capex exceeds the cash operations bring in.',
      queries: () => [Q('financing_by_year', 'group_by: cik')],
      explain: ['Each picked company\'s yearly capex over its yearly operating cash flow.'],
      draw: ([rows], body) => {
        const years = [...new Set(rows.map((r) => String(r.yr)))].sort()
        C.lines(chartBox(body), years, ids.map((id, i) => {
          const m = new Map(rows.filter((r) => String(r.cik) === id).map((r) => [String(r.yr), r.ocf_bn > 0 ? r.capex_bn / r.ocf_bn : null]))
          return { name: S.ENTITY.label(id), values: years.map((y) => m.get(y) ?? null), color: colour(i), width: i === 0 ? 3 : 2 }
        }), { format: (v) => num(v, 2), refs: [{ y: 1, label: 'Capex = cash from operations' }], onPick: pickYear })
      },
      method: 'A year with negative operating cash flow is left out. 2026 is January–September.',
    }),
  ]
  return h('div', { class: 'view wrap' },
    ...viewHead('Compare', `Up to ${S.COMPARE_MAX} companies side by side. Add one with the + on a ranked list, or from its page.`),
    h('div', { 'data-redraw': 'picks' }, ids.length ? chips : h('p', { class: 'lede' }, 'Nothing picked yet. ', h('a', { href: S.buildHash({ view: 'compare', id: null, compare: FIVE.slice(0, 4) }, scope), text: 'Start with four of the Big Five →' }))),
    h('div', { class: 'grid-2' }, ...cards))
}

function about() {
  const latest = h('p', { class: 'lede' })
  query(`run: ${S.HEADLINE} -> kpis`).then(([k]) => latest.replaceChildren(...prose(['Filings through ', { b: k.latest_label }, ', the latest calendar quarter all five have reported.'])))
  const block = (title, ...paras) => h('section', { class: 'section about' }, h('h2', { text: title }), ...paras.map((p) => (typeof p === 'string' ? h('p', { text: p }) : p)))
  const list = (...items) => h('ul', {}, ...items.map((t) => h('li', { text: t })))
  return h('div', { class: 'view wrap' }, ...viewHead('About the data', 'Sources, licenses, how the tables were reshaped, and what to watch for.'),
    latest,
    block('Sources',
      list(
        'US SEC EDGAR company facts (XBRL), the companyfacts bulk file: capex, revenue, operating cash flow, net income, debt issued and repaid, buybacks and dividends, as each company tagged them. Public domain (US government work).',
        'US SEC EDGAR submissions: company names, tickers and SIC industry codes. Public domain.',
        'US Census Bureau, construction spending (C30): private data-center construction, monthly, not seasonally adjusted, summed to quarters. Public domain.',
        'US Census Bureau, international trade by end-use category: imports of computers, computer accessories, semiconductors and telecommunications equipment, yearly. Public domain.',
        'US EIA, electric power monthly (EIA-861M): retail electricity sales to the commercial sector, summed to quarters. Public domain.',
        'US BLS: producer price index for data processing and hosting, and employment in that industry (CES), averaged to quarters. Public domain.')),
    block('How it fits together',
      'One row per company and calendar quarter. A flow is placed in the quarter that holds the midpoint of its period, so a fiscal quarter that ends in a different month is counted in the calendar quarter it mostly covers: Oracle’s June–August quarter is Q3.',
      'Where a company reports only year-to-date or annual figures, the quarter is derived by subtracting the earlier periods; the Records view says which method gave each capex figure.',
      'The national series join by calendar quarter only; they do not change with the company filters. Imports are yearly and stand alone.'),
    block('Caveats',
      list(
        'Capex is purchases of property, plant and equipment as tagged. Finance-lease payments are not included, so for companies that lease data centers capex and free cash flow understate the true commitment.',
        'Alphabet and Meta report buybacks of 0 for every 2026 quarter, and Oracle since 2025-Q4: those zeros are in the filings. Amazon does not tag buybacks at all.',
        'Companies file on their own schedule. A company that has not yet filed its latest quarter, such as some energy companies, shows fewer quarters; a missing quarter is missing, not zero.',
        'A derived quarter can come out negative when a company revises an earlier figure; it is kept as filed.',
        'The all-company capex-to-operating-cash line swings within each year. Many companies report only annual capex, so their fourth quarter is derived from the annual total and runs higher than Q2 and Q3, and the mix of reporting methods shifts by quarter. Compare a quarter with the same one a year before.',
        'A ratio counts only company-quarters that tag both of its figures; a sum over a quarter with no figure is not read as zero.',
        'Industries are SEC SIC codes, which can be dated: Amazon files as a retailer, Alphabet and Meta as data processing.')),
    block('Rebuild it',
      'pipeline/ holds the scripts: fetch the SEC companyfacts and submissions bulk files with a User-Agent that names you, fetch the supplemental series, reshape to company-quarters with DuckDB, and load each Parquet file into the community database as a managed table. The README lists the steps.'))
}
function footer() {
  return h('div', {}, h('h2', { text: 'The AI spending race' }), h('p', { text: 'Sources: US SEC EDGAR company facts; US Census Bureau; US EIA; US BLS. An independent app, not produced by any of them or by the companies shown.' }))
}

boot()
