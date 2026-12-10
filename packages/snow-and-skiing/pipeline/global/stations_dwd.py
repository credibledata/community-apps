"""DWD Zugspitze (station 05792, 2,956 m): daily snow depth SHK_TAG since 1901, precipitation, max/min temperature.

opendata.dwd.de, CC BY 4.0, credit Deutscher Wetterdienst. -999 is missing. The "akt" file for
this season carries no snow depth after Feb 2026 (manual snow measurement ended), so the series
ends there; the station is kept for its record, not for today.
"""
from __future__ import annotations

import io
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, fetch  # noqa: E402

BASE = "https://opendata.dwd.de/climate_environment/CDC/observations_germany/climate/daily/kl/"
STATIONS = {"05792": ("Zugspitze", 47.4210, 10.9848, 2956.0, True)}


def read_zip(b: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(b)) as z:
        name = next(n for n in z.namelist() if n.startswith("produkt_klima_tag"))
        df = pd.read_csv(z.open(name), sep=";", skipinitialspace=True, dtype=str)
    df.columns = [c.strip() for c in df.columns]
    return df


def build():
    d = RAW / "dwd"
    d.mkdir(parents=True, exist_ok=True)
    frames = []
    hist_index = fetch(BASE + "historical/").decode("latin-1")
    for sid in STATIONS:
        names = sorted(set(re.findall(rf"tageswerte_KL_{sid}_\d{{8}}_\d{{8}}_hist\.zip", hist_index)))
        parts = []
        for url, dest in ((BASE + "historical/" + names[-1], d / names[-1]), (BASE + f"recent/tageswerte_KL_{sid}_akt.zip", None)):
            if dest is not None and dest.exists():
                b = dest.read_bytes()
            else:
                b = fetch(url, dest)
            parts.append(read_zip(b))
        df = pd.concat(parts, ignore_index=True)
        num = lambda c: pd.to_numeric(df[c].str.strip(), errors="coerce").replace(-999, np.nan)  # noqa: E731
        out = pd.DataFrame({
            "station_id": f"dwd:{sid}",
            "date": pd.to_datetime(df["MESS_DATUM"].str.strip(), format="%Y%m%d"),
            "depth_cm": num("SHK_TAG"),
            "precip_mm": num("RSK"),
            "tmax_c": num("TXK"),
            "tmin_c": num("TNK"),
        })
        frames.append(out.drop_duplicates("date", keep="last"))
    daily = pd.concat(frames, ignore_index=True)
    stations = pd.DataFrame([
        {"source": "dwd", "station_id": f"dwd:{sid}", "name": n, "lat": la, "lon": lo, "elev_m": el, "country": "DE",
         "network": "DWD climate station", "is_hero": hero, "credit": "dwd"}
        for sid, (n, la, lo, el, hero) in STATIONS.items()
    ])
    return stations, daily
