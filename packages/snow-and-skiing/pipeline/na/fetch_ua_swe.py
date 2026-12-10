"""University of Arizona daily 4 km SWE and snow depth, sampled at US ski areas (CONUS only).

Points: each operating US ski area's base point and mid point from tables/ski_areas.parquet (the label point
when the area has no base point); the mid point is dropped when it falls in the same 4 km cell as the base.
Water-year files WY1982-WY2025 (about 70 MB each) are downloaded one or two at a time to work/na/ua, read,
and deleted; WY2026 and the current water year come from the daily files ("provisional" and "early").
Writes tables/ua_swe_area_daily.parquet: area_id, point, date, season, dos, swe_mm, depth_cm, plus
tables/ua_swe_area_points.parquet (the cell used for each point).
"""
from __future__ import annotations

import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

import h5py
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import NAWORK, TABLES, TODAY, _session, get, log  # noqa: E402
from shared.seasons import dos_of, season_of  # noqa: E402

BASE = "https://climate.arizona.edu/data/UA_SWE/"
WORKDIR = NAWORK / "ua"
PARTS = WORKDIR / "parts"
PARTS.mkdir(parents=True, exist_ok=True)


def grid():
    """lat/lon of the 4 km grid, from any one daily file."""
    p = WORKDIR / "grid.npz"
    if p.exists():
        z = np.load(p)
        return z["lat"], z["lon"]
    wy = TODAY.year + (1 if TODAY.month >= 10 else 0)
    listing = get(f"{BASE}DailyData_4km/WY{wy}/").text
    name = re.findall(r'href="(UA_SWE_Depth_4km_v1_\d{8}_\w+\.nc)"', listing)[0]
    f = WORKDIR / "grid.nc"
    f.write_bytes(get(f"{BASE}DailyData_4km/WY{wy}/{name}").content)
    with h5py.File(f, "r") as h:
        lat, lon = h["lat"][:], h["lon"][:]
    f.unlink()
    np.savez(p, lat=lat, lon=lon)
    return lat, lon


def points():
    a = pd.read_parquet(TABLES / "ski_areas.parquet")
    a = a[(a["country"] == "US") & ~a["is_lost"].fillna(False)]
    lat, lon = grid()
    rows = []
    for r in a.itertuples():
        cand = []
        if pd.notna(getattr(r, "base_lat", None)):
            cand.append(("base", r.base_lat, r.base_lon))
        else:
            cand.append(("label", r.lat, r.lon))
        if pd.notna(getattr(r, "mid_lat", None)):
            cand.append(("mid", r.mid_lat, r.mid_lon))
        seen = set()
        for name, la, lo in cand:
            if not (lat.min() - 0.03 <= la <= lat.max() + 0.03 and lon.min() - 0.03 <= lo <= lon.max() + 0.03):
                continue
            i = int(np.abs(lat - la).argmin())
            j = int(np.abs(lon - lo).argmin())
            if (i, j) in seen:
                continue
            seen.add((i, j))
            rows.append({"area_id": r.area_id, "point": name, "lat": la, "lon": lo, "i": i, "j": j,
                         "cell_lat": float(lat[i]), "cell_lon": float(lon[j])})
    p = pd.DataFrame(rows)
    p.to_parquet(TABLES / "ua_swe_area_points.parquet", index=False)
    log("UA points", len(p), "areas", p["area_id"].nunique())
    return p


def sample(h, var, I, J):
    d = h[var]
    n = d.shape[0]
    step = d.chunks[0] if d.chunks else 92
    out = np.empty((n, len(I)), dtype=np.int16)
    for t0 in range(0, n, step):
        blk = d[t0 : t0 + step]
        out[t0 : t0 + step] = blk[:, I, J]
    return out


def to_frame(pts, dates, swe, dep):
    nT, nP = swe.shape
    df = pd.DataFrame({
        "area_id": np.tile(pts["area_id"].to_numpy(), nT),
        "point": np.tile(pts["point"].to_numpy(), nT),
        "date": np.repeat(np.asarray(dates, dtype="datetime64[D]"), nP),
        "swe_mm": swe.reshape(-1).astype("float32"),
        "depth_cm": dep.reshape(-1).astype("float32") / 10,
    })
    df.loc[df["swe_mm"] < 0, "swe_mm"] = np.nan
    df.loc[df["depth_cm"] < 0, "depth_cm"] = np.nan
    return df


def water_year(wy, pts):
    part = PARTS / f"WY{wy}.parquet"
    if part.exists():
        return wy, "cached"
    f = WORKDIR / f"WY{wy}.nc"
    tmp = WORKDIR / f"WY{wy}.nc.part"
    with _session.get(f"{BASE}WYData_4km/UA_SWE_Depth_WY{wy}.nc", stream=True, timeout=600) as r:
        r.raise_for_status()
        with open(tmp, "wb") as o:
            for chunk in r.iter_content(1 << 20):
                o.write(chunk)
    os.replace(tmp, f)
    try:
        with h5py.File(f, "r") as h:
            t = h["time"][:]
            dates = pd.Timestamp("1900-01-01") + pd.to_timedelta(t, unit="D")
            I, J = pts["i"].to_numpy(), pts["j"].to_numpy()
            swe = sample(h, "SWE", I, J)
            dep = sample(h, "DEPTH", I, J)
        to_frame(pts, dates, swe, dep).to_parquet(part, index=False)
    finally:
        f.unlink(missing_ok=True)
    return wy, len(dates)


def daily_files(wy, pts):
    part = PARTS / f"WY{wy}_daily.parquet"
    listing = get(f"{BASE}DailyData_4km/WY{wy}/").text
    names = sorted(set(re.findall(r'href="(UA_SWE_Depth_4km_v1_(\d{8})_(\w+)\.nc)"', listing)))
    byday = {}
    for name, day, label in names:  # prefer stable > provisional > early for the same day
        rank = {"stable": 0, "provisional": 1, "early": 2}.get(label, 3)
        if day not in byday or rank < byday[day][1]:
            byday[day] = (name, rank, label)
    I, J = pts["i"].to_numpy(), pts["j"].to_numpy()

    def one(day):
        name, _, label = byday[day]
        b = get(f"{BASE}DailyData_4km/WY{wy}/{name}").content
        with h5py.File(__import__("io").BytesIO(b), "r") as h:
            s = h["SWE"][:]
            d = h["DEPTH"][:]
            s = s[0] if s.ndim == 3 else s
            d = d[0] if d.ndim == 3 else d
            return day, label, s[I, J], d[I, J]

    frames = []
    with ThreadPoolExecutor(4) as ex:
        for day, label, s, d in ex.map(one, sorted(byday)):
            fr = to_frame(pts, [pd.Timestamp(day)], s[None, :], d[None, :])
            fr["ua_label"] = label
            frames.append(fr)
    df = pd.concat(frames, ignore_index=True)
    df.to_parquet(part, index=False)
    return wy, len(byday)


def main():
    pts = points()
    cur_wy = TODAY.year + (1 if TODAY.month >= 10 else 0)
    listing = get(f"{BASE}WYData_4km/").text
    wys = sorted(int(y) for y in re.findall(r'UA_SWE_Depth_WY(\d{4})\.nc"', listing))
    with ThreadPoolExecutor(2) as ex:
        for wy, n in ex.map(lambda y: water_year(y, pts), wys):
            log("WY", wy, n)
    for wy in range(max(wys) + 1, cur_wy + 1):
        log("daily WY", *daily_files(wy, pts))
    import duckdb

    con = duckdb.connect()
    con.execute("SET threads=3; SET memory_limit='3GB'")
    from shared.seasons import register_sql_macros

    register_sql_macros(con)
    con.execute(f"""COPY (
        SELECT area_id, point, date::DATE date, season_of(date::DATE,'N')::SMALLINT season, dos_of(date::DATE,'N')::SMALLINT dos,
               swe_mm, depth_cm, coalesce(ua_label, 'stable') ua_label
        FROM read_parquet('{PARTS}/*.parquet', union_by_name=true)
        ORDER BY area_id, point, date) TO '{TABLES}/ua_swe_area_daily.parquet' (FORMAT parquet, COMPRESSION zstd)""")
    log("ua_swe_area_daily", con.execute(f"SELECT count(*), min(date), max(date) FROM '{TABLES}/ua_swe_area_daily.parquet'").fetchone())


if __name__ == "__main__":
    main()
