"""The daily refresh's fetch and build steps, one per call: `steps.py <step>`. run.py runs them, the fetches side by
side. Each reuses the full refresh's fetcher and builder code for this season only, into this tree's data-local,
which starts empty. Dates come from run.py: SNOWLINE_SEASON_FROM (1 Aug of this northern season; the stations),
SNOWLINE_S_SEASON_FROM (1 Feb of this southern one), SNOWLINE_GRID_FROM (the earlier of the two; ERA5-Land cells)
and SNOWLINE_SPINUP_FROM
(where the mountain model starts from bare ground, well before either season).
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

PKG = Path(__file__).resolve().parents[2]
PIPE = PKG / "pipeline"
DAILY = PKG / "data-local" / "work" / "daily"
READ = DAILY / "readback"
SEASON_FROM = pd.Timestamp(os.environ["SNOWLINE_SEASON_FROM"])
GRID_FROM = pd.Timestamp(os.environ["SNOWLINE_GRID_FROM"])
SPINUP_FROM = pd.Timestamp(os.environ["SNOWLINE_SPINUP_FROM"])
S_START = pd.Timestamp(os.environ["SNOWLINE_S_SEASON_FROM"])  # 1 Feb of this southern season
sys.path.insert(0, str(PIPE))


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def universe(source: str) -> list[str]:
    st = pd.read_parquet(READ / "daily_stations.parquet")
    return sorted(st.loc[st["source"] == source, "station_id"].str.split(":", n=1).str[1])


def prepare():
    """The few inputs the reused fetchers read from data-local, written from the read-back tables: ski_areas (the
    area fields of area_card), cells (the mountain-model areas' ERA5-Land cells and heights) and the ERA5 cell index.
    The index reads ERA5-Land's land mask from Open-Meteo's bucket; when that fails, only era5 and mountain, which
    read the index, fail with its reason (cell_index), and the run holds those two instead of stopping."""
    sys.path.insert(0, str(PIPE / "global"))
    import era5_fetch as E
    from common import TABLES

    card = pd.read_parquet(READ / "daily_area_card.parquet")
    card.drop(columns=["full_name"]).assign(name=card["full_name"]).to_parquet(TABLES / "ski_areas.parquet", index=False)
    drv = pd.read_parquet(READ / "daily_area_driver.parquet")
    m = drv[drv["snow_source"] == "mountain_model"].merge(card[["area_id", "era5_cell"]], on="area_id")
    m = m.drop_duplicates("era5_cell")
    ll = m["era5_cell"].str.split("_", expand=True).astype(int)
    pd.DataFrame({"era5_cell": m["era5_cell"], "lat": ll[0] / 10, "lon": ll[1] / 10,
                  "cell_elev_m": m["cell_elev_m"].astype("int64")}).to_parquet(TABLES / "cells.parquet", index=False)
    E.OUT.mkdir(parents=True, exist_ok=True)
    try:
        E.cell_list().to_parquet(E.OUT / "cells.parquet")
    except Exception as e:  # noqa: BLE001 - a source that is down holds its own steps, not the run
        (E.OUT / "cells.failed").write_text(f"{type(e).__name__}: {e}"[:400])
        log(f"the ERA5 cell index did not download ({type(e).__name__}: {e}); era5 and mountain will fail with it")


def cell_index():
    """Stops a step that reads the ERA5 cell index when prepare could not fetch it, with prepare's reason."""
    sys.path.insert(0, str(PIPE / "global"))
    import era5_fetch as E

    failed = E.OUT / "cells.failed"
    if failed.exists():
        raise SystemExit(f"the ERA5 cell index did not download in prepare: {failed.read_text()}")


def snotel():
    """SNOTEL sites the app reads, this season, from NRCS's report generator (the full refresh's --since request)."""
    sys.path.insert(0, str(PIPE / "na"))
    import fetch_snotel as F

    F.stations()
    trips = universe("snotel")
    end = pd.Timestamp.now().date().isoformat()  # as fetch_snotel.py's --since request

    def one(trip):
        url = F.RG.format(trip=trip).replace("POR_BEGIN,POR_END", f"{SEASON_FROM.date()},{end}")
        F.report(url, trip).to_parquet(F.SITES / f"{trip.replace(':', '_')}.parquet", index=False)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(one, trips))
    log("snotel sites", len(trips))


def ghcnd():
    """GHCN-Daily snow and snow depth, this season's years, for the GHCN and ECCC stations the app reads."""
    sys.path.insert(0, str(PIPE / "na"))
    import fetch_ghcnd as F
    from common import NAWORK

    g = universe("ghcnd")
    e = ["CAN0" + x for x in universe("eccc")]
    pd.DataFrame({"id": g + e, "source": ["ghcnd"] * len(g) + ["eccc"] * len(e)}).to_csv(NAWORK / "ghcnd_selected.csv", index=False)
    F.pull(["SNOW", "SNWD"], "ID IN (" + ",".join(f"'{i}'" for i in g + e) + ")", first_year=SEASON_FROM.year)


def eccc():
    sys.path.insert(0, str(PIPE / "na"))
    import fetch_eccc as F

    F.main()


def bc():
    sys.path.insert(0, str(PIPE / "na"))
    import fetch_bc as F

    F.download()
    F.build()


def na_ghcnd():
    """station_daily for ghcnd and eccc, by the full refresh's builder. One step per source group (sources.py), so a
    group whose fetch failed is not built and one whose build fails holds only itself."""
    sys.path.insert(0, str(PIPE / "na"))
    import build_ghcnd

    build_ghcnd.daily()


def na_snotel():
    """station_daily for snotel, by the full refresh's builder."""
    sys.path.insert(0, str(PIPE / "na"))
    import build_sources

    build_sources.snotel()


def na_bc():
    """station_daily for bc_pillow, by the full refresh's builder."""
    sys.path.insert(0, str(PIPE / "na"))
    import build_sources

    build_sources.bc_pillow()


def ua():
    """University of Arizona SWE at the US areas' points, from the daily files of this season's water years."""
    sys.path.insert(0, str(PIPE / "na"))
    import fetch_ua_swe as F
    from common import TABLES, TODAY, get

    pts = F.points()
    archived = {int(y) for y in re.findall(r'UA_SWE_Depth_WY(\d{4})\.nc"', get(f"{F.BASE}WYData_4km/").text)}
    for wy in range(SEASON_FROM.year + (1 if SEASON_FROM.month >= 10 else 0), TODAY.year + (1 if TODAY.month >= 10 else 0) + 1):
        log("WY", *(F.water_year(wy, pts) if wy in archived else F.daily_files(wy, pts)))
    import duckdb

    con = duckdb.connect()
    from shared.seasons import register_sql_macros

    register_sql_macros(con)
    con.execute(f"""COPY (
        SELECT area_id, point, date::DATE date, season_of(date::DATE,'N')::SMALLINT season, dos_of(date::DATE,'N')::SMALLINT dos,
               swe_mm, depth_cm, coalesce(ua_label, 'stable') ua_label
        FROM read_parquet('{F.PARTS}/*.parquet', union_by_name=true) WHERE date::DATE >= DATE '{SEASON_FROM.date()}'
        ORDER BY area_id, point, date) TO '{TABLES}/ua_swe_area_daily.parquet' (FORMAT parquet, COMPRESSION zstd)""")


def era5():
    """ERA5-Land snow depth (and ERA5 snowfall, which the cell builder joins) at the cells of the areas that read a
    cell, from the first chunk holding GRID_FROM; then cell_daily by the full refresh's builder."""
    cell_index()
    sys.path.insert(0, str(PIPE / "global"))
    import era5_derive as D
    import era5_fetch as E
    import pyarrow.parquet as pq
    from common import duck
    from omread import BlockCachedS3

    drv = pd.read_parquet(READ / "daily_area_driver.parquet")
    want = set(drv.loc[drv["snow_source"].isin(["era5_checked", "relative_only"]), "station_id"].str[5:])
    cells = pd.read_parquet(E.OUT / "cells.parquet")
    sub = cells[cells["era5_cell"].isin(want)]
    fs = BlockCachedS3(skip_instance_cache=True)
    jobs = []
    for var in ("sd", "sf"):
        (E.OUT / var).mkdir(parents=True, exist_ok=True)
        files, year_end = E.file_list(fs, var)
        for name, t0 in files:
            end = pd.Timestamp(t0.year + 1, 1, 1) if name.startswith("year") else t0 + pd.Timedelta(hours=504)
            if end <= GRID_FROM:
                continue
            keep_from = max(t0 if name.startswith("year") else max(t0, year_end), GRID_FROM)
            jobs.append((var, name, t0, keep_from))

    def one(job):
        var, name, t0, keep_from = job
        tab, _, nbytes, _ = E.read_file(var, name, t0, keep_from, sub)
        pq.write_table(tab, E.OUT / var / name.replace(".om", ".parquet"), compression="zstd")
        return nbytes

    with ThreadPoolExecutor(4) as ex:
        mb = sum(ex.map(one, jobs)) / 1e6
    log(f"era5: {len(jobs)} files, {mb:.0f} MB, {len(sub)} cells")
    c = sub.copy()
    c["hemi"] = np.where(c["lat10"] < 0, "S", "N")
    last = D.build_daily(duck(), c)
    (DAILY / "era5_through.json").write_text(json.dumps({"era5_land_through": str(last)}))


def mountain():
    """Weather for the mountain model's areas from SPINUP_FROM (ERA5-Land temperature, ERA5 precipitation), then
    the ECMWF IFS gap fill after ERA5's last day, by the full refresh's readers."""
    cell_index()
    sys.path.insert(0, str(PIPE / "mountain"))
    import fetch as MF
    import gapfill
    import pyarrow.parquet as pq
    import snowmodel as SM

    cells = pd.read_parquet(SM.WORK.parent / "global" / "era5" / "cells.parquet")
    model = pd.read_parquet(SM.TABLES / "cells.parquet")
    cells = cells[cells["era5_cell"].isin(set(model["era5_cell"]))].reset_index(drop=True)
    for sub in ("t", "p"):
        (MF.OUT / sub).mkdir(parents=True, exist_ok=True)
    tf, t_end = MF.file_list(MF.T_PATH, SPINUP_FROM.year)
    pf, p_end = MF.file_list(MF.P_PATH, SPINUP_FROM.year)
    assert t_end == p_end, (t_end, p_end)
    pnames = {n for n, _ in pf}
    for n, t0 in [(n, t0) for n, t0 in tf if n in pnames]:
        keep_from = t0 if n.startswith("year") else max(t0, t_end)
        ttab, ptab, fs = MF.do_file(n, t0, keep_from, cells, 4)
        for tab, sub in ((ttab, "t"), (ptab, "p")):
            pq.write_table(tab, MF.OUT / sub / n.replace(".om", ".parquet"), compression="zstd")
        log(f"mountain met {n}: {fs.bytes / 1e6:.0f} MB")
    gapfill.fetch(SM.met_last_day() - pd.Timedelta(days=10), "all")


def mountain_run():
    """The mountain model at every mountain-model area's height, from SPINUP_FROM on bare ground with the parameters
    the last full refresh published (mountain_gate), as pipeline/mountain/build.py runs it."""
    sys.path.insert(0, str(PIPE / "mountain"))
    import snowmodel as SM

    g = pd.read_parquet(READ / "daily_mountain_gate.parquet")
    p = SM.Params(**{f: float(g[f].iloc[0]) for f in SM.Params.__dataclass_fields__})
    drv = pd.read_parquet(READ / "daily_area_driver.parquet")
    card = pd.read_parquet(READ / "daily_area_card.parquet")
    M = drv[drv["snow_source"] == "mountain_model"].merge(card[["area_id", "era5_cell", "lat"]], on="area_id")
    M = M.sort_values("era5_cell").reset_index(drop=True)
    SM.START = SPINUP_FROM
    end = SM.met_last_day()
    cells = sorted(M["era5_cell"].unique())
    gap_end = SM.ifs_last_day(cells)
    met = SM.load_met(cells, end)
    if gap_end is not None and gap_end > end:
        met = SM.append_met(met, SM.load_ifs(cells, end + pd.Timedelta(days=1), gap_end, p.lapse_c_per_km))
    else:
        gap_end = None
    r = M["era5_cell"].map({c: i for i, c in enumerate(cells)}).to_numpy()
    met = {k: (v[r] if isinstance(v, np.ndarray) else v) for k, v in met.items()}
    dz = (M["model_height_m"].astype(float) - M["cell_elev_m"].astype(float)).to_numpy(float)
    south = (M["lat"] < 0).to_numpy()
    swe, dep = SM.run(p, met, dz, south)
    dates = met["dates"]
    # an area whose model reaches bare ground after SPINUP_FROM and before its season starts runs this season exactly
    # as the full refresh's run from 1990 does (same weather, same state from then on); name the others
    start = np.where(south, (dates < S_START).sum(), (dates < SEASON_FROM).sum())
    bare = np.array([(swe[k, : start[k]] == 0).any() for k in range(len(M))])
    n = len(dates)
    df = pd.DataFrame({"area_id": np.repeat(M["area_id"].to_numpy(), n), "date": np.tile(dates.values, len(M)),
                       "south": np.repeat(south, n), "depth_cm": np.round(dep.ravel(), 1).astype(np.float32)})
    df["date"] = df["date"].dt.date
    df.to_parquet(DAILY / "model_daily.parquet", index=False)
    (DAILY / "model_status.json").write_text(json.dumps({"era5_end": str(end.date()),
                                                          "gap_end": str(gap_end.date()) if gap_end is not None else None,
                                                          "not_bare_before_season": M.loc[~bare, "area_id"].tolist()}))
    log(f"mountain model: {len(M)} areas, met to {end.date()}, gap fill to {gap_end.date() if gap_end is not None else '-'}, "
        f"{int((~bare).sum())} never bare before their season")


if __name__ == "__main__":
    globals()[sys.argv[1]]()
