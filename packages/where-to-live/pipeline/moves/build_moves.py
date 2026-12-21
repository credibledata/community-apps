"""IRS SOI county-to-county migration, 2019-2020 through 2023-2024: who moved where, and the county totals.

    python -I pipeline/moves/build_moves.py
writes data-local/tables/moves.parquet and data-local/tables/move_totals.parquet

Source files: https://www.irs.gov/pub/irs-soi/countyinflow<YY><YY>.csv and countyoutflow<YY><YY>.csv, cached in
data-local/raw/irs. Choices made here (the full account is in pipeline/moves/TABLES.md):
- Pairs come from the INFLOW files only. Every county-to-county pair appears in both the inflow file (keyed by the
  destination) and the outflow file (keyed by the origin); the script checks that the two files hold the same pairs
  with the same returns and people (AGI may differ by $1,000 of rounding) and stops if they do not, so taking one
  file loses nothing and counts nothing twice.
- County totals come from each file's own summary rows: "in" from the inflow file's rows for the county, "out" from
  the outflow file's rows. They are not sums of the pairs, because pairs under 20 returns are not published.
- Connecticut: 2019-2020 and 2020-2021 use the 8 old counties (09001-09015), which do not nest in the 9 planning
  regions of the master list. Rows with an old CT code at either end are dropped, not split; those years have no CT
  totals. 2021-2022 on use the planning regions (09110-09190) directly.
"""
import pathlib, sys, time, urllib.request
import duckdb

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/irs"
TABLES = PKG / "data-local/tables"
MASTER = TABLES / "counties.parquet"
SPANS = {"1920": "2019-2020", "2021": "2020-2021", "2122": "2021-2022", "2223": "2022-2023", "2324": "2023-2024"}
UA = {"User-Agent": "community-apps-where-to-live"}


def fetch(name):
    path = RAW / name
    if not path.exists():
        req = urllib.request.Request(f"https://www.irs.gov/pub/irs-soi/{name}", headers=UA)
        path.write_bytes(urllib.request.urlopen(req, timeout=120).read())
        time.sleep(1)
    return path


RAW.mkdir(parents=True, exist_ok=True)
con = duckdb.connect()
con.execute(f"CREATE TABLE master AS SELECT fips FROM '{MASTER}'")

# One long table of every row of every file. The 2020-2021 and 2021-2022 files write codes without leading zeros,
# so every code is padded. n1/n2/agi of -1 mean "suppressed" in the IRS layout and become null.
parts = []
for yy, span in SPANS.items():
    for kind in ("inflow", "outflow"):
        p = fetch(f"county{kind}{yy}.csv")
        # inflow rows are keyed by the destination (y2) county, outflow rows by the origin (y1) county
        key, other = ("y2", "y1") if kind == "inflow" else ("y1", "y2")
        parts.append(f"""
          SELECT '{span}' AS year_span, '{kind}' AS kind,
                 lpad({key}_statefips, 2, '0') || lpad({key}_countyfips, 3, '0') AS county,
                 lpad({other}_statefips, 2, '0') AS o_state, lpad({other}_countyfips, 3, '0') AS o_county,
                 nullif(n1::BIGINT, -1) AS n1, nullif(n2::BIGINT, -1) AS n2,
                 CASE WHEN agi::BIGINT = -1 AND n1::BIGINT = -1 THEN NULL ELSE agi::BIGINT END AS agi
          FROM read_csv('{p}', all_varchar=true, header=true)""")
con.execute("CREATE TABLE raw AS " + " UNION ALL ".join(parts))

# A real county at the other end has a state code 01-56. 57 = foreign, 58/59 = "other flows" lumps,
# 96/97/98 = the county's own summary rows.
con.execute("""
CREATE TABLE pairs AS
SELECT year_span, kind,
       CASE WHEN kind = 'inflow' THEN o_state || o_county ELSE county END AS from_fips,
       CASE WHEN kind = 'inflow' THEN county ELSE o_state || o_county END AS to_fips,
       n1, n2, agi
FROM raw WHERE o_state::INT BETWEEN 1 AND 56
""")

# Inflow and outflow must carry the same pairs with the same values; otherwise "use one file" would lose data.
bad = con.execute("""
SELECT year_span, count(*) FILTER (WHERE i.from_fips IS NULL OR o.from_fips IS NULL) AS unmatched,
       count(*) FILTER (WHERE i.n1 IS DISTINCT FROM o.n1 OR i.n2 IS DISTINCT FROM o.n2
                        OR abs(i.agi - o.agi) > 1) AS differ,
       count(*) FILTER (WHERE abs(i.agi - o.agi) = 1) AS agi_rounding,
       count(*) AS n
FROM (SELECT * FROM pairs WHERE kind = 'inflow') i
FULL JOIN (SELECT * FROM pairs WHERE kind = 'outflow') o USING (year_span, from_fips, to_fips)
GROUP BY 1 ORDER BY 1
""").fetchall()
for span, unmatched, differ, rounding, n in bad:
    print(f"inflow vs outflow {span}: {n} pairs incl. non-movers, {unmatched} in one file only, {differ} differ, "
          f"{rounding} differ by $1,000 of AGI (rounding)")
    if unmatched or differ:
        sys.exit(f"inflow and outflow files disagree for {span}; the one-file choice is not safe")

dropped = con.execute("""
SELECT year_span, count(*) FROM pairs
WHERE kind = 'inflow' AND from_fips <> to_fips
  AND (from_fips NOT IN (SELECT fips FROM master) OR to_fips NOT IN (SELECT fips FROM master))
GROUP BY 1 ORDER BY 1
""").fetchall()
for span, n in dropped:
    print(f"moves {span}: dropped {n} pairs with a code outside the master list (old CT counties)")

con.execute(f"""
COPY (
  SELECT year_span, from_fips, to_fips,
         n1 AS returns, n2 AS people, agi * 1000 AS agi_usd
  FROM pairs
  WHERE kind = 'inflow' AND from_fips <> to_fips
    AND from_fips IN (SELECT fips FROM master) AND to_fips IN (SELECT fips FROM master)
  ORDER BY year_span, to_fips, people DESC, from_fips
) TO '{TABLES / "moves.parquet"}' (FORMAT parquet)
""")

# County totals. Domestic only: the 97/000 "Total Migration-US" rows. 97/003 in the inflow file is moves in from a
# different state. Non-movers are the row whose other end is the county itself.
con.execute(f"""
COPY (
  WITH t AS (
    SELECT year_span, county AS fips,
      max(n2) FILTER (WHERE kind='inflow'  AND o_state='97' AND o_county='000') AS people_in,
      max(n2) FILTER (WHERE kind='outflow' AND o_state='97' AND o_county='000') AS people_out,
      max(n1) FILTER (WHERE kind='inflow'  AND o_state='97' AND o_county='000') AS returns_in,
      max(n1) FILTER (WHERE kind='outflow' AND o_state='97' AND o_county='000') AS returns_out,
      max(agi) FILTER (WHERE kind='inflow'  AND o_state='97' AND o_county='000') * 1000 AS agi_in_usd,
      max(agi) FILTER (WHERE kind='outflow' AND o_state='97' AND o_county='000') * 1000 AS agi_out_usd,
      max(n2) FILTER (WHERE kind='inflow'  AND o_state='97' AND o_county='003') AS people_in_from_other_states,
      max(n2) FILTER (WHERE kind='inflow'  AND o_state || o_county = county) AS non_mover_people,
      max(n1) FILTER (WHERE kind='inflow'  AND o_state || o_county = county) AS non_mover_returns
    FROM raw GROUP BY 1, 2
  )
  SELECT fips, year_span, people_in, people_out, people_in - people_out AS net_people,
         returns_in, returns_out, agi_in_usd, agi_out_usd, people_in_from_other_states,
         non_mover_people, non_mover_returns
  FROM t WHERE fips IN (SELECT fips FROM master)
  ORDER BY year_span, fips
) TO '{TABLES / "move_totals.parquet"}' (FORMAT parquet)
""")

# Coverage: master counties with a value, per year span.
print()
ok = True
mv = con.execute(f"""
SELECT year_span, count(*), count(DISTINCT to_fips), count(DISTINCT from_fips), min(returns)
FROM '{TABLES / "moves.parquet"}' GROUP BY 1 ORDER BY 1""").fetchall()
for span, n, dests, origins, min_returns in mv:
    print(f"moves {span}: {n} pairs, {dests} destination counties, {origins} origin counties, smallest flow {min_returns} returns")
    # most small counties have no single inbound flow of 20+ returns, so fewer counties appear here than in totals
    ok &= dests >= 2700 and min_returns >= 20
cols = ["people_in", "people_out", "net_people", "agi_in_usd", "people_in_from_other_states", "non_mover_people"]
cov = con.execute(f"""
SELECT year_span, {", ".join(f"count({c})" for c in cols)}
FROM '{TABLES / "move_totals.parquet"}' GROUP BY 1 ORDER BY 1""").fetchall()
n_master = con.execute("SELECT count(*) FROM master").fetchone()[0]
for row in cov:
    span, counts = row[0], row[1:]
    print(f"move_totals {span}: of {n_master} master counties, " + ", ".join(f"{c} {n}" for c, n in zip(cols, counts)))
    # moves in from other states are suppressed under 20 returns, so that column covers fewer counties
    ok &= min(c for col, c in zip(cols, counts) if col != "people_in_from_other_states") >= 3000 and counts[4] >= 2700
if not ok:
    sys.exit("coverage below what the IRS files should give")
