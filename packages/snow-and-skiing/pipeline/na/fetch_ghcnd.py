"""GHCN-Daily for the US and Canada, read in place from the AWS Parquet by_year files.

  fetch_ghcnd.py meta                 station list and inventory from NCEI
  fetch_ghcnd.py snow                 SNOW and SNWD, all years, all US and Canadian stations
  fetch_ghcnd.py extra                PRCP, TMAX, TMIN for the selected station set only
                                      (needs work/na/ghcnd_selected.csv from build_ghcnd.py)

Writes one local Parquet per element and year under raw/ghcnd/by_year/ELEMENT=X/YEAR=Y.parquet (resumable:
existing files are skipped; the current and previous year are always refreshed). Rows keep their flags;
QC happens downstream. SNOTEL rows (USS prefix) are left out: SNOTEL comes from NRCS directly.
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import NAWORK, TODAY, duck, get, log, raw_dir  # noqa: E402

OUT = raw_dir("ghcnd")
S3 = "s3://noaa-ghcn-pds/parquet/by_year"


def meta():
    for name in ("ghcnd-stations.txt", "ghcnd-inventory.txt"):
        r = get(f"https://www.ncei.noaa.gov/pub/data/ghcn/daily/{name}", timeout=600)
        (OUT / name).write_bytes(r.content)
        log(name, len(r.content))


def years_for(con, element):
    rows = con.execute(
        f"select distinct regexp_extract(file, 'YEAR=(\\d+)', 1)::int y from glob('{S3}/YEAR=*/ELEMENT={element}/*.parquet') order by 1"
    ).fetchall()
    return [r[0] for r in rows]


def pull(elements, id_filter_sql, first_year=None):
    con = duck()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-east-1'; SET http_retries=8; SET http_retry_wait_ms=2000;")
    for el in elements:
        d = OUT / "by_year" / f"ELEMENT={el}"
        d.mkdir(parents=True, exist_ok=True)
        years = years_for(con, el)
        if first_year:
            years = [y for y in years if y >= first_year]
        for y in years:
            path = d / f"YEAR={y}.parquet"
            if path.exists() and y < TODAY.year - 1:
                continue
            tmp = path.with_suffix(".tmp")
            con.execute(f"""
                COPY (
                  SELECT ID AS id, strptime(DATE, '%Y%m%d')::DATE AS date, DATA_VALUE::INTEGER AS value,
                         NULLIF(trim(M_FLAG), '') AS mflag, NULLIF(trim(Q_FLAG), '') AS qflag,
                         NULLIF(trim(S_FLAG), '') AS sflag
                  FROM read_parquet('{S3}/YEAR={y}/ELEMENT={el}/*.parquet')
                  WHERE {id_filter_sql}
                ) TO '{tmp}' (FORMAT parquet, COMPRESSION zstd)
            """)
            os.replace(tmp, path)
            if y % 10 == 0 or y >= TODAY.year - 1:
                log(el, y, "done")


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "snow"
    if what == "meta":
        meta()
    elif what == "snow":
        pull(["SNOW", "SNWD"], "(ID LIKE 'US%' OR ID LIKE 'CA%') AND ID NOT LIKE 'USS%'")
    elif what == "extra":
        sel = NAWORK / "ghcnd_selected.csv"
        ids = [ln.split(",")[0].strip() for ln in sel.read_text().splitlines()[1:] if ln.strip()]
        lst = ",".join(f"'{i}'" for i in ids)
        # PRCP/TMAX/TMIN only from 1900: the trend set's useful span; older years are tiny anyway
        pull(["PRCP", "TMAX", "TMIN"], f"ID IN ({lst})", first_year=int(os.environ.get("GHCND_EXTRA_FIRST", "1900")))


if __name__ == "__main__":
    main()
