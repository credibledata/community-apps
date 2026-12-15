// Walk every page at phone and desktop width, light and dark, against the local Publisher (tooling/serve.sh), and
// report: console errors, horizontal scroll, overlapping text inside a chart, charts with nothing drawn, words that
// must never show (undefined, NaN, null, em dashes), words that read as betting promotion, betting language and stock
// "AI" phrasing in the app's own prose, a price over 100 cents or
// a percent over 100, slow queries, sample-data stamps and "coming soon" sections; and on the board, that every
// track record matches its cell in the lookup grid and that the app's "today" is the newest time in pm_meta. Then the
// finish: on a wide screen a full-width section's chart fills most of the row, no label sits on a mark, the board's
// lines without a record stay one quiet line with no shorthand tags, and the front page's first screen holds the
// prices and the record chart.
// Screenshots go to data-local/work/app/shots.
//   node tooling/app_checks.mjs [route ...] [--widths=390,1440] [--themes=light,dark] [--no-shots]
import { createRequire } from "node:module";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright-core");

const PKG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const BASE = process.env.APP_URL ?? "http://localhost:4330/environments/community-apps/packages/prediction-markets/index.html";
const OUT = path.join(PKG, "data-local", "work", "app", "shots");
const args = process.argv.slice(2);
const opt = (k, d) => (args.find((a) => a.startsWith(`--${k}=`))?.split("=")[1] ?? d);
const ROUTES = {
  // one route per way a number is made: the board (and each filter), a binary and a multi-outcome question, a question
  // with no Wikipedia article or news, a far-off question on a named outcome, a link to no question, and every chapter.
  // Question ids are real ones from pm_app_questions.
  board: "#/board",
  "board-fed": "#/board?s=fed_economy&sort=move",
  "board-poly": "#/board?s=world&v=polymarket&sort=close",
  "board-movers": "#/board?m=all",
  "board-elections": "#/board?s=elections",
  "q-multi": "#/q/fed-jan-2027",
  "q-binary": "#/q/us-recession-2026?r=all",
  "q-noviews": "#/q/clarity-act?r=30",
  "q-far": "#/q/dem-nominee-2028?o=Gavin%20Newsom",
  "q-unknown": "#/q/not-a-question",
  trust: "#/trust",
  "trust-filtered": "#/trust?cat=politics_us&hz=h7&p=85&vh=h1",
  fed: "#/fed",
  "fed-payrolls": "#/fed?v=polymarket&d=30&s=payrolls",
  business: "#/business",
  "business-poly": "#/business?v=polymarket",
  "business-pairs": "#/business?ph=h1",
  strange: "#/strange",
  about: "#/about",
};
const want = args.filter((a) => !a.startsWith("--"));
const routes = Object.entries(ROUTES).filter(([k]) => !want.length || want.includes(k));
const widths = opt("widths", "390,1440").split(",").map(Number);
const themes = opt("themes", "light,dark").split(",");
// a price above 100 cents or a share above 100 percent is a formatting bug; the cent sign follows the number
const WRONG = /(?<![\d.,+−-])(10[1-9]|1[1-9]\d|[2-9]\d\d|\d{4,})¢|(?<![\d.,+−-])(10[1-9]|1[1-9]\d|[2-9]\d\d|\d{4,})(\.\d+)?%/g;
// betting promotion never shows: the app states prices and records, it does not tip
const PROMO = /\b(bet now|place a bet|buy now|sign up|free bet|bonus|odds boost|sure thing|lock of the|can't lose|referral)\b/i;
// betting language and stock "AI" phrasing never show in the app's own words (market titles from the venues are
// quoted as they are, so the check reads only the app's prose: headings, findings, notes, labels, legends and tips)
const BANNED = [
  /\b(bets?|betting|bettors?|wagers?|wagering|gambl\w*|punters?|odds|jackpot|free money)\b/i,
  /\b(dive into|deep dive|delve\w*|landscape|unlock\w*|leverag\w*|seamless\w*|robust|game[- ]changer|navigat\w*|tapestry|realm|empower\w*|harness\w*|elevat\w*|insights?|journey|crucial|pivotal|in today's)\b/i,
  /\bit's not (just )?[\w ]{1,30}, it's\b/i,
  /\bnot just\b[^.]{1,60}\bbut\b/i,
  // the app's own shorthand a stranger cannot read: the record's distance as "the nearest distance we keep", the
  // board's old tags
  /\b(distances? we keep|nearest distance|this one's \d)/i,
];
const PROSE = "h1, h2, h3, .lede, .finding, .how, .read, .method, .note, .muted, .legend, .tip, .rwords, .q-meta, .sec-label, .stated, .prose, .rules-list, .plain, .foot, .controls, .big-answer, .panel-lab, .mast nav, th";
const shots = !args.includes("--no-shots");
await mkdir(OUT, { recursive: true });

async function settle(page, timeout = 30000) {
  const end = Date.now() + timeout;
  let calm = 0;
  while (Date.now() < end) {
    const busy = await page.evaluate(() => !document.querySelector("#app .mast") || (window.__pm?.inflight ?? 1) > 0 || !!document.querySelector('[aria-busy="true"]')).catch(() => true);
    calm = busy ? 0 : calm + 1;
    if (calm >= 3) return true;
    await page.waitForTimeout(250);
  }
  return false;
}

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH ?? path.join(process.env.HOME, "Library/Caches/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-mac-arm64/chrome-headless-shell") });
const problems = [];
const slow = new Map();
const soon = new Map();
const samples = new Map();
for (const [name, hash] of routes) {
  for (const width of widths) {
    for (const theme of themes) {
      const ctx = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme, reducedMotion: "reduce" });
      const page = await ctx.newPage();
      const errs = [];
      page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errs.push(m.text()); });
      page.on("pageerror", (e) => errs.push(String(e)));
      await page.goto(BASE + hash, { waitUntil: "domcontentloaded" });
      const ok = await settle(page);
      await page.waitForTimeout(400);
      const tag = `${name} ${width} ${theme}`;
      if (!ok) problems.push(`${tag}: never settled`);
      errs.forEach((e) => problems.push(`${tag}: console: ${e.slice(0, 200)}`));
      // tooltips exist only while the pointer is on a mark: once per route and unit system (desktop, light), hover the
      // first two marks of each chart and its middle (line charts and maps), and keep what each tip says
      const tips = [];
      if (width === Math.max(...widths) && theme === themes[0]) {
        for (const ch of (await page.$$("[data-chart]")).slice(0, 16)) {
          try {
            for (const m of (await ch.$$('svg [role="img"][aria-label], svg [role="link"]')).slice(0, 2)) {
              await m.hover({ timeout: 800, force: true });
              const t = await ch.$eval(".tip", (e) => e.textContent).catch(() => null);
              if (t) tips.push(t);
            }
            const box = await ch.boundingBox();
            if (box && box.width > 0) {
              await page.mouse.move(box.x + box.width / 2, box.y + Math.min(box.height / 2, 200));
              const t = await ch.$eval(".tip", (e) => e.textContent).catch(() => null);
              if (t) tips.push(t);
            }
          } catch { /* a mark that moved away: skip it */ }
        }
        await page.mouse.move(0, 0);
      }
      // the board: every track record equals the lookup's cell for its category (all venues pooled), and "today" is
      // pm_meta's newest time
      if (name.startsWith("board") && width === widths[0] && theme === themes[0]) {
        const chk = await page.evaluate(async () => {
          const out = [];
          const meta = window.__pm?.rows?.meta?.rows ?? [];
          const newest = meta.map((r) => Date.parse(String(r.data_through_ts).replace(" ", "T"))).filter((x) => !isNaN(x));
          if (!newest.length) out.push("no pm_meta rows");
          else if (Math.abs(Date.parse(window.__pm.today) - Math.max(...newest)) > 1000) out.push(`today ${window.__pm.today} is not pm_meta's newest ${new Date(Math.max(...newest)).toISOString()}`);
          const board = window.__pm?.rows?.board?.rows ?? [];
          const grids = {};
          for (const c of new Set(board.map((b) => b.category)))
            grids[c] = await window.Publisher.query("index.malloy", "", { queryName: "track_grid", givens: { CAT: c } });
          let checked = 0;
          for (const b of board) {
            if (b.rec_horizon == null) { if (b.rec_n != null) out.push(`${b.market_id}: n without a horizon`); continue; }
            const g = grids[b.category].find((r) => r.horizon === b.rec_horizon && Math.abs(r.bin_lo - b.rec_bin_lo) < 1e-9);
            if (!g) { out.push(`${b.market_id}: no calibration row for ${b.category} ${b.rec_horizon} ${b.rec_bin_lo}`); continue; }
            if (Math.abs(g.n - b.rec_n) > 0 || Math.abs(g.yes_rate - b.rec_yes_rate) > 1e-9) out.push(`${b.market_id}: record ${b.rec_n}/${b.rec_yes_rate} differs from calibration ${g.n}/${g.yes_rate}`);
            const bin = Math.min(0.9, Math.floor(b.price_now * 10) / 10);
            if (Math.abs(bin - b.rec_bin_lo) > 1e-9) out.push(`${b.market_id}: price ${b.price_now} is not in bin ${b.rec_bin_lo}`);
            checked++;
          }
          // a join that misses leaves every line without a record, which the loop above would skip: on this data
          // about four lines in five carry one, so fewer than half is a broken join, not thin history
          if (board.length && checked < board.length / 2) out.push(`only ${checked} of ${board.length} board rows carry a record`);
          return { out, checked, rows: board.length };
        });
        chk.out.slice(0, 8).forEach((o) => problems.push(`${tag}: board record: ${o}`));
        console.log(`  board records: ${chk.checked} of ${chk.rows} rows checked against the lookup grid, ${chk.out.length} problems`);
      }
      const r = await page.evaluate(([wrong, promo, tips, banned, prose_sel]) => {
        const out = { hscroll: document.documentElement.scrollWidth > window.innerWidth + 1, overlaps: [], empty: [], words: [], soon: [], timings: window.__pm?.timings ?? [], stamps: document.querySelectorAll(".stamp").length, errors: [] };
        // the page's width is used: on a wide screen a chart in a full-width section fills most of the row (a square
        // chart belongs in a section that sets its words beside it); and no label sits on a mark
        out.layout = [];
        if (window.innerWidth >= 1200) for (const sec of document.querySelectorAll(".sec-wide")) {
          if (sec.closest(".sec-row")) continue;
          const sw = sec.getBoundingClientRect().width;
          // charts side by side in one section count together: the span from the leftmost to the rightmost
          const boxes = [...sec.querySelectorAll("[data-chart] > div > svg")].map((c) => c.getBoundingClientRect()).filter((b) => b.width);
          const span = boxes.length ? Math.max(...boxes.map((b) => b.right)) - Math.min(...boxes.map((b) => b.left)) : sw;
          if (span < sw * 0.7) out.layout.push(`${sec.querySelector("[data-chart]").getAttribute("data-chart")}: charts ${Math.round(span)}px wide in a ${Math.round(sw)}px row leave it half empty`);
        }
        for (const ch of document.querySelectorAll("[data-chart]")) {
          const marks = [...ch.querySelectorAll("svg circle:not(.hit)")].map((c) => c.getBoundingClientRect()).filter((b) => b.width >= 5);
          for (const t of ch.querySelectorAll("svg text")) {
            const b = t.getBoundingClientRect();
            if (!b.width || !t.textContent.trim()) continue;
            const hit = marks.find((m) => Math.min(b.right, m.right) - Math.max(b.left, m.left) > 2.5 && Math.min(b.bottom, m.bottom) - Math.max(b.top, m.top) > 2.5);
            if (hit) out.overlaps.push(`${ch.getAttribute("data-chart")}: label "${t.textContent.trim().slice(0, 30)}" sits on a mark`);
          }
        }
        // the board: a line with too little history is one quiet line, shorter than a line with a record, and the
        // old shorthand tags (thin, new, Also) are gone
        out.board = [];
        const lines = [...document.querySelectorAll(".board .line")];
        if (lines.length) {
          const hq = lines.filter((l) => l.classList.contains("quiet")).map((l) => l.getBoundingClientRect().height);
          const hr = lines.filter((l) => !l.classList.contains("quiet")).map((l) => l.getBoundingClientRect().height).sort((a, b) => a - b);
          const med = hr[Math.floor(hr.length / 2)];
          for (const l of lines) if (!l.classList.contains("quiet") && !l.querySelector(".rwords:not(.none)")) out.board.push("a line without a record is not marked quiet");
          // with no line that has a record to compare with (a section where none has one), a quiet line holds to 48px
          // on a wide screen and 72px on a phone, where the price and the line's words stack
          const cap = window.innerWidth >= 720 ? 48 : 72;
          if (hq.length && !med && Math.max(...hq) > cap) out.board.push(`a quiet line is ${Math.round(Math.max(...hq))}px tall, over ${cap}px`);
          if (hq.length && med && Math.max(...hq) > med + 1) out.board.push(`a quiet line is ${Math.round(Math.max(...hq))}px tall, taller than a line with a record (${Math.round(med)}px)`);
          const tags = [...document.querySelectorAll(".board .tag, .board .mv, .board .also")].map((t) => t.textContent.trim()).filter((t) => /^(thin|new|also\b.*)$/i.test(t));
          if (tags.length) out.board.push(`${tags.length} board labels in shorthand, such as "${tags[0].slice(0, 24)}"`);
        }
        // the front page opens on the prices and how far to trust them: the hero's record chart within the first screen
        if (location.hash.replace(/[?&]theme=\w+/, "") === "#/board") {
          const hc = document.querySelector('.hero [data-chart="hero-cal"]');
          if (!hc) out.board.push("the front page has no record chart in its first screen");
          // measured on the page, not the window: the hover pass may have scrolled it
          else if (window.innerWidth >= 1000 && hc.getBoundingClientRect().top + window.scrollY > 900) out.board.push("the front page's record chart starts below the first screen");
          const first = document.querySelector(".board .line");
          if (first && window.innerWidth >= 1000 && first.getBoundingClientRect().top + window.scrollY > 1200) out.board.push("the board's first price starts below the second screen");
        }
        for (const ch of document.querySelectorAll("[data-chart]")) {
          const has = ch.querySelector("svg *, canvas");
          if (!has) out.empty.push(ch.getAttribute("data-chart"));
          const texts = [...ch.querySelectorAll("svg text")].map((t) => ({ t: t.textContent, b: t.getBoundingClientRect() })).filter((x) => x.b.width > 0 && x.t.trim());
          for (let i = 0; i < texts.length; i++) for (let j = i + 1; j < texts.length; j++) {
            const a = texts[i].b, b = texts[j].b;
            const ox = Math.min(a.right, b.right) - Math.max(a.left, b.left), oy = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
            if (ox > 2 && oy > 3) out.overlaps.push(`${ch.getAttribute("data-chart")}: "${texts[i].t}" / "${texts[j].t}"`);
          }
          const box = ch.getBoundingClientRect();
          for (const t of texts) if (t.b.right > box.right + 40 || t.b.left < box.left - 40) out.overlaps.push(`${ch.getAttribute("data-chart")}: "${t.t}" runs outside the chart`);
        }
        // the page's text, plus what only a hover, a title or a screen reader shows
        const attrs = [...document.querySelectorAll("[title], [aria-label]")].flatMap((e) => [e.getAttribute("title"), e.getAttribute("aria-label")]).filter(Boolean).join("\n");
        const body = document.body.innerText + "\n" + attrs + "\n" + tips.join("\n");
        for (const w of ["undefined", "NaN", "null", "—", "[object Object]", "Infinity"]) if (body.includes(w)) out.words.push(w);
        const svgText = [...document.querySelectorAll("svg text")].map((t) => t.textContent).join("\n");
        out.units = [...new Set([...(body + "\n" + svgText).matchAll(new RegExp(wrong, "g"))].map((m) => m[0]))].slice(0, 8);
        const pm = new RegExp(promo, "i").exec(body); if (pm) out.words.push(`promotion: ${pm[0]}`);
        const prose = [...document.querySelectorAll(prose_sel)].map((e) => e.textContent).join("\n") + "\n" + tips.join("\n");
        for (const b of banned) { const m = new RegExp(b[0], b[1]).exec(prose); if (m) out.words.push(`banned phrase: ${m[0]}`); }
        // the reader guide (studio data-app-explorer reference/reader.md, "Say it plainly"): an explanation under a chart
        // runs to 45 words at most; no sentence in an explanation, a finding, a method line or a lede joins two thoughts
        // with a colon or a semicolon or puts an aside in brackets; a chance or share in those sentences is a count
        for (const el of document.querySelectorAll(".read, .finding, .method, .lede")) {
          const t = el.textContent.replace(/\s+/g, " ").trim();
          const cls = el.className.split(" ")[0];
          if (cls === "read" && t.split(" ").length > 45) out.words.push(`plain: ${cls} over 45 words: "${t.slice(0, 60)}"`);
          if (/;|\(|\)/.test(t)) out.words.push(`plain: ${cls} has a semicolon or brackets: "${t.slice(0, 80)}"`);
          if (/[A-Za-z0-9”’]: [A-Za-z0-9“]/.test(t)) out.words.push(`plain: ${cls} joins with a colon: "${t.slice(0, 80)}"`);
          if ((cls === "read" || cls === "finding") && /(?<![.\d])\d{1,3}%/.test(t)) out.words.push(`plain: ${cls} gives a share as a percentage: "${t.slice(0, 80)}"`);
        }
        for (const t of tips) if (/;/.test(t)) out.words.push(`plain: a tooltip has a semicolon: "${t.slice(0, 80)}"`);
        for (const s of document.querySelectorAll(".soon")) out.soon.push(s.textContent.replace(/^Coming soon\.\s*/, "").slice(0, 90));
        for (const s of document.querySelectorAll(".error")) out.errors.push(s.textContent.slice(0, 200));
        return out;
      }, [WRONG.source, PROMO.source, tips, BANNED.map((b) => [b.source, b.flags]), PROSE]);
      if (r.hscroll) problems.push(`${tag}: horizontal scroll`);
      [...new Set(r.layout)].slice(0, 6).forEach((o) => problems.push(`${tag}: layout ${o}`));
      [...new Set(r.board)].slice(0, 8).forEach((o) => problems.push(`${tag}: board ${o}`));
      r.empty.forEach((c) => problems.push(`${tag}: empty chart ${c}`));
      [...new Set(r.overlaps)].slice(0, 6).forEach((o) => problems.push(`${tag}: overlap ${o}`));
      r.words.forEach((w) => problems.push(`${tag}: shows "${w}"`));
      if (r.units.length) problems.push(`${tag}: impossible values ${r.units.join(", ")}`);
      r.errors.forEach((w) => problems.push(`${tag}: error state: ${w}`));
      for (const t of r.timings) if (!t.cached && t.ms > 1000) slow.set(t.name, Math.max(slow.get(t.name) ?? 0, t.ms));
      if (r.soon.length) soon.set(name, r.soon);
      if (r.stamps) samples.set(name, r.stamps);
      if (shots) await page.screenshot({ path: path.join(OUT, `${name}-${width}-${theme}.png`), fullPage: true });
      await ctx.close();
    }
  }
  console.log(`checked ${name}`);
}
await browser.close();
console.log("\nProblems:" + (problems.length ? "\n  " + [...new Set(problems)].join("\n  ") : " none"));
console.log("\nQueries over 1 s:" + (slow.size ? "\n  " + [...slow].map(([n, ms]) => `${n} ${ms} ms`).join("\n  ") : " none"));
console.log("\nSample-data stamps:" + (samples.size ? "\n  " + [...samples].map(([n, c]) => `${n}: ${c}`).join("\n  ") : " none"));
console.log("\nComing soon:" + (soon.size ? "\n  " + [...soon].map(([n, s]) => `${n}: ${s.length} sections`).join("\n  ") : " none"));
process.exit(problems.length ? 1 : 0);
