"""Stage 2c: DEM elevations from Tilezen Terrarium tiles on AWS (z12, about 25 to 35 m pixels at ski latitudes).

Used for: every lost area, every area with no mapped elevation (points from Skimap.org), and a check sample of
300 operating areas that do have mapped elevations (to measure how far the DEM method sits from OpenSkiMap's).
For each area: the DEM height at the label point, and the lowest and highest pixel within RADIUS_M of it.

Tiles are cached under data-local/raw/dem/terrarium/12/<x>/<y>.png and never fetched twice.
Polite: at most 4 requests in flight, retries with backoff.
Writes data-local/work/ski/dem.parquet.
"""
import io
import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir; our own modules only
from common import RAW, WORK  # noqa: E402

Z = 12
N = 2 ** Z
RADIUS_M = 500.0
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
CACHE = RAW / "dem" / "terrarium" / str(Z)
UA = "snowline-community-app/0.1 (local research build)"
session = requests.Session()
session.headers["User-Agent"] = UA


def world_px(lon, lat):
    lr = math.radians(lat)
    x = (lon + 180) / 360 * N * 256
    y = (1 - math.log(math.tan(lr) + 1 / math.cos(lr)) / math.pi) / 2 * N * 256
    return x, y


def lonlat(px, py):
    lon = px / (N * 256) * 360 - 180
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * py / (N * 256)))))
    return lon, lat


def fetch(tile):
    x, y = tile
    path = CACHE / str(x) / f"{y}.png"
    if path.exists() and path.stat().st_size > 0:
        return tile, True
    path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(6):
        try:
            r = session.get(URL.format(z=Z, x=x, y=y), timeout=60)
            if r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n":
                tmp = path.with_suffix(".part")
                tmp.write_bytes(r.content)
                tmp.replace(path)
                return tile, True
            if r.status_code in (403, 404):
                return tile, False
        except requests.RequestException:
            pass
        time.sleep(2 ** attempt)
    return tile, False


_decoded = {}


def tile_array(tile):
    if tile not in _decoded:
        path = CACHE / str(tile[0]) / f"{tile[1]}.png"
        if not path.exists():
            _decoded[tile] = None
        else:
            with Image.open(io.BytesIO(path.read_bytes())) as im:
                a = np.asarray(im.convert("RGB"), dtype=np.float64)
            _decoded[tile] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
    return _decoded[tile]


def needed_tiles(lon, lat):
    px, py = world_px(lon, lat)
    mpp = 40075016.7 * math.cos(math.radians(lat)) / (N * 256)
    r = RADIUS_M / mpp
    xs = range(int((px - r) // 256), int((px + r) // 256) + 1)
    ys = range(int((py - r) // 256), int((py + r) // 256) + 1)
    return [(x % N, y) for x in xs for y in ys], px, py, r


def sample(lon, lat):
    tiles, px, py, r = needed_tiles(lon, lat)
    best = {"point": None, "min": None, "max": None}
    pts = []
    for (tx, ty) in tiles:
        a = tile_array((tx, ty))
        if a is None:
            continue
        gy, gx = np.mgrid[0:256, 0:256]
        wx = tx * 256 + gx + 0.5
        wy = ty * 256 + gy + 0.5
        d = np.hypot(wx - px, wy - py)
        m = d <= r
        if m.any():
            pts.append((a[m], wx[m], wy[m]))
        if int(px // 256) % N == tx and int(py // 256) == ty:
            best["point"] = float(a[int(py) - ty * 256, int(px) - tx * 256])
    if not pts:
        return None
    vals = np.concatenate([p[0] for p in pts])
    wxs = np.concatenate([p[1] for p in pts])
    wys = np.concatenate([p[2] for p in pts])
    i, j = int(vals.argmin()), int(vals.argmax())
    lo_lon, lo_lat = lonlat(wxs[i], wys[i])
    hi_lon, hi_lat = lonlat(wxs[j], wys[j])
    return {
        "dem_point_m": round(best["point"], 1) if best["point"] is not None else None,
        "dem_min_m": round(float(vals[i]), 1), "dem_min_lon": lo_lon, "dem_min_lat": lo_lat,
        "dem_max_m": round(float(vals[j]), 1), "dem_max_lon": hi_lon, "dem_max_lat": hi_lat,
        "dem_pixels": int(vals.size),
    }


def main():
    a = pd.read_parquet(WORK / "areas_base.parquet")
    a = a[a.lat.notna()]
    need = a[a.is_lost | a.base_m.isna()]
    check = a[~a.is_lost & a.base_m.notna()].sample(n=300, random_state=7)
    todo = pd.concat([need.assign(dem_reason="fill"), check.assign(dem_reason="check")])
    todo.loc[todo.is_lost & todo.base_m.notna(), "dem_reason"] = "lost with osm elevation"
    tiles = sorted({t for lon, lat in zip(todo.lon, todo.lat) for t in needed_tiles(lon, lat)[0]})
    print(f"areas {len(todo):,}, tiles {len(tiles):,}")
    failed = 0
    with ThreadPoolExecutor(max_workers=4) as ex:
        for k, (_, ok) in enumerate(ex.map(fetch, tiles), 1):
            failed += not ok
            if k % 500 == 0:
                print(f"  {k:,} tiles")
    print(f"tiles failed: {failed}")
    rows = []
    for r in todo.itertuples():
        s = sample(r.lon, r.lat)
        if s:
            rows.append({"area_id": r.area_id, "dem_reason": r.dem_reason, **s})
    out = pd.DataFrame(rows)
    out.to_parquet(WORK / "dem.parquet", index=False)
    print(f"dem.parquet {len(out):,} rows")


if __name__ == "__main__":
    main()
