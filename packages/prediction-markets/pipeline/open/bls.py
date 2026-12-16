"""pm_bls_releases: CPI and payrolls from 2021, the first print as released and the latest value.

Sources
- Latest values: BLS Public Data API v1 (no key, 25 queries a day). One POST for five series, cached at
  data-local/raw/open/bls/v1_2019_2026.json so reruns spend no quota.
- CPI first prints and release dates: the Cleveland Fed's Inflation Nowcasting chart data
  (nowcast_month.json), whose "Actual CPI Inflation" points are the month-over-month change as BLS released it,
  dated with the release day. bls.gov pages (archived releases, release calendar) answer 403 to this machine.
- Payroll first prints: the Philadelphia Fed Real-Time Data Set, first-release month-over-month change of
  nonfarm payrolls (employ_level_first_second_third.xlsx). The newest month not yet in that file comes from the
  BLS API value flagged preliminary, which is the first print until the next release.
- Payroll release dates: not found from an open source this machine can reach; null.
"""
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, db, write_table  # noqa: E402

ET = ZoneInfo("America/New_York")
START = date(2021, 1, 1)


def bls_series(d=None):
    """{series id: {month: (value, footnote codes)}} from a BLS API v1 answer (default: the cached one)."""
    d = d or json.loads((RAW / "bls" / "v1_2019_2026.json").read_text())
    assert d["status"] == "REQUEST_SUCCEEDED", d
    out = {}
    for s in d["Results"]["series"]:
        vals = {}
        for x in s["data"]:
            if not x["period"].startswith("M") or x["period"] == "M13":
                continue
            try:
                v = float(x["value"])
            except ValueError:
                v = None  # BLS writes "-" for a month with no data
            notes = ",".join(f.get("code", "") for f in x.get("footnotes", []) if f)
            vals[date(int(x["year"]), int(x["period"][1:]), 1)] = (v, notes)
        out[s["seriesID"]] = vals
    return out


def prev_month(m):
    return date(m.year - (m.month == 1), 12 if m.month == 1 else m.month - 1, 1)


def cleveland_actuals(d=None):
    """{(series, ref_month): (value_pct, release_date)} from the chart data (default: the cached copy)."""
    d = d or json.loads((RAW / "cleveland" / "nowcast_month.json").read_text())
    out = {}
    for block in d:
        sub = block["chart"]["subcaption"]  # target month, e.g. 2026-7
        y, m = map(int, sub.split("-"))
        ref = date(y, m, 1)
        for ds in block["dataset"]:
            name = ds["seriesname"]
            key = {"Actual CPI Inflation": "cpi_mom_sa", "Actual Core CPI Inflation": "core_cpi_mom_sa"}.get(name)
            if not key:
                continue
            for v in ds["data"]:
                if v.get("value"):
                    md = re.search(r"\{br\}(\d{2})/(\d{2})\{br\}", v["tooltext"])
                    rm, rd = int(md.group(1)), int(md.group(2))
                    ry = ref.year + (1 if rm < ref.month else 0)
                    out[(key, ref)] = (float(v["value"]), date(ry, rm, rd))
    return out


def philly_payrolls():
    df = pl.read_excel(RAW / "philfed" / "employ_level_fst.xlsx", sheet_name="DATA", has_header=False)
    out = {}
    for row in df.iter_rows():
        if row[0] and re.fullmatch(r"\d{4}:\d{2}", str(row[0])):
            y, m = map(int, row[0].split(":"))
            first = None if row[1] in (None, "#N/A") else float(row[1])
            out[date(y, m, 1)] = first
    return out


def mom_rows(s, cle):
    """The one-month CPI rows (headline and core, seasonally adjusted) from the BLS series s and the Cleveland Fed's
    first prints cle, with each first print's release time (08:30 US Eastern on its release day)."""
    rows = []
    months = sorted(m for m in s["CUSR0000SA0"] if m >= START)
    for key, sid, label in [("cpi_mom_sa", "CUSR0000SA0", "CPI-U all items, seasonally adjusted"),
                            ("core_cpi_mom_sa", "CUSR0000SA0L1E", "CPI-U less food and energy, seasonally adjusted")]:
        for m in months:
            cur, pv = s[sid].get(m, (None, ""))[0], s[sid].get(prev_month(m), (None, ""))[0]
            latest = round((cur / pv - 1) * 100, 4) if cur and pv else None
            c = cle.get((key, m))
            rel = c[1] if c else None
            note = None if c else "no first print found (no release, or not in the Cleveland Fed data)"
            if c and s[sid].get(prev_month(m), (None, ""))[0] is None:
                # BLS never published the prior month's index (October 2025, the shutdown), so there was no
                # official one-month change; the Cleveland Fed point is its own computation. Keep it out.
                note = (f"BLS published no index for the prior month, so no official one-month change; the Cleveland "
                        f"Fed chart shows {c[0]:.2f}, its own computation, not used")
                c = None
            rows.append(dict(
                series=key, series_label=label, bls_series_id=sid, reference_month=m, units="percent change from prior month",
                release_date=rel,
                release_ts=datetime(rel.year, rel.month, rel.day, 8, 30, tzinfo=ET).astimezone(timezone.utc) if rel else None,
                first_print_value=round(c[0], 4) if c else None,
                first_print_rounded=round(c[0] + 1e-9, 1) if c else None,
                first_print_source="Federal Reserve Bank of Cleveland, Inflation Nowcasting (actual as released)" if c else None,
                latest_value=latest, latest_rounded=round(latest + 1e-9, 1) if latest is not None else None,
                latest_source="BLS Public Data API v1",
                revised=(c is not None and latest is not None and round(c[0] + 1e-9, 1) != round(latest + 1e-9, 1)),
                note=note))
    return rows


def main():
    s = bls_series()
    cle = cleveland_actuals()
    phl = philly_payrolls()
    rows = mom_rows(s, cle)
    months = sorted(m for m in s["CUSR0000SA0"] if m >= START)
    # 12-month change, not seasonally adjusted: the NSA index is never revised, so first print equals latest.
    for key, sid, label in [("cpi_yoy_nsa", "CUUR0000SA0", "CPI-U all items, not seasonally adjusted"),
                            ("core_cpi_yoy_nsa", "CUUR0000SA0L1E", "CPI-U less food and energy, not seasonally adjusted")]:
        for m in months:
            cur = s[sid].get(m, (None, ""))[0]
            yago = s[sid].get(date(m.year - 1, m.month, 1), (None, ""))[0]
            v = round((cur / yago - 1) * 100, 4) if cur and yago else None
            c = cle.get(("cpi_mom_sa", m))
            rel = c[1] if c else None
            rows.append(dict(
                series=key, series_label=label, bls_series_id=sid, reference_month=m, units="percent change from a year earlier",
                release_date=rel,
                release_ts=datetime(rel.year, rel.month, rel.day, 8, 30, tzinfo=ET).astimezone(timezone.utc) if rel else None,
                first_print_value=v, first_print_rounded=round(v + 1e-9, 1) if v is not None else None,
                first_print_source="BLS Public Data API v1 (NSA index, not revised)" if v is not None else None,
                latest_value=v, latest_rounded=round(v + 1e-9, 1) if v is not None else None,
                latest_source="BLS Public Data API v1", revised=False,
                note=None if v is not None else "BLS published no index for this month or for the same month a year earlier (October 2025, the shutdown)"))
    pay = s["CES0000000001"]
    pm = sorted(m for m in pay if m >= START)
    newest = max(m for m in pay if pay[m][0] is not None)
    for m in pm:
        cur, pv = pay.get(m, (None, ""))[0], pay.get(prev_month(m), (None, ""))[0]
        latest = cur - pv if cur is not None and pv is not None else None
        first = phl.get(m)
        src = "Federal Reserve Bank of Philadelphia, Real-Time Data Set (first release)" if first is not None else None
        if first is None and m == newest and "P" in pay[m][1]:
            first, src = latest, "BLS Public Data API v1 (preliminary, the first print until the next release)"
        rows.append(dict(
            series="payrolls_mom_change", series_label="Total nonfarm payroll employment, seasonally adjusted",
            bls_series_id="CES0000000001", reference_month=m, units="thousands of jobs, change from prior month",
            release_date=None, release_ts=None, first_print_value=first, first_print_rounded=first, first_print_source=src,
            latest_value=latest, latest_rounded=latest, latest_source="BLS Public Data API v1",
            revised=(first is not None and latest is not None and first != latest),
            note="; ".join(x for x in [
                "latest is preliminary" if "P" in pay.get(m, (None, ""))[1] else None,
                "no first release in the Philadelphia Fed file (the October 2025 report was folded into November's)" if first is None else None] if x) or None))
    con = db()
    con.register("b", pl.DataFrame(rows, infer_schema_length=None).to_arrow())
    write_table(con, """select series, series_label, bls_series_id, reference_month::DATE reference_month, units,
        release_date::DATE release_date, release_ts::TIMESTAMP release_ts, first_print_value::DOUBLE first_print_value,
        first_print_rounded::DOUBLE first_print_rounded, first_print_source, latest_value::DOUBLE latest_value,
        latest_rounded::DOUBLE latest_rounded, latest_source, revised, note from b""",
                "pm_bls_releases", ["series", "reference_month"])
    print(con.sql("""select series, reference_month, release_date, first_print_rounded, latest_rounded, note
        from 'data-local/tables/pm_bls_releases.parquet' where reference_month >= '2025-08-01' order by 1, 2""").fetchall()
          if False else "")


if __name__ == "__main__":
    main()
