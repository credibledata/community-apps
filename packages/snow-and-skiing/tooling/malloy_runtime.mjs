// One Malloy runtime for the local tooling. tables.malloy in git names the prod tables (the community database);
// local runs read tables.local.malloy in its place through the URL reader, so no tracked file is rewritten.
// SNOW_TABLES=prod reads the committed file as is. SNOWLINE_TABLES points the twin at another copy of data-local/tables
// (tooling/refresh.sh's staging copy).
import { SingleConnectionRuntime } from "@malloydata/malloy";
import { DuckDBConnection } from "@malloydata/db-duckdb";
import { readFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const PKG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const DATA = path.join(PKG, "data-local");
export const LOCAL = (process.env.SNOW_TABLES ?? "local") !== "prod";

export async function readModelFile(url) {
  const p = fileURLToPath(url);
  if (LOCAL && path.basename(p) === "tables.malloy") {
    const twin = await readFile(path.join(path.dirname(p), "tables.local.malloy"), "utf8");
    const T = process.env.SNOWLINE_TABLES;
    return T ? twin.replaceAll("'data-local/tables/", `'${path.resolve(PKG, T)}/`) : twin;
  }
  return readFile(p, "utf8");
}

export async function makeRuntime(root = PKG) {
  const connection = new DuckDBConnection("duckdb", ":memory:", root);
  // the shared machine's caps; spills go inside data-local
  await mkdir(path.join(DATA, "work", "duckdb-tmp"), { recursive: true });
  for (const s of ["SET memory_limit = '3GB'", "SET threads = 3", `SET temp_directory = '${path.join(DATA, "work", "duckdb-tmp")}'`])
    await connection.runSQL(s);
  const runtime = new SingleConnectionRuntime({ connection, urlReader: { readURL: readModelFile } });
  return { connection, runtime };
}
