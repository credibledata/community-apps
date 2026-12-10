// One Malloy runtime for the local tooling. tables.malloy names the prod tables (the community database); local runs
// read tables.local.malloy in its place through the URL reader, so no tracked file is rewritten. PM_TABLES=prod reads
// the prod file as is.
import { SingleConnectionRuntime } from "@malloydata/malloy";
import { DuckDBConnection } from "@malloydata/db-duckdb";
import { readFile, mkdir } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const PKG = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const WORK = path.join(PKG, "data-local", "work", "app");
export const LOCAL = (process.env.PM_TABLES ?? "local") !== "prod";

export async function readModelFile(url) {
  const p = fileURLToPath(url);
  if (LOCAL && path.basename(p) === "tables.malloy") return readFile(path.join(path.dirname(p), "tables.local.malloy"), "utf8");
  return readFile(p, "utf8");
}

export async function makeRuntime(root = PKG) {
  const connection = new DuckDBConnection("duckdb", ":memory:", root);
  // the shared machine's caps; spills go inside this builder's work folder
  await mkdir(path.join(WORK, "duckdb-tmp"), { recursive: true });
  for (const s of ["SET memory_limit = '2GB'", "SET threads = 2", `SET temp_directory = '${path.join(WORK, "duckdb-tmp")}'`])
    await connection.runSQL(s);
  const runtime = new SingleConnectionRuntime({ connection, urlReader: { readURL: readModelFile } });
  return { connection, runtime };
}
