"""Shape the Federal Reserve's G.19 Consumer Credit release to the credit card series the app uses.

Reads  <raw>/g19.zip   (pipeline/fetch.sh), the whole release as SDMX XML
Writes <out>/rates.parquet, one row per series and month observed

Series kept, as the Fed names them:
  RIFSPBCICC_N.M   commercial bank interest rate on credit card plans, all accounts (percent, not seasonally adjusted)
  RIFSPBCICCI_N.M  the same, accounts assessed interest
  DTCTLR_N.M       revolving consumer credit outstanding (millions of dollars, not seasonally adjusted)
The rates were published quarterly (February, May, August, November) before monthly figures began; each row keeps
the month the Fed dates it to. Missing observations are dropped.

    python3 -I pipeline/shape_rates.py /tmp/raw /tmp/shaped
"""
import sys, os, re, zipfile
import pandas as pd

raw, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
KEEP = {"RIFSPBCICC_N.M": "card_rate_all_accounts", "RIFSPBCICCI_N.M": "card_rate_assessed_interest",
        "DTCTLR_N.M": "revolving_credit"}
xml = zipfile.ZipFile(os.path.join(raw, "g19.zip")).read("G19_data.xml").decode()
rows = []
for m in re.finditer(r'<kf:Series ([^>]*)>(.*?)</kf:Series>', xml, re.S):
    attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
    name = attrs.get("SERIES_NAME")
    if name not in KEEP:
        continue
    desc = re.search(r'Short Description</common:AnnotationType>\s*<common:AnnotationText>([^<]+)', m.group(2))
    for v, t in re.findall(r'OBS_VALUE="([^"]*)" TIME_PERIOD="([^"]*)"', m.group(2)):
        if v in ("", "NA", "ND") or v.startswith("-9999"):  # -9999 marks a month with no observation
            continue
        try:
            val = float(v)
        except ValueError:
            continue
        rows.append({"series": KEEP[name], "fed_series": name, "description": desc.group(1).strip() if desc else None,
                     "unit": attrs.get("UNIT"), "unit_mult": int(attrs.get("UNIT_MULT", 1)),
                     "month": pd.Timestamp(t).to_period("M").to_timestamp().date(), "value": val})
d = pd.DataFrame(rows).sort_values(["series", "month"])
d.to_parquet(os.path.join(out, "rates.parquet"), index=False)
print(d.groupby("series").agg(n=("value", "size"), first=("month", "min"), last=("month", "max"), last_value=("value", "last")))
