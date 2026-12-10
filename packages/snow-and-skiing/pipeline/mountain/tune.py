"""Tune the mountain snow model on check stations, score it on held-out stations against the raw ERA5-Land cell.

Two-fold cross-validation: stations split into halves A and B, stratified by gate region (targets.py). Tune on A,
score B; tune on B, score A; so every station is scored by parameters that never saw it. The parameters the app
uses are then tuned on all stations (the folds show how stable they are).

Loss (per station, weighted 1/sqrt(stations in its gate region) so North America does not drown the rest):
  weekly base-chance error (mean absolute, weeks 13-43) + 0.25 x |ln((model peak + 10) / (station peak + 10))|
  + |base-day error| / 120.
The model is compared in the station's own measure (depth, or snow water at pillows), at the station's height.

Writes data-local/work/mountain/: params.json, station_scores.parquet, scores_region.parquet, score_report.md (by
report.py). Usage: tune.py [--maxfev 300] [--skip-folds]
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


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


class Data:
    def __init__(self):
        import duckdb

        con = TG._con()
        self.end = SM.met_last_day(duckdb.connect())
        self.st = TG.stations(con)
        cells = sorted(self.st["era5_cell"].unique())
        met = SM.load_met(cells, self.end)
        row = {c: i for i, c in enumerate(cells)}
        r = self.st["era5_cell"].map(row).to_numpy()
        self.met = {k: (v[r] if isinstance(v, np.ndarray) else v) for k, v in met.items()}
        self.st["cell_elev_m"] = SM.cell_heights(list(self.st["era5_cell"]))
        self.dz = (self.st["target_m"] - self.st["cell_elev_m"]).to_numpy()
        self.south = self.st["south"].to_numpy()
        self.st["climate_class"] = TG.climate_class(self.met, self.dz)
        self.cal = SM.Calendar(self.met["dates"])
        obs = TG.observations(self.st, self.end, con)
        self.M_obs = self.cal.matrix(obs, self.south)
        self.comp = SM.complete_seasons(self.M_obs, self.south)
        raw = TG.raw_cell(list(self.st["era5_cell"]), self.end, con)
        self.M_raw = self.cal.matrix(raw, self.south)
        swe = (self.st["measure"] == "swe").to_numpy()
        self.swe = swe
        # [obs threshold, source threshold]: the raw cell is depth everywhere, as the app reads it
        self.base_model = np.stack([np.where(swe, 200.0, 75.0)] * 2, axis=1)
        self.deep_model = np.stack([np.where(swe, 100.0, 30.0)] * 2, axis=1)
        self.base_raw = np.stack([np.where(swe, 200.0, 75.0), np.full(len(swe), 75.0)], axis=1)
        self.deep_raw = np.stack([np.where(swe, 100.0, 30.0), np.full(len(swe), 30.0)], axis=1)
        n_reg = self.st.groupby("gate_region")["station_id"].transform("count").to_numpy()
        self.w = 1 / np.sqrt(n_reg)
        self.usable = self.comp.sum(axis=1) >= 5
        log(f"{len(self.st)} stations ({self.usable.sum()} with 5+ complete seasons since 1991), {len(cells)} cells, "
            f"met {self.met['dates'][0].date()} to {self.end.date()}")

    def model_matrix(self, p: SM.Params, rows):
        swe, dep = SM.run(p, self.met, self.dz[rows], self.south[rows], rows=rows)
        X = np.where(self.swe[rows][:, None], swe, dep)
        return self.cal.matrix(X, self.south[rows])


def fast_scores(M_obs, M_src, comp, base_thr, deep_thr):
    """Vectorised peak, base days and weekly base chance (the tuning loss needs no rank correlation)."""
    K, NS, _ = M_obs.shape
    seasons = np.arange(SM.FIRST_SEASON, SM.LAST_SEASON + 1)
    cm = comp[:, :, None]
    O = np.where(cm, M_obs, np.nan)
    X = np.where(np.isnan(O), np.nan, M_src)
    with np.errstate(all="ignore"):
        pk_o = np.nanmedian(np.where(comp, np.nanmax(O, axis=2), np.nan), axis=1)
        pk_x = np.nanmedian(np.where(comp, np.nanmax(X, axis=2), np.nan), axis=1)
        norm = comp & ((seasons >= 1991) & (seasons <= 2020))[None, :]
        use = np.where((norm.sum(axis=1) >= 10)[:, None], norm, comp)
        bd_o = np.nanmedian(np.where(use, (np.nan_to_num(O, nan=-1) >= deep_thr[:, 0, None, None]).sum(axis=2), np.nan), axis=1)
        bd_x = np.nanmedian(np.where(use, (np.nan_to_num(X, nan=-1) >= deep_thr[:, 1, None, None]).sum(axis=2), np.nan), axis=1)
        io = np.where(np.isnan(O), np.nan, (O >= base_thr[:, 0, None, None]).astype(np.float32))[:, :, :364]
        ix = np.where(np.isnan(X), np.nan, (X >= base_thr[:, 1, None, None]).astype(np.float32))[:, :, :364]
        po = np.nanmean(io.reshape(K, NS, 52, 7), axis=(1, 3))[:, SM.WEEKS]
        px = np.nanmean(ix.reshape(K, NS, 52, 7), axis=(1, 3))[:, SM.WEEKS]
        pmae = np.nanmean(np.abs(po - px), axis=1)
    return pk_o, pk_x, bd_o, bd_x, pmae


def loss_of(D: Data, p: SM.Params, rows):
    X = D.model_matrix(p, rows)
    pk_o, pk_x, bd_o, bd_x, pmae = fast_scores(D.M_obs[rows], X, D.comp[rows], D.base_model[rows], D.deep_model[rows])
    l = pmae + 0.25 * np.abs(np.log((pk_x + 10) / (pk_o + 10))) + np.abs(bd_x - bd_o) / 120
    w = D.w[rows]
    ok = np.isfinite(l)
    return float(np.sum(l[ok] * w[ok]) / np.sum(w[ok]))


def fit(D: Data, rows, start: SM.Params, maxfev: int, tag: str):
    from scipy.optimize import minimize

    names = SM.TUNED
    lo = np.array([SM.BOUNDS[n][0] for n in names])
    hi = np.array([SM.BOUNDS[n][1] for n in names])
    x0 = (np.array([getattr(start, n) for n in names]) - lo) / (hi - lo)
    calls = [0]
    best = [np.inf, None]

    def params_of(u):
        p = SM.Params(**start.as_dict())
        for n, v in zip(names, lo + np.clip(u, 0, 1) * (hi - lo)):
            setattr(p, n, float(v))
        return p

    def f(u):
        p = params_of(u)
        val = loss_of(D, p, rows)
        calls[0] += 1
        if val < best[0]:
            best[0], best[1] = val, p
            log(f"{tag} eval {calls[0]}: loss {val:.4f} " + ", ".join(f"{n}={getattr(p, n):.3g}" for n in names))
        return val

    minimize(f, x0, method="Powell", bounds=[(0, 1)] * len(names), options={"maxfev": maxfev, "xtol": 0.01, "ftol": 1e-4})
    return best[1], best[0]


def full_scores(D: Data, X_model, rows):
    m = SM.scores(D.M_obs[rows], X_model, D.comp[rows], D.base_model[rows], D.deep_model[rows])
    r = SM.scores(D.M_obs[rows], D.M_raw[rows], D.comp[rows], D.base_raw[rows], D.deep_raw[rows])
    out = D.st.loc[rows, ["station_id", "name", "source", "measure", "elev_m", "cell_elev_m", "era5_cell", "gate_region",
                          "climate_class", "fold"]].reset_index(drop=True)
    out["dz_m"] = D.dz[rows]
    out["n_seasons"] = m["n_seasons"].to_numpy()
    for c in ("peak_obs", "base_days_obs"):
        out[c] = m[c].to_numpy()
    for tag, s in (("model", m), ("raw", r)):
        out[f"peak_{tag}"] = s["peak_src"].to_numpy()
        out[f"base_days_{tag}"] = s["base_days_src"].to_numpy()
        out[f"p_base_mae_{tag}"] = s["p_base_mae"].to_numpy()
        out[f"pct_rho_{tag}"] = s["pct_rho"].to_numpy()
    # the raw cell is depth: its peak is not comparable with a pillow's snow water
    out.loc[out["measure"] == "swe", "peak_raw"] = np.nan
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--maxfev", type=int, default=300)
    ap.add_argument("--skip-folds", action="store_true")
    args = ap.parse_args()
    t0 = time.time()
    D = Data()
    out_dir = SM.WORK
    folds = {}
    start = SM.Params()
    log("defaults loss (all):", round(loss_of(D, start, np.where(D.usable)[0]), 4))
    held = []
    if not args.skip_folds:
        for f in (0, 1):
            rows = np.where(D.usable & (D.st["fold"].to_numpy() == f))[0]
            p, l = fit(D, rows, start, args.maxfev, f"fold{f}")
            folds[f] = (p, l)
            other = np.where(D.usable & (D.st["fold"].to_numpy() != f))[0]
            X = D.model_matrix(p, other)
            sc = full_scores(D, X, other)
            sc["tuned_on_fold"] = f
            held.append(sc)
            log(f"fold {f}: tuned on {len(rows)}, scored {len(other)}")
        held = pd.concat(held, ignore_index=True)
        held.to_parquet(out_dir / "station_scores.parquet")
    p0 = SM.Params(**{k: float(np.mean([folds[f][0].as_dict()[k] for f in folds])) for k in SM.Params().as_dict()}) if folds else start
    rows = np.where(D.usable)[0]
    p_all, l_all = fit(D, rows, p0, max(80, args.maxfev // 2), "all")
    X = D.model_matrix(p_all, rows)
    insample = full_scores(D, X, rows)
    insample.to_parquet(out_dir / "station_scores_all_params.parquet")
    js = {"params": p_all.as_dict(), "loss_all": l_all, "met_end": str(D.end.date()),
          "folds": {str(f): {"params": folds[f][0].as_dict(), "loss": folds[f][1]} for f in folds},
          "n_stations": int(len(rows)), "seconds": round(time.time() - t0)}
    (out_dir / "params.json").write_text(json.dumps(js, indent=2))
    log("done", json.dumps(js["params"]))


if __name__ == "__main__":
    main()
