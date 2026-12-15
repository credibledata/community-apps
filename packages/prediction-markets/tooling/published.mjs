// The published file set (the package minus .credignore) and the load list (the tables tables.malloy names).
//   node tooling/published.mjs --files    one published path per line
//   node tooling/published.mjs --tables   one table name per line (without the prediction_markets__ or prediction_markets. prefix)
//   node tooling/published.mjs --local    one local Parquet path per line, as tables.local.malloy reads them
import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const PKG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

export async function publishedFiles(pkg = PKG) {
  const pats = (await readFile(path.join(pkg, ".credignore"), "utf8")).split("\n").map((l) => l.trim()).filter((l) => l && !l.startsWith("#"));
  const ignored = (relCase) => pats.some((pc) => {
    const rel = relCase.toLowerCase(), p = pc.toLowerCase();
    const top = p.startsWith("/");
    const q = p.replace(/^\//, "").replace(/\/$/, "");
    if (rel === q || rel.startsWith(q + "/")) return true;
    return !top && !q.includes("/") && rel.split("/").includes(q);
  });
  const out = [];
  async function walk(dir) {
    for (const e of await readdir(dir, { withFileTypes: true })) {
      const p = path.join(dir, e.name);
      const rel = path.relative(pkg, p);
      if (ignored(rel)) continue;
      if (e.isDirectory()) await walk(p);
      else out.push(rel);
    }
  }
  await walk(pkg);
  return out.sort();
}

export async function loadList(pkg = PKG) {
  const t = await readFile(path.join(pkg, "tables.malloy"), "utf8");
  // every table the file reads must be community.table('prediction_markets__<name>') or, for a table the daily
  // refresh writes to, community.table('prediction_markets.<name>'): one that is neither would be left out of the
  // load and still read by the model, so it is an error rather than a skip
  const calls = [...t.matchAll(/\.table\(/g)].length;
  const names = [...t.matchAll(/community\.table\('prediction_markets(?:__|\.)(\w+)'\)/g)].map((m) => m[1]);
  if (names.length !== calls) throw new Error(`tables.malloy reads ${calls} tables, but only ${names.length} as community.table('prediction_markets__<name>') or ('prediction_markets.<name>')`);
  return names.sort();
}

export async function localPaths(pkg = PKG) {
  const t = await readFile(path.join(pkg, "tables.local.malloy"), "utf8");
  return [...t.matchAll(/duckdb\.table\('([^']+)'\)/g)].map((m) => m[1]).sort();
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (process.argv.includes("--files")) console.log((await publishedFiles()).join("\n"));
  if (process.argv.includes("--tables")) console.log((await loadList()).join("\n"));
  if (process.argv.includes("--local")) console.log((await localPaths()).join("\n"));
}
