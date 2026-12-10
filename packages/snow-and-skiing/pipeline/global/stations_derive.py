"""Derived station tables for the global builder's sources, with pipeline/shared/seasons.py.

Reads tables/station_daily/<source>.parquet for the sources below and the metadata parts in
data-local/work/global/stations/. Writes stations/global.parquet and station_season,
station_climatology, station_now, station_weekly_odds, records as <table>/global.parquet, with the
same columns as the na builder's <table>/na.parquet.
"""
from __future__ import annotations

import sys
from multiprocessing import get_context
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, WORK, log, today, write_table  # noqa: E402
from shared import seasons as S  # noqa: E402

SOURCES = ["meteoswiss", "slf", "meteofrance", "geosphere", "dwd", "jma", "snowgrid"]
DAILY = TABLES / "station_daily"
BATCH = 60


def work(args):
    source, ids, as_of = args
    import duckdb

    con = duckdb.connect()
    con.execute("SET threads=1; SET memory_limit='900MB'")
    lst = ",".join(f"'{i}'" for i in ids)
    df = con.execute(f"SELECT * FROM '{DAILY}/{source}.parquet' WHERE station_id IN ({lst}) ORDER BY station_id, date").df()
    res = {"season": [], "climatology": [], "now": [], "weekly_odds": [], "records": []}
    for sid, g in df.groupby("station_id", sort=False):
        g = g.copy()
        g["date"] = pd.to_datetime(g["date"])
        r = S.process_series(sid, g, "N", as_of)
        if not r:
            continue
        for k in ("season", "climatology", "weekly_odds"):
            if isinstance(r[k], pd.DataFrame) and len(r[k]):
                r[k]["source"] = source
                res[k].append(r[k])
        if r["now"]:
            res["now"].append(r["now"])
        res["records"] += S.records_rows(sid, g, "N", qc=True)
    return {k: (pd.concat(v, ignore_index=True) if v and k not in ("now", "records") else v) for k, v in res.items()}


def main():
    import duckdb

    parts = [pd.read_parquet(WORK / "stations" / f"{s}.parquet") for s in SOURCES if (WORK / "stations" / f"{s}.parquet").exists()]
    stations = pd.concat(parts, ignore_index=True)
    write_table(stations, "stations", sub="global")
    as_of = today()
    jobs = []
    for src in SOURCES:
        f = DAILY / f"{src}.parquet"
        if not f.exists():
            log("missing", f)
            continue
        ids = [r[0] for r in duckdb.sql(f"SELECT DISTINCT station_id FROM '{f}' ORDER BY 1").fetchall()]
        jobs += [(src, ids[i : i + BATCH], as_of) for i in range(0, len(ids), BATCH)]
    log("station batches", len(jobs))
    acc = {"season": [], "climatology": [], "now": [], "weekly_odds": [], "records": []}
    with get_context("spawn").Pool(3) as pool:
        for out in pool.imap_unordered(work, jobs):
            for k in acc:
                if isinstance(out[k], pd.DataFrame):
                    acc[k].append(out[k])
                elif out[k]:
                    acc[k] += out[k]
    tabs = {
        "station_season": pd.concat(acc["season"], ignore_index=True),
        "station_climatology": pd.concat(acc["climatology"], ignore_index=True),
        "station_now": pd.DataFrame(acc["now"]),
        "station_weekly_odds": pd.concat(acc["weekly_odds"], ignore_index=True),
        "records": pd.DataFrame(acc["records"]),
    }
    for name, df in tabs.items():
        write_table(df, name, sub="global")


if __name__ == "__main__":
    main()
