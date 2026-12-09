"""Fetch SEC EDGAR company facts (XBRL) for large US filers and shape them to company x calendar quarter.

Reads:  SEC frames API (CY revenue, to pick companies), company_tickers.json,
        data.sec.gov/submissions/CIK##########.json and
        data.sec.gov/api/xbrl/companyfacts/CIK##########.json for each company.
Writes: <out>/companies.parquet       one row per company (cik, name, ticker, sic, sic_description, ...)
        <out>/company_quarters.parquet one row per company, metric and calendar quarter (long),
                                       with how the quarter was obtained (reported / derived from year-to-date).
SEC asks every caller to identify themselves: the User-Agent header is read from $SEC_USER_AGENT
(a name and a contact email). The script stops when it is unset. At most ~8 requests a second.

Run: SEC_USER_AGENT="Your Name you@example.com" python3 -I pipeline/fetch_sec.py /tmp/shaped
"""
import datetime as dt, json, os, sys, time, urllib.request
import pandas as pd

UA = os.environ.get("SEC_USER_AGENT")
if not UA:
    sys.exit("Set SEC_USER_AGENT to a name and contact email, as SEC's fair-access policy requires.")
OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shaped"
os.makedirs(OUT, exist_ok=True)

_last = [0.0]
def get(url):
    for attempt in range(5):
        wait = 0.13 - (time.time() - _last[0])
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            time.sleep(2 * (attempt + 1))
        except Exception:
            time.sleep(2 * (attempt + 1))
    print("failed", url, flush=True); return None

# Metric -> XBRL tags in order of preference. Kind: D = duration (flow), I = instant (balance).
METRICS = {
    "capex": ("D", ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
                    "PaymentsForCapitalImprovements", "PaymentsToAcquireOtherPropertyPlantAndEquipment"]),
    "revenue": ("D", ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
                      "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet"]),
    "operating_income": ("D", ["OperatingIncomeLoss"]),
    "net_income": ("D", ["NetIncomeLoss", "ProfitLoss"]),
    "operating_cash_flow": ("D", ["NetCashProvidedByUsedInOperatingActivities",
                                  "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"]),
    "depreciation": ("D", ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
                           "DepreciationAndAmortization", "Depreciation"]),
    "debt_issued": ("D", ["ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfSeniorLongTermDebt",
                          "ProceedsFromIssuanceOfDebt", "ProceedsFromDebtNetOfIssuanceCosts"]),
    "debt_repaid": ("D", ["RepaymentsOfLongTermDebt", "RepaymentsOfSeniorDebt", "RepaymentsOfDebt"]),
    "buybacks": ("D", ["PaymentsForRepurchaseOfCommonStock"]),
    "dividends": ("D", ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"]),
    "finance_lease_principal": ("D", ["FinanceLeasePrincipalPayments"]),
    "long_term_debt": ("I", ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"]),
    "cash": ("I", ["CashAndCashEquivalentsAtCarryingValue",
                   "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"]),
    "ppe_net": ("I", ["PropertyPlantAndEquipmentNet",
                      "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"]),
    "total_assets": ("I", ["Assets"]),
}
D = lambda s: dt.date.fromisoformat(s)

def cal_q(d):  # calendar quarter as its first day
    return dt.date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)

def quarters_from_facts(facts, kind):
    """facts: list of SEC fact dicts (USD, 10-K/10-Q family). Returns {calendar_quarter: (value, start, end, method, accn, form, filed)}."""
    # latest filing wins for each period
    best = {}
    for f in facts:
        if not str(f.get("form", "")).startswith(("10-K", "10-Q")): continue
        key = (f.get("start"), f["end"])
        if key not in best or f["filed"] > best[key]["filed"]: best[key] = f
    res = {}
    if kind == "I":
        for (_, end), f in best.items():
            q = cal_q(D(end) - dt.timedelta(days=45))
            if q not in res or end > res[q][2]:
                res[q] = (f["val"], None, end, "reported", f["accn"], f["form"], f["filed"])
        return res
    spans = {}
    for (s, e), f in best.items():
        if s is None: continue
        days = (D(e) - D(s)).days
        spans[(s, e)] = (days, f)
    # cumulative series sharing a start date: consecutive differences give quarters
    by_start = {}
    for (s, e), (days, f) in spans.items(): by_start.setdefault(s, []).append((e, days, f))
    cand = {}
    for (s, e), (days, f) in spans.items():
        if 80 <= days <= 100:
            cand[(s, e)] = (f["val"], "reported", f)
    for s, lst in by_start.items():
        lst.sort()
        for (e0, d0, f0), (e1, d1, f1) in zip(lst, lst[1:]):
            gap = (D(e1) - D(e0)).days
            if 80 <= gap <= 100 and d0 >= 80:
                qs = (D(e0) + dt.timedelta(days=1)).isoformat()
                if (qs, e1) not in cand:
                    method = "derived_from_annual" if 350 <= d1 <= 380 else "derived_from_ytd"
                    cand[(qs, e1)] = (f1["val"] - f0["val"], method, f1)
    for (s, e), (v, method, f) in cand.items():
        mid = D(s) + (D(e) - D(s)) / 2
        q = cal_q(mid)
        prev = res.get(q)
        if prev is None or (prev[3] != "reported" and method == "reported") or (prev[3] == method and e > prev[2]):
            res[q] = (v, s, e, method, f["accn"], f["form"], f["filed"])
    return res

def main():
    # 1. the companies: CY2024 revenue of $10bn or more, plus companies at the centre of the AI buildout
    rev = {}; names = {}
    for tag in METRICS["revenue"][1]:
        for yr in ("CY2024", "CY2025"):
            fr = get(f"https://data.sec.gov/api/xbrl/frames/us-gaap/{tag}/USD/{yr}.json")
            for d in (fr or {}).get("data", []):
                rev[d["cik"]] = max(rev.get(d["cik"], 0), d["val"]); names[d["cik"]] = d["entityName"]
    ciks = {c for c, v in rev.items() if v >= 10e9}
    extra = [1769628, 2488, 1101239, 1297996, 1674101, 1596532, 1321655, 1868275, 1375365, 1730168, 1045810]
    ciks |= set(extra)
    print("companies", len(ciks), flush=True)
    tick = get("https://www.sec.gov/files/company_tickers.json") or {}
    tickers = {}
    for t in tick.values(): tickers.setdefault(t["cik_str"], t["ticker"])

    comp_rows, rows = [], []
    for i, cik in enumerate(sorted(ciks)):
        cf = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
        if not cf: continue
        sub = get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json") or {}
        gaap = cf.get("facts", {}).get("us-gaap", {})
        n_metrics = 0
        for metric, (kind, tags) in METRICS.items():
            merged = {}
            for rank, tag in enumerate(tags):
                units = gaap.get(tag, {}).get("units", {}).get("USD")
                if not units: continue
                for q, val in quarters_from_facts(units, kind).items():
                    # a higher-preference tag wins a quarter; a later tag only fills gaps
                    if q not in merged: merged[q] = val + (tag,)
            for q, (v, s, e, method, accn, form, filed, tag) in merged.items():
                if q < dt.date(2015, 1, 1): continue
                rows.append((cik, metric, q, v, s, e, method, tag, accn, form, filed))
            n_metrics += bool(merged)
        comp_rows.append(dict(cik=cik, name=cf.get("entityName") or names.get(cik), ticker=tickers.get(cik),
                              sic=sub.get("sic"), sic_description=sub.get("sicDescription"),
                              state_of_incorporation=sub.get("stateOfIncorporation"),
                              fiscal_year_end=sub.get("fiscalYearEnd"), exchange=(sub.get("exchanges") or [None])[0],
                              metrics_found=n_metrics))
        if i % 25 == 0: print(i, cik, cf.get("entityName"), len(rows), flush=True)
    comp = pd.DataFrame(comp_rows)
    comp.to_parquet(f"{OUT}/companies.parquet", index=False)
    cq = pd.DataFrame(rows, columns=["cik", "metric", "calendar_quarter", "value_usd", "period_start", "period_end",
                                     "method", "xbrl_tag", "accession", "form", "filed"])
    for c in ("calendar_quarter",): cq[c] = pd.to_datetime(cq[c]).dt.date
    for c in ("period_start", "period_end", "filed"): cq[c] = pd.to_datetime(cq[c]).dt.date
    cq.to_parquet(f"{OUT}/company_quarters.parquet", index=False)
    print("done", len(comp), "companies", len(cq), "rows", flush=True)

if __name__ == "__main__":
    main()
