"""Shape the supplemental datasets into Parquet files for managed tables.

Reads (from pipeline/fetch_supplemental.sh, in <raw>):
  privtime.xlsx, privsatime.xlsx, eia861m_sales_revenue.xlsx, enduse_imports.xlsx, bls_*.json
Writes (in <out>):
  construction_months.parquet  month x construction category: value put in place, $ millions, NSA and SAAR
  electricity_months.parquet   month x state x sector: revenue ($ thousands), sales (MWh), customers, price (cents/kWh)
  imports_years.parquet        year x country x end-use category (computers, accessories, semiconductors...): imports, $
  bls_months.parquet           month x BLS series: index or thousands of jobs

Run: python3 -I pipeline/shape_supplemental.py /tmp/raw/sup /tmp/shaped
"""
import datetime as dt, glob, json, sys
import pandas as pd

RAW, OUT = sys.argv[1], sys.argv[2]

def construction():
    out = []
    for f, adj in (("privtime.xlsx", "value_nsa_musd"), ("privsatime.xlsx", "value_saar_musd")):
        d = pd.read_excel(f"{RAW}/{f}", header=None)
        cols = [str(c).replace("_x000D_", "").replace("\n", " ").strip().rstrip("0123456789") for c in d.iloc[3]]
        cols = [c.replace("Total Private Construction", "Total private construction") for c in cols]
        body = d.iloc[4:].copy(); body.columns = cols
        body = body[body["Date"].astype(str).str.match(r"^[A-Z][a-z]{2}-\d\d")]
        body["status"] = body["Date"].str[6:].map({"p": "preliminary", "r": "revised"}).fillna("final")
        body["month"] = pd.to_datetime(body["Date"].str[:6], format="%b-%y").dt.date
        long = body.drop(columns="Date").melt(id_vars=["month", "status"], var_name="category", value_name=adj)
        long[adj] = pd.to_numeric(long[adj], errors="coerce")
        out.append(long.dropna(subset=[adj]))
    m = out[0].merge(out[1].drop(columns="status"), on=["month", "category"], how="outer")
    m["status"] = m["status"].fillna("final")
    m["category_order"] = m["category"].map({c: i for i, c in enumerate(dict.fromkeys(out[0]["category"]))})
    return m

def electricity():
    d = pd.read_excel(f"{RAW}/eia861m_sales_revenue.xlsx", "Monthly-States", header=None, skiprows=3)
    d = d[pd.to_numeric(d[0], errors="coerce").notna()]
    rows = []
    for i, sector in enumerate(["residential", "commercial", "industrial", "transportation", "total"]):
        b = 4 + 4 * i
        x = pd.DataFrame({"year": d[0].astype(int), "m": d[1].astype(int), "state": d[2], "data_status": d[3],
                          "sector": sector, "revenue_kusd": d[b], "sales_mwh": d[b + 1], "customers": d[b + 2],
                          "price_cents_kwh": d[b + 3]})
        rows.append(x)
    e = pd.concat(rows)
    e["month"] = [dt.date(y, m, 1) for y, m in zip(e.year, e.m)]
    for c in ("revenue_kusd", "sales_mwh", "customers", "price_cents_kwh"):
        e[c] = pd.to_numeric(e[c], errors="coerce")
    return e.drop(columns=["year", "m"])

def imports():
    e = pd.read_excel(f"{RAW}/enduse_imports.xlsx", dtype={"CTY_CODE": str, "END_USE": str})
    vals = [c for c in e.columns if c.startswith("value_")]
    long = e.melt(id_vars=["CTY_CODE", "CTY_DESC", "END_USE", "COMM_DESC"], value_vars=vals, value_name="imports_usd")
    long["year"] = 2000 + long["variable"].str[6:].astype(int)
    long = long.rename(columns={"CTY_CODE": "country_code", "CTY_DESC": "country", "END_USE": "end_use_code",
                                "COMM_DESC": "end_use"}).drop(columns="variable")
    return long

def bls():
    names = {"PCU518210518210": "PPI: computing infrastructure, data processing and web hosting (index Dec 2008 = 100)",
             "PCU334413334413": "PPI: semiconductors and related devices (index)",
             "CEU5051800001": "Jobs: computing infrastructure, data processing, web hosting and related (thousands, NSA)"}
    rows = []
    for f in sorted(glob.glob(f"{RAW}/bls_*.json")):
        for s in json.load(open(f))["Results"]["series"]:
            for p in s["data"]:
                if not p["period"].startswith("M") or p["period"] == "M13": continue
                prelim = any(fn.get("code") == "P" for fn in p.get("footnotes", []))
                rows.append((s["seriesID"], names[s["seriesID"]], dt.date(int(p["year"]), int(p["period"][1:]), 1),
                             float(p["value"]), prelim))
    return pd.DataFrame(rows, columns=["series_id", "series", "month", "value", "preliminary"]).drop_duplicates(["series_id", "month"])

if __name__ == "__main__":
    for name, fn in (("construction_months", construction), ("electricity_months", electricity),
                     ("imports_years", imports), ("bls_months", bls)):
        df = fn(); df.to_parquet(f"{OUT}/{name}.parquet", index=False); print(name, len(df))
