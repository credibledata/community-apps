"""Hot days and warm nights now and later, per county, from the LOCA2 downscaled CMIP6 models summarised by county in
NOAA's Climate Resilience Information System (CRIS), the data behind the 5th National Climate Assessment.

    python -I pipeline/climate/build_heat_future.py
writes data-local/tables/heat_future.parquet

Lower 48 and DC only. See pipeline/climate/TABLES.md for every choice made here.
"""
import json, pathlib, sys, time, urllib.parse, urllib.request

import numpy as np
import pandas as pd

PKG = pathlib.Path(__file__).resolve().parents[2]
TABLES = PKG / "data-local/tables"
RAW = PKG / "data-local/raw/loca2/cris"
UA = {"User-Agent": "community-apps-where-to-live"}
SVC = "https://services3.arcgis.com/0Fs3HcaFfvzXvm7w/arcgis/rest/services/CRIS_County_D/FeatureServer"
HISTORY, PROJECTIONS, OBSERVED = 5, 6, 4  # annual tables: modeled history 1950-2014, projections 2015-2100, observed

MEASURES = {"TMAXDAYSGE90F": "days_over_90f", "TMAXDAYSGE95F": "days_over_95f", "TMAXDAYSGE100F": "days_over_100f",
            "TMINDAYSGE70F": "nights_over_70f", "TMINDAYSGE75F": "nights_over_75f"}
SCENARIOS = ["ssp245", "ssp585"]
PERIODS = {"1991-2020": (1991, 2020), "2040-2069": (2040, 2069), "2070-2099": (2070, 2099)}
PAGE = 2000


def query(table, params, cache_name):
    """One ArcGIS query, cached as JSON, one request at a time."""
    path = RAW / f"{cache_name}.json"
    if path.exists():
        return json.loads(path.read_text())
    RAW.mkdir(parents=True, exist_ok=True)
    url = f"{SVC}/{table}/query?" + urllib.parse.urlencode({**params, "f": "json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r:
                d = json.loads(r.read())
            if "error" in d:
                raise RuntimeError(d["error"])
            break
        except Exception as e:  # transient service errors: back off and retry
            if attempt == 3:
                raise
            print(f"  retry {cache_name}: {e}")
            time.sleep(5 * (attempt + 1))
    path.write_text(json.dumps(d))
    time.sleep(0.3)
    return d


def county_means(table, where, fields, cache_name):
    """Server-side mean of each field over the rows matching `where`, one row per county, paged."""
    stats = [{"statisticType": "avg", "onStatisticField": f, "outStatisticFieldName": f} for f in fields]
    stats.append({"statisticType": "count", "onStatisticField": "YEAR", "outStatisticFieldName": "n_years"})
    rows, offset = [], 0
    while True:
        d = query(table, {"where": where, "outStatistics": json.dumps(stats), "groupByFieldsForStatistics": "GEOID",
                          "orderByFields": "GEOID", "resultOffset": offset, "resultRecordCount": PAGE},
                  f"{cache_name}_{offset}")
        feats = [f["attributes"] for f in d.get("features", [])]
        rows += feats
        if len(feats) < PAGE and not d.get("exceededTransferLimit"):
            break
        offset += PAGE
    return pd.DataFrame(rows).set_index("GEOID")


master = pd.read_parquet(TABLES / "counties.parquet")
MASTER = set(master.fips)

# The 16 LOCA2 models (the per-model rows; "Ensemble" rows are CRIS's own weighted ensemble and are left out).
d = query(HISTORY, {"where": "MODEL_SET='LOCA2' AND GEOID='48453' AND YEAR=2000", "outFields": "MODEL",
                    "returnGeometry": "false"}, "models")
models = sorted(f["attributes"]["MODEL"] for f in d["features"] if f["attributes"]["MODEL"] != "Ensemble")
print(f"LOCA2 models: {len(models)}: {', '.join(models)}")
if len(models) != 16:
    sys.exit("expected 16 LOCA2 models")

hist_fields = list(MEASURES)
proj_fields = [f"{m}_{s.upper()}" for m in MEASURES for s in SCENARIOS]
per_model = []
for i, model in enumerate(models, 1):
    base = f"MODEL_SET='LOCA2' AND MODEL='{model}'"
    tag = model.replace("-", "_")
    print(f"  [{i}/{len(models)}] {model}")
    # Same-model 1991-2020: the CMIP6 historical run ends in 2014, so 1991-2014 comes from modeled history and
    # 2015-2020 from each scenario's run.
    h = county_means(HISTORY, f"{base} AND YEAR>=1991 AND YEAR<=2014", hist_fields, f"hist_1991_2014_{tag}")
    p0 = county_means(PROJECTIONS, f"{base} AND YEAR>=2015 AND YEAR<=2020", proj_fields, f"proj_2015_2020_{tag}")
    if not ((h.n_years == 24).all() and (p0.n_years == 6).all()):
        sys.exit(f"{model}: incomplete years in the baseline")
    for s in SCENARIOS:
        b = pd.DataFrame({MEASURES[m]: (24 * h[m] + 6 * p0[f"{m}_{s.upper()}"]) / 30 for m in MEASURES})
        per_model.append(b.assign(model=model, scenario=s, period="1991-2020"))
    for period, (y0, y1) in list(PERIODS.items())[1:]:
        p = county_means(PROJECTIONS, f"{base} AND YEAR>={y0} AND YEAR<={y1}", proj_fields,
                         f"proj_{y0}_{y1}_{tag}")
        if not (p.n_years == 30).all():
            sys.exit(f"{model} {period}: incomplete years")
        for s in SCENARIOS:
            per_model.append(pd.DataFrame({MEASURES[m]: p[f"{m}_{s.upper()}"] for m in MEASURES})
                             .assign(model=model, scenario=s, period=period))

pm = pd.concat(per_model).rename_axis("fips").reset_index()
stray = set(pm.fips) - MASTER
if stray:
    sys.exit(f"CRIS county keys not in master: {sorted(stray)}")

cols = list(MEASURES.values())
g = pm.groupby(["fips", "scenario", "period"])
out = g[cols].mean().round(1)
out = out.join(g[cols].min().round(1).add_suffix("_model_min")).join(g[cols].max().round(1).add_suffix("_model_max"))
out["n_models"] = g.size().astype("int16")
out = out.reset_index()
order = ["fips", "scenario", "period"] + [c for m in cols for c in (m, f"{m}_model_min", f"{m}_model_max")] + ["n_models"]
grid = pd.MultiIndex.from_product([sorted(MASTER), SCENARIOS, list(PERIODS)],
                                  names=["fips", "scenario", "period"]).to_frame(index=False)
out = grid.merge(out, on=["fips", "scenario", "period"], how="left")[order]
out["n_models"] = out.n_models.astype("Int16")
out.to_parquet(TABLES / "heat_future.parquet", index=False)

# ---------------------------------------------------------------------------------------------------------------
# Spot checks: the models' 1991-2020 against observed gridded climatology in the same service, then change ahead
# ---------------------------------------------------------------------------------------------------------------
checks = {"48453": "Travis TX", "04013": "Maricopa AZ", "27053": "Hennepin MN", "12086": "Miami-Dade FL"}
inlist = ",".join(f"'{f}'" for f in checks)
obs_stats = []
for ds in ["NCLIMGRID", "LIVNEH"]:
    for fld, short in [("TMAXDAYSGE90F", "d90"), ("TMINDAYSGE70F", "n70")]:
        obs_stats.append({"statisticType": "avg", "onStatisticField": f"{fld}_{ds}", "outStatisticFieldName": f"{short}_{ds}"})
    obs_stats.append({"statisticType": "count", "onStatisticField": f"TMAXDAYSGE90F_{ds}", "outStatisticFieldName": f"n_{ds}"})
obs = query(OBSERVED, {"where": f"GEOID IN ({inlist}) AND YEAR>=1991 AND YEAR<=2020",
                       "outStatistics": json.dumps(obs_stats), "groupByFieldsForStatistics": "GEOID"},
            "observed_checks_v2")
obs = pd.DataFrame([f["attributes"] for f in obs["features"]]).set_index("GEOID")
o = out.set_index(["fips", "scenario", "period"])
print("\nspot checks (multi-model mean, [model min - max]):")
for fips, name in checks.items():
    ob = obs.loc[fips]
    obs_txt = "; ".join(f"{ds} {ob[f'd90_{ds}']:.1f} days>=90, {ob[f'n70_{ds}']:.1f} nights>=70 ({ob[f'n_{ds}']} yrs)"
                        for ds in ["NCLIMGRID", "LIVNEH"])
    print(f"  {fips} {name}: observed 1991-2020: {obs_txt}")
    for s in SCENARIOS:
        parts = []
        for p in PERIODS:
            r = o.loc[(fips, s, p)]
            parts.append(f"{p} {r.days_over_90f:.0f} [{r.days_over_90f_model_min:.0f}-{r.days_over_90f_model_max:.0f}]")
        print(f"     {s} days_over_90f: " + "   ".join(parts))
    r0, r1 = o.loc[(fips, "ssp245", "1991-2020")], o.loc[(fips, "ssp245", "2040-2069")]
    print(f"     ssp245 1991-2020 -> 2040-2069: days>=95 {r0.days_over_95f} -> {r1.days_over_95f}, "
          f"days>=100 {r0.days_over_100f} -> {r1.days_over_100f}, nights>=70 {r0.nights_over_70f} -> "
          f"{r1.nights_over_70f}, nights>=75 {r0.nights_over_75f} -> {r1.nights_over_75f}")

# Whole table: the models' 1991-2020 (SSP2-4.5 leg for 2015-2020) against observed nClimGrid 1991-2020.
ob_all = county_means(OBSERVED, "YEAR>=1991 AND YEAR<=2020", ["TMAXDAYSGE90F_NCLIMGRID", "TMINDAYSGE70F_NCLIMGRID"],
                      "observed_nclimgrid_1991_2020")
base = o.xs(("ssp245", "1991-2020"), level=("scenario", "period"))
print("\nmodeled 1991-2020 minus observed nClimGrid 1991-2020, all counties:")
for ours, theirs in [("days_over_90f", "TMAXDAYSGE90F_NCLIMGRID"), ("nights_over_70f", "TMINDAYSGE70F_NCLIMGRID")]:
    j = base[[ours]].join(ob_all[[theirs]], how="inner").dropna()
    d = j[ours] - j[theirs]
    print(f"  {ours}: {len(j)} counties, median {d.median():+.1f}, median abs {d.abs().median():.1f}, "
          f"90th pct abs {d.abs().quantile(0.9):.1f}; where observed >= 30: median {d[j[theirs] >= 30].median():+.1f}; "
          f"where observed < 10: median {d[j[theirs] < 10].median():+.1f} ({(j[theirs] < 10).sum()} counties)")

# ---------------------------------------------------------------------------------------------------------------
# Coverage
# ---------------------------------------------------------------------------------------------------------------
l48 = sum(1 for f in MASTER if f[:2] not in ("02", "15"))
print(f"\ncoverage: {len(out)} rows = {len(MASTER)} counties x {len(SCENARIOS)} scenarios x {len(PERIODS)} periods")
bad = []
for s in SCENARIOS:
    for p in PERIODS:
        sub = out[(out.scenario == s) & (out.period == p)]
        got = {c: int(sub[c].notna().sum()) for c in cols}
        full = int((sub.n_models == 16).sum())
        print(f"  {s} {p}: counties with a value {got}; with all 16 models {full}")
        if min(got.values()) < l48 or full < l48:
            bad.append(f"{s} {p}")
missing = sorted(set(out.fips[out.days_over_90f.isna()]))
print(f"  counties with no value: {len(missing)} (AK {sum(f.startswith('02') for f in missing)}, "
      f"HI {sum(f.startswith('15') for f in missing)}, other {[f for f in missing if f[:2] not in ('02', '15')]})")
if bad:
    sys.exit(f"coverage below the {l48} lower-48 + DC counties: {bad}")
