"""Build the Manifold tables (all money in mana, M$) from the listing, the dumps, the details and the bets.

Writes pm_markets_manifold, pm_events_manifold, pm_price_daily_manifold, pm_price_hourly_manifold,
pm_horizon_manifold, pm_category_day_manifold and data-local/tables/pm_category_map/manifold.parquet.

The rules are functions over DuckDB tables with fixed names, so the daily refresh
(pipeline/daily/settled_manifold.py) applies the same rules to what it fetches from the API; only the loading
differs. Inputs each rule reads:
- mk: one row per contract, the listing's fields (id, question, url, slug, outcome_type, mechanism, createdTime,
  closeTime, isResolved, resolution, resolutionTime, resolutionProbability, uniqueBettorCount, volume,
  lastBetTime, sportsLeague, token, listing_source), mana contracts only.
- det: the full market for contracts whose details were fetched (answers, groupSlugs, resolutions).
- mtopic: (id, slug), every topic a contract is known to be in.
- bets_all: reduced bets (manifold_bets_api.reduce_bet), one row per bet id.

The rules: a multiple-choice contract with answers becomes one market row per answer; settled values and
result flags follow each answer's own resolution, else the contract's. A contract's category is the
highest-priority category among its topics (manifold_categories). Redemptions and bets without a probability
are dropped. Paths and horizons are built only for resolved mana markets with 20 or more traders whose bets we
hold in full. A horizon price is the probability after the last bet before it, or the opening probability; a
horizon is thin under M$1,000 of premium or 10 traders before it.
"""
import sys
from pathlib import Path

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, WORK, db, write_table  # noqa: E402
from manifold_categories import PRIORITY, classify  # noqa: E402

M = RAW / "manifold"
DUMP_CUT = 1720051200000          # bets dump: complete through 2024-07-03 (UTC); API bets from here on
MARKETS_DUMP_CUT = 1720224000000  # markets dump date, 2024-07-06
MIN_TRADERS = 20
THIN_PREMIUM = 1000               # M$ of taker premium before the horizon
THIN_TRADERS = 10                 # distinct traders before the horizon
HOURLY_TRADERS = 1000             # hourly paths: 1,000 or more unique traders ...
HOURLY_PREMIUM = 1_000_000        # ... or M$1,000,000 or more of taker premium (the mana equivalent)
DAY_MS = 86_400_000

DET_COLUMNS = """{id:'VARCHAR', groupSlugs:'VARCHAR[]', shouldAnswersSumToOne:'BOOLEAN', resolution:'VARCHAR',
           resolutions:'JSON', textDescription:'VARCHAR',
           answers:'STRUCT(id VARCHAR, text VARCHAR, "index" INTEGER, createdTime BIGINT, resolution VARCHAR,
                    resolutionTime BIGINT, resolutionProbability DOUBLE, probability DOUBLE, volume DOUBLE,
                    isOther BOOLEAN)[]'}"""
BET_COLUMNS = """{id:'VARCHAR', contractId:'VARCHAR', answerId:'VARCHAR', createdTime:'BIGINT', amount:'DOUBLE',
             shares:'DOUBLE', amount_at_create:'DOUBLE', shares_at_create:'DOUBLE', outcome:'VARCHAR',
             probBefore:'DOUBLE', probAfter:'DOUBLE', isRedemption:'BOOLEAN', isCancelled:'BOOLEAN',
             isFilled:'BOOLEAN', limitProb:'DOUBLE', orderAmount:'DOUBLE', userId:'VARCHAR', isApi:'BOOLEAN',
             betGroupId:'VARCHAR'}"""


def step(msg):
    print("--", msg, flush=True)


# ---------------------------------------------------------------- loading (laptop: listing, dumps, details)
def load_markets(con):
    """mk from the API listing and the July 2024 markets dump; returns how many cash markets were left out."""
    con.execute(f"""
create or replace table mk as
select id, question, url, slug, outcomeType as outcome_type, mechanism, createdTime, closeTime::BIGINT closeTime,
       isResolved, resolution, resolutionTime, resolutionProbability, uniqueBettorCount, volume, lastBetTime,
       sportsLeague, coalesce(token, 'MANA') token, 'api listing' as listing_source
from '{WORK}/manifold_api_markets.parquet'
union all
-- markets in the July 2024 dump that the API no longer lists (deleted or made private since)
select id, question, null, slug, outcomeType, mechanism, createdTime, closeTime, isResolved, resolution,
       resolutionTime, resolutionProbability, uniqueBettorCount, volume, lastBetTime, null, coalesce(token, 'MANA'),
       'markets dump only'
from '{WORK}/manifold_dump_markets.parquet'
where id not in (select id from '{WORK}/manifold_api_markets.parquet')""")
    return keep_mana(con)


def keep_mana(con):
    excluded_cash = con.execute("select count(*) from mk where token <> 'MANA'").fetchall()[0][0]
    con.execute("delete from mk where token <> 'MANA'")
    return excluded_cash


def load_details(con):
    con.execute(f"""
create or replace table det as
select * from read_json('{M}/detail/chunk-*.jsonl.gz', format='newline_delimited', union_by_name=true,
  columns={DET_COLUMNS})
qualify row_number() over (partition by id order by id) = 1""")


def load_topics(con):
    con.execute(f"""
create or replace table mtopic as
select distinct id, slug from (
  select id, unnest(groupSlugs) slug from '{WORK}/manifold_dump_markets.parquet'
  union all select id, unnest(groupSlugs) from det
  union all select id, regexp_extract(filename, '([^/]+)\\.jsonl\\.gz$', 1)
    from read_json('{M}/topics/*.jsonl.gz', format='newline_delimited', filename=true, columns={{id:'VARCHAR', createdTime:'BIGINT'}})
) where slug is not null""")


def load_bets(con):
    con.execute(f"""
create or replace table bets_all as
with api as (
  select *, 0 as src from read_json('{M}/bets_api/chunk-*.jsonl.gz', format='newline_delimited',
    columns={BET_COLUMNS})),
dump as (
  select id, contractId, answerId, createdTime, amount, shares, amount_at_create, shares_at_create, outcome,
         probBefore, probAfter, coalesce(isRedemption, false) isRedemption, isCancelled, isFilled, limitProb,
         orderAmount, userId, isApi, betGroupId, 1 as src
  from '{WORK}/manifold_dump_bets.parquet'
  where not coalesce(isLiquidityProvision, false) and not coalesce(isAnte, false))
select * exclude (src, rn) from (
  select *, row_number() over (partition by id order by src) rn from (select * from api union all select * from dump))
where rn = 1""")


# ---------------------------------------------------------------- rules
def categories(con):
    """cmap (slug -> category, rule) and mcat (contract -> category, basis, tags) from mk and mtopic."""
    slugs = [r[0] for r in con.execute("select distinct slug from mtopic").fetchall()]
    cmap = []
    for s in slugs:
        c, rule = classify(s)
        cmap.append({"slug": s, "category": c, "rule": rule})
    con.register("cmap_py", pa.Table.from_pylist(cmap, schema=pa.schema([("slug", pa.string()), ("category", pa.string()), ("rule", pa.string())])))
    con.execute("create or replace table cmap as select * from cmap_py")
    prio = ", ".join(f"('{c}', {i})" for i, c in enumerate(PRIORITY))
    con.execute(f"""
create or replace table mcat as
with pr(category, p) as (values {prio}),
t as (select m.id, c.category, c.slug, pr.p from mtopic m join cmap c using (slug) join pr using (category)),
best as (select id, arg_min(category, p) category from t group by id),
tags as (select id, list(slug order by slug) tags from mtopic group by id)
select mk.id,
  case when best.category is not null then best.category
       when mk.sportsLeague is not null then 'sports'
       when tags.id is not null then 'other' else 'other' end as category,
  case when best.category is not null then 'topics'
       when mk.sportsLeague is not null then 'sports league field'
       when tags.id is not null then 'topics, none mapped' else 'no topics fetched' end as category_basis,
  tags.tags as venue_tags
from mk left join best using (id) left join tags using (id)""")


def answers(con):
    """ans: one row per answer of a fetched multiple-choice contract."""
    con.execute("""
create or replace table ans as
select d.id contract_id, a.id answer_id, a.text, a."index" answer_index, a.createdTime, a.resolution a_res,
       a.resolutionTime a_res_time, a.resolutionProbability a_res_prob, a.isOther,
       d.shouldAnswersSumToOne sum_to_one, d.resolution c_res,
       try_cast(json_extract(d.resolutions, '$."' || a.id || '"') as DOUBLE) c_res_pct
from det d, unnest(d.answers) t(a)
where a.id is not null""")


def market_rows(con):
    """mrow: the market grain (a contract, or one answer of a multiple-choice contract) with outcomes."""
    con.execute("""
create or replace table mrow as
with mc as (select distinct contract_id from ans)
-- contract-level rows: binary, pseudo-numeric, polls and other types, and multiple choice without answers fetched
select mk.id as market_id, mk.id as event_id, null::VARCHAR as answer_id, mk.question, null::VARCHAR outcome_label,
       mk.outcome_type, mk.mechanism, mk.outcome_type in ('MULTIPLE_CHOICE','MULTI_NUMERIC','DATE','NUMBER') as is_multi,
       mk.outcome_type in ('MULTIPLE_CHOICE','MULTI_NUMERIC','DATE','NUMBER') and mc.contract_id is null as answers_missing,
       mk.createdTime open_ms, mk.closeTime close_ms, mk.resolutionTime settled_ms, mk.isResolved,
       mk.resolution resolution_raw,
       case when not mk.isResolved then null
            when mk.outcome_type = 'BINARY' and mk.resolution = 'YES' then 1.0
            when mk.outcome_type = 'BINARY' and mk.resolution = 'NO' then 0.0
            when mk.outcome_type in ('BINARY','PSEUDO_NUMERIC') and mk.resolution = 'MKT' then mk.resolutionProbability
            when mk.outcome_type = 'PSEUDO_NUMERIC' and mk.resolution not in ('CANCEL') then mk.resolutionProbability
            else null end as settled_value,
       case when not mk.isResolved then null
            when mk.resolution = 'CANCEL' then 'void'
            when mk.outcome_type = 'BINARY' and mk.resolution = 'YES' then 'yes'
            when mk.outcome_type = 'BINARY' and mk.resolution = 'NO' then 'no'
            when mk.outcome_type in ('BINARY','PSEUDO_NUMERIC') then 'scalar'
            else null end as result_flag
from mk left join mc on mc.contract_id = mk.id
where mk.outcome_type <> 'MULTIPLE_CHOICE' or mc.contract_id is null
union all
-- one row per answer of a multiple-choice market whose answers were fetched
select a.contract_id || ':' || a.answer_id, a.contract_id, a.answer_id, mk.question, a.text,
       mk.outcome_type, mk.mechanism, true, false,
       greatest(mk.createdTime, coalesce(a.createdTime, mk.createdTime)), mk.closeTime,
       coalesce(a.a_res_time, mk.resolutionTime), mk.isResolved,
       coalesce(a.a_res, a.c_res),
       case when not mk.isResolved then null
            when coalesce(a.a_res, '') = 'YES' then 1.0
            when coalesce(a.a_res, '') = 'NO' then 0.0
            when coalesce(a.a_res, '') = 'MKT' then a.a_res_prob
            when coalesce(a.a_res, '') = 'CANCEL' or a.c_res = 'CANCEL' then null
            when a.a_res is null and a.c_res = a.answer_id then 1.0
            when a.a_res is null and a.c_res in ('MKT', 'CHOOSE_MULTIPLE') and a.c_res_pct is not null then a.c_res_pct / 100.0
            when a.a_res is null and a.c_res in ('MKT', 'CHOOSE_MULTIPLE') then null
            when a.a_res is null and a.sum_to_one and a.c_res is not null then 0.0
            else null end,
       case when not mk.isResolved then null
            when coalesce(a.a_res, '') = 'CANCEL' or (a.a_res is null and a.c_res = 'CANCEL') then 'void'
            when coalesce(a.a_res, '') = 'YES' or (a.a_res is null and a.c_res = a.answer_id) then 'yes'
            when coalesce(a.a_res, '') = 'NO' or (a.a_res is null and a.sum_to_one and a.c_res not in ('MKT', 'CHOOSE_MULTIPLE')) then 'no'
            when coalesce(a.a_res, '') = 'MKT' or (a.a_res is null and a.c_res in ('MKT', 'CHOOSE_MULTIPLE') and a.c_res_pct is not null) then 'scalar'
            else null end
from ans a join mk on mk.id = a.contract_id""")


def bets(con):
    """bets: bets_all keyed to the market grain, redemptions and bets without a probability dropped."""
    con.execute("""
create or replace table bets as
select b.contractId, b.answerId,
       case when a.answer_id is not null then b.contractId || ':' || b.answerId else b.contractId end as market_id,
       b.id, b.createdTime ms, make_timestamp(b.createdTime * 1000) ts,
       b.probBefore, b.probAfter, abs(coalesce(b.amount_at_create, 0)) premium, abs(coalesce(b.shares_at_create, 0)) notional,
       abs(coalesce(b.amount_at_create, 0)) > 1e-9 as is_trade, b.userId
from bets_all b
left join ans a on a.contract_id = b.contractId and a.answer_id = b.answerId
where not coalesce(b.isRedemption, false) and b.probAfter is not null""")
    con.execute("drop table bets_all")


def targets(con):
    """tgt: resolved mana markets with 20+ traders whose bets we hold in full; tb their bets; mvol totals."""
    con.execute(f"""
create or replace table tgt as
select r.market_id, r.event_id, r.open_ms, r.close_ms, mk.uniqueBettorCount
from mrow r join mk on mk.id = r.event_id
where mk.isResolved and mk.uniqueBettorCount >= {MIN_TRADERS}
  and mk.outcome_type in ('BINARY','MULTIPLE_CHOICE','PSEUDO_NUMERIC') and not r.answers_missing""")
    con.execute("""create or replace table tb as select b.* from bets b join tgt using (market_id)""")
    con.execute("""create or replace table mvol as
  select market_id, sum(premium) filter (where is_trade) premium, sum(notional) filter (where is_trade) notional,
         count(*) filter (where is_trade) trades, count(distinct userId) filter (where is_trade) traders
  from bets group by market_id""")


def markets_sql():
    return f"""
select 'manifold' venue, r.market_id, r.event_id, null::VARCHAR series_id, r.question, r.outcome_label,
       r.outcome_type as venue_category, c.venue_tags, c.category, c.category_basis, false is_combo, r.is_multi,
       make_timestamp(r.open_ms * 1000) open_ts, make_timestamp(r.close_ms * 1000) scheduled_close_ts,
       make_timestamp(r.settled_ms * 1000) settled_ts,
       case when mk.isResolved then 'resolved' when r.close_ms is not null and r.close_ms <= (select max(ms) from bets) then 'closed' else 'open' end status,
       r.settled_value, r.result_flag, r.resolution_raw,
       case when bc.complete then v.notional end volume_notional, case when bc.complete then v.premium end volume_premium,
       null::DOUBLE open_interest_last, mk.url,
       mk.outcome_type, mk.mechanism, mk.uniqueBettorCount unique_traders_contract,
       case when bc.complete then v.traders end unique_traders, case when bc.complete then v.trades end trades,
       mk.volume venue_volume_contract, bc.complete bets_complete, r.answers_missing,
       (mk.isResolved and mk.closeTime is not null and mk.resolutionTime is not null
        and abs(mk.closeTime - mk.resolutionTime) <= 60000) close_is_resolution,
       t.market_id is not null as has_paths, mk.listing_source, 'mana' currency
from mrow r join mk on mk.id = r.event_id left join mcat c on c.id = r.event_id
left join mvol v on v.market_id = r.market_id
left join (select market_id, true complete from tgt
           union
           select r2.market_id, true from mrow r2 join mk m2 on m2.id = r2.event_id
           where m2.createdTime < {DUMP_CUT} and coalesce(m2.lastBetTime, 0) < {DUMP_CUT}) bc on bc.market_id = r.market_id
left join tgt t on t.market_id = r.market_id
"""


def events_sql():
    return """
select r.event_id, any_value(r.question) title, any_value(c.category) category, count(*) n_markets,
       bool_or(r.is_multi) is_multi, make_timestamp(min(mk.createdTime) * 1000) open_ts,
       make_timestamp(any_value(mk.closeTime) * 1000) scheduled_close_ts,
       make_timestamp(any_value(mk.resolutionTime) * 1000) settled_ts, any_value(mk.isResolved) is_resolved,
       any_value(mk.resolution) resolution_raw, any_value(mk.outcome_type) outcome_type,
       any_value(d.shouldAnswersSumToOne) should_answers_sum_to_one, any_value(mk.uniqueBettorCount) unique_traders,
       any_value(mk.volume) venue_volume, any_value(mk.url) url, 'manifold' venue
from mrow r join mk on mk.id = r.event_id left join mcat c on c.id = r.event_id left join det d on d.id = r.event_id
group by r.event_id"""


def path_sql(unit, where=""):
    return f"""
select 'manifold' venue, market_id, date_trunc('{unit}', ts) as {unit}_utc,
       arg_max(probAfter, (ms, id)) price_close, arg_min(probBefore, (ms, id)) price_open,
       greatest(max(probAfter), max(probBefore)) price_high, least(min(probAfter), min(probBefore)) price_low,
       null::DOUBLE midpoint,
       sum(premium * (probBefore + probAfter) / 2) filter (where is_trade) / nullif(sum(premium) filter (where is_trade), 0) vwap,
       count(*) filter (where is_trade) trades, count(*) bets_all,
       coalesce(sum(notional) filter (where is_trade), 0) notional, coalesce(sum(premium) filter (where is_trade), 0) premium,
       count(distinct userId) filter (where is_trade) traders, null::DOUBLE open_interest
from tb {where} group by market_id, date_trunc('{unit}', ts)"""


def daily_paths(con):
    con.execute("create or replace table daily as " + path_sql("day"))
    con.execute("alter table daily alter column day_utc type DATE")


def hourly_sql(con):
    """The hourly path query, for markets with 1,000+ traders or M$1,000,000+ premium (table big)."""
    con.execute(f"""create or replace table big as
  select t.market_id from tgt t join mvol v using (market_id)
  where t.uniqueBettorCount >= {HOURLY_TRADERS} or v.premium >= {HOURLY_PREMIUM}""")
    return path_sql("hour", "where market_id in (select market_id from big)")


def horizon_sql(con, data_end_ms=None):
    """The pm_horizon_manifold query over tgt and tb. With data_end_ms, no horizon after it."""
    con.execute("""
create or replace table cum as
select market_id, ms, id, probAfter,
       sum(premium) filter (where is_trade) over w premium_to_date,
       count(*) filter (where is_trade) over w trades_to_date
from tb window w as (partition by market_id order by ms, id rows between unbounded preceding and current row)""")
    con.execute("""
create or replace table first_bet as
select market_id, arg_min(probBefore, (ms, id)) p0 from tb group by market_id""")
    end_cond = f"\n  and h.hms <= {int(data_end_ms)}" if data_end_ms is not None else ""
    con.execute(f"""
create or replace table hz as
select market_id, h.horizon, h.hms
from tgt, lateral (values ('h180', close_ms - {180 * DAY_MS}), ('h90', close_ms - {90 * DAY_MS}), ('h30', close_ms - {30 * DAY_MS}), ('h7', close_ms - {7 * DAY_MS}),
                          ('h1', close_ms - {DAY_MS}::BIGINT), ('open_plus_7', open_ms + {7 * DAY_MS}), ('last', close_ms)) h(horizon, hms)
where close_ms is not null and h.hms >= open_ms and h.hms <= close_ms
  and not (h.horizon = 'open_plus_7' and h.hms >= close_ms){end_cond}""")
    # distinct traders before each horizon (exact, per market): first trade time per trader
    con.execute("""
create or replace table trader_first as
select market_id, userId, min(ms) first_ms from tb where is_trade group by all""")
    return f"""
with a as (
  select hz.market_id, hz.horizon, hz.hms, c.probAfter, c.premium_to_date, c.trades_to_date, c.ms last_bet_ms
  from hz asof left join cum c on c.market_id = hz.market_id and c.ms < hz.hms),
tr as (
  select hz.market_id, hz.horizon, count(t.userId) traders_to_date
  from hz left join trader_first t on t.market_id = hz.market_id and t.first_ms < hz.hms group by all)
select 'manifold' venue, a.market_id, a.horizon, make_timestamp(a.hms * 1000) ts,
       coalesce(a.probAfter, f.p0) price,
       case when a.probAfter is not null then 'prob_after_last_bet'
            when f.p0 is not null then 'initial_prob_no_bets_yet' end price_basis,
       null::DOUBLE spread, coalesce(a.premium_to_date, 0) premium_to_date, coalesce(a.trades_to_date, 0) trades_to_date,
       tr.traders_to_date, make_timestamp(a.last_bet_ms * 1000) last_bet_ts,
       (coalesce(a.premium_to_date, 0) < {THIN_PREMIUM} or tr.traders_to_date < {THIN_TRADERS}) is_thin,
       'mana' currency
from a join tr using (market_id, horizon) left join first_bet f using (market_id)"""


# ---------------------------------------------------------------- the laptop build
def main():
    con = db()  # in memory; spills to data-local/work/open/tmp, so the 5 GB budget holds

    step("markets")
    excluded_cash = load_markets(con)
    step("topics")
    load_details(con)
    load_topics(con)
    categories(con)
    step("answers")
    answers(con)
    step("market rows")
    market_rows(con)
    step("bets")
    load_bets(con)
    bets(con)
    print(con.execute("select count(*), count(distinct contractId), min(ts), max(ts) from bets").fetchall()[0])
    targets(con)

    step("pm_markets_manifold")
    write_table(con, markets_sql(), "pm_markets_manifold", ["market_id"])
    write_table(con, events_sql(), "pm_events_manifold", ["event_id"])

    step("pm_price_daily_manifold")
    daily_paths(con)
    write_table(con, "select * from daily", "pm_price_daily_manifold", ["market_id", "day_utc"])

    step("pm_price_hourly_manifold")
    hsql = hourly_sql(con)
    print("hourly markets:", con.execute("select count(*), count(distinct split_part(market_id, ':', 1)) from big").fetchone())
    write_table(con, hsql, "pm_price_hourly_manifold", ["market_id", "hour_utc"])

    step("pm_horizon_manifold")
    write_table(con, horizon_sql(con), "pm_horizon_manifold", ["market_id", "horizon"])

    step("pm_category_day_manifold")
    con.execute(f"""
create or replace table cd_bets as
select c.category, b.ts::DATE as day_utc,
       count(*) filter (where is_trade) trades, sum(notional) filter (where is_trade) notional,
       sum(premium) filter (where is_trade) premium
from bets b join mcat c on c.id = b.contractId
where (b.ms < {DUMP_CUT}) or (b.ms >= {DUMP_CUT} and b.market_id in (select market_id from tgt))
group by all""")
    con.execute(f"""
create or replace table cd_open as
with days as (select unnest(range((select min(createdTime) from mk)::BIGINT // {DAY_MS} * {DAY_MS},
                                  (select max(ms) from bets) + 1, {DAY_MS})) d),
life as (select c.category, mk.createdTime s, coalesce(least(mk.resolutionTime, mk.closeTime), mk.closeTime, 9e15)::BIGINT e
         from mk join mcat c using (id))
select l.category, make_timestamp(days.d * 1000)::DATE day_utc, count(*) markets_open
from days join life l on l.s < days.d + {DAY_MS} and l.e >= days.d
group by all""")
    write_table(con, f"""
select 'manifold' venue, coalesce(o.category, b.category) category, coalesce(o.day_utc, b.day_utc) day_utc,
       coalesce(b.trades, 0) trades, coalesce(b.notional, 0) contracts, coalesce(b.notional, 0) notional,
       coalesce(b.premium, 0) premium, null::DOUBLE open_interest, coalesce(o.markets_open, 0) markets_open,
       0 combos_trades, 0::DOUBLE combos_premium,
       case when coalesce(o.day_utc, b.day_utc) < make_timestamp({DUMP_CUT} * 1000)::DATE then 'all markets (bulk dump)'
            else 'resolved markets with 20+ traders only (API)' end coverage,
       'mana' currency
from cd_open o full join cd_bets b on o.category = b.category and o.day_utc = b.day_utc""",
                "pm_category_day_manifold", ["category", "day_utc"])

    step("pm_category_map/manifold")
    (TABLES / "pm_category_map").mkdir(exist_ok=True)
    con.execute("""create or replace table cmap_out as
select 'manifold' venue, c.slug venue_category, coalesce(c.category, 'other') category,
       coalesce(c.rule, 'no rule matched: other') rule, count(distinct m.id) n_markets
from cmap c left join mtopic m using (slug) group by all""")
    dup = con.execute("select count(*) - count(distinct venue_category) from cmap_out").fetchone()[0]
    assert dup == 0
    con.execute(f"COPY (select * from cmap_out order by venue_category) TO '{TABLES}/pm_category_map/manifold.parquet' (FORMAT parquet)")
    print("category map rows:", con.execute("select count(*) from cmap_out").fetchone()[0], "excluded CASH markets:", excluded_cash)


if __name__ == "__main__":
    main()
