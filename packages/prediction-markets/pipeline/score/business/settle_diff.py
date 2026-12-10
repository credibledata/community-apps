"""pm_app_settle_diff: matched pairs (pm_matches, any quality) that both venues settled, where the two payouts on
the same proposition differ, or either venue paid something other than 0 or 1. Kalshi's payout is shown on the
Polymarket question's side (1 minus Kalshi's settlement where Kalshi's No is the matched side)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect, t, write

NOTES = {
    "KXPERFORMSUPERBOWLB-26-CAR~555793": "Kalshi settled at its last price before it paused the market; Polymarket paid Yes in full. A trader filed a CFTC complaint. The rules differ: Kalshi pays on performing or being announced at the Super Bowl, Polymarket on performing live at halftime.",
    "KXPERFORMSUPERBOWLB-26-KAR~1335825": "Kalshi paid No and Polymarket paid Yes. The rules differ: Kalshi pays on performing or being announced at the Super Bowl, Polymarket on performing live at halftime. Why Kalshi paid No is not in the data here.",
}

if __name__ == "__main__":
    c = connect()
    c.execute("create temp table notes (match_id varchar, note varchar)")
    c.executemany("insert into notes values (?, ?)", list(NOTES.items()))
    sql = f"""
    select m.match_id, m.polymarket_question as title,
           'kalshi' as venue_a, m.kalshi_settled_on_poly_side as settled_a,
           'polymarket' as venue_b, m.polymarket_settled_value as settled_b,
           case when m.kalshi_premium is not null and m.polymarket_premium is not null
                then m.kalshi_premium + m.polymarket_premium end as premium_total,
           coalesce(n.note,
             case when m.kalshi_settled_on_poly_side not in (0, 1) or m.polymarket_settled_value not in (0, 1)
                  then 'One venue paid a fraction rather than 0 or 1. ' else '' end ||
             case when abs(m.kalshi_settled_on_poly_side - m.polymarket_settled_value) > 0.001
                  then 'The venues paid differently on the same question. ' else '' end ||
             coalesce(m.match_note, '')) as note,
           m.quality, m.family, m.kalshi_premium, m.polymarket_premium, m.polymarket_was_disputed,
           false as is_sample
    from {t('pm_matches')} m left join notes n using (match_id)
    where m.kalshi_settled_value is not null and m.polymarket_settled_value is not null
      and (abs(m.kalshi_settled_on_poly_side - m.polymarket_settled_value) > 0.001
           or m.kalshi_settled_value not in (0, 1) or m.polymarket_settled_value not in (0, 1))
    """
    write(c, sql, "pm_app_settle_diff", ["match_id"], 100)
    c.sql("select match_id, settled_a, settled_b, round(premium_total), left(note, 120) from _w").show(max_width=250)
    c.sql(f"""select count(*) settled_pairs, count(*) filter (where quality = 'same') same_pairs
              from {t('pm_matches')} where kalshi_settled_value is not null and polymarket_settled_value is not null""").show()
