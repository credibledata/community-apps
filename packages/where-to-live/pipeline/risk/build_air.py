"""EPA AirData annual AQI by county for 2023, 2024 and 2025, one row per county with a monitor.

    python -I pipeline/risk/build_air.py
writes data-local/tables/air.parquet

The annual file names counties, it has no codes. Names are matched to fips through EPA's own AQS state and county
code list, whose names are spelled the same way, trailing spaces in Alaska included (both sides are trimmed).
Connecticut is reported as its 8 old counties; each of the 9 planning regions takes the values of the old county
that holds most of its 2024 population (Census town crosswalk plus Census 2024 town population estimates).
Counties without a monitor are not in the table.
"""
import csv, io, pathlib, sys, zipfile

import duckdb
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, TABLES, coverage, fetch, master  # noqa: E402

RAWDIR = RAW / "epa"
OUT = TABLES / "air.parquet"
YEARS = [2023, 2024, 2025]
ANNUAL = "https://aqs.epa.gov/aqsweb/airdata/annual_aqi_by_county_{y}.zip"
CODES = "https://aqs.epa.gov/aqsweb/documents/codetables/states_and_counties.csv"
CT_XWALK = "https://www2.census.gov/geo/docs/reference/ct_change/ct_cou_to_cousub_crosswalk.txt"
CT_POP = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/cities/totals/sub-est2024_9.csv"
# EPA's code list still carries two retired Alaska codes.
AK_RENAMED = {"02270": "02158"}  # Wade Hampton Census Area became Kusilvak Census Area in 2015
AK_SPLIT = {"02261"}             # Valdez-Cordova split in 2019 into 02063 Chugach and 02066 Copper River


def ct_region_to_old_county() -> tuple[dict[str, str], pd.DataFrame]:
    xw_path = fetch(CT_XWALK, RAWDIR / "ct_cou_to_cousub_crosswalk.txt")
    pop_path = fetch(CT_POP, RAWDIR / "sub-est2024_9.csv")
    text = xw_path.read_text(encoding="utf-8-sig")
    rows = list(csv.reader(io.StringIO(text), delimiter="|"))
    head = [h.split("\n")[0] for h in rows[0]]
    # Skip the footer notes and the "County subdivisions not defined" water-only rows (COUSUBFP 00000).
    xw = pd.DataFrame([r for r in rows[1:] if len(r) == len(head)], columns=head)
    xw = xw[xw["COUSUBFP"] != "00000"]
    xw["old"] = "09" + xw["OLD_COUNTYFP"].str.zfill(3)
    xw["new"] = "09" + xw["NEW_COUNTYFP"].str.zfill(3)
    pop = pd.read_csv(pop_path, dtype=str, encoding="latin-1")
    pop = pop[pop["SUMLEV"] == "061"][["COUNTY", "COUSUB", "POPESTIMATE2024"]]
    pop["new"] = "09" + pop["COUNTY"]
    pop["pop"] = pop["POPESTIMATE2024"].astype(int)
    j = xw.merge(pop, left_on=["new", "COUSUBFP"], right_on=["new", "COUSUB"], how="left")
    if j["pop"].isna().any():
        sys.exit(f"CT towns without a population: {j[j['pop'].isna()]['COUSUB_NAMELSAD'].tolist()}")
    shares = j.groupby(["new", "old"], as_index=False)["pop"].sum()
    shares["share"] = shares["pop"] / shares.groupby("new")["pop"].transform("sum")
    dom = shares.sort_values("share", ascending=False).drop_duplicates("new")
    return dict(zip(dom["new"], dom["old"])), shares


codes = pd.read_csv(fetch(CODES, RAWDIR / "states_and_counties.csv"), dtype=str)
codes["fips"] = codes["State Code"] + codes["County Code"]
codes["key"] = codes["State Name"].str.strip().str.lower() + "|" + codes["County Name"].str.strip().str.lower()
if codes["key"].duplicated().any():
    sys.exit(f"ambiguous EPA county names: {codes[codes['key'].duplicated(keep=False)][['key','fips']].values.tolist()}")
name_to_fips = dict(zip(codes["key"], codes["fips"]))

m = master()
master_fips = set(m["fips"])
region_to_old, ct_shares = ct_region_to_old_county()

frames, unmatched = [], []
for y in YEARS:
    z = fetch(ANNUAL.format(y=y), RAWDIR / f"annual_aqi_by_county_{y}.zip")
    with zipfile.ZipFile(z) as zf:
        df = pd.read_csv(zf.open(f"annual_aqi_by_county_{y}.csv"))
    df["key"] = df["State"].str.strip().str.lower() + "|" + df["County"].str.strip().str.lower()
    df["src_fips"] = df["key"].map(name_to_fips)
    for _, r in df[df["src_fips"].isna()].iterrows():
        unmatched.append((y, r["State"], r["County"], "no EPA code"))
    df = df[df["src_fips"].notna()].copy()
    df["src_fips"] = df["src_fips"].replace(AK_RENAMED)
    for _, r in df[df["src_fips"].isin(AK_SPLIT)].iterrows():
        unmatched.append((y, r["State"], r["County"], "Valdez-Cordova, split in 2019, cannot be assigned"))
    df = df[~df["src_fips"].isin(AK_SPLIT)]
    for _, r in df[~df["src_fips"].isin(master_fips) & ~df["src_fips"].str.startswith("09")].iterrows():
        unmatched.append((y, r["State"], r["County"], f"code {r['src_fips']} not a master county"))
    df["year"] = y
    frames.append(df)
air = pd.concat(frames, ignore_index=True)
air["bad_days"] = air[["Unhealthy for Sensitive Groups Days", "Unhealthy Days", "Very Unhealthy Days",
                       "Hazardous Days"]].sum(axis=1)

# Connecticut: copy each dominant old county's rows to its planning regions.
ct_old = air[air["src_fips"].isin(set(region_to_old.values()))]
ct_rows = []
for region, old in region_to_old.items():
    part = ct_old[ct_old["src_fips"] == old].copy()
    part["fips"] = region
    ct_rows.append(part)
rest = air[air["src_fips"].isin(master_fips)].copy()
rest["fips"] = rest["src_fips"]
air = pd.concat([rest] + ct_rows, ignore_index=True)
if air.duplicated(["fips", "year"]).any():
    sys.exit("duplicate county-year rows")

wide = None
for y in YEARS:
    p = air[air["year"] == y][["fips", "Days with AQI", "Median AQI", "bad_days", "Days Ozone", "Days PM2.5"]]
    p.columns = ["fips", f"days_with_aqi_{y}", f"median_aqi_{y}", f"days_unhealthy_sensitive_or_worse_{y}",
                 f"days_ozone_main_{y}", f"days_pm25_main_{y}"]
    wide = p if wide is None else wide.merge(p, on="fips", how="outer")
for c in wide.columns[1:]:
    if not c.startswith("median_aqi"):
        wide[c] = wide[c].astype("Int64")

tot = air.groupby("fips").agg(
    years_with_data=("year", "nunique"),
    days_with_aqi_2023_2025=("Days with AQI", "sum"),
    bad_days_2023_2025=("bad_days", "sum"),
    median_aqi_mean_2023_2025=("Median AQI", "mean"),
    ozone_days=("Days Ozone", "sum"),
    pm25_days=("Days PM2.5", "sum"),
).reset_index()
tot["bad_days_per_365_2023_2025"] = tot["bad_days_2023_2025"] / tot["days_with_aqi_2023_2025"] * 365
tot["share_days_ozone_main_2023_2025"] = tot["ozone_days"] / tot["days_with_aqi_2023_2025"]
tot["share_days_pm25_main_2023_2025"] = tot["pm25_days"] / tot["days_with_aqi_2023_2025"]
tot = tot.drop(columns=["bad_days_2023_2025", "ozone_days", "pm25_days"])
out = wide.merge(tot, on="fips").sort_values("fips")

con = duckdb.connect()
con.register("out_df", out)
con.execute(f"COPY (SELECT * FROM out_df ORDER BY fips) TO '{OUT}' (FORMAT parquet)")

print("names with no master fips (left out):")
for u in unmatched:
    print("  ", u)
print("\nConnecticut: planning region <- old county (share of the region's 2024 population in that old county)")
for region, old in sorted(region_to_old.items()):
    s = ct_shares[(ct_shares["new"] == region)].sort_values("share", ascending=False)
    print(f"  {region} <- {old}  " + ", ".join(f"{o} {sh:.0%}" for o, sh in zip(s["old"], s["share"])))
for y in YEARS:
    print(f"{y}: counties with data {out[f'median_aqi_{y}'].notna().sum()}")
print(f"any year: {len(out)}; all three years: {(out['years_with_data'] == 3).sum()}; "
      f"under 300 monitored days in the 3 years: {(out['days_with_aqi_2023_2025'] < 300).sum()}")
print(con.execute(f"""
SELECT a.fips, m.county_name, m.state_abbr, median_aqi_2023, median_aqi_2024, median_aqi_2025,
       round(median_aqi_mean_2023_2025, 1) AS med3, round(bad_days_per_365_2023_2025, 1) AS bad365
FROM '{OUT}' a JOIN '{TABLES / "counties.parquet"}' m USING (fips)
WHERE a.fips IN ('06037','04013','06019','12086','02020','02090','09110','09190','11001','53033')
ORDER BY 1""").df().to_string(index=False))

coverage(OUT, {"median_aqi_mean_2023_2025": 950, "bad_days_per_365_2023_2025": 950,
               "median_aqi_2023": 900, "median_aqi_2024": 900, "median_aqi_2025": 900}, con)
