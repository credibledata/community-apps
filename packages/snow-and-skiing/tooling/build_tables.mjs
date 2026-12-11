// Build the model's page tables locally: each materialized source of the model files (<name>_t, or a work source
// named in full) over the local twin of the input tables, written as Parquet by DuckDB from Malloy's own SQL, so the
// columns keep their types. tooling/refresh.sh builds into its staging copy (SNOWLINE_TABLES) with it, and
// tooling/port_check.py compares its output with the tables the SQL path wrote.
//   node tooling/build_tables.mjs OUT_DIR [name ...]     (no name: every materialized source)
import { makeRuntime, PKG } from "./malloy_runtime.mjs";
import { readFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [outArg, ...names] = process.argv.slice(2);
if (!outArg) { console.error("usage: node tooling/build_tables.mjs OUT_DIR [name ...]"); process.exit(2); }
const out = path.resolve(outArg);
await mkdir(out, { recursive: true });
const { connection, runtime } = await makeRuntime();
// index.malloy imports every model file: a model of its own just for this would be one more model Publisher loads
const model = runtime.loadModel(pathToFileURL(path.join(PKG, "index.malloy")));
// every source marked #(materialize) in model/*.malloy, by its table name (the source name without _t)
async function materialized() {
  const files = (await readFile(path.join(PKG, "index.malloy"), "utf8")).matchAll(/^import "model\/(\w+\.malloy)"/gm);
  const all = [];
  for (const [, f] of files) {
    const text = await readFile(path.join(PKG, "model", f), "utf8");
    for (const m of text.matchAll(/#\(materialize\)[^\n]*\nsource: (\w+) is/g)) all.push(m[1]);
  }
  return all;
}
const list = names.length ? names : await materialized();
let bad = 0;
for (const n of list) {
  const t0 = Date.now();
  const file = path.join(out, `${n.replace(/_t$/, "")}.parquet`);
  try {
    // a page table by its name (<name>_t), else any source by its own name
    const sql = await model.loadQuery(`run: ${n}_t -> { select: * }`).getSQL().catch(() => model.loadQuery(`run: ${n} -> { select: * }`).getSQL());
    await connection.runSQL(`COPY (${sql}) TO '${file}' (FORMAT parquet)`);
    const r = await connection.runSQL(`SELECT count(*)::INTEGER AS n FROM '${file}'`);
    console.log(`built ${n.padEnd(24)} ${String(r.rows[0].n).padStart(9)} rows ${String(Date.now() - t0).padStart(7)} ms`);
  } catch (e) {
    bad++;
    console.log(`FAIL  ${n}: ${String(e.message ?? e).split("\n").slice(0, 6).join(" | ")}`);
  }
}
process.exit(bad ? 1 : 0);
