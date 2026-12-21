"""Shared helpers for the risk-area build scripts: paths, a cached polite fetch, the master county list and the
coverage check every script ends with."""
import pathlib, sys, time, urllib.request

import duckdb
import numpy as np

PKG = pathlib.Path(__file__).resolve().parents[2]
RAW = PKG / "data-local/raw"
TABLES = PKG / "data-local/tables"
MASTER = TABLES / "counties.parquet"
UA = "community-apps-where-to-live"
EARTH_RADIUS_MI = 3958.7613  # mean Earth radius, 6,371.0088 km


def fetch(url: str, dest: pathlib.Path, timeout: int = 300) -> pathlib.Path:
    """Download url to dest once; a rerun reads the cached file."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    data = urllib.request.urlopen(req, timeout=timeout).read()
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    tmp.rename(dest)
    time.sleep(0.5)
    return dest


def master(con: duckdb.DuckDBPyConnection | None = None):
    con = con or duckdb.connect()
    return con.execute(f"SELECT fips, state_abbr, county_name, lat, lon FROM '{MASTER}' ORDER BY fips").df()


def centers(con: duckdb.DuckDBPyConnection | None = None):
    """Master counties with lat/lon replaced by the population-weighted center from county_centers.parquet
    (build_county_centers.py), the point distances are measured from."""
    con = con or duckdb.connect()
    path = TABLES / "county_centers.parquet"
    if not path.exists():
        sys.exit("county_centers.parquet is missing: run pipeline/risk/build_county_centers.py first")
    df = con.execute(f"""SELECT m.fips, m.state_abbr, m.county_name, c.pop_lat AS lat, c.pop_lon AS lon
                         FROM '{MASTER}' m JOIN '{path}' c USING (fips) ORDER BY m.fips""").df()
    n = con.execute(f"SELECT count(*) FROM '{MASTER}'").fetchone()[0]
    if len(df) != n or df["lat"].isna().any():
        sys.exit("county_centers.parquet does not cover every master county")
    return df


def unit_vectors(lat_deg, lon_deg) -> np.ndarray:
    lat = np.radians(np.asarray(lat_deg, dtype=float))
    lon = np.radians(np.asarray(lon_deg, dtype=float))
    return np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def great_circle_mi(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Great-circle miles between every row of a (n x 3 unit vectors) and every row of b (m x 3): an n x m matrix."""
    dots = np.clip(a @ b.T, -1.0, 1.0)
    return np.arccos(dots) * EARTH_RADIUS_MI


def coverage(path: pathlib.Path, columns: dict[str, int], con: duckdb.DuckDBPyConnection | None = None) -> None:
    """Print how many master counties have a value in each column, and exit non-zero when a column is below its
    floor or the table holds a fips that is not in the master list."""
    con = con or duckdb.connect()
    n_master = con.execute(f"SELECT count(*) FROM '{MASTER}'").fetchone()[0]
    stray = con.execute(
        f"SELECT count(DISTINCT fips) FROM '{path}' WHERE fips NOT IN (SELECT fips FROM '{MASTER}')").fetchone()[0]
    print(f"\ncoverage of {path.name} against {n_master} master counties")
    failed = []
    for col, floor in columns.items():
        n = con.execute(
            f"SELECT count(DISTINCT m.fips) FROM '{MASTER}' m JOIN '{path}' t USING (fips) WHERE t.{col} IS NOT NULL"
        ).fetchone()[0]
        flag = "" if n >= floor else f"   BELOW FLOOR {floor}"
        print(f"  {col:<40} {n:>5}{flag}")
        if n < floor:
            failed.append(col)
    if stray:
        print(f"  {stray} fips not in the master list")
    if failed or stray:
        sys.exit(f"coverage check failed: {failed or ''} {'stray fips' if stray else ''}")
