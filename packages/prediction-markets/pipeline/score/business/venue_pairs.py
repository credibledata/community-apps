"""pm_app_venue_pairs: the same contract on Kalshi and Polymarket, both scored at the same distance before the answer.

One row per matched pair (pm_matches, same_contract only) and horizon (30, 7 and 1 day before the answer), where
both venues have a scored price above the money floor (pm_scored, not is_thin) and both settled the same way at 0 or
1. Pairs the two venues settled differently are on the business page's own chart (pm_app_settle_diff) and stay out
of this one, since "closer to the answer" has no meaning when the answers differ.

Prices are the venues' own (price_raw), on Polymarket's side of the question: where Kalshi's matched side is No, its
price is 1 minus its Yes price. The answer is the Polymarket payout, which equals Kalshi's on that side by the rule
above. The horizon and the anchor are each venue's own from pm_scored, and they can differ by weeks (Kalshi anchors a
team's championship market at its elimination, Polymarket at the final), so a pair counts only when its two prices
were taken within 24 hours of each other. Each price is the venue's scoring price: the midpoint of its quotes where
there is one, else the average of its trades over the day before.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect, t, write

# the two prices must be taken within a day of each other: each venue anchors its own answer time, and a venue that
# anchors a team's market at its elimination puts "30 days out" weeks away from one anchored at the final
MAX_APART_H = 24

if __name__ == "__main__":
    c = connect()
    # the matched markets' scored rows first, so the pair join stays small
    c.execute(f"""create temp table s as
      select x.venue, x.market_id, x.horizon, x.ts, x.price_raw, x.y, x.category from {t('pm_scored')} x
      where x.venue in ('kalshi', 'polymarket') and x.horizon in ('h30', 'h7', 'h1') and not x.is_thin and x.y in (0, 1)
        and x.market_id in (select kalshi_market_id from {t('pm_matches')} where same_contract
                            union select polymarket_market_id from {t('pm_matches')} where same_contract)""")
    sql = f"""
    select m.match_id, k.horizon, m.family, p.category, m.polymarket_question question, m.polymarket_outcome outcome_label,
           case when m.kalshi_side = 'no' then 1 - k.price_raw else k.price_raw end price_kalshi,
           p.price_raw price_polymarket, p.y,
           abs(case when m.kalshi_side = 'no' then 1 - k.price_raw else k.price_raw end - p.price_raw) gap,
           case when abs((case when m.kalshi_side = 'no' then 1 - k.price_raw else k.price_raw end) - p.y) < abs(p.price_raw - p.y) - 1e-9 then 'kalshi'
                when abs(p.price_raw - p.y) < abs((case when m.kalshi_side = 'no' then 1 - k.price_raw else k.price_raw end) - p.y) - 1e-9 then 'polymarket'
                else 'tie' end closer,
           false is_sample
    from {t('pm_matches')} m
    join s k on k.venue = 'kalshi' and k.market_id = m.kalshi_market_id
    join s p on p.venue = 'polymarket' and p.market_id = m.polymarket_market_id and p.horizon = k.horizon
    where m.same_contract
      and (case when m.kalshi_side = 'no' then 1 - k.y else k.y end) = p.y
      and abs(epoch(k.ts) - epoch(p.ts)) <= {MAX_APART_H} * 3600
    """
    write(c, sql, "pm_app_venue_pairs", ["match_id", "horizon"], 5000)
    c.sql("""select horizon, count(*) n, round(avg(gap), 4) gap, count(*) filter (where gap >= 0.1) big,
                    count(*) filter (where closer = 'kalshi') k, count(*) filter (where closer = 'polymarket') p
             from _w group by 1 order by 1""").show()
