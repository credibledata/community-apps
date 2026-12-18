"""Shape the CFPB Terms of Credit Card Plans survey to one row per card plan per release.

Reads  <raw>/cfpb_tccp-data_*.xlsx   (pipeline/fetch.sh), every release from 2023 H1 on (the 2022 H2 file has no APR by credit tier and is left out)
Writes <out>/plans.parquet

APRs are stored as percentages (0.179 in the file becomes 17.9); the file's 9.99 (999%), which marks a tier the plan
does not offer, becomes blank. Releases before 2024 H2 give no median APR; their min and max are kept. Free-text explanations, contact details and the
"other fee" lists are dropped; reward, fee and tier lists are kept as flags. Each release's end date, taken from its file
name, becomes `report_date`, and `release` names its half-year ("2025 H2").

    python3 -I pipeline/shape_plans.py /tmp/raw /tmp/shaped
"""
import sys, os, glob, re, datetime
import pandas as pd

raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
KEEP = {
    "Institution Name": "institution", "Issued by Top 25 Institution": "top25", "Product Name": "product",
    "Report Date": "report_date", "Availability of Credit Card Plan": "availability", "State": "state",
    "Secured Card": "secured", "Targeted Credit Tiers": "targeted_tiers",
    "Purchase APR Offered?": "purchase_apr_offered", "Variable Rate Index": "rate_index",
    "Purchase APR Vary by Credit Tier": "apr_varies_by_tier",
    "Purchase APR no score": "apr_no_score", "Purchase APR poor": "apr_poor", "Purchase APR good": "apr_good",
    "Purchase APR great": "apr_great", "Purchase APR min": "apr_min", "Purchase APR median": "apr_median",
    "Purchase APR max": "apr_max", "Introductory APR Offered?": "intro_apr_offered",
    "Balance Transfer Offered?": "balance_transfer_offered",
    "Advance APR median": "cash_advance_apr_median", "Advance APR max": "cash_advance_apr_max",
    "Grace Period": "grace_period_days", "Annual Fee": "annual_fee", "Monthly Fee": "monthly_fee",
    "Late Fee ($)": "late_fee", "Foreign Transaction Fee (%)": "foreign_fee_pct",
    "Balance Transfer Fee (%)": "balance_transfer_fee_pct", "Cash Advance Fee (%)": "cash_advance_fee_pct",
    "Rewards": "rewards",
}
PCT = [c for c in KEEP.values() if c.startswith(("apr_", "cash_advance_apr")) and c != "apr_varies_by_tier"] \
      + ["foreign_fee_pct", "balance_transfer_fee_pct", "cash_advance_fee_pct"]
frames = []
for path in sorted(p for p in glob.glob(os.path.join(raw, "cfpb_tccp-data_*.xlsx")) if "2022" not in p):
    d = pd.read_excel(path, header=None)
    h = d.index[d.apply(lambda r: "Product Name" in set(r.astype(str).str.strip()), axis=1)][0]
    d.columns = [str(c).strip() for c in d.iloc[h]]
    d = d.iloc[h + 1:]
    if "Institution Name" not in d.columns:  # the institution column carries no header in some releases
        d = d.rename(columns={d.columns[1]: "Institution Name"})
    d = d[d["Product Name"].notna()]
    missing = [k for k in KEEP if k not in d.columns]
    for k in missing:
        d[k] = None
    d = d[list(KEEP)].rename(columns=KEEP)
    y, m, dd = re.findall(r"(\d{4})[-_](\d{2})-(\d{2})", os.path.basename(path))[-1]
    d["report_date"] = datetime.date(int(y), int(m), int(dd))  # the file's own column is text in some releases
    print(os.path.basename(path), len(d), "plans; missing columns:", missing)
    frames.append(d)
p = pd.concat(frames, ignore_index=True)
p["release"] = [f"{x.year} H{1 if x.month <= 6 else 2}" for x in p["report_date"]]
p["institution"] = p["institution"].astype(str).str.strip()
for c in PCT:
    p[c] = (pd.to_numeric(p[c], errors="coerce") * 100).round(2)
    p.loc[p[c] >= 100, c] = None  # 9.99 in the file (999%) marks a tier the plan does not offer
for c in ["grace_period_days", "annual_fee", "monthly_fee", "late_fee"]:
    p[c] = pd.to_numeric(p[c], errors="coerce")
for c in ["top25"]:
    p[c] = p[c].astype(str).str.lower().eq("true")
for c in ["secured", "purchase_apr_offered", "apr_varies_by_tier", "intro_apr_offered", "balance_transfer_offered"]:
    p[c] = p[c].map({"Yes": True, "No": False})
r = p["rewards"].fillna("").astype(str)
p["has_rewards"] = r.str.len().gt(0) & ~r.str.contains("No rewards", case=False)
p["cashback_rewards"] = r.str.contains("Cashback", case=False)
p["travel_rewards"] = r.str.contains("Travel", case=False)
t = p["targeted_tiers"].fillna("").astype(str)
p["targets_poor"] = t.str.contains("619 or less")
p["targets_good"] = t.str.contains("620 to 719")
p["targets_great"] = t.str.contains("720 or greater")
p["targets_no_score"] = t.str.contains("No credit score")
p["has_annual_fee"] = p["annual_fee"].fillna(0).gt(0) | p["monthly_fee"].fillna(0).gt(0)
p = p.drop(columns=["rewards", "targeted_tiers"])
p.insert(0, "plan_id", range(1, len(p) + 1))
p.to_parquet(os.path.join(out, "plans.parquet"), index=False)
print(f"done: {len(p):,} plan rows, releases {sorted(p['release'].unique())}")
