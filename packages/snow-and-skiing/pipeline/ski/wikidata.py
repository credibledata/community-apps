"""Wikidata link table (CC0). One SPARQL query a day, cached under data-local/raw/wikidata/<date>/.

Joins to ski areas by OpenSkiMap's own wikidataID first, then by Skimap.org id (Wikidata P6400).
Writes tables/wikidata_links.parquet. Links only: Wikidata's numbers for ski resorts are too sparse to use.
"""
import datetime as dt
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir; our own modules only
from common import RAW, WORK, write_parquet  # noqa: E402

QUERY = """
SELECT ?item ?itemLabel ?skimap ?website ?image ?article ?inception ?opening WHERE {
  ?item wdt:P31/wdt:P279* wd:Q130003 .
  OPTIONAL { ?item wdt:P6400 ?skimap }
  OPTIONAL { ?item wdt:P856 ?website }
  OPTIONAL { ?item wdt:P18 ?image }
  OPTIONAL { ?item wdt:P571 ?inception }
  OPTIONAL { ?item wdt:P1619 ?opening }
  OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,de,fr,it,ja,mul". }
}
"""


def fetch():
    d = RAW / "wikidata" / dt.date.today().isoformat()
    d.mkdir(parents=True, exist_ok=True)
    out = d / "ski_resorts.csv"
    if out.exists() and out.stat().st_size > 0:
        return out
    for attempt in range(5):
        r = requests.get("https://query.wikidata.org/sparql", params={"query": QUERY},
                         headers={"Accept": "text/csv", "User-Agent": "snowline-community-app/0.1 (local research build)"},
                         timeout=120)
        if r.status_code == 200:
            out.write_bytes(r.content)
            return out
        time.sleep(5 * 2 ** attempt)
    raise SystemExit(f"wikidata failed: {r.status_code}")


def year(s):
    s = s.dropna().astype(str).str.extract(r"^(-?\d{4})")[0].dropna()
    return int(s.min()) if len(s) else None


def main():
    raw = pd.read_csv(fetch(), dtype=str)
    raw["qid"] = raw["item"].str.rsplit("/", n=1).str[-1]
    g = raw.groupby("qid")
    wd = pd.DataFrame({
        "label": g["itemLabel"].first(),
        "skimap_ids": g["skimap"].agg(lambda s: sorted(set(s.dropna()))),
        "website": g["website"].first(),
        "image": g["image"].first(),
        "wikipedia_en": g["article"].first(),
        "inception_year": g["inception"].agg(year),
        "opening_year": g["opening"].agg(year),
    }).reset_index()
    a = pd.read_parquet(WORK / "areas_base.parquet", columns=["area_id", "wikidata", "source_skimap"])
    by_wd = a.dropna(subset=["wikidata"]).merge(wd, left_on="wikidata", right_on="qid").assign(matched_by="openskimap")
    ex = wd.explode("skimap_ids").dropna(subset=["skimap_ids"])
    by_sm = a.dropna(subset=["source_skimap"]).merge(ex, left_on="source_skimap", right_on="skimap_ids")
    by_sm = by_sm[~by_sm.area_id.isin(by_wd.area_id)].assign(matched_by="skimap id")
    links = pd.concat([by_wd, by_sm])
    links = links.drop_duplicates("area_id")[
        ["area_id", "qid", "label", "matched_by", "wikipedia_en", "website", "image", "inception_year", "opening_year"]
    ].rename(columns={"qid": "wikidata"})
    links["wikidata_url"] = "https://www.wikidata.org/wiki/" + links["wikidata"]
    for c in ["inception_year", "opening_year"]:
        links[c] = links[c].astype("Int64")
    write_parquet(links, "wikidata_links")


if __name__ == "__main__":
    main()
