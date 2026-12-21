"""Cache the US part of Overture Maps Places, one release, as a slim Parquet file.

    python -I pipeline/places/fetch_overture.py
writes data-local/raw/overture/places_us_<release>.parquet

Reads Overture's public S3 bucket anonymously with DuckDB's httpfs. The bbox filter on the `bbox` struct is pushed
down to Parquet row-group statistics, so only row groups near the US are fetched, never the whole release. DuckDB
runs on one thread, so one request at a time goes to the bucket. The boxes cover the lower 48, Alaska (both sides of
the antimeridian, for the western Aleutians) and Hawaii. They also catch parts of Canada and Mexico; the county join
in build_amenities.py drops those.
"""
import pathlib, sys
import duckdb

RELEASE = "2026-12-16.0"
PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw/overture"
OUT = RAW / f"places_us_{RELEASE}.parquet"
SRC = f"s3://overturemaps-us-west-2/release/{RELEASE}/theme=places/type=place/*"

# xmin, ymin, xmax, ymax in degrees (lon, lat)
BOXES = {
    "lower48": (-125.0, 24.3, -66.85, 49.5),
    "alaska_w": (-180.0, 51.0, -129.9, 71.6),
    "alaska_e": (172.0, 51.0, 180.0, 53.1),  # Aleutians west of the antimeridian
    "hawaii": (-160.6, 18.8, -154.7, 22.4),
}

COLUMNS = """id,
         names."primary" AS name,
         basic_category,
         taxonomy."primary" AS taxonomy_primary,
         taxonomy.hierarchy AS taxonomy_hierarchy,
         taxonomy.alternates AS taxonomy_alternates,
         confidence,
         operating_status,
         addresses[1].country AS address_country,
         list_distinct(list_transform(sources, lambda s: s.dataset)) AS source_datasets,
         ST_X(geometry) AS lon,
         ST_Y(geometry) AS lat"""

# One SELECT per box, each with plain range filters on bbox so DuckDB prunes row groups by their statistics.
QUERY = "COPY (\n" + "\nUNION ALL\n".join(
    f"  SELECT {COLUMNS}\n  FROM read_parquet('{SRC}')\n"
    f"  WHERE bbox.xmin >= {a} AND bbox.xmax <= {c} AND bbox.ymin >= {b} AND bbox.ymax <= {d}"
    for a, b, c, d in BOXES.values()
) + f"\n) TO '{OUT}' (FORMAT parquet, COMPRESSION zstd)"

if __name__ == "__main__":
    RAW.mkdir(parents=True, exist_ok=True)
    if OUT.exists():
        print(f"cached: {OUT}")
    else:
        con = duckdb.connect(config={"custom_user_agent": "community-apps-where-to-live"})
        con.execute("INSTALL spatial; INSTALL httpfs; LOAD spatial; LOAD httpfs;")
        con.execute("SET s3_region='us-west-2'; SET http_retries=5; SET threads=1;")
        print(QUERY)
        tmp = OUT.with_suffix(".partial.parquet")
        con.execute(QUERY.replace(str(OUT), str(tmp)))
        tmp.rename(OUT)
    n = duckdb.connect().execute(f"SELECT count(*) FROM '{OUT}'").fetchone()[0]
    print(f"rows in US boxes: {n:,}")
    if n < 5_000_000:
        sys.exit("fewer US places than expected; check the release and the boxes")
