"""An app's refresh job loads only a whole, well-formed run, and names the run in live.refresh_runs last.

The job and its file check are the studio's templates (packages/studio/templates/refresh), copied into each app that
refreshes itself. A scheduled run has nobody watching: a source that answers empty or short must stop here, before a
load, or the live app would show the empty run.
"""
from __future__ import annotations

import datetime as dt
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REFRESH = Path(__file__).resolve().parent.parent / "packages" / "studio" / "templates" / "refresh"
sys.dont_write_bytecode = True
sys.path.insert(0, str(REFRESH))
from load_plan import plan  # noqa: E402

STAMP = "2026-12-15T15:00:03"
NOW = dt.datetime(2026, 12, 15, 15, 4)


def write(out: Path, name: str, select: str) -> None:
    subprocess.run(["duckdb", "-c", f"copy ({select}) to '{out / name}' (format parquet)"], check=True, capture_output=True)


TEAMS = "select * from (values ('SEA', 0.57), ('NYG', 0.14), ('SF', 0.99)) t(team, playoff_odds), (select timestamp '{}' as built_at)"


@unittest.skipUnless(shutil.which("duckdb"), "needs the duckdb command")
class RefreshPlanTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.out = self.root / "out"
        self.out.mkdir()
        self.manifest_json = self.root / "publisher.json"
        self.manifest_json.write_text(json.dumps({"name": "nfl-playoff-race", "version": "0.0.1"}))
        write(self.out, "team_odds.parquet", TEAMS.format(STAMP.replace("T", " ")))
        self.table = {"table": "team_odds", "file": "team_odds.parquet", "key": ["team", "built_at"], "min_rows": 3, "max_rows": 3}

    def run_plan(self, table=None, built_at=STAMP, now=NOW):
        (self.out / "manifest.json").write_text(json.dumps({"built_at": built_at, "data_through": "week 14", "tables": [table or self.table]}))
        return plan(self.out, self.manifest_json, now)

    def test_a_good_run_is_planned_with_its_own_row_last(self):
        result, faults = self.run_plan()
        self.assertEqual(faults, [])
        self.assertEqual([p["table"] for p in result["loads"]], ["live.nfl_playoff_race__team_odds", "live.refresh_runs"])
        first, last = result["loads"]
        self.assertEqual((first["database"], first["key"], first["rows"]), ("community", ["team", "built_at"], 3))
        self.assertEqual(last["key"], ["package", "built_at"])
        self.assertEqual(len(first["files"][0]["sha256"]), 64)
        row = json.loads(subprocess.run(["duckdb", "-json", "-c", f"select package, cast(built_at as varchar) as built_at, data_through, tables, rows_added from '{self.out / 'refresh_runs.parquet'}'"], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(row, [{"package": "nfl-playoff-race", "built_at": "2026-12-15 15:00:03", "data_through": "week 14", "tables": "team_odds", "rows_added": 3}])

    def refused(self, needle, **kw):
        result, faults = self.run_plan(**kw)
        self.assertIsNone(result)
        self.assertTrue(any(needle in f for f in faults), faults)
        self.assertFalse((self.out / "refresh_runs.parquet").exists(), "a refused run must not write its own row")

    def test_a_source_that_answered_short_is_refused(self):
        self.refused("a source may have answered empty or short", table={**self.table, "min_rows": 32, "max_rows": 32})

    def test_an_empty_file_is_refused(self):
        write(self.out, "team_odds.parquet", TEAMS.format(STAMP.replace("T", " ")) + " where false")
        self.refused("0 rows")

    def test_a_repeated_key_is_refused(self):
        write(self.out, "team_odds.parquet", TEAMS.format(STAMP.replace("T", " ")) + " union all " + TEAMS.format(STAMP.replace("T", " ")))
        self.refused("repeated on 3", table={**self.table, "max_rows": 6})

    def test_rows_stamped_with_another_run_are_refused(self):
        write(self.out, "team_odds.parquet", TEAMS.format("2026-12-08 15:00:00"))
        self.refused("built_at is not this run's")

    def test_a_key_that_does_not_end_in_built_at_is_refused(self):
        self.refused("then built_at", table={**self.table, "key": ["team"]})

    def test_a_run_dated_in_the_future_is_refused(self):
        self.refused("in the future", built_at="2026-12-16T15:00:03")

    def test_a_table_too_large_to_write_whole_is_refused(self):
        self.refused("too many to write whole", table={**self.table, "max_rows": 5_000_000})

    def test_a_missing_file_and_a_bad_name_are_refused(self):
        self.refused("is missing", table={**self.table, "file": "nope.parquet"})
        self.refused("lowercase letters", table={**self.table, "table": "Team-Odds"})
        self.refused("its key is", table={**self.table, "table": "refresh_runs"})


@unittest.skipUnless(shutil.which("duckdb"), "needs the duckdb command")
class RefreshJobTest(unittest.TestCase):
    """The job as an app runs it: from the app's own skill folder, in an empty directory outside the package."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.pkg = self.root / "coffee-prices"
        self.assets = self.pkg / "skill_sets" / "refresh" / "coffee-prices-refresh" / "assets"
        self.assets.mkdir(parents=True)
        for f in ("refresh_job.sh", "load_plan.py"):
            shutil.copy(REFRESH / f, self.assets / f)
        (self.pkg / "publisher.json").write_text(json.dumps({"name": "coffee-prices"}))
        (self.pkg / "pipeline").mkdir()
        self.work = self.root / "work"
        self.work.mkdir()

    def refresh(self, rows: int, status: int = 0):
        (self.pkg / "pipeline" / "refresh.sh").write_text(f"""set -euo pipefail
duckdb -c "copy (select 'c' || i as city, 1.5 as price, timestamp '$BUILT_AT' as built_at from range({rows}) t(i)) to '$1/prices.parquet' (format parquet)"
echo '{{"built_at": "'$BUILT_AT'", "data_through": "November 2026", "tables": [{{"table": "prices", "file": "prices.parquet", "key": ["city", "built_at"], "min_rows": 10, "max_rows": 12}}]}}' > "$1/manifest.json"
exit {status}
""")

    def job(self, cwd=None):
        return subprocess.run(["bash", str(self.assets / "refresh_job.sh")], cwd=cwd or self.work, capture_output=True, text=True)

    def test_a_good_run_writes_the_plan(self):
        self.refresh(12)
        done = self.job()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        result = json.loads((self.work / "load_plan.json").read_text())
        self.assertEqual([p["table"] for p in result["loads"]], ["live.coffee_prices__prices", "live.refresh_runs"])
        self.assertEqual(result["loads"][0]["dir"], str(self.work / "out"))

    def test_a_short_run_writes_no_plan(self):
        self.refresh(3)
        done = self.job()
        self.assertEqual(done.returncode, 6, done.stdout + done.stderr)
        self.assertFalse((self.work / "load_plan.json").exists())
        self.assertIn("answered empty or short", done.stderr)

    def test_a_failed_refresh_writes_no_plan(self):
        self.refresh(12, status=3)
        done = self.job()
        self.assertEqual(done.returncode, 5, done.stdout + done.stderr)
        self.assertFalse((self.work / "load_plan.json").exists())

    def test_it_refuses_to_run_inside_the_package(self):
        self.refresh(12)
        self.assertEqual(self.job(cwd=self.pkg / "pipeline").returncode, 2)
        self.assertFalse((self.pkg / "pipeline" / "out").exists())


if __name__ == "__main__":
    unittest.main()
