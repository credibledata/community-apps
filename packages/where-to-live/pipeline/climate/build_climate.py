"""Climate now, per county: 1991-2020 averages from NOAA nClimDiv county files, July dew point from PRISM 1991-2020
normals, and snowfall from NOAA 1991-2020 station normals.

    python -I pipeline/climate/build_climate.py
writes data-local/tables/climate_monthly.parquet and data-local/tables/climate.parquet

See pipeline/climate/TABLES.md for every choice made here.
"""
import csv, math, pathlib, sys, tarfile, urllib.request, zipfile

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio import features

PKG = pathlib.Path(__file__).resolve().parents[2]
TABLES = PKG / "data-local/tables"
RAW_NOAA = PKG / "data-local/raw/noaa"
RAW_PRISM = PKG / "data-local/raw/prism"
UA = {"User-Agent": "community-apps-where-to-live"}

CLIMDIV = "https://www.ncei.noaa.gov/monitoring-content/data/us/climdiv/monthly/current"
STAMP = "v1.0.0-20261207"  # nClimDiv version on the server on 2026-12-18; bump to refresh
NORMALS_ANN = ("https://www.ncei.noaa.gov/data/normals-annualseasonal/1991-2020/archive/"
               "us-climate-normals_1991-2020_v1.0.1_annualseasonal_multivariate_by-station_c20230404.tar.gz")
NORMALS_MLY = "https://www.ncei.noaa.gov/data/normals-monthly/1991-2020/access"
NORMALS_HLY = "https://www.ncei.noaa.gov/data/normals-hourly/1991-2020/access"
CT_XWALK = "https://www2.census.gov/geo/docs/reference/ct_change/ct_cou_to_cousub_crosswalk.txt"
CT_TOWNS = "https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2024_Gazetteer/2024_gaz_cousubs_09.txt"
PRISM_JULY = "https://data.prism.oregonstate.edu/normals/us/4km/tdmean/monthly/prism_tdmean_us_25m_202007_avg_30y.zip"
CB_COUNTIES = "https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip"

SNOW_NEAREST_KM = 50.0


def fetch(url, dest):
    """Download once, one request at a time, cached in data-local/raw."""
    dest = pathlib.Path(dest)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    tmp.rename(dest)
    return dest


def unzip_once(zpath, outdir):
    outdir = pathlib.Path(outdir)
    if not outdir.exists() or not any(outdir.iterdir()):
        outdir.mkdir(parents=True, exist_ok=True)
        zipfile.ZipFile(zpath).extractall(outdir)
    return outdir


master = pd.read_parquet(TABLES / "counties.parquet")
MASTER = set(master.fips)
MONTHS = list(range(1, 13))

# ---------------------------------------------------------------------------------------------------------------
# 1. nClimDiv county "normals" (period code 0010 = 1991-2020)
# ---------------------------------------------------------------------------------------------------------------

def read_climdiv(name):
    """Fixed width: cols 1-2 NOAA state code, 3-5 county FIPS, 6-7 element, 8-11 year or period code, then 12 x 7."""
    path = fetch(f"{CLIMDIV}/{name}-{STAMP}", RAW_NOAA / f"{name}-{STAMP}")
    rows = []
    for line in open(path):
        if len(line.rstrip()) < 95:
            continue
        rows.append([line[0:5], line[7:11]] + [float(line[11 + 7 * i:18 + 7 * i]) for i in range(12)])
    return pd.DataFrame(rows, columns=["noaa_key", "period"] + MONTHS)


ELEMENTS = {"tmaxcy": "avg_high_f", "tmincy": "avg_low_f", "tmpccy": "avg_temp_f", "pcpncy": "precip_in",
            "hddccy": "hdd", "cddccy": "cdd"}
norms = {}
for code, col in ELEMENTS.items():
    d = read_climdiv(f"climdiv-norm-{code}")
    d = d[d.period == "0010"].drop(columns="period").set_index("noaa_key")
    if (d[MONTHS] < -90).any().any():
        sys.exit(f"{code}: missing-value sentinel inside the 0010 rows")
    norms[col] = d

# Guard: 0010 must be the plain 1991-2020 mean of the monthly series (the normals readme says so; check it).
series = read_climdiv("climdiv-tmaxcy")
series["year"] = series.period.astype(int)
series = series[(series.year >= 1991) & (series.year <= 2020)]
series[MONTHS] = series[MONTHS].mask(series[MONTHS] < -90)
recomputed = series.groupby("noaa_key")[MONTHS].mean()
diff = (norms["avg_high_f"][MONTHS] - recomputed.loc[norms["avg_high_f"].index, MONTHS]).abs().to_numpy()
print(f"0010 vs 1991-2020 mean of monthly tmax: {len(recomputed)} counties, max abs diff {np.nanmax(diff):.3f} F")
if np.nanmax(diff) > 0.1:
    sys.exit("period code 0010 does not match 1991-2020")

# NOAA key -> Census fips. The crosswalk maps NCDC_FIPS_ID to POSTAL_FIPS_ID. It has no Alaska or Hawaii rows and
# misses three counties that do have data; for those the NOAA state code is translated with the state pairs the
# crosswalk itself shows, plus 49 -> 15 (Hawaii) and 50 -> 02 (Alaska) from the county readme's state table.
cw_path = fetch(f"{CLIMDIV}/county-to-climdivs.txt", RAW_NOAA / "county-to-climdivs.txt")
cw = pd.read_csv(cw_path, sep=r"\s+", skiprows=3, dtype=str, names=["postal", "ncdc", "div"])
cw = cw[cw.postal.str.fullmatch(r"\d{5}") & cw.ncdc.str.fullmatch(r"\d{5}")]
key_to_fips = dict(zip(cw.ncdc, cw.postal))
state_pairs = cw.assign(n=cw.ncdc.str[:2], p=cw.postal.str[:2])[["n", "p"]].drop_duplicates()
state_pairs = state_pairs[~((state_pairs.n == "18") & (state_pairs.p == "11"))]  # DC 18511 is a county-level exception
state_map = dict(zip(state_pairs.n, state_pairs.p)) | {"49": "15", "50": "02"}
if len(state_map) != 50:
    sys.exit(f"state code map has {len(state_map)} entries, expected 50")

all_keys = sorted(set().union(*[set(d.index) for d in norms.values()]))
fallback = [k for k in all_keys if k not in key_to_fips]
for k in fallback:
    key_to_fips[k] = state_map[k[:2]] + k[2:]
print(f"nClimDiv keys: {len(all_keys)}; via crosswalk {len(all_keys) - len(fallback)}, via state code {len(fallback)}"
      f" (non-AK/HI: {[k for k in fallback if k[:2] not in ('49', '50')]})")
print(f"crosswalk rows with no data: {sorted(set(cw.ncdc) - set(all_keys))}")

long = []
for col, d in norms.items():
    x = d[MONTHS].copy()
    x.index = [key_to_fips[k] for k in x.index]
    x = x.stack().rename(col)
    long.append(x)
monthly = pd.concat(long, axis=1)
monthly.index.names = ["fips", "month"]
monthly = monthly.reset_index()

# Connecticut: NOAA has the 8 old counties (09001-09015); the master has 9 planning regions (09110-09190). Each
# region gets the mean of the old counties it overlaps, weighted by land area of the overlap. Overlaps are exact:
# the 169 towns nest in both old counties and regions, so overlap land = sum of 2024 Gazetteer town ALAND, with the
# town -> old county -> region links from the Census CT change crosswalk.
xw = pd.read_csv(fetch(CT_XWALK, RAW_NOAA / "census_ct/ct_cou_to_cousub_crosswalk.txt"), sep="|", dtype=str,
                 encoding="utf-8-sig")
xw.columns = [c.split("\n")[0].strip() for c in xw.columns]
xw = xw.dropna(subset=["NEW_COUSUB_GEOID"])
towns = pd.read_csv(fetch(CT_TOWNS, RAW_NOAA / "census_ct/2024_gaz_cousubs_09.txt"), sep="\t", dtype={"GEOID": str})
towns.columns = [c.strip() for c in towns.columns]
xw = xw.merge(towns[["GEOID", "ALAND"]], left_on="NEW_COUSUB_GEOID", right_on="GEOID", how="left")
if xw.ALAND.isna().any():
    sys.exit("CT towns without Gazetteer land area")
ct_w = (xw.assign(old="09" + xw.OLD_COUNTYFP, new="09" + xw.NEW_COUNTYFP)
          .groupby(["new", "old"]).ALAND.sum().reset_index())
ct_w["w"] = ct_w.ALAND / ct_w.groupby("new").ALAND.transform("sum")
if sorted(ct_w.new.unique()) != sorted(f for f in MASTER if f.startswith("09")):
    sys.exit("CT crosswalk regions do not match the master")
vals = [c for c in ELEMENTS.values()]
ct = (monthly[monthly.fips.str.startswith("09")].rename(columns={"fips": "old"})
      .merge(ct_w[["new", "old", "w"]], on="old"))
ct[vals] = ct[vals].mul(ct.w, axis=0)
ct = ct.groupby(["new", "month"])[vals].sum().reset_index().rename(columns={"new": "fips"})
monthly = pd.concat([monthly[~monthly.fips.str.startswith("09")], ct], ignore_index=True)

stray = set(monthly.fips) - MASTER
if stray:
    sys.exit(f"nClimDiv fips not in master after translation: {sorted(stray)}")

grid = pd.MultiIndex.from_product([sorted(MASTER), MONTHS], names=["fips", "month"]).to_frame(index=False)
monthly = grid.merge(monthly, on=["fips", "month"], how="left")
monthly["month"] = monthly.month.astype("int8")
for c in ["avg_high_f", "avg_low_f", "avg_temp_f"]:
    monthly[c] = monthly[c].round(1)
monthly["precip_in"] = monthly.precip_in.round(2)
monthly[["fips", "month", "avg_high_f", "avg_low_f", "avg_temp_f", "precip_in"]].to_parquet(
    TABLES / "climate_monthly.parquet", index=False)

# County summary from the monthly rows.
w = monthly.pivot(index="fips", columns="month")
clim = pd.DataFrame(index=pd.Index(sorted(MASTER), name="fips"))
clim["july_high_f"] = w[("avg_high_f", 7)]
clim["jan_low_f"] = w[("avg_low_f", 1)]
clim["annual_avg_temp_f"] = w["avg_temp_f"].mean(axis=1, skipna=False).round(1)
clim["annual_precip_in"] = w["precip_in"].sum(axis=1, min_count=12).round(2)
clim["cooling_degree_days"] = w["cdd"].sum(axis=1, min_count=12).round(0)
clim["heating_degree_days"] = w["hdd"].sum(axis=1, min_count=12).round(0)
hi = w["avg_high_f"]
lo = w["avg_low_f"]
pr = w["precip_in"]
has = hi.notna().all(axis=1)
clim["hottest_month"] = hi[has].idxmax(axis=1).astype("Int8")
clim["hottest_month_high_f"] = hi.max(axis=1)
clim["coldest_month"] = lo[has].idxmin(axis=1).astype("Int8")
clim["coldest_month_low_f"] = lo.min(axis=1)
clim["summer_high_f"] = hi[[6, 7, 8]].mean(axis=1, skipna=False).round(1)
clim["winter_low_f"] = lo[[12, 1, 2]].mean(axis=1, skipna=False).round(1)
clim["wettest_month"] = pr[has].idxmax(axis=1).astype("Int8")
clim["wettest_month_precip_in"] = pr.max(axis=1)
clim["driest_month_precip_in"] = pr.min(axis=1)
clim["climate_from"] = np.where(~has, None,
                                np.where(clim.index.str.startswith("09"), "old CT counties, land-area weighted",
                                         "county"))

# ---------------------------------------------------------------------------------------------------------------
# 2. July dew point, PRISM 1991-2020 normals, 4 km, lower 48 + DC
# ---------------------------------------------------------------------------------------------------------------
prism_dir = unzip_once(fetch(PRISM_JULY, RAW_PRISM / PRISM_JULY.rsplit("/", 1)[1]), RAW_PRISM / "tdmean_07")
cb_dir = unzip_once(fetch(CB_COUNTIES, RAW_PRISM / "cb_2024_us_county_500k.zip"), RAW_PRISM / "cb_2024")
counties = gpd.read_file(cb_dir / "cb_2024_us_county_500k.shp")[["GEOID", "geometry"]]
counties = counties[counties.GEOID.isin(MASTER)].reset_index(drop=True)
if set(counties.GEOID) != MASTER:
    sys.exit("boundary file does not cover the master")
l48 = counties[~counties.GEOID.str[:2].isin(["02", "15"])].reset_index(drop=True)

with rasterio.open(prism_dir / "prism_tdmean_us_25m_202007_avg_30y.tif") as src:
    if l48.crs != src.crs:
        l48 = l48.to_crs(src.crs)
    arr = src.read(1).astype("float64")
    arr[arr == src.nodata] = np.nan
    transform, shape = src.transform, src.shape
ids = features.rasterize(((g, i + 1) for i, g in enumerate(l48.geometry)), out_shape=shape, transform=transform,
                         fill=0, dtype="int32", all_touched=False)
ok = (ids > 0) & ~np.isnan(arr)
sums = np.bincount(ids[ok], weights=arr[ok], minlength=len(l48) + 1)
cnts = np.bincount(ids[ok], minlength=len(l48) + 1)
dew_c = np.where(cnts[1:] > 0, sums[1:] / np.maximum(cnts[1:], 1), np.nan)
dew_how = np.where(cnts[1:] > 0, "cell centres", None).astype(object)
# Counties too small to hold a cell centre (small independent cities): mean of every cell the polygon touches.
for i in np.where(cnts[1:] == 0)[0]:
    m = features.rasterize([(l48.geometry[i], 1)], out_shape=shape, transform=transform, fill=0, dtype="uint8",
                           all_touched=True).astype(bool) & ~np.isnan(arr)
    if m.any():
        dew_c[i] = arr[m].mean()
        dew_how[i] = "touched cells"
dew = pd.DataFrame({"fips": l48.GEOID, "july_dewpoint_f": np.round(dew_c * 9 / 5 + 32, 1), "how": dew_how})
print(f"PRISM July dew point: {dew.july_dewpoint_f.notna().sum()} of {len(l48)} lower-48+DC counties; "
      f"{(dew.how == 'touched cells').sum()} via touched cells: {sorted(dew.fips[dew.how == 'touched cells'])}")
clim = clim.join(dew.set_index("fips")[["july_dewpoint_f"]])

# ---------------------------------------------------------------------------------------------------------------
# 3. Snowfall, NOAA 1991-2020 station normals (ANN-SNOW-NORMAL, inches)
# ---------------------------------------------------------------------------------------------------------------
tar_path = fetch(NORMALS_ANN, RAW_NOAA / "normals_ann" / NORMALS_ANN.rsplit("/", 1)[1])
stn_dir = RAW_NOAA / "normals_ann/x"
if not stn_dir.exists() or not any(stn_dir.iterdir()):
    stn_dir.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path) as t:
        t.extractall(stn_dir, filter="data")
keep = {"STATION", "LATITUDE", "LONGITUDE", "ELEVATION", "NAME", "ANN-SNOW-NORMAL", "meas_flag_ANN-SNOW-NORMAL",
        "comp_flag_ANN-SNOW-NORMAL", "ANN-SNOW-AVGNDS-GE010TI", "meas_flag_ANN-SNOW-AVGNDS-GE010TI",
        "ANN-PRCP-NORMAL", "meas_flag_ANN-PRCP-NORMAL", "ANN-TAVG-NORMAL", "meas_flag_ANN-TAVG-NORMAL"}
rows = []
for fn in sorted(stn_dir.glob("*.csv")):
    with open(fn, newline="") as f:
        rec = next(csv.DictReader(f), None)
    if rec:
        rows.append({k.strip(): (v or "").strip() for k, v in rec.items() if k and k.strip() in keep})
allst = pd.DataFrame(rows)
allst["lat"] = allst.LATITUDE.astype(float)
allst["lon"] = allst.LONGITUDE.astype(float)
for fld, col in [("ANN-PRCP-NORMAL", "prcp_in"), ("ANN-TAVG-NORMAL", "tavg_f")]:
    allst[col] = pd.to_numeric(allst.get(fld), errors="coerce")
    allst.loc[allst.get(f"meas_flag_{fld}", pd.Series("", index=allst.index)).isin(["M", "Y", "Z"]), col] = np.nan
st = allst[allst.get("ANN-SNOW-NORMAL", pd.Series("", index=allst.index)).fillna("") != ""].copy()
st["snow_in"] = pd.to_numeric(st["ANN-SNOW-NORMAL"], errors="coerce")
st["snow_days_1in"] = pd.to_numeric(st.get("ANN-SNOW-AVGNDS-GE010TI"), errors="coerce")
# Measurement flags M, Y, Z (missing, too few values, inconsistent) drop a value; X (rounded to zero) keeps 0.
st.loc[st["meas_flag_ANN-SNOW-NORMAL"].isin(["M", "Y", "Z"]), "snow_in"] = np.nan
st.loc[st["meas_flag_ANN-SNOW-AVGNDS-GE010TI"].isin(["M", "Y", "Z"]), "snow_days_1in"] = np.nan
st = st[st.snow_in.notna()].copy()
print(f"snow stations: {len(st)} with ANN-SNOW-NORMAL; completeness flags {st['comp_flag_ANN-SNOW-NORMAL'].value_counts().to_dict()}")

pts = gpd.GeoDataFrame(st, geometry=gpd.points_from_xy(st.lon, st.lat), crs="EPSG:4269")
joined = gpd.sjoin(pts, counties.to_crs("EPSG:4269"), predicate="within", how="inner")
in_county = joined.groupby("GEOID").agg(annual_snow_in=("snow_in", "mean"), snow_days_1in=("snow_days_1in", "mean"),
                                        snow_station_count=("snow_in", "size"))
in_county["snow_from"] = "county stations"
in_county["snow_station_km"] = np.nan

need = master[~master.fips.isin(in_county.index)]
R = 6371.0088
la1, lo1 = np.radians(need.lat.to_numpy())[:, None], np.radians(need.lon.to_numpy())[:, None]
la2, lo2 = np.radians(st.lat.to_numpy())[None, :], np.radians(st.lon.to_numpy())[None, :]
a = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
dist = 2 * R * np.arcsin(np.sqrt(a))
j = dist.argmin(axis=1)
dmin = dist[np.arange(len(need)), j]
near = pd.DataFrame({"fips": need.fips.to_numpy(), "annual_snow_in": st.snow_in.to_numpy()[j],
                     "snow_days_1in": st.snow_days_1in.to_numpy()[j], "snow_station_count": 1,
                     "snow_from": "nearest station", "snow_station_km": dmin}).set_index("fips")
near = near[near.snow_station_km <= SNOW_NEAREST_KM]
snow = pd.concat([in_county, near])
snow.index.name = "fips"
snow["annual_snow_in"] = snow.annual_snow_in.round(1)
snow["snow_days_1in"] = snow.snow_days_1in.round(1)
snow["snow_station_km"] = snow.snow_station_km.round(1)
snow["snow_station_count"] = snow.snow_station_count.astype("Int16")
clim = clim.join(snow[["annual_snow_in", "snow_days_1in", "snow_from", "snow_station_count", "snow_station_km"]])

clim = clim.reset_index()
clim.to_parquet(TABLES / "climate.parquet", index=False)

# ---------------------------------------------------------------------------------------------------------------
# Known-place checks against NOAA's published station normals
# ---------------------------------------------------------------------------------------------------------------

def station_monthly(stn, field):
    p = fetch(f"{NORMALS_MLY}/{stn}.csv", RAW_NOAA / f"station_checks/mly_{stn}.csv")
    d = pd.read_csv(p, dtype=str)
    d.columns = [c.strip() for c in d.columns]
    return pd.to_numeric(d[field].str.strip(), errors="coerce").to_numpy(), d.NAME.iloc[0].strip()


def station_july_dewpoint(stn):
    p = fetch(f"{NORMALS_HLY}/{stn}.csv", RAW_NOAA / f"station_checks/hly_{stn}.csv")
    d = pd.read_csv(p, dtype=str)
    d.columns = [c.strip() for c in d.columns]
    d = d[d.month.astype(int) == 7]
    return pd.to_numeric(d["HLY-DEWP-NORMAL"].str.strip(), errors="coerce").mean()


c = clim.set_index("fips")
checks = []
v, name = station_monthly("USW00023183", "MLY-TMAX-NORMAL")
checks.append(("04013 Maricopa AZ", "July high F", c.loc["04013", "july_high_f"], name, v[6]))
v, name = station_monthly("USW00014922", "MLY-TMIN-NORMAL")
checks.append(("27053 Hennepin MN", "January low F", c.loc["27053", "jan_low_f"], name, v[0]))
v, name = station_monthly("USW00012839", "MLY-PRCP-NORMAL")
checks.append(("12086 Miami-Dade FL", "annual precip in", c.loc["12086", "annual_precip_in"], name, v.sum()))
for fips, stn in [("04013", "USW00023183"), ("27053", "USW00014922"), ("12086", "USW00012839")]:
    _, name = station_monthly(stn, "MLY-TMAX-NORMAL")
    checks.append((fips, "July dew point F (PRISM vs hourly normals)", c.loc[fips, "july_dewpoint_f"], name,
                   round(station_july_dewpoint(stn), 1)))
for fips, stn in [("36029", "USW00014733"), ("08117", "USC00050909"), ("12086", "USW00012839")]:
    row = st[st.STATION == stn]
    checks.append((fips, "annual snow in", c.loc[fips, "annual_snow_in"],
                   row.NAME.iloc[0] if len(row) else "-", row.snow_in.iloc[0] if len(row) else np.nan))
print("\nknown-place checks (county value vs station normal):")
for k in checks:
    print(f"  {k[0]:<22} {k[1]:<44} county {k[2]!s:>7}   station {k[4]!s:>7}  {k[3]}")

# Whole-table check: nClimDiv county value vs the mean of the NOAA station normals inside the county.
sj = gpd.sjoin(gpd.GeoDataFrame(allst, geometry=gpd.points_from_xy(allst.lon, allst.lat), crs="EPSG:4269"),
               counties.to_crs("EPSG:4269"), predicate="within", how="inner")
stm = sj.groupby("GEOID")[["prcp_in", "tavg_f"]].mean()
for ours, theirs in [("annual_precip_in", "prcp_in"), ("annual_avg_temp_f", "tavg_f")]:
    d = (c[ours] - stm[theirs]).dropna()
    print(f"  {ours} minus mean of in-county station normals: {len(d)} counties, median {d.median():+.2f}, "
          f"median abs {d.abs().median():.2f}, 90th pct abs {d.abs().quantile(0.9):.2f}")

# ---------------------------------------------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------------------------------------------
n = len(MASTER)
not_ak_hi = (~c.index.str[:2].isin(["02", "15"])).sum()
expect = {  # minimum counts the sources should give; see TABLES.md for why each is short of 3,144
    "july_high_f": n - 1, "jan_low_f": n - 1, "annual_avg_temp_f": n - 1, "annual_precip_in": n - 1,
    "cooling_degree_days": n - 1 - 35, "heating_degree_days": n - 1 - 35, "july_dewpoint_f": not_ak_hi,
    "annual_snow_in": 3100,
}
print(f"\ncoverage of {n} master counties:")
bad = []
for col in [k for k in clim.columns if k != "fips"]:
    got = int(clim[col].notna().sum())
    flag = ""
    if col in expect and got < expect[col]:
        flag = f"  BELOW {expect[col]}"
        bad.append(col)
    print(f"  {col:<26} {got}{flag}")
print(f"  snow_from: {clim.snow_from.value_counts(dropna=False).to_dict()}")
print(f"  missing july_high_f: {sorted(clim.fips[clim.july_high_f.isna()])}")
mc = pd.read_parquet(TABLES / "climate_monthly.parquet")
print(f"climate_monthly: {len(mc)} rows, {mc.dropna().fips.nunique()} counties with all four values in all 12 months")
if mc.dropna().fips.nunique() < n - 1:
    bad.append("climate_monthly")
if bad:
    sys.exit(f"coverage below expectation: {bad}")
