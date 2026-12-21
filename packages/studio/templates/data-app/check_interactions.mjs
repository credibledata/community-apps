#!/usr/bin/env node
// Check that a data app's charts act when a reader uses them, the way a reader would: on every view in the app's
// nav, every chart has something to click and a tooltip on hover; clicking a mark changes the address and redraws
// the other cards (or opens a page), and clicking it again clears it; every scope control redraws cards; a link to an
// entity opens its page; and the page follows the reader's light or dark mode. On a card built on the frame that
// explains itself to a stranger (reference/reader.md), it also checks what a reader who does not read charts for a
// living needs: a plain explanation under every chart, a tooltip that is a sentence, a meaning for every
// statistics word the card uses, and an info mark that opens on how to read it; that no side is named by its role in
// the data ("home team"), no explanation gives a chance as a bare percentage, repeats its card's finding or reads like a formula, no title
// names a table or a statistic, no date is shown raw, and no card is empty without saying why. It follows the first
// link to an entity and checks that page too, and it runs the headline check (?check=1) at a desktop and a phone size.
// Works on apps built from the community template and from Publisher's data app kit.
//
//   node check_interactions.mjs <package>/<path under public/ | http(s)://...> [--viewport 1280x900] [--views a,b]
//                               [--receipt checks/interaction.json] [--titles <file>]
//
// --receipt, run from the package's root, writes what this run found beside a digest of every file under public/.
// The pull request's check reads it: a receipt whose digest is not the files' own was made before the last edit.
// --titles writes every title the app shows (its name, the nav, each view's headline, section heads and card
// titles), one a line, with nothing else from the page: the cold read's title test starts from that file alone.
//
// In the agent's box it finds the Publisher and the browser as box-shot does. Elsewhere, point PLAYWRIGHT_CORE at a
// playwright-core install and CHROMIUM at a Chromium. Prints each finding and exits 1 when there are any: fix each,
// or name it in the hand-over with its reason (a card that is meant to ignore a filter says so in its method note).
import { createRequire } from 'node:module'
import { createHash } from 'node:crypto'
import { mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'

const { chromium } = createRequire(import.meta.url)(process.env.PLAYWRIGHT_CORE || '/opt/box-tools/node_modules/playwright-core')
const usage = () => {
  console.error('usage: check_interactions.mjs <package/path | http(s)://...> [--viewport 1280x900] [--views explore,overview] [--receipt checks/interaction.json]')
  process.exit(2)
}
const [target, ...rest] = process.argv.slice(2)
if (!target) usage()
let viewport = '1280x900'
let only = null
let receipt = null
let titlesOut = null // where to write every title the app shows, one a line, for the cold read's title test
for (let i = 0; i < rest.length; i++) {
  if (rest[i] === '--viewport' && rest[i + 1]) viewport = rest[++i]
  else if (rest[i] === '--views' && rest[i + 1]) only = rest[++i].split(',')
  else if (rest[i] === '--receipt' && rest[i + 1]) receipt = rest[++i]
  else if (rest[i] === '--titles' && rest[i + 1]) titlesOut = rest[++i]
  else usage()
}
if (receipt && only) {
  console.error('A receipt covers the whole app: run it without --views.')
  process.exit(2)
}

/** One digest of every file under a directory: each path with its own SHA-256, in path order. scripts/app_lint.py computes the same. */
function digestOf(dir) {
  const files = []
  const walk = (d, rel) => {
    for (const name of readdirSync(d).sort()) {
      const full = join(d, name)
      if (statSync(full).isDirectory()) walk(full, `${rel}${name}/`)
      else files.push(`${rel}${name}`)
    }
  }
  walk(dir, '')
  const all = createHash('sha256')
  for (const f of files.sort()) all.update(`${f}\0${createHash('sha256').update(readFileSync(join(dir, f))).digest('hex')}\n`)
  return all.digest('hex')
}
let publicDigest = null
if (receipt) {
  try {
    publicDigest = digestOf('public')
  } catch (e) {
    console.error(`--receipt is run from the package's root, where public/ is: ${e.message}`)
    process.exit(2)
  }
}
const host = process.env.PUBLISHER_HOST || '127.0.0.1'
const port = process.env.PUBLISHER_PORT || '4000'
// A value inside a quoted attribute selector: backslashes first, then quotes.
const attr = (s) => s.replace(/\\/g, '\\\\').replace(/"/g, '\\"')
const base = (/^https?:\/\//.test(target) ? target : `http://${host}:${port}/environments/box/packages/${target.replace(/^\//, '')}`).split('#')[0]
const [width, height] = viewport.split('x').map(Number)

const CARDS = 'article.card, article.block'
const MARKS = 'svg [role="button"]'
const TIP = '[role="status"].tip, .fx-tip'
// Words from statistics that a stranger cannot be assumed to know: a card that uses one gives its meaning in `terms`.
// Each is the word, how a card's front uses it, and, where a term may name it more loosely ("Points"), how.
// The subject's own words (a seed, a bye, a watershed) are not listed here: the cold read finds those.
const STATS = [
  ['percentage points', /\bpercentage[- ]points?\b|\d\s?pts\b|\d\s?pp\b/i, /\bpoints?\b|\bpts\b/i], ['median', /\bmedians?\b/i],
  ['percentile', /\b(percentile|quartile|decile)s?\b/i], ['per capita', /\bper capita\b/i], ['index', /\bindex(ed)?\b/i],
  ['distribution', /\bdistributions?\b/i], ['simulation', /\bsimulat(ed|ions?)\b/i], ['adjusted', /\badjusted\b/i],
  ['rolling average', /\b(rolling|moving|trailing) (average|mean|sum)\b/i], ['year over year', /\byear[- ]over[- ]year\b|\bYoY\b/],
  ['cumulative', /\bcumulative\b/i], ['correlation', /\bcorrelat(ion|ed|es)\b/i], ['normalized', /\bnormali[sz]ed\b/i],
  ['basis points', /\bbasis points?\b|\d\s?bps\b/i], ['log scale', /\blog(arithmic)? scale\b/i],
  ['standard deviation', /\bstandard deviations?\b|\bz-scores?\b/i], ['margin of error', /\bconfidence interval\b|\bmargin of error\b/i],
].map(([word, used, given = used]) => [word, used.source, used.flags, given.source, given.flags])
// A side, a group or a period named by its role in the data, where the reader would say its name.
const ROLES = /\b(home team|away team|visitors|visiting team|prior period|previous period|base(line)? period|control group|treatment group)\b/i
// A title that names a table or a statistic, not what the card answers.
const TITLE_WORDS = /\b(distribution|breakdown|statistics|metrics|summary|analysis|status|odds and)\b/i
// The forms every reader knows, by the class charts.js gives the chart's box: these go without a how-to-read line.
const PLAIN = ['fx-bars', 'fx-lines', 'fx-area']
// An explanation that only names a plain chart's marks.
const TEACHES_FORM = /^(each (bar|column|line|point|dot) (is|shows|runs|stands)|a (longer|taller|higher|shorter) (bar|column|line) (is|means|shows))/i
// A title that points at something without naming it.
const TITLE_LEANS = /\b(it|its|this one|these)\b/i
// A date as the data holds it.
const RAW_DATE = /\b(19|20)\d\d-\d\d-\d\d\b/
// Words that say a percentage in an explanation is a change, which may stay a percentage; a share or a chance is a count.
// A phrase that marks a sentence nobody would say aloud.
const STOCK = /\b(it(?:'|’)s worth noting|in other words|at a glance|tells? the story|paints? a picture|the bottom line|a testament to|plays? a (key|crucial) role|delves? into|underscores?|showcas(es|ing))\b/i
const CHANGE = /\b(rose|rise|fell|fall|grew|growth|dropped|drop|up|down|more|fewer|less|higher|lower|change|faster|slower)\b/i
const findings = []
let entityView = null // the first entity page a link opened: checked like a view, once
const titles = [] // every title the app shows, as "view | kind | text"
const searched = new Set() // the search boxes already tried: the header's is on every view
const notes = []
const errors = []
const find = (view, card, what) => findings.push(`${view} | ${card} | ${what}`)

// Every card's own view of itself: what it shows and how its marks stand, so a redraw is seen.
const signatures = (page) =>
  page.evaluate((sel) => [...document.querySelectorAll(sel)].map((c) => {
    const pressed = [...c.querySelectorAll('[aria-pressed="true"]')].map((n) => n.getAttribute('aria-label')).join('|')
    const marks = [...c.querySelectorAll('svg *')].length
    return (c.innerText || '').slice(0, 4000) + `#${marks}#${pressed}`
  }), CARDS)
const names = (page) =>
  page.evaluate((sel) => [...document.querySelectorAll(sel)].map((c, i) =>
    ([...c.querySelectorAll('.card__title, .kicker, h2, h3')].map((e) => e.textContent.trim()).find(Boolean) || c.dataset.key || `card ${i + 1}`).slice(0, 70)), CARDS)
const route = (page) => page.evaluate(() => location.hash)

// A point on a mark a reader would aim at: on a path, a point on its stroke (the middle of a curve's box is often
// empty); otherwise the centre of the shape. The mark is scrolled to the middle of the screen first.
function pointOn(el) {
  const shape = el.tagName.toLowerCase() === 'g' ? el.querySelector('circle, rect, path') || el : el
  shape.scrollIntoView({ block: 'center' })
  if (shape.tagName.toLowerCase() === 'path' && shape.getTotalLength && shape.getScreenCTM()) {
    const len = shape.getTotalLength()
    const pt = shape.getPointAtLength(len / 2).matrixTransform(shape.getScreenCTM())
    return { x: pt.x, y: pt.y }
  }
  const r = shape.getBoundingClientRect()
  return r.width + r.height > 0 ? { x: r.x + r.width / 2, y: r.y + r.height / 2 } : null
}

// Wait until every card has drawn: scroll through so lazy cards load, then wait for the redraws to stop.
async function settle(page, { scroll = false } = {}) {
  if (scroll) {
    const h = await page.evaluate(() => document.body.scrollHeight)
    for (let y = 0; y < h; y += 700) {
      await page.evaluate((v) => window.scrollTo(0, v), y)
      await page.waitForTimeout(120)
    }
    await page.evaluate(() => window.scrollTo(0, 0))
  }
  const deadline = Date.now() + 20000
  let last = ''
  while (Date.now() < deadline) {
    await page.waitForTimeout(400)
    const state = await page.evaluate((sel) => {
      const cards = [...document.querySelectorAll(sel)]
      const busy = cards.filter((c) => c.classList.contains('is-updating') || c.querySelector('.state--loading, [data-pending]')).length
      return `${cards.length}:${busy}:${document.body.innerText.length}`
    }, CARDS)
    if (state === last && state.split(':')[1] === '0') return
    last = state
  }
}

const views = async (page) =>
  page.evaluate(() => [...new Set([...document.querySelectorAll('nav a[href^="#"], header a[href^="#"]')]
    .map((a) => a.getAttribute('href').replace(/^#\/?/, '').split('?')[0])
    .filter((v) => !/^about/.test(v)))])

async function open(page, view) {
  await page.goto(`${base}#/${view}`, { waitUntil: 'load' })
  await page.waitForSelector(CARDS, { timeout: 30000 }).catch(() => {})
  await settle(page, { scroll: true })
}

/** Buttons that share a row and do not line up: run in the page, on the element that holds the view. */
const crookedRows = (main) => {
  const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden' }
  const BTN = 'button, a.btn'
  const crooked = []
  for (const parent of new Set([...main.querySelectorAll(BTN)].filter(vis).map((b) => b.parentElement))) {
    if (parent.closest('.card__back, svg')) continue
    const kids = [...parent.children].filter((k) => k.matches(BTN) && vis(k)).map((k) => ({ k, r: k.getBoundingClientRect() })).sort((a, b) => a.r.top - b.r.top)
    const rows = []
    for (const b of kids) {
      const row = rows.find((w) => Math.abs((w[0].r.top + w[0].r.bottom) / 2 - (b.r.top + b.r.bottom) / 2) < Math.max(w[0].r.height, b.r.height) / 2)
      if (row) row.push(b); else rows.push([b])
    }
    for (const row of rows.filter((w) => w.length > 1)) {
      const hs = row.map((b) => b.r.height)
      const mids = row.map((b) => (b.r.top + b.r.bottom) / 2)
      if (Math.max(...hs) - Math.min(...hs) > 2 || Math.max(...mids) - Math.min(...mids) > 2) crooked.push(row.map((b) => `"${b.k.textContent.trim().slice(0, 30)}"`).join(', '))
    }
  }
  return crooked
}

/** The view as a whole: what no single card can show. Buttons that share a row and do not line up, lines that say
 *  the same thing with only the numbers changed, a caveat under most charts, and a search box that answers a name it
 *  does not have with nothing. How long the view is and how many controls it has are noted, not judged. */
async function wholeView(page, label) {
  const seen = await page.evaluate((rows) => {
    const main = document.querySelector('#main') || document.body
    const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden' }
    // eslint-disable-next-line no-new-func
    const crooked = new Function(`return (${rows})`)()(main)
    // One line of text per element whose children are all inline, outside the cards' backs and the page's chrome.
    const inline = (e) => [...e.children].every((c) => /^(B|STRONG|EM|I|SPAN|A|SMALL|ABBR|U|MARK|BR)$/.test(c.tagName))
    const groups = new Map()
    for (const el of main.querySelectorAll('p, li, td, dd, div, span')) {
      if (!vis(el) || !inline(el) || el.closest('.card__back, .card__read, nav, button, label, select, svg') || (el.tagName === 'SPAN' && el.parentElement.closest('p, li, td, dd'))) continue
      const text = el.textContent.replace(/\s+/g, ' ').trim()
      if (text.length < 16) continue
      const home = el.closest('table, ul, ol, .card, section') || main
      if (!groups.has(home)) groups.set(home, [])
      for (const sentence of text.split(/(?<=[.!?])\s+/)) groups.get(home).push(sentence)
    }
    const same = []
    for (const lines of groups.values()) {
      const shapes = new Map()
      const opens = new Map()
      for (const l of lines) {
        const shape = l.toLowerCase().replace(/[\d.,]*\d/g, '#')
        const words = shape.split(' ')
        if (words.length >= 4) shapes.set(shape, [...(shapes.get(shape) || []), l])
        if (words.length >= 5) opens.set(words.slice(0, 3).join(' '), [...(opens.get(words.slice(0, 3).join(' ')) || []), l])
      }
      const told = new Set()
      for (const ls of shapes.values()) if (ls.length >= 4) { same.push([ls.length, ls[0], 'say']); ls.forEach((l) => told.add(l)) }
      for (const ls of opens.values()) if (ls.length >= 4 && !ls.every((l) => told.has(l))) same.push([ls.length, ls[0], 'open'])
    }
    const cards = [...main.querySelectorAll('article.card')].filter(vis)
    return {
      crooked, same,
      caveats: cards.filter((c) => { const m = c.querySelector(':scope > .card__method'); return c.querySelector('.card__body svg') && m && vis(m) && m.textContent.trim() }).length,
      charts: cards.filter((c) => c.querySelector('.card__body svg')).length,
      words: main.innerText.split(/\s+/).filter(Boolean).length,
      controls: [...main.querySelectorAll('button, select, input, [role="slider"]')].filter((e) => vis(e) && !e.closest('.card__back, .card__info')).length,
      searches: [...document.querySelectorAll('input[type="search"]')].filter(vis).map((i) => i.id).filter(Boolean),
    }
  }, crookedRows.toString())
  for (const row of seen.crooked) find(label, 'view', `buttons in one row do not line up (${row}): give the row one height and one centre line (align-items: center, the same padding, no margin on one of them)`)
  for (const [n, line, how] of seen.same) find(label, 'view', how === 'say'
    ? `${n} lines say the same thing with only the numbers changed ("${line.slice(0, 90)}"): say it once for the list, and give each row what sets it apart`
    : `${n} lines in one list open the same way ("${line.slice(0, 90)}"): a reader sees a template, so lead each row with what sets it apart from the rows around it`)
  if (seen.charts >= 4 && seen.caveats > seen.charts / 2) find(label, 'view', `${seen.caveats} of ${seen.charts} charts end on a caveat: keep under a chart only the one that changes what a reader should conclude (method), and move the rest behind the info mark (limits)`)
  notes.push(`${label}: ${seen.words} words and ${seen.controls} controls on the view`)
  for (const id of seen.searches.filter((i) => !searched.has(i))) {
    searched.add(id)
    const box = page.locator(`#${id}`)
    await box.fill('zqxjv')
    await page.waitForTimeout(400)
    const said = await page.evaluate((i) => {
      const input = document.getElementById(i)
      const list = document.getElementById(input.getAttribute('aria-controls') || '')
      const near = input.parentElement
      return Boolean(list && !list.hidden && list.textContent.trim()) || /\b(no|nothing|not found|try)\b/i.test([...near.querySelectorAll('[role="status"], [aria-live], .search-none')].map((n) => n.textContent).join(' '))
    }, id)
    await box.fill('')
    if (!said) find(label, `search box #${id}`, 'a name it does not have gets no answer: say that nothing matched, and what the box does take ("Try a county or a state")')
  }
}

// Words of the model in a question meant for a person's chat: a file, a path through a source, a setting's name.
const MODEL_WORDS = /\b[\w-]+\.malloy\b|\bgivens?\b|\s->\s|\bfips\b|\b[a-z]+_[a-z_]+\b/i

/** The view as Credible shows it (`?credible=1`, card.js): its Ask buttons are drawn, so their row is checked with
 *  them in it, and each question an Ask button would send is read as the reader will see it in the chat. */
async function checkInCredible(page, view) {
  const label = `${view || 'overview'}, in Credible`
  await page.goto(`${base}?credible=1#/${view}`, { waitUntil: 'load' })
  await page.waitForSelector(CARDS, { timeout: 30000 }).catch(() => {})
  await settle(page, { scroll: true })
  const on = await page.evaluate(() => typeof window.__asked !== 'undefined')
  if (!on) return notes.push(`${label}: card.js is from before ?credible=1, so the Ask buttons were not checked (a revisit brings it)`)
  const rows = await page.evaluate((fn) => new Function(`return (${fn})`)()(document.querySelector('#main') || document.body), crookedRows.toString())
  for (const row of rows) find(label, 'view', `buttons in one row do not line up (${row}): give the row one height and one centre line (align-items: center, the same padding, no margin on one of them)`)
  const asks = page.locator('#main button:visible', { hasText: /^Ask Credible/ })
  for (let i = 0; i < Math.min(await asks.count(), 6); i++) {
    const text = (await asks.nth(i).textContent()).trim()
    await asks.nth(i).click()
    const sent = await page.evaluate(() => window.__asked[window.__asked.length - 1]?.prompt || '')
    const word = MODEL_WORDS.exec(sent)
    if (!sent) find(label, `"${text}"`, 'sends Credible no question')
    else if (word) find(label, `"${text}"`, `the question it sends is written for the model, not by a reader ("${word[0].trim()}" in "${sent.slice(0, 80)}"): send what the reader would type, and put the source, the view to run and their settings in the context's items`)
  }
}

async function checkView(page, view) {
  await open(page, view)
  const label = view || 'overview'
  const cardNames = await names(page)
  if (!cardNames.length) return only ? find(label, 'view', 'no cards after 30 s') : notes.push(`${label}: no cards`)
  // A view with scope controls is one a reader filters: there, a chart that takes no click or drag is a finding.
  const filterable = (await page.locator('select:visible').count()) > 0
  // Whether a filter is set as the view loads: an empty card may blame the filters only then.
  const filtered = /[?&][a-z_]+=/.test(await route(page))
  // Outside the cards: a date as the data holds it, and on the first screen the same words a card may not use bare.
  const page_ = await page.evaluate((stats) => {
    const text = (sel) => [...document.querySelectorAll(sel)].map((n) => n.innerText || n.textContent).join(' \n ')
    const first = text('#main .headline, #main .dek, #main .changed')
    const given = (document.querySelector('#main .lead')?.__spec?.terms || []).map((t) => String(Array.isArray(t) ? t[0] : t))
    return { main: text('#main'), first, bare: stats.filter(([, src, flags, gsrc, gflags]) => new RegExp(src, flags).test(first) && !given.some((g) => new RegExp(gsrc, gflags).test(g))).map(([word]) => word) }
  }, STATS)
  const raw = RAW_DATE.exec(page_.main)
  if (raw) find(label, 'view', `shows a date as the data holds it (${raw[0]}): write it as a reader says it`)
  for (const word of page_.bare) find(label, 'first screen', `uses "${word}" and the lead chart's terms give no meaning for it`)
  const firstRole = ROLES.exec(page_.first)
  if (firstRole) find(label, 'first screen', `names a side by its role in the data ("${firstRole[0]}")`)
  await wholeView(page, label)
  titles.push(...await page.evaluate((v) => {
    const vis = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 }
    const say = (kind, sel, root = document) => [...root.querySelectorAll(sel)].filter(vis).map((e) => `${v} | ${kind} | ${e.textContent.replace(/\s+/g, ' ').trim()}`).filter((t) => !t.endsWith('| '))
    return [...say('headline', '#main h1'), ...say('line under the headline', '#main .dek, #main .lede'), ...say('section', '#main h2'), ...say('card', '#main .card__title')]
  }, label))
  let clickable = 0
  let older = 0
  const openers = [] // the first words of each card's explanation: the same ones again and again read as a formula
  const firsts = [] // and the first word alone, when it is not an article: "Each ..." four times is a formula too
  for (let i = 0; i < cardNames.length; i++) {
    const card = () => page.locator(CARDS).nth(i)
    // What the card gives a stranger: its explanation, and each statistics word its front uses without a meaning.
    const reader = await card().evaluate((c, stats) => {
      const read = c.querySelector(':scope > .card__read')
      if (!read) return null
      // Each piece of text on its own: a chart's labels are separate nodes, and run together they hide a word's end.
      const front = []
      const walk = document.createTreeWalker(c, NodeFilter.SHOW_TEXT, { acceptNode: (n) => (n.parentElement.closest('.card__back') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) })
      while (walk.nextNode()) front.push(walk.currentNode.nodeValue)
      const given = (c.__spec?.terms || []).map((t) => String(Array.isArray(t) ? t[0] : t))
      const bare = stats.filter(([, src, flags, gsrc, gflags]) => front.some((t) => new RegExp(src, flags).test(t)) && !given.some((g) => new RegExp(gsrc, gflags).test(g))).map(([word]) => word)
      const bold = (sel) => [...c.querySelectorAll(`:scope > ${sel} :is(strong, b)`)].map((n) => n.textContent.trim()).filter(Boolean)
      const state = c.querySelector(':scope > .card__body > .state:not(.state--loading):not(.state--error)')
      return { read: read.textContent.trim().replace(/^read it like this\s*/i, ''), bare, front: front.join(' \n '), title: c.querySelector('.card__title')?.textContent || '',
        readBold: bold('.card__read'), foundBold: bold('.card__finding'), empty: state ? state.textContent.trim() : null }
    }, STATS)
    if (!reader) older++
    else {
      for (const word of reader.bare) find(label, cardNames[i], `uses "${word}" and gives no meaning for it (the card's terms)`)
      const role = ROLES.exec(reader.front)
      if (role) find(label, cardNames[i], `names a side by its role in the data ("${role[0]}"): name it as the reader would`)
      const named = TITLE_WORDS.exec(reader.title)
      if (named) find(label, cardNames[i], `its title names a table or a statistic ("${named[0]}"), not what the card answers`)
      const leans = TITLE_LEANS.exec(reader.title)
      if (leans) find(label, cardNames[i], `its title leans on "${leans[0]}", which means something only to a reader who already knows the page: name the thing ("Boulder County's year", not "Its year")`)
      if (/\d%/.test(reader.read) && !CHANGE.test(reader.read)) find(label, cardNames[i], 'its explanation gives a share or a chance as a percentage: write it as a count (C.outOf)')
      // The mark an explanation names is in bold, and so is the one a finding names: the same name in both is one mark read twice.
      const names = reader.readBold.filter((t) => !/^[\d\s.,%<>+−-]+$/.test(t) && !/\d in \d/.test(t))
      if (names.length && names.every((t) => reader.foundBold.includes(t))) find(label, cardNames[i], 'its explanation and its finding name the same thing: explain with a different mark, one that teaches the chart')
      const words = reader.read.split(/\s+/).filter(Boolean)
      if (words.length > 45) find(label, cardNames[i], `its explanation runs to ${words.length} words: two or three short sentences, one idea each`)
      if (/;|:\s+(?=[A-Za-z“"])/.test(reader.read)) find(label, cardNames[i], 'its explanation joins its thoughts with a colon or a semicolon: write them as separate short sentences')
      const stock = STOCK.exec(`${reader.read} ${reader.front}`)
      if (stock) find(label, cardNames[i], `uses a stock phrase ("${stock[0]}"): say it the way you would to a friend`)
      if (words.length >= 3) {
        openers.push(words.slice(0, 3).join(' ').toLowerCase())
        if (!/^(the|a|an|in|on|at|it|its|for|of)$/i.test(words[0])) firsts.push(words[0].toLowerCase())
      }
      if (reader.empty === 'Nothing to show here.' || (reader.empty === 'Nothing matches these filters.' && !filtered)) find(label, cardNames[i], `is empty and says only "${reader.empty}": give the card's empty a reason in the reader's words, or leave the card out`)
    }
    // A chart, not a sparkline or an icon: an svg drawing more than a handful of shapes.
    const charted = await card().evaluate((c) => [...c.querySelectorAll('svg')].some((s) => s.querySelectorAll('rect, circle, path, line').length > 8 && s.getBoundingClientRect().height > 80))
    if (!charted) continue
    // A bar, line or area chart is a form every reader knows: it needs no line on how to read it, and one that only
    // names its marks ("Each bar is ...") is noise. Any other form, and a chart the app draws itself, is taught.
    const forms = await card().evaluate((c) => [...c.querySelectorAll('.card__body .fx')].map((e) => e.__fx || 'own'))
    const plain = forms.length > 0 && forms.every((f) => PLAIN.includes(f))
    if (reader && !reader.read && !plain) find(label, cardNames[i], 'a chart in a form a newcomer may not know, with no explanation under it (the card\'s read)')
    if (reader && plain && TEACHES_FORM.test(reader.read)) find(label, cardNames[i], `its explanation teaches a plain chart ("${TEACHES_FORM.exec(reader.read)[0]}"): a reader knows a bar and a line, so leave the read out, or say the one thing about this chart they would get wrong`)
    const untaught = plain && !(reader && reader.read)
    if (reader) {
      // The info mark opens on how to read the card, and closes again.
      const info = card().locator('.card__info')
      await info.click()
      await page.waitForTimeout(500)
      const back = await card().evaluate((c) => {
        const b = c.querySelector('.card__back')
        return !b || b.hidden ? null : { parts: [...b.querySelectorAll('.back__part h4')].map((n) => n.textContent), meant: b.querySelectorAll('.back__terms dt').length, named: (c.__spec?.terms || []).length }
      })
      if (!back) find(label, cardNames[i], 'the info mark does not open the card\'s explanation')
      else if (back.parts[0] !== 'How to read it' && !untaught) find(label, cardNames[i], `the explanation opens on "${back.parts[0] || 'nothing'}", not on how to read the chart (the card's read or sub)`)
      if (back && back.meant < back.named) find(label, cardNames[i], `${back.named - back.meant} of its terms have no meaning in TERMS (scope.js)`)
      if (back) await info.click()
      await page.waitForTimeout(400)
    }
    await card().scrollIntoViewIfNeeded()
    const n = await card().locator(MARKS).count()
    const brush = card().locator('svg .overlay').first()
    const hasBrush = (await brush.count()) > 0
    const rows = await card().locator('a[href^="#/"], tr[data-id], [data-link]').count()
    if (!n && !hasBrush) {
      if (rows) notes.push(`${label} | ${cardNames[i]} | rows open pages`)
      else if (filterable) find(label, cardNames[i], 'a chart with nothing to click or drag')
      else notes.push(`${label} | ${cardNames[i]} | a chart with nothing to click or drag (no scope bar on this view)`)
      continue
    }
    clickable++
    // The tooltip: hover a drawn shape of the first mark, or the middle of a brushable chart.
    // The tooltip: hover a drawn shape of the first mark, or the middle of a brushable chart. The page can still shift
    // as cards above settle, so each try finds the shape again and checks the pointer is over this card.
    const locate = () => card().evaluate((c, [sel, fn]) => {
      const mark = c.querySelector(sel) || c.querySelector('svg .overlay')
      return mark ? new Function(`return (${fn})`)()(mark) : null
    }, [MARKS, pointOn.toString()])
    // Any tooltip that is showing: a chart can leave a hidden one behind, and it may come first on the page.
    const shownTip = () => page.evaluate((sel) => [...document.querySelectorAll(sel)].find((t) => /\S/.test(t.textContent) && getComputedStyle(t).display !== 'none' && getComputedStyle(t).visibility !== 'hidden' && t.getBoundingClientRect().width > 0)?.innerText || '', TIP).catch(() => '')
    const tipShown = async () => Boolean(await shownTip())
    let tip = false
    let spot = null
    for (let k = 0; !tip && k < 4; k++) {
      spot = await locate()
      if (!spot) break
      await page.waitForTimeout(150)
      const over = await card().evaluate((c, at) => c.contains(document.elementFromPoint(at.x, at.y)), spot)
      if (!over) continue
      await page.mouse.move(spot.x + 2 * k, spot.y + k, { steps: 3 })
      await page.waitForTimeout(350)
      tip = await tipShown()
    }
    if (!tip) find(label, cardNames[i], 'no tooltip on hover')
    else if (reader && !(await page.locator('.fx-tip--said').count())) find(label, cardNames[i], 'the tooltip lists values and is not a sentence (the card\'s say)')
    else if (reader) {
      const said = ROLES.exec(await shownTip())
      if (said) find(label, cardNames[i], `its tooltip names a side by its role in the data ("${said[0]}")`)
    }
    await page.mouse.move(0, 0)

    const before = await signatures(page)
    const hash = await route(page)
    let what
    let pickLabel = null
    let toggles = true
    if (n) {
      // The click: a mark not already chosen.
      const pick = card().locator(`${MARKS}:not([aria-pressed="true"])`).first()
      pickLabel = await pick.getAttribute('aria-label')
      const at = await pick.evaluate((el, fn) => new Function(`return (${fn})`)()(el), pointOn.toString())
      // Only a mark that is on or off (aria-pressed) is expected to clear on a second click; a click that zooms to a
      // period is undone from the period control instead.
      toggles = (await pick.getAttribute('aria-pressed')) !== null
      what = `clicking ${pickLabel || 'a mark'}`
      if (at) await page.mouse.click(at.x, at.y)
      else await pick.click({ force: true })
    } else {
      // The drag: across the middle third of the chart.
      const box = await brush.boundingBox()
      what = 'dragging across the chart'
      await page.mouse.move(box.x + box.width / 3, box.y + box.height / 2)
      await page.mouse.down()
      await page.mouse.move(box.x + (2 * box.width) / 3, box.y + box.height / 2, { steps: 8 })
      await page.mouse.up()
    }
    await page.waitForTimeout(300)
    await settle(page)
    const after = await route(page)
    const nowView = after.replace(/^#\/?/, '').split('?')[0]
    if (nowView !== view && after !== hash) {
      notes.push(`${label} | ${cardNames[i]} | ${what} opens ${nowView || 'the overview'}`)
      if (nowView.includes('/')) entityView = entityView || nowView
      await open(page, view)
      continue
    }
    const sigs = await signatures(page)
    const others = before.filter((s, k) => k !== i && sigs[k] !== undefined && sigs[k] !== s).length
    if (after === hash && others === 0) {
      find(label, cardNames[i], `${what} did nothing`)
      continue
    }
    if (others === 0) find(label, cardNames[i], `${what} changed the address but redrew no other card`)
    else notes.push(`${label} | ${cardNames[i]} | ${what} redrew ${others} of ${before.length - 1} other cards`)
    // Doing it again clears it: the same mark clicked again, or a click on the chart outside the dragged span.
    if (!toggles) {
      await open(page, view)
      continue
    }
    if (pickLabel) {
      const again = card().locator(`[role="button"][aria-label="${attr(pickLabel)}"]`).first()
      if (await again.count()) {
        const at2 = await again.evaluate((el, fn) => new Function(`return (${fn})`)()(el), pointOn.toString())
        if (at2) await page.mouse.click(at2.x, at2.y)
        else await again.click({ force: true })
      }
    } else if (!n) {
      const box = await card().locator('svg .overlay').first().boundingBox()
      if (box) await page.mouse.click(box.x + box.width * 0.95, box.y + box.height / 2)
    }
    await page.waitForTimeout(300)
    await settle(page)
    if ((await route(page)) !== hash) {
      find(label, cardNames[i], `${n ? `clicking ${pickLabel || 'the mark'}` : 'clicking outside the dragged span'} again does not clear it`)
      await open(page, view)
    }
  }
  if (!clickable) notes.push(`${label}: no chart takes a click or a drag`)
  const counts = new Map()
  for (const o of openers) counts.set(o, (counts.get(o) || 0) + 1)
  for (const [o, n] of counts) if (n >= 3) find(label, 'view', `${n} explanations open with "${o}": that reads as a formula, so start each from what its own chart shows`)
  const firstCounts = new Map()
  for (const o of firsts) firstCounts.set(o, (firstCounts.get(o) || 0) + 1)
  for (const [o, n] of firstCounts) if (n >= 4 && ![...counts].some(([k, m]) => m >= 3 && k.startsWith(`${o} `))) find(label, 'view', `${n} explanations open with "${o[0].toUpperCase()}${o.slice(1)} ...": that reads as a formula, so start each from what its own chart shows`)
  if (older) notes.push(`${label}: ${older} card(s) on a frame from before the explanation under each chart: the reader's checks were skipped (a revisit brings the frame)`)

  // Every scope control outside the cards redraws some card.
  const controls = await page.locator('select:visible').evaluateAll((els, sel) => els.map((e, k) => (e.closest(sel) ? -1 : k)).filter((k) => k >= 0), CARDS)
  for (const k of controls) {
    const sel = page.locator('select:visible').nth(k)
    const options = await sel.locator('option').count()
    if (options < 2) continue
    const nameOf = (await sel.getAttribute('aria-label')) || (await sel.evaluate((e) => e.labels?.[0]?.textContent || e.name || 'a control'))
    const before = await signatures(page)
    await sel.selectOption({ index: 1 })
    await page.waitForTimeout(300)
    await settle(page)
    const changed = (await signatures(page)).filter((s, j) => before[j] !== undefined && before[j] !== s).length
    if (!changed) find(label, `control "${nameOf.trim()}"`, 'choosing a value redrew no card')
    else notes.push(`${label} | control "${nameOf.trim()}" | redrew ${changed} of ${before.length} cards`)
    await open(page, view)
  }

  // A link to an entity opens its page, with cards that load. A link on a card's back (to About the data) is not one.
  const href = await page.evaluate((sel) => document.querySelector(`${sel.split(', ').map((s) => `${s} a[href^="#/"]:not(.card__back a)`).join(', ')}`)?.getAttribute('href') || null, CARDS)
  if (href) {
    await page.locator(`a[href="${attr(href)}"]`).first().click()
    await page.waitForTimeout(300)
    await settle(page, { scroll: true })
    const cards = await page.locator(CARDS).count()
    if (!(await route(page)).startsWith(href.split('?')[0]) || !cards) find(label, `link ${href}`, 'did not open a page with cards')
    else {
      notes.push(`${label} | link ${href} | opened, ${cards} cards`)
      entityView = entityView || href.replace(/^#\/?/, '').split('?')[0]
    }
  }
}

// The page follows the reader's light or dark mode: opened in a light system and in a dark one, its colour differs.
async function checkMode() {
  const colour = async (scheme) => {
    const p = await browser.newPage({ viewport: { width, height }, colorScheme: scheme })
    try {
      await p.goto(base, { waitUntil: 'load' })
      await p.waitForTimeout(1500)
      return await p.evaluate(() => {
        const bg = (el) => getComputedStyle(el).backgroundColor
        return bg(document.body) === 'rgba(0, 0, 0, 0)' ? bg(document.documentElement) : bg(document.body)
      })
    } finally {
      await p.close()
    }
  }
  const light = await colour('light')
  const dark = await colour('dark')
  if (light === dark) find('page', 'light and dark', `the page is ${light} in both a light and a dark system: it does not follow the reader's mode`)
  else notes.push(`page | light and dark | follows the reader's mode (${light}, ${dark})`)
}

// The headline check the frame carries (?check=1#/), at a desktop and a phone first screen.
const headline = {}
async function checkHeadline(size) {
  const [w, h] = size.split('x').map(Number)
  const p = await browser.newPage({ viewport: { width: w, height: h } })
  try {
    await p.goto(`${base}?check=1#/`, { waitUntil: 'load' })
    const banner = await p.waitForSelector('.self-check', { timeout: 45000 }).then((n) => n.textContent(), () => null)
    if (banner === null) {
      notes.push(`page | headline check ${size} | the app has no headline check`)
      return 'none'
    }
    // A row of buttons or a long label that runs past the edge makes the whole page slide sideways on a phone.
    const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth)
    if (wide > 1) find('page', `first view at ${size}`, `the page is ${wide} px wider than the screen, so it slides sideways: find what runs past the edge (a row of buttons, a long label, a table) and let it wrap or scroll inside itself`)
    const ok = (await p.evaluate(() => document.body.dataset.check)) === 'ok'
    if (ok) notes.push(`page | headline check ${size} | passed`)
    else find('page', `headline check ${size}`, banner.replace(/\s*\n\s*/g, '; ').slice(0, 300))
    return ok ? 'ok' : 'fail'
  } finally {
    await p.close()
  }
}

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM || '/usr/bin/chromium', args: ['--disable-gpu'] })
try {
  await checkMode()
  const page = await browser.newPage({ viewport: { width, height } })
  page.setDefaultTimeout(15000)
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`.slice(0, 200)))
  page.on('console', (m) => m.type() === 'error' && errors.push(`console: ${m.text()}`.slice(0, 200)))
  await page.goto(base, { waitUntil: 'load' })
  // A first view with no cards is a broken app, unless --views names the views to check;
  // then an error while the first view loads is the finding.
  if (!only) await page.waitForSelector(CARDS, { timeout: 30000 }).catch(() => find('page', 'first view', 'no cards after 30 s: the app drew nothing (a first view with no cards is checked with --views and the views that have cards)'))
  else {
    await page.waitForTimeout(3000)
    if (errors.length) find('page', 'first view', `an error while it loads: ${errors[0]}`)
  }
  const list = only || (await views(page))
  for (const view of list.length ? list : ['']) await checkView(page, view)
  if (!only && entityView && !list.includes(entityView)) await checkView(page, entityView)
  if (!only) for (const view of [list[0] || '', entityView].filter((v) => v !== null && v !== undefined)) await checkInCredible(page, view)
  if (titlesOut) {
      titles.unshift(...await page.evaluate(() => {
      const t = (e) => e.textContent.replace(/\s+/g, ' ').trim()
      const head = document.querySelector('header')
      return [`app | browser tab | ${document.title}`, ...(head ? [...head.querySelectorAll('[id="data-through"]')].map((e) => `app | under the app's name | ${t(e)}`) : []),
        ...[...document.querySelectorAll('nav a[href^="#"]')].map((a) => `app | menu | ${t(a)}`)]
    }))
  }
  if (!only) for (const size of ['1280x800', '390x844']) headline[size] = await checkHeadline(size)
} finally {
  await browser.close()
}

for (const n of notes) console.log(`ok   ${n}`)
for (const e of [...new Set(errors)].slice(0, 10)) console.log(`err  ${e}`)
for (const f of findings) console.log(`FIND ${f}`)
console.log(findings.length ? `\n${findings.length} finding(s): fix each, or name it in the hand-over with its reason.` : '\nNo findings.')
if (titlesOut) {
  mkdirSync(dirname(titlesOut), { recursive: true })
  writeFileSync(titlesOut, `${[...new Set(titles)].join('\n')}\n`)
  console.log(`Titles written to ${titlesOut}.`)
}
if (receipt) {
  mkdirSync(dirname(receipt), { recursive: true })
  writeFileSync(receipt, `${JSON.stringify({ check: 'check_interactions', public: publicDigest, viewport, entity: entityView, headline, findings }, null, 1)}\n`)
  console.log(`Receipt written to ${receipt}. Any edit under public/ after this makes it stale: run the check again.`)
}
process.exit(findings.length ? 1 : 0)
