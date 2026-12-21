"""Doctors and hospitals per county from HRSA's Area Health Resources File, 2025-2026 release (CY2024 data).

    python -I pipeline/risk/build_health_access.py
writes data-local/tables/health_access.parquet

Fields (from "AHRF County CY2024 Technical Documentation.xlsx"):
  md_do_pcp_24_nr     Primary Care, MDs and DOs, No Residents, Fed and non-fed, AMA Physician Professional Data 2024
  popn_est_24         Population Estimate, Census County Pop Est, 2024
  hosp_24             # Total Hospitals, AHA Survey Database 2024
  hosp_beds_24        Hospital Beds, Total Hospitals, AHA Survey Database 2024
  hpsa_prim_care_24   HPSA Code - Primary Care 05/24: 0 none, 1 whole county, 2 part of the county
Connecticut: the file carries AMA physicians and Census population on the 9 planning regions, and AHA hospitals and
HPSA codes on the 8 old counties. Old counties and planning regions do not nest, so hospital counts, beds and the
shortage code stay empty for Connecticut rather than being copied or split.
"""
import pathlib, sys, zipfile

import duckdb

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, TABLES, coverage, fetch  # noqa: E402

RAWDIR = RAW / "ahrf"
OUT = TABLES / "health_access.parquet"
DATA = "https://data.hrsa.gov/DataDownload/AHRF/AHRF_COUNTY_DATA_CY2024_CSV.zip"
DOCS = "https://data.hrsa.gov/DataDownload/AHRF/AHRF_COUNTY_USER_TECH_CY2024.zip"
SUB = "AHRF_COUNTY_DATA_CY2024_CSV/Main County Files"

z = fetch(DATA, RAWDIR / "AHRF_COUNTY_DATA_CY2024_CSV.zip")
fetch(DOCS, RAWDIR / "AHRF_COUNTY_USER_TECH_CY2024.zip")
need = [f"{SUB}/ahrfcy2024_{p}.csv" for p in ("hp", "hf", "geo", "pop")]
with zipfile.ZipFile(z) as zf:
    for n in need:
        if not (RAWDIR / n).exists():
            zf.extract(n, RAWDIR)

con = duckdb.connect()
for p in ("hp", "hf", "geo", "pop"):
    con.execute(f"CREATE VIEW {p} AS SELECT * FROM read_csv('{RAWDIR / SUB}/ahrfcy2024_{p}.csv', all_varchar=true)")

con.execute(f"""
CREATE TABLE out AS
SELECT m.fips,
       try_cast(hp.md_do_pcp_24_nr AS INTEGER)              AS primary_care_physicians,
       2024                                                  AS primary_care_physicians_year,
       try_cast(pop.popn_est_24 AS INTEGER)                  AS population,
       2024                                                  AS population_year,
       round(try_cast(hp.md_do_pcp_24_nr AS DOUBLE) / nullif(try_cast(pop.popn_est_24 AS DOUBLE), 0) * 100000, 1)
                                                             AS primary_care_per_100k,
       try_cast(hf.hosp_24 AS INTEGER)                       AS hospitals,
       try_cast(hf.hosp_beds_24 AS INTEGER)                  AS hospital_beds,
       CASE geo.hpsa_prim_care_24 WHEN '0' THEN 'none' WHEN '1' THEN 'whole county'
            WHEN '2' THEN 'part of county' END              AS primary_care_shortage_area
FROM '{TABLES / "counties.parquet"}' m
LEFT JOIN hp  ON hp.fips_st_cnty  = m.fips
LEFT JOIN hf  ON hf.fips_st_cnty  = m.fips
LEFT JOIN geo ON geo.fips_st_cnty = m.fips
LEFT JOIN pop ON pop.fips_st_cnty = m.fips
""")
bad = con.execute("""SELECT count(*) FROM out o JOIN geo ON geo.fips_st_cnty=o.fips
                     WHERE geo.hpsa_prim_care_24 IS NOT NULL AND o.primary_care_shortage_area IS NULL""").fetchone()[0]
if bad:
    sys.exit(f"{bad} unexpected HPSA codes")
con.execute(f"COPY (SELECT * FROM out ORDER BY fips) TO '{OUT}' (FORMAT parquet)")

print(con.execute(f"""
SELECT o.fips, m.county_name, m.state_abbr, primary_care_physicians AS pcp, population, primary_care_per_100k AS per100k,
       hospitals, hospital_beds AS beds, primary_care_shortage_area AS hpsa
FROM '{OUT}' o JOIN '{TABLES / "counties.parquet"}' m USING (fips)
WHERE o.fips LIKE '09%' OR o.fips IN ('02063','02066','06037','12086','56039','48301','15005','51678','36061')
ORDER BY 1""").df().to_string(index=False))
print(con.execute(f"""SELECT primary_care_shortage_area, count(*) FROM '{OUT}' GROUP BY 1 ORDER BY 2 DESC""").df()
      .to_string(index=False))
print(con.execute(f"""SELECT count(*) FILTER (WHERE primary_care_physicians = 0) AS zero_pcp,
       median(primary_care_per_100k) AS median_per100k,
       sum(primary_care_physicians) AS total_pcp, sum(population) AS total_pop FROM '{OUT}'""").df().to_string(index=False))

coverage(OUT, {"primary_care_physicians": 3140, "population": 3140, "primary_care_per_100k": 3140,
               "hospitals": 3130, "hospital_beds": 3130, "primary_care_shortage_area": 3130}, con)
