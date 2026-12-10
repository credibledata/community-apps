"""Stage 2a: read the 3D run and lift geometry (gzipped GeoJSON, streamed one feature per line).

Writes to data-local/work/ski/:
  run_geom.parquet     one row per downhill or park run: top and bottom vertex, horizontal length,
                       run length by the 8 directions the slope faces (aspect), elevation profile (every ~25 m)
  run_points.parquet   chunk end points along each run (about every 100 m), for picking a mid point
  lift_geom.parquet    one row per lift: bottom and top station with elevations
"""
import gzip
import json
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir; our own modules only
from common import OSM, WORK  # noqa: E402

DIRS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
R = 6371008.8
CHUNK_M = 100.0  # aspect is measured over ~100 m pieces of a run, so switchbacks across the slope wash out
FLAT_M = 2.0     # a piece that drops less than this has no aspect


def features(path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line.startswith('{"type":"Feature"'):
                yield json.loads(line.rstrip(","))


def dist(a, b):
    lat = math.radians((a[1] + b[1]) / 2)
    dx = math.radians(b[0] - a[0]) * math.cos(lat) * R
    dy = math.radians(b[1] - a[1]) * R
    return math.hypot(dx, dy), dx, dy


def lines_of(geom):
    t = geom["type"]
    if t == "LineString":
        return [geom["coordinates"]]
    if t == "MultiLineString":
        return geom["coordinates"]
    if t == "Polygon":
        return geom["coordinates"][:1]
    return []


def run_rows():
    rows, pts = [], []
    for f in features(OSM / "runs.geojson.gz"):
        p = f["properties"]
        uses = p.get("uses") or []
        if "downhill" not in uses and "snow_park" not in uses:
            continue
        lines = [ln for ln in lines_of(f["geometry"]) if len(ln) >= 2 and len(ln[0]) >= 3]
        if not lines:
            continue
        verts = [v for ln in lines for v in ln if v[2] is not None]
        if not verts:
            continue
        top = max(verts, key=lambda v: v[2])
        bot = min(verts, key=lambda v: v[2])
        aspect = dict.fromkeys(DIRS, 0.0)
        hlen = 0.0
        is_line = f["geometry"]["type"] != "Polygon"
        for ln in lines:
            start = ln[0]
            acc = 0.0
            for a, b in zip(ln, ln[1:]):
                d, _, _ = dist(a, b)
                hlen += d
                acc += d
                if acc >= CHUNK_M or b is ln[-1]:
                    if is_line and start[2] is not None and b[2] is not None:
                        dz = b[2] - start[2]
                        if abs(dz) >= FLAT_M:
                            _, dx, dy = dist(start, b)
                            if dz > 0:  # piece goes uphill: the slope faces the other way
                                dx, dy = -dx, -dy
                            bearing = (math.degrees(math.atan2(dx, dy)) + 360) % 360
                            aspect[DIRS[int((bearing + 22.5) // 45) % 8]] += acc
                        pts.append((p["id"], b[0], b[1], b[2]))
                    start, acc = b, 0.0
        prof = p.get("elevationProfile") or {}
        rows.append({
            "run_id": p["id"],
            "geom_type": f["geometry"]["type"],
            "status": p.get("status"),
            "top_lon": top[0], "top_lat": top[1], "top_m": top[2],
            "bottom_lon": bot[0], "bottom_lat": bot[1], "bottom_m": bot[2],
            "horizontal_m": round(hlen, 1) if is_line else None,
            **{f"aspect_{k.lower()}_m": round(v, 1) for k, v in aspect.items()},
            "profile_heights": prof.get("heights"),
            "profile_step_m": prof.get("resolution"),
            "snowmaking": p.get("snowmaking"),
        })
    return pd.DataFrame(rows), pd.DataFrame(pts, columns=["run_id", "lon", "lat", "elev_m"])


def lift_rows():
    rows = []
    for f in features(OSM / "lifts.geojson.gz"):
        p = f["properties"]
        lines = [ln for ln in lines_of(f["geometry"]) if len(ln) >= 2]
        if not lines:
            continue
        a, b = lines[0][0], lines[-1][-1]
        if len(a) < 3 or len(b) < 3 or a[2] is None or b[2] is None:
            continue
        lo, hi = (a, b) if a[2] <= b[2] else (b, a)
        rows.append({
            "lift_id": p["id"],
            "bottom_lon": lo[0], "bottom_lat": lo[1], "bottom_m": lo[2],
            "top_lon": hi[0], "top_lat": hi[1], "top_m": hi[2],
        })
    return pd.DataFrame(rows)


def main():
    runs, pts = run_rows()
    runs.to_parquet(WORK / "run_geom.parquet", index=False)
    pts.to_parquet(WORK / "run_points.parquet", index=False)
    print(f"run_geom {len(runs):,}  run_points {len(pts):,}")
    lifts = lift_rows()
    lifts.to_parquet(WORK / "lift_geom.parquet", index=False)
    print(f"lift_geom {len(lifts):,}")


if __name__ == "__main__":
    main()
