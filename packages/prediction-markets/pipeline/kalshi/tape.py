"""Stream Kalshi's daily reporting files one day at a time and reduce them.

For each reporting day D (a US Eastern calendar day, as Kalshi files them):
  trade_data_D  -> work/kalshi/tape/hourly/D.parquet   market x UTC hour, non-combo
                -> work/kalshi/tape/daily/D.parquet    market x day, non-combo
                -> work/kalshi/tape/series/D.parquet   report series x day, every trade incl. combos
  market_data_D -> work/kalshi/tape/oi/D.parquet       market x day, non-combo, rows with OI or volume
                -> work/kalshi/tape/mdsum/D.parquet    report series x day: markets listed/active, OI

Downloads are deleted once the day's outputs are written. A day is done when
work/kalshi/tape/done/D exists, so a stopped run resumes where it left off.

Usage: tape.py [--workers N] [--start YYYY-MM-DD] [--end YYYY-MM-DD] [--worker-index i]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ASSETS, RAW, WORK, download_parts, duck  # noqa: E402

TAPE = WORK / "tape"
BULK = RAW / "bulk"
OUTS = ["hourly", "daily", "series", "oi", "mdsum"]
for d in OUTS + ["done", "missing", "log"]:
    (TAPE / d).mkdir(parents=True, exist_ok=True)
BULK.mkdir(parents=True, exist_ok=True)

COMBO = "(report_ticker like 'KXMVE%' or ticker_name like 'KXMVE%')"

TRADE_COLS = "{'ticker_name':'VARCHAR','report_ticker':'VARCHAR','date':'DATE','create_ts':'TIMESTAMP','contracts_traded':'DOUBLE','price':'DOUBLE'}"
MD_COLS = ("{'date':'DATE','ticker_name':'VARCHAR','report_ticker':'VARCHAR','payout_type':'VARCHAR',"
           "'open_interest':'DOUBLE','daily_volume':'DOUBLE','block_volume':'DOUBLE','high':'DOUBLE','low':'DOUBLE','status':'VARCHAR'}")


def fetch(kind: str, day: str) -> Path | None:
    for ext in ("json.gz", "json"):
        dest = BULK / f"{kind}_{day}.{ext}"
        code = download_parts(f"{ASSETS}/{kind}_{day}.{ext}", dest, parts=2)
        if code == 200:
            return dest
    return None


def copy(con, sql: str, out: Path) -> int:
    tmp = out.with_suffix(".parquet.tmp")
    con.execute(f"copy ({sql}) to '{tmp}' (format parquet, compression zstd)")
    os.replace(tmp, out)
    return con.execute(f"select count(*) from '{out}'").fetchone()[0]


def do_day(con, day: str) -> dict:
    info = {"day": day}
    t0 = time.time()
    tf = fetch("trade_data", day)
    info["trade_file"] = tf.name if tf else None
    info["trade_bytes"] = tf.stat().st_size if tf else 0
    con.execute("drop table if exists t")
    if tf:
        con.execute(f"create table t as select * from read_json('{tf}', format='array', columns={TRADE_COLS}, maximum_object_size=10000000)")
        tf.unlink()
    else:
        con.execute(f"create table t as select * from read_json('/dev/null', format='array', columns={TRADE_COLS}) limit 0")
    # The first three files (2021-06-30 to 2021-07-02) give prices in cents, no create_ts and placeholder
    # tickers such as CPI-0001: convert the prices; the rows count in the series totals but, having no time,
    # not in the hourly and daily bars.
    info["cents_rows"] = con.execute("select count(*) from t where price > 1").fetchone()[0]
    con.execute("update t set price = price / 100.0 where price > 1")
    # Keep only trades inside this day's own US Eastern window. Kalshi's 2026-03-08 file repeats the
    # first hour of 2026-03-09 (the same trades appear in both files); this drops the copy.
    from zoneinfo import ZoneInfo
    d0 = dt.datetime.fromisoformat(day).replace(tzinfo=ZoneInfo("America/New_York"))
    d1 = (dt.datetime.fromisoformat(day) + dt.timedelta(days=1)).replace(tzinfo=ZoneInfo("America/New_York"))
    w0 = d0.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    w1 = d1.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    info["outside_window"] = con.execute(
        f"select count(*) from t where create_ts < TIMESTAMP '{w0}' or create_ts >= TIMESTAMP '{w1}'").fetchone()[0]
    con.execute(f"delete from t where create_ts < TIMESTAMP '{w0}' or create_ts >= TIMESTAMP '{w1}'")  # null create_ts stays
    # Hours the files leave out (see patch_hours.py) come from the trades API.
    patch = TAPE / "patch" / f"{day}.parquet"
    if patch.exists():
        info["patched_trades"] = con.execute(f"""insert into t select ticker_name, report_ticker, date::date,
            create_ts::timestamptz::timestamp, contracts_traded, price from read_parquet('{patch}')
            where create_ts::timestamptz::timestamp >= TIMESTAMP '{w0}' and create_ts::timestamptz::timestamp < TIMESTAMP '{w1}'""").fetchone()[0]
    n, nnull, ndate = con.execute(
        f"select count(*), count(*) filter (where ticker_name is null or create_ts is null or contracts_traded is null or price is null),"
        f" count(*) filter (where date <> DATE '{day}') from t").fetchone()
    info.update(trades=n, trade_null_rows=nnull, trade_other_date=ndate)
    # Hourly bars. Close and open: contract-weighted mean of the trades at the last (first)
    # timestamp in the hour, so simultaneous fills of one sweep break ties the same way every run.
    con.execute(f"""
        create or replace temp table h as
        with nc as (select ticker_name, create_ts, contracts_traded c, price p from t
                    where not {COMBO} and ticker_name is not null and create_ts is not null and price is not null),
        g as (select ticker_name, date_trunc('hour', create_ts) hour_ts, count(*) trades, sum(c) contracts,
                     sum(c*p) premium, min(p) low, max(p) high, min(create_ts) first_ts, max(create_ts) last_ts
              from nc group by all),
        lc as (select g.ticker_name, g.hour_ts, sum(nc.c*nc.p)/nullif(sum(nc.c),0) cw, avg(nc.p) pa
               from g join nc on nc.ticker_name=g.ticker_name and nc.create_ts=g.last_ts group by all),
        fc as (select g.ticker_name, g.hour_ts, sum(nc.c*nc.p)/nullif(sum(nc.c),0) cw, avg(nc.p) pa
               from g join nc on nc.ticker_name=g.ticker_name and nc.create_ts=g.first_ts group by all)
        select g.ticker_name market_id, g.hour_ts, g.trades, g.contracts, g.premium,
               g.premium/nullif(g.contracts,0) vwap, coalesce(fc.cw, fc.pa) open, coalesce(lc.cw, lc.pa) close,
               g.high, g.low, g.first_ts, g.last_ts
        from g left join lc using (ticker_name, hour_ts) left join fc using (ticker_name, hour_ts)
    """)
    info["hourly_rows"] = copy(con, "select * from h order by market_id, hour_ts", TAPE / "hourly" / f"{day}.parquet")
    info["daily_rows"] = copy(con, f"""
        select market_id, DATE '{day}' as day, sum(trades)::bigint trades, sum(contracts) contracts, sum(premium) premium,
               sum(premium)/nullif(sum(contracts),0) vwap,
               arg_min(open, hour_ts) open, arg_max(close, hour_ts) close, max(high) high, min(low) low,
               min(first_ts) first_ts, max(last_ts) last_ts
        from h group by market_id order by market_id""", TAPE / "daily" / f"{day}.parquet")
    info["series_rows"] = copy(con, f"""
        select coalesce(nullif(report_ticker,''), split_part(ticker_name,'-',1)) report_ticker, DATE '{day}' as day,
               {COMBO} is_combo, count(*) trades, sum(contracts_traded) contracts, sum(contracts_traded*price) premium,
               count(distinct ticker_name) markets_traded
        from t group by all order by 1, 3""", TAPE / "series" / f"{day}.parquet")
    con.execute("drop table if exists t; drop table if exists h")

    # From 2025-10-01 to 2026-07-31 Kalshi published market_data as plain JSON of 0.5 to 2.1 GB a day
    # (about 250 GB in all, mostly combo rows). There we take it only on Sundays and month ends;
    # open interest per market for those months is therefore weekly. Kalshi's own category open
    # interest (daily.json) stays daily.
    d = dt.date.fromisoformat(day)
    heavy_era = dt.date(2025, 10, 1) <= d <= dt.date(2026, 7, 31)
    month_end = (d + dt.timedelta(days=1)).day == 1
    if heavy_era and not (d.weekday() == 6 or month_end):
        mf = None
        info["market_skipped"] = True
    else:
        mf = fetch("market_data", day)
    info["market_file"] = mf.name if mf else None
    info["market_bytes"] = mf.stat().st_size if mf else 0
    if mf:
        con.execute(f"create table m as select * from read_json('{mf}', format='array', columns={MD_COLS}, maximum_object_size=10000000)")
        mf.unlink()
    else:
        con.execute(f"create table m as select * from read_json('/dev/null', format='array', columns={MD_COLS}) limit 0")
    info["md_rows"] = con.execute("select count(*) from m").fetchone()[0]
    info["oi_rows"] = copy(con, f"""
        select ticker_name market_id, DATE '{day}' as day, open_interest, daily_volume, block_volume,
               high/100.0 high, low/100.0 low, status
        from m where not {COMBO} and (coalesce(open_interest,0) > 0 or coalesce(daily_volume,0) > 0)
        order by 1""", TAPE / "oi" / f"{day}.parquet")
    info["mdsum_rows"] = copy(con, f"""
        select coalesce(nullif(report_ticker,''), split_part(ticker_name,'-',1)) report_ticker, DATE '{day}' as day,
               {COMBO} is_combo, count(*) markets_listed,
               count(*) filter (where status='active') markets_active,
               count(*) filter (where status not in ('finalized','settled')) markets_not_final,
               sum(open_interest) filter (where status not in ('finalized','settled')) oi_not_final,
               sum(open_interest) oi_all, sum(daily_volume) daily_volume, sum(block_volume) block_volume
        from m group by all order by 1, 3""", TAPE / "mdsum" / f"{day}.parquet")
    con.execute("drop table if exists m")
    info["seconds"] = round(time.time() - t0, 1)
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2021-06-28")
    ap.add_argument("--end", required=True)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--worker-index", type=int, default=0)
    ap.add_argument("--memory", default="3GB")
    ap.add_argument("--threads", type=int, default=2)
    a = ap.parse_args()
    con = duck(a.memory, a.threads)
    d0, d1 = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    days = [(d1 - dt.timedelta(days=i)).isoformat() for i in range((d1 - d0).days + 1)]
    days = [d for i, d in enumerate(days) if i % a.workers == a.worker_index]
    log = open(TAPE / "log" / f"worker{a.worker_index}.jsonl", "a")
    for day in days:
        if (TAPE / "done" / day).exists():
            continue
        try:
            info = do_day(con, day)
        except Exception as e:  # stop this day, keep going; the log says what failed
            info = {"day": day, "error": repr(e), "trace": traceback.format_exc()[-1500:]}
            log.write(json.dumps(info) + "\n"); log.flush()
            for p in BULK.glob(f"*_{day}.json*"):
                p.unlink()
            continue
        if not info.get("trade_file") or (not info.get("market_file") and not info.get("market_skipped")):
            (TAPE / "missing" / day).write_text(json.dumps(info))
        (TAPE / "done" / day).write_text(json.dumps(info))
        log.write(json.dumps(info) + "\n"); log.flush()


if __name__ == "__main__":
    main()
