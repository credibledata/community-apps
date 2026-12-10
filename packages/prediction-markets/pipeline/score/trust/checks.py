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
}
# columns this builder adds beyond the stub (allowed by DESIGN.md: builders may add columns)
EXTRA = {"pm_app_board": {"anchor_ts", "days_to_anchor", "outcome_key", "has_record", "rec_verdict", "is_new"},
         "pm_app_scoring": {"baseline_brier"},
         "pm_app_q_markets": {"anchor_ts", "days_to_anchor", "outcome_key", "same_terms", "terms_note", "rec_verdict"}, "pm_app_q_path": {"outcome_key"},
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

    print("== the board's records equal pm_app_calibration (venue all)")
    r = con.execute(f"""select count(*), count(*) filter (where c.n = b.rec_n and abs(c.yes_rate - b.rec_yes_rate) < 1e-12
                              and abs(c.lo - b.rec_lo) < 1e-12 and abs(c.base_rate - b.rec_base_rate) < 1e-12),
                              count(*) filter (where least(floor(b.price_now * 10) / 10, 0.9) <> b.rec_bin_lo)
        from '{TABLES / 'pm_app_board.parquet'}' b left join '{TABLES / 'pm_app_calibration.parquet'}' c
          on c.venue = 'all' and c.category = b.category and c.horizon = b.rec_horizon and c.bin_lo = b.rec_bin_lo
        where b.rec_horizon is not null""").fetchone()
    print(f"  {r[1]} of {r[0]} records match; {r[2]} with the price outside its bin")
    if r[0] != r[1] or r[2]:
        bad.append("board records differ from the calibration table")
    # three board records recomputed from the scored rows themselves
    for qid, venue in con.execute(f"""select question_id, venue from '{TABLES / 'pm_app_board.parquet'}'
            where rec_n is not null and outcome_rank = 1 and is_lead order by premium_7d desc nulls last limit 3""").fetchall():
        b = con.execute(f"""select market_id, category, rec_horizon, rec_bin_lo, rec_n, rec_yes_rate, rec_lo, rec_hi, price_now
            from '{TABLES / 'pm_app_board.parquet'}' where question_id = ? and venue = ? and outcome_rank = 1""", [qid, venue]).fetchone()
        n, k, yr = con.execute(f"""select count(*), sum(settled_value), avg(settled_value) from '{TABLES / 'pm_horizon_scored.parquet'}'
            where is_scored and not is_thin and category = ? and horizon = ? and least(floor(price * 10) / 10, 0.9) = ?""",
                               [b[1], b[2], b[3]]).fetchone()
        lo, hi = wilson(k, n)
        ok = n == b[4] and abs(yr - b[5]) < 1e-12 and abs(lo - b[6]) < 1e-9
        print(f"  {'ok' if ok else 'FAIL'} {qid} {venue} {b[0]}: priced {b[8]:.3f}, {b[1]} {b[2]} bin {b[3]:.1f}: "
              f"board {b[4]} markets {b[5]:.3f} ({b[6]:.3f} to {b[7]:.3f}); rows {n} markets {yr:.3f} ({lo:.3f} to {hi:.3f})")
        if not ok:
            bad.append(f"record {qid} {venue} does not recompute")

    print("== the question page's records equal pm_app_calibration (venue all, the question's category)")
    r = con.execute(f"""select count(*), count(*) filter (where c.n = m.rec_n and abs(c.yes_rate - m.rec_yes_rate) < 1e-12
                              and abs(c.lo - m.rec_lo) < 1e-12 and abs(c.hi - m.rec_hi) < 1e-12
                              and abs(c.base_rate - m.rec_base_rate) < 1e-12),
                              count(*) filter (where least(floor(m.price_now * 10) / 10, 0.9) <> m.rec_bin_lo)
        from '{TABLES / 'pm_app_q_markets.parquet'}' m join '{TABLES / 'pm_app_questions.parquet'}' q using (question_id)
        left join '{TABLES / 'pm_app_calibration.parquet'}' c
          on c.venue = 'all' and c.category = q.category and c.horizon = m.rec_horizon and c.bin_lo = m.rec_bin_lo
        where m.rec_horizon is not null""").fetchone()
    print(f"  {r[1]} of {r[0]} records match; {r[2]} with the price outside its bin")
    if r[0] != r[1] or r[2]:
        bad.append("question-page records differ from the calibration table")

    print("== the question page's distance and record equal the board's for the same market")
    r = con.execute(f"""select count(*),
               count(*) filter (where m.anchor_ts is not distinct from b.anchor_ts
                                  and abs(m.days_to_anchor - b.days_to_anchor) < 1e-9),
               count(*) filter (where m.rec_horizon is not distinct from b.rec_horizon and m.rec_n is not distinct from b.rec_n
                                  and m.rec_yes_rate is not distinct from b.rec_yes_rate)
        from '{TABLES / 'pm_app_board.parquet'}' b join '{TABLES / 'pm_app_q_markets.parquet'}' m
          using (question_id, venue, market_id)""").fetchone()
    print(f"  {r[0]} board markets: distance equal on {r[1]}, record equal on {r[2]}")
    if not r[0] or r[0] != r[1] or r[0] != r[2]:
        bad.append("question-page distance or record differs from the board's")

    print("== rec_verdict agrees with the price against the record's 95% range (board and question page)")
    for name in ("pm_app_board", "pm_app_q_markets"):
        r = con.execute(f"""select count(*), count(*) filter (where rec_verdict is not distinct from
                   case when rec_n is null then null when price_now < rec_lo then 'came_true_more'
                        when price_now > rec_hi then 'came_true_less' else 'about_right' end)
            from '{TABLES / (name + '.parquet')}'""").fetchone()
        print(f"  {'ok' if r[0] == r[1] else 'FAIL'} {name}: {r[1]} of {r[0]} rows agree")
        if r[0] != r[1]:
            bad.append(f"{name}: rec_verdict disagrees with its own price and range")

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

    print("== horizon checks")
    for m in ("PRES-2024-DJT",):
        for row in con.execute(f"""select horizon, ts, anchor_ts, anchor_basis, round(price_raw, 3), round(price, 3), is_thin, drop_reason
                from '{TABLES / 'pm_horizon_scored.parquet'}' where venue = 'kalshi' and market_id = ? order by ts""", [m]).fetchall():
            print("  ", m, row)
    print("\n" + ("FAILURES:\n  " + "\n  ".join(bad) if bad else "all contract checks passed"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
