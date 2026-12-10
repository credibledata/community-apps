"""Stage 1: one row per ski area worth showing, from OpenSkiMap ski_areas.geojson.

Kept: operating areas with downhill skiing, plus lost areas (abandoned or disused, not nordic only), each with a
name and at least one real source (an OSM object or a Skimap.org record). Dropped: OpenSkiMap's generated clusters
(no name, no source), nordic-only areas, proposed and never-opened areas.

Writes data-local/work/ski/areas_base.parquet and, with --publish, a first data-local/tables/ski_areas.parquet.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir; our own modules only

from common import OSM, WORK, duck, era5_cell, write_parquet
from regions import ski_region

LIFT_GROUP = {
    "chair_lift": "chair", "gondola": "gondola", "cable_car": "cable_car", "mixed_lift": "gondola",
    "funicular": "train", "railway": "train",
    "t-bar": "surface", "j-bar": "surface", "platter": "surface", "drag_lift": "surface", "rope_tow": "surface",
    "magic_carpet": "carpet",
}


def stats_minmax(stats):
    """Base and summit from downhill runs and lifts only (overall min/max also counts nordic trails)."""
    lows, highs = [], []
    runs = ((stats.get("runs") or {}).get("byActivity") or {}).get("downhill") or {}
    for v in (runs.get("byDifficulty") or {}).values():
        if v.get("minElevation") is not None:
            lows.append(v["minElevation"])
        if v.get("maxElevation") is not None:
            highs.append(v["maxElevation"])
    lifts = stats.get("lifts") or {}
    if lifts.get("minElevation") is not None:
        lows.append(lifts["minElevation"])
    if lifts.get("maxElevation") is not None:
        highs.append(lifts["maxElevation"])
    if not lows or not highs:
        return stats.get("minElevation"), stats.get("maxElevation")
    return min(lows), max(highs)


def run_countries():
    """Share of each area's runs by country. Border areas list several places, and the first one is not always
    where the skiing is (Cerna Hora-Pec lists Poland first, with no runs there)."""
    con = duck()
    rows = con.execute(f"""
        WITH r AS (SELECT unnest(string_split(ski_area_ids, ';')) AS area_id, countries
                   FROM read_csv('{OSM}/runs.csv', all_varchar=true) WHERE ski_area_ids IS NOT NULL AND countries IS NOT NULL)
        SELECT area_id, countries, count(*) / sum(count(*)) OVER (PARTITION BY area_id) FROM r GROUP BY 1, 2""").fetchall()
    out = {}
    for area_id, country, share in rows:
        out.setdefault(area_id, {})[country] = share
    return out


def main():
    meta = json.load(open(OSM / "metadata.json"))
    main_country = run_countries()
    fs = json.load(open(OSM / "ski_areas.geojson"))["features"]
    rows = []
    for f in fs:
        p = f["properties"]
        acts = p.get("activities") or []
        status = p.get("status")
        if not p.get("name") or not p.get("sources"):
            continue  # generated clusters
        is_lost = status in ("abandoned", "disused")
        if status == "operating":
            if "downhill" not in acts:
                continue
        elif is_lost:
            if acts == ["nordic"]:
                continue
        else:
            continue
        pl = p.get("places") or []
        first = pl[0] if pl else {}
        # keep the first place unless under a quarter of the area's runs lie there; then take the country with most
        shares = main_country.get(p["id"]) or {}
        first_name = ((first.get("localized") or {}).get("en") or {}).get("country")
        want = None
        if shares and shares.get(first_name, 0) < 0.25:
            want = max(shares, key=shares.get)
        for place in pl:
            if want and ((place.get("localized") or {}).get("en") or {}).get("country") == want:
                first = place
                break
        en = (first.get("localized") or {}).get("en") or {}
        lon, lat = (p.get("viewportHint") or {}).get("center") or (None, None)
        if lat is None and f["geometry"]["type"] == "Point":
            lon, lat = f["geometry"]["coordinates"][:2]
        st = p.get("statistics") or {}
        base, summit = stats_minmax(st)
        srcs = p.get("sources") or []
        country = first.get("iso3166_1Alpha2")
        rows.append({
            "area_id": p["id"],
            "name": p["name"],
            "status": status,
            "is_lost": is_lost,
            "country": country,
            "country_name": en.get("country"),
            "admin_region": en.get("region"),
            "admin_code": first.get("iso3166_2"),
            "locality": en.get("locality"),
            "countries_all": ",".join(sorted({x.get("iso3166_1Alpha2") for x in pl if x.get("iso3166_1Alpha2")})) or None,
            "ski_region": ski_region(country, first.get("iso3166_2"), lat, lon),
            "hemisphere": None if lat is None else ("south" if lat < 0 else "north"),
            "lat": lat,
            "lon": lon,
            "base_m": round(base, 1) if base is not None else None,
            "summit_m": round(summit, 1) if summit is not None else None,
            "elevation_source": "osm" if base is not None else None,
            "convention": p.get("runConvention"),
            "activities": ",".join(acts) or None,
            "geometry_type": f["geometry"]["type"],
            "source_osm": next((s["id"] for s in srcs if s["type"] == "openstreetmap"), None),
            "source_skimap": next((str(s["id"]) for s in srcs if s["type"] == "skimap.org"), None),
            "skimap_only": all(s["type"] == "skimap.org" for s in srcs),
            "wikidata": p.get("wikidataID"),
            "website": (p.get("websites") or [None])[0],
            "openskimap_url": f"https://openskimap.org/?obj={p['id']}",
        })
    df = pd.DataFrame(rows)
    df["vertical_m"] = (df["summit_m"] - df["base_m"]).round(1)
    df["era5_cell"] = [era5_cell(a, b) for a, b in zip(df["lat"], df["lon"])]
    df["osm_data_as_of"] = meta["source"]["openStreetMap"]["dataTimestamp"][:10]
    df.to_parquet(WORK / "areas_base.parquet", index=False)
    print(f"areas_base: {len(df):,} rows; operating {(~df.is_lost).sum():,}, lost {df.is_lost.sum():,}")
    if "--publish" in sys.argv:
        write_parquet(df, "ski_areas")


if __name__ == "__main__":
    main()
