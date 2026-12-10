"""Held-out scores of the mountain model against the raw ERA5-Land cell, and the gate (Girish, decision F1).

Scores per station (tune.py, every station scored by parameters tuned on the other half):
  peak       median season peak, model or raw cell minus station (depth stations only for the raw cell)
  base days  median days a season with 30 cm of depth (100 mm of snow water at pillows), source minus station
  p_base     mean absolute error of the weekly chance of a 75 cm base (200 mm at pillows), weeks 13-43
  rank       Spearman correlation, over past dates, of "today's percentile" against the 1991-2020 normal
The model beats the raw cell in a group of stations when it has the smaller median |peak error|, the smaller median
|base-day error|, the smaller mean p_base error, and a median rank correlation no more than 0.05 below the raw cell's.
A region needs MIN_N held-out stations for its own verdict.

Gate for a model area: its gate region's verdict where the region has MIN_N or more held-out stations ("checked on
stations in its region"); else the global verdict and the verdict of its climate class must both pass ("no station
nearby to check it"). Where the gate fails the area is "relative only".
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_N = 3


def per_station(held: pd.DataFrame) -> pd.DataFrame:
    h = held.copy()
    for t in ("model", "raw"):
        h[f"peak_err_{t}"] = h[f"peak_{t}"] - h["peak_obs"]
        h[f"bd_err_{t}"] = h[f"base_days_{t}"] - h["base_days_obs"]
    return h


def summarise(g: pd.DataFrame) -> dict:
    d = g[g["measure"] == "depth"]
    out = {
        "n": len(g), "n_depth": len(d),
        "peak_abs_model": np.nanmedian(np.abs(d["peak_err_model"])) if len(d) else np.nan,
        "peak_abs_raw": np.nanmedian(np.abs(d["peak_err_raw"])) if len(d) else np.nan,
        "peak_bias_model": np.nanmedian(d["peak_err_model"]) if len(d) else np.nan,
        "peak_bias_raw": np.nanmedian(d["peak_err_raw"]) if len(d) else np.nan,
        "bd_abs_model": np.nanmedian(np.abs(g["bd_err_model"])), "bd_abs_raw": np.nanmedian(np.abs(g["bd_err_raw"])),
        "bd_bias_model": np.nanmedian(g["bd_err_model"]), "bd_bias_raw": np.nanmedian(g["bd_err_raw"]),
        "p_base_model": np.nanmean(g["p_base_mae_model"]), "p_base_raw": np.nanmean(g["p_base_mae_raw"]),
        "rho_model": np.nanmedian(g["pct_rho_model"]), "rho_raw": np.nanmedian(g["pct_rho_raw"]),
    }
    peak_ok = (out["n_depth"] == 0) or (out["peak_abs_model"] < out["peak_abs_raw"])
    out["beats_raw"] = bool(
        peak_ok and out["bd_abs_model"] < out["bd_abs_raw"] and out["p_base_model"] < out["p_base_raw"]
        and out["rho_model"] >= out["rho_raw"] - 0.05)
    return out


def table(held: pd.DataFrame):
    h = per_station(held)
    rows = [{"group": "global", "key": "all", **summarise(h)}]
    for c, g in h.groupby("climate_class"):
        rows.append({"group": "climate_class", "key": c, **summarise(g)})
    for r, g in h.groupby("gate_region"):
        rows.append({"group": "gate_region", "key": r, **summarise(g)})
    for (r, c), g in h.groupby(["gate_region", "climate_class"]):
        rows.append({"group": "region_class", "key": f"{r} / {c}", **summarise(g)})
    for s, g in h.groupby("source"):
        rows.append({"group": "source", "key": s, **summarise(g)})
    return pd.DataFrame(rows)


def decide(areas: pd.DataFrame, tab: pd.DataFrame) -> pd.DataFrame:
    """areas: gate_region, climate_class. Adds snow_path, gate_basis, checked_note."""
    reg = tab[tab["group"] == "gate_region"].set_index("key")
    cls = tab[tab["group"] == "climate_class"].set_index("key")
    glob = bool(tab[tab["group"] == "global"]["beats_raw"].iloc[0])
    paths, basis, notes = [], [], []
    for r, c in zip(areas["gate_region"], areas["climate_class"]):
        if r in reg.index and reg.at[r, "n"] >= MIN_N:
            ok = bool(reg.at[r, "beats_raw"])
            basis.append("region")
            notes.append(None)
        else:
            ok = glob and (c in cls.index) and bool(cls.at[c, "beats_raw"])
            basis.append("global_and_class")
            notes.append("no station nearby to check it")
        paths.append("mountain_model" if ok else "relative_only")
    a = areas.copy()
    a["snow_path"], a["gate_basis"], a["checked_note"] = paths, basis, notes
    return a


def fmt(v, nd=0):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "-"
    return f"{v:.{nd}f}"


def markdown(tab: pd.DataFrame, params: dict, folds: dict, area_counts: pd.DataFrame, extra: str = "") -> str:
    lines = ["# Mountain snow model: held-out scores against the raw ERA5-Land cell", "",
             "Every station is scored by parameters tuned on the other half of the stations (two folds, split by region).",
             "Errors are the source minus the station. Peak: median season peak, cm of depth (depth stations only: the raw",
             "cell has no snow water). Base days: median days a season with 30 cm of depth (100 mm of snow water at pillows).",
             "p_base: mean absolute error of the weekly chance of a 75 cm base (200 mm at pillows), in points (0-100).",
             "Rank: median Spearman correlation of the date's percentile against its 1991-2020 normal. Better = smaller",
             f"error, higher rank. Beats = smaller peak, base-day and p_base errors and rank no more than 0.05 lower.",
             f"A region needs {MIN_N} or more held-out stations for its own verdict.", "",
             "## Parameters", "", "| Parameter | App (all stations) | Fold A | Fold B |", "|---|---|---|---|"]
    for k, v in params.items():
        fa = folds.get("0", {}).get("params", {}).get(k)
        fb = folds.get("1", {}).get("params", {}).get(k)
        lines.append(f"| {k} | {v:.3g} | {fa:.3g} | {fb:.3g} |" if fa is not None else f"| {k} | {v:.3g} | - | - |")
    lines += [""]
    hdr = ("| {g} | n | n depth | peak abs err model / raw (cm) | peak bias model / raw | base days abs err model / raw | "
           "base days bias model / raw | p_base err model / raw | rank model / raw | beats raw |")
    for grp, title in (("global", "All held-out stations"), ("climate_class", "By climate class"),
                       ("gate_region", "By gate region"), ("source", "By station network"),
                       ("region_class", "By region and climate class")):
        t = tab[tab["group"] == grp]
        lines += [f"## {title}", "", hdr.format(g="Group"), "|" + "---|" * 10]
        for _, r in t.iterrows():
            lines.append(
                f"| {r['key']} | {r['n']} | {r['n_depth']} | {fmt(r['peak_abs_model'])} / {fmt(r['peak_abs_raw'])} | "
                f"{fmt(r['peak_bias_model'])} / {fmt(r['peak_bias_raw'])} | {fmt(r['bd_abs_model'])} / {fmt(r['bd_abs_raw'])} | "
                f"{fmt(r['bd_bias_model'])} / {fmt(r['bd_bias_raw'])} | {fmt(100 * r['p_base_model'], 1)} / {fmt(100 * r['p_base_raw'], 1)} | "
                f"{fmt(r['rho_model'], 2)} / {fmt(r['rho_raw'], 2)} | {'yes' if r['beats_raw'] else 'no'} |")
        lines.append("")
    if area_counts is not None:
        lines += ["## The gate for model areas", "", "| Gate region | Model areas | Mountain model | Relative only | Basis |", "|---|---|---|---|---|"]
        for _, r in area_counts.iterrows():
            lines.append(f"| {r['gate_region']} | {r['n']} | {r['model']} | {r['relative']} | {r['basis']} |")
        lines.append("")
    if extra:
        lines += [extra, ""]
    return "\n".join(lines)
