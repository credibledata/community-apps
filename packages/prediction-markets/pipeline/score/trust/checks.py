"""Checks for the score-trust tables: the page-table contract (columns, order and types against the app builder's
stubs, keys unique, row ceilings, is_sample false), and the numbers a reader will quote, recomputed from rows.

  checks.py   -> prints a report; exits 1 on any contract failure
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PKG, TABLES, WORK, duck, t, wilson  # noqa: E402

STUB = PKG / "data-local" / "work" / "app" / "stub"
# table: (key, row ceiling) from design/tables-app.md
CONTRACT = {
    "pm_meta": (["venue"], 10), "pm_app_board": (["question_id", "venue", "outcome_label"], 400),
    "pm_app_spark": (["venue", "market_id", "day"], 30000), "pm_app_movers": (["rank"], 20),
    "pm_app_questions": (["question_id"], 200), "pm_app_q_markets": (["question_id", "venue", "outcome_label"], 1000),
    "pm_app_q_path": (["question_id", "venue", "outcome_label", "day"], 250000),
    "pm_app_q_news": (["question_id", "day"], 80000),
    "pm_app_calibration": (["venue", "category", "horizon", "bin_lo"], 5000),
    "pm_app_skill": (["venue", "category", "horizon"], 500), "pm_app_money": (["venue", "band"], 30),
    "pm_app_status_quo": (["framing", "bin_lo"], 20), "pm_app_longshot": (["venue", "bucket_lo"], 60),
    "pm_app_scoring": (["method_key", "venue"], 60), "pm_app_mid_margin": (["venue", "band"], 20),
    "pm_app_fed_next": (["outcome", "venue", "day"], 2000), "pm_app_fed_past": (["meeting_date", "venue"], 100),
    "pm_app_macro": (["series", "reference_month", "venue", "bracket_lo"], 2000),
    "pm_app_facts": (["fact_key"], 100),
    "pm_app_release_hours": (["series", "event_id", "hours_before"], 3000),
}
# columns this builder adds beyond the stub (allowed by DESIGN.md: builders may add columns)
EXTRA = {"pm_app_board": {"anchor_ts", "days_to_anchor", "outcome_key", "is_new"},
         "pm_app_scoring": {"baseline_brier"},
         "pm_app_q_markets": {"anchor_ts", "days_to_anchor", "outcome_key", "same_terms", "terms_note"}, "pm_app_q_path": {"outcome_key"},
         "pm_app_movers": {"notional_7d", "notional_7d_source"},
         "pm_app_fed_next": {"price_norm", "is_normalised", "is_carried"},
         "pm_app_macro": {"prev_print", "has_prev_print"}}


def main() -> int:
    con = duck()
    bad = []
    print("== contract")
    for name, (key, ceiling) in CONTRACT.items():
        f = TABLES / f"{name}.parquet"
        if not f.exists():
            bad.append(f"{name}: missing")
            continue
        got = con.execute(f"describe select * from '{f}'").fetchall()
        stub = STUB / (name + ".parquet")
        # a table added after the stubs (pm_app_facts) is checked against design/tables-app.md by hand
        want = con.execute(f"describe select * from '{stub}'").fetchall() if stub.exists() else got
        g = [(r[0], r[1]) for r in got if r[0] not in EXTRA.get(name, set())]
        w = [(r[0], r[1]) for r in want]
        if g != w:
            bad.append(f"{name}: columns differ from the stub: got {[x for x in g if x not in w]} want {[x for x in w if x not in g]}"
                       + ("" if set(g) != set(w) else " (order)"))
        n, nk = con.execute(f"select count(*), count(distinct ({', '.join(chr(34) + k + chr(34) for k in key)})) from '{f}'").fetchone()
        nullk = [k for k in key if k != "outcome_label" and con.execute(f'select count(*) from \'{f}\' where "{k}" is null').fetchone()[0]]
        samp = con.execute(f"select count(*) filter (where is_sample is distinct from false) from '{f}'").fetchone()[0] \
            if "is_sample" in [r[0] for r in got] else 0
        mb = f.stat().st_size / 1e6
        status = "ok" if (n == nk and not nullk and n <= ceiling and samp == 0) else "FAIL"
        if status == "FAIL":
            bad.append(f"{name}: rows {n} keys {nk} ceiling {ceiling} null keys {nullk} sample rows {samp}")
        print(f"  {status} {name:22} {n:>7} rows (ceiling {ceiling}), {mb:.2f} MB")

    # The records themselves are measures over pm_scored in the model; tooling/parity.mjs holds them against
    # pm_app_calibration. Here: the cell each market looks its record up at.
    print("== the board's record cell: the price's own bin, at a distance a record is kept for")
    for name in ("pm_app_board", "pm_app_q_markets"):
        r = con.execute(f"""select count(*), count(*) filter (where record_bin_at <> least(floor(price_now * 10) / 10, 0.9)),
                   count(*) filter (where record_horizon_at not in ('h1', 'h7', 'h30', 'h90', 'h180', 'h365', 'h730'))
            from '{TABLES / (name + '.parquet')}' where record_horizon_at is not null""").fetchone()
        print(f"  {'ok' if not r[1] and not r[2] else 'FAIL'} {name}: {r[0]} rows with a cell; {r[1]} outside the price's bin, "
              f"{r[2]} at another distance")
        if r[1] or r[2]:
            bad.append(f"{name}: record cell does not match the price or distance")

    print("== the question page's distance and record cell equal the board's for the same market")
    r = con.execute(f"""select count(*),
               count(*) filter (where m.anchor_ts is not distinct from b.anchor_ts
                                  and abs(m.days_to_anchor - b.days_to_anchor) < 1e-9),
               count(*) filter (where m.record_horizon_at is not distinct from b.record_horizon_at
                                  and m.record_bin_at is not distinct from b.record_bin_at)
        from '{TABLES / 'pm_app_board.parquet'}' b join '{TABLES / 'pm_app_q_markets.parquet'}' m
          using (question_id, venue, market_id)""").fetchone()
    print(f"  {r[0]} board markets: distance equal on {r[1]}, record cell equal on {r[2]}")
    if not r[0] or r[0] != r[1] or r[0] != r[2]:
        bad.append("question-page distance or record cell differs from the board's")

    print("== midterms: favourites by final margin against the per-race rows")
    chk = con.execute(f"""
        with r as (select * from '{WORK / 'midterm_races.parquet'}'),
        x as (select venue, band, count(*) n, count(*) filter (where fav_won) w from r where band is not null group by all
              union all select venue, 'all', count(*), count(*) filter (where fav_won) from r group by all)
        select m.venue, m.band, m.races, m.fav_wins, x.n, x.w, m.win_rate from '{TABLES / 'pm_app_mid_margin.parquet'}' m
        left join x using (venue, band) order by 1, m.band_order""").fetchall()
    for v, bd, races, wins, n, w, rate in chk:
        ok = races == n and wins == w
        print(f"  {'ok' if ok else 'FAIL'} {v:10} {bd:8} {wins}/{races} = {rate:.3f} (rows {w}/{n})")
        if not ok:
            bad.append(f"mid margin {v} {bd}")
    for row in con.execute(f"""select race_id, venue, fav, round(fav_price, 3), winner_side, round(margin_pts, 2), band
            from '{WORK / 'midterm_races.parquet'}' where venue = 'all' and not fav_won order by abs(margin_pts)""").fetchall():
        print("    favourite lost:", row)

    print("== Fed: two meetings against pm_fomc and the horizon rows")
    for d in ("2024-09-18", "2026-09-16"):
        f = con.execute(f"select decision, change_bp, statement_ts from {t('pm_fomc')} where meeting_date = DATE '{d}'").fetchone()
        for row in con.execute(f"""select venue, decision_label, price_1d, price_7d, price_30d, n_outcomes
                from '{TABLES / 'pm_app_fed_past.parquet'}' where meeting_date = DATE '{d}' order by venue""").fetchall():
            print(f"  {d}: pm_fomc {f[0]} {f[1]} bp at {f[2]}; {row[0]} says {row[1]}: 1d {row[2]:.3f} 7d {row[3]:.3f} 30d {row[4]}")

    print("== the week before a release: every event's rows against its own markets, recomputed")
    from release_hours import HOURS
    f = TABLES / "pm_app_release_hours.parquet"
    r = con.execute(f"""select count(*) filter (where price_on_outcome not between 0 and 1),
               count(*) filter (where hours_before not in ({", ".join(map(str, HOURS))})),
               count(distinct event_id) - count(distinct event_id) filter (where hours_before = {max(HOURS)}),
               count(*) filter (where n_markets < 1),
               (select count(*) from (select event_id from '{f}' group by 1 having count(distinct series) > 1))
        from '{f}'""").fetchone()
    ok = not any(r)
    print(f"  {'ok' if ok else 'FAIL'} pm_app_release_hours: {r[0]} prices outside 0 to 1, {r[1]} rows at an hour not kept, "
          f"{r[2]} events without a week-out row, {r[3]} rows with no market, {r[4]} events in two series")
    if not ok:
        bad.append("pm_app_release_hours: rows break the table's rules")
    # one event read from the hourly prices directly: the last hour before the newest Fed statement
    ev, rel, want = con.execute(f"""select event_id, release_ts, price_on_outcome from '{f}'
        where series = 'fed' and hours_before = 0 order by release_ts desc limit 1""").fetchone()
    got = con.execute(f"""with d as (select market_id from {t('pm_price_hourly_kalshi')} h join {t('pm_markets_kalshi')} m using (market_id)
               where m.event_id = ? and m.settled_value in (0, 1)
                 and h.hour_ts + interval 1 hour <= ?::timestamptz - interval {max(HOURS)} hour
                 and h.hour_ts >= ?::timestamptz - interval {max(HOURS)} hour - interval 7 day
               group by 1 having arg_max(h.price, h.hour_ts) between 0.05 and 0.95)
        select avg(case when m.settled_value = 1 then p else 1 - p end) from (
          select h.market_id, arg_max(h.price, h.hour_ts) p from {t('pm_price_hourly_kalshi')} h semi join d using (market_id)
          where h.price is not null and h.hour_ts + interval 1 hour <= ?::timestamptz and h.hour_ts >= ?::timestamptz - interval 7 day group by 1) x
        join {t('pm_markets_kalshi')} m using (market_id)""", [ev, rel, rel, rel, rel]).fetchone()[0]
    ok = got is not None and abs(got - want) < 1e-9
    print(f"  {'ok' if ok else 'FAIL'} {ev}: the last hour before the statement, {want:.4f} in the table, {got} from the hourly prices")
    if not ok:
        bad.append(f"pm_app_release_hours: {ev} differs from the hourly prices")

    print("== horizon checks")
    for m in ("PRES-2024-DJT",):
        for row in con.execute(f"""select horizon, ts, anchor_ts, anchor_basis, round(price_raw, 3), round(price, 3), is_thin, drop_reason
                from '{TABLES / 'pm_horizon_scored.parquet'}' where venue = 'kalshi' and market_id = ? order by ts""", [m]).fetchall():
            print("  ", m, row)
    print("\n" + ("FAILURES:\n  " + "\n  ".join(bad) if bad else "all contract checks passed"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
