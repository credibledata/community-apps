// The card: every app's cards are made here. Shared, never the app's own: copy this file whole from the templates
// (reference/app-frame.md) and never edit it in an app, so a revisit brings a newer card by copying it again.
//
//   import { cards } from './card.js'
//   const { tile, shareView, askCredible, inCredible } = cards({ query, linkTo, state: () => ({ scope, route, known }), epoch: () => epoch })
//
// `query(text)` answers a query's rows, `linkTo(view)` a view's address, `state()` the scope, the route and the lists
// the scope is checked against, and `epoch()` a number that changes with every paint, so a card drops a stale answer.
// Its styles are cards.css. What goes in a card's fields is in reference/reader.md.
import * as S from './scope.js'
import * as C from './charts.js'

const $ = (sel, root = document) => root.querySelector(sel)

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

/** Prose with bold entities: prose(['', { b: 'Idaho' }, ' grew fastest']) or a plain string. */
const prose = (parts) =>
  !parts ? [] : typeof parts === 'string' ? [parts] : parts.map((p) => (p && typeof p === 'object' ? h('strong', { text: String(p.b ?? '') }) : String(p ?? '')))

let ctx = null
let backs = 0

/** The app's cards: call once, with how the app answers a query, links a view and holds its state. */
export function cards(context) {
  ctx = context
  return { tile, shareView, askCredible, inCredible }
}

/**
 * tile({ title, sub, cls, queries: () => [q...], explain: [what each query counts, in plain words],
 *        draw: (results, body) => void or a promise, finding: (results) => sentence or prose() parts,
 *        read: (results) => the explanation under the chart: one real mark read in plain words, a sentence or prose() parts,
 *        say: (lines, d, results) => a mark's tooltip as one sentence, terms: [a word in S.TERMS, or [word, what it means]],
 *        matters: why a reader should care, a sentence or (results) => sentence,
 *        method: a limit that changes what the reader should conclude, shown under the chart and on the back,
 *        limits: what else the card cannot tell the reader and why, shown on the back only, source, note,
 *        empty: what to say when there are no rows, in the reader's words, a sentence or () => sentence })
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
  // The explanation under the chart: one real mark read in plain words, so the chart teaches its own reading.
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
  const reading = () => readEl.textContent.trim()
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
    const mine = ctx.epoch()
    const s = current
    card.__loaded = true
    status = 'loading'
    if (updating) card.classList.add('is-updating')
    return Promise.all(s.queries().map(ctx.query))
      .then((rs) => {
        if (mine !== ctx.epoch()) return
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
          // An empty card says why in the reader's words: the card's own `empty`, else the filters when any is set.
          const why = typeof s.empty === 'function' ? s.empty() : s.empty
          body.append(h('div', { class: 'state', text: why || (S.scopeChips(ctx.state().scope).length ? 'Nothing matches these filters.' : 'Nothing to show here.') }))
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
          readEl.replaceChildren(...parts)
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
        if (mine !== ctx.epoch()) return
        status = 'ok'
        card.dataset.loaded = '1'
        if (!back.hidden) {
          // Opened while loading: now it has the rows. Focus inside the back goes to the info mark first.
          if (back.contains(document.activeElement)) info.focus()
          fill()
        }
      })
      .finally(() => mine === ctx.epoch() && card.classList.remove('is-updating'))
      .catch((err) => {
        if (mine !== ctx.epoch()) return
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
  const { scope, route, known } = ctx.state()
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
    (spec.method || spec.limits) && part('What it can’t tell you', spec.method && h('p', { text: spec.method }), spec.limits && h('p', { text: spec.limits })),
    part('Where the numbers come from',
      from && h('p', { text: `${from}.` }),
      h('p', { text: `${chips.length ? `This card shows ${chips.join(', ')}.` : 'This card shows all of the data.'}${ignored.length ? ` It does not apply the filter${ignored.length > 1 ? 's' : ''} ${ignored.join(', ')}.` : ''}` }),
      S.VIEWS.includes('about') && route.view !== 'about' && h('p', {}, h('a', { href: ctx.linkTo('about'), text: 'About the data →' }))),
    h('details', { class: 'back__curious' }, h('summary', { text: 'For the curious: the queries and the rows behind this' }), working(qs, spec.explain || [], results, status)),
    inCredible() && h('button', { type: 'button', class: 'btn back__ask', text: 'Ask Credible about this', onclick: () => askCredible(
      `${document.title}, "${title}": ${finding ? `${finding} ` : ''}What is behind this, and what should I look at next?`,
      { scope: { package: decodeURIComponent(location.pathname.match(/\/packages\/([^/]+)/)?.[1] || ''), model: S.MODEL }, view: { type: 'card', id: title, title },
        entities: [{ kind: 'source', name: S.SOURCE }], items: [{ label: 'what it covers', value: chips.join(', ') || 'everything' }, ...qs.slice(0, 3).map((q, i) => ({ label: `query ${i + 1}`, value: q.slice(0, 900) }))] }) }),
  ].filter(Boolean)
}

/** `?credible=1` draws the page as Credible's viewer does, for the checks: the Ask buttons show, and a question is
 *  kept on window.__asked in place of being sent. */
const PRETEND = new URLSearchParams(location.search).get('credible') === '1'
if (PRETEND) window.__asked = []
/** True inside Credible's viewer: in a frame, on a Credible data host ("data" or "<env>-data"). */
function inCredible(loc = location) {
  if (PRETEND && loc === location) return true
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
  if (!inCredible() || PRETEND) return
  const { scope, route } = ctx.state()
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
  if (PRETEND) return window.__asked.push({ prompt: text, context }) > 0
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

