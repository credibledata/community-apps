"""NRCS snow courses (AWDB network SNOW): every survey with its collection date, SWE and depth.

The AWDB SEMIMONTHLY series carries the actual survey date. The "1 April" survey is the one dated
closest to 1 April between 16 March and 20 April. Writes raw/courses/surveys.parquet.
"""
from __future__ import annotations

import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(__file__))
from common import TODAY, get, log, raw_dir  # noqa: E402

AWDB = "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1"
OUT = raw_dir("courses")


def main():
    st = json.loads((raw_dir("snotel") / "stations_SNOW.json").read_text())
    states = sorted({s["stateCode"] for s in st})
    rows = []
    for state in states:
        for el in ("WTEQ", "SNWD"):
            r = get(f"{AWDB}/data", params={"stationTriplets": f"*:{state}:SNOW", "elements": el, "duration": "SEMIMONTHLY",
                                            "beginDate": "1900-01-01", "endDate": TODAY.isoformat()}, timeout=600)
            data = json.loads(r.text)
            n = 0
            for stn in data:
                for d in stn.get("data", []):
                    for v in d.get("values", []):
                        if v.get("value") is None or not v.get("collectionDate"):
                            continue
                        rows.append((stn["stationTriplet"], el, v["collectionDate"][:10], v["year"], v["month"], v.get("monthPart"), v["value"]))
                        n += 1
            log(state, el, len(data), "courses", n, "values")
    df = pd.DataFrame(rows, columns=["triplet", "element", "date", "year", "month", "month_part", "value_in"])
    df["date"] = pd.to_datetime(df["date"]).dt.date
    df.to_parquet(OUT / "surveys.parquet", index=False)
    log("surveys", len(df))


if __name__ == "__main__":
    main()
