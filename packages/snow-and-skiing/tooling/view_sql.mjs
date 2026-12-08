// The SQL the model runs for every row of a table's source, as the pages read it (<name>_t), over the local twin:
// for a daily table, the newest version of each key that is not removed.
//   node tooling/view_sql.mjs <name>      prints the SQL (paths relative to the package folder)
import { makeRuntime, PKG } from "./malloy_runtime.mjs";
import path from "node:path";
import { pathToFileURL } from "node:url";
const name = process.argv[2];
const { runtime } = await makeRuntime();
const model = runtime.loadModel(pathToFileURL(path.join(PKG, "index.malloy")));
console.log(await model.loadQuery(`run: ${name}_t -> { select: * }`).getSQL());
