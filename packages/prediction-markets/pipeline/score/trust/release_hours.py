"""The week before a scheduled number: pm_app_release_hours.

For every Fed decision, CPI release and payrolls release that Kalshi listed and settled, the price on what happened,
at set hours over the week before the number came out. Kalshi closes these markets at the release, so the
series ends there: it says how much the price knew before the number, not how it reacted after.

- The number's time: the FOMC statement (pm_fomc.statement_ts) and the BLS release (pm_bls_releases.release_ts for
  cpi_yoy_nsa). Payrolls have no release time in pm_bls_releases, so they take a minute after Kalshi's scheduled close,
  which Kalshi sets a minute before the release. A Fed meeting without a statement time is left out.
- Markets: Kalshi's KXFEDDECISION (one market per outcome), KXCPIYOY and KXPAYROLLS ("above x" ladders), settled
  at 0 or 1. Each event keeps only the markets still in doubt a week before, priced from 5 to 95 cents then, so
  a ladder's far rungs that were already settled in all but name do not swamp the average.
- The hours: 168 (a week), 120, 96, 72, 48, 36, 24, 18, 12, 6, 3, 2, 1 and 0.
- The price at k hours before: the trade price of the newest hour bucket in pm_price_hourly_kalshi that ended at
  least k hours before the number (k = 0 is the last hour before it), and no older than 7 days.
- The price on what happened: the price where the market settled Yes, 1 minus it where it settled No. A row is the
  average over the event's markets in doubt that have a price at that hour.

Reads pm_markets_kalshi, pm_price_hourly_kalshi, pm_fomc and pm_bls_releases. Writes pm_app_release_hours, one row
per series, event and hour (14 hours an event at most). Run after the Kalshi and open-data builders.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import duck, t, write  # noqa: E402

# the hours before the number a row is taken at, from a week out to the last hour; the markets in doubt are those
# priced 5 to 95 cents a week out
HOURS = [168, 120, 96, 72, 48, 36, 24, 18, 12, 6, 3, 2, 1, 0]
SERIES = {"KXFEDDECISION": ("fed", "Fed decisions"), "KXCPIYOY": ("cpi", "Inflation, CPI"), "KXPAYROLLS": ("payrolls", "Jobs, payrolls")}
MON = "['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC']"


def build(con) -> None:
    con.execute(f"""create temp table mk as
        select market_id, event_id, series_id, settled_value,
               make_date(2000 + try_cast(regexp_extract(event_id, '-(\\d{{2}})[A-Z]{{3}}', 1) as int),
                         list_position({MON}, regexp_extract(event_id, '-\\d{{2}}([A-Z]{{3}})', 1)), 1) ev_month
        from {t('pm_markets_kalshi')}
        where series_id in ({", ".join(f"'{s}'" for s in SERIES)}) and settled_value in (0, 1)""")
    con.execute(f"""create temp table close as
        select event_id, max(scheduled_close_ts) close_ts from {t('pm_markets_kalshi')} semi join mk using (event_id) group by 1""")
    # the number's time: a Fed event names its meeting's month; a CPI or payrolls event names its reference month
    con.execute(f"""create temp table ev as
        select distinct m.event_id, m.series_id, f.statement_ts release_ts
        from mk m join {t('pm_fomc')} f on m.series_id = 'KXFEDDECISION'
          and date_trunc('month', f.meeting_date) = m.ev_month and f.statement_ts is not null
          and not coalesce(f.is_notation_vote, false)
        union all
        select distinct m.event_id, m.series_id, coalesce(r.release_ts, c.close_ts + interval 1 minute)
        from mk m join close c using (event_id)
        left join {t('pm_bls_releases')} r on r.reference_month = m.ev_month
          and r.series = case m.series_id when 'KXCPIYOY' then 'cpi_yoy_nsa' when 'KXPAYROLLS' then 'payrolls_mom_change' end
        where m.series_id in ('KXCPIYOY', 'KXPAYROLLS')""")
    con.execute(f"""create temp table hr as
        select h.market_id, h.hour_ts, h.price from {t('pm_price_hourly_kalshi')} h
        semi join mk using (market_id) where h.price is not null""")
    con.execute(f"""create temp table at_k as
        select m.market_id, m.event_id, e.series_id, e.release_ts, m.settled_value, k.k hours_before,
               (select arg_max(h.price, h.hour_ts) from hr h
                 where h.market_id = m.market_id and h.hour_ts + interval 1 hour <= e.release_ts - k.k * interval 1 hour
                   and h.hour_ts >= e.release_ts - (k.k * interval 1 hour) - interval 7 day) price
        from mk m join ev e using (event_id) cross join (select unnest({HOURS}) k) k""")
    con.execute(f"""create temp table doubt as
        select market_id from at_k where hours_before = {max(HOURS)} and price between 0.05 and 0.95""")
    labels = " ".join(f"when '{s}' then '{lab}'" for s, (_, lab) in SERIES.items())
    keys = " ".join(f"when '{s}' then '{k}'" for s, (k, _) in SERIES.items())
    write(con, f"""
        select case series_id {keys} end series, case series_id {labels} end series_label, event_id,
               release_ts::timestamptz release_ts, hours_before::bigint hours_before, count(*)::bigint n_markets,
               avg(case when settled_value = 1 then price else 1 - price end) price_on_outcome, false is_sample
        from at_k semi join doubt using (market_id)
        where price is not null
        group by all
        order by series, release_ts, hours_before""", "pm_app_release_hours", ["series", "event_id", "hours_before"])


def main() -> None:
    con = duck()
    build(con)


if __name__ == "__main__":
    main()
