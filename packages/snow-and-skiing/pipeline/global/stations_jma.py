"""Japan Meteorological Agency: daily snowfall and deepest snow of the day at ski-town stations.

Source: the JMA "etrn" past-weather tables (keyless HTML), one page per station and month, fetched
at most one request a second. Licence: Public Data License v1.0 (compatible with CC BY 4.0);
credit "Source: Japan Meteorological Agency website", data processed for Snowline.
Only October to May is fetched. Quality marks: ")" (quasi-normal) is kept; "]" (incomplete), "#"
(suspect), "///" and "x" (not observed) become null; "--" (phenomenon absent) becomes 0.
Note: JMA's daily depth is the deepest snow of the day (最深積雪), not a 06:00 reading.
Pages are cached under data-local/raw/jma/<block>/; past months are not fetched again.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SEASON_FROM, fetch, log, today  # noqa: E402

VIEW = "https://www.data.jma.go.jp/stats/etrn/view/"
MONTHS = (10, 11, 12, 1, 2, 3, 4, 5)
# key: (kind, prec_no, block_no, name, lat, lon, elev, first season to fetch, hero, ski town)
STATIONS = [
    ("s", 16, "47433", "Kutchan", 42 + 54.0 / 60, 140 + 45.4 / 60, 176.1, 1944, True, "Niseko"),
    ("a", 16, "0060", "Kimobetsu", 42 + 47.6 / 60, 140 + 56.9 / 60, 264, None, False, "Rusutsu"),
    ("a", 12, "0021", "Furano", 43 + 20.0 / 60, 142 + 24.0 / 60, 174, None, False, "Furano"),
    ("s", 12, "47407", "Asahikawa", 43 + 45.4 / 60, 142 + 22.3 / 60, 119.6, 1950, False, "Asahikawa (Kamui, Asahidake)"),
    ("s", 14, "47412", "Sapporo", 43 + 3.6 / 60, 141 + 19.7 / 60, 17.2, 1950, False, "Sapporo (Teine)"),
    ("a", 31, "1079", "Sukayu", 40 + 38.9 / 60, 140 + 50.9 / 60, 890, None, False, "Hakkoda"),
    ("a", 48, "0396", "Hakuba", 36 + 41.9 / 60, 137 + 51.7 / 60, 703, None, True, "Hakuba"),
    ("a", 48, "0393", "Nozawa Onsen", 36 + 54.7 / 60, 138 + 26.5 / 60, 576, None, False, "Nozawa Onsen"),
    ("a", 48, "0992", "Sugadaira", 36 + 31.9 / 60, 138 + 19.5 / 60, 1253, None, False, "Sugadaira"),
    ("a", 54, "0998", "Sekiyama", 36 + 56.0 / 60, 138 + 13.3 / 60, 350, None, False, "Myoko"),
    ("a", 54, "0544", "Yuzawa", 36 + 56.5 / 60, 138 + 48.6 / 60, 340, None, False, "Yuzawa"),
]
ROW = re.compile(r'<tr class="mtx"[^>]*>(.*?)</tr>', re.S)
CELL = re.compile(r"<td[^>]*>(.*?)</td>", re.S)
TAG = re.compile(r"<[^>]+>")


def clean(v: str):
    v = TAG.sub("", v).replace("&nbsp;", "").strip()
    if v in ("", "///", "×", "x", "#"):
        return np.nan
    if v == "--":
        return 0.0
    if v.endswith("]") or v.endswith("#"):
        return np.nan
    v = v.rstrip(")").strip()
    try:
        return float(v)
    except ValueError:
        return np.nan


def page(kind, prec, block, year, month, force=False):
    d = RAW / "jma" / block
    p = d / f"{year}{month:02d}.html"
    if p.exists() and not force:
        return p.read_text(encoding="utf-8", errors="replace")
    url = f"{VIEW}daily_{kind}1.php?prec_no={prec}&block_no={block}&year={year}&month={month}&day=&view=p1"
    b = fetch(url, p, min_interval=1.0)
    return b.decode("utf-8", "replace")


def first_snow_year(prec, block):
    p = RAW / "jma" / block / "annual.html"
    url = f"{VIEW}annually_a.php?prec_no={prec}&block_no={block}&year=&month=&day=&view=p1"
    h = fetch(url, p, min_interval=1.0).decode("utf-8", "replace")
    for r in ROW.findall(h):
        cells = [TAG.sub("", c).strip() for c in CELL.findall(r)]
        if len(cells) > 3 and cells[0].isdigit() and np.isfinite(clean(cells[-1])):
            return int(cells[0]) - 1  # cold-season year N is the winter ending in N
    return 1980


def parse(h, kind, year, month):
    rows = []
    for r in ROW.findall(h):
        cells = CELL.findall(r)
        if not cells:
            continue
        day = TAG.sub("", cells[0]).strip()
        if not day.isdigit():
            continue
        if kind == "s":
            sf, dp = clean(cells[-4]), clean(cells[-3])  # last two are the day/night weather text
        else:
            sf, dp = clean(cells[-2]), clean(cells[-1])
        rows.append((pd.Timestamp(year, month, int(day)), dp, sf))
    return rows


def build():
    t = today()
    frames = []
    stations = []
    for kind, prec, block, name, lat, lon, elev, first, hero, town in STATIONS:
        if SEASON_FROM:  # season only
            first = int(pd.Timestamp(SEASON_FROM).year)
        elif first is None:
            first = first_snow_year(prec, block)
        rows = []
        for season in range(first, t.year + 1):
            for m in MONTHS:
                y = season if m >= 8 else season + 1
                if pd.Timestamp(y, m, 1) > t:
                    continue
                recent = (t - pd.Timestamp(y, m, 1)).days < 45  # this month and last: refresh
                h = page(kind, prec, block, y, m, force=recent)
                rows.extend(parse(h, kind, y, m))
        df = pd.DataFrame(rows, columns=["date", "depth_cm", "snowfall_cm"])
        df = df[df["date"] < t]  # today's row is partial
        df["station_id"] = f"jma:{block}"
        frames.append(df)
        stations.append({"source": "jma", "station_id": f"jma:{block}", "name": f"{name} (for {town})" if town != name else name,
                         "lat": round(lat, 4), "lon": round(lon, 4), "elev_m": float(elev), "country": "JP",
                         "network": "JMA surface station" if kind == "s" else "JMA AMeDAS", "is_hero": hero, "credit": "jma"})
        log(f"jma {name}: {len(df):,} days from {first}")
    return pd.DataFrame(stations), pd.concat(frames, ignore_index=True)
