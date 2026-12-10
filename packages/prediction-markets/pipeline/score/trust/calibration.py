"""pm_calibration and the "How far to trust a price" page tables, from pm_horizon_scored.

  calibration.py        -> pm_calibration, pm_app_calibration, pm_app_skill, pm_app_money, pm_app_status_quo,
                           pm_app_longshot, pm_app_scoring, pm_app_mid_margin
                           (+ data-local/work/score-trust/midterm_races.parquet, the per-race rows behind the last)

Scored rows: is_scored (a standard horizon, priced, not dropped, settled, not void). "Above the floor" also means
not thin. Prices are event-normalised (`price`); the longshot table uses the raw venue price, the price one could
actually pay.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import KWORK, TABLES, WORK, duck, t, wilson, write  # noqa: E402

HS = TABLES / "pm_horizon_scored.parquet"
CLIP = 0.001


def logistic_slope(p: np.ndarray, y: np.ndarray, cl: np.ndarray):
    """Fit y ~ a + b * logit(p) by IRLS (y may be fractional); b with a cluster-robust (by event) 95% interval."""
    if len(p) < 30 or y.min() == y.max():
        return None, None, None
    x = np.log(np.clip(p, 0.005, 0.995) / (1 - np.clip(p, 0.005, 0.995)))
    X = np.column_stack([np.ones_like(x), x])
    beta = np.array([0.0, 1.0])
    for _ in range(50):
        eta = X @ beta
        mu = 1 / (1 + np.exp(-np.clip(eta, -30, 30)))
        w = np.clip(mu * (1 - mu), 1e-9, None)
        z = eta + (y - mu) / w
        XtW = X.T * w
        try:
            nb = np.linalg.solve(XtW @ X, XtW @ z)
        except np.linalg.LinAlgError:
            return None, None, None
        if np.max(np.abs(nb - beta)) < 1e-8:
            beta = nb
            break
        beta = nb
    mu = 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))
    w = mu * (1 - mu)
    bread = np.linalg.inv((X.T * w) @ X)
    sc = X * (y - mu)[:, None]
    _, inv = np.unique(cl, return_inverse=True)
    g = np.zeros((inv.max() + 1, 2))
    np.add.at(g, inv, sc)
    G = g.shape[0]
    adj = G / (G - 1) if G > 1 else 1.0
    V = bread @ (g.T @ g) @ bread * adj
    se = float(np.sqrt(max(V[1, 1], 0)))
    b = float(beta[1])
    return b, b - 1.96 * se, b + 1.96 * se


def main() -> None:
    con = duck()
    con.execute(f"""create temp table s as
        select venue, market_id, venue || ':' || coalesce(event_id, market_id) ev, category, horizon, price, price_raw,
               settled_value y, is_thin, spread, premium_to_date, ts, question, outcome_label, is_multi, fee_type,
               fees_enabled, base_rate, norm_status, drop_reason, anchor_basis, currency
        from '{HS}' where is_scored""")
    # pooled rows: every scored row also counts under venue 'all' and category 'all'
    con.execute("""create temp table sp as
        select v.venue, c.category, s.* exclude (venue, category)
        from s, lateral (select s.venue venue union all select 'all') v, lateral (select s.category category union all select 'all') c""")
    con.execute("""create temp table g as
        select venue, category, horizon, avg(y) base_rate, count(*) gn
        from sp where not is_thin group by all""")
    # ---- pm_calibration: venue x category x horizon x population x bin
    con.execute("""create temp table cal as
        select sp.venue, sp.category, sp.horizon, case when sp.is_thin then 'thin' else 'above_floor' end population,
               least(floor(sp.price * 10) / 10, 0.9) bin_lo, count(*) n, count(distinct sp.ev) n_events,
               avg(sp.price) mean_price, avg(sp.y) yes_rate, sum(sp.y) k,
               avg((sp.price - sp.y) ^ 2) brier,
               avg(-(sp.y * ln(greatest(sp.price, 0.001)) + (1 - sp.y) * ln(greatest(1 - sp.price, 0.001)))) log_loss,
               any_value(g.base_rate) base_rate, any_value(g.gn) group_n
        from sp left join g using (venue, category, horizon)
        group by all""")
    rows = con.execute("select venue, category, horizon, population, bin_lo, k, n from cal").fetchall()
    wl = [(r[0], r[1], r[2], r[3], r[4], *wilson(r[5], r[6])) for r in rows]
    con.execute("create temp table wl (venue varchar, category varchar, horizon varchar, population varchar, bin_lo double, lo double, hi double)")
    con.executemany("insert into wl values (?, ?, ?, ?, ?, ?, ?)", wl)
    write(con, """select c.venue, c.category, c.horizon, c.population, c.bin_lo, c.n, c.n_events, c.mean_price, c.yes_rate,
                         w.lo, w.hi, c.brier, c.log_loss, c.base_rate, c.group_n
                  from cal c join wl w using (venue, category, horizon, population, bin_lo)
                  order by venue, category, horizon, population, bin_lo""",
          "pm_calibration", ["venue", "category", "horizon", "population", "bin_lo"])
    PC = TABLES / "pm_calibration.parquet"
    write(con, f"""select venue, category, horizon, bin_lo, n, mean_price, yes_rate, lo, hi, base_rate, false is_sample
                   from '{PC}' where population = 'above_floor' and horizon <> 'last'
                   order by venue, category, horizon, bin_lo""",
          "pm_app_calibration", ["venue", "category", "horizon", "bin_lo"])

    # ---- pm_app_skill: venue x category x horizon, with the logistic calibration slope
    con.execute("""create temp table sk as
        select sp.venue, sp.category, sp.horizon, count(*) n_markets, count(distinct sp.ev) n_events,
               avg((sp.price - sp.y) ^ 2) brier,
               avg(-(sp.y * ln(greatest(sp.price, 0.001)) + (1 - sp.y) * ln(greatest(1 - sp.price, 0.001)))) log_loss,
               any_value(g.base_rate) base_rate, avg((g.base_rate - sp.y) ^ 2) brier_base
        from sp join g using (venue, category, horizon) where not sp.is_thin group by all""")
    slopes = []
    for venue, cat, hz in con.execute("select venue, category, horizon from sk").fetchall():
        p, y, cl = con.execute(
            "select list(price), list(y), list(ev) from sp where not is_thin and venue = ? and category = ? and horizon = ?",
            [venue, cat, hz]).fetchone()
        b, lo, hi = logistic_slope(np.array(p, dtype=float), np.array(y, dtype=float), np.array(cl))
        slopes.append((venue, cat, hz, b, lo, hi))
    con.execute("create temp table sl (venue varchar, category varchar, horizon varchar, slope double, slope_lo double, slope_hi double)")
    con.executemany("insert into sl values (?, ?, ?, ?, ?, ?)", slopes)
    write(con, """select sk.venue, sk.category, sk.horizon, n_markets, n_events, brier, log_loss, base_rate, brier_base,
                         1 - brier / nullif(brier_base, 0) skill, slope, slope_lo, slope_hi, false is_sample
                  from sk join sl using (venue, category, horizon) order by all""",
          "pm_app_skill", ["venue", "category", "horizon"])

    # ---- pm_app_money: premium bands at h7, dollars only (Manifold's mana left out)
    con.execute("""create temp table mo as
        select v.venue, case when premium_to_date < 1000 then 'under_1k' when premium_to_date < 10000 then '1k_10k'
                             when premium_to_date < 100000 then '10k_100k' when premium_to_date < 1000000 then '100k_1m'
                             else 'over_1m' end band, s.*
        from s, lateral (select s.venue venue union all select 'all') v
        where s.horizon = 'h7' and s.venue in ('kalshi', 'polymarket') and s.premium_to_date is not null
          and (not s.is_thin or s.premium_to_date < 1000)""")
    write(con, """select venue, band,
                         case band when 'under_1k' then 'Under $1,000 (thin)' when '1k_10k' then '$1,000 to $10,000'
                              when '10k_100k' then '$10,000 to $100,000' when '100k_1m' then '$100,000 to $1 million'
                              else 'Over $1 million' end band_label,
                         case band when 'under_1k' then 1 when '1k_10k' then 2 when '10k_100k' then 3 when '100k_1m' then 4 else 5 end::bigint band_order,
                         band = 'under_1k' is_thin, count(*) n, avg((price - y) ^ 2) brier,
                         avg((base_rate - y) ^ 2) brier_base, 1 - avg((price - y) ^ 2) / nullif(avg((base_rate - y) ^ 2), 0) skill,
                         false is_sample
                  from mo where base_rate is not null group by venue, band order by venue, band_order""",
          "pm_app_money", ["venue", "band"])

    # ---- pm_app_status_quo: framing from the question text (rule below)
    con.execute(r"""create temp table fr as
        select *, case
            when regexp_matches(lower(question || ' ' || coalesce(outcome_label, '')),
                 '\b(remain|remains|stay|stays|still|continue|continues|unchanged|no change|maintain|maintains|survive|survives|keep|keeps)\b')
              or (category = 'fed' and regexp_matches(lower(coalesce(outcome_label, '') || ' ' || question), '\b(hold|holds|pause|0 ?bps|no change)\b'))
              then 'status_quo'
            when regexp_matches(lower(question),
                 '\b(out|leave|leaves|resign|resigns|fired|removed|impeach|impeached|indicted|arrested|convicted|invade|invades|invasion|ceasefire|deal|agreement|treaty|announce|announces|launch|launches|release|released|pass|passes|sign|signs|signed|become law|acquire|acquires|ban|bans|banned|recession|shutdown|default|declare|declares|strike|strikes|attack|attacks|war|cut|cuts|hike|hikes|raise|raises|lower|lowers|die|dies|meet|meets|visit|visits|confirm|confirmed|nominate|nominated|happen|occur|end|ends|win the nobel|step down|pardon|pardons|tariff|tariffs)\b')
              then 'change' end framing
        from s
        where horizon = 'h7' and not is_thin and not is_multi
          and category in ('politics_us', 'world', 'fed', 'economy', 'science_tech', 'culture', 'other')""")
    con.execute("""create temp table sq as select framing, least(floor(price * 10) / 10, 0.9) bin_lo, count(*) n,
                   avg(price) mean_price, avg(y) yes_rate, sum(y) k from fr where framing is not null group by all""")
    sq = con.execute("select framing, bin_lo, n, mean_price, yes_rate, k from sq").fetchall()
    con.execute("create temp table sqw (framing varchar, bin_lo double, n bigint, mean_price double, yes_rate double, lo double, hi double)")
    con.executemany("insert into sqw values (?, ?, ?, ?, ?, ?, ?)", [(a, b, n, m, yr, *wilson(k, n)) for a, b, n, m, yr, k in sq])
    write(con, "select *, false is_sample from sqw order by framing, bin_lo", "pm_app_status_quo", ["framing", "bin_lo"])
    print("framing counts", con.execute("select framing, venue, count(*) from fr group by all order by all").fetchall())

    # ---- pm_app_longshot: buy Yes at the raw venue price at h7, hold to settlement
    # Kalshi taker fee 0.07 p (1 - p) per contract (Kalshi's fee schedule). Polymarket: fee = rate p (1 - p) per share,
    # rate by the market's fee schedule (docs.polymarket.com fees page, read 2026-12-09), only from 30 March 2026
    # and only where the market has fees enabled. Half the spread: Kalshi's quoted spread at the horizon, else the
    # median quoted spread of Kalshi h7 rows in the same bucket; Polymarket's spread history does not exist, so its
    # return_after carries the fee only.
    con.execute("""create temp table ls as
        select venue, price_raw p, y, spread, ts, fee_type, fees_enabled,
               case when price_raw < 0.05 then 0.0 when price_raw < 0.10 then 0.05 when price_raw < 0.20 then 0.10
                    else least(floor(price_raw * 10) / 10, 0.9) end bucket_lo
        from s where horizon = 'h7' and not is_thin and venue in ('kalshi', 'polymarket') and price_raw > 0""")
    con.execute("""create temp table lsb as select bucket_lo, median(spread) med_spread from ls
                   where venue = 'kalshi' and spread is not null group by 1""")
    con.execute("""create temp table ls2 as
        select ls.*, case when venue = 'kalshi' then 0.07 * p * (1 - p)
                          when fees_enabled and ts >= TIMESTAMP '2026-03-30' then p * (1 - p) * case
                               when fee_type in ('crypto_15_min', 'crypto_btc_5m_15m_fees') then 0.05
                               when fee_type like 'crypto%' then 0.01
                               when fee_type like 'sports%' then 0.05
                               when fee_type = 'finance_prices_fees' then 0.05
                               when fee_type = 'tech_fees' then 0.05
                               when fee_type = 'politics_elections_fees' then 0.05
                               when fee_type in ('politics_fees', 'economics_fees', 'culture_fees', 'weather_fees', 'mentions_fees') then 0.01
                               when fee_type = 'zero_fees' then 0
                               when fee_type = 'general_fees' then 0.05
                               else 0 end
                          else 0 end fee,
               case when venue = 'kalshi' then coalesce(spread, lsb.med_spread, 0) / 2 else 0 end half_spread
        from ls left join lsb using (bucket_lo)""")
    write(con, """select venue, bucket_lo, case when bucket_lo = 0 then 0.05 when bucket_lo = 0.05 then 0.10
                                                when bucket_lo = 0.10 then 0.20 else bucket_lo + 0.1 end bucket_hi,
                         count(*) n, avg(y / p - 1) return_before, avg(y / (p + fee + half_spread) - 1) return_after,
                         false is_sample
                  from ls2 group by venue, bucket_lo order by venue, bucket_lo""",
          "pm_app_longshot", ["venue", "bucket_lo"])

    scoring(con)
    mid_margin(con)


def scoring(con) -> None:
    con.execute(f"""create temp table venue_h7 as
        -- h7 exactly as the venue tables give it: from the listed close, no anchor, no answer guard, Manifold's
        -- early-resolving markets kept, raw (not normalised) prices; the venue's own thin flag
        select v.venue, v.market_id, v.price, m.y
        from (
          select 'kalshi' venue, market_id, price, is_thin from {t('pm_horizon_kalshi')} where horizon = 'h7'
          union all select 'polymarket', market_id, price, is_thin from {t('pm_horizon_polymarket')} where horizon = 'h7'
          union all select 'manifold', market_id, price, is_thin from {t('pm_horizon_manifold')} where horizon = 'h7') v
        join (select venue, market_id, any_value(settled_value) y, bool_or(is_void) is_void from '{HS}' group by all) m
          using (venue, market_id)
        where v.price is not null and not coalesce(v.is_thin, true) and m.y is not null and not m.is_void""")
    # the venue's final traded price: Kalshi last_price, Polymarket's last daily close (Yes side), Manifold's
    # probability at close
    con.execute(f"""create temp table lastp as
        select 'kalshi' venue, market_id, last_price p from {t('pm_markets_kalshi')} where last_price is not null
        union all select 'polymarket', market_id, arg_max(coalesce(close, midpoint), day) from {t('pm_price_daily_polymarket')}
                  where coalesce(close, midpoint) is not null group by market_id
        union all select 'manifold', market_id, price_raw from '{HS}' where venue = 'manifold' and horizon = 'last' and price_raw is not null""")
    # The horizon rows score one common set: markets above the floor at h1, h7, h30 and one week after opening, with
    # a final trade. So the rows differ only by when the price was taken.
    con.execute("""create temp table common as
        select venue, market_id from s where not is_thin and horizon in ('h1', 'h7', 'h30', 'open_plus_7')
        group by all having count(distinct horizon) = 4
        intersect select venue, market_id from lastp""")
    con.execute("""create temp table cs as select s.* from s semi join common using (venue, market_id)""")
    h7 = "select venue, ev, (price - y) ^ 2 b from s where not is_thin and horizon = 'h7'"
    # value rows (vals) and their baselines (base): each "what changes" row against the same h7 markets without the
    # change, or, where the choice is which markets count, against the default h7 set
    con.execute(f"""create temp table vals as
        select 'last' method_key, cs.venue, cs.ev, (l.p - cs.y) ^ 2 b from cs join lastp l using (venue, market_id) where cs.horizon = 'h7'
        union all select horizon, venue, ev, (price - y) ^ 2 from cs where horizon in ('h1', 'h7', 'h30', 'open_plus_7')
        union all select 'h7_per_event', venue, ev, b from ({h7})
        union all select 'h7_with_thin', venue, ev, (price - y) ^ 2 from s where horizon = 'h7'
        union all select 'h7_premium_10k', venue, ev, (price - y) ^ 2 from s
                  where not is_thin and horizon = 'h7' and venue <> 'manifold' and premium_to_date >= 10000
        union all select 'h7_no_anchor', v.venue, s.ev, (v.price - s.y) ^ 2 from venue_h7 v
                  join s on s.venue = v.venue and s.market_id = v.market_id and s.horizon = 'h7' and not s.is_thin
        union all select 'h7_no_guard', venue, ev, (price - y) ^ 2 from (
            select venue, venue || ':' || coalesce(event_id, market_id) ev, price, settled_value y from '{HS}'
            where horizon = 'h7' and not is_thin and outcome_ok and (drop_reason is null or drop_reason = 'after_answer'))""")
    con.execute(f"""create temp table base as
        select m.method_key, cs.venue, cs.ev, (cs.price - cs.y) ^ 2 b
        from cs, (values ('last'), ('h1'), ('h7'), ('h30'), ('open_plus_7')) m(method_key) where cs.horizon = 'h7'
        union all select 'h7_per_event', venue, ev, b from ({h7})
        union all select 'h7_with_thin', venue, ev, b from ({h7})
        union all select 'h7_premium_10k', venue, ev, b from ({h7}) where venue <> 'manifold'
        -- the same markets, raw prices on both sides, so only the anchor and the answer guard differ
        union all select 'h7_no_anchor', s.venue, s.ev, (s.price_raw - s.y) ^ 2 from s
                  semi join venue_h7 v on v.venue = s.venue and v.market_id = s.market_id
                  where s.horizon = 'h7' and not s.is_thin
        union all select 'h7_no_guard', venue, ev, b from ({h7})""")
    labels = [("last", "Last trade (never used)", 1), ("h1", "1 day before close", 2),
              ("h7", "7 days before close", 3), ("h30", "30 days before close", 4),
              ("open_plus_7", "One week after opening", 5), ("h7_per_event", "7 days, each event counted once", 6),
              ("h7_with_thin", "7 days, thin markets included", 7),
              ("h7_premium_10k", "7 days, over $10,000 traded", 8),
              ("h7_no_anchor", "7 days from the listed close", 9),
              ("h7_no_guard", "7 days, after-answer prices kept", 10)]
    con.execute("create temp table ml (method_key varchar, method_label varchar, method_order bigint)")
    con.executemany("insert into ml values (?, ?, ?)", labels)

    def agg(src: str, per_event: bool) -> str:
        # pooled over venues; per event (value side only), each event's mean Brier counts once
        pe_key = "h7_per_event" if per_event else "-"
        return f"""(with x as (select method_key, venue, ev, b from {src} union all select method_key, 'all', ev, b from {src}),
                     pe as (select method_key, venue, ev, avg(b) b from x where method_key = '{pe_key}' group by all)
                 select method_key, venue, count(*) n, avg(b) brier from (
                     select method_key, venue, b from x where method_key <> '{pe_key}'
                     union all select method_key, venue, b from pe) group by all)"""
    write(con, f"""select v.method_key, ml.method_label, ml.method_order, v.venue, v.n, v.brier,
                          b.brier baseline_brier, false is_sample
                   from {agg('vals', True)} v join ml using (method_key)
                   left join (select method_key, venue, brier from {agg('base', False)}) b
                     using (method_key, venue)
                   order by ml.method_order, v.venue""",
          "pm_app_scoring", ["method_key", "venue"])
    print(con.execute("select venue, count(*) from common group by 1").fetchall())


def mid_margin(con) -> None:
    at = "TIMESTAMP '2026-11-03 14:00:00'"  # 9 a.m. ET on election day
    con.execute(f"create temp table mr as select * from {t('pm_midterms_2026')}")
    # Kalshi: the race market's 24-hour VWAP before 9 a.m. ET from the hourly tape (no quotes at that hour); the
    # Yes side's party from the ticker suffix
    con.execute(f"""create temp table kp as
        select r.race_id, h.market_id, sum(h.premium) / nullif(sum(h.contracts), 0) p
        from mr r join read_parquet('{KWORK}/tape/hourly/2026-11-0*.parquet') h on h.market_id = r.kalshi_market_ticker
        where h.hour_ts + interval 1 hour <= {at} and h.hour_ts >= {at} - interval 24 hour group by all""")
    con.execute(f"""create temp table kprem as
        select r.race_id, sum(m.volume_premium) prem from mr r join {t('pm_markets_kalshi')} m on m.event_id = r.kalshi_event_ticker group by 1""")
    con.execute("""create temp table kf as
        select r.race_id, 'kalshi' venue, kp.p,
               -- the Yes side's party: the ticker's party suffix, else the named candidate (an independent backed
               -- as the non-Republican candidate counts as the D side, as pm_midterms_2026 does)
               case when regexp_matches(r.kalshi_market_ticker, '-(D|DEM)$') or r.kalshi_yes_side ilike 'democ%'
                         or (r.kalshi_yes_side is not null and position(r.kalshi_yes_side in coalesce(r.dem_candidate, '')) > 0) then 'D'
                    when regexp_matches(r.kalshi_market_ticker, '-(R|REP|GOP)$') or r.kalshi_yes_side ilike 'republ%'
                         or (r.kalshi_yes_side is not null and position(r.kalshi_yes_side in coalesce(r.rep_candidate, '')) > 0) then 'R' end yes_party,
               kprem.prem
        from mr r join kp using (race_id) left join kprem using (race_id)""")
    con.execute("""create temp table kfav as
        select race_id, venue, case when p > 0.5 then yes_party when p < 0.5 then (case yes_party when 'D' then 'R' else 'D' end) end fav,
               greatest(p, 1 - p) fav_price, 'vwap_24h' price_basis, prem from kf where yes_party is not null""")
    # Polymarket: each outcome's hourly midpoint at or before 9 a.m. ET (within 2 hours), else the daily snapshot
    # within 26 hours; the favourite is the outcome priced highest
    con.execute(f"""create temp table pmk as
        select r.race_id, m.market_id, coalesce(m.volume_premium, m.premium_onchain_to_cutoff) prem,
               case when regexp_matches(m.question || ' ' || coalesce(m.outcome_label, ''), 'Democrat|\\(D\\)') then 'D'
                    when regexp_matches(m.question || ' ' || coalesce(m.outcome_label, ''), 'Republican|\\(R\\)') then 'R' end party
        from mr r join {t('pm_markets_polymarket')} m on m.event_id = r.polymarket_event_id""")
    con.execute(f"""create temp table pmh as select h.market_id, h.hour_ts, h.midpoint from {t('pm_price_hourly_polymarket')} h
        semi join pmk using (market_id) where h.midpoint is not null and h.hour_ts between {at} - interval 2 hour and {at}""")
    con.execute(f"""create temp table pmd as select d.market_id, d.midpoint from {t('pm_price_daily_polymarket')} d
        semi join pmk using (market_id) where d.midpoint is not null and (d.day + interval 1 day) <= {at}
          and (d.day + interval 1 day) > {at} - interval 26 hour""")
    con.execute("""create temp table pp as
        select pmk.*, coalesce(h.midpoint, d.midpoint) p, case when h.midpoint is not null then 'midpoint' else 'midpoint_daily_snapshot' end basis
        from pmk left join (select market_id, arg_max(midpoint, hour_ts) midpoint from pmh group by 1) h using (market_id)
        left join pmd d using (market_id)""")
    con.execute("""create temp table pfav as
        select race_id, 'polymarket' venue, arg_max(party, p) fav, max(p) fav_price, arg_max(basis, p) price_basis, sum(prem) prem,
               count(*) filter (where p = (select max(p) from pp q where q.race_id = pp.race_id)) n_top
        from pp where p is not null group by 1""")
    # a race whose count (pm_midterms_2026) names a different winner from a venue's settlement is left out and listed
    # in the table doc: one of the two is wrong and this table cannot tell which
    con.execute(f"""create temp table disagree as
        select r.race_id from mr r join pmk on pmk.race_id = r.race_id
        join {t('pm_markets_polymarket')} m on m.market_id = pmk.market_id
        where m.settled_value = 1 and pmk.party is not null and r.winner_side in ('D', 'R') and pmk.party <> r.winner_side
        union
        select r.race_id from mr r join kf using (race_id) join {t('pm_markets_kalshi')} m on m.market_id = r.kalshi_market_ticker
        where m.settled_value in (0, 1) and r.winner_side in ('D', 'R') and kf.yes_party is not null
          and (case when m.settled_value = 1 then kf.yes_party else (case kf.yes_party when 'D' then 'R' else 'D' end) end) <> r.winner_side""")
    print("races where the count and a venue disagree:", con.execute("select list(race_id) from disagree").fetchone()[0])
    con.execute("""create temp table races as
        select r.race_id, r.office, f.venue, f.fav, f.fav_price, f.price_basis, f.prem, r.winner_side, r.margin_pts,
               case r.margin_band when '0 to 5' then '0_5' when '5 to 15' then '5_15' when 'over 15' then 'over_15' end band,
               r.margin_status, f.fav = r.winner_side fav_won
        from mr r join (select race_id, venue, fav, fav_price, price_basis, prem from kfav
                        union all select race_id, venue, fav, fav_price, price_basis, prem from pfav where n_top = 1) f using (race_id)
        where f.fav is not null and r.winner_side in ('D', 'R') and r.race_id not in (select race_id from disagree)""")
    con.execute("""create temp table races_all as
        select * replace ('all' as venue) from races
        qualify row_number() over (partition by race_id order by coalesce(prem, -1) desc, venue) = 1""")
    con.execute(f"copy (select * from races union all select * from races_all order by venue, race_id) to '{WORK / 'midterm_races.parquet'}' (format parquet)")
    write(con, """with x as (select * from races union all select * from races_all),
                  b as (select venue, band, race_id, fav_won, margin_status from x where band is not null
                        union all select venue, 'all', race_id, fav_won, margin_status from x)
                  select venue, band,
                         case band when '0_5' then 'Won by 0 to 5 points' when '5_15' then 'Won by 5 to 15 points'
                              when 'over_15' then 'Won by over 15 points' else 'All races' end band_label,
                         case band when '0_5' then 1 when '5_15' then 2 when 'over_15' then 3 else 4 end::bigint band_order,
                         count(*) races, count(*) filter (where fav_won) fav_wins,
                         count(*) filter (where fav_won) / count(*) win_rate,
                         -- no race here has a certified count yet (pm_midterms_2026 margin_status)
                         'latest' margin_source, false is_sample
                  from b group by venue, band order by venue, band_order""",
          "pm_app_mid_margin", ["venue", "band"])
    print(con.execute("select venue, count(*), count(*) filter (where fav_won), count(*) filter (where band is null) from races group by 1").fetchall())


if __name__ == "__main__":
    main()
