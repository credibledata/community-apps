"""Checks for every table this builder writes: key uniqueness, types, row ceilings (re-read from disk), and the
headline numbers against the tables they come from. Prints a report; exits non-zero on a failed check."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ALLOWED, TABLES, WORK, connect, t

PAGE = {  # table: (key, ceiling)
    "pm_app_volume_month": (["venue", "month", "category"], 3000),
    "pm_app_money_vs_trading": (["category_group"], 6),
    "pm_app_dates": (["day", "label"], 60),
    "pm_app_parlays": (["combo_id"], 2000),
    "pm_app_multi_sums": (["venue", "sum_lo"], 200),
    "pm_app_two_prices": (["gap_lo"], 50),
    "pm_app_settle_diff": (["match_id"], 100),
    "pm_app_after_answer": (["rank"], 25),
    "pm_app_wash_week": (["week"], 200),
    "pm_app_whale_2024": (["day"], 40),
    "pm_app_depth": (["market_key", "week"], 1500),
    "pm_app_led_news": (["event_id"], 300),
    "pm_matches": (["match_id"], 10**9),
}
STUB = TABLES.parent / "work" / "app" / "stub"
fails = []


def check(name, ok, msg):
    print(("ok   " if ok else "FAIL ") + name + ": " + msg)
    if not ok:
        fails.append(name)


c = connect()
for name, (key, ceil) in PAGE.items():
    f = TABLES / f"{name}.parquet"
    cols = c.execute(f"describe select * from '{f}'").fetchall()
    n = c.execute(f"select count(*) from '{f}'").fetchone()[0]
    k = ", ".join(f'"{x}"' for x in key)
    dup = c.execute(f"select count(*) from (select {k} from '{f}' group by all having count(*) > 1)").fetchone()[0]
    bad = [x[0] for x in cols if x[1] not in ALLOWED]
    msg = f"{n} rows (ceiling {ceil}), {dup} duplicate keys, types {'ok' if not bad else bad}"
    ok = dup == 0 and not bad and n <= ceil
    if name.startswith("pm_app_"):
        s = c.execute(f"select count(*) filter (where is_sample is distinct from false) from '{f}'").fetchone()[0]
        stub = STUB / f"{name}.parquet"
        if stub.exists():
            sc = {x[0]: x[1] for x in c.execute(f"describe select * from '{stub}'").fetchall()}
            mine = {x[0]: x[1] for x in cols}
            missing = [x for x in sc if x not in mine]
            differ = [f"{x} {sc[x]}->{mine[x]}" for x in sc if x in mine and sc[x] != mine[x]]
            msg += f"; contract columns missing {missing or 'none'}; type differences from stub {differ or 'none'}"
            ok = ok and not missing
        ok = ok and s == 0
    check(name, ok, msg)

# volume totals against the venue category-day tables
k = c.execute(f"select sum(notional), sum(premium), sum(trades) from {t('pm_category_day_harmonised_kalshi')}").fetchone()
kk = c.execute(f"select sum(premium) from {t('pm_category_day_kalshi')}").fetchone()[0]
v = c.execute(f"select sum(notional), sum(premium), sum(trades) from '{TABLES}/pm_app_volume_month.parquet' where venue = 'kalshi'").fetchone()
check("kalshi volume", all(abs(a - b) < 1 for a, b in zip(k, v)),
      f"month table {v[1]:,.0f} premium vs harmonised category-day {k[1]:,.0f}; Kalshi's own category-day {kk:,.0f}")
p = c.execute(f"select sum(notional), sum(premium), sum(premium_wash) from {t('pm_category_day_polymarket')} where day < '2026-10-01'").fetchone()
pall = c.execute(f"select sum(premium) from {t('pm_category_day_polymarket')}").fetchone()[0]
v = c.execute(f"select sum(notional), sum(premium), sum(premium - premium_ex_wash) from '{TABLES}/pm_app_volume_month.parquet' where venue = 'polymarket'").fetchone()
check("polymarket volume", all(abs(a - b) < 1 for a, b in zip(p, v)),
      f"month table {v[1]:,.0f} premium, {v[2]:,.0f} wash vs category-day to 30 Sep 2026 {p[1]:,.0f}, {p[2]:,.0f} "
      f"(all days to 4 Oct: {pall:,.0f})")
w = c.execute(f"select sum(premium), sum(premium_wash) from '{TABLES}/pm_app_wash_week.parquet'").fetchone()
cw = c.execute(f"""select sum(premium), sum(premium_wash) from {t('pm_category_day_polymarket')}
                   where day >= '2023-01-02' and day <= '2026-10-04'""").fetchone()
check("wash weeks", abs(w[0] - cw[0]) < 1 and abs(w[1] - cw[1]) < 1, f"weeks {w[0]:,.0f}/{w[1]:,.0f} vs category-day {cw[0]:,.0f}/{cw[1]:,.0f}")

# after-answer top case against its fills
top = c.execute(f"select market_id, answer_ts, premium_total, premium_after from '{TABLES}/pm_app_after_answer.parquet' where rank = 1").fetchone()
f = c.execute(f"""select sum(premium), sum(premium) filter (where hour_ts >= ?) from {t('pm_price_hourly_polymarket')}
                  where market_id = ? and hour_ts < '2026-10-05'""", [top[1], top[0]]).fetchone()
check("after-answer top case", abs(f[0] - top[2]) / top[2] < 0.01 and abs(f[1] - top[3]) / top[3] < 0.01,
      f"market {top[0]}: table {top[3]:,.0f} of {top[2]:,.0f}; hourly fills {f[1]:,.0f} of {f[0]:,.0f}")

# whale total against pm_whale_2024
wt = c.execute(f"select sum(whale_net_buy) from '{TABLES}/pm_app_whale_2024.parquet' where day <= '2024-11-05'").fetchone()[0]
src = c.execute(f"select sum(trump_side_net_usd) from {t('pm_whale_2024')} where rank_net <= 4 and day between '2024-10-01' and '2024-11-05'").fetchone()[0]
check("whale total", abs(wt - src) < 1, f"table {wt:,.0f} vs pm_whale_2024 rank_net <= 4 {src:,.0f}")

# money vs trading shares sum to one
s = c.execute(f"select sum(share_premium), sum(share_notional), sum(share_open_interest) from '{TABLES}/pm_app_money_vs_trading.parquet'").fetchone()
check("money vs trading shares", all(abs(x - 1) < 1e-9 for x in s), f"sums {s}")

# hand check
h = c.execute(f"select count(*), count(*) filter (where quality = 'same') from '{TABLES}/pm_matches.parquet' where hand_checked").fetchone()
check("hand check", h[0] >= 30, f"{h[0]} pairs in pm_matches carry a hand-check verdict ({h[1]} same), from pipeline/score/business/handcheck.txt")
print("disk", sum(p.stat().st_size for p in WORK.rglob("*") if p.is_file()) / 1e6, "MB in work/score-business")
sys.exit(1 if fails else 0)
