"""SNOTEL: station list (AWDB REST) and full daily history per site (Report Generator CSV).

Values are "start of day" (midnight local standard time), the Report Generator default; the REST API's
date D equals the Report Generator's D+1. Each row also carries the NRCS 1991-2020 daily median.
--force refetches every site's full record; --since YYYY-MM-DD refetches only from that day and merges.
Output: data-local/raw/snotel/stations.json and raw/snotel/sites/<triplet>.parquet (one per site).
"""
from __future__ import annotations

import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

sys.path.insert(0, __import__("os").path.dirname(__file__))
from common import get, log, raw_dir  # noqa: E402

AWDB = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1"
RG = ("https://wcc.sc.egov.usda.gov/reportGenerator/view_csv/customSingleStationReport/daily/"
      "{trip}%7Cid=%22%22%7Cname/POR_BEGIN,POR_END/"
      "WTEQ::value,WTEQ::median_1991,SNWD::value,SNWD::median_1991,PRCP::value,TMAX::value,TMIN::value")
COLS = [
    ("Median Snow Water Equivalent", "swe_med_in"),
    ("Snow Water Equivalent", "swe_in"),
    ("Median Snow Depth", "depth_med_in"),
    ("Snow Depth", "depth_in"),
    ("Precipitation Increment", "prcp_in"),
    ("Air Temperature Maximum", "tmax_f"),
    ("Air Temperature Minimum", "tmin_f"),
]
OUT = raw_dir("snotel")
SITES = OUT / "sites"
SITES.mkdir(exist_ok=True)


def stations():
    for network in ("SNTL", "SNOW"):
        path = OUT / f"stations_{network}.json"
        if path.exists() and path.stat().st_size > 1000:
            continue
        r = get(f"{AWDB}/stations", params={"stationTriplets": f"*:*:{network}", "activeOnly": "false"}, timeout=300)
        path.write_text(r.text)
        log("stations", network, len(json.loads(r.text)))
    return json.loads((OUT / "stations_SNTL.json").read_text())


def parse(text: str, trip: str) -> pd.DataFrame:
    lines = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    if len(lines) < 2:  # no data at all: keep an empty file with the right columns so reruns skip it
        df = pd.DataFrame({"triplet": pd.Series(dtype="string"), "date": pd.Series(dtype="object")})
        for _, n in COLS:
            df[n] = pd.Series(dtype="float32")
        return df
    df = pd.read_csv(io.StringIO("\n".join(lines)))
    ren = {"Date": "date"}
    for c in df.columns:
        for key, name in COLS:
            if c.startswith(key) and name not in ren.values():
                ren[c] = name
                break
    df = df.rename(columns=ren)
    keep = ["date"] + [n for _, n in COLS if n in df.columns]
    df = df[keep].copy()
    for _, n in COLS:
        if n not in df.columns:
            df[n] = pd.NA
        df[n] = pd.to_numeric(df[n], errors="coerce").astype("float32")
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df.insert(0, "triplet", trip)
    return df[["triplet", "date"] + [n for _, n in COLS]]


def report(url: str, trip: str, tries: int = 4) -> pd.DataFrame:
    """One site's report as rows. The report generator now and then answers a page that is not the report; it is
    asked again, and the fetch fails naming the site and the answer when every try comes back that way."""
    for i in range(tries):
        text = get(url, timeout=300).text
        try:
            return parse(text, trip)
        except (KeyError, ValueError) as e:  # read_csv's ParserError is a ValueError
            err = RuntimeError(f"{trip}: the answer is not a report ({e}): {text[:200]!r}")
            log("snotel", trip, "the answer is not a report; asking again")
            time.sleep(5 * (i + 1))
    raise err


def fetch(trip: str, force=False, since: str | None = None):
    path = SITES / f"{trip.replace(':', '_')}.parquet"
    if since and path.exists():
        # incremental (tooling/refresh.sh): fetch from `since` to today and replace those days in the cached file
        import datetime as dt

        url = RG.format(trip=trip).replace("POR_BEGIN,POR_END", f"{since},{dt.date.today().isoformat()}")
        new = report(url, trip)
        old = pd.read_parquet(path)
        df = pd.concat([old[pd.to_datetime(old["date"]) < pd.Timestamp(since)], new], ignore_index=True) if len(old) else new
        tmp = path.with_name(path.name + ".tmp")
        df.to_parquet(tmp, index=False)
        tmp.replace(path)
        return trip, len(new)
    if path.exists() and not force:
        return trip, "cached"
    df = report(RG.format(trip=trip), trip)
    df.to_parquet(path, index=False)
    return trip, len(df)


def main():
    force = "--force" in sys.argv
    since = sys.argv[sys.argv.index("--since") + 1] if "--since" in sys.argv else None
    st = stations()
    trips = sorted(s["stationTriplet"] for s in st)
    log("SNOTEL sites", len(trips))
    done = 0
    with ThreadPoolExecutor(4) as ex:
        futs = [ex.submit(fetch, t, force, since) for t in trips]
        for f in as_completed(futs):
            try:
                t, n = f.result()
            except Exception as e:  # keep going; a rerun picks up the missing sites
                log("FAILED", e)
                continue
            done += 1
            if done % 50 == 0:
                log(done, "of", len(trips), t, n)
    log("done", done)


if __name__ == "__main__":
    main()
