"""pm_horizon_scored: every venue's horizon prices in one table, re-anchored, guarded, floored, normalised.

  horizon.py answers   per-market answer time (start of the final run at 99 cents or more, or 1 cent or less)
                       -> data-local/work/score-trust/answer_ts.parquet
  horizon.py build     -> data-local/tables/pm_horizon_scored.parquet

The rules (design/DESIGN.md "Scoring rules"):
- anchor_ts = the earlier of the scheduled close and a decision time known in advance: US general election day
  (first polls close, 23:00 UTC), the FOMC statement (pm_fomc), the CPI release (pm_bls_releases), a game's start
  plus 3 hours (Polymarket game_start_ts). Where the anchor is more than an hour before the scheduled close the
  standard horizons are recomputed from the venue's hourly and daily tables.
- points taken at or after the anchor, or at or after the market's answer time, are kept but not scored
  (drop_reason); Manifold markets whose close is their resolution are scored only at open_plus_7.
- floors: premium to date $1,000 (Manifold: M$1,000 and 10 traders, the open builder's floor), spread 10 cents where
  known. Thin rows are kept and marked.
- multi-outcome events are normalised so Yes sums to 1 at each horizon; the raw sum is kept.

The rules are answer_rows, score_rows and base_rates, over inputs named as laptop_sources lists them. The full build
points them at the venue builders' tables; the daily refresh (pipeline/daily/settled.py) points them at the same
shapes built from the venues' APIs and reads the base rates back.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import HORIZONS, KWORK, TABLES, WORK, duck, t, write  # noqa: E402

ANS = WORK / "answer_ts.parquet"
LONG = {"h365": 365, "h730": 730}
ELECTION_DAYS = ["2020-11-03", "2022-11-08", "2023-11-07", "2024-11-05", "2025-11-04", "2026-11-03", "2027-11-02",
                 "2028-11-07"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]
MON3 = [m[:3].upper() for m in MONTHS]
# the venue builders' data-through times: a recomputed horizon is never after them
DATA_END = {"kalshi": "2026-12-09 05:00:00", "polymarket": "2026-12-09 22:00:00", "manifold": "2026-12-09 23:59:59"}


def laptop_sources() -> dict[str, str]:
    """Where the full build reads each input: the venue builders' tables and work files."""
    src = {n[3:]: t(n) for n in ("pm_horizon_kalshi", "pm_horizon_polymarket", "pm_horizon_manifold", "pm_markets_kalshi",
                                 "pm_markets_polymarket", "pm_markets_manifold", "pm_events_manifold", "pm_fomc",
                                 "pm_bls_releases", "pm_price_hourly_polymarket", "pm_price_daily_polymarket",
                                 "pm_price_hourly_manifold", "pm_price_daily_manifold")}
    src["kalshi_tape_hourly"] = f"read_parquet('{KWORK}/tape/hourly/*.parquet')"
    src["kalshi_candles"] = f"read_parquet('{KWORK}/horizon/candles/*.parquet')"
    src["answers"] = f"read_parquet('{ANS}')"
    return src

RUN_SQL = """
-- s(market_id, t, p): first t of the final run at >= 0.99 (or <= 0.01), if some point in the {look} before was
-- still live (< 0.90, or > 0.10 for a No). The Polymarket builder's rule, on any price series. Prices are compared at
-- 6 decimals: a price worked out by division (99 / 100) can land a hair under 0.99.
create or replace temp table x as
  select market_id, t, p,
         min(round(p, 6)) over w sufmin, max(round(p, 6)) over w sufmax
  from s window w as (partition by market_id order by t rows between current row and unbounded following);
create or replace temp table a0 as
  select market_id, coalesce(min(t) filter (where sufmin >= 0.99), min(t) filter (where sufmax <= 0.01)) t0,
         case when min(t) filter (where sufmin >= 0.99) is not null then 'yes' else 'no' end side
  from x group by 1 having min(t) filter (where sufmin >= 0.99) is not null or min(t) filter (where sufmax <= 0.01) is not null;
create or replace temp table a1 as
  select a0.market_id, a0.t0, a0.side from a0 join s on s.market_id = a0.market_id
   and s.t >= a0.t0 - interval {look} and s.t < a0.t0
   and ((a0.side = 'yes' and s.p < 0.90) or (a0.side = 'no' and s.p > 0.10))
  group by all;
"""


def answers() -> None:
    con = duck()
    answer_rows(con, laptop_sources())
    con.execute(f"copy (select * from ans_out) to '{ANS}' (format parquet)")
    print(con.execute(f"select venue, answer_basis, count(*) from '{ANS}' group by all order by all").fetchall())


def answer_rows(con, src: dict[str, str]) -> None:
    """Temp table ans_out: each market's answer time, from the price series src names."""
    con.execute(f"""create temp table hm as
        select distinct 'kalshi' venue, market_id from {src['horizon_kalshi']} union all
        select distinct 'polymarket', market_id from {src['horizon_polymarket']} union all
        select distinct 'manifold', market_id from {src['horizon_manifold']}""")
    parts = []
    # Kalshi: hourly tape VWAP for every traded market
    for b in range(8):
        con.execute(f"""create or replace temp table s as
            select h.market_id, h.hour_ts t, h.vwap p from {src['kalshi_tape_hourly']} h
            semi join (select market_id from hm where venue = 'kalshi') k using (market_id)
            where hash(h.market_id) % 8 = {b} and h.vwap is not null""")
        con.execute(RUN_SQL.format(look="24 hour"))
        con.execute(f"create or replace temp table k{b} as select 'kalshi' venue, market_id, t0 answer_ts, side answer_side, 'hourly_tape_vwap' answer_basis from a1")
        parts.append(f"k{b}")
        print("kalshi bucket", b, con.execute("select count(*) from a1").fetchone(), flush=True)
    # Polymarket: the builder's answer_ts (on-chain trade-hours to 4 Oct 2026); else the same rule on hourly
    # VWAP or midpoint
    for b in range(4):
        con.execute(f"""create or replace temp table s as
            select h.market_id, h.hour_ts t, coalesce(h.vwap, h.midpoint) p from {src['price_hourly_polymarket']} h
            semi join (select market_id from hm where venue = 'polymarket') k using (market_id)
            where hash(h.market_id) % 4 = {b} and coalesce(h.vwap, h.midpoint) is not null""")
        con.execute(RUN_SQL.format(look="24 hour"))
        con.execute(f"create or replace temp table p{b} as select market_id, t0, side from a1")
    con.execute("create temp table pmine as " + " union all ".join(f"select * from p{b}" for b in range(4)))
    con.execute(f"""create temp table pol as
        select 'polymarket' venue, m.market_id, coalesce(m.answer_ts, p.t0) answer_ts,
               coalesce(m.answer_side, p.side) answer_side,
               case when m.answer_ts is not null then 'builder_onchain' else 'hourly_vwap_or_midpoint' end answer_basis
        from {src['markets_polymarket']} m semi join (select market_id from hm where venue = 'polymarket') k using (market_id)
        left join pmine p using (market_id)
        where m.answer_ts is not null or p.t0 is not null""")
    parts.append("pol")
    # Manifold: hourly paths where built, else daily closes (the run starts at the start of its first day)
    con.execute(f"""create or replace temp table s as
        select market_id, hour_utc t, price_close p from {src['price_hourly_manifold']}
        semi join (select market_id from hm where venue = 'manifold') k using (market_id)""")
    con.execute(RUN_SQL.format(look="24 hour"))
    con.execute("create temp table mh as select 'manifold' venue, market_id, t0 answer_ts, side answer_side, 'hourly_prob' answer_basis from a1")
    con.execute(f"""create or replace temp table s as
        select d.market_id, d.day_utc::timestamp t, d.price_close p from {src['price_daily_manifold']} d
        semi join (select market_id from hm where venue = 'manifold') k using (market_id)
        anti join (select distinct market_id from {src['price_hourly_manifold']}) hh using (market_id)""")
    con.execute(RUN_SQL.format(look="48 hour"))
    con.execute("create temp table md as select 'manifold' venue, market_id, t0 answer_ts, side answer_side, 'daily_prob' answer_basis from a1")
    parts += ["mh", "md"]
    con.execute(f"create temp table ans_out as {' union all '.join(f'select * from {p}' for p in parts)}")


def build() -> None:
    con = duck()
    score_rows(con, laptop_sources(), DATA_END)
    base_rates(con)
    write(con, f"select {OUT_COLS} {OUT_FROM} order by venue, market_id, horizon", "pm_horizon_scored",
          ["venue", "market_id", "horizon"])
    print(con.execute(f"""select venue, horizon, count(*), count(*) filter (where is_scored),
        count(*) filter (where is_scored and not is_thin),
        count(*) filter (where drop_reason = 'after_answer'), count(*) filter (where drop_reason = 'after_anchor'),
        count(*) filter (where drop_reason = 'manifold_close_is_resolution')
        from '{TABLES / 'pm_horizon_scored.parquet'}' group by all order by all""").fetchall())


OUT_COLS = """j3.venue, market_id, event_id, j3.category, question, outcome_label, j3.horizon, ts, anchor_ts,
                    anchor_basis, scheduled_close_ts, open_ts, days_to_anchor, horizon_source, price_raw, price_basis,
                    spread, premium_to_date, premium_complete, trades_to_date, traders_to_date, currency, is_thin,
                    thin_reason, answer_ts, answer_basis, drop_reason, is_multi, should_sum, event_n_priced,
                    event_raw_sum, norm_status, price, settled_value, result_flag, is_void, was_disputed,
                    outcome_ok, is_scored, close_is_resolution, fee_type, fees_enabled, url,
                    br.base_rate, br.base_n, brv.base_rate_venue"""
OUT_FROM = "from j3 left join br using (category, horizon) left join brv using (venue, category, horizon)"


def base_rates(con) -> None:
    """br and brv: the share of Yes over scored rows above the floor, per category and horizon (and per venue)."""
    con.execute("""create temp table br as
        select category, horizon, avg(settled_value) base_rate, count(*) base_n
        from j3 where is_scored and not is_thin group by all""")
    con.execute("""create temp table brv as
        select venue, category, horizon, avg(settled_value) base_rate_venue
        from j3 where is_scored and not is_thin group by all""")


def score_rows(con, src: dict[str, str], data_end: dict[str, str]) -> None:
    """Temp table j3: every horizon row re-anchored, guarded, floored and normalised, from the inputs src names (a
    relation per name, as laptop_sources lists them) and each venue's data-through time."""
    # ---- the horizon rows each venue builder wrote, in one shape
    con.execute(f"""create temp table hz0 as
        select 'kalshi' venue, market_id, horizon, ts, price, price_basis, spread, premium_to_date,
               true premium_complete, trades_to_date, null::bigint traders_to_date, is_thin, thin_reason,
               'dollars' currency
        from {src['horizon_kalshi']}
        union all
        select 'polymarket', market_id, horizon, ts, price, price_basis, spread, premium_to_date,
               premium_to_date_complete, trades_to_date, null, is_thin,
               case when is_thin is null then 'premium_unknown_after_dump' when is_thin then 'premium_under_1000' end,
               'dollars'
        from {src['horizon_polymarket']}
        union all
        select 'manifold', market_id, horizon, ts, price, price_basis, spread, premium_to_date, true, trades_to_date,
               traders_to_date, is_thin,
               case when is_thin then concat_ws(',', case when premium_to_date < 1000 then 'premium_under_1000_mana' end,
                                                    case when traders_to_date < 10 then 'traders_under_10' end) end,
               'mana'
        from {src['horizon_manifold']}""")
    # ---- the markets behind them
    con.execute(f"""create temp table mk as
        select 'kalshi' venue, m.market_id, m.event_id, m.series_id, m.question, m.outcome_label, m.category, m.is_multi,
               m.is_multi should_sum, m.open_ts, m.scheduled_close_ts, m.close_ts, m.settled_ts, m.settled_value,
               m.result_flag, false is_void, false was_disputed, null::timestamp game_start_ts,
               false close_is_resolution, null::varchar fee_type, null::boolean fees_enabled,
               m.volume_premium, true premium_complete_any, m.url
        from {src['markets_kalshi']} m semi join (select distinct market_id from hz0 where venue = 'kalshi') h using (market_id)
        union all
        select 'polymarket', m.market_id, m.event_id, m.series_id, m.question, m.outcome_label, m.category, m.is_multi,
               m.is_multi, m.open_ts, m.scheduled_close_ts, least(m.scheduled_close_ts, m.settled_ts), m.settled_ts,
               m.settled_value, m.result_flag, m.result_flag = 'void', coalesce(m.was_disputed, false), m.game_start_ts,
               false, m.fee_type, m.fees_enabled, m.volume_premium, m.volume_premium is not null, m.url
        from {src['markets_polymarket']} m semi join (select distinct market_id from hz0 where venue = 'polymarket') h using (market_id)
        union all
        select 'manifold', m.market_id, m.event_id, null, m.question, m.outcome_label, m.category, m.is_multi,
               m.is_multi and coalesce(e.should_answers_sum_to_one, false), m.open_ts, m.scheduled_close_ts,
               coalesce(m.settled_ts, m.scheduled_close_ts), m.settled_ts, m.settled_value, m.result_flag,
               m.result_flag = 'void', false, null, coalesce(m.close_is_resolution, false), null, null,
               null, true, m.url
        from {src['markets_manifold']} m left join {src['events_manifold']} e using (event_id)
        semi join (select distinct market_id from hz0 where venue = 'manifold') h using (market_id)""")
    print("markets", con.execute("select venue, count(*) from mk group by 1").fetchall(), flush=True)

    # ---- decision times known in advance
    con.execute("create temp table eday as select (unnest(?::date[]) + interval 23 hour)::timestamp e_ts",
                [ELECTION_DAYS])
    con.execute(f"""create temp table fomc as
        select meeting_date, decision,
               coalesce(statement_ts, meeting_date + case when month(meeting_date) in (1, 2, 11, 12) then interval 19 hour
                                                         else interval 18 hour end) stmt_ts,
               statement_ts is null stmt_estimated
        from {src['fomc']} where not coalesce(is_notation_vote, false) and coalesce(status, '') <> 'no rate decision'""")
    con.execute(f"""create temp table cpi as
        select reference_month, release_ts from {src['bls_releases']} where series = 'cpi_mom_sa' and release_ts is not null""")
    month_re = "(" + "|".join(MONTHS) + ")"
    mon3_re = "-(\\d{2})(" + "|".join(MON3) + ")"
    con.execute(f"""create temp table dec as
        -- election day: US general-election markets that close after it (not runoffs)
        select venue, market_id, min(e.e_ts) decision_ts, 'election_day' basis
        from mk join eday e on mk.open_ts < e.e_ts and mk.scheduled_close_ts > e.e_ts
              and mk.scheduled_close_ts <= e.e_ts + interval 80 day
        where mk.category = 'elections_us' and not regexp_matches(lower(mk.question), 'runoff|run-off')
        group by all
        union all
        -- FOMC: Kalshi rate series by the ticker's month; elsewhere a rate question naming the meeting's month
        select venue, market_id, min(f.stmt_ts), 'fomc_statement'
        from mk join fomc f on f.stmt_ts > mk.open_ts and f.stmt_ts <= mk.scheduled_close_ts + interval 3 day
        where mk.category = 'fed' and (
            (mk.venue = 'kalshi' and regexp_matches(mk.series_id, 'FED|RATE|FOMC') and not regexp_matches(mk.series_id, 'CHAIR|NOM|POWELL|GOV|DISSENT|SPEECH|MENTION')
             and year(f.meeting_date) = 2000 + try_cast(regexp_extract(mk.event_id, '{mon3_re}', 1) as int)
             and upper(strftime(f.meeting_date, '%b')) = regexp_extract(mk.event_id, '{mon3_re}', 2))
            or (mk.venue <> 'kalshi'
             and regexp_matches(lower(mk.question), 'meeting|fomc|interest rate|bps|basis point|rate cut|rate hike')
             and not regexp_matches(lower(mk.question), 'chair|nominat|powell out|resign')
             and regexp_extract(lower(mk.question), '{month_re}', 1) = lower(strftime(f.meeting_date, '%B'))
             and (regexp_extract(mk.question, '(20\\d\\d)', 1) = '' or regexp_extract(mk.question, '(20\\d\\d)', 1) = year(f.meeting_date)::varchar)))
        group by all
        union all
        -- CPI: the release for the reference month the market names
        select venue, market_id, min(c.release_ts), 'cpi_release'
        from mk join cpi c on c.release_ts > mk.open_ts and c.release_ts <= mk.scheduled_close_ts + interval 3 day
        where mk.category = 'economy' and (
            (mk.venue = 'kalshi' and regexp_matches(mk.series_id, 'CPI')
             and c.reference_month = make_date(2000 + try_cast(regexp_extract(mk.event_id, '{mon3_re}', 1) as int),
                    1 + list_position({MON3}, regexp_extract(mk.event_id, '{mon3_re}', 2)) - 1, 1))
            or (mk.venue <> 'kalshi' and regexp_matches(lower(mk.question), '\\bcpi\\b|inflation')
             and regexp_extract(lower(mk.question), '{month_re}', 1) = lower(strftime(c.reference_month, '%B'))))
        group by all
        union all
        select venue, market_id, game_start_ts + interval 3 hour, 'game_start_plus_3h'
        from mk where game_start_ts is not null and category = 'sports'""")
    con.execute("""create temp table anc as
        select mk.venue, mk.market_id,
               least(mk.scheduled_close_ts, d.decision_ts) anchor_ts,
               case when d.decision_ts < mk.scheduled_close_ts then d.basis else 'scheduled_close' end anchor_basis,
               d.decision_ts, d.basis decision_basis
        from mk left join (select * from dec qualify row_number() over (partition by venue, market_id order by decision_ts, basis) = 1) d
          on d.venue = mk.venue and d.market_id = mk.market_id and d.decision_ts > mk.open_ts""")
    print("anchors", con.execute("""select venue, anchor_basis, count(*),
        count(*) filter (where anchor_ts < mk.scheduled_close_ts - interval 1 hour)
        from anc join mk using (venue, market_id) group by all order by all""").fetchall(), flush=True)

    # ---- recompute h180..h1 where the anchor moved them by more than an hour
    con.execute("""create temp table re as
        select a.venue, a.market_id, a.anchor_ts, mk.open_ts, mk.close_ts from anc a join mk using (venue, market_id)
        where a.anchor_ts < mk.scheduled_close_ts - interval 1 hour""")
    hz_vals = ", ".join(f"('{h}', {d})" for h, d in HORIZONS.items())
    long_vals = ", ".join(f"('{h}', {d})" for h, d in LONG.items())
    data_end = f"""case r.venue when 'kalshi' then TIMESTAMP '{data_end['kalshi']}'
                when 'polymarket' then TIMESTAMP '{data_end['polymarket']}' else TIMESTAMP '{data_end['manifold']}' end"""
    # h180..h1 for re-anchored markets; h365 and h730 for every market open that early,
    # from the same anchor and with the same price rules
    con.execute(f"""create temp table plan as
        select r.venue, r.market_id, h.horizon, r.anchor_ts - to_days(h.d) ts
        from re r cross join (values {hz_vals}) h(horizon, d)
        where r.anchor_ts - to_days(h.d) >= r.open_ts and r.anchor_ts - to_days(h.d) < coalesce(r.close_ts, r.anchor_ts)
          and r.anchor_ts - to_days(h.d) <= {data_end}
        union all
        select r.venue, r.market_id, h.horizon, r.anchor_ts - to_days(h.d)
        from (select a.venue, a.market_id, a.anchor_ts, mk.open_ts, mk.close_ts from anc a join mk using (venue, market_id)) r
        cross join (values {long_vals}) h(horizon, d)
        where r.anchor_ts - to_days(h.d) >= r.open_ts and r.anchor_ts - to_days(h.d) < coalesce(r.close_ts, r.anchor_ts)
          and r.anchor_ts - to_days(h.d) <= {data_end}""")
    print("recompute plan", con.execute("select venue, horizon, count(*) from plan group by all order by all").fetchall(), flush=True)
    recompute_kalshi(con, src)
    recompute_polymarket(con, src)
    recompute_manifold(con, src)
    con.execute("""create temp table hzr as
        select * from rk union all by name select * from rp union all by name select * from rm""")

    # ---- one row set: venue rows, except the standard horizons of re-anchored markets, plus the recomputed rows
    con.execute("""create temp table hz as
        select h.* replace (case when h.price is not null then least(greatest(h.price, 0), 1) end as price), 'venue_table' horizon_source from hz0 h
        anti join (select venue, market_id from re) r on r.venue = h.venue and r.market_id = h.market_id
                 and h.horizon in ('h180', 'h90', 'h30', 'h7', 'h1')
        union all by name
        select * replace (case when price is not null then least(greatest(price, 0), 1) end as price),
               case when horizon in ('h365', 'h730') then 'long_horizon' else 'reanchored' end horizon_source from hzr""")
    con.execute(f"create temp table ans as select * from {src['answers']}")
    con.execute("""create temp table j as
        select h.venue, h.market_id, mk.event_id, mk.category, mk.question, mk.outcome_label, h.horizon, h.ts,
               a.anchor_ts, a.anchor_basis, mk.scheduled_close_ts, mk.open_ts,
               date_diff('second', h.ts, a.anchor_ts) / 86400.0 days_to_anchor,
               h.price price_raw, h.price_basis, h.spread, h.premium_to_date, h.premium_complete, h.trades_to_date,
               h.traders_to_date, h.currency, h.horizon_source,
               -- floors: premium (mana on Manifold) and spread where known; a missing premium after the
               -- Polymarket dump counts as thin unless what is known already clears the floor
               case when h.price is null then true
                    when h.venue = 'manifold' then coalesce(h.is_thin, true)
                    when h.venue = 'polymarket' and not h.premium_complete then coalesce(h.premium_to_date, 0) < 1000
                    else coalesce(h.premium_to_date, 0) < 1000 or coalesce(h.spread, 0) > 0.10 end is_thin,
               case when h.price is null then 'no_price'
                    when h.venue = 'polymarket' and not h.premium_complete and coalesce(h.premium_to_date, 0) < 1000 then 'premium_unknown_after_dump'
                    when h.venue = 'manifold' then h.thin_reason
                    else nullif(concat_ws(',', case when coalesce(h.premium_to_date, 0) < 1000 then 'premium_under_1000' end,
                                         case when h.spread > 0.10 then 'spread_over_10c' end), '') end thin_reason,
               an.answer_ts, an.answer_basis,
               case when h.horizon = 'last' then null
                    when h.price is null then 'no_price'
                    when mk.close_is_resolution and h.horizon <> 'open_plus_7' then 'manifold_close_is_resolution'
                    when h.ts >= a.anchor_ts then 'after_anchor'
                    when an.answer_ts is not null and h.ts >= an.answer_ts then 'after_answer' end drop_reason,
               mk.is_multi, mk.should_sum, mk.settled_value, mk.result_flag, mk.is_void, mk.was_disputed,
               mk.close_is_resolution, mk.fee_type, mk.fees_enabled, mk.url
        from hz h join mk using (venue, market_id) join anc a using (venue, market_id)
        left join ans an using (venue, market_id)""")
    # ---- multi-outcome normalisation per event and horizon, over every priced row of the event
    con.execute("""create temp table ev as
        select venue, event_id, horizon, count(*) n_priced, sum(price_raw) raw_sum
        from j where should_sum and price_raw is not null and horizon <> 'last' group by all""")
    con.execute("""create temp table j2 as
        select j.*, ev.n_priced event_n_priced, ev.raw_sum event_raw_sum,
               case when not j.should_sum or j.horizon = 'last' then 'single'
                    when ev.n_priced is null or ev.n_priced < 2 then 'one_outcome_priced'
                    when ev.raw_sum < 0.9 then 'raw_sum_under_0.9'
                    when ev.raw_sum > 1.25 then 'raw_sum_over_1.25'
                    else 'normalised' end norm_status
        from j left join ev using (venue, event_id, horizon)""")
    con.execute("""create temp table j3 as
        select *, case when norm_status = 'normalised' then price_raw / event_raw_sum else price_raw end price,
               settled_value is not null and not is_void outcome_ok,
               horizon <> 'last' and drop_reason is null and settled_value is not null and not is_void is_scored
        from j2""")


def recompute_kalshi(con, src: dict[str, str]) -> None:
    con.execute("create or replace temp table pk as select market_id, horizon, ts from plan where venue = 'kalshi'")
    con.execute(f"""create or replace temp table c as
        select market_id, to_timestamp(end_ts)::timestamp end_ts, bid, ask
        from {src['kalshi_candles']} semi join (select distinct market_id from pk) s using (market_id)
        where bid is not null and ask is not null
        qualify row_number() over (partition by market_id, end_ts order by bid, ask) = 1""")
    con.execute("""create or replace temp table q as
        select pk.market_id, pk.horizon, c.bid, c.ask
        from pk asof join c on c.market_id = pk.market_id and c.end_ts <= date_trunc('hour', pk.ts)
        where c.end_ts >= date_trunc('hour', pk.ts) - interval 2 hour""")
    con.execute(f"""create or replace temp table hb as
        select market_id, hour_ts + interval 1 hour hour_end, sum(trades) trades, sum(contracts) contracts, sum(premium) premium
        from {src['kalshi_tape_hourly']} semi join (select distinct market_id from pk) s using (market_id)
        group by all""")
    con.execute("""create or replace temp table cum as
        select market_id, hour_end, sum(premium) over w cp, sum(trades) over w ct, sum(contracts) over w cc
        from hb window w as (partition by market_id order by hour_end rows unbounded preceding)""")
    con.execute("""create or replace temp table ka as select pk.*, c.cp, c.ct, c.cc
        from pk asof left join cum c on c.market_id = pk.market_id and c.hour_end <= pk.ts""")
    con.execute("""create or replace temp table kb as select pk.market_id, pk.horizon, c.cp cp24, c.cc cc24
        from (select market_id, horizon, ts - interval 24 hour ts24 from pk) pk
        asof left join cum c on c.market_id = pk.market_id and c.hour_end <= pk.ts24""")
    con.execute("""create or replace temp table rk as
        select 'kalshi' venue, ka.market_id, ka.horizon, ka.ts,
               case when q.bid is not null then (q.bid + q.ask) / 2
                    when coalesce(ka.cc, 0) - coalesce(kb.cc24, 0) > 0
                    then (coalesce(ka.cp, 0) - coalesce(kb.cp24, 0)) / (coalesce(ka.cc, 0) - coalesce(kb.cc24, 0)) end price,
               case when q.bid is not null then 'midpoint' when coalesce(ka.cc, 0) - coalesce(kb.cc24, 0) > 0 then 'vwap_24h'
                    else 'none' end price_basis,
               q.ask - q.bid spread, coalesce(ka.cp, 0) premium_to_date, true premium_complete,
               coalesce(ka.ct, 0)::bigint trades_to_date, null::bigint traders_to_date, null::boolean is_thin,
               null::varchar thin_reason, 'dollars' currency
        from ka join kb using (market_id, horizon) left join q using (market_id, horizon)""")


def recompute_polymarket(con, src: dict[str, str]) -> None:
    con.execute("create or replace temp table pp as select market_id, horizon, ts from plan where venue = 'polymarket'")
    con.execute(f"""create or replace temp table ph as
        select market_id, hour_ts, midpoint, vwap, notional, premium
        from {src['price_hourly_polymarket']} semi join (select distinct market_id from pp) s using (market_id)""")
    con.execute("""create or replace temp table pmid as select market_id, hour_ts, midpoint from ph where midpoint is not null""")
    con.execute("""create or replace temp table q1 as
        select pp.market_id, pp.horizon, m.midpoint from pp asof join pmid m on m.market_id = pp.market_id and m.hour_ts <= pp.ts
        where m.hour_ts >= pp.ts - interval 2 hour""")
    con.execute(f"""create or replace temp table pd as
        select market_id, (day + interval 1 day)::timestamp obs_ts, midpoint, vwap, notional, premium
        from {src['price_daily_polymarket']} semi join (select distinct market_id from pp) s using (market_id)""")
    con.execute("""create or replace temp table q2 as
        select pp.market_id, pp.horizon, d.midpoint from pp asof join (select * from pd where midpoint is not null) d
          on d.market_id = pp.market_id and d.obs_ts <= pp.ts
        where d.obs_ts > pp.ts - interval 26 hour and pp.horizon <> 'h1'""")
    con.execute("""create or replace temp table q3 as
        select pp.market_id, pp.horizon, sum(h.vwap * h.notional) / nullif(sum(h.notional) filter (where h.vwap is not null), 0) vwap24
        from pp join ph h on h.market_id = pp.market_id and h.hour_ts + interval 1 hour <= pp.ts and h.hour_ts >= pp.ts - interval 24 hour
        where h.vwap is not null group by all""")
    # premium before the hour of ts: hourly fills where the market has them, else whole days before ts
    con.execute("""create or replace temp table pr as
        select pp.market_id, pp.horizon,
               coalesce((select sum(premium) from ph where ph.market_id = pp.market_id and ph.hour_ts + interval 1 hour <= pp.ts),
                        (select sum(premium) from pd where pd.market_id = pp.market_id and pd.obs_ts <= pp.ts), 0) premium_to_date
        from pp""")
    con.execute(f"""create or replace temp table rp as
        select 'polymarket' venue, pp.market_id, pp.horizon, pp.ts,
               coalesce(q1.midpoint, q2.midpoint, q3.vwap24) price,
               case when q1.midpoint is not null then 'midpoint' when q2.midpoint is not null then 'midpoint_daily_snapshot'
                    when q3.vwap24 is not null then 'vwap_24h' end price_basis,
               null::double spread, pr.premium_to_date,
               pp.ts < TIMESTAMP '2026-10-05' or m.volume_premium is not null premium_complete,
               null::bigint trades_to_date, null::bigint traders_to_date, null::boolean is_thin,
               null::varchar thin_reason, 'dollars' currency
        from pp left join q1 using (market_id, horizon) left join q2 using (market_id, horizon)
        left join q3 using (market_id, horizon) join pr using (market_id, horizon)
        join {src['markets_polymarket']} m on m.market_id = pp.market_id
        where coalesce(q1.midpoint, q2.midpoint, q3.vwap24) is not null""")


def recompute_manifold(con, src: dict[str, str]) -> None:
    con.execute("create or replace temp table pm_ as select market_id, horizon, ts from plan where venue = 'manifold'")
    con.execute(f"""create or replace temp table mb as
        select market_id, hour_utc + interval 1 hour end_ts, price_close, premium, trades, 'hourly' g
        from {src['price_hourly_manifold']} semi join (select distinct market_id from pm_) s using (market_id)
        union all
        select d.market_id, d.day_utc + interval 1 day, d.price_close, d.premium, d.trades, 'daily'
        from {src['price_daily_manifold']} d semi join (select distinct market_id from pm_) s using (market_id)
        anti join (select distinct market_id from {src['price_hourly_manifold']}) h using (market_id)""")
    con.execute("""create or replace temp table mcum as select market_id, end_ts, price_close, g,
        sum(premium) over w cp, sum(trades) over w ct from mb window w as (partition by market_id order by end_ts rows unbounded preceding)""")
    con.execute("""create or replace temp table rm as
        select 'manifold' venue, p.market_id, p.horizon, p.ts, c.price_close price,
               case when c.g = 'hourly' then 'prob_end_of_hour_before' else 'prob_end_of_day_before' end price_basis,
               null::double spread, c.cp premium_to_date, true premium_complete, c.ct::bigint trades_to_date,
               null::bigint traders_to_date, c.cp < 1000 is_thin,
               case when c.cp < 1000 then 'premium_under_1000_mana' end thin_reason, 'mana' currency
        from pm_ p asof join mcum c on c.market_id = p.market_id and c.end_ts <= p.ts""")


if __name__ == "__main__":
    {"answers": answers, "build": build}[sys.argv[1]]()
