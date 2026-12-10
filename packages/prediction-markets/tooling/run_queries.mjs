// Run every named query in index.malloy (or the ones named) locally, with the default givens or Q=... style
// overrides, and print rows and time each. Writes each result to data-local/work/app/out/queries/<name>.json.
//   node tooling/run_queries.mjs [name ...] [GIVEN=value ...]
import { makeRuntime, PKG, WORK } from "./malloy_runtime.mjs";
import { readFile, writeFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
const args = process.argv.slice(2);
const givens = Object.fromEntries(args.filter((a) => a.includes("=")).map((a) => a.split(/=(.*)/s).slice(0, 2)));
const names = args.filter((a) => !a.includes("="));
const { runtime } = await makeRuntime();
const file = path.join(PKG, "index.malloy");
const model = runtime.loadModel(pathToFileURL(file));
const all = names.length ? names : [...(await readFile(file, "utf8")).matchAll(/^query:\s+(\w+)\s+is/gm)].map((m) => m[1]);
const out = path.join(WORK, "out", "queries");
await mkdir(out, { recursive: true });
let bad = 0;
for (const n of all) {
  const t0 = Date.now();
  try {
    const q = model.loadQueryByName(n);
    const r = await q.run({ rowLimit: 200000, givens });
    const rows = r.data.toObject();
    await writeFile(path.join(out, `${n}.json`), JSON.stringify(rows, (k, v) => (typeof v === "bigint" ? Number(v) : v), 1));
    const ms = Date.now() - t0;
    console.log(`${ms > 1000 ? "SLOW" : "ok  "} ${n.padEnd(28)} ${String(rows.length).padStart(6)} rows ${String(ms).padStart(6)} ms`);
  } catch (e) {
    bad++;
    console.log(`FAIL ${n}: ${String(e.message ?? e).split("\n").slice(0, 4).join(" | ")}`);
  }
}
process.exit(bad ? 1 : 0);
