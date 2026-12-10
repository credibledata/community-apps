"""GHCN-Daily station set and daily rows for the US and Canada.

  build_ghcnd.py select   choose the mountain and long-record trend set -> work/na/ghcnd_selected.csv
  build_ghcnd.py daily    write tables/station_daily/ghcnd.parquet and station_daily/eccc.parquet

Selection (about 2,500 stations), from SNOW and SNWD seasons that are complete (90% of 1 Nov-30 Apr with a
QC-passed value):
  mountain  for every US or Canadian ski area, the 2 stations with the most complete seasons within 30 km
            and inside the area's base-to-summit range +-300 m (5+ complete seasons, data since 2020)
  trend     in every 1x1 degree box, the station with the most complete seasons (60+, last complete 2015+)
  high      every station at 1,800 m or more with 20+ complete seasons
  hero      a short hand list of famous long-record stations
Canadian ECCC stations chosen by fetch_eccc.py are written under source eccc instead: their history is the
GHCN copy of the ECCC record (CAN* ids) and the current season comes from the ECCC API.
"""
from __future__ import annotations

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import NAWORK, RAW, TABLES, duck, log  # noqa: E402
from shared.seasons import register_sql_macros  # noqa: E402

G = RAW / "ghcnd"
HEROES = {
    "USC00420072": "Alta, UT", "USC00048758": "Tahoe City, CA", "USC00051959": "Crested Butte, CO",
    "USW00014755": "Mount Washington, NH", "USC00456898": "Paradise, Mount Rainier, WA", "USC00050909": "Breckenridge, CO",
    "USC00435416": "Mount Mansfield, VT", "USC00458089": "Stevens Pass, WA", "USC00048331": "Soda Springs, CA",
    "USC00045280": "Mammoth Lakes, CA", "USC00050674": "Berthoud Pass, CO",
}
ECCC_HEROES = {"1108906": "Whistler Roundhouse, BC"}
SEL = NAWORK / "ghcnd_selected.csv"


def stations_sql():
    return f"""
      SELECT trim(substr(line,1,11)) id, trim(substr(line,13,8))::DOUBLE lat, trim(substr(line,22,9))::DOUBLE lon,
             nullif(trim(substr(line,32,6))::DOUBLE, -999.9) elev, trim(substr(line,39,2)) state, trim(substr(line,42,30)) name
      FROM read_csv('{G}/ghcnd-stations.txt', columns={{'line':'VARCHAR'}}, header=false, delim='\\x01', quote='')
      WHERE (line LIKE 'US%' OR line LIKE 'CA%') AND line NOT LIKE 'USS%'"""


def select():
    con = duck()
    register_sql_macros(con)
    con.execute(f"CREATE TABLE st AS {stations_sql()}")
    con.execute(f"""CREATE TABLE ss0 AS SELECT id, ELEMENT el, season_of(date,'N') season,
        count(*) FILTER (WHERE value IS NOT NULL AND qflag IS NULL AND dos_of(date,'N') BETWEEN 92 AND 272) n
        FROM read_parquet('{G}/by_year/*/*.parquet', hive_partitioning=true) GROUP BY ALL""")
    con.execute("CREATE TABLE ss AS SELECT id, season, max(n) n FROM ss0 GROUP BY ALL")
    con.execute("""CREATE TABLE agg AS SELECT id, count(*) FILTER (WHERE n >= 163) nc, max(season) FILTER (WHERE n >= 163) lastc,
        max(season) last FROM ss GROUP BY id""")
    con.execute(f"""CREATE TABLE sk AS SELECT area_id, lat, lon, base_m, summit_m FROM '{TABLES}/ski_areas.parquet'
        WHERE country IN ('US','CA') AND lat IS NOT NULL""")
    con.execute("""CREATE TABLE pairs AS SELECT sk.area_id, st.id, agg.nc,
        12742*asin(sqrt(pow(sin(radians(sk.lat-st.lat)/2),2)+cos(radians(st.lat))*cos(radians(sk.lat))*pow(sin(radians(sk.lon-st.lon)/2),2))) km
        FROM st JOIN agg USING (id) JOIN sk ON abs(sk.lat-st.lat) < 0.3 AND abs(sk.lon-st.lon) < 0.45
          AND (sk.base_m IS NULL OR st.elev BETWEEN sk.base_m - 300 AND coalesce(sk.summit_m, sk.base_m + 500) + 300)
        WHERE agg.nc >= 5 AND agg.last >= 2020""")
    con.execute("""CREATE TABLE sel AS
        SELECT id, 'mountain' why FROM (SELECT *, row_number() OVER (PARTITION BY area_id ORDER BY nc DESC, km) r FROM pairs WHERE km <= 30) WHERE r <= 2
        UNION ALL SELECT id, 'trend' FROM (SELECT st.id, row_number() OVER (PARTITION BY floor(lat), floor(lon) ORDER BY nc DESC) r
                   FROM st JOIN agg USING (id) WHERE nc >= 60 AND lastc >= 2015) WHERE r = 1
        UNION ALL SELECT id, 'high' FROM st JOIN agg USING (id) WHERE elev >= 1800 AND nc >= 20""")
    for i in HEROES:
        con.execute("INSERT INTO sel VALUES (?, 'hero')", [i])
    ec = pd.read_parquet(RAW / "eccc" / "selected.parquet")
    ec["id"] = "CAN0" + ec["climate_id"].astype(str)
    con.register("ec", ec[["id"]])
    df = con.execute("""
        SELECT st.id, string_agg(DISTINCT why, ',') why, any_value(agg.nc) complete_seasons,
               CASE WHEN st.id IN (SELECT id FROM ec) THEN 'eccc' ELSE 'ghcnd' END source
        FROM (SELECT * FROM sel UNION ALL SELECT id, 'eccc' FROM ec) s JOIN st USING (id) LEFT JOIN agg USING (id)
        GROUP BY st.id ORDER BY st.id""").df()
    df.to_csv(SEL, index=False)
    log("selected", len(df), df.groupby("source").size().to_dict())


def daily():
    con = duck()
    register_sql_macros(con)
    sel = pd.read_csv(SEL)
    con.register("sel", sel[["id", "source"]])
    have_extra = (G / "by_year" / "ELEMENT=TMIN").exists()
    elements = "('SNOW','SNWD','PRCP','TMAX','TMIN')" if have_extra else "('SNOW','SNWD')"
    log("pivoting GHCN", "with PRCP/TMAX/TMIN" if have_extra else "snow only")
    # pivot one year at a time (a single pivot of all years does not fit in 3 GB), then sort once
    parts = NAWORK / "ghcnd_pivot"
    parts.mkdir(exist_ok=True)
    for f in parts.glob("*.parquet"):
        f.unlink()
    years = sorted({int(p.stem.split("=")[1]) for p in (G / "by_year").glob("ELEMENT=*/YEAR=*.parquet")})
    for y in years:
        files = [str(p) for p in (G / "by_year").glob(f"ELEMENT=*/YEAR={y}.parquet")
                 if p.parent.name.split("=")[1] in eval(elements)]
        flist = "[" + ",".join(f"'{x}'" for x in files) + "]"
        con.execute(f"""COPY (
            SELECT r.id, r.date,
              max(CASE WHEN ELEMENT='SNWD' THEN value/10.0 END)::FLOAT depth_cm,
              max(CASE WHEN ELEMENT='SNOW' THEN value/10.0 END)::FLOAT snowfall_cm,
              max(CASE WHEN ELEMENT='PRCP' THEN value/10.0 END)::FLOAT precip_mm,
              max(CASE WHEN ELEMENT='TMAX' THEN value/10.0 END)::FLOAT tmax_c,
              max(CASE WHEN ELEMENT='TMIN' THEN value/10.0 END)::FLOAT tmin_c
            FROM read_parquet({flist}, hive_partitioning=true) r
            WHERE r.id IN (SELECT id FROM sel) AND qflag IS NULL AND value IS NOT NULL
              AND value >= CASE WHEN ELEMENT IN ('TMAX','TMIN') THEN -999 ELSE 0 END
            GROUP BY ALL) TO '{parts}/y{y}.parquet' (FORMAT parquet)""")
    con.execute(f"CREATE VIEW g AS SELECT * FROM read_parquet('{parts}/*.parquet')")
    out = TABLES / "station_daily"
    out.mkdir(exist_ok=True)
    cols = "date, season_of(date,'N')::SMALLINT season, dos_of(date,'N')::SMALLINT dos, NULL::FLOAT swe_mm, depth_cm, snowfall_cm, precip_mm, tmax_c, tmin_c"
    con.execute(f"""COPY (SELECT 'ghcnd:' || id station_id, {cols} FROM g WHERE id IN (SELECT id FROM sel WHERE source='ghcnd')
        ORDER BY station_id, date) TO '{out}/ghcnd.parquet' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)""")
    n = con.execute(f"SELECT count(*), count(DISTINCT station_id), min(date), max(date) FROM '{out}/ghcnd.parquet'").fetchall()[0]
    log("ghcnd daily", n)
    # ECCC: GHCN history of the same station plus this season from the ECCC API (API wins where both exist)
    e = pd.read_parquet(RAW / "eccc" / "daily.parquet")
    for c, f in (("depth_cm", "depth_flag"), ("snowfall_cm", "snowfall_flag"), ("precip_mm", "precip_flag")):
        e.loc[e[f].isin(["M", "A", "F", "C"]), c] = None  # missing, accumulated over days, or uncertain amount
    e.loc[e["snowfall_flag"] == "T", "snowfall_cm"] = 0.0
    e.loc[e["precip_flag"] == "T", "precip_mm"] = 0.0
    e["id"] = "CAN0" + e["climate_id"].astype(str)
    con.register("e", e[["id", "date", "depth_cm", "snowfall_cm", "precip_mm", "tmax_c", "tmin_c"]])
    con.execute(f"""COPY (
        WITH u AS (
          SELECT id, date, depth_cm, snowfall_cm, precip_mm, tmax_c, tmin_c, 1 pri FROM e
          UNION ALL SELECT id, date, depth_cm, snowfall_cm, precip_mm, tmax_c, tmin_c, 2 FROM g WHERE id IN (SELECT id FROM sel WHERE source='eccc')),
        m AS (SELECT id, date::DATE date,
                coalesce(first(depth_cm ORDER BY pri) FILTER (WHERE depth_cm IS NOT NULL), NULL)::FLOAT depth_cm,
                first(snowfall_cm ORDER BY pri) FILTER (WHERE snowfall_cm IS NOT NULL)::FLOAT snowfall_cm,
                first(precip_mm ORDER BY pri) FILTER (WHERE precip_mm IS NOT NULL)::FLOAT precip_mm,
                first(tmax_c ORDER BY pri) FILTER (WHERE tmax_c IS NOT NULL)::FLOAT tmax_c,
                first(tmin_c ORDER BY pri) FILTER (WHERE tmin_c IS NOT NULL)::FLOAT tmin_c
              FROM u GROUP BY ALL)
        SELECT 'eccc:' || substr(id, 5) station_id, {cols} FROM m ORDER BY station_id, date
      ) TO '{out}/eccc.parquet' (FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 500000)""")
    n = con.execute(f"SELECT count(*), count(DISTINCT station_id), min(date), max(date) FROM '{out}/eccc.parquet'").fetchall()[0]
    log("eccc daily", n)
    for f in parts.glob("*.parquet"):  # the per-year pivot is only a staging step
        f.unlink()


if __name__ == "__main__":
    {"select": select, "daily": daily}[sys.argv[1]]()
