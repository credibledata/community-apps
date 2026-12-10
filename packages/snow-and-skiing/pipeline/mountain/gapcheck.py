"""Check the gap fill: IFS-driven days against ERA5-driven days on a past overlap (writes gap_check.md).

1. Weather: for every model cell, IFS (moved to the cell height) against ERA5-Land temperature and ERA5 precipitation,
   day by day over the overlap.
2. Snow: from the ERA5-driven snowpack on a start day, run the model GAP days on IFS weather and GAP days on ERA5
   weather, and compare the depth on the last day: what a reader sees on "today" before ERA5 arrives, against what
   they see after. Start days every 7 days through the overlap; areas on the mountain_model path.
Usage: gapcheck.py [--from 2025-10-01] [--gap 6]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import snowmodel as SM  # noqa: E402
import targets as TG  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="start", default="2025-10-01")
    ap.add_argument("--gap", type=int, default=6)
    args = ap.parse_args()
    t0 = time.time()
    W = SM.WORK
    p = SM.Params(**json.loads((W / "params.json").read_text())["params"])
    end = SM.met_last_day()
    start = pd.Timestamp(args.start)
    g = pd.read_parquet(W / "area_gate.parquet")
    g = g[g["snow_path"] == "mountain_model"]
    A = TG.areas().set_index("area_id").loc[g["area_id"]].reset_index()
    cells = sorted(A["era5_cell"].unique())
    met = SM.load_met(cells, end)
    ifs = SM.load_ifs(cells, start, end, p.lapse_c_per_km)
    o0 = (start - SM.START).days
    # 1. weather
    era = {c: met[c][:, o0:] for c in ("tmean_c", "tmin_c", "tmax_c", "precip_mm")}
    dT = ifs["tmean_c"] - era["tmean_c"]
    ok = np.isfinite(dT)
    pe, pi = era["precip_mm"], ifs["precip_mm"]
    both = np.isfinite(pe) & np.isfinite(pi)
    ratio = np.nansum(np.where(both, pi, 0), axis=1) / np.maximum(np.nansum(np.where(both, pe, 0), axis=1), 1e-6)
    corr = [np.corrcoef(pi[k, both[k]], pe[k, both[k]])[0, 1] if both[k].sum() > 30 else np.nan for k in range(len(cells))]
    tcorr = [np.corrcoef(ifs["tmean_c"][k, ok[k]], era["tmean_c"][k, ok[k]])[0, 1] if ok[k].sum() > 30 else np.nan for k in range(len(cells))]
    days_cov = int(ok.any(axis=0).sum())
    # 2. snow over GAP-day windows
    row = {c: i for i, c in enumerate(cells)}
    r = A["era5_cell"].map(row).to_numpy()
    metA = {k: (v[r] if isinstance(v, np.ndarray) else v) for k, v in met.items()}
    ifsA = {k: (v[r] if isinstance(v, np.ndarray) else v) for k, v in ifs.items()}
    dz = (A["target_m"] - A["cell_elev_m"]).to_numpy(float)
    south = A["south"].to_numpy()
    D = len(met["dates"])
    starts = list(range(o0 - 1, D - args.gap - 1, 7))
    _, _, states = SM.run(p, metA, dz, south, snaps=starts)
    diffs, flips, depA = [], [], []
    for s in starts:
        sl = slice(s + 1, s + 1 + args.gap)
        wa = {k: (v[:, sl] if isinstance(v, np.ndarray) else v[sl]) for k, v in metA.items()}
        isl = slice(s + 1 - o0, s + 1 - o0 + args.gap)
        wi = {k: (v[:, isl] if isinstance(v, np.ndarray) else v[isl]) for k, v in ifsA.items()}
        _, da = SM.run(p, wa, dz, south, init=states[s])
        _, di = SM.run(p, wi, dz, south, init=states[s])
        a, b = da[:, -1], di[:, -1]
        m = np.isfinite(b) & ((a >= 1) | (b >= 1))
        diffs.append(b[m] - a[m])
        depA.append(a[m])
        flips.append(((a >= 75) != (b >= 75))[m])
    d = np.concatenate(diffs)
    a = np.concatenate(depA)
    f = np.concatenate(flips)
    rel = np.abs(d) / np.maximum(a, 10)
    lines = [
        "# Gap fill check: ECMWF IFS against ERA5 on a past overlap", "",
        f"Overlap {start.date()} to {end.date()} ({days_cov} days), {len(cells)} cells of {len(A)} mountain-model areas. Built "
        f"{time.strftime('%Y-%m-%d %H:%M')} in {time.time() - t0:.0f} s.", "",
        "## Weather (IFS moved to the ERA5-Land cell height, against ERA5-Land temperature and ERA5 precipitation)", "",
        f"- Daily mean temperature: median bias {np.nanmedian(dT):+.2f} C, mean absolute difference {np.nanmean(np.abs(dT)):.2f} C, "
        f"median day-to-day correlation per cell {np.nanmedian(tcorr):.3f}.",
        f"- Precipitation: median ratio IFS / ERA5 over the overlap {np.nanmedian(ratio):.2f} (10th-90th percentile of cells "
        f"{np.nanpercentile(ratio, 10):.2f} to {np.nanpercentile(ratio, 90):.2f}); median daily correlation {np.nanmedian(corr):.2f}.", "",
        f"## Snow on the last day of a {args.gap}-day gap (IFS-driven minus ERA5-driven, from the same snowpack)", "",
        f"{len(starts)} start days every 7 days, {len(d):,} area-days with snow in either run.", "",
        f"- Median difference {np.median(d):+.1f} cm; median absolute {np.median(np.abs(d)):.1f} cm; 90th percentile absolute "
        f"{np.percentile(np.abs(d), 90):.1f} cm.",
        f"- Within 5 cm: {100 * np.mean(np.abs(d) <= 5):.0f}%; within 10% of the depth (or 1 cm under 10 cm): {100 * np.mean(rel <= 0.1):.0f}%.",
        f"- The 75 cm base flips (one run above, the other below) on {100 * f.mean():.1f}% of area-days.",
    ]
    (W / "gap_check.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
