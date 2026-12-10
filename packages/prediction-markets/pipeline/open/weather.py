"""pm_weather_settle: NWS Daily Climate Report (CLI) highs and lows for the stations US temperature markets
settle on, from the Iowa Environmental Mesonet archive of NWS text products (public domain).

Stations come from the venues' own rules (weather_stations.py): Kalshi names a CLI product (CLIxxx) or an NWS
office link with issuedby=xxx; Polymarket's current temperature markets name a METAR station (Kxxx). Both are
mapped to the CLI product of the same airport or park.

One row per station and climate day: the final report for the day (the last one issued after the day ended),
with the intraday report count kept for reference.
"""
import gzip
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, RateLimiter, db, get, write_table  # noqa: E402

D = RAW / "weather"
CLI = D / "cli"
CLI.mkdir(parents=True, exist_ok=True)
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py"
lim = RateLimiter(30, min_gap=2.0)
START_YEAR = 2021
TZ = {"EST": "-0500", "EDT": "-0400", "CST": "-0600", "CDT": "-0500", "MST": "-0700", "MDT": "-0600",
      "PST": "-0800", "PDT": "-0700", "AKST": "-0900", "AKDT": "-0800", "HST": "-1000"}
MONTHS = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}


def _is_weather_com(url):
    """True when the URL's host is weather.com or one of its subdomains."""
    host = (urlparse(url or "").hostname or "").lower()
    return host == "weather.com" or host.endswith(".weather.com")


def stations():
    out = {}
    for line in (D / "kalshi_rules.jsonl").read_text().splitlines():
        r = json.loads(line)
        txt = (r["rules_primary"] or "") + " " + (r["rules_secondary"] or "")
        codes = set(re.findall(r"\(CLI([A-Z]{3})\)", txt))
        for s in r["settlement_sources"] or []:
            m = re.search(r"issuedby=([A-Z]{3})", s.get("url") or "")
            if m:
                codes.add(m.group(1))
        src = "The Weather Company" if "Weather Company" in txt or any(_is_weather_com(s.get("url")) for s in r["settlement_sources"] or []) \
            else ("NWS Daily Climate Report" if codes else None)
        for c in codes:
            e = out.setdefault(c, {"station": c, "kalshi_series": set(), "polymarket_cities": set(), "kalshi_sources": set()})
            e["kalshi_series"].add(r["series_ticker"])
            if src:
                e["kalshi_sources"].add(src)
    for line in (D / "polymarket_rules.jsonl").read_text().splitlines():
        r = json.loads(line)
        m = re.search(r"metar\?ids=K([A-Z]{3})", r.get("resolutionSource") or "")
        if m and "temperature" in (r["title"] or "").lower():
            c = m.group(1)
            e = out.setdefault(c, {"station": c, "kalshi_series": set(), "polymarket_cities": set(), "kalshi_sources": set()})
            e["polymarket_cities"].add(re.sub(r"^(Highest|Lowest) temperature in | on .*$", "", r["title"]))
    return out


def fetch(st, year):
    p = CLI / f"CLI{st}_{year}.txt.gz"
    today = datetime.now(timezone.utc).date()
    final = date(year, 12, 31) < today - timedelta(days=3)
    if p.exists() and final:
        return gzip.open(p, "rt").read()
    t = get(IEM, {"pil": f"CLI{st}", "sdate": f"{year}-01-01", "edate": f"{year + 1}-01-03", "fmt": "text",
                  "limit": 9999}, limiter=lim, as_json=False, timeout=180)
    with gzip.open(p, "wt") as f:
        f.write(t)
    return t


def parse(text, st):
    parts = re.split(r"(?m)^(?=CDUS\d\d [A-Z]{4} \d{6})", text)
    rows = []
    for p in parts:
        hdr = re.search(r"(?m)^(\d{3,4}) (AM|PM) ([A-Z]{3,4}) [A-Z]{3} ([A-Z]{3}) (\d{1,2}) (\d{4})\s*$", p)
        summ = re.search(r"CLIMATE SUMMARY FOR ([A-Z]+) (\d{1,2}) (\d{4})", p)
        if not hdr or not summ:
            continue
        hm, ap, tz, mon, dd, yy = hdr.groups()
        hh, mm = int(hm[:-2]), int(hm[-2:])
        hh = hh % 12 + (12 if ap == "PM" else 0)
        if tz not in TZ:
            continue
        issued = datetime.strptime(f"{yy}-{MONTHS[mon]:02d}-{int(dd):02d} {hh:02d}:{mm:02d} {TZ[tz]}", "%Y-%m-%d %H:%M %z").astimezone(timezone.utc)
        cmon = next((v for k, v in MONTHS.items() if summ.group(1).startswith(k)), None)
        if not cmon:
            continue
        cday = date(int(summ.group(3)), cmon, int(summ.group(2)))
        intraday = "VALID TODAY AS OF" in p or "VALID AS OF" in p and "TODAY" in p.split("VALID AS OF")[1][:40]
        tsec = p.split("TEMPERATURE (F)", 1)
        hi = lo = None
        if len(tsec) == 2:
            mx = re.search(r"(?m)^\s+MAXIMUM\s+(-?\d+|MM)", tsec[1])
            mn = re.search(r"(?m)^\s+MINIMUM\s+(-?\d+|MM)", tsec[1])
            hi = int(mx.group(1)) if mx and mx.group(1) != "MM" else None
            lo = int(mn.group(1)) if mn and mn.group(1) != "MM" else None
        pr = re.search(r"(?m)^PRECIPITATION \(IN\)\s*\n\s+(?:TODAY|YESTERDAY)\s+([\d\.]+|T|MM)", p)
        precip = None if not pr or pr.group(1) == "MM" else (0.0001 if pr.group(1) == "T" else float(pr.group(1)))
        corrected = bool(re.search(r"(?m)^CDUS\d\d [A-Z]{4} \d{6} (CC[A-Z]|RR[A-Z]|AA[A-Z])", p))
        rows.append(dict(station=st, climate_date=cday, issued_ts=issued, intraday=bool(intraday), high_f=hi, low_f=lo,
                         precip_in=precip, corrected=corrected))
    return rows


def main():
    sts = stations()
    years = range(START_YEAR, datetime.now(timezone.utc).year + 1)
    allrows = []
    for st in sorted(sts):
        for y in years:
            allrows += parse(fetch(st, y), st)
        print(st, len(allrows), flush=True)
    con = db()
    con.register("r", pa.Table.from_pylist(allrows))
    meta = [dict(station=k, kalshi_series=", ".join(sorted(v["kalshi_series"])) or None,
                 kalshi_settlement_source=", ".join(sorted(v["kalshi_sources"])) or None,
                 polymarket_cities=", ".join(sorted(v["polymarket_cities"])) or None) for k, v in sts.items()]
    con.register("meta", pa.Table.from_pylist(meta))
    write_table(con, """
    with f as (
      select * from r where not intraday and issued_ts::DATE > climate_date
      qualify row_number() over (partition by station, climate_date order by issued_ts desc, corrected desc) = 1),
    n as (select station, climate_date, count(*) n_reports, count(*) filter (where intraday) n_intraday from r group by all),
    i as (select * from r where intraday
          qualify row_number() over (partition by station, climate_date order by issued_ts desc) = 1)
    select n.station, 'CLI' || n.station as cli_product, n.climate_date,
           coalesce(f.high_f, null) high_f, f.low_f, f.precip_in, f.issued_ts::TIMESTAMP as final_issued_ts,
           f.corrected as final_is_correction, f.station is not null as has_final,
           i.high_f intraday_high_f, i.low_f intraday_low_f, i.issued_ts::TIMESTAMP intraday_issued_ts,
           n.n_reports, meta.kalshi_series, meta.kalshi_settlement_source, meta.polymarket_cities,
           'NWS Daily Climate Report via Iowa Environmental Mesonet' as source
    from n left join f using (station, climate_date) left join i using (station, climate_date)
    left join meta on meta.station = n.station
    where n.climate_date >= DATE '2021-01-01'""", "pm_weather_settle", ["station", "climate_date"])


if __name__ == "__main__":
    main()
