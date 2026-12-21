"""Population-weighted center of each master county, the point outdoors and travel distances are measured from.

    python -I pipeline/risk/build_county_centers.py
writes data-local/tables/county_centers.parquet

Inputs: the Census 2020 centers of population by block group (each block group's population and its own center),
and the Census 2024 cartographic county boundaries (1:500,000). Every block group center is tested against the 2024 county
polygons. A block group whose own 2020 county code is still a master county keeps that code; the polygon test decides
the rest, which are Connecticut's old-county block groups, so the planning regions come out right. (Alaska's 2019
split predates the 2020 codes.) The polygon test alone put 51 block groups outside Connecticut, 60,776 people, in a
neighbouring county, because a mean center can sit outside its own block group and the 500k lines are generalized;
Esmeralda NV lost 28% of its people that way, which is why own codes win. A center that falls in no polygon goes to
the nearest county polygon. The county center is the block group centers' population-weighted mean, with the Census formula: latitude is
the weighted mean of latitudes, longitude the weighted mean of longitudes each weighted also by cos(latitude).
A master county with no populated block group inside it falls back to its Gazetteer internal point.
"""
import pathlib, sys, zipfile

import duckdb
import geopandas as gpd
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, TABLES, coverage, fetch, great_circle_mi, master, unit_vectors  # noqa: E402

RAWDIR = RAW / "cenpop"
OUT = TABLES / "county_centers.parquet"
BG = "https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/CenPop2020_Mean_BG.txt"
CO = "https://www2.census.gov/geo/docs/reference/cenpop2020/county/CenPop2020_Mean_CO.txt"
CB = "https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip"
# Counties whose 2020 code differs from the 2024 master: the old CT counties and the planning regions.
CHANGED_PREFIX = "09"

bg = pd.read_csv(fetch(BG, RAWDIR / "CenPop2020_Mean_BG.txt"), dtype={"STATEFP": str, "COUNTYFP": str},
                 encoding="utf-8-sig")
co = pd.read_csv(fetch(CO, RAWDIR / "CenPop2020_Mean_CO.txt"), dtype=str, encoding="latin-1")
co.columns = [c.replace("\u00ef\u00bb\u00bf", "") for c in co.columns]  # UTF-8 byte order mark read as latin-1
co[["POPULATION", "LATITUDE", "LONGITUDE"]] = co[["POPULATION", "LATITUDE", "LONGITUDE"]].astype(float)
shp_zip = fetch(CB, RAWDIR / "cb_2024_us_county_500k.zip")
cty = gpd.read_file(f"zip://{shp_zip}")[["GEOID", "geometry"]].to_crs(4326)

m = master()
master_fips = set(m["fips"])
cty = cty[cty["GEOID"].isin(master_fips)].reset_index(drop=True)
print(f"block groups: {len(bg)}; with people: {(bg['POPULATION'] > 0).sum()}; "
      f"2024 boundary polygons matching the master: {len(cty)} of {len(m)}")

bg = bg[bg["POPULATION"] > 0].copy()
bg = bg[~bg["STATEFP"].isin({"72"})]  # Puerto Rico is not in the master
pts = gpd.GeoDataFrame(bg, geometry=gpd.points_from_xy(bg["LONGITUDE"], bg["LATITUDE"]), crs=4326)
hit = gpd.sjoin(pts, cty, how="left", predicate="within")
hit = hit[~hit.index.duplicated(keep="first")]
miss = hit["GEOID"].isna()
print(f"block group centers inside a 2024 county polygon: {(~miss).sum()}; outside every polygon: {miss.sum()} "
      f"({bg.loc[miss[miss].index, 'POPULATION'].sum():,} people)")
if miss.any():
    eq = "ESRI:102003"  # USA Contiguous Albers; only used to pick the nearest polygon for a few coastal points
    near = gpd.sjoin_nearest(pts.loc[miss[miss].index].to_crs(eq), cty.to_crs(eq), how="left", distance_col="d_m")
    near = near[~near.index.duplicated(keep="first")]
    hit.loc[near.index, "GEOID"] = near["GEOID"]
    print(near.sort_values("d_m", ascending=False).head(5)[["STATEFP", "COUNTYFP", "TRACTCE", "POPULATION",
          "LATITUDE", "LONGITUDE", "GEOID", "d_m"]].to_string(index=False))
    print(f"  assigned to the nearest polygon; farthest {near['d_m'].max() / 1609.344:.2f} mi, "
          f"median {near['d_m'].median() / 1609.344:.2f} mi")
    old = (near["STATEFP"] + near["COUNTYFP"]) != near["GEOID"]
    print(f"  of those, nearest polygon differs from the block group's own 2020 county code: "
          f"{(old & ~(near['STATEFP'] == CHANGED_PREFIX)).sum()} (outside Connecticut)")

# Block groups whose polygon county differs from their 2020 code, outside Connecticut: worth a look.
code = hit["STATEFP"] + hit["COUNTYFP"]
moved = hit[(code != hit["GEOID"]) & (hit["STATEFP"] != CHANGED_PREFIX)]
print(f"block groups placed in a county other than their own 2020 code (outside CT): {len(moved)}, "
      f"{moved['POPULATION'].sum():,} people; codes involved: {sorted(set(code[moved.index]))[:20]}")

# A block group's mean center can sit outside its own county: the 500k boundaries are generalized, and the mean of a
# curved or split block group can fall outside it. Where the block group's own 2020 county code is still a master
# county, that code wins; the polygon test decides only for codes that no longer exist (Connecticut's old counties).
own_ok = code.isin(master_fips)
hit["GEOID"] = np.where(own_ok, code, hit["GEOID"])
print(f"block groups placed by their own 2020 code: {own_ok.sum()}; by the polygon test: {(~own_ok).sum()} "
      f"(states {sorted(set(hit.loc[~own_ok, 'STATEFP']))})")

w = hit["POPULATION"].astype(float)
lat = np.radians(hit["LATITUDE"].astype(float))
lon = hit["LONGITUDE"].astype(float)
g = pd.DataFrame({"fips": hit["GEOID"], "w": w, "wlat": w * np.degrees(lat), "wc": w * np.cos(lat),
                  "wclon": w * np.cos(lat) * lon})
agg = g.groupby("fips").sum()
centers = pd.DataFrame({"fips": agg.index, "pop_lat": agg["wlat"] / agg["w"], "pop_lon": agg["wclon"] / agg["wc"],
                        "population_2020": agg["w"].astype(int)}).reset_index(drop=True)

out = m[["fips", "lat", "lon"]].merge(centers, on="fips", how="left")
fallback = out["pop_lat"].isna()
out["method"] = np.where(fallback, "internal point (no populated block group inside the county)",
                         "population-weighted 2020 block group centers")
out.loc[fallback, "pop_lat"] = out.loc[fallback, "lat"]
out.loc[fallback, "pop_lon"] = out.loc[fallback, "lon"]
out["pop_lat"] = out["pop_lat"].round(6)
out["pop_lon"] = out["pop_lon"].round(6)
out = out[["fips", "pop_lat", "pop_lon", "method", "population_2020"]]
print(f"fallbacks to the internal point: {fallback.sum()} {out.loc[fallback, 'fips'].tolist()}")

con = duckdb.connect()
con.register("out_df", out)
con.execute(f"COPY (SELECT * FROM out_df ORDER BY fips) TO '{OUT}' (FORMAT parquet)")

# Check against the Census's own 2020 county centers, for counties whose code did not change.
co["fips"] = co["STATEFP"] + co["COUNTYFP"]
cmp = out.merge(co[["fips", "LATITUDE", "LONGITUDE", "POPULATION"]], on="fips")
cmp = cmp[~cmp["fips"].str.startswith(CHANGED_PREFIX)]
d = np.diag(great_circle_mi(unit_vectors(cmp["pop_lat"], cmp["pop_lon"]),
                            unit_vectors(cmp["LATITUDE"], cmp["LONGITUDE"])))
cmp["diff_mi"] = d
pop_diff = (cmp["population_2020"] - cmp["POPULATION"]).abs()
print(f"\nagainst CenPop2020_Mean_CO for {len(cmp)} counties with unchanged codes: median {np.median(d):.4f} mi, "
      f"95th pct {np.percentile(d, 95):.4f} mi, max {d.max():.3f} mi; counties with a different 2020 population: "
      f"{(pop_diff > 0).sum()}")
print(cmp.sort_values("diff_mi", ascending=False).head(8)[["fips", "diff_mi", "population_2020", "POPULATION"]]
      .to_string(index=False))
not_in_co = sorted(set(out["fips"]) - set(co["fips"]))
print(f"master counties not in the Census 2020 county centers file: {not_in_co}")

dist = np.diag(great_circle_mi(unit_vectors(out["pop_lat"], out["pop_lon"]), unit_vectors(m["lat"], m["lon"])))
print(f"distance from the internal point to the population center: median {np.median(dist):.1f} mi, "
      f"max {dist.max():.1f} mi ({m['fips'][np.argmax(dist)]})")
print(con.execute(f"""SELECT c.fips, m.county_name, m.state_abbr, round(m.lat,4) lat, round(m.lon,4) lon,
  c.pop_lat, c.pop_lon, c.population_2020 FROM '{OUT}' c JOIN '{TABLES / "counties.parquet"}' m USING (fips)
  WHERE c.fips IN ('56039','51059','47155','08031','02063','02066','09110','09190') ORDER BY 1""").df()
      .to_string(index=False))

coverage(OUT, {"pop_lat": 3144, "pop_lon": 3144, "method": 3144}, con)
if np.median(d) > 0.05:
    sys.exit("median difference from the Census county centers is not tiny")
