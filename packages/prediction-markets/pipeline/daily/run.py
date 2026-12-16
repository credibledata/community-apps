"""The daily refresh: the app's daily tables rebuilt for one day in a tree whose data-local starts empty, and the rows
the stored tables must add for them.

  python -I pipeline/daily/run.py OUT

1. Reads back through a Publisher (readback.py: PM_PUBLISHER, PM_ENVIRONMENT) the newest stored version of every key
   of each versioned table, unless removed (the daily_stored_* queries), pm_scored's stored columns, the newest stored
   built_at (daily_built_at) and what each step declares in its READBACK. A query in DAY_PARTS is read a range of days
   at a time, since its rows grow with the days.
2. Runs the steps side by side, each in its own process with a time limit (STEPS): now.py rebuilds the board, the
   question pages, the movers, the next FOMC meeting's odds and Kalshi's volume this month from the venues' APIs;
   settled.py scores the markets settled since the newest stored settlement. Their tables go to OUT/built.
3. Writes the rows to add (append.py): OUT/<table>.parquet and OUT/manifest.json.
A failed or late step that is not OPTIONAL stops the run and OUT is not written. A failed or late optional step
(settled) leaves its tables out: the day's prices still land, the manifest names the step under steps_failed, and the
next run scores the same window again. A SIGTERM (a job's deadline) stops every step and its workers. PM_TODAY pins the day (default: today in UTC). The run's
built_at is the day at the UTC time of day the run started (PM_BUILT_AT pins it); a run whose built_at is not newer
than every stored one stops after the read-back, before any fetch, with exit status 7. Logs and timings:
data-local/work/daily/logs, timings.tsv.
"""
from __future__ import annotations

import importlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
PKG = HERE.parents[1]
DATA = PKG / "data-local"
DAILY = DATA / "work" / "daily"
LOGS = DAILY / "logs"
PY = [sys.executable, "-I", "-W", "ignore"]
sys.path[:0] = [str(HERE), str(PKG / "pipeline")]

# step module: the most minutes it may run. The job's deadline is 60 minutes; both steps run side by side.
STEPS = {"now": 15, "settled": 45}
OPTIONAL = {"settled"}  # its tables wait for the next run; the day's prices do not wait for it
# a query read back a range of days at a time (readback.query_days), from the first day its rows can hold
DAY_PARTS = {"daily_stored_pm_app_q_path": date(2020, 1, 1), "now_q_path_stored": date(2020, 1, 1),
             "settled_kalshi_spreads": date(2020, 1, 1)}


def main(out: Path):
    if (DATA / "tables" / "pm_horizon_scored.parquet").exists():  # only the full build writes it
        raise SystemExit(f"daily refresh refused: {DATA / 'tables'} holds the full build's tables; run it in a copy "
                         "of the package whose data-local starts empty")
    t_start = time.time()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    today = datetime.fromisoformat(os.environ.get("PM_TODAY") or now.date().isoformat())
    built_at = datetime.fromisoformat(os.environ["PM_BUILT_AT"]) if os.environ.get("PM_BUILT_AT") else \
        (today + (now - now.replace(hour=0, minute=0, second=0, microsecond=0))).replace(microsecond=0)
    env = {**os.environ, "PM_TODAY": today.isoformat(), "PM_BUILT_AT": built_at.isoformat(sep=" ")}
    os.environ.update(env)
    LOGS.mkdir(parents=True, exist_ok=True)
    timings = [("step", "seconds", "status")]

    def record(name, t0, ok, why=""):
        timings.append((name, f"{time.time() - t0:.0f}", "ok" if ok else "FAILED"))
        print(f"{time.strftime('%H:%M:%S')} {name}: {'ok' if ok else 'FAILED ' + why} in {time.time() - t0:.0f}s", flush=True)
        (DAILY / "timings.tsv").write_text("\n".join("\t".join(r) for r in timings) + "\n")
        if not ok and name not in OPTIONAL:
            raise SystemExit(f"daily refresh: {name} failed {why}(log in {LOGS}); nothing written to {out}")

    # 1. read back
    t0 = time.time()
    import append as A
    import readback as R

    stored = DAILY / "stored"
    read = DAILY / "readback"
    for d in (stored, read):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    def read_back(name, to: Path, log):
        q0 = time.time()
        if name in DAY_PARTS:  # rows that grow with the days: a range of days at a time
            tab = R.query_days(name, DAY_PARTS[name], today.date() + timedelta(days=1))
        else:
            tab = R.query(name)
        pq.write_table(tab, to)
        print(f"{name}\t{tab.num_rows} rows\t{time.time() - q0:.1f}s", file=log, flush=True)

    with open(LOGS / "readback.log", "w") as log:
        for t in A.tables_txt():  # an append table: its columns (one row); a versioned one: its live keys
            read_back(f"daily_stored_{t}", stored / f"{t}.parquet", log)
        read_back("daily_built_at", stored / "_built_at.parquet", log)
        for m in STEPS:
            for name in getattr(importlib.import_module(m), "READBACK", {}):
                read_back(name, read / f"{name}.parquet", log)
    record("readback", t0, True)
    newest = A.stored_built_at()
    if newest is not None and built_at <= newest:
        print(f"daily refresh refused: this run's built_at {built_at} is not newer than the newest stored, {newest}. "
              "A run for an earlier day would put older prices over newer; nothing fetched, nothing written.", flush=True)
        sys.exit(7)

    # 2. the steps, side by side, into a staging folder moved to OUT only when complete
    part = out.with_name(out.name + ".partial")
    shutil.rmtree(part, ignore_errors=True)
    procs = []

    def stop(p):
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()

    def on_term(signum, frame):  # a job's deadline: no step or worker outlives the run
        for item in procs:
            stop(item[3])
        raise SystemExit(f"daily refresh: stopped by signal {signum}; nothing written to {out}")

    signal.signal(signal.SIGTERM, on_term)
    failed = []
    for m, minutes in STEPS.items():
        f = open(LOGS / f"{m}.log", "w")
        # its own process group, so stopping it also stops the worker processes it starts
        p = subprocess.Popen(PY + [str(HERE / "steps.py"), m, str(part / "built")], cwd=PKG, env=env, stdout=f,
                             stderr=subprocess.STDOUT, start_new_session=True)
        procs.append((m, time.time(), minutes, p, f))

    while procs:
        for item in list(procs):
            m, s0, minutes, p, f = item
            late = p.poll() is None and time.time() - s0 > minutes * 60
            if p.poll() is None and not late:
                continue
            procs.remove(item)
            stop(p)  # late, or ended: either way no worker it started outlives it
            f.close()
            ok = not late and p.returncode == 0
            if not ok and m not in OPTIONAL:
                for other in procs:
                    stop(other[3])
            if not ok:
                failed.append(m)
            record(m, s0, ok, f"(over {minutes} minutes) " if late else "")
        time.sleep(1)
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    # only the tables of the steps that finished: a failed step's files, if any, are never read
    man = [t for m in STEPS if m not in failed for t in json.loads((part / "built" / f"{m}.json").read_text())]
    (part / "built" / "manifest.json").write_text(json.dumps({"day": today.date().isoformat(), "tables": man,
                                                              "steps_failed": failed}, indent=1))

    # 3. the rows to add
    t0 = time.time()
    with open(LOGS / "append.log", "w") as f:
        rc = subprocess.run(PY + [str(HERE / "append.py"), str(part)], cwd=PKG, env=env, stdout=f, stderr=subprocess.STDOUT).returncode
    record("append", t0, rc == 0)
    shutil.rmtree(out, ignore_errors=True)
    part.rename(out)
    print((LOGS / "append.log").read_text(), end="")
    print(f"daily refresh for {today.date()}, built_at {built_at}, in {time.time() - t_start:.0f}s: {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
