"""The Fed and the economy: pm_app_fed_next, pm_app_fed_past, pm_app_macro.

- Outcomes of a meeting: Kalshi KXFEDDECISION markets by ticker suffix (C26 = cut more than 25 bp, C25, H0 = hold,
  H25, H26 = hike more than 25 bp); Polymarket meeting events by outcome label. Prices are normalised across a
  meeting's outcomes so they sum to 1.
- Past meetings: the normalised price of the outcome that happened (pm_fomc) at h1, h7 and h30 from
  pm_horizon_scored, whose horizons are anchored on the FOMC statement time.
- Macro: Kalshi's CPI year-on-year (KXCPIYOY) and payrolls (KXPAYROLLS) ladders of "above X" markets, turned into
  brackets (the price of "above a" minus "above b"), forced to fall with the threshold, normalised, at h1 (the day
  before the release; the markets close at the release). Polymarket's CPI events are left out (see the table doc).

meetings() and next_meeting() hold the rules for the next meeting's table. main() feeds them the local tables; the
daily refresh (pipeline/daily/now.py) feeds them the same inputs fetched from the venues' APIs. The past meetings
and macro read the scored horizons and are built here only.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, duck, t, write  # noqa: E402

HS = TABLES / "pm_horizon_scored.parquet"
LABEL = {"cut_50": ("Cut 50 bp or more", 1), "cut_25": ("Cut 25 bp", 2), "hold": ("Hold", 3),
         "hike_25": ("Hike 25 bp", 4), "hike_50": ("Hike 50 bp or more", 5)}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"]


def poly_outcome(label: str | None, question: str | None) -> str | None:
    s = f"{label or ''} {question or ''}".lower()
    if re.search(r"no change|maintain|unchanged|pause", s):
        return "hold"
    m = re.search(r"(\d+)\+?\s*bps?\s*(decrease|cut|increase|hike)|(decrease|cut|increase|hike)s?\s*(?:interest rates\s*)?by\s*(\d+)", s)
    if not m:
        return None
    n = int(m.group(1) or m.group(4))
    up = (m.group(2) or m.group(3)) in ("increase", "hike")
    return ("hike_" if up else "cut_") + ("50" if n >= 50 else "25")


def load_local(con):
    """The inputs meetings() and next_meeting() read, from the local tables; returns the day the next meeting is
    looked up after (the newest hour in Polymarket's hourly prices)."""
    for view, table in (("fomc_src", "pm_fomc"), ("mk_k", "pm_markets_kalshi"), ("mk_p", "pm_markets_polymarket"),
                        ("pd_k", "pm_price_daily_kalshi"), ("pd_p", "pm_price_daily_polymarket")):
        con.execute(f"create temp view {view} as select * from {t(table)}")
    return con.execute(f"select max(hour_ts)::date from {t('pm_price_hourly_polymarket')}").fetchall()[0][0]


def meetings(con, log=print) -> None:
    """fm1: one event per meeting and venue, one market per outcome, from fomc_src, mk_k and mk_p."""
    con.create_function("poly_outcome", poly_outcome, ["VARCHAR", "VARCHAR"], "VARCHAR", null_handling="special")
    con.execute("""create temp table fomc as
        select meeting_date, decision, change_bp, statement_ts,
               case when decision = 'hold' then 'hold' when decision = 'cut' and change_bp <= -50 then 'cut_50'
                    when decision = 'cut' then 'cut_25' when decision = 'hike' and change_bp >= 50 then 'hike_50'
                    when decision = 'hike' then 'hike_25' end outcome
        from fomc_src where not coalesce(is_notation_vote, false)""")
    mon = "|".join(MONTHS)
    # ---- every meeting market on both venues, with its meeting and outcome
    con.execute(f"""create temp table fm as
        select 'kalshi' venue, m.market_id, m.event_id, f.meeting_date,
               case regexp_extract(m.market_id, '-([CH]\\d+)$', 1) when 'C26' then 'cut_50' when 'C25' then 'cut_25'
                    when 'H0' then 'hold' when 'H25' then 'hike_25' when 'H26' then 'hike_50' end outcome,
               m.settled_value, m.open_ts, m.volume_notional vol
        from mk_k m join fomc f
          on year(f.meeting_date) = 2000 + try_cast(regexp_extract(m.event_id, '-(\\d{{2}})[A-Z]{{3}}$', 1) as int)
         and upper(strftime(f.meeting_date, '%b')) = regexp_extract(m.event_id, '-\\d{{2}}([A-Z]{{3}})$', 1)
        where m.series_id = 'KXFEDDECISION'
        union all
        select 'polymarket', m.market_id, m.event_id, f.meeting_date, poly_outcome(m.outcome_label, m.question),
               m.settled_value, m.open_ts, m.volume_notional
        from mk_p m join fomc f
          on regexp_extract(lower(m.question), '({mon})', 1) = lower(strftime(f.meeting_date, '%B'))
         and coalesce(try_cast(regexp_extract(m.question, '(20\\d\\d)', 1) as int), year(m.scheduled_close_ts)) = year(f.meeting_date)
         and abs(date_diff('day', f.meeting_date, m.scheduled_close_ts::date)) <= 3
        where m.category = 'fed' and regexp_matches(lower(m.question), 'meeting')
          and regexp_matches(lower(m.question), 'interest rate|bps|no change')""")
    con.execute("delete from fm where outcome is null")
    # one event per meeting and venue: the one with the most outcomes, then the most contracts traded (Polymarket lists
    # some meetings twice; for September 2026 a second, smaller event settled 'no change' although the Fed hiked)
    con.execute("""create temp table fev as
        select venue, meeting_date, arg_max(event_id, n * 1e15 + vol) event_id from (
            select venue, meeting_date, event_id, count(distinct outcome) n, coalesce(sum(vol), 0) vol from fm group by all) group by all""")
    con.execute("""create temp table fm1 as select fm.* from fm join fev using (venue, meeting_date, event_id)
                   qualify row_number() over (partition by venue, meeting_date, outcome order by market_id) = 1""")
    log("meetings by venue", con.execute("select venue, count(distinct meeting_date), count(*) from fm1 group by 1").fetchall())


def past(con, emit) -> None:
    # ---- past meetings: the normalised price of what happened, at h1, h7, h30
    con.execute(f"""create temp table hp as
        select fm1.venue, fm1.meeting_date, fm1.outcome, h.horizon, h.price_raw, h.ts
        from fm1 join '{HS}' h on h.venue = fm1.venue and h.market_id = fm1.market_id
        where h.horizon in ('h1', 'h7', 'h30') and h.price_raw is not null""")
    con.execute("""create temp table hpn as
        select venue, meeting_date, outcome, horizon, price_raw / sum(price_raw) over (partition by venue, meeting_date, horizon) p,
               count(*) over (partition by venue, meeting_date, horizon) n_out
        from hp""")
    emit(f"""
        select f.meeting_date, f.decision,
               case f.outcome when 'hold' then 'Held' when 'cut_25' then 'Cut 25 bp' when 'cut_50' then 'Cut ' || (-f.change_bp) || ' bp'
                    when 'hike_25' then 'Hiked 25 bp' else 'Hiked ' || f.change_bp || ' bp' end decision_label,
               v.venue,
               max(p) filter (where horizon = 'h1' and h.outcome = f.outcome) price_1d,
               max(p) filter (where horizon = 'h7' and h.outcome = f.outcome) price_7d,
               max(p) filter (where horizon = 'h30' and h.outcome = f.outcome) price_30d,
               max(n_out)::bigint n_outcomes, false is_sample
        from fomc f join (select distinct venue, meeting_date from fm1) v using (meeting_date)
        left join hpn h on h.venue = v.venue and h.meeting_date = f.meeting_date
        where f.outcome is not null
        group by all having max(p) filter (where h.outcome = f.outcome) is not null
        order by 1, 4""", "pm_app_fed_past", ["meeting_date", "venue"])


def next_meeting(con, after, emit, log=print) -> None:
    """pm_app_fed_next for the first meeting after the day `after`, from fm1 and the daily prices pd_k and pd_p."""
    # ---- next meeting: daily path per outcome. `price` is the raw daily price (Kalshi daily VWAP, Polymarket end-of-day
    # midpoint), an outcome's last price carried forward at most 3 days. `price_norm` scales a venue's outcomes to sum
    # to 1, only on days when every outcome listed that day has a price; other days keep it null (is_normalised false).
    nxt = con.execute(f"select min(meeting_date) from fomc where meeting_date > DATE '{after}'").fetchone()[0]
    log("next meeting", nxt)
    con.execute(f"""create temp table nd as
        select 'kalshi' venue, fm1.outcome, d."day" "day", d.vwap p
        from fm1 join pd_k d on fm1.venue = 'kalshi' and d.market_id = fm1.market_id
        where fm1.meeting_date = DATE '{nxt}' and d.vwap is not null
        union all
        select 'polymarket', fm1.outcome, d."day", coalesce(d.midpoint, d.vwap)
        from fm1 join pd_p d on fm1.venue = 'polymarket' and d.market_id = fm1.market_id
        where fm1.meeting_date = DATE '{nxt}' and coalesce(d.midpoint, d.vwap) is not null""")
    con.execute(f"""create temp table listed as
        select venue, outcome, open_ts::date open_day from fm1 where meeting_date = DATE '{nxt}'""")
    con.execute("""create temp table grid as
        select g.venue, o.outcome, unnest(generate_series(g.d0, g.d1, interval 1 day))::date "day"
        from (select venue, min("day") d0, max("day") d1 from nd group by 1) g
        join (select distinct venue, outcome from nd) o using (venue)""")
    con.execute("""create temp table filled as
        select g.venue, g.outcome, g."day", n.p, g."day" > n."day" is_carried
        from grid g asof left join nd n on n.venue = g.venue and n.outcome = g.outcome and n."day" <= g."day"
        where g."day" - n."day" <= 3 and g."day" > (select max("day") from nd) - 180""")
    con.execute("""create temp table dayok as
        select f.venue, f."day", count(*) n_priced,
               (select count(*) from listed l where l.venue = f.venue and l.open_day <= f."day") n_listed
        from filled f group by all""")
    con.execute("create temp table lab (outcome varchar, outcome_label varchar, outcome_order bigint)")
    con.executemany("insert into lab values (?, ?, ?)", [(k, v[0], v[1]) for k, v in LABEL.items()])
    emit(f"""
        select DATE '{nxt}' meeting_date, f.outcome, l.outcome_label, l.outcome_order, f.venue, f."day", f.p price,
               case when d.n_priced >= d.n_listed then f.p / sum(f.p) over (partition by f.venue, f."day") end price_norm,
               d.n_priced >= d.n_listed is_normalised, f.is_carried, false is_sample
        from filled f join lab l using (outcome) join dayok d using (venue, "day")
        order by venue, outcome_order, "day" """, "pm_app_fed_next", ["outcome", "venue", "day"])
    log("fed_next days not normalised:", con.execute("""select venue, count(distinct "day") filter (where not is_normalised),
        count(distinct "day") from out_pm_app_fed_next group by 1""").fetchall())


def main() -> None:
    con = duck()
    after = load_local(con)

    def emit(sql: str, name: str, key: list[str]) -> None:
        write(con, sql, name, key)
        con.execute(f"create or replace temp table out_{name} as select * from '{TABLES / f'{name}.parquet'}'")

    meetings(con)
    past(con, emit)
    next_meeting(con, after, emit)
    macro(con)


def macro(con) -> None:
    con.execute(f"""create temp table rel as
        select series, reference_month, release_ts, first_print_rounded, first_print_value,
               -- the previous month's first print: the naive "same as last month" guess
               lag(first_print_rounded) over (partition by series order by reference_month) prev_rounded,
               lag(first_print_value) over (partition by series order by reference_month) prev_value
        from {t('pm_bls_releases')} where series in ('cpi_yoy_nsa', 'payrolls_mom_change')""")
    con.execute(f"""create temp table lad as
        select case m.series_id when 'KXCPIYOY' then 'cpi_yoy' else 'payrolls' end series, m.event_id, m.market_id,
               m.floor_strike x, m.scheduled_close_ts,
               make_date(2000 + try_cast(regexp_extract(m.event_id, '-(\\d{{2}})[A-Z]{{3}}', 1) as int),
                         list_position(['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'],
                                       regexp_extract(m.event_id, '-\\d{{2}}([A-Z]{{3}})', 1)), 1) reference_month,
               h.price_raw p
        from {t('pm_markets_kalshi')} m
        join '{HS}' h on h.venue = 'kalshi' and h.market_id = m.market_id and h.horizon = 'h1' and h.price_raw is not null
        where m.series_id in ('KXCPIYOY', 'KXPAYROLLS') and m.strike_type = 'greater' and m.floor_strike is not null""")
    # "above x" must fall as x rises: a running minimum from the bottom threshold up
    con.execute("""create temp table lad2 as
        select *, min(p) over (partition by event_id order by x rows unbounded preceding) pm from lad""")
    con.execute("""create temp table br as
        select series, event_id, reference_month, x, lead(x) over w x_next, pm - coalesce(lead(pm) over w, 0) bp,
               1 - first_value(pm) over w bottom
        from lad2 window w as (partition by event_id order by x)""")
    # normalise over the shown brackets plus the bottom one ("x1 or below", not shown)
    write(con, """
        select b.series, case b.series when 'cpi_yoy' then 'CPI, 12-month change' else 'Payrolls, monthly change' end series_label,
               case b.series when 'cpi_yoy' then 'percent' else 'thousand jobs' end unit, b.reference_month,
               coalesce(r.release_ts, k.close_ts)::timestamptz release_ts,
               case b.series when 'cpi_yoy' then r.first_print_rounded else r.first_print_value end first_print,
               'kalshi' venue,
               -- CPI: one-decimal prints, so "above 3.6" is "3.7 or more": the bracket starts at the print it holds;
               -- payrolls: thousands, "over x up to y"
               case b.series when 'cpi_yoy' then round(b.x + 0.1, 1) else b.x / 1000 end bracket_lo,
               case when b.x_next is null then null when b.series = 'cpi_yoy' then round(b.x_next + 0.1, 1) else b.x_next / 1000 end bracket_hi,
               case when b.series = 'cpi_yoy' and b.x_next is not null and round(b.x_next - b.x, 1) = 0.1 then round(b.x + 0.1, 1)::varchar || '%'
                    when b.series = 'cpi_yoy' and b.x_next is null then round(b.x + 0.1, 1)::varchar || '% or more'
                    when b.series = 'cpi_yoy' then round(b.x + 0.1, 1)::varchar || '% to ' || round(b.x_next, 1)::varchar || '%'
                    when b.x_next is null then 'Over ' || (b.x / 1000)::bigint || 'k'
                    else 'Over ' || (b.x / 1000)::bigint || 'k to ' || (b.x_next / 1000)::bigint || 'k' end bracket_label,
               greatest(b.bp, 0) / nullif(sum(greatest(b.bp, 0)) over (partition by b.event_id) + max(greatest(b.bottom, 0)) over (partition by b.event_id), 0) price_1d,
               coalesce(case when b.series = 'cpi_yoy' then r.first_print_rounded > b.x + 1e-9 and (b.x_next is null or r.first_print_rounded <= b.x_next + 1e-9)
                    else r.first_print_value > b.x / 1000 and (b.x_next is null or r.first_print_value <= b.x_next / 1000) end, false) has_print,
               case b.series when 'cpi_yoy' then r.prev_rounded else r.prev_value end prev_print,
               coalesce(case when b.series = 'cpi_yoy' then r.prev_rounded > b.x + 1e-9 and (b.x_next is null or r.prev_rounded <= b.x_next + 1e-9)
                    else r.prev_value > b.x / 1000 and (b.x_next is null or r.prev_value <= b.x_next / 1000) end, false) has_prev_print,
               false is_sample
        from br b
        left join rel r on r.reference_month = b.reference_month
             and r.series = case b.series when 'cpi_yoy' then 'cpi_yoy_nsa' else 'payrolls_mom_change' end
        left join (select event_id, max(scheduled_close_ts) close_ts from lad group by 1) k using (event_id)
        order by 1, 4, 8""", "pm_app_macro", ["series", "reference_month", "venue", "bracket_lo"])
    # how often the bracket priced highest the day before held the first print, against the naive guess that the
    # number repeats last month's (the bracket holding the previous print); releases with both prints known
    print("macro hits:", con.execute(f"""
        with m as (select * from '{TABLES / 'pm_app_macro.parquet'}'),
        rel as (select series, reference_month, bool_or(has_print) any_print, bool_or(has_prev_print) any_prev,
                       arg_max(has_print, price_1d) top_hit, bool_or(has_print and has_prev_print) naive_hit
                from m where first_print is not null and prev_print is not null group by all)
        select series, count(*) releases, count(*) filter (where top_hit) market_hits, count(*) filter (where naive_hit) naive_hits,
               count(*) filter (where any_print) print_in_shown_brackets, count(*) filter (where any_prev) prev_in_shown_brackets
        from rel group by 1 order by 1""").fetchall())


if __name__ == "__main__":
    main()
