"""Météo-France daily climate files ("autres paramètres"): snow depth at 06 h and fresh snow.

Keyless per-department files on data.gouv.fr's OVH mirror, Licence Ouverte 2.0 (Etalab): credit
Météo-France and the date of last update. Mountain departments only; stations at 800 m or higher
that measured snow depth. Values with quality code 2 (doubtful, under review) are dropped.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SEASON_FROM, fetch, log  # noqa: E402

BASE = "https://meteofrance.s3.sbg.io.cloud.ovh.net/data/synchro_ftp/BASE/QUOT/"
DEPTS = ["73", "74", "38", "05", "04", "06", "64", "65", "66", "09", "31", "25", "39", "01", "88", "68", "63", "15", "2A", "2B"]
PERIODS = ["avant-1949", "previous-1950-2024", "latest-2025-2026"]
MIN_ELEV = 800
USE = ["NUM_POSTE", "NOM_USUEL", "LAT", "LON", "ALTI", "AAAAMMJJ", "NEIGETOT06", "QNEIGETOT06", "HNEIGEF", "QHNEIGEF"]
HERO_IDS = {"74191406"}  # Avoriaz, 1,768 m
# Col de Porte (1,325 m, Chartreuse): the observatory series (1960-2023) and the Nivôse station at the
# same site (1991-now) are spliced into one hero series; the observatory value wins where both exist.
SPLICE = {"col_de_porte": (["38472003", "38472403"], "Col de Porte (observatory 1960-2023, then Nivôse)")}


def read_dept(dept: str, d: Path) -> pd.DataFrame:
    frames = []
    for per in (PERIODS[-1:] if SEASON_FROM else PERIODS):  # season only: the latest file holds it
        p = d / f"Q_{dept}_{per}_autres-parametres.csv.gz"
        stale = per.startswith("latest") and (not p.exists() or time.time() - p.stat().st_mtime > 6 * 3600)
        if not p.exists() or stale:
            fetch(f"{BASE}Q_{dept}_{per}_autres-parametres.csv.gz", p, ok404=True, timeout=600)
        if not p.exists():
            continue
        df = pd.read_csv(p, sep=";", usecols=lambda c: c in USE, dtype=str, compression="gzip")
        df = df[pd.to_numeric(df["ALTI"], errors="coerce") >= MIN_ELEV]
        df = df[df["NEIGETOT06"].notna() | df["HNEIGEF"].notna()]
        frames.append(df)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=USE)


def build():
    d = RAW / "meteofrance"
    d.mkdir(parents=True, exist_ok=True)
    frames = []
    for dept in DEPTS:
        df = read_dept(dept, d)
        log(f"meteofrance {dept}: {df['NUM_POSTE'].nunique()} stations, {len(df):,} rows")
        frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    out = pd.DataFrame({
        "station_id": "meteofrance:" + df["NUM_POSTE"],
        "date": pd.to_datetime(df["AAAAMMJJ"], format="%Y%m%d"),
        "depth_cm": pd.to_numeric(df["NEIGETOT06"], errors="coerce"),
        "snowfall_cm": pd.to_numeric(df["HNEIGEF"], errors="coerce"),
    })
    out.loc[df["QNEIGETOT06"].eq("2").to_numpy(), "depth_cm"] = np.nan
    out.loc[df["QHNEIGEF"].eq("2").to_numpy(), "snowfall_cm"] = np.nan
    out = out.drop_duplicates(["station_id", "date"], keep="last")
    extra = []
    for key, (ids, label) in SPLICE.items():
        parts = [out[out["station_id"] == f"meteofrance:{i}"] for i in ids]
        sp = pd.concat(parts, ignore_index=True)
        if sp.empty:
            continue
        sp = sp.groupby("date", as_index=False)[["depth_cm", "snowfall_cm"]].first()  # first non-null, in id order
        sp["station_id"] = f"meteofrance:{key}"
        out = pd.concat([out, sp], ignore_index=True)
        m0 = df[df["NUM_POSTE"] == ids[-1]].iloc[-1]
        extra.append({"source": "meteofrance", "station_id": f"meteofrance:{key}", "name": label, "lat": float(m0["LAT"]),
                      "lon": float(m0["LON"]), "elev_m": float(m0["ALTI"]), "country": "FR",
                      "network": "Météo-France climatological network (spliced)", "is_hero": True, "credit": "meteofrance"})
    # station metadata: the latest row per station (stations can move slightly over time)
    meta = df.drop_duplicates("NUM_POSTE", keep="last")
    names = meta["NOM_USUEL"].str.strip()
    stations = pd.DataFrame({
        "source": "meteofrance",
        "station_id": "meteofrance:" + meta["NUM_POSTE"],
        "name": names.str.title(),
        "lat": pd.to_numeric(meta["LAT"]),
        "lon": pd.to_numeric(meta["LON"]),
        "elev_m": pd.to_numeric(meta["ALTI"]),
        "country": "FR",
        "network": "Météo-France climatological network",
        "is_hero": meta["NUM_POSTE"].isin(HERO_IDS),
        "credit": "meteofrance",
    })
    stations = pd.concat([stations, pd.DataFrame(extra)], ignore_index=True)
    return stations, out
