// Walk every page at phone and desktop width, light and dark, against the local Publisher (tooling/serve.sh), and
// report: console errors, horizontal scroll, overlapping text inside a chart, charts with nothing drawn, words that
// must never show (undefined, NaN, null, em dashes), a unit from the other system (a "cm" or "km" under US units, a
// "ft" or "mi" under metric), slow queries, and "coming soon" sections. Screenshots go to tooling/out/shots (with
// "-metric" in the name for the metric pass).
//   node tooling/app_checks.mjs [route ...] [--widths=390,1440] [--themes=light,dark] [--units=us,metric] [--no-shots]
import { createRequire } from "node:module";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
const require = createRequire(import.meta.url);
const { chromium } = require("playwright-core");

const PKG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const BASE = process.env.APP_URL ?? "http://localhost:4320/environments/community-apps/packages/snow-and-skiing/index.html";
const OUT = path.join(PKG, "tooling", "out", "shots");
const args = process.argv.slice(2);
const opt = (k, d) => (args.find((a) => a.startsWith(`--${k}=`))?.split("=")[1] ?? d);
const ROUTES = {
  today: "#/today",
  area: "#/area/317407e2fb14035f61d6d927530f04e42b3a277b",
  "area-zermatt": "#/area/fc76f378a2f19efc5228c60d97c895dde82ac2c5?vs=19291bcc85a3b6bda5a0817e6a20bf8b8b71a5c0",
  "area-niseko": "#/area/7467b4b92b34f135e5a3258eee64b992f39c95f0",
  // one area per way of reading snow: a station below the lifts (Hakuba), relative only (Perisher, Åre), the
  // mountain snow model (Kasprowy Wierch); Whistler (Zermatt's comparison) reads the model too
  "area-hakuba": "#/area/071cfb8584ae4280b20fce6e0f9a4cabe8e00165",
  "area-perisher": "#/area/562a20a601646b66731b356f79d1bcdd26a6e280",
  "area-are": "#/area/5ea6683e3bed42670ca7fc03e9820599aee891a6",
  "area-kasprowy": "#/area/a12b471bc19ea23fb51bbf32dcc1c37acda7231d",
  // the checked weather model (Mont-Sainte-Anne, Quebec), the model in the Jura (Les Rousses), a lost area, a station
  // area with no reading for two weeks (Saalbach), a SNOWGRID model point (Damüls)
  "area-quebec": "#/area/3785c88c5ad57290cf36584e82109a458c554a54",
  "area-jura": "#/area/2f49ef262294472419cb8c3af34f11a5160091f4",
  "area-lost": "#/area/b2694790f4fde6c43ea6b1b0c5af73fcace57e11",
  "area-silent": "#/area/180faeea32aba7b22fbe1438b0a3a82f6a2a4ad8",
  "area-snowgrid": "#/area/4f8cc7c822ff08fe15a457cfd10dacbe603a16cf",
  "area-ua": "#/area/162525ff9a2a65810a602b74f338303d1bb9ea38",
  "season-site": "#/season?site=snotel%3A766%3AUT%3ASNTL&region=Western%20Alps",
  season: "#/season",
  winters: "#/winters",
  mountains: "#/mountains",
  records: "#/records",
  us: "#/us",
  "us-filtered": "#/us?rg=Rockies%20US,Sierra%20and%20Cascades&sz=l&lost=1&metric=now",
  plan: "#/plan",
  "plan-filtered": "#/plan?wk=27&c=JP&r=Hokkaido%20Prefecture",
  "plan-south": "#/plan?wk=49&c=NZ&sort=vertical",
  "plan-summer": "#/plan?wk=27&c=AU",
  "plan-au-winter": "#/plan?wk=49&c=AU",
  "plan-empty": "#/plan?c=GB&min=100&measured=1",
  about: "#/about",
};
const want = args.filter((a) => !a.startsWith("--"));
const routes = Object.entries(ROUTES).filter(([k]) => !want.length || want.includes(k));
const widths = opt("widths", "390,1440").split(",").map(Number);
const themes = opt("themes", "light,dark").split(",");
const unitSets = opt("units", "us").split(",");
// a number followed by a unit of the other system; kg/m³ (snow density) and °C in a citation are allowed in both. Under
// metric, "in" counts as inches unless a number or a prose word follows ("8 in 10 winters", "118 in their top quarter")
const WRONG = { us: /\d\s?(cm|mm|km|m|km²)(?![\w³])/g, metric: /\d\s?(ft|mi|sq mi)\b|\d\s?in\b(?!\s*\d)(?!\s+(?:their|the|this|these|those|its|a|an|each|every|all|which)\b)/g };
// names and citations from the data that are quoted as written: a station's name, a dataset's title, the credits
const VERBATIM = /SNOWGRID 1 km|Daily 4 km Gridded|daily 4 km snow water|at 1 km, 4 km, and 24 km|since 1950 on a 9 km grid/g;
const shots = !args.includes("--no-shots");
await mkdir(OUT, { recursive: true });

async function settle(page, timeout = 30000) {
  const end = Date.now() + timeout;
  let calm = 0;
  while (Date.now() < end) {
    const busy = await page.evaluate(() => !document.querySelector("#app .mast") || (window.__snow?.inflight ?? 1) > 0 || !!document.querySelector('[aria-busy="true"]')).catch(() => true);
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
for (const [name, hash] of routes) {
  for (const units of unitSets) for (const width of widths) {
    for (const theme of themes) {
      const ctx = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme, reducedMotion: "reduce" });
      await ctx.addInitScript((u) => { try { localStorage.setItem("snowline-units", u); } catch {} }, units);
      const page = await ctx.newPage();
      const errs = [];
      page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errs.push(m.text()); });
      page.on("pageerror", (e) => errs.push(String(e)));
      await page.goto(BASE + hash, { waitUntil: "domcontentloaded" });
      const ok = await settle(page);
      await page.waitForTimeout(400);
      const tag = `${name} ${width} ${theme}${units === "us" ? "" : ` ${units}`}`;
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
      // the planner opens on the week holding the data's newest reading, marked "(this week)"
      if (name.startsWith("plan") && !/[?&]wk=/.test(hash)) {
        const wk = await page.evaluate(() => {
          const asOf = window.__snow?.rows?.snow_meta?.rows?.[0]?.as_of;
          const sel = document.querySelector("#plan-week");
          if (!asOf || !sel) return { ok: false, why: "no snow_meta or no week picker" };
          const d = new Date(String(asOf).slice(0, 10) + "T00:00:00Z");
          const start = Date.UTC(d.getUTCMonth() >= 7 ? d.getUTCFullYear() : d.getUTCFullYear() - 1, 7, 1);
          const want = Math.floor(Math.round((d.getTime() - start) / 86400000) / 7);
          const opt = sel.options[sel.selectedIndex];
          return { ok: Number(sel.value) === want && /\(this week\)$/.test(opt?.textContent ?? ""), why: `picker ${sel.value} "${opt?.textContent}", data week ${want} (newest reading ${String(asOf).slice(0, 10)})` };
        });
        if (!wk.ok) problems.push(`${tag}: planner's this week: ${wk.why}`);
      }
      const r = await page.evaluate(([wrong, verbatim, tips]) => {
        const out = { hscroll: document.documentElement.scrollWidth > window.innerWidth + 1, overlaps: [], empty: [], words: [], soon: [], timings: window.__snow?.timings ?? [], errors: [] };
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
        out.units = [...new Set([...(body + "\n" + svgText).replace(new RegExp(verbatim, "g"), "").matchAll(new RegExp(wrong, "g"))].map((m) => m[0]))].slice(0, 8);
        for (const s of document.querySelectorAll(".soon")) out.soon.push(s.textContent.replace(/^Coming soon\.\s*/, "").slice(0, 90));
        for (const s of document.querySelectorAll(".error")) out.errors.push(s.textContent.slice(0, 200));
        return out;
      }, [WRONG[units].source, VERBATIM.source, tips]);
      if (r.hscroll) problems.push(`${tag}: horizontal scroll`);
      r.empty.forEach((c) => problems.push(`${tag}: empty chart ${c}`));
      [...new Set(r.overlaps)].slice(0, 6).forEach((o) => problems.push(`${tag}: overlap ${o}`));
      r.words.forEach((w) => problems.push(`${tag}: shows "${w}"`));
      if (r.units.length) problems.push(`${tag}: other-system units ${r.units.join(", ")}`);
      r.errors.forEach((w) => problems.push(`${tag}: error state: ${w}`));
      for (const t of r.timings) if (!t.cached && t.ms > 1000) slow.set(t.name, Math.max(slow.get(t.name) ?? 0, t.ms));
      if (r.soon.length) soon.set(name, r.soon);
      if (shots) await page.screenshot({ path: path.join(OUT, `${name}-${width}-${theme}${units === "us" ? "" : `-${units}`}.png`), fullPage: true });
      await ctx.close();
    }
  }
  console.log(`checked ${name}`);
}
await browser.close();
console.log("\nProblems:" + (problems.length ? "\n  " + [...new Set(problems)].join("\n  ") : " none"));
console.log("\nQueries over 1 s:" + (slow.size ? "\n  " + [...slow].map(([n, ms]) => `${n} ${ms} ms`).join("\n  ") : " none"));
console.log("\nComing soon:" + (soon.size ? "\n  " + [...soon].map(([n, s]) => `${n}: ${s.length} sections`).join("\n  ") : " none"));
process.exit(problems.length ? 1 : 0);
