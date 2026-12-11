"""Tests for the daily refresh's appends: after the rows append.py writes are added to the stored versions, the newest
version of every key is the day's build, and the rows outside a table's daily part stay as stored. Run from the
package root: `pipeline/.venv/bin/python -I pipeline/daily/test_append.py`. No network: the tables are built here.
"""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
import append  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "load_plan", Path(__file__).resolve().parents[2] / "skill_sets/refresh/pm-refresh/assets/box/load_plan.py")
load_plan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(load_plan)

OLD = datetime(2026, 12, 9, 10, 0)
NOW = datetime(2026, 12, 10, 10, 0)
DAY = date(2026, 12, 10)


def stored(rows: list[dict]) -> pa.Table:
    return pa.Table.from_pylist([{**r, "built_at": r.get("built_at", OLD), "removed": r.get("removed", False)}
                                 for r in rows])


def newest_live(stored_t: pa.Table, added: pa.Table, key: list[str]) -> dict:
    """key tuple -> row, the newest version of each key that is not removed, as the pages read it."""
    rows = stored_t.to_pylist() + added.to_pylist()
    best = {}
    for r in rows:
        k = tuple(r[c] for c in key)
        if k not in best or r["built_at"] > best[k]["built_at"]:
            best[k] = r
    return {k: {c: v for c, v in r.items() if c not in ("built_at", "removed")} for k, r in best.items()
            if not r["removed"]}


class VersionedRows(unittest.TestCase):
    def run_table(self, name, key, built_rows, stored_rows):
        built = pa.Table.from_pylist(built_rows)
        st = stored(stored_rows)
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "stored.parquet"
            pq.write_table(st, f)
            con = duckdb.connect()
            con.execute("set TimeZone='UTC'")
            out, counts = append.versioned_rows(con, name, key, built, f, DAY, NOW)
        return newest_live(st, out, key), counts, out

    def test_snapshot_table_matches_the_build(self):
        key = ["question_id", "venue", "market_id"]
        built = [dict(question_id="q1", venue="kalshi", market_id="A", price_now=0.40, is_new=False),
                 dict(question_id="q1", venue="kalshi", market_id="B", price_now=0.20, is_new=True),
                 dict(question_id="q2", venue="polymarket", market_id="C", price_now=0.70, is_new=False)]
        st = [dict(question_id="q1", venue="kalshi", market_id="A", price_now=0.40, is_new=False),
              dict(question_id="q2", venue="polymarket", market_id="C", price_now=0.65, is_new=False),
              dict(question_id="q3", venue="kalshi", market_id="D", price_now=0.10, is_new=False)]
        after, counts, out = self.run_table("pm_app_board", key, built, st)
        self.assertEqual(after, {tuple(r[c] for c in key): r for r in built})
        self.assertEqual(counts, {"new": 1, "changed": 1, "removed": 1, "unchanged": 1,
                                  "removed_by_venue": {"kalshi": [1, 2], "polymarket": [0, 1]}})
        self.assertEqual(out.num_rows, 3, "an unchanged row is not written again")

    def test_a_rerun_adds_nothing(self):
        key = ["rank"]
        rows = [dict(rank=1, price=0.5, note=None), dict(rank=2, price=0.25 + 1e-12, note="x")]
        _, counts, out = self.run_table("pm_app_movers", key, rows,
                                        [dict(rank=1, price=0.5, note=None), dict(rank=2, price=0.25, note="x")])
        self.assertEqual(out.num_rows, 0)
        self.assertEqual(counts["unchanged"], 2)

    def test_history_days_are_never_removed(self):
        key = ["question_id", "venue", "outcome_key", "day"]
        st = [dict(question_id="q1", venue="polymarket", outcome_key="o1", day=date(2026, 1, d), price=0.5)
              for d in (1, 2, 3)]
        built = [dict(question_id="q1", venue="polymarket", outcome_key="o1", day=date(2026, 1, 3), price=0.55),
                 dict(question_id="q1", venue="polymarket", outcome_key="o1", day=date(2026, 1, 4), price=0.6)]
        after, counts, _ = self.run_table("pm_app_q_path", key, built, st)
        self.assertEqual(counts["removed"], 0)
        self.assertEqual(len(after), 4, "the two days the build no longer covers stay as stored")
        self.assertEqual(after[("q1", "polymarket", "o1", date(2026, 1, 3))]["price"], 0.55)

    def test_a_closed_listing_keeps_its_question_page_rows(self):
        key = ["question_id", "venue", "market_id"]
        st = [dict(question_id="q1", venue="kalshi", market_id="A", price_now=0.3),
              dict(question_id="q1", venue="kalshi", market_id="B", price_now=0.3),
              dict(question_id="q1", venue="polymarket", market_id="P", price_now=0.4)]
        built = [dict(question_id="q1", venue="kalshi", market_id="A", price_now=0.35)]
        after, counts, _ = self.run_table("pm_app_q_markets", key, built, st)
        self.assertEqual(counts["removed"], 1, "B left a listing the build still covers")
        self.assertNotIn(("q1", "kalshi", "B"), after)
        self.assertEqual(after[("q1", "polymarket", "P")]["price_now"], 0.4, "the closed Polymarket listing stays")

    def test_volume_month_removes_only_kalshi_last_month(self):
        key = ["venue", "month", "category"]
        st = [dict(venue="kalshi", month=date(2026, 12, 1), category="sports", v=1.0),
              dict(venue="kalshi", month=date(2026, 12, 1), category="gone", v=1.0),
              dict(venue="kalshi", month=date(2026, 11, 1), category="sports", v=9.0),
              dict(venue="polymarket", month=date(2026, 12, 1), category="sports", v=5.0)]
        built = [dict(venue="kalshi", month=date(2026, 12, 1), category="sports", v=2.0)]
        after, counts, _ = self.run_table("pm_app_volume_month", key, built, st)
        self.assertEqual(counts["removed"], 1)
        self.assertEqual(len(after), 3)

    def test_a_removed_key_is_not_removed_again(self):
        key = ["rank"]
        st = [dict(rank=1, price=0.5), dict(rank=2, price=None, removed=True)]
        after, counts, out = self.run_table("pm_app_movers", key, [dict(rank=1, price=0.5)], st)
        self.assertEqual(out.num_rows, 0, "a key whose newest version is removed is not written again")
        self.assertEqual(counts["removed"], 0)
        after, counts, out = self.run_table("pm_app_movers", key, [dict(rank=1, price=0.5), dict(rank=2, price=0.7)], st)
        self.assertEqual(counts["new"], 1, "a removed key that comes back is new")
        self.assertEqual(after[(2,)]["price"], 0.7)

    def test_rows_follow_the_stored_column_order(self):
        built = [dict(rank=1, price=0.6, note="x")]
        st = pa.Table.from_pylist([dict(note="x", rank=1, built_at=OLD, price=0.5, removed=False)])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "s.parquet"
            pq.write_table(st, f)
            con = duckdb.connect()
            out, _ = append.versioned_rows(con, "pm_app_movers", ["rank"], pa.Table.from_pylist(built), f, DAY, NOW)
        self.assertEqual(out.column_names, ["note", "rank", "built_at", "price", "removed"])

    def test_a_built_column_or_lost_column_stops(self):
        key = ["rank"]
        with self.assertRaises(SystemExit):
            self.run_table("pm_app_movers", key, [dict(rank=1, price=0.5, extra=1)], [dict(rank=1, price=0.5)])
        with self.assertRaises(SystemExit):
            self.run_table("pm_app_movers", key, [dict(rank=1)], [dict(rank=1, price=0.5)])


class AppendMain(unittest.TestCase):
    """append.main over a run's built tables: the stamp, pm_scored's keys and columns."""

    def run_main(self, scored_rows, stored_scored_cols, stored_built_at=OLD, stamp=NOW):
        with tempfile.TemporaryDirectory() as d:
            out, stored = Path(d) / "out", Path(d) / "stored"
            (out / "built").mkdir(parents=True)
            stored.mkdir()
            pq.write_table(pa.Table.from_pylist(scored_rows), out / "built" / "pm_scored.parquet")
            pq.write_table(pa.table({c: pa.array([None], pa.timestamp("us") if c == "built_at" else pa.string())
                                     for c in stored_scored_cols}), stored / "pm_scored.parquet")
            pq.write_table(pa.table({"built_at": [stored_built_at]}), stored / "_built_at.parquet")
            (out / "built" / "manifest.json").write_text(json.dumps(
                {"day": "2026-12-10", "tables": [{"table": "pm_scored", "file": "pm_scored.parquet"}]}))
            saved, append.STORED = append.STORED, stored
            os.environ["PM_BUILT_AT"] = str(stamp)
            try:
                append.main(out)
                return pq.read_table(out / "pm_scored.parquet")
            finally:
                append.STORED = saved

    ROW = dict(venue="kalshi", market_id="A", horizon="h7", price=0.4, is_sample=False)

    def test_scored_rows_take_the_stored_order(self):
        cols = ["venue", "market_id", "horizon", "price", "built_at", "is_sample"]
        self.assertEqual(self.run_main([self.ROW], cols).column_names, cols)

    def test_a_scored_column_on_one_side_stops(self):
        with self.assertRaises(SystemExit):
            self.run_main([self.ROW], ["venue", "market_id", "horizon", "price", "built_at", "is_sample", "fee"])

    def test_a_repeated_scored_key_stops(self):
        with self.assertRaises(SystemExit):
            self.run_main([self.ROW, self.ROW], ["venue", "market_id", "horizon", "price", "built_at", "is_sample"])

    def test_a_run_not_newer_than_the_stored_stops(self):
        with self.assertRaises(SystemExit):
            self.run_main([self.ROW], ["venue", "market_id", "horizon", "price", "built_at", "is_sample"],
                          stored_built_at=NOW, stamp=NOW)


class ReadbackText(unittest.TestCase):
    def test_every_step_readback_is_the_model_query(self):
        """run.py asks Publisher for each READBACK by name, so the text a step declares must be index.malloy's."""
        model = " ".join((Path(__file__).resolve().parents[2] / "index.malloy").read_text().split())
        for m in ("now", "settled"):
            src = (Path(__file__).resolve().parent / f"{m}.py").read_text()
            ns = {}
            exec(src[src.index("READBACK = {"):src.index("\n}\n", src.index("READBACK = {")) + 3], ns)
            for name, q in ns["READBACK"].items():
                self.assertIn(f"query: {name} is " + " ".join(q.split()), model, f"{m}.{name}")


class LoadPlanGuard(unittest.TestCase):
    """The plan refuses a day that looks like a source answered empty, and passes a day on which questions settle."""

    def plan(self, board_counts):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            tables = []
            for name, c in (("pm_app_board", board_counts),
                            ("pm_meta", {"new": 0, "changed": 1, "removed": 0, "unchanged": 2,
                                         "removed_by_venue": {"kalshi": [0, 1], "manifold": [0, 1], "polymarket": [0, 1]}})):
                f = f"{name}.parquet"
                pq.write_table(pa.table({"venue": ["kalshi"], "built_at": [NOW], "removed": [False]}), out / f)
                tables.append({"table": name, "key": ["venue", "built_at"], "append": False, "file": f, "rows": 1, **c})
            (out / "manifest.json").write_text(json.dumps({"day": "2026-12-10", "built_at": str(NOW),
                                                           "stored_built_at": str(OLD), "tables": tables}))
            with open(Path(d) / "plan.json", "w") as sys.stdout:
                try:
                    return load_plan.main(out, "2026-12-10")
                finally:
                    sys.stdout = sys.__stdout__

    def plan_files(self, tables, check):
        """A manifest over the given (name, rows table, entry) and the plan's exit status; check(plan) on success."""
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            entries = []
            for name, tab, entry in tables:
                pq.write_table(tab, out / f"{name}.parquet")
                entries.append({"table": name, "file": f"{name}.parquet", "rows": tab.num_rows, **entry})
            (out / "manifest.json").write_text(json.dumps({"day": "2026-12-10", "built_at": str(NOW),
                                                           "stored_built_at": str(OLD), "tables": entries}))
            with open(out / "plan.json", "w") as sys.stdout:
                try:
                    rc = load_plan.main(out, "2026-12-10")
                finally:
                    sys.stdout = sys.__stdout__
            if rc == 0 and check:
                check(json.loads((out / "plan.json").read_text()))
            return rc

    V = {"key": ["venue", "built_at"], "append": False, "new": 1, "changed": 0, "removed": 0, "unchanged": 0,
         "removed_by_venue": {"kalshi": [0, 0]}}

    def ok_table(self, n=1, built_at=NOW, venue="kalshi"):
        return pa.table({"venue": [venue] * n, "built_at": [built_at] * n, "removed": [False] * n})

    def test_scored_first_and_meta_last(self):
        scored = pa.table({"venue": ["kalshi"], "market_id": ["A"], "built_at": [NOW]})
        # pm_x sorts after pm_meta, so only the rule puts pm_meta last
        tables = [("pm_meta", self.ok_table(), self.V), ("pm_x", self.ok_table(), self.V),
                  ("pm_app_board", self.ok_table(), self.V),
                  ("pm_scored", scored, {"key": ["venue", "market_id"], "append": True, "new": 1})]
        order = []
        self.assertEqual(self.plan_files(tables, lambda p: order.extend(x["table"] for x in p["loads"])), 0)
        self.assertEqual(order, ["prediction_markets.pm_scored", "prediction_markets.pm_app_board",
                                 "prediction_markets.pm_x", "prediction_markets.pm_meta"])

    def test_a_file_that_disagrees_is_refused(self):
        meta = ("pm_meta", self.ok_table(), self.V)
        self.assertEqual(self.plan_files([meta, ("pm_app_board", self.ok_table(2, venue="k"), {**self.V})], None), 1,
                         "a repeated key")
        self.assertEqual(self.plan_files([meta, ("pm_app_board", self.ok_table(built_at=OLD), self.V)], None), 1,
                         "a row stamped with another built_at")
        bad = pa.table({"venue": [None], "built_at": [NOW], "removed": [False]}, schema=pa.schema(
            [("venue", pa.string()), ("built_at", pa.timestamp("us")), ("removed", pa.bool_())]))
        self.assertEqual(self.plan_files([meta, ("pm_app_board", bad, self.V)], None), 1, "a null key")

    def test_a_settling_day_passes(self):
        self.assertEqual(self.plan({"new": 21, "changed": 182, "removed": 29, "unchanged": 0,
                                    "removed_by_venue": {"kalshi": [12, 111], "polymarket": [17, 100]}}), 0)

    def test_one_venue_gone_is_refused(self):
        # the table loses under half, so only the per-venue check can catch it
        self.assertEqual(self.plan({"new": 0, "changed": 200, "removed": 60, "unchanged": 0,
                                    "removed_by_venue": {"kalshi": [60, 60], "polymarket": [0, 200]}}), 1)

    def test_an_empty_build_is_refused(self):
        self.assertEqual(self.plan({"new": 0, "changed": 0, "removed": 20, "unchanged": 0,
                                    "removed_by_venue": {"all": [20, 20]}}), 1)


if __name__ == "__main__":
    unittest.main()
