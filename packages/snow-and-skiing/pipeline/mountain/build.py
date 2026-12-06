"""Run the mountain model at every model area's mid height, then apply the gate (gate_apply.py).

Model areas: area_driver.snow_source = 'era5' (no station, no UA cell). Each runs from its own ERA5-Land cell at
area_card.mid_m with the parameters in params.json (tune.py). Then the shared season code (pipeline/shared/seasons.py)
derives season, climatology, now and weekly odds rows from the model's daily depth, exactly as era5_derive.py does
for the raw cell, with station_id 'mtn:<area_id>'.

Writes under data-local/work/mountain/ (never data-local/tables/):
  area_daily/batch_NN.parquet     area_id, date, season, dos, depth_cm, swe_mm (model, 1990 to the last met day)
  mtn_season, mtn_climatology, mtn_now, mtn_weekly_odds .parquet
  area_class.parquet              area_id, climate_class, perennial
then gate_apply.py writes area_gate.parquet, candidate/area_*.parquet and score_report.md.
Days after ERA5's last day up to the last IFS day (gapfill.py) are driven by ECMWF IFS and marked provisional;
met_status.json records both dates.
Usage: build.py [--skip-run] [--no-gap-fill]   (--skip-run: only the gate step; or run gate_apply.py directly)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import snowmodel as SM  # noqa: E402
import targets as TG  # noqa: E402

W = SM.WORK
BATCH = 400
DERIVE_BATCH = 150


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def today():
    t = os.environ.get("SNOWLINE_TODAY")
    return pd.Timestamp(t) if t else pd.Timestamp.now(tz="UTC").tz_localize(None).normalize()


def run_areas(M: pd.DataFrame, p: SM.Params, end, gap_end=None):
    out = W / "area_daily"
    out.mkdir(exist_ok=True)
    for f in out.glob("*.parquet"):
        f.unlink()
    M = M.sort_values("era5_cell").reset_index(drop=True)
    classes = np.empty(len(M), dtype=object)
    perennial = np.zeros(len(M), bool)
    for b, i0 in enumerate(range(0, len(M), BATCH)):
        g = M.iloc[i0 : i0 + BATCH]
        cells = sorted(g["era5_cell"].unique())
        met = SM.load_met(cells, end)
        if gap_end is not None and gap_end > end:
            met = SM.append_met(met, SM.load_ifs(cells, end + pd.Timedelta(days=1), gap_end, p.lapse_c_per_km))
        row = {c: i for i, c in enumerate(cells)}
        r = g["era5_cell"].map(row).to_numpy()
        met = {k: (v[r] if isinstance(v, np.ndarray) else v) for k, v in met.items()}
        dz = (g["target_m"] - g["cell_elev_m"]).to_numpy(float)
        south = g["south"].to_numpy()
        classes[i0 : i0 + len(g)] = TG.climate_class(met, dz)
        swe, dep = SM.run(p, met, dz, south)
        dates = met["dates"]
        # perennial: the model still holds snow on the first day of most 1991-2020 seasons (it cannot melt out
        # there, so its depths pile up year on year)
        first = np.where(south[:, None], (dates.month == 2) & (dates.day == 1), (dates.month == 8) & (dates.day == 1))
        first &= ((dates.year >= 1992) & (dates.year <= 2020))[None, :]
        held = np.where(first, swe > 10, False).sum(axis=1) / first.sum(axis=1)
        perennial[i0 : i0 + len(g)] = held > 0.5
        n = len(dates)
        seas = np.where(south[:, None], SM.S.season_of(dates, "S")[None, :], SM.S.season_of(dates, "N")[None, :])
        dos = np.where(south[:, None], SM.S.dos_of(dates, "S")[None, :], SM.S.dos_of(dates, "N")[None, :])
        df = pd.DataFrame({
            "area_id": np.repeat(g["area_id"].to_numpy(), n),
            "date": np.tile(dates.values, len(g)),
            "season": seas.ravel().astype(np.int16), "dos": dos.ravel().astype(np.int16),
            "depth_cm": np.round(dep.ravel(), 1).astype(np.float32), "swe_mm": np.round(swe.ravel(), 1).astype(np.float32),
        })
        df["date"] = df["date"].dt.date
        df.to_parquet(out / f"batch_{b:02d}.parquet", compression="zstd", index=False)
        log(f"batch {b}: {len(g)} areas, {len(df):,} rows")
    M["climate_class"] = classes
    M["perennial"] = perennial
    return M


def derive_work(args):
    ids, hemis, as_of = args
    import duckdb

    sys.path.insert(0, str(SM.PKG / "pipeline"))
    from shared import seasons as S

    con = duckdb.connect()
    con.execute("SET threads=1; SET memory_limit='900MB'")
    lst = ",".join(f"'{i}'" for i in ids)
    df = con.execute(f"SELECT area_id, date, depth_cm FROM read_parquet('{W}/area_daily/*.parquet') "
                     f"WHERE area_id IN ({lst}) ORDER BY area_id, date").df()
    res = {"season": [], "climatology": [], "now": [], "weekly_odds": []}
    for aid, g in df.groupby("area_id", sort=False):
        g = g[["date", "depth_cm"]].copy()
        g["date"] = pd.to_datetime(g["date"])
        r = S.process_series(f"mtn:{aid}", g, hemis[aid], as_of)
        if not r:
            continue
        for k in ("season", "climatology", "weekly_odds"):
            if isinstance(r[k], pd.DataFrame) and len(r[k]):
                r[k]["area_id"] = aid
                r[k]["source"] = "mountain_model"
                res[k].append(r[k])
        if r["now"]:
            r["now"]["area_id"] = aid
            res["now"].append(r["now"])
    return {k: (pd.concat(v, ignore_index=True) if v and k != "now" else v) for k, v in res.items()}


def derive(M: pd.DataFrame):
    as_of = today()
    hemis = dict(zip(M["area_id"], np.where(M["south"], "S", "N")))
    ids = M["area_id"].tolist()
    jobs = [(ids[i : i + DERIVE_BATCH], {a: hemis[a] for a in ids[i : i + DERIVE_BATCH]}, as_of) for i in range(0, len(ids), DERIVE_BATCH)]
    acc = {"season": [], "climatology": [], "now": [], "weekly_odds": []}
    with get_context("spawn").Pool(3) as pool:
        for k, res in enumerate(pool.imap_unordered(derive_work, jobs)):
            for key in acc:
                if isinstance(res[key], pd.DataFrame):
                    acc[key].append(res[key])
                elif res[key]:
                    acc[key] += res[key]
            if k % 5 == 0:
                log(f"derive {k + 1}/{len(jobs)}")
    season = pd.concat(acc["season"], ignore_index=True)
    for c in ("total_snowfall_cm", "max_24h_snowfall_cm", "peak_depth_cm"):
        if c in season:
            season[c] = season[c].astype(float).round(1)
    clim = pd.concat(acc["climatology"], ignore_index=True)
    for c in ("p10", "p25", "p50", "p75", "p90", "min", "max"):
        clim[c] = clim[c].round(1)
    season.to_parquet(W / "mtn_season.parquet", index=False)
    clim.to_parquet(W / "mtn_climatology.parquet", index=False)
    pd.DataFrame(acc["now"]).to_parquet(W / "mtn_now.parquet", index=False)
    pd.concat(acc["weekly_odds"], ignore_index=True).to_parquet(W / "mtn_weekly_odds.parquet", index=False)
    log(f"derived: {len(season):,} season rows, {len(acc['now'])} now rows")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-run", action="store_true")
    ap.add_argument("--no-gap-fill", action="store_true", help="ERA5 only: no IFS days")
    args = ap.parse_args()
    t0 = time.time()
    js = json.loads((W / "params.json").read_text())
    p = SM.Params(**js["params"])
    end = SM.met_last_day()
    A = TG.areas()
    M = A[A["driver_source"] == "era5"].copy()
    log(f"{len(M)} model areas, met to {end.date()}, params {js['params']}")
    gap_end = None if args.no_gap_fill else SM.ifs_last_day(sorted(M["era5_cell"].unique()))
    if gap_end is not None and gap_end <= end:
        gap_end = None
    status = {"era5_end": str(end.date()), "gap_end": str(gap_end.date()) if gap_end is not None else None,
              "provisional_days": (gap_end - end).days if gap_end is not None else 0, "built": time.strftime("%Y-%m-%d %H:%M")}
    log("met status", status)
    if not args.skip_run:
        (W / "met_status.json").write_text(json.dumps(status, indent=2))
        M = run_areas(M, p, end, gap_end)
        M[["area_id", "climate_class", "perennial"]].to_parquet(W / "area_class.parquet", index=False)
        derive(M)
    import gate_apply

    gate_apply.main()
    log(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
