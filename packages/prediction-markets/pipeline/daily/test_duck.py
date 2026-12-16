"""Tests for duck.connect: a connection keeps the step's sizes unless daily_job.sh's environment replaces them. Run from
the package root: `pipeline/.venv/bin/python -I pipeline/daily/test_duck.py`. No network.
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import duck  # noqa: E402


def sizes(con):
    return con.execute("select current_setting('memory_limit'), current_setting('threads')").fetchone()


class Connect(unittest.TestCase):
    def test_a_step_keeps_its_own_sizes_when_the_environment_sets_none(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PM_DUCKDB_MEMORY_LIMIT", None)
            os.environ.pop("PM_DUCKDB_THREADS", None)
            memory, threads = sizes(duck.connect(memory_limit="3GB", threads=3))
            expected = duck.duckdb.connect(config={"memory_limit": "3GB"}).execute(
                "select current_setting('memory_limit')").fetchone()[0]
        self.assertEqual(memory, expected)
        self.assertEqual(threads, 3)

    def test_the_job_environment_replaces_every_connections_sizes(self):
        with mock.patch.dict(os.environ, {"PM_DUCKDB_MEMORY_LIMIT": "1GB", "PM_DUCKDB_THREADS": "2"}):
            capped = sizes(duck.connect(memory_limit="3GB", threads=3, preserve_insertion_order=False))
            bare = sizes(duck.connect())
            expected = duck.duckdb.connect(config={"memory_limit": "1GB"}).execute(
                "select current_setting('memory_limit')").fetchone()[0]
        self.assertEqual(capped, (expected, 2))
        self.assertEqual(bare, (expected, 2))


if __name__ == "__main__":
    unittest.main()
