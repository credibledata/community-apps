"""Distance from each county's population-weighted center (county_centers.parquet) to the nearest airport with at least 1 million passenger boardings in
calendar year 2025, and to the nearest with at least 10 million, in great-circle miles.

    python -I pipeline/risk/build_travel.py
writes data-local/tables/travel.parquet

Boardings: FAA "CY 2025 Commercial Service Enplanements" (final, published 2026-09-24), keyed by FAA location id.
Coordinates: OurAirports airports.csv (public domain), matched on its local_code, which is the FAA location id for US
airports; every airport over 1 million boardings must match or the script stops.
"""
import pathlib, sys

import duckdb
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, TABLES, coverage, fetch, centers, great_circle_mi, unit_vectors  # noqa: E402

RAWDIR = RAW / "faa"
OUT = TABLES / "travel.parquet"
FAA = ("https://www.faa.gov/airports/planning_capacity/passenger_allcargo_stats/passenger/"
       "arp-cy2025-commercial-service-enplanements.xlsx")
OURAIRPORTS = "https://davidmegginson.github.io/ourairports-data/airports.csv"
BIG = 1_000_000
HUB = 10_000_000
US_AREAS = {"US", "PR", "GU", "VI", "AS", "MP"}

xl = pd.read_excel(fetch(FAA, RAWDIR / "arp-cy2025-commercial-service-enplanements.xlsx"), header=0, dtype={"Locid": str})
xl = xl[pd.to_numeric(xl["Rank"], errors="coerce").notna()].copy()
xl["boardings_2025"] = pd.to_numeric(xl["CY 25 Enplanements"]).astype(int)
fa = xl[xl["boardings_2025"] >= BIG][["Locid", "Airport Name", "City", "ST", "Hub", "boardings_2025"]].copy()
fa["Locid"] = fa["Locid"].str.strip()

oa = pd.read_csv(fetch(OURAIRPORTS, RAWDIR / "ourairports_airports.csv"), dtype=str, keep_default_na=False)
oa = oa[oa["iso_country"].isin(US_AREAS) & (oa["type"] != "closed") & (oa["local_code"] != "")]
if oa["local_code"].duplicated().any():
    dup = set(oa.loc[oa["local_code"].duplicated(), "local_code"]) & set(fa["Locid"])
    if dup:
        sys.exit(f"ambiguous FAA ids in OurAirports: {dup}")
ap = fa.merge(oa[["local_code", "name", "latitude_deg", "longitude_deg", "iso_region"]],
              left_on="Locid", right_on="local_code", how="left")
miss = ap[ap["latitude_deg"].isna()]
if len(miss):
    sys.exit(f"airports with no coordinates: {miss[['Locid', 'Airport Name']].values.tolist()}")
state_mismatch = ap[ap["iso_region"].str[3:] != ap["ST"].str.strip()]
if len(state_mismatch):
    print("state disagrees between FAA and OurAirports (check by eye):",
          state_mismatch[["Locid", "ST", "iso_region"]].values.tolist())
ap["lat"] = ap["latitude_deg"].astype(float)
ap["lon"] = ap["longitude_deg"].astype(float)
ap["label"] = ap["Locid"] + " " + ap["Airport Name"].str.strip()
print(f"FAA airports with >= {BIG:,} boardings in 2025: {len(ap)}; >= {HUB:,}: {(ap['boardings_2025'] >= HUB).sum()}")

m = centers()
d = great_circle_mi(unit_vectors(m["lat"], m["lon"]), unit_vectors(ap["lat"], ap["lon"]))
i_big = d.argmin(axis=1)
hub = (ap["boardings_2025"] >= HUB).to_numpy()
i_hub = np.where(hub, d, np.inf).argmin(axis=1)
rows = np.arange(len(m))
out = pd.DataFrame({
    "fips": m["fips"],
    "nearest_airport_code": ap["Locid"].to_numpy()[i_big],
    "nearest_airport": ap["label"].to_numpy()[i_big],
    "nearest_airport_boardings_2025": ap["boardings_2025"].to_numpy()[i_big],
    "dist_airport_mi": d[rows, i_big].round(1),
    "nearest_big_hub_code": ap["Locid"].to_numpy()[i_hub],
    "nearest_big_hub": ap["label"].to_numpy()[i_hub],
    "nearest_big_hub_boardings_2025": ap["boardings_2025"].to_numpy()[i_hub],
    "dist_big_hub_mi": d[rows, i_hub].round(1),
})

con = duckdb.connect()
con.register("out_df", out)
con.execute(f"COPY (SELECT * FROM out_df ORDER BY fips) TO '{OUT}' (FORMAT parquet)")

print(con.execute(f"""
SELECT o.fips, m.county_name, m.state_abbr, nearest_airport, dist_airport_mi AS ap_mi, nearest_big_hub AS hub,
       dist_big_hub_mi AS hub_mi
FROM '{OUT}' o JOIN '{TABLES / "counties.parquet"}' m USING (fips)
WHERE o.fips IN ('51059','56039','06037','12086','36061','02020','02185','15007','15001','30029','38053','09110','17031',
                 '48301')
ORDER BY 1""").df().to_string(index=False))
print(con.execute(f"""SELECT max(dist_airport_mi), median(dist_airport_mi), max(dist_big_hub_mi), median(dist_big_hub_mi)
FROM '{OUT}'""").fetchall())

coverage(OUT, {"nearest_airport": 3144, "dist_airport_mi": 3144, "nearest_big_hub": 3144, "dist_big_hub_mi": 3144},
         con)
