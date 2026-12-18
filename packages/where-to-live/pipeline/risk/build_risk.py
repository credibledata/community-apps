"""FEMA National Risk Index v1.20 (December 2025), county level: the composite risk, expected annual loss, social
vulnerability and community resilience per county, and the 18 hazards in long form.

    python -I pipeline/risk/build_risk.py
writes data-local/tables/risk.parquet and data-local/tables/hazards.parquet

Source: FEMA's own National Risk Index Counties feature service (owner FEMA_NationalRiskIndex on fema.maps.arcgis.com),
queried as JSON without geometry. The OpenFEMA zip (fema.gov/.../NRI_Table_Counties.zip) returned HTTP 403 to this
script's User-Agent on 2026-12-18, so the script reads the same release from FEMA's feature service instead.
"""
import datetime, json, pathlib, sys, urllib.parse

import duckdb
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import RAW, TABLES, coverage, fetch, master  # noqa: E402

SERVICE = "https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services/National_Risk_Index_Counties/FeatureServer/0"
RAWDIR = RAW / "nri"
RISK_OUT = TABLES / "risk.parquet"
HAZ_OUT = TABLES / "hazards.parquet"
EXPECTED_VERSION = "December 2025"  # the item page calls this release "December 2025 (1.20.0)"

# FEMA prefix -> the name a reader would use. v1.20 replaced Riverine Flooding (RFLD) with Inland Flooding (IFLD),
# which adds pluvial (rainfall) flooding to riverine flooding.
HAZARDS = {
    "AVLN": "Avalanche", "CFLD": "Coastal flooding", "CWAV": "Cold wave", "DRGT": "Drought",
    "ERQK": "Earthquake", "HAIL": "Hail", "HWAV": "Heat wave", "HRCN": "Hurricane", "ISTM": "Ice storm",
    "IFLD": "Inland flooding", "LNDS": "Landslide", "LTNG": "Lightning", "SWND": "Strong wind",
    "TRND": "Tornado", "TSUN": "Tsunami", "VLCN": "Volcanic activity", "WFIR": "Wildfire",
    "WNTW": "Winter weather",
}


def pull() -> list[dict]:
    rows, offset, page = [], 0, 0
    while True:
        q = urllib.parse.urlencode({
            "where": "1=1", "outFields": "*", "returnGeometry": "false", "orderByFields": "OBJECTID",
            "resultOffset": offset, "resultRecordCount": 1000, "f": "json"})
        path = fetch(f"{SERVICE}/query?{q}", RAWDIR / f"counties_page{page}.json")
        d = json.loads(path.read_text())
        if "error" in d:
            path.unlink()
            sys.exit(f"feature service error: {d['error']}")
        feats = d.get("features", [])
        rows += [f["attributes"] for f in feats]
        if not d.get("exceededTransferLimit") and len(feats) < 1000:
            break
        offset += len(feats)
        page += 1
    return rows


stamp = RAWDIR / "retrieved_at.txt"
if not (RAWDIR / "counties_page0.json").exists():
    RAWDIR.mkdir(parents=True, exist_ok=True)
    stamp.write_text(datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC") + "\n")
fetch(f"{SERVICE}?f=json", RAWDIR / "layer.json")  # field names and aliases, kept for the docs
rows = pull()
df = pd.DataFrame(rows)
print(f"NRI rows from the service: {len(df)}; retrieved {stamp.read_text().strip() if stamp.exists() else '?'}")

versions = sorted(df["NRI_VER"].dropna().unique())
print(f"NRI_VER values: {versions}")
if not any(EXPECTED_VERSION in str(v) for v in versions):
    sys.exit(f"expected NRI version {EXPECTED_VERSION}, got {versions}")

missing = [f"{h}_{s}" for h in HAZARDS for s in ("RISKS", "RISKR", "EALT", "AFREQ", "ALR_NPCTL") if f"{h}_{s}" not in df.columns]
if missing:
    sys.exit(f"fields missing from the service: {missing}")

df["fips"] = df["STCOFIPS"].astype(str).str.zfill(5)
m = master()
df = df[df["fips"].isin(set(m["fips"]))].copy()
print(f"rows matching the master list: {len(df)} of {len(m)}")

risk = df[["fips", "RISK_SCORE", "RISK_RATNG", "EAL_VALT", "EAL_SCORE", "EAL_RATNG",
           "SOVI_SCORE", "SOVI_RATNG", "RESL_SCORE", "RESL_RATNG", "ALR_NPCTL"]].rename(columns={
    "RISK_SCORE": "risk_score", "RISK_RATNG": "risk_rating",
    "EAL_VALT": "expected_annual_loss_usd", "EAL_SCORE": "expected_annual_loss_score",
    "EAL_RATNG": "expected_annual_loss_rating",
    "SOVI_SCORE": "social_vulnerability_score", "SOVI_RATNG": "social_vulnerability_rating",
    "RESL_SCORE": "community_resilience_score", "RESL_RATNG": "community_resilience_rating",
    # Size-free: expected annual loss as a share of the value and people exposed, ranked across counties.
    "ALR_NPCTL": "loss_rate_percentile",
}).sort_values("fips")

long = []
for code, name in HAZARDS.items():
    part = df[["fips", f"{code}_RISKS", f"{code}_RISKR", f"{code}_EALT", f"{code}_EALR", f"{code}_AFREQ",
               f"{code}_ALR_NPCTL"]].copy()
    part.columns = ["fips", "risk_score", "risk_rating", "expected_annual_loss_usd", "expected_annual_loss_rating",
                    "annualized_frequency", "loss_rate_percentile"]
    part.insert(1, "hazard", name)
    part.insert(2, "hazard_code", code)
    long.append(part)
haz = pd.concat(long, ignore_index=True).sort_values(["fips", "hazard"])
# A hazard that does not apply to a county has no score: its EAL and frequency are not measurements either.
na = haz["risk_score"].isna()
print(f"hazard rows with no score (rating text kept): {na.sum()}; "
      f"of those with an EAL value: {haz.loc[na, 'expected_annual_loss_usd'].notna().sum()}, "
      f"with a frequency: {haz.loc[na, 'annualized_frequency'].notna().sum()}")

con = duckdb.connect()
con.register("risk_df", risk)
con.register("haz_df", haz)
con.execute(f"COPY (SELECT * FROM risk_df ORDER BY fips) TO '{RISK_OUT}' (FORMAT parquet)")
con.execute(f"COPY (SELECT * FROM haz_df ORDER BY fips, hazard) TO '{HAZ_OUT}' (FORMAT parquet)")

print("\nspot checks")
print(con.execute(f"""
SELECT h.fips, m.county_name, m.state_abbr, h.hazard, h.risk_score, h.risk_rating,
       round(h.expected_annual_loss_usd) AS eal_usd, h.annualized_frequency
FROM '{HAZ_OUT}' h JOIN '{TABLES / "counties.parquet"}' m USING (fips)
WHERE (h.fips='12086' AND h.hazard='Hurricane') OR (h.fips='06037' AND h.hazard='Earthquake')
   OR (h.fips='40109' AND h.hazard='Tornado')
ORDER BY h.fips""").df().to_string(index=False))
print(con.execute(f"""
SELECT h.hazard, count(*) FILTER (WHERE risk_score IS NOT NULL) AS scored, count(*) AS rows
FROM '{HAZ_OUT}' h GROUP BY 1 ORDER BY 1""").df().to_string(index=False))
print(con.execute(f"""
SELECT r.fips, m.county_name, r.risk_score, r.risk_rating FROM '{RISK_OUT}' r JOIN '{TABLES / "counties.parquet"}' m
USING (fips) WHERE r.fips LIKE '09%' OR r.fips IN ('02063','02066') ORDER BY 1""").df().to_string(index=False))

print("\nsize-free loss rate percentile next to the composite risk score")
print(con.execute(f"""
SELECT r.fips, m.county_name, m.state_abbr, round(r.loss_rate_percentile, 1) AS loss_rate_pctl,
       round(r.risk_score, 1) AS risk_score
FROM '{RISK_OUT}' r JOIN '{TABLES / "counties.parquet"}' m USING (fips)
WHERE r.fips IN ('12071','06037','17031','27053') ORDER BY 1""").df().to_string(index=False))
mismatch = con.execute(f"""SELECT count(*) FROM '{HAZ_OUT}'
    WHERE (risk_score IS NULL) <> (loss_rate_percentile IS NULL)""").fetchone()[0]
print(f"hazard rows where score and loss rate percentile disagree on being present: {mismatch}")
if mismatch:
    sys.exit("loss rate percentile present without a hazard score, or the reverse")

coverage(RISK_OUT, {"risk_score": 3144, "risk_rating": 3144, "expected_annual_loss_usd": 3144,
                    "social_vulnerability_score": 3144, "community_resilience_score": 3140,
                    "loss_rate_percentile": 3144}, con)
coverage(HAZ_OUT, {"risk_score": 3144, "loss_rate_percentile": 3144}, con)
n_rows = con.execute(f"SELECT count(*), count(DISTINCT hazard) FROM '{HAZ_OUT}'").fetchone()
print(f"hazards rows {n_rows[0]}, distinct hazards {n_rows[1]}")
if n_rows[1] != 18 or n_rows[0] != 18 * len(risk):
    sys.exit("hazards table is not 18 rows per county")
