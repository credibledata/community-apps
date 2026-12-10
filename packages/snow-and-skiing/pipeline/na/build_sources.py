"""Station metadata and daily rows for SNOTEL, BC pillows and CanSWE; the stations table; april1_courses.

Run after the fetch_* scripts and build_ghcnd.py. Writes
  tables/station_daily/{snotel,bc_pillow,canswe}.parquet
  tables/stations/na.parquet        (all na sources, including ghcnd and eccc)
  tables/april1_courses.parquet
  work/na/snotel_nrcs_median.parquet (NRCS official 1991-2020 daily medians, used by derive.py)
"""
from __future__ import annotations

import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import NAWORK, RAW, TABLES, TODAY, duck, log  # noqa: E402
from shared.seasons import dos_of, register_sql_macros, season_of  # noqa: E402

OUT = TABLES / "station_daily"
OUT.mkdir(parents=True, exist_ok=True)
SNOTEL_HEROES = {"366:UT:SNTL", "766:UT:SNTL", "335:CO:SNTL", "784:CA:SNTL", "679:WA:SNTL", "652:NV:SNTL"}
BC_HEROES: set[str] = set()
EXCLUDE_CANSWE = {"British Columbia Environment", "Hydro-Quebec"}


def add_season(df):
    d = pd.to_datetime(df["date"])
    df["season"] = season_of(d, "N").astype("int16")
    df["dos"] = dos_of(d, "N").astype("int16")
    return df


def finish(df):
    for c in ("swe_mm", "depth_cm", "snowfall_cm", "precip_mm", "tmax_c", "tmin_c"):
        if c not in df.columns:
            df[c] = np.nan
        df[c] = df[c].astype("float32")
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df = add_season(df)
    return df[["station_id", "date", "season", "dos", "swe_mm", "depth_cm", "snowfall_cm", "precip_mm", "tmax_c", "tmin_c"]] \
        .sort_values(["station_id", "date"]).reset_index(drop=True)


def snotel():
    con = duck()
    con.execute(f"CREATE TABLE r AS SELECT * FROM read_parquet('{RAW}/snotel/sites/*.parquet', union_by_name=true)")
    df = con.execute("""
        SELECT 'snotel:' || triplet station_id, date,
          CASE WHEN swe_in BETWEEN 0 AND 200 THEN swe_in * 25.4 END swe_mm,
          CASE WHEN depth_in BETWEEN 0 AND 500 THEN depth_in * 2.54 END depth_cm,
          CASE WHEN prcp_in BETWEEN 0 AND 30 THEN prcp_in * 25.4 END precip_mm,
          CASE WHEN tmax_f BETWEEN -60 AND 120 THEN (tmax_f - 32) / 1.8 END tmax_c,
          CASE WHEN tmin_f BETWEEN -70 AND 110 THEN (tmin_f - 32) / 1.8 END tmin_c
        FROM r""").df()
    # depth sensors report snow-free ground as small positive noise; depth above 0 with SWE 0 for most of summer
    # is left as is (it is what the agency publishes)
    df = finish(df)
    df.to_parquet(OUT / "snotel.parquet", index=False, compression="zstd", row_group_size=500_000)
    log("snotel daily", len(df), df["station_id"].nunique(), df["date"].min(), df["date"].max())
    med = con.execute("""
        SELECT 'snotel:' || triplet station_id, date, swe_med_in * 25.4 swe_median_mm, depth_med_in * 2.54 depth_median_mm
        FROM r WHERE date >= make_date(year(current_date) - (month(current_date) < 8)::INT - 2, 8, 1) AND (swe_med_in IS NOT NULL OR depth_med_in IS NOT NULL)""").df()
    med = add_season(med)
    med = med.groupby(["station_id", "dos"], as_index=False)[["swe_median_mm", "depth_median_mm"]].median()
    med.to_parquet(NAWORK / "snotel_nrcs_median.parquet", index=False)
    st = json.loads((RAW / "snotel" / "stations_SNTL.json").read_text())
    rng = df.groupby("station_id")["date"].agg(["min", "max"])
    rows = []
    for s in st:
        sid = "snotel:" + s["stationTriplet"]
        if sid not in rng.index:
            continue
        rows.append({"source": "snotel", "station_id": sid, "native_id": s["stationTriplet"], "name": s["name"],
                     "lat": s["latitude"], "lon": s["longitude"], "elev_m": round(s["elevation"] * 0.3048, 1),
                     "country": "US", "admin_region": s["stateCode"], "network": "NRCS SNOTEL",
                     "first_date": rng.loc[sid, "min"], "last_date": rng.loc[sid, "max"],
                     "is_hero": s["stationTriplet"] in SNOTEL_HEROES, "credit": "nrcs_awdb"})
    return pd.DataFrame(rows)


def bc_pillow():
    p = pd.read_parquet(RAW / "bc_rfc" / "pillow_daily.parquet")
    p.loc[(p["swe_mm"] < 0) | (p["swe_mm"] > 4000), "swe_mm"] = np.nan
    p.loc[(p["depth_cm"] < 0) | (p["depth_cm"] > 1500), "depth_cm"] = np.nan
    p["station_id"] = "bc_pillow:" + p["loc_id"]
    df = finish(p)
    df.to_parquet(OUT / "bc_pillow.parquet", index=False, compression="zstd")
    log("bc pillow daily", len(df), df["station_id"].nunique(), df["date"].min(), df["date"].max())
    loc = {f["properties"]["LOCATION_ID"]: f["properties"] for f in json.loads((RAW / "bc_rfc" / "asws_locations.json").read_text())["features"]}
    names = pd.read_csv(RAW / "bc_rfc" / "SW_DailyArchive.csv", nrows=0).columns[1:].tolist() + \
        pd.read_csv(RAW / "bc_rfc" / "SW.csv", nrows=0).columns[1:].tolist()
    names = {n.split(" ")[0]: " ".join(n.split(" ")[1:]) for n in names}
    rng = df.groupby("station_id")["date"].agg(["min", "max"])
    rows = []
    for sid in rng.index:
        lid = sid.split(":", 1)[1]
        m = loc.get(lid)
        if m is None:
            log("bc pillow without location, dropped from stations:", lid)
            continue
        rows.append({"source": "bc_pillow", "station_id": sid, "native_id": lid, "name": m["LOCATION_NAME"] or names.get(lid),
                     "lat": m["LATITUDE"], "lon": m["LONGITUDE"], "elev_m": m["ELEVATION"], "country": "CA", "admin_region": "BC",
                     "network": "BC River Forecast Centre automated snow weather station" + (f" ({m['OPERATOR']})" if m.get("OPERATOR") else ""),
                     "first_date": rng.loc[sid, "min"], "last_date": rng.loc[sid, "max"], "is_hero": lid in BC_HEROES, "credit": "bc_rfc"})
    return pd.DataFrame(rows)


def canswe():
    import h5py
    import netCDF4

    path = RAW / "canswe" / "canswe_v8.nc"
    d = netCDF4.Dataset(path)
    src = d["source"][:]
    ids = d["station_id"][:]
    names = d["station_name"][:]
    lat, lon, elev = d["lat"][:], d["lon"][:], d["elevation"][:]
    tmes = d["type_mes"][:]
    times = pd.Timestamp("1928-01-01") + pd.to_timedelta(d["time"][:], unit="D")
    d.close()
    h = h5py.File(path, "r")
    kinds = ["manual snow survey", "manual single point", "snow pillow", "passive gamma"]
    meta, parts = [], []
    for b0 in range(0, len(ids), 300):
        snw_b = h["snw"][b0 : b0 + 300].astype("float32")
        snd_b = h["snd"][b0 : b0 + 300].astype("float32")
        for k in range(snw_b.shape[0]):
            i = b0 + k
            if src[i] in EXCLUDE_CANSWE:
                continue
            snw, snd = snw_b[k], snd_b[k]
            snw[(snw < 0) | (snw > 1e6)] = np.nan
            snd[(snd < 0) | (snd > 1e3)] = np.nan
            ok = np.isfinite(snw) | np.isfinite(snd)
            if not ok.any():
                continue
            sid = "canswe:" + ids[i]
            parts.append(pd.DataFrame({"station_id": sid, "date": times[ok], "swe_mm": snw[ok], "depth_cm": snd[ok] * 100}))
            t = int(tmes[i])
            meta.append({"source": "canswe", "station_id": sid, "native_id": ids[i], "name": names[i],
                         "lat": float(lat[i]), "lon": float(lon[i]), "elev_m": float(elev[i]), "country": "CA",
                         "admin_region": None, "network": f"CanSWE: {src[i]} ({kinds[t] if t < 4 else 'other'})",
                         "type_mes": t, "first_date": times[ok].min().date(), "last_date": times[ok].max().date(),
                         "is_hero": False, "credit": "canswe"})
    df = finish(pd.concat(parts))
    df.to_parquet(OUT / "canswe.parquet", index=False, compression="zstd")
    log("canswe daily", len(df), df["station_id"].nunique(), df["date"].min(), df["date"].max())
    return pd.DataFrame(meta)


def ghcnd_meta():
    from build_ghcnd import ECCC_HEROES, HEROES, stations_sql

    con = duck()
    sel = pd.read_csv(NAWORK / "ghcnd_selected.csv")
    con.register("sel", sel)
    st = con.execute(f"SELECT s.*, sel.source, sel.why FROM ({stations_sql()}) s JOIN sel USING (id)").df()
    rows = []
    for src in ("ghcnd", "eccc"):
        f = OUT / f"{src}.parquet"
        rng = con.execute(f"SELECT station_id, min(date) a, max(date) b FROM '{f}' GROUP BY 1").df().set_index("station_id")
        for r in st[st["source"] == src].itertuples():
            nid = r.id if src == "ghcnd" else r.id[4:]
            sid = f"{src}:{nid}"
            if sid not in rng.index:
                continue
            net = {"US1": "CoCoRaHS", "CA1": "CoCoRaHS", "USC": "NWS Cooperative Observer", "USW": "NWS/FAA first-order",
                   "USR": "US climate reference", "CAN": "ECCC climate"}.get(r.id[:3], "GHCN-Daily")
            credit = "ghcnd,cocorahs" if r.id[:3] in ("US1", "CA1") else ("eccc,ghcnd" if src == "eccc" else "ghcnd")
            rows.append({"source": src, "station_id": sid, "native_id": nid, "name": r.name.title(), "lat": r.lat, "lon": r.lon,
                         "elev_m": r.elev, "country": r.id[:2], "admin_region": r.state or None, "network": net,
                         "first_date": rng.loc[sid, "a"], "last_date": rng.loc[sid, "b"],
                         "is_hero": (r.id in HEROES) or (nid in ECCC_HEROES), "credit": credit, "selected_as": r.why})
    return pd.DataFrame(rows)


def courses():
    """NRCS snow courses (US), BC manual snow surveys, CanSWE manual surveys outside BC; 1 April SWE."""
    sv = pd.read_parquet(RAW / "courses" / "surveys.parquet")
    meta = {s["stationTriplet"]: s for s in json.loads((RAW / "snotel" / "stations_SNOW.json").read_text())}
    sv = sv[sv["triplet"].str.split(":").str[1].isin(["AB", "BC", "YK"]) == False]  # noqa: E712  Canada from BC RFC and CanSWE
    w = sv.pivot_table(index=["triplet", "date"], columns="element", values="value_in", aggfunc="first").reset_index()
    w["swe_mm"] = w.get("WTEQ") * 25.4
    w["depth_cm"] = w.get("SNWD") * 2.54
    w["course_id"] = "course:" + w["triplet"]
    w["src"] = "nrcs"
    rows = [w[["course_id", "date", "swe_mm", "depth_cm", "src"]]]
    cmeta = []
    for t in w["triplet"].unique():
        s = meta.get(t)
        if s:
            cmeta.append({"course_id": "course:" + t, "native_id": t, "name": s["name"], "lat": s["latitude"], "lon": s["longitude"],
                          "elev_m": round(s["elevation"] * 0.3048, 1), "country": "US", "admin_region": s["stateCode"],
                          "network": "NRCS snow course", "credit": "nrcs_awdb"})
    m = pd.read_parquet(RAW / "bc_rfc" / "manual.parquet")
    m = m[m["code"].str.upper() != "PROBLEM"]
    m["course_id"] = "course:bc:" + m["loc_id"]
    m["src"] = "bc"
    rows.append(m[["course_id", "date", "swe_mm", "depth_cm", "src"]])
    loc = {f["properties"]["LOCATION_ID"]: f["properties"] for f in json.loads((RAW / "bc_rfc" / "mss_locations.json").read_text())["features"]}
    for lid, g in m.groupby("loc_id"):
        p = loc.get(lid)
        if p:
            cmeta.append({"course_id": "course:bc:" + lid, "native_id": lid, "name": p["LOCATION_NAME"], "lat": p["LATITUDE"],
                          "lon": p["LONGITUDE"], "elev_m": p["ELEVATION"], "country": "CA", "admin_region": "BC",
                          "network": "BC manual snow survey", "credit": "bc_rfc"})
    c = pd.read_parquet(OUT / "canswe.parquet")
    cm = pd.read_parquet(NAWORK / "canswe_meta.parquet")
    man = cm[cm["type_mes"].isin([0, 1])]["station_id"]
    c = c[c["station_id"].isin(man) & c["swe_mm"].notna()].copy()
    c["course_id"] = c["station_id"]
    c["src"] = "canswe"
    rows.append(c[["course_id", "date", "swe_mm", "depth_cm", "src"]])
    for r in cm[cm["type_mes"].isin([0, 1])].itertuples():
        cmeta.append({"course_id": r.station_id, "native_id": r.native_id, "name": r.name, "lat": r.lat, "lon": r.lon, "elev_m": r.elev_m,
                      "country": "CA", "admin_region": None, "network": r.network, "credit": "canswe"})
    allv = pd.concat(rows, ignore_index=True)
    allv["date"] = pd.to_datetime(allv["date"])
    allv = allv[allv["swe_mm"].notna() & (allv["swe_mm"] >= 0) & (allv["swe_mm"] <= 5000)]
    allv = allv[(allv["date"].dt.year >= 1900) & (allv["date"] <= pd.Timestamp(TODAY))]  # drops mistyped survey dates
    allv["year"] = allv["date"].dt.year
    a = allv["date"] - pd.to_datetime(allv["year"].astype(str) + "-04-01")
    allv["off"] = a.dt.days.abs()
    apr = allv[(a.dt.days >= -16) & (a.dt.days <= 19)].sort_values("off").drop_duplicates(["course_id", "year"])
    cmeta = pd.DataFrame(cmeta).drop_duplicates("course_id")
    out = apr.merge(cmeta, on="course_id", how="inner")
    out = out.rename(columns={"date": "survey_date"})
    out["survey_date"] = out["survey_date"].dt.date
    out = out[["course_id", "name", "lat", "lon", "elev_m", "year", "swe_mm", "depth_cm", "survey_date", "country", "admin_region",
               "network", "credit"]].sort_values(["course_id", "year"])
    out["n_years"] = out.groupby("course_id")["year"].transform("count").astype("int32")
    out.to_parquet(TABLES / "april1_courses.parquet", index=False)
    log("april1_courses", len(out), out["course_id"].nunique(), out["year"].min(), out["year"].max())
    rng = allv.groupby("course_id")["date"].agg(["min", "max"])
    st = cmeta[cmeta["course_id"].isin(out["course_id"]) & ~cmeta["course_id"].str.startswith("canswe:")].copy()
    st["source"] = "course"
    st = st.rename(columns={"course_id": "station_id"})
    st["first_date"] = st["station_id"].map(rng["min"]).dt.date
    st["last_date"] = st["station_id"].map(rng["max"]).dt.date
    st["is_hero"] = False
    return st


def main():
    parts = [snotel(), bc_pillow()]
    cm = canswe()
    cm.to_parquet(NAWORK / "canswe_meta.parquet", index=False)
    parts.append(cm.drop(columns=["type_mes"]))
    parts.append(ghcnd_meta())
    parts.append(courses())
    st = pd.concat(parts, ignore_index=True)
    st["hemisphere"] = "N"
    cols = ["source", "station_id", "native_id", "name", "lat", "lon", "elev_m", "country", "admin_region", "network",
            "first_date", "last_date", "is_hero", "credit", "hemisphere", "selected_as"]
    for c in cols:
        if c not in st.columns:
            st[c] = None
    st = st[cols]
    for c in ("first_date", "last_date"):
        st[c] = pd.to_datetime(st[c]).dt.date
    st["lat"] = st["lat"].astype(float)
    st["lon"] = st["lon"].astype(float)
    st["elev_m"] = pd.to_numeric(st["elev_m"], errors="coerce")
    (TABLES / "stations").mkdir(exist_ok=True)
    st.to_parquet(TABLES / "stations" / "na.parquet", index=False)
    log("stations", st.groupby("source").size().to_dict())


if __name__ == "__main__":
    main()
