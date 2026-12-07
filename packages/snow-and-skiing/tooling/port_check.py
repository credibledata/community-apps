"""The Malloy port's equality gate: each page table the model builds (tooling/build_tables.mjs) against the same table
as the SQL path wrote it, row by key and column by column. Numbers match within 1e-9 relative, everything else
exactly, nulls only with nulls; a missing or extra column, a repeated key or a row on one side only fails the table.

  pipeline/.venv/bin/python -I tooling/port_check.py BUILT_DIR REFERENCE_DIR [table ...]

Exit 0 when every table named (default: every table both folders hold) matches.
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb

KEYS = {
    "area_card": ["area_id"], "notable_runs": ["run_id", "area_id"], "area_profiles": ["run_id", "seq"],
    "region_alive_lost": ["ski_region"], "april1_century": ["year"], "april1_pairs": ["other_year"], "credits": ["key"],
    "daily_stations": ["station_id"], "daily_normals": ["station_id", "measure", "dos"], "year_clock": ["hemisphere", "doy"],
    "ims_now": ["area_id"], "storms_of_record": ["kind", "place"], "hero_daily": ["station_id", "year", "dos"],
    "white_christmas": ["area_id"], "station_fan": ["station_id", "measure", "dos"],
    "station_curve": ["station_id", "season", "dos"], "station_card": ["station_id"], "elev_now": ["station_id"],
    "slow_start": ["region_type", "region", "early_date"], "area_station": ["area_id", "station_id"], "area_driver": ["area_id"],
    "area_driver_plain": ["area_id"], "area_climatology": ["area_id", "measure", "dos"], "area_now": ["area_id"],
    "area_curve": ["area_id", "season", "dos"], "area_season": ["area_id", "season"], "area_analogs": ["area_id", "rank"],
    "area_weekly_odds": ["area_id", "week_of_season"], "melt_trends": ["station_id"], "region_january": ["ski_region"],
    "region_density": ["ski_region"], "us_area_facts": ["area_id"], "us_region_season": ["nsaa_region", "season"],
    "station_main": ["station_id"], "station_region": ["station_id"],
    "nh_snow_week": ["region", "season", "week_of_season"], "nh_snow_month": ["region", "year", "month"],
    "mountain_gate": ["gate_region"], "nsaa_season": ["season", "region"],
}
NUM = ("DOUBLE", "FLOAT", "REAL", "DECIMAL", "INTEGER", "BIGINT", "SMALLINT", "TINYINT", "HUGEINT", "UBIGINT", "UINTEGER")


def q(con, sql):
    return con.execute(sql).fetchall()


def check(con, name: str, a: Path, b: Path) -> list[str]:
    ta = dict(q(con, f"SELECT column_name, column_type FROM (DESCRIBE SELECT * FROM '{a}')"))
    tb = dict(q(con, f"SELECT column_name, column_type FROM (DESCRIBE SELECT * FROM '{b}')"))
    errs = []
    if set(ta) != set(tb):
        errs.append(f"columns only built: {sorted(set(ta) - set(tb))}; only reference: {sorted(set(tb) - set(ta))}")
    na, nb = q(con, f"SELECT count(*) FROM '{a}'")[0][0], q(con, f"SELECT count(*) FROM '{b}'")[0][0]
    key = KEYS.get(name)
    cols = [c for c in tb if c in ta]
    if not key:  # a table with no key: equal as multisets of rows
        sel = ", ".join(f'"{c}"' for c in cols)
        d1 = q(con, f"SELECT count(*) FROM (SELECT {sel} FROM '{a}' EXCEPT ALL SELECT {sel} FROM '{b}')")[0][0]
        d2 = q(con, f"SELECT count(*) FROM (SELECT {sel} FROM '{b}' EXCEPT ALL SELECT {sel} FROM '{a}')")[0][0]
        if d1 or d2:
            errs.append(f"rows only built {d1}, only reference {d2} (no key: whole rows compared)")
        return errs, na, nb
    k = ", ".join(f'"{c}"' for c in key)
    for side, f in (("built", a), ("reference", b)):
        dup = q(con, f"SELECT count(*) - count(DISTINCT ({k})) FROM '{f}'")[0][0]
        if dup:
            errs.append(f"{side}: {dup} repeated keys")
    on = " AND ".join(f'x."{c}" IS NOT DISTINCT FROM y."{c}"' for c in key)
    only_a = q(con, f"SELECT count(*) FROM '{a}' x WHERE NOT EXISTS (SELECT 1 FROM '{b}' y WHERE {on})")[0][0]
    only_b = q(con, f"SELECT count(*) FROM '{b}' y WHERE NOT EXISTS (SELECT 1 FROM '{a}' x WHERE {on})")[0][0]
    if only_a or only_b:
        ex = q(con, f"SELECT {k} FROM '{a}' x WHERE NOT EXISTS (SELECT 1 FROM '{b}' y WHERE {on}) LIMIT 3")
        ey = q(con, f"SELECT {k} FROM '{b}' y WHERE NOT EXISTS (SELECT 1 FROM '{a}' x WHERE {on}) LIMIT 3")
        errs.append(f"rows only built {only_a} {ex}, only reference {only_b} {ey}")
    conds = []
    for c in cols:
        if c in key:
            continue
        num = ta[c].startswith(NUM) and tb[c].startswith(NUM)
        if num:
            bad = (f'NOT (x."{c}" IS NOT DISTINCT FROM y."{c}" OR (x."{c}" IS NOT NULL AND y."{c}" IS NOT NULL AND '
                   f'abs(x."{c}"::DOUBLE - y."{c}"::DOUBLE) <= 1e-9 * greatest(abs(x."{c}"::DOUBLE), abs(y."{c}"::DOUBLE))))')
        elif ta[c] == tb[c]:
            bad = f'x."{c}" IS DISTINCT FROM y."{c}"'
        else:
            bad = f'x."{c}"::VARCHAR IS DISTINCT FROM y."{c}"::VARCHAR'
        conds.append((c, bad))
    if conds:
        sums = ", ".join(f"sum(({b})::INT)" for _, b in conds)
        counts = q(con, f"SELECT {sums} FROM '{a}' x JOIN '{b}' y ON {on}")[0]
        for (c, b_), n in zip(conds, counts):
            if n:
                xk = ", ".join(f'x."{c2}"' for c2 in key)
                ex = q(con, f'SELECT {xk}, x."{c}", y."{c}" FROM \'{a}\' x JOIN \'{b}\' y ON {on} WHERE {b_} LIMIT 3')
                errs.append(f"{c}: {n} rows differ, e.g. {ex}")
    return errs, na, nb


def main():
    built, ref = Path(sys.argv[1]), Path(sys.argv[2])
    names = sys.argv[3:] or sorted(p.stem for p in built.glob("*.parquet") if (ref / p.name).exists())
    con = duckdb.connect()
    con.execute("SET threads=3; SET memory_limit='3GB'")
    failed = 0
    for n in names:
        a, b = built / f"{n}.parquet", ref / f"{n}.parquet"
        if not a.exists() or not b.exists():
            print(f"FAIL {n}: missing {'built' if not a.exists() else 'reference'} file")
            failed += 1
            continue
        errs, na, nb = check(con, n, a, b)
        print(f"{'FAIL' if errs else 'ok  '} {n:22} {na:>9} rows built, {nb:>9} reference")
        for e in errs:
            print(f"       {e}")
        failed += bool(errs)
    print(f"{len(names) - failed} of {len(names)} tables match")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
