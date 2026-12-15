"""The daily refresh's DuckDB connections, sized in one place for the computer the run is on.

Every connection the daily steps open goes through connect(). daily_job.sh (which tooling/rehearse_daily.sh runs too)
sets PM_DUCKDB_MEMORY_LIMIT (a DuckDB size, e.g. "1GB") and PM_DUCKDB_THREADS, which replace the step's own memory_limit
and threads on every connection: on the agent computer the steps' connections, the job's other processes, its files
under /workspace and the computer's own Publisher share 8 GiB, and the steps run side by side. Unset, as when a step is
run by hand, a connection keeps the step's own sizes.
"""
from __future__ import annotations

import os

import duckdb


def connect(**config) -> duckdb.DuckDBPyConnection:
    """An in-memory connection with ``config``, its memory_limit and threads replaced by the environment's when set."""
    if memory := os.environ.get("PM_DUCKDB_MEMORY_LIMIT"):
        config["memory_limit"] = memory
    if threads := os.environ.get("PM_DUCKDB_THREADS"):
        config["threads"] = int(threads)
    return duckdb.connect(config=config)
