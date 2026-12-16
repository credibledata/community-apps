"""Tests for the weekly pick's rule of what a kept question already covers. Run from the package root:
`pipeline/.venv/bin/python -I pipeline/weekly/test_pick.py`. No network: the events are built here.
"""
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pick  # noqa: E402

CLOSE = datetime(2028, 11, 8, tzinfo=timezone.utc)
DEMS = ["Gavin Newsom", "Alexandria Ocasio-Cortez", "Pete Buttigieg", "Josh Shapiro", "Wes Moore", "Andy Beshear"]
TEAMS = ["Oklahoma City", "San Antonio", "Boston", "Denver", "New York", "Minnesota"]


def kalshi(id_, title, sub, labels):
    return dict(venue="kalshi", id=id_, title=title, sub=sub, category="", series=id_.split("-")[0], n=len(labels),
                open=True, close=CLOSE, volume=1e6, volume_24h=1e4, volume_week=1e5, labels=labels,
                labels_all=labels, tags=[])


def poly(id_, title, labels):
    return dict(venue="polymarket", id=id_, title=title, sub="", category="", series="", n=len(labels), open=True,
                close=CLOSE, volume=1e6, volume_24h=1e4, volume_week=1e5, labels=labels, labels_all=labels, tags=[])


class CoveredByKept(unittest.TestCase):
    def setUp(self):
        self.nominee = kalshi("KXPRESNOMD-28", "Democratic nominee for the 2028 presidential election", "In 2028", DEMS)
        self.run = kalshi("KX2028DRUN-28", "Who will run for the Democratic presidential nomination in 2028?",
                          "In 2028", DEMS)
        self.finals = kalshi("KXNBA-27", "2027 Pro Basketball Champion", "2026-27", TEAMS)
        self.cup = kalshi("KXNBACUP-26", "2026 Pro Basketball Cup Champion", "2026-27", TEAMS)
        self.poly_nominee = poly("30829", "Democratic Presidential Nominee 2028", DEMS)
        kp = [self.nominee, self.run, self.finals, self.cup]
        pp = [self.poly_nominee, poly("1", "Fed decision in January?", ["No change", "25 bps decrease", "Hike"])]
        self.idf = pick.Idf(kp + pp)
        self.pools = {"kalshi": (kp, pick.build_index(kp)), "polymarket": (pp, pick.build_index(pp))}
        self.kept = [("dem-nominee-2028", self.nominee), ("nba-2027", self.finals)]

    def covered(self):
        return pick.covered_by_kept(self.kept, self.pools, self.idf)

    def test_a_second_event_on_the_same_venue_is_not_covered(self):
        got = self.covered()
        self.assertNotIn(("kalshi", "KX2028DRUN-28"), got, "running for the nomination is not winning it")
        self.assertNotIn(("kalshi", "KXNBACUP-26"), got, "the NBA Cup is not the NBA Finals")

    def test_the_match_the_rule_would_write_is_covered(self):
        self.assertEqual(self.covered().get(("polymarket", "30829"), (None,))[0], "dem-nominee-2028")


if __name__ == "__main__":
    unittest.main()
