"""Spot-check named markets against Kalshi's own record (market endpoint and daily candles).

Usage: spotcheck.py TICKER [TICKER ...]
Prints, per market: our result, settled value, contracts and premium from the tape; the API's result,
settlement and volume_fp; and the daily price path compared day by day (our tape close against the
API's daily candle close, both on the same UTC-day-end basis where possible).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, HttpError, duck, get_json  # noqa: E402


def api_market(t: str):
    for path in (f"/historical/markets/{t}", f"/markets/{t}"):
        try:
            return path, get_json(path, {})["market"]
        except HttpError as e:
            if e.status != 404:
                raise
    return None, None


def candles(t: str, series: str, hist: bool, lo: int, hi: int):
    out = []
    step = 4900 * 86400
    s = lo
    while s < hi:
        e = min(hi, s + step)
        path = f"/historical/markets/{t}/candlesticks" if hist else f"/series/{series}/markets/{t}/candlesticks"
        js = get_json(path, {"start_ts": s, "end_ts": e, "period_interval": 1440}, cost=50)
        out += js.get("candlesticks") or []
        s = e
    return out


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def main() -> None:
    con = duck("2GB", 2)
    for t in sys.argv[1:]:
        print("=" * 100)
        print(t)
        row = con.execute(f"""select market_id, event_id, series_id, category, result_flag, settled_value, status,
            open_ts, scheduled_close_ts, scheduled_close_basis, close_ts, volume_notional, volume_premium, n_trades,
            api_volume_contracts, is_multi from '{TABLES}/pm_markets_kalshi.parquet' where market_id = ?""", [t]).fetchone()
        cols = ["market_id", "event_id", "series_id", "category", "result_flag", "settled_value", "status", "open_ts",
                "scheduled_close_ts", "scheduled_close_basis", "close_ts", "volume_notional", "volume_premium",
                "n_trades", "api_volume_contracts", "is_multi"]
        print("ours:", dict(zip(cols, row)) if row else None)
        path, m = api_market(t)
        if not m:
            print("api: not found")
            continue
        print("api:", path, {k: m.get(k) for k in ("result", "settlement_value_dollars", "volume_fp", "open_time",
                                                     "close_time", "status")})
        series = row[2] if row else t.split("-")[0]
        import datetime as dt
        lo = int(dt.datetime.fromisoformat(m["open_time"].replace("Z", "+00:00")).timestamp())
        hi = int(dt.datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")).timestamp()) + 86400
        cs = candles(t, series, path.startswith("/historical"), lo, hi)
        api_vol = sum(f(c.get("volume_fp") or c.get("volume")) or 0 for c in cs)
        con.execute("create or replace temp table api (end_ts bigint, close double, vol double)")
        con.executemany("insert into api values (?,?,?)", [
            (c["end_period_ts"], f((c.get("price") or {}).get("close_dollars") or (c.get("price") or {}).get("close")),
             f(c.get("volume_fp") or c.get("volume"))) for c in cs])
        # The API's daily candle ends at midnight US Eastern, the same day Kalshi's tape uses; compare each
        # candle with our daily row for that Eastern day.
        cmp = con.execute(f"""
            with o as (select day, close, notional from read_parquet('{TABLES}/pm_price_daily_kalshi/*.parquet')
                       where market_id = ? and trades > 0),
                 a as (select ((to_timestamp(end_ts - 1) at time zone 'America/New_York'))::date as day, close, vol from api)
            select count(a.close) days_api_traded, count(o.close) days_ours,
                   count(*) filter (where a.close is not null and o.close is not null) days_both,
                   avg(abs(o.close - a.close)) filter (where a.close is not null and o.close is not null) mean_abs_close_diff,
                   max(abs(o.close - a.close)) filter (where a.close is not null and o.close is not null) max_abs_close_diff,
                   sum(a.vol) api_vol, sum(o.notional) our_vol,
                   count(*) filter (where abs(coalesce(a.vol,0) - coalesce(o.notional,0)) > 1) days_vol_differ
            from a full outer join o using (day)""", [t]).fetchone()
        diffs = con.execute(f"""
            with o as (select day, notional from read_parquet('{TABLES}/pm_price_daily_kalshi/*.parquet') where market_id = ?),
                 a as (select ((to_timestamp(end_ts - 1) at time zone 'America/New_York'))::date as day, vol from api)
            select day, a.vol, o.notional from a full outer join o using (day)
            where abs(coalesce(a.vol,0) - coalesce(o.notional,0)) > 1 order by abs(coalesce(a.vol,0) - coalesce(o.notional,0)) desc limit 4""", [t]).fetchall()
        print("api daily candles:", len(cs), "sum volume", api_vol)
        print("compare (api days traded, our days, both, mean|close diff|, max|close diff|, api vol, our vol, days vol differ):", cmp)
        print("largest daily volume gaps (day, api, ours):", diffs)
        path_rows = con.execute(f"""select day, close, vwap, high, low, trades, notional, premium, open_interest
            from read_parquet('{TABLES}/pm_price_daily_kalshi/*.parquet') where market_id = ? and trades > 0
            order by notional desc limit 3""", [t]).fetchall()
        print("biggest days (day, close, vwap, high, low, trades, notional, premium, OI):")
        for r in path_rows:
            print("   ", r)
        hz = con.execute(f"""select horizon, ts, price, price_basis, spread, premium_to_date, is_thin
            from '{TABLES}/pm_horizon_kalshi.parquet' where market_id = ? order by ts""", [t]).fetchall() \
            if (TABLES / "pm_horizon_kalshi.parquet").exists() else []
        print("horizons:")
        for r in hz:
            print("   ", r)


if __name__ == "__main__":
    main()
