"""Plan CLOB price fetches from the Gamma chunks written so far (rerun as more land; done markets are skipped).

prio 1: not sports, crypto or weather (politics, elections incl. the 2026 midterm races, Fed, economy, world,
        culture, tech, finance), ordered by volume.
prio 2: weather and anything left that is not sports or crypto.
prio 3: sports and crypto, an even sample per month of scheduled close (SAMPLE_PER_MONTH by volume rank within
        the month, so every month is covered before any month gets more).
Hourly (15-day windows) for $100,000 or more notional: the whole life when it is 45 days or less, else the first 8
and last 35 days (where h1, h7, h30 and open_plus_7 fall; h90 and h180 use the daily series). Daily (interval=max)
for $10,000 to $100,000 and for long $100,000+ markets. Markets of $1,000 to $10,000 get a daily series only when
they lived past the on-chain dump (4 Oct 2026); before that their horizons use on-chain VWAP. This is a time
budget: at about 2 markets a second under the 4-connection rule, every $1,000+ market would take 14 hours.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, duck, log

SPORTS = "['sports','esports','games','soccer','basketball','nba','nfl','tennis','football','hockey','nhl','mlb','baseball','cricket','ufc','golf','f1','formula1','mma','boxing','ncaa','cfb','epl','premier-league','counter-strike-2','dota-2','league-of-legends','valorant','chess']"
CRYPTO = "['crypto','crypto-prices','bitcoin','ethereum','solana','xrp','ripple','dogecoin','up-or-down','bnb','hype','zcash']"
WEATHER = "['weather','daily-temperature','highest-temperature','lowest-temperature','climate-science','snow-storm','hurricanes','earthquakes']"
SAMPLE_PER_MONTH = int(sys.argv[1]) if len(sys.argv) > 1 else 400
HOURLY_MIN = 100_000  # hourly midpoints for $100,000+ notional (time budget); on-chain trade-hours cover $10,000+
CUTOFF_S = 1791158400  # 2026-10-05: markets living past the on-chain dump need CLOB prices even when small


def markets_sql(src, now):
    """Gamma rows (gamma_markets.reduce_market's columns) of $1,000 or more with a Yes token, as the plan reads them."""
    return f"""
        select market_id, token_yes, volume_num vol,
               -- game markets carry the kick-off as startDate; trading opens at creation
               epoch(least(try_cast(start_date as timestamptz), try_cast(created_at as timestamptz)))::bigint start_s,
               least({now}, epoch(coalesce(try_cast(replace(closed_time, '+00', '+00:00') as timestamptz),
                                           try_cast(end_date as timestamptz), to_timestamp({now})))::bigint) end_s,
               end_date,
               list_has_any(tag_slugs, {SPORTS}) or sports_market_type is not null is_sports,
               list_has_any(tag_slugs, {CRYPTO}) or crypto_config_id is not null is_crypto,
               list_has_any(tag_slugs, {WEATHER}) is_weather
        from {src}
        where token_yes is not null and volume_num >= 1000
        qualify row_number() over (partition by market_id order by updated_at desc nulls last) = 1"""


def plan_sql(sample):
    """The plan over table m; `sample` is the condition a priority-3 (sports and crypto) market must meet, with rk
    its rank by volume within its priority and month of scheduled close."""
    return f"""
        with p as (
          select *, case when not is_sports and not is_crypto and not is_weather then 1
                         when not is_sports and not is_crypto then 2 else 3 end prio
          from m),
        r as (select *, row_number() over (partition by prio, substr(end_date, 1, 7) order by vol desc, market_id) rk from p)
        select market_id, token_yes, start_s, end_s,
               (vol < {HOURLY_MIN} or end_s - start_s > 45 * 86400) and (vol >= 10000 or end_s >= {CUTOFF_S}) want_daily,
               vol >= {HOURLY_MIN} want_hourly, prio,
               case when prio = 3 then rk * 1e12 - vol else -vol end "order"
        from r where (prio < 3 or {sample})
          and (vol >= 10000 or end_s >= {CUTOFF_S})"""


def main():
    c = duck()
    now = int(time.time())
    src = f"read_parquet('{WORK}/gamma/*.parquet')"
    c.execute(f"create table m as {markets_sql(src, now)}")
    c.execute(f"create table plan as {plan_sql(f'rk <= {SAMPLE_PER_MONTH}')}")
    c.execute(f"copy plan to '{WORK}/clob/plan.parquet' (format parquet)")
    print(c.sql("""select prio, count(*) n, count(*) filter (where want_hourly) hourly,
                   sum(case when want_hourly then least(4, ceil((end_s - start_s + 7200) / (15 * 86400.0))) else 0 end + case when want_daily then 1 else 0 end)::bigint calls
                   from plan group by 1 order by 1"""))
    log("plan written")


if __name__ == "__main__":
    (WORK / "clob").mkdir(parents=True, exist_ok=True)
    main()
