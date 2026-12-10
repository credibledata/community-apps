// The SQL a named query runs, over the local twin.
//   node tooling/view_sql.mjs <query name> [GIVEN=value ...]
import { makeRuntime, PKG } from "./malloy_runtime.mjs";
import path from "node:path";
import { pathToFileURL } from "node:url";
const [name, ...rest] = process.argv.slice(2);
const givens = Object.fromEntries(rest.filter((a) => a.includes("=")).map((a) => a.split(/=(.*)/s).slice(0, 2)));
const { runtime } = await makeRuntime();
const model = runtime.loadModel(pathToFileURL(path.join(PKG, "index.malloy")));
console.log(await model.loadQueryByName(name).getSQL({ givens }));
