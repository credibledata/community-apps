"""The daily refresh's sources, grouped by what fails together, and what each group feeds.

run.py holds a group when one of its steps fails, after one retry of a failed fetch, and goes on with the others.
build.py builds without a held group's files, and append.py keeps the stored version of every row a held group feeds,
writing for it neither a change nor a removal. A source that is down leaves its stations and areas as they were,
dated as they were, instead of stopping the run or reading as stations that left. More than MAX_HELD held groups
stops the run: that many failing at once points at the computer or its network, not at the sources.

SNOWLINE_HELD (set by run.py for build.py and append.py) names the held groups, comma-separated.
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

# fetch: steps that fetch it, run side by side; build: steps that build its tables from the fetch; stations: the
# `source` of its stations (a station_id is "<source>:<id>"); areas: the area driver's snow_source it feeds, besides
# "station" areas, which follow their station's source; tables: tables only it feeds; credits: its credit keys
GROUPS: dict[str, dict[str, list[str]]] = {
    "snotel": {"fetch": ["snotel"], "build": ["na_snotel"], "stations": ["snotel"], "credits": ["nrcs_awdb"]},
    "ghcnd": {"fetch": ["ghcnd", "eccc"], "build": ["na_ghcnd"], "stations": ["ghcnd", "eccc"], "credits": ["ghcnd", "eccc"]},
    "bc": {"fetch": ["bc"], "build": ["na_bc"], "stations": ["bc_pillow"], "credits": ["bc_rfc"]},
    "meteoswiss": {"fetch": ["meteoswiss"], "stations": ["meteoswiss"], "credits": ["meteoswiss"]},
    "slf": {"fetch": ["slf"], "stations": ["slf"], "credits": ["slf"]},
    "meteofrance": {"fetch": ["meteofrance"], "stations": ["meteofrance"], "credits": ["meteofrance"]},
    "geosphere": {"fetch": ["geosphere"], "stations": ["geosphere"], "credits": ["geosphere"]},
    "jma": {"fetch": ["jma"], "stations": ["jma"], "credits": ["jma"]},
    "snowgrid": {"fetch": ["snowgrid"], "stations": ["snowgrid"]},
    "ua": {"fetch": ["ua"], "areas": ["ua_swe"], "credits": ["ua_swe"]},
    "era5": {"fetch": ["era5"], "areas": ["era5_checked", "relative_only"], "credits": ["era5_land", "era5"]},
    "mountain": {"fetch": ["mountain"], "build": ["mountain_run"], "areas": ["mountain_model"], "credits": ["ecmwf_ifs"]},
    "ims": {"fetch": ["ims"], "tables": ["ims_now"], "credits": ["ims"]},
    "rutgers": {"fetch": ["rutgers"], "tables": ["nh_snow_week", "nh_snow_month"], "credits": ["rutgers"]},
}
MAX_HELD = len(GROUPS) // 3
STATION_TABLES = ("station_card", "elev_now", "station_curve", "hero_daily")
AREA_TABLES = ("area_now", "area_curve", "us_area_facts")
BLENDS = ("year_clock",)  # shares over every area: held whole while any group that feeds areas is held

_BY_STATION = {s: g for g, spec in GROUPS.items() for s in spec.get("stations", [])}
_BY_AREA = {a: g for g, spec in GROUPS.items() for a in spec.get("areas", [])}


def held() -> set[str]:
    return {g for g in os.environ.get("SNOWLINE_HELD", "").split(",") if g}


def held_tables(hold: set[str]) -> set[str]:
    """The tables a held group feeds whole: they keep every stored row."""
    out = {t for g in hold for t in GROUPS[g].get("tables", [])}
    if any(GROUPS[g].get("stations") or GROUPS[g].get("areas") for g in hold):
        out.update(BLENDS)
    return out


def held_credits(hold: set[str]) -> set[str]:
    return {k for g in hold for k in GROUPS[g].get("credits", [])}


def station_group(station_ids: pd.Series) -> pd.Series:
    return station_ids.astype(str).str.split(":", n=1).str[0].map(_BY_STATION)


def area_group(area_ids: pd.Series, driver: pd.DataFrame) -> pd.Series:
    """Each area's group, from the area driver: a station area follows its station's source."""
    g = np.where(driver["snow_source"] == "station", driver["station_source"].map(_BY_STATION),
                 driver["snow_source"].map(_BY_AREA))
    return area_ids.map(dict(zip(driver["area_id"], g)))


def held_rows(name: str, df: pd.DataFrame, hold: set[str], driver: pd.DataFrame) -> np.ndarray:
    """Per row of a table: True when a held group feeds it, so its stored version stays."""
    if not hold or not len(df):
        return np.zeros(len(df), dtype=bool)
    if name in STATION_TABLES:
        return station_group(df["station_id"]).isin(hold).to_numpy()
    if name in AREA_TABLES:
        return area_group(df["area_id"], driver).isin(hold).to_numpy()
    if name == "credits":
        return df["key"].isin(held_credits(hold)).to_numpy()
    return np.zeros(len(df), dtype=bool)
