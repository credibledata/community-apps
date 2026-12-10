"""pm_app_multi_sums: the raw sum of Yes prices across the outcomes of one multi-outcome event at h7.

Source: pm_horizon_scored when the score-trust builder has written it (its anchored h7); otherwise the venue horizon
tables with the anchor guard applied here. Which one was used is printed and recorded in the doc.

Event rule (venue tables):
- multi-outcome: Kalshi `is_multi` (mutually exclusive, more than one market); Polymarket `is_multi` (negRisk, more
  than one market). Manifold is left out: its multiple-choice market maker holds answers summing to exactly one, and
  its per-answer prices in pm_horizon_manifold are each answer's own last bet, often weeks apart, so their sum
  measures staleness, not overround.
- h7 time: every priced market of the event must share one h7 time (within an hour), so the sum is one moment.
- complete: every market of the event that was live at that time (opened before it, not closed, and traded at some
  point in its life; Manifold: has a path) has an h7 price. Otherwise the event is left out.
- one moment: the quotes summed were observed within an hour of each other and on one basis (Polymarket mixes
  hourly midpoints and daily snapshots taken up to a day apart; those events are left out).
- with pm_horizon_scored: its h7 (re-anchored to the decision time where one is known) is used, and an event is left
  out if any of its points was dropped there (after the anchor or after the answer).
- quoted: the table keeps events whose every price is a quote midpoint (Kalshi candle midpoint; Polymarket CLOB
  midpoint or its daily snapshot) or, for Manifold, the market maker's probability. Trade VWAPs over 24 hours are
  not summed: outcomes traded at different moments do not add to one price. Counts with VWAPs are printed.
- guard (DESIGN.md anchor rule, for markets with no known decision time): an event whose top outcome is priced at
  0.99 or more at h7 already had its answer public; it is dropped and counted.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, connect, t, write


def from_venues(c, scored=False):
    if scored:
        kh_src = f"""(select market_id, ts, price_raw as price, price_basis, spread, price_raw + spread / 2 as ask,
                      ts as quote_ts, drop_reason from {t('pm_horizon_scored')} where venue = 'kalshi' and horizon = 'h7'
                      and price_raw is not null)"""
        ph_src = f"""(select market_id, ts, price_raw as price, price_basis, ts as price_obs_ts, true as is_multi, drop_reason
                      from {t('pm_horizon_scored')} where venue = 'polymarket' and horizon = 'h7' and price_raw is not null)"""
    else:
        kh_src = f"(select *, cast(null as varchar) drop_reason from {t('pm_horizon_kalshi')} where horizon = 'h7')"
        ph_src = f"(select *, cast(null as varchar) drop_reason from {t('pm_horizon_polymarket')} where horizon = 'h7')"
    c.execute(f"""
    create or replace temp table ev_prices as
    -- Kalshi
    with km as (select m.market_id, m.event_id, m.open_ts, m.close_ts, m.first_trade_ts
                from {t('pm_markets_kalshi')} m join {t('pm_events_kalshi')} e using (event_id) where e.is_multi),
    kh as (select h.market_id, h.ts, h.price, h.price_basis, h.spread, h.ask, h.quote_ts as obs_ts, h.drop_reason from {kh_src} h
           where h.market_id in (select market_id from km)),
    k_ev_ts as (select km.event_id, min(kh.ts) ts, max(kh.ts) ts_max from kh join km using (market_id) group by 1),
    k as (
      select 'kalshi' venue, e.event_id, e.ts, e.ts_max,
             count(*) filter (where km.first_trade_ts is not null and km.first_trade_ts <= coalesce(km.close_ts, e.ts) and km.open_ts <= e.ts and (km.close_ts is null or km.close_ts > e.ts)) n_live,
             count(kh.price) filter (where km.open_ts <= e.ts and (km.close_ts is null or km.close_ts > e.ts)) n_priced,
             count(*) filter (where kh.price_basis = 'midpoint') n_mid,
             sum(kh.price) sum_price, max(kh.price) max_price, sum(kh.ask) sum_ask, count(kh.drop_reason) n_dropped, count(distinct kh.price_basis) n_basis,
             max(kh.obs_ts) - min(kh.obs_ts) obs_spread
      from k_ev_ts e join km using (event_id) left join kh using (market_id) group by all),
    -- Polymarket
    pm as (select m.market_id, m.event_id, m.open_ts, coalesce(m.settled_ts, m.scheduled_close_ts) as end_ts, m.first_trade_ts
           from {t('pm_markets_polymarket')} m join {t('pm_events_polymarket')} e using (event_id) where e.is_multi),
    ph as (select market_id, ts, price, price_basis, price_obs_ts as obs_ts, drop_reason from {ph_src} where is_multi),
    p_ev_ts as (select pm.event_id, min(ph.ts) ts, max(ph.ts) ts_max from ph join pm using (market_id) group by 1),
    p as (
      select 'polymarket' venue, e.event_id, e.ts, e.ts_max,
             count(*) filter (where pm.first_trade_ts is not null and pm.open_ts <= e.ts and (pm.end_ts is null or pm.end_ts > e.ts)) n_live,
             count(ph.price) filter (where pm.open_ts <= e.ts and (pm.end_ts is null or pm.end_ts > e.ts)) n_priced,
             count(*) filter (where ph.price_basis in ('midpoint', 'midpoint_daily_snapshot')) n_mid,
             sum(ph.price) sum_price, max(ph.price) max_price, cast(null as double) sum_ask, count(distinct ph.price_basis) n_basis, count(ph.drop_reason) n_dropped,
             max(ph.obs_ts) - min(ph.obs_ts) obs_spread
      from p_ev_ts e join pm using (event_id) left join ph using (market_id) group by all)
    select * from k union all select * from p
    """)
    c.sql("""select venue, count(*) events,
               count(*) filter (where ts_max - ts <= interval 1 hour) same_ts,
               count(*) filter (where ts_max - ts <= interval 1 hour and n_priced >= n_live and n_priced >= 2) complete,
               count(*) filter (where ts_max - ts <= interval 1 hour and n_priced >= n_live and n_priced >= 2 and n_mid = n_priced) complete_quoted,
               count(*) filter (where ts_max - ts <= interval 1 hour and n_priced >= n_live and n_priced >= 2 and n_mid = n_priced and max_price >= 0.99) guard_dropped
             from ev_prices group by 1 order by 1""").show()
    c.sql("""select venue, quantile_cont(sum_price, [0.1, 0.25, 0.5, 0.75, 0.9]) q, count(*) n
             from ev_prices where ts_max - ts <= interval 1 hour and n_priced >= n_live and n_priced >= 2 and max_price < 0.99
             group by 1 order by 1""").show()
    c.sql("""select venue, count(*) n, round(median(sum_ask), 4) med_ask_sum, round(avg(sum_ask), 4) mean_ask_sum,
               round(median(sum_price), 4) med_mid_sum from ev_prices
             where ts_max - ts <= interval 1 hour and n_priced >= n_live and n_priced >= 2 and n_mid = n_priced and max_price < 0.99 and coalesce(obs_spread, interval 0 hour) <= interval 1 hour and sum_ask is not null
             group by 1""").show()
    return """select venue, event_id, sum_price, sum_ask from ev_prices
              where ts_max - ts <= interval 1 hour and n_priced >= n_live and n_priced >= 2 and n_mid = n_priced
                and max_price < 0.99 and coalesce(obs_spread, interval 0 hour) <= interval 1 hour"""


def build(c):
    scored = (TABLES / "pm_horizon_scored.parquet").exists()
    print("source:", "pm_horizon_scored (anchored h7; events with any point dropped after the anchor or the answer are out)"
          if scored else "venue horizon tables with the guard applied here")
    src = from_venues(c, scored)
    c.execute(f"create or replace temp table ev as {src}")
    c.sql("""select venue, count(*) n, round(median(sum_price), 4) med, round(avg(sum_price), 4) mean,
               round(avg((sum_price > 1.0)::int), 3) share_over_1, round(avg((abs(sum_price - 1) <= 0.02)::int), 3) within_2c
             from ev group by 1 order by 1""").show()
    sql = """
    with b as (select venue, cast(round(greatest(0.80, least(1.28, floor(sum_price * 50 + 1e-9) / 50)), 2) as double) as sum_lo from ev),
    grid as (select v.venue, cast(round(0.80 + 0.02 * i, 2) as double) sum_lo from (select distinct venue from ev) v, range(25) r(i))
    select grid.venue, grid.sum_lo, count(b.sum_lo)::bigint n_events, false as is_sample
    from grid left join b using (venue, sum_lo) group by all
    """
    write(c, sql, "pm_app_multi_sums", ["venue", "sum_lo"], 200)


if __name__ == "__main__":
    build(connect())
