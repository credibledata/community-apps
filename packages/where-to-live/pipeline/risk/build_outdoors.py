"""Distance from each county's population-weighted center (county_centers.parquet) to the nearest national park and to the nearest National Park Service
unit of any kind, measured to the nearest point of the unit's boundary, in great-circle miles.

    python -I pipeline/risk/build_outdoors.py
writes data-local/tables/outdoors.parquet

Source: NPS Land Resources Division boundary service, layer 2 (nps_boundary), fetched as GeoJSON in WGS84 with the
server simplifying lines to 0.0005 degrees (about 50 m).
Method: every boundary is cut into pieces no longer than 0.005 degrees (about 0.5 km), and the distance to a unit is
the great-circle distance to its closest boundary vertex, so it can read up to about 0.2 mi long. A county point that
lies inside a unit's boundary is 0 miles from it.
"""
import json, pathlib, sys, urllib.parse

import duckdb
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import shape

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, TABLES, coverage, fetch, centers, great_circle_mi, unit_vectors  # noqa: E402

LAYER = ("https://services1.arcgis.com/fBc8EJBxQRMcHlei/arcgis/rest/services/"
         "NPS_Land_Resources_Division_Boundary_and_Tract_Data_Service/FeatureServer/2")
RAWDIR = RAW / "nps"
OUT = TABLES / "outdoors.parquet"
SEGMENT_DEG = 0.005
NEAR_MI = 100
# Not NPS units: affiliated areas are run by others with NPS help.
NOT_UNITS = {"Affiliated Areas"}


def pull() -> list[dict]:
    meta = json.loads(fetch(f"{LAYER}?f=json", RAWDIR / "layer.json").read_text())
    ids_q = urllib.parse.urlencode({"where": "1=1", "returnIdsOnly": "true", "f": "json"})
    ids = sorted(json.loads(fetch(f"{LAYER}/query?{ids_q}", RAWDIR / "object_ids.json").read_text())["objectIds"])
    feats = []
    for i in range(0, len(ids), 25):
        chunk = ids[i:i + 25]
        q = urllib.parse.urlencode({
            "objectIds": ",".join(map(str, chunk)), "outFields": "UNIT_CODE,UNIT_NAME,UNIT_TYPE,STATE",
            "returnGeometry": "true", "outSR": 4326, "maxAllowableOffset": 0.0005, "geometryPrecision": 5,
            "f": "geojson"})
        d = json.loads(fetch(f"{LAYER}/query?{q}", RAWDIR / f"boundary_{chunk[0]}_{chunk[-1]}.geojson").read_text())
        if "features" not in d:
            sys.exit(f"bad response for objects {chunk[0]}-{chunk[-1]}: {str(d)[:300]}")
        feats += d["features"]
    edit = meta.get("editingInfo", {}).get("dataLastEditDate")
    print(f"NPS boundary features: {len(feats)}; layer data last edited (ms since epoch): {edit}")
    return feats


def densified_vertices(g) -> np.ndarray:
    """All boundary vertices of g (lon, lat), with extra points so no gap is longer than SEGMENT_DEG."""
    out = []
    for ring in shapely.get_rings(shapely.get_parts(g)):
        c = shapely.get_coordinates(ring)
        if len(c) < 2:
            out.append(c)
            continue
        a, b = c[:-1], c[1:]
        n = np.maximum(1, np.ceil(np.hypot(*(b - a).T) / SEGMENT_DEG).astype(int))
        steps = np.concatenate([np.arange(k) / k for k in n])
        start = np.repeat(a, n, axis=0)
        out.append(start + np.repeat(b - a, n, axis=0) * steps[:, None])
        out.append(c[-1:])
    return np.vstack(out)


feats = pull()
units = pd.DataFrame([f["properties"] for f in feats])
geoms = [shape(f["geometry"]) if f["geometry"] else None for f in feats]
units["geom"] = geoms
if units["geom"].isna().any():
    sys.exit(f"features without geometry: {units[units['geom'].isna()]['UNIT_NAME'].tolist()}")
units = units[~units["UNIT_TYPE"].isin(NOT_UNITS)].reset_index(drop=True)
# "National Park" designation: UNIT_TYPE National Parks, plus New River Gorge National Park and Preserve, whose one
# boundary is typed National Preserves.
units["is_national_park"] = (units["UNIT_TYPE"] == "National Parks") | \
    units["UNIT_NAME"].str.contains("National Park and Preserve", regex=False)
# Park-and-preserve pairs (Denali, Katmai...) are two features under one UNIT_CODE; the park half has the park's name.
print(f"units kept: {units['UNIT_CODE'].nunique()} codes in {len(units)} features; "
      f"national park features: {units['is_national_park'].sum()} "
      f"({units.loc[units['is_national_park'], 'UNIT_CODE'].nunique()} parks)")

m = centers()
cv = unit_vectors(m["lat"], m["lon"])
pts = shapely.points(m["lon"].to_numpy(), m["lat"].to_numpy())

dist = np.full((len(m), len(units)), np.inf)
for j, g in enumerate(units["geom"]):
    coords = densified_vertices(g)
    best = np.full(len(m), np.inf)
    for k in range(0, len(coords), 20000):
        c = coords[k:k + 20000]
        best = np.minimum(best, great_circle_mi(cv, unit_vectors(c[:, 1], c[:, 0])).min(axis=1))
    inside = shapely.contains(g, pts)
    best[inside] = 0.0
    dist[:, j] = best

codes = units["UNIT_CODE"].to_numpy()
names = units["UNIT_NAME"].to_numpy()
park = units["is_national_park"].to_numpy()

i_park = np.argmin(np.where(park, dist, np.inf), axis=1)
i_unit = np.argmin(dist, axis=1)
# Count distinct unit codes within 100 miles (a park and its preserve count once).
near = pd.DataFrame(dist <= NEAR_MI, columns=codes).T.groupby(level=0).any().T

out = pd.DataFrame({
    "fips": m["fips"],
    "nearest_national_park": names[i_park],
    "dist_national_park_mi": dist[np.arange(len(m)), i_park].round(1),
    "nearest_nps_unit": names[i_unit],
    "nearest_nps_unit_type": units["UNIT_TYPE"].to_numpy()[i_unit],
    "dist_nps_unit_mi": dist[np.arange(len(m)), i_unit].round(1),
    "nps_units_within_100mi": near.sum(axis=1).to_numpy().astype(int),
})

con = duckdb.connect()
con.register("out_df", out)
con.execute(f"COPY (SELECT * FROM out_df ORDER BY fips) TO '{OUT}' (FORMAT parquet)")

print(con.execute(f"""
SELECT o.fips, m.county_name, m.state_abbr, nearest_national_park, dist_national_park_mi AS park_mi,
       nearest_nps_unit, dist_nps_unit_mi AS unit_mi, nps_units_within_100mi AS n100
FROM '{OUT}' o JOIN '{TABLES / "counties.parquet"}' m USING (fips)
WHERE o.fips IN ('56039','56029','06037','12086','36061','51059','08031','02020','15001','53033','17031','09110','47155',
                 '38053')
ORDER BY 1""").df().to_string(index=False))
print(con.execute(f"""SELECT max(dist_national_park_mi), median(dist_national_park_mi), max(dist_nps_unit_mi),
       median(dist_nps_unit_mi), max(nps_units_within_100mi), count(*) FILTER (WHERE nps_units_within_100mi = 0)
FROM '{OUT}'""").fetchall())

coverage(OUT, {"nearest_national_park": 3144, "dist_national_park_mi": 3144, "nearest_nps_unit": 3144,
               "dist_nps_unit_mi": 3144, "nps_units_within_100mi": 3144}, con)
