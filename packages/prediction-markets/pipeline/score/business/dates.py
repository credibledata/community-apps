"""pm_app_dates: dated events for chart marks, each dated to the day by the source it links (or, for an election,
by statute). Events dated only to the month, or not confirmed, are left out:
Sixth Circuit (Sept 2026), Arizona charges (April 2026), QCEX purchase (July 2025), CFTC final rule (early Dec 2026),
California's suit (2 Dec 2026, seen only as a citation), Polymarket US politics (April or May 2026).
The links for the no-action letter and the fee start were found by search and read before use."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import connect, write

HK = "https://www.hklaw.com/en/insights/publications/2026/04/federal-appeals-court-cftc-jurisdiction-over-sports-event-contracts"
TB_US = "https://www.theblock.co/news/business/2025-12-03-polymarket-begins-opening-us-app-to-users-on-waitlist-381253"
CFTC = "https://www.cftc.gov/pressroom/pressreleases/9334-26"

# day, label (under 40 characters), kind, pages, link, what dates it
DATES = [
    ("2024-11-05", "US presidential election", "election", "business,strange", None, "statutory election day"),
    ("2025-09-03", "CFTC no-action letter to Polymarket", "regulator", "business",
     "https://www.theblock.co/news/regulation/2025-09-03-polymarket-can-go-live-in-the-us-following-cftc-ruling-ceo-says-369377",
     "the linked article, found by search and read 9 Dec 2026"),
    ("2025-12-03", "Polymarket US opens", "venue", "business,strange", TB_US, "the linked source"),
    ("2026-01-20", "Massachusetts blocks Kalshi sports", "court", "business",
     "https://www.mass.gov/news/ag-campbell-secures-court-order-that-will-block-kalshi-from-offering-unlawful-sports-wagers-in-massachusetts", "the linked source"),
    ("2026-02-04", "CFTC drops sports contract ban plan", "regulator", "business", CFTC, "the linked source"),
    ("2026-02-25", "CFTC insider trading advisory", "regulator", "strange",
     "https://www.npr.org/2026/02/25/nx-s1-5726050/kalshi-insider-trading-enforcement-actions", "the linked source"),
    ("2026-03-30", "Polymarket taker fees start", "venue", "business,strange",
     "https://igamingbusiness.com/prediction-markets/polymarket-sports-fee-hike-2026/",
     "the linked article, found by search and read 9 Dec 2026"),
    ("2026-04-06", "Third Circuit sides with Kalshi", "court", "business", HK, "the linked source"),
    ("2026-04-23", "First insider trading charge", "regulator", "strange",
     "https://www.aljazeera.com/news/2026/4/23/us-soldier-charged-with-using-polymarket-to-bet-on-nicolas-maduro-abduction", "the linked source"),
    ("2026-06-10", "CFTC proposes event contract rule", "regulator", "business", CFTC, "the linked source"),
    ("2026-08-28", "Ninth Circuit sides with Nevada", "court", "business", HK, "the linked source"),
    ("2026-09-02", "New Jersey asks the Supreme Court", "court", "business",
     "https://theblock.co/news/regulation/2026-09-02-new-jersey-asks-supreme-court-to-decide-who-regulates-sports-betting-on-prediction-markets-413398", "the linked source"),
    ("2026-11-03", "US midterm elections", "election", "business",
     "https://www.covers.com/industry/kalshi-midterm-elections-produce-2-point-5-billion-in-trades-nov-4-2026", "the linked source"),
]

if __name__ == "__main__":
    c = connect()
    for d in DATES:
        assert len(d[1]) < 40, d
    c.execute("create temp table d (day date, label varchar, kind varchar, pages varchar, link varchar, dated_by varchar)")
    c.executemany("insert into d values (?, ?, ?, ?, ?, ?)", DATES)
    write(c, "select day, label, kind, pages, link, dated_by, false as is_sample from d", "pm_app_dates", ["day", "label"], 60)
