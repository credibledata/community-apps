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
  // An automated browser (a full-page screenshot) never scrolls, so it loads every card at once.
  { rootMargin: navigator.webdriver ? '100000px' : '400px' }
)

/**
 * tile({ title, sub, cls, queries: () => [q...], explain: [what each query counts, in plain words],
 *        draw: (results, body) => void or a promise, finding: (results) => sentence or prose() parts,
 *        read: (results) => one real mark read aloud, a sentence or prose() parts ("Read it like this"),
 *        say: (lines, d, results) => a mark's tooltip as one sentence, terms: [a word in S.TERMS, or [word, what it means]],
 *        matters: why a reader should care, a sentence or (results) => sentence,
 *        method: what the card cannot tell the reader and why, source, note })
 * The reader is a stranger from a post (reference/reader.md): `read` teaches the chart on its front, and the info mark
 * turns the card over to an explanation for them, with the queries and rows folded at its end.
 * Once loaded, a card is drawn again in place when the scope changes: its chart stays, dimmed, until the new rows
 * arrive, then its marks move, its numbers count, and its body eases to its new height.
 */
function tile(spec) {
  const { title, sub, cls = '', note } = spec
  let current = spec
  const body = h('div', { class: 'card__body' }, h('div', { class: 'state state--loading', text: 'Loading' }))
  // What a hover says: the card's sentence for the mark, where it gives one (the chart module's tooltip asks here).
  body.__say = (lines, d) => current.say?.(lines, d, results)
  // "Read it like this": one real mark read aloud, under the chart, so the chart teaches its own reading.
  const readEl = h('p', { class: 'card__read' })
  const found = h('p', { class: 'card__finding' })
  const methodEl = h('p', { class: 'card__method', text: spec.method || '' })
  let results = []
  // The info mark turns the card over to its explanation, for a reader who does not read charts for a living: how
  // to read it, what its words mean, why it matters, what it cannot tell them, where the numbers come from; then,
  // folded, each query with what it counts and its rows, and, inside Credible, a question to Credible's agent.
  const backId = `back-${++backs}`
  const back = h('div', { class: 'card__back', id: backId, role: 'region', 'aria-label': `“${title}”, explained`, hidden: true })
  const info = h('button', { type: 'button', class: 'card__info', 'aria-expanded': 'false', 'aria-controls': backId, 'aria-label': `Explain “${title}”`, title: 'Explain this' }, infoIcon())
  let status = 'loading' // 'loading', 'ok', or the error's message: what the back says about the rows
  const reading = () => [...readEl.childNodes].slice(1).map((n) => n.textContent).join('').trim()
  const fill = () => back.replaceChildren(...howMade(current, results, found.textContent, title, status, reading()))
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
      fill()
      back.classList.toggle('card__back--float', card.offsetHeight - top < 420)
      back.hidden = false
      back.scrollTop = 0
    }
    card.classList.toggle('card--back', open)
    info.setAttribute('aria-expanded', String(open))
    info.setAttribute('aria-label', open ? `Close the explanation of “${title}”` : `Explain “${title}”`)
    info.title = open ? 'Close' : 'Explain this'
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
    readEl,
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
          readEl.replaceChildren()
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
        // The reading is written from the same rows: a scope that leaves no mark to read leaves the line out.
        try {
          const parts = s.read ? prose(s.read(results)) : []
          readEl.replaceChildren(...(parts.length ? [h('span', { class: 'card__read-label', text: 'Read it like this' }), ' ', ...parts] : []))
        } catch (err) {
          readEl.replaceChildren()
          console.error(`[${title}] read`, err)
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

/** The back of a card: the card explained to a reader who does not read charts for a living, in the order they
 *  ask: how do I read it, what do the words mean, why does it matter, what can it not tell me, where is it from. The
 *  queries and their rows come last, folded, for the reader who checks. */
function howMade(spec, results, finding, title, status = 'ok', reading = '') {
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
  // A word the card uses, with what it means: a name from the app's own list (S.TERMS), or a pair given here.
  const named = (spec.terms || []).map((t) => (Array.isArray(t) ? t : [t, (S.TERMS || {})[t]]))
  for (const [word, means] of named) if (!means) console.error(`[${title}] the term "${word}" has no meaning in TERMS (scope.js)`)
  const terms = named.filter(([, means]) => means)
  let matters = ''
  try {
    matters = typeof spec.matters === 'function' ? (status === 'ok' ? spec.matters(results) : '') : spec.matters || ''
  } catch (err) {
    console.error(`[${title}] matters`, err)
  }
  const from = [spec.source || S.SOURCES, $('#data-through')?.textContent].filter(Boolean).join('. ')
  return [
    (reading || spec.sub) && part('How to read it', reading && h('p', { text: reading }), spec.sub && h('p', { text: spec.sub })),
    terms.length > 0 && part('What the words mean', h('dl', { class: 'back__terms' }, ...terms.flatMap(([word, means]) => [h('dt', { text: word }), h('dd', { text: means })]))),
    matters && part('Why it matters', h('p', {}, ...prose(matters))),
    spec.method && part('What it can’t tell you', h('p', { text: spec.method })),
    part('Where the numbers come from',
      from && h('p', { text: `${from}.` }),
      h('p', { text: `${chips.length ? `This card shows ${chips.join(', ')}.` : 'This card shows all of the data.'}${ignored.length ? ` It does not apply the filter${ignored.length > 1 ? 's' : ''} ${ignored.join(', ')}.` : ''}` }),
      S.VIEWS.includes('about') && route.view !== 'about' && h('p', {}, h('a', { href: linkTo('about'), text: 'About the data →' }))),
    h('details', { class: 'back__curious' }, h('summary', { text: 'For the curious: the queries and the rows behind this' }), working(qs, spec.explain || [], results, status)),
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
const pts = (v) => `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.round(Math.abs(v) * 100)} pts`
const odds = (v) => (v >= 0.9995 ? '>99.9%' : v > 0 && v < 0.0005 ? '<0.1%' : C.pct(v, 1))
const STATUS = { Clinched: 'clinched', Eliminated: 'out', 'Controls own fate': 'controls', 'Needs help': 'help' }
const SHORT = { Clinched: 'In', Eliminated: 'Out', 'Controls own fate': 'Controls', 'Needs help': 'Help' }
const badge = (s, short = false) => h('span', { class: `status status--${STATUS[s] || 'help'}`, text: short ? SHORT[s] || s : s, title: s })

/** The scope as filters on a source joined to teams as `t` (swings, seeds). */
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
    headline.replaceChildren(...prose([`Week ${g.week}'s biggest game is ${g.matchup}: the ${nick(own.team_name)} make the playoffs `, { b: C.pct(win, 0) }, ' of the time with a win, ', { b: C.pct(lose, 0) }, ' with a loss.']))
    changed.replaceChildren(...prose(['Across all 32 teams, ', { b: C.fmt(Math.round(g.game_swing * 100) / 100) }, ' playoff spots change hands on its result, more than any other game this week.']))
  })
  dek.dataset.query = `${qSeason}\n${qSims}`
  Promise.all([query(qSeason), query(qSims)]).then(([[k], [n]]) => {
    dek.replaceChildren(...prose(['Every team’s chances from ', { b: C.fmt(n.seasons) }, ` simulations of the rest of the 2026 season and its playoffs, with results through ${known.run.data_through}: `, { b: C.fmt(k.played_count) }, ' of ', { b: C.fmt(k.game_count) }, ' games played.']))
  })
  const find = h('div', { class: 'find', role: 'search' },
    h('label', { for: 'find', text: 'Find your team' }),
    h('input', { id: 'find', type: 'search', placeholder: 'Type a team, e.g. Bears', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': 'find-list', 'aria-autocomplete': 'list' }),
    h('ul', { id: 'find-list', role: 'listbox', hidden: true }))
  wireSearch($('input', find), $('ul', find))
  const few = 6
  return h('div', { class: 'view wrap' },
    h('div', { class: 'first' }, headline, dek, changed,
      tile({
        title: 'What rides on this week’s biggest game', cls: 'lead',
        queries: () => [qTop],
        explain: ['For the next week’s game with the largest total swing, each team’s playoff chance in the simulated seasons where the home team won, minus where the away team won, in points. Bold names play in the game.'],
        draw: ([rows], body) => {
          const top = [...rows].sort((a, b) => Math.abs(b.playoff_swing) - Math.abs(a.playoff_swing)).slice(0, few).sort((a, b) => b.playoff_swing - a.playoff_swing)
          return C.divergingBars(chartBox(body), top.map((r) => ({ id: r.team, label: innerWidth < 640 ? nick(r.team_name) : r.team_name, value: r.playoff_swing, strong: r.plays_in_game })), { format: pts, label: 'Change in playoff chance', onPick: openEntity, rowH: innerWidth < 640 ? 18 : 20 })
        },
        read: ([rows]) => {
          const r = [...rows].sort((a, b) => Math.abs(b.playoff_swing) - Math.abs(a.playoff_swing))[0]
          return ['Each bar is one team: the ', { b: nick(r.team_name) }, ' gain ', { b: pts(r.playoff_swing).replace(' pts', ' points') }, ' of playoff chance if the home team wins.']
        },
        say: ([team, value]) => `${team}: playoff chance ${value} if the home team wins rather than the visitors.`,
        terms: ['playoff chance', 'swing', 'simulated season'],
        matters: 'One game can move several teams at once, including teams that are not playing in it.',
      }),
      find),
    tile({
      title: 'The race in numbers', cls: 'numbers',
      queries: () => ['run: teams -> kpis'],
      explain: ['Teams by playoff status: clinched, controlling their own fate, needing help, eliminated.'],
      draw: ([[k]], body) => body.append(h('div', { class: 'kpis' },
        ...[['Control their own fate', k.controls_count, 'win out and they are in'], ['Need help', k.needs_help_count, 'can still make it'], ['Eliminated', k.eliminated_count, 'out in every scenario'], ['Clinched', k.clinched_count, 'in whatever happens']].map(([l, v, sub]) =>
          h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: l }), h('div', { class: 'kpi__value', text: C.fmt(v) }), h('div', { class: 'kpi__sub', text: sub }))))),
      method: '“Controls own fate” and “Eliminated” are tested by simulation (4,000 runs per team), not proven: see About.',
      terms: ['controls own fate'],
      matters: 'A team that controls its fate needs nothing from anyone else; a team that needs help is watching other games too.',
    }),
    section('Who is going to make it?', 'Each team’s chance of a playoff spot, best first. Open a team for its deciding games.',
      tile({
        title: 'Playoff chances, all 32 teams', cls: 'span-2',
        queries: () => [S.viewQuery('standings', S.DEFAULT_SCOPE, known)],
        explain: ['Every team’s share of simulated seasons ending in seeds 1–7.'],
        draw: ([rows], body) => C.rankTable(body, rows.map((r) => ({ id: r.team, name: r.team_name, sub: `${r.record} · ${r.playoff_status}`, value: r.playoff_odds })), { valueLabel: 'Playoff chance', format: odds, limit: 14, onOpen: openEntity }),
        finding: ([rows]) => [{ b: rows[0].team_name }, ` lead at ${odds(rows[0].playoff_odds)}; ${rows.filter((r) => r.playoff_odds > 0.05 && r.playoff_odds < 0.95).length} teams sit between 5% and 95%.`],
        read: ([rows]) => ['Each bar is one team’s playoff chance. The ', { b: rows[0].team_name }, ' make the playoffs in ', { b: odds(rows[0].playoff_odds) }, ' of simulated seasons.'],
        terms: ['playoff chance', 'simulated season'],
        matters: 'Fourteen of the 32 teams make the playoffs; this is how likely each is to be one of them.',
      })),
    section('Who can win it all?', 'Every simulated season is played on through the playoff bracket: each team’s chance of winning its conference and the Super Bowl.',
      tile({
        title: 'Conference and Super Bowl chances', cls: 'span-2',
        queries: () => [S.viewQuery('bracket_odds', S.DEFAULT_SCOPE, known)],
        explain: ['Every team’s share of simulated seasons in which it makes the playoffs, wins its conference and wins the Super Bowl.'],
        draw: ([rows], body) => table(body, rows.filter((r) => r.playoff_odds > 0), [
          ['Team', (r) => h('span', {}, h('strong', { text: r.team_name }), h('small', { text: ` ${r.record}` }))],
          ...(innerWidth < 600 ? [] : [['Playoffs', (r) => odds(r.playoff_odds), 'num']]),
          ['Wins conference', (r) => odds(r.conference_odds), 'num'],
          ['Wins Super Bowl', (r) => odds(r.super_bowl_odds), 'num']], 10),
        read: ([rows]) => ['Each row is one team. The ', { b: rows[0].team_name }, ' win the Super Bowl in ', { b: odds(rows[0].super_bowl_odds) }, ' of simulated seasons and their conference in ', { b: odds(rows[0].conference_odds) }, '.'],
        finding: ([rows]) => ['The favourite wins it all in fewer than ', { b: `${Math.ceil(rows[0].super_bowl_odds * 10)} in 10` }, ' seasons: the bracket is single-elimination.'],
        terms: ['conference chance', 'Super Bowl chance', 'seed', 'bye'],
        matters: 'Making the playoffs is the first step; this says who is likely to go deep.',
        method: 'Wild card 2 v 7, 3 v 6, 4 v 5 at the higher seed; the #1 seed has the bye; the divisional round reseeds; the Super Bowl is on a neutral field. Teams with no simulated playoff season are left off.',
      })),
    section('Which game this weekend matters most?', 'This week’s games by the total change in playoff chances across all 32 teams between the two results.',
      tile({
        title: `Week ${known.season.next_week} games, by what they decide`, cls: 'span-2',
        queries: () => ['run: swings -> this_week'],
        explain: ['Each of the next week’s games: the sum over all teams of the change in playoff chance between its two results, in playoff spots.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: `${r.matchup} · ${r.gameday.slice(5, 10)}`, value: r.total_playoff_swing })), { horizontal: true, direct: true, format: (v) => v.toFixed(2), label: 'Playoff spots that swing' }),
        method: 'A swing of 1.00 means a full playoff spot moves between teams on the result. Games already played this week drop out at the next rebuild.',
        read: ([rows]) => ['Each bar is one of this week’s games. ', { b: rows[0].matchup }, ' moves ', { b: rows[0].total_playoff_swing.toFixed(2) }, ' playoff spots between teams on its result.'],
        terms: ['swing'],
        matters: 'These are the games to watch this weekend if you care about the race. Choose their results yourself under Pick the winners.',
      })),
    h('p', { class: 'more' }, h('a', { href: linkTo('explore'), text: 'Explore by conference and division, fate and seeds →' })))
}

function explore() {
  const conf = scope.conference ? `the ${scope.conference}` : 'the league'
  return h('div', { class: 'view wrap' },
    ...viewHead('Explore the race', 'Pick a conference or division to narrow every card; the address keeps the view.'),
    section('Every team’s chances', `Playoffs, division title and the #1 seed (the only bye) in ${conf}, with each team’s status.`,
      tile({
        title: 'Odds and status', cls: 'span-2',
        sub: 'Controls own fate: wins out and reaches it whatever else happens. Needs help: can still reach it, but not on its own.',
        queries: () => [S.tileQuery('standings', scope, known)],
        explain: ['Every team in scope with its record, its three chances and its status for each.'],
        draw: ([rows], body) => table(body, rows, oddsCols, innerWidth < 640 ? 12 : 16),
        finding: ([rows]) => [{ b: rows[0].team_name }, ` lead ${conf} at ${odds(rows[0].playoff_odds)} to make the playoffs.`],
        read: ([rows]) => ['Each row is one team, best playoff chance first. The ', { b: rows[0].team_name }, ' make the playoffs in ', { b: odds(rows[0].playoff_odds) }, ' of simulated seasons and win the division in ', { b: odds(rows[0].division_odds) }, '.'],
        terms: ['playoff chance', 'seed', 'bye', 'controls own fate'],
        matters: 'A division title guarantees a home playoff game; the #1 seed adds a week off.',
      })),
    section('Who controls their own fate?', 'Teams that reach a goal by winning every game left, whatever else happens.',
      tile({
        title: 'In control of at least one goal', cls: 'span-2',
        queries: () => [S.tileQuery('fate', scope, known)],
        explain: ['Teams flagged as controlling their playoff, division or bye fate in the win-out simulations.'],
        draw: ([rows], body) => table(body, rows, [
          ['Team', (r) => h('span', {}, h('strong', { text: r.team_name }), h('small', { text: ` ${r.record}` }))],
          ...(innerWidth < 600 ? [] : [['Games left', (r) => r.games_left, 'num']]),
          ['Playoffs', (r) => badge(r.playoff_status, innerWidth < 600)], ['Division', (r) => badge(r.division_status, innerWidth < 600)], [innerWidth < 600 ? 'Bye' : '#1 seed', (r) => badge(r.bye_status, innerWidth < 600)]]),
        method: (innerWidth < 600 ? 'Controls: controls own fate. Help: needs help. ' : '') + 'Each team’s flag comes from 4,000 simulations in which it wins every remaining game: in all of them, it reached the goal. A test, not a proof.',
        terms: ['controls own fate'],
        matters: 'These teams need only to keep winning.',
      })),
    section('Which remaining games decide it?', `Every game left, by the change in playoff chances it causes across ${conf}.`,
      tile({
        title: 'The biggest games left', cls: 'span-2',
        queries: () => [`run: swings -> biggest_games + { ${where(tScope())}order_by: total_playoff_swing desc; limit: 12 }`],
        explain: ['Each remaining game: the sum over the teams in scope of the change in playoff chance between its two results.'],
        sub: 'Click a game to open the home team’s page.',
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: `Wk ${r.week} · ${r.matchup}`, value: r.total_playoff_swing })), { horizontal: true, direct: true, format: (v) => v.toFixed(2), label: 'Playoff spots that swing', onPick: (label) => openEntity(rows.find((r) => `Wk ${r.week} · ${r.matchup}` === label)?.home_team) }),
        finding: ([rows]) => [{ b: rows[0].matchup }, ` in week ${rows[0].week} moves ${rows[0].total_playoff_swing.toFixed(2)} playoff spots.`],
        read: ([rows]) => ['Each bar is one game left. The longest, ', { b: rows[0].matchup }, ', moves ', { b: rows[0].total_playoff_swing.toFixed(2) }, ' playoff spots between the two results.'],
        terms: ['swing'],
        matters: 'The schedule is not even: a few late games decide more than whole weeks of others.',
      })),
    section('Where they could finish', 'Share of simulated seasons ending in each seed. Seed 1 is the bye; 2–4 are division winners, 5–7 wild cards.',
      tile({
        title: 'Seed distribution', cls: 'span-2',
        sub: 'Click a team’s row to open its page.',
        queries: () => [`run: seeds -> seed_grid + { ${where(tScope())}order_by: team, seed }`, S.tileQuery('standings', scope, known)],
        explain: ['Each team’s share of simulated seasons by playoff seed.', 'Teams in scope by playoff chance, for the row order.'],
        draw: ([cells, order], body) => C.heatmap(chartBox(body), order.filter((r) => r.playoff_odds > 0).map((r) => S.ENTITY.label(r.team)), ['1', '2', '3', '4', '5', '6', '7'], cells.map((c) => ({ row: S.ENTITY.label(c.team), col: String(c.seed), value: c.seed_share })), { format: (v) => C.pct(v, 0), label: 'Seed distribution', onPick: (name) => openEntity(Object.keys(S.NAMES).find((k) => S.NAMES[k] === name)) }),
        method: 'Teams with no simulated playoff season are left off.',
        terms: ['seed', 'bye'],
        matters: 'A higher seed means home games in the playoffs; only the #1 seed skips the first round.',
      })),
    section('Who is racing for the first pick?', 'For the teams out of the race, the same simulated seasons decide next spring’s draft order: worst record picks first.',
      tile({
        title: 'Draft chances', cls: 'span-2',
        queries: () => [S.tileQuery('draft', scope, known)],
        explain: ['Teams with at least a 0.1% chance of a top-five pick: their chance of the first pick, of a top-five pick, and their average pick.'],
        draw: ([rows], body) => table(body, rows, [
          ['Team', (r) => h('span', {}, h('strong', { text: r.team_name }), h('small', { text: ` ${r.record}` }))],
          ['First pick', (r) => odds(r.first_pick_odds), 'num'],
          ['Top-five pick', (r) => odds(r.top5_pick_odds), 'num'],
          ...(innerWidth < 600 ? [] : [['Average pick', (r) => r.avg_draft_pick.toFixed(1), 'num']])], 10),
        read: ([rows]) => ['Each row is one team. The ', { b: rows[0].team_name }, ' land a top-five pick in ', { b: odds(rows[0].top5_pick_odds) }, ' of simulated seasons and the first pick in ', { b: odds(rows[0].first_pick_odds) }, '.'],
        terms: ['first pick', 'top-five pick', 'simulated season'],
        matters: 'For a team out of the race, where it picks next spring is what the rest of its season decides.',
        method: 'Non-playoff teams pick 1-18, worst record first, ties by lower strength of schedule, then a coin flip. The NFL’s division and conference draft tiebreaks are not modelled, so near-ties can differ from the real order.',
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
        title: 'Chances and status', cls: 'span-2',
        queries: () => [S.entityQuery('standings', id, S.DEFAULT_SCOPE, known)],
        explain: ['This team’s record, its three chances and its status for each.'],
        draw: ([[r]], body) => body.append(h('div', { class: 'kpis kpis--3' },
          ...[['Playoffs', r.playoff_odds, r.playoff_status], ['Division title', r.division_odds, r.division_status], ['#1 seed (bye)', r.bye_odds, r.bye_status]].map(([l, v, st]) =>
            h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: l }), h('div', { class: 'kpi__big', text: odds(v) }), h('div', { class: 'kpi__sub' }, badge(st)))))),
        finding: ([[r]]) => [`${r.record} with ${r.games_left} games left, in the ${r.division}; expected to finish with `, { b: r.expected_wins.toFixed(1) }, ' wins. It wins its conference in ', { b: odds(r.conference_odds) }, ' of seasons and the Super Bowl in ', { b: odds(r.super_bowl_odds) }, '.'],
        terms: ['playoff chance', 'bye', 'controls own fate', 'conference chance', 'Super Bowl chance'],
        matters: 'The three goals a team plays for in the regular season, and whether it holds its own fate for each.',
      }),
      tile({
        title: 'Its playoff chance, week by week', cls: 'span-2',
        sub: 'Each point is computed as of that week: ratings refitted on the games through it, the rest of the season simulated from there.',
        queries: () => [`run: team_history -> by_week + { where: team = ${q}; order_by: as_of_week }`],
        explain: ['This team’s chances as they stood after each completed week, each recomputed from only the games played by then.'],
        draw: ([rows], body) => C.lines(chartBox(body), rows.map((r) => `Wk ${r.as_of_week}`), [
          { name: 'Playoffs', values: rows.map((r) => r.playoff_odds), width: 3, color: '--c1' },
          { name: 'Division', values: rows.map((r) => r.division_odds), color: '--c2' },
          { name: 'Super Bowl', values: rows.map((r) => r.super_bowl_odds), dashed: true, color: '--c3' }], { format: (v) => C.pct(v, 0), label: 'Chance by week' }),
        read: ([rows]) => {
          const a = rows[0], b = rows.at(-1)
          return ['The thick line is its playoff chance. After week ', { b: String(a.as_of_week) }, ' it was ', { b: odds(a.playoff_odds) }, '; after week ', { b: String(b.as_of_week) }, ' (', b.record, '), ', { b: odds(b.playoff_odds) }, '.']
        },
        say: ([week, value]) => `After ${week.replace('Wk', 'week')}: ${value}.`,
        terms: ['playoff chance', 'rating'],
        matters: 'It shows which weeks made or broke the season, without hindsight: each point uses only what was known then.',
      }),
      tile({
        title: 'The games that decide it', cls: 'span-2',
        sub: 'Its playoff chance if the home team wins (blue) and if the visitors win (grey), for the games that move it most, its own and others’.',
        queries: () => [`run: swings -> deciding_games + { where: team = ${q}; order_by: playoff_swing_abs desc; limit: 10 }`],
        explain: ['The remaining games that move this team’s playoff chance most, with its chance under each result.'],
        draw: ([rows], body) => C.dumbbell(chartBox(body), rows.map((r) => ({ id: r.matchup, label: `Wk ${r.week} · ${r.matchup}${r.plays_in_game ? ' (own)' : ''}`, a: r.p_playoffs_if_away_wins, b: r.p_playoffs_if_home_wins })), { aName: 'Visitors win', bName: 'Home team wins', format: (v) => C.pct(v, 0), diff: (r) => pts(r.b - r.a), label: 'Playoff chance by result' }),
        finding: ([rows]) => [{ b: `${rows[0].matchup}` }, ` in week ${rows[0].week} moves it most: ${C.pct(rows[0].p_playoffs_if_home_wins, 0)} if the home team wins, ${C.pct(rows[0].p_playoffs_if_away_wins, 0)} if not.`],
        method: '(own) marks its own games. Games that move its chance by less than half a point are left out.',
      }),
      tile({
        title: 'Where it could finish',
        queries: () => [`run: seeds -> { where: team = ${q}; group_by: seed; aggregate: seed_share; order_by: seed }`],
        explain: ['Share of simulated seasons ending in each seed; “Out” is no playoff spot.'],
        draw: ([rows], body) => C.bars(chartBox(body), rows.map((r) => ({ label: r.seed === 0 ? 'Out' : `Seed ${r.seed}`, value: r.seed_share })), { horizontal: true, direct: true, format: (v) => C.pct(v, 1), label: 'Seed distribution' }),
        terms: ['seed', 'bye'],
        matters: 'The seed decides who it plays and where.',
      }),
      tile({
        title: 'Its draft chances',
        queries: () => [S.entityQuery('draft_odds', id, S.DEFAULT_SCOPE, known)],
        explain: ['This team’s chance of the first pick and of a top-five pick next spring, if it has at least a 0.1% chance of a top-five pick.'],
        draw: ([rows], body) => rows.length
          ? body.append(h('div', { class: 'kpis' }, ...[['First pick', odds(rows[0].first_pick_odds)], ['Top-five pick', odds(rows[0].top5_pick_odds)], ['Average pick', rows[0].avg_draft_pick.toFixed(1)]].map(([l, v]) =>
            h('div', { class: 'kpi' }, h('div', { class: 'kpi__label', text: l }), h('div', { class: 'kpi__value', text: v })))))
          : body.append(h('p', { class: 'note', text: 'Not in the draft race: under a 0.1% chance of a top-five pick.' })),
        terms: ['first pick', 'top-five pick'],
        matters: 'For a team out of the race, this is what the rest of its season decides.',
        method: 'The NFL’s division and conference draft tiebreaks are not modelled.',
      }),
      tile({
        title: 'Schedule and results',
        queries: () => [`run: games -> { where: home_team = ${q} or away_team = ${q}; group_by: \`week\`, gameday, matchup, away_score, home_score, winner; order_by: \`week\` }`],
        explain: ['This team’s games, with the score once played.'],
        draw: ([rows], body) => table(body, rows, [['Wk', (r) => r.week, 'num'], ['Game', (r) => r.matchup], ['Result', (r) => (r.winner === null ? r.gameday.slice(0, 10) : `${r.winner === id ? 'W' : r.winner === 'TIE' ? 'T' : 'L'} ${r.away_score}–${r.home_score}`)]]),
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
      h('p', { class: 'picker__count' }, ...prose([{ b: `${chosen.size} of ${MAX_PICKS}` }, ' games picked. Tap a team to make it the winner; tap again to undo.'])),
      h('ul', { class: 'picker__games' }, ...rows.map((g) => {
        const pick = chosen.get(g.slot_col)
        const btn = (team, v, p) => {
          const b = h('button', { type: 'button', class: `btn pick${pick === v ? ' is-on' : ''}`, 'aria-pressed': String(pick === v), text: `${S.ENTITY.label(team)} ${C.pct(p, 0)}` })
          b.disabled = full && pick === undefined
          b.onclick = () => setPick(g.slot_col, v)
          return b
        }
        return h('li', { class: 'picker__game' }, h('small', { text: g.gameday.slice(0, 10) }), btn(g.away_team, 0, 1 - g.p_home_win), h('span', { class: 'at', text: '@' }), btn(g.home_team, 1, g.p_home_win))
      })),
      chosen.size ? Object.assign(h('button', { type: 'button', class: 'btn', text: 'Clear picks' }), { onclick: () => { chosen.clear(); render() } }) : '')
  }
  if (pickable) draw(pickable)
  else query('run: week_games -> pickable').then((rows) => { pickable = rows; draw(rows) })
  return box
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
    return h('span', {}, odds(r[k]), Math.abs(d) >= 0.005 ? h('small', { class: d > 0 ? 'up' : 'down', text: ` ${pts(d)}` }) : '')
  }
  return h('div', { class: 'view wrap' },
    ...viewHead('Pick the winners', 'Choose the result of up to five of this week’s games. Every team’s chances are read again from only the simulated seasons where your picks came true.'),
    h('section', { class: 'section' }, h('div', { class: 'section__head' }, h('h2', { text: 'This week’s games' }), h('p', { text: 'Each team’s chance of winning the game, from the ratings.' })), picker()),
    section('What your picks do', 'Chances over the seasons that match your picks, with the change from all seasons beside them.',
      tile({
        title: 'Chances after your picks', cls: 'span-2',
        queries: () => [qPicked, qBase, qMatch],
        explain: ['Every team’s chances over the stored seasons that match the picks.', 'The same over all stored seasons, for the change.', 'How many stored seasons match the picks.'],
        draw: ([rows, baseRows, [m]], body) => {
          const base = new Map(baseRows.map((r) => [r.team, r]))
          if (m.seasons < FEW_SEASONS) body.append(h('p', { class: 'warn', role: 'status' }, ...prose(['Only ', { b: C.fmt(m.seasons) }, ` simulated seasons match these picks: fewer than ${C.fmt(FEW_SEASONS)}, so these chances are rough. Undo a pick to widen them.`])))
          table(body, rows, [
            ['Team', (r) => h('strong', { text: r.team_name })],
            ['Playoffs', (r) => delta(r, base, 'p_playoffs'), 'num'],
            ['Division', (r) => delta(r, base, 'p_division'), 'num'],
            ...(innerWidth < 600 ? [] : [['#1 seed', (r) => delta(r, base, 'p_bye'), 'num'], ['Super Bowl', (r) => delta(r, base, 'p_super_bowl'), 'num']])], 16)
        },
        read: ([rows, , [m]]) => [{ b: C.fmt(m.seasons) }, ' stored seasons match your picks. In them, the ', { b: rows[0].team_name }, ' make the playoffs ', { b: odds(rows[0].p_playoffs) }, ' of the time; the small number beside a chance is how far your picks moved it.'],
        finding: ([, , [m]]) => (chosen.size ? [{ b: C.fmt(m.seasons) }, ` seasons match your ${chosen.size} pick${chosen.size > 1 ? 's' : ''}.`] : ['No picks yet: these are the chances over every stored season.']),
        terms: ['simulated season', 'playoff chance', 'bye', 'Super Bowl chance'],
        matters: 'It answers “what if my team wins and that rival loses?” with the same simulation as every other number here.',
        method: 'A live query over every stored simulated season: no new simulation runs. Picks that the ratings make unlikely leave few matching seasons, and then the chances are rough.',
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
  return h('div', { class: 'view wrap' }, ...viewHead('How the odds are made', 'Sources, the simulation, its seed, and what it leaves out.'),
    h('div', { class: 'prose' },
      h('h2', { text: 'The data' }),
      p(`Every 2026 regular-season game, played and scheduled, from nflverse's schedules release, with results through ${known.run.data_through} (${k.played_count} of ${k.game_count} games). Conferences and divisions from nflverse's teams release. Both are licensed CC BY 4.0; data reshaped. Last rebuilt ${known.run.built_at}.`),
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
  return h('div', {}, h('h2', { text: 'NFL playoff race 2026' }), h('p', { text: 'Data: nflverse schedules and teams (CC BY 4.0), reshaped. Odds from a simulation of 100,000 seasons through the playoffs. An independent app, not affiliated with the NFL.' }))
}

boot()
