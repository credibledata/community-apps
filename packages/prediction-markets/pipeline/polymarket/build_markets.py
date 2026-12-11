"""Build pm_markets_polymarket, pm_events_polymarket and the Polymarket part of pm_category_map from the Gamma
sweep (work/gamma), the resolution checks (work/resolutions.parquet, optional) and the dump reductions
(work/derived/market_dump.parquet, optional: taker volume, after-99 and wash per market).

`markets(c)` holds the rules for each market's columns. It reads four tables in a DuckDB connection, g (Gamma rows
as gamma_markets.reduce_market writes them, one per market), r (resolution checks), d (dump facts per market) and
gp2 (fills after the dump), and creates pm_markets. The daily refresh calls it on the same tables built from the
venue's APIs.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pyarrow as pa
import pyarrow.parquet as pq

from categories import map_rows, rule_index_case, sql_case
from common import TABLES, WORK, duck, log

if "--preview" in sys.argv:  # partial runs write beside the work files, never to tables/
    TABLES = WORK / "preview"
    TABLES.mkdir(exist_ok=True)

DER = WORK / "derived"


def ts(col):
    # Gamma mixes ISO 'Z' strings and '2024-11-06 15:17:41+00' strings
    return f"try_cast(regexp_replace({col}, '\\+00$', '+00:00') as timestamptz)::timestamp"


def markets(c):
    legacy = "trim(coalesce(nullif(trim(category), ''), event_category), ' -')"
    case = sql_case("tag_slugs", legacy, "coalesce(question, '')")
    ridx = rule_index_case("tag_slugs", legacy)
    c.execute(f"""create table m0 as
        select g.*,
               try_cast(json_extract_string(outcome_prices, '$[0]') as double) op0,
               try_cast(json_extract_string(outcome_prices, '$[1]') as double) op1,
               json_extract_string(outcomes, '$[0]') outcome_a, json_extract_string(outcomes, '$[1]') outcome_b,
               coalesce(uma_statuses like '%disput%', false) uma_disputed_ever,
               {case} category_h, {ridx} rule_idx
        from g""")
    # old AMM markets close with outcome prices like 0.0000007 / 0.9999993: within 0.001 of 0 or 1 counts as settled there
    c.execute("""alter table m0 add column p0 double; alter table m0 add column p1 double;
        update m0 set p0 = case when op0 <= 0.001 then 0 when op0 >= 0.999 then 1 else op0 end,
                      p1 = case when op1 <= 0.001 then 0 when op1 >= 0.999 then 1 else op1 end""")
    # a 2026 midterm or other US race tagged only "elections"/"politics": US words in the question send it to
    # elections_us when no world tag matched first
    c.execute("""update m0 set category_h = 'elections_us'
        where category_h = 'politics_us' and list_has_any(tag_slugs, ['elections', 'midterms', 'primaries'])
          and regexp_matches(lower(question || ' ' || coalesce(event_title, '')),
              '(senate|house|governor|congress|district|primary|nominee|presidential|electoral|mayor|win .* (race|election))')""")
    c.execute(f"""create table pm_markets as
        select 'polymarket' venue, m.market_id, m.event_id, m.series_slug series_id, m.question,
               coalesce(m.group_item_title, m.outcome_a) outcome_label,
               coalesce(m.category, m.event_category) venue_category,
               m.tag_slugs venue_tags,
               m.category_h category, m.category_h = 'combos' is_combo,
               coalesce(m.neg_risk, false) and coalesce(e.n_mk, 1) > 1 is_multi,
               least({ts('m.start_date')}, {ts('m.created_at')}, d.first_trade_ts) open_ts, {ts('m.created_at')} created_ts,
               {ts('m.end_date')} scheduled_close_ts,
               case when m.closed then {ts('m.closed_time')} end settled_ts,
               case when not coalesce(m.closed, false) then 'open'
                    when m.uma_status = 'resolved' or coalesce(m.automatically_resolved, false) then 'resolved'
                    when m.p0 in (0, 1, 0.5) and m.p0 + m.p1 = 1 then 'resolved'
                    else 'closed_unresolved' end status,
               case when m.closed and (m.uma_status = 'resolved' or m.p0 in (0, 1, 0.5))
                         and abs(m.p0 + m.p1 - 1) < 1e-6 then m.p0
                    when m.closed and r.v2_status = 'resolved' then r.v2_price end settled_value,
               case when not coalesce(m.closed, false) then null
                    when m.uma_status in ('disputed') or (r.v2_status = 'disputed' and coalesce(m.uma_status, '') <> 'resolved') then 'disputed'
                    when m.p0 = 1 and m.p1 = 0 then 'yes'
                    when m.p0 = 0 and m.p1 = 1 then 'no'
                    when m.p0 = 0.5 and m.p1 = 0.5 then 'void'
                    when abs(m.p0 + m.p1 - 1) < 1e-6 and m.p0 > 0 and m.p0 < 1 then 'scalar'
                    else null end result_flag,
               m.uma_disputed_ever or coalesce(r.v2_was_disputed, false) was_disputed,
               case when coalesce(m.volume_num, 0) > 0 then m.volume_num
                    when d.dump_notional is not null then d.dump_notional + coalesce(gp.gap_notional, 0) end volume_notional,
               case when coalesce(m.volume_num, 0) > 0 then 'gamma_volumeNum'
                    when d.dump_notional is not null then 'onchain' end volume_notional_source,
               m.volume_num volume_gamma,
               case when d.last_trade_ts <= timestamp '2026-10-05 00:00:00'
                         and coalesce({ts('m.closed_time')}, {ts('m.end_date')}) < timestamp '2026-10-05 00:00:00'
                    then d.dump_premium
                    when gp.market_id is not null then coalesce(d.dump_premium, 0) + gp.gap_premium end volume_premium,
               case when gp.market_id is not null then 'onchain_to_2026-10-04_plus_data_api_trades'
                    when d.dump_premium is not null then 'onchain' end volume_premium_source,
               gp.gap_premium premium_data_api_after_cutoff, gp.gap_fills fills_data_api_after_cutoff,
               d.dump_premium premium_onchain_to_cutoff, d.dump_notional notional_onchain_to_cutoff,
               d.dump_taker_premium taker_premium_onchain_to_cutoff,
               d.dump_fills fills_onchain, null::double open_interest_last,
               'https://polymarket.com/event/' || m.event_slug || '/' || m.slug url,
               m.condition_id, m.token_yes, m.outcome_a, m.outcome_b, m.outcome_prices,
               m.uma_status, m.uma_statuses, m.desc_5050 rules_mention_5050,
               coalesce(m.neg_risk, false) neg_risk, coalesce(m.neg_risk_other, false) neg_risk_other,
               m.event_us_id is not null us_listed, m.closed, m.archived,
               m.last_trade_price last_trade_price_now, m.best_bid best_bid_now, m.best_ask best_ask_now,
               m.liquidity_num liquidity_now, m.sports_market_type, m.crypto_config_id, m.fees_enabled, m.fee_type,
               m.rule_idx + 1 category_rule, m.resolution_source,
               d.first_trade_ts, d.last_trade_ts, d.answer_ts, d.answer_side, d.premium_after99, d.notional_after99,
               d.wash_premium, {ts('m.uma_end_date')} uma_end_ts, {ts('m.game_start_time')} game_start_ts
        from m0 m
        left join (select event_id, count(*) n_mk from g group by 1) e using (event_id)
        left join r using (condition_id)
        left join d using (market_id)
        left join gp2 gp using (market_id)
        order by try_cast(m.market_id as bigint)""")


def main():
    c = duck()
    c.execute(f"""create table g as
        select * from read_parquet('{WORK}/gamma/*.parquet')
        qualify row_number() over (partition by market_id order by updated_at desc nulls last) = 1""")
    log("gamma rows", c.execute("select count(*) from g").fetchone())
    res = WORK / "resolutions.parquet"
    if res.exists():
        c.execute(f"create table r as select * from read_parquet('{res}')")
    else:
        c.execute("create table r (condition_id varchar, v2_status varchar, v2_was_disputed boolean, v2_price double, v2_extended_review boolean)")
    md = DER / "market_dump.parquet"
    if md.exists():
        c.execute(f"create table d as select * from read_parquet('{md}')")
    else:
        c.execute("""create table d (market_id varchar, dump_fills bigint, dump_notional double, dump_premium double,
                     dump_taker_premium double, first_trade_ts timestamp, last_trade_ts timestamp, answer_ts timestamp,
                     answer_side varchar, premium_after99 double, notional_after99 double, wash_premium double)""")
    gapd = WORK / "gap" / "mh"
    if any(gapd.glob("*.parquet")):
        c.execute(f"""create table gp as select market_id, sum(premium) gap_premium, sum(notional) gap_notional, sum(fills) gap_fills
                      from read_parquet('{gapd}/*.parquet') where hour_s >= 1791158400 group by 1
                      union all select t.market_id, 0, 0, 0 from read_parquet('{WORK}/gap/targets.parquet') t
                      where t.market_id not in (select market_id from read_parquet('{gapd}/*.parquet'))
                        and exists (select 1 from read_parquet('{gapd}/*.parquet') limit 1)""")
        c.execute("create table gp2 as select market_id, sum(gap_premium) gap_premium, sum(gap_notional) gap_notional, sum(gap_fills)::bigint gap_fills from gp group by 1")
    else:
        c.execute("create table gp2 (market_id varchar, gap_premium double, gap_notional double, gap_fills bigint)")
    markets(c)
    c.execute(f"copy pm_markets to '{TABLES}/pm_markets_polymarket.parquet' (format parquet, compression zstd)")
    c.execute(f"""create table pm_events as
        with mk as (select event_id, category, volume_notional, market_id,
                           row_number() over (partition by event_id order by volume_notional desc nulls last, market_id) rk
                    from pm_markets where event_id is not null)
        select 'polymarket' venue, g.event_id, any_value(g.event_title order by g.market_id) title,
               any_value(mk.category) filter (where mk.rk = 1) category,
               count(*)::bigint n_markets,
               bool_or(coalesce(g.event_neg_risk, g.neg_risk, false)) and count(*) > 1 is_multi,
               min(p.open_ts) open_ts,
               coalesce(max({ts('g.event_end_date')}), max(p.scheduled_close_ts)) scheduled_close_ts,
               any_value(g.event_slug order by g.market_id) slug, any_value(g.series_slug order by g.market_id) series_id,
               max(g.event_volume) volume_gamma, sum(p.volume_notional) volume_notional, sum(p.volume_premium) volume_premium,
               max(g.event_open_interest) open_interest_now,
               bool_or(coalesce(g.event_neg_risk, false)) neg_risk, bool_or(g.event_us_id is not null) us_listed,
               count(*) filter (where p.status = 'open')::bigint n_open
        from g join pm_markets p using (market_id) left join mk on mk.market_id = g.market_id
        where g.event_id is not null
        group by g.event_id order by try_cast(g.event_id as bigint)""")
    c.execute(f"copy pm_events to '{TABLES}/pm_events_polymarket.parquet' (format parquet, compression zstd)")
    # category map with the counts each rule and key carries
    rows = map_rows()
    t = pa.Table.from_pylist(rows)
    c.register("cm", t)
    c.execute("""create table cmap as
        select cm.*, coalesce(x.n_markets, 0)::bigint n_markets, coalesce(x.volume, 0) volume_notional
        from cm left join (
            select s key, count(*) n_markets, sum(volume_notional) volume
            from (select unnest(venue_tags) s, volume_notional from pm_markets) group by 1) x
          on cm.key_type = 'tag_slug' and x.key = cm.key
        order by priority, key_type, key""")
    (TABLES / "pm_category_map").mkdir(exist_ok=True)
    c.execute(f"copy cmap to '{TABLES}/pm_category_map/polymarket.parquet' (format parquet)")
    for q in ["select count(*), count(distinct market_id) from pm_markets",
              "select category, count(*), round(sum(volume_notional)/1e9, 2) vol_b from pm_markets group by 1 order by 3 desc",
              "select status, result_flag, count(*) from pm_markets group by all order by all",
              "select count(*), count(distinct event_id), count(*) filter (where is_multi) from pm_events"]:
        print(c.sql(q))
    log("done")


if __name__ == "__main__":
    DER.mkdir(exist_ok=True)
    main()
