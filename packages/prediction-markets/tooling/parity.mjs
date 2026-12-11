// The track records' parity gate: every number the model's record queries return equals the score step's own
// tables, cell by cell. The score step still writes pm_app_calibration, pm_app_skill, pm_app_money and
// pm_app_longshot locally (calibration.py) as the oracle; they no longer load. The board's and the question page's
// records are checked against pm_app_calibration the way board.py used to join them: venue all, the row's category,
// record_horizon_at and record_bin_at, 20 markets or more. Run after every full rebuild of the scored markets.
//   node tooling/parity.mjs           # exits 1 on any difference
//   PM_ORACLE=<dir> node tooling/parity.mjs   # read the oracle tables from <dir> instead of data-local/tables
import { makeRuntime, PKG } from "./malloy_runtime.mjs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const TOL = 1e-9;
const ORACLE = process.env.PM_ORACLE ?? path.join(PKG, "data-local", "tables");
const { runtime, connection } = await makeRuntime();
const model = runtime.loadModel(pathToFileURL(path.join(PKG, "index.malloy")));
const run = async (name, givens = {}) => (await model.loadQueryByName(name).run({ rowLimit: 200000, givens })).data.toObject();
const sql = async (q) => (await connection.runSQL(q, { rowLimit: 1000000 })).rows;
const t = (name) => `read_parquet('${path.join(ORACLE, name + ".parquet")}')`;
const num = (v) => (v == null ? null : typeof v === "bigint" ? Number(v) : v);

let problems = 0, compared = 0;
function same(label, key, a, b, cols) {
  for (const c of cols) {
    const x = num(a?.[c]), y = num(b?.[c]);
    compared++;
    const ok = x == null || y == null ? x == null && y == null
      : typeof x === "number" ? Math.abs(x - y) <= TOL * Math.max(1, Math.abs(y)) : x === y;
    if (!ok) { problems++; if (problems <= 25) console.log(`DIFF ${label} ${key} ${c}: model ${x} oracle ${y}`); }
  }
}
function match(label, got, want, keyCols, cols) {
  const k = (r) => keyCols.map((c) => { const v = num(r[c]); return typeof v === "number" ? v.toFixed(6) : String(v); }).join("|");
  const g = new Map(got.map((r) => [k(r), r]));
  if (got.length !== want.length) { problems++; console.log(`DIFF ${label}: ${got.length} rows, oracle ${want.length}`); }
  for (const w of want) {
    const r = g.get(k(w));
    if (!r) { problems++; if (problems <= 25) console.log(`DIFF ${label} ${k(w)}: missing in the model`); continue; }
    same(label, k(w), r, w, cols);
  }
}

const CAL = ["n", "mean_price", "yes_rate", "lo", "hi", "base_rate"];
const cats = (await sql(`select distinct category from ${t("pm_app_calibration")} order by 1`)).map((r) => r.category);
for (const cat of cats) {
  const want = await sql(`select * from ${t("pm_app_calibration")} where venue = 'all' and category = '${cat}'`);
  match(`track_grid[${cat}]`, await run("track_grid", { CAT: cat }), want, ["horizon", "bin_lo"], CAL);
  match(`q_record[${cat}]`, await run("q_record", { CAT: cat }), want, ["horizon", "bin_lo"], CAL);
  match(`calibration_by_horizon[${cat}]`, await run("calibration_by_horizon", { CAT: cat }),
    want.filter((r) => ["h180", "h30", "h1"].includes(r.horizon)), ["horizon", "bin_lo"], CAL);
}
for (const hz of ["h30", "h7", "h1"]) {
  const want = await sql(`select * from ${t("pm_app_calibration")} where venue <> 'all' and category = 'all' and horizon = '${hz}'`);
  match(`calibration_by_venue[${hz}]`, await run("calibration_by_venue", { HZ: hz }), want, ["venue", "bin_lo"], CAL);
}
match("skill_grid", await run("skill_grid"),
  await sql(`select * from ${t("pm_app_skill")} where venue <> 'all' and category <> 'all' and horizon = 'h7'`),
  ["venue", "category"], ["n_markets", "n_events", "brier", "log_loss", "base_rate", "brier_base", "skill"]);
const moneyCols = ["band_label", "band_order", "is_thin", "n", "brier", "brier_base", "skill"];
match("money", [...(await run("money")), ...(await run("money_all"))], await sql(`select * from ${t("pm_app_money")}`), ["venue", "band"], moneyCols);
match("longshot", await run("longshot"), await sql(`select * from ${t("pm_app_longshot")}`), ["venue", "bucket_lo"],
  ["bucket_hi", "n", "return_before", "return_after"]);

// the board's and the question page's records, joined as board.py did before the model attached them
const REC = ["rec_horizon", "rec_bin_lo", "rec_n", "rec_yes_rate", "rec_lo", "rec_hi", "rec_base_rate", "has_record", "rec_verdict"];
for (const [q, table, pageKeys] of [["board", "pm_app_board", ["question_id", "venue", "outcome_label"]],
                                    ["q_markets", "pm_app_q_markets", ["question_id", "venue", "outcome_label"]]]) {
  const want = await sql(`
    select p.question_id, p.venue, p.outcome_label, c.horizon rec_horizon, c.bin_lo rec_bin_lo, c.n rec_n,
           c.yes_rate rec_yes_rate, c.lo rec_lo, c.hi rec_hi, c.base_rate rec_base_rate, c.n is not null has_record,
           case when c.n is null then null when p.price_now < c.lo then 'came_true_more'
                when p.price_now > c.hi then 'came_true_less' else 'about_right' end rec_verdict
    from read_parquet('${path.join(PKG, "data-local", "tables", table + ".parquet")}') p
    left join ${t("pm_app_calibration")} c on c.venue = 'all' and c.category = p.category and c.horizon = p.record_horizon_at
      and abs(c.bin_lo - p.record_bin_at) < 1e-9 and c.n >= 20`);
  const got = [];
  for (const qid of [...new Set(want.map((r) => r.question_id))]) got.push(...(await run(q, { Q: qid })).filter((r) => r.question_id === qid));
  const uniq = [...new Map(got.map((r) => [pageKeys.map((c) => String(r[c])).join("|"), r])).values()];
  match(q, uniq, want, pageKeys, REC);
}
console.log(`parity: ${compared} values compared, ${problems} differences`);
process.exit(problems ? 1 : 0);
