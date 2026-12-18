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
//                               [--receipt checks/interaction.json]
//
// --receipt, run from the package's root, writes what this run found beside a digest of every file under public/.
// The pull request's check reads it: a receipt whose digest is not the files' own was made before the last edit.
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
for (let i = 0; i < rest.length; i++) {
  if (rest[i] === '--viewport' && rest[i + 1]) viewport = rest[++i]
  else if (rest[i] === '--views' && rest[i + 1]) only = rest[++i].split(',')
  else if (rest[i] === '--receipt' && rest[i + 1]) receipt = rest[++i]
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
// A date as the data holds it.
const RAW_DATE = /\b(19|20)\d\d-\d\d-\d\d\b/
// Words that say a percentage in an explanation is a change, which may stay a percentage; a share or a chance is a count.
// A phrase that marks a sentence nobody would say aloud.
const STOCK = /\b(it(?:'|’)s worth noting|in other words|at a glance|tells? the story|paints? a picture|the bottom line|a testament to|plays? a (key|crucial) role|delves? into|underscores?|showcas(es|ing))\b/i
const CHANGE = /\b(rose|rise|fell|fall|grew|growth|dropped|drop|up|down|more|fewer|less|higher|lower|change|faster|slower)\b/i
// A percentage that names its period ("21% a year", "20% to 22% a year") is a rate over time, such as interest: not a share.
const PER_TIME = /\d[\d.,]*%(?:\s+(?:to|and|or)\s+\d[\d.,]*%)?\s+(?:a|per|each|every)\s+(?:year|month|quarter|week|day)\b/gi
const findings = []
let entityView = null // the first entity page a link opened: checked like a view, once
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
  let clickable = 0
  let older = 0
  const openers = [] // the first words of each card's explanation: the same ones again and again read as a formula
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
      if (/\d%/.test(reader.read.replace(PER_TIME, '')) && !CHANGE.test(reader.read)) find(label, cardNames[i], 'its explanation gives a share or a chance as a percentage: write it as a count (C.outOf). A rate over time, such as interest, names its period ("21% a year")')
      // The mark an explanation names is in bold, and so is the one a finding names: the same name in both is one mark read twice.
      const names = reader.readBold.filter((t) => !/^[\d\s.,%<>+−-]+$/.test(t) && !/\d in \d/.test(t))
      if (names.length && names.every((t) => reader.foundBold.includes(t))) find(label, cardNames[i], 'its explanation and its finding name the same thing: explain with a different mark, one that teaches the chart')
      const words = reader.read.split(/\s+/).filter(Boolean)
      if (words.length > 45) find(label, cardNames[i], `its explanation runs to ${words.length} words: two or three short sentences, one idea each`)
      if (/;|:\s+(?=[A-Za-z“"])/.test(reader.read)) find(label, cardNames[i], 'its explanation joins its thoughts with a colon or a semicolon: write them as separate short sentences')
      const stock = STOCK.exec(`${reader.read} ${reader.front}`)
      if (stock) find(label, cardNames[i], `uses a stock phrase ("${stock[0]}"): say it the way you would to a friend`)
      if (words.length >= 3) openers.push(words.slice(0, 3).join(' ').toLowerCase())
      if (reader.empty === 'Nothing to show here.' || (reader.empty === 'Nothing matches these filters.' && !filtered)) find(label, cardNames[i], `is empty and says only "${reader.empty}": give the card's empty a reason in the reader's words, or leave the card out`)
    }
    // A chart, not a sparkline or an icon: an svg drawing more than a handful of shapes.
    const charted = await card().evaluate((c) => [...c.querySelectorAll('svg')].some((s) => s.querySelectorAll('rect, circle, path, line').length > 8 && s.getBoundingClientRect().height > 80))
    if (!charted) continue
    if (reader && !reader.read) find(label, cardNames[i], 'a chart with no explanation under it (the card\'s read)')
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
      else if (back.parts[0] !== 'How to read it') find(label, cardNames[i], `the explanation opens on "${back.parts[0] || 'nothing'}", not on how to read the chart (the card's read or sub)`)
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
    const tipShown = () => page.locator(TIP).filter({ hasText: /\S/ }).first().isVisible().catch(() => false)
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
      const said = ROLES.exec(await page.locator(TIP).first().innerText().catch(() => ''))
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
  if (!only) for (const size of ['1280x800', '390x844']) headline[size] = await checkHeadline(size)
} finally {
  await browser.close()
}

for (const n of notes) console.log(`ok   ${n}`)
for (const e of [...new Set(errors)].slice(0, 10)) console.log(`err  ${e}`)
for (const f of findings) console.log(`FIND ${f}`)
console.log(findings.length ? `\n${findings.length} finding(s): fix each, or name it in the hand-over with its reason.` : '\nNo findings.')
if (receipt) {
  mkdirSync(dirname(receipt), { recursive: true })
  writeFileSync(receipt, `${JSON.stringify({ check: 'check_interactions', public: publicDigest, viewport, entity: entityView, headline, findings }, null, 1)}\n`)
  console.log(`Receipt written to ${receipt}. Any edit under public/ after this makes it stale: run the check again.`)
}
process.exit(findings.length ? 1 : 0)
