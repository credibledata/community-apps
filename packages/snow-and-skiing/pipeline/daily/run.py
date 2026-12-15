"""The daily refresh: this winter's rows of the app's daily tables, built in a tree whose data-local starts empty,
and the rows a store that keeps versions must add for them.

  python -I pipeline/daily/run.py OUT

1. Reads the published tables back through a Publisher (readback.py: SNOWLINE_PUBLISHER, SNOWLINE_ENVIRONMENT),
   and the newest stored version of every key of the daily tables (the daily_stored_* queries).
2. Fetches this season's readings from the public sources, side by side, and builds their tables (steps.py). A
   source whose fetch fails is tried once more; a source that still fails, or whose build fails, is held
   (sources.py): the run goes on without it and keeps the stored rows it feeds. More than sources.MAX_HELD held
   sources stop the run.
3. Builds the daily tables (build.py) into OUT/built (one Parquet per table and manifest.json: table, key, file, rows).
4. Writes the rows to add (append.py): OUT/<table>.parquet and OUT/manifest.json, which names each held source and
   the last line of its log.
Any other failed step stops the run and OUT is not written. SNOWLINE_TODAY pins the day (default: today in UTC); every step
reads the same day. The run's built_at is the day at the UTC time of day the run started (SNOWLINE_BUILT_AT pins
it); a run whose built_at is not newer than every stored one stops after the read-back, before any fetch, with exit
status 7. Logs and timings: data-local/work/daily/logs, timings.tsv.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
PKG = HERE.parents[1]
DATA = PKG / "data-local"
DAILY = DATA / "work" / "daily"
LOGS = DAILY / "logs"
PY = [sys.executable, "-I", "-W", "ignore"]
sys.path[:0] = [str(HERE), str(PKG / "pipeline")]
from shared import seasons as S  # noqa: E402
from sources import GROUPS, MAX_HELD  # noqa: E402


STORED_WHOLE = ("area_now", "station_card", "elev_now", "ims_now", "year_clock", "us_area_facts", "nh_snow_week",
                "nh_snow_month", "credits")
STORED_PARTS = ("area_curve", "station_curve", "hero_daily")  # read a range of days of season at a time


def main(out: Path):
    if (DATA / "tables" / "area_climatology.parquet").exists():  # only a full refresh writes the normals
        raise SystemExit(f"daily refresh refused: {DATA / 'tables'} holds a full refresh's tables, which this run "
                         "would overwrite; run it in a copy of the package whose data-local starts empty")
    t_start = time.time()
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    today = pd.Timestamp(os.environ.get("SNOWLINE_TODAY") or now.normalize())
    built_at = pd.Timestamp(os.environ.get("SNOWLINE_BUILT_AT") or today + (now - now.normalize())).floor("s")
    cur = {h: int(S.season_of([today], h)[0]) for h in ("N", "S")}
    dos = {h: int(S.dos_of([today], h)[0]) for h in ("N", "S")}
    season_from = S.date_of(cur["N"], 0, "N")
    grid_from = min(season_from, S.date_of(cur["S"], 0, "S"))
    env = {k: v for k, v in os.environ.items() if k not in ("SNOWLINE_TABLES", "SNOWLINE_WORK_APP", "SNOWLINE_SINCE", "SNOWLINE_UNGATED")}
    env.update(SNOWLINE_TODAY=str(today.date()), SNOWLINE_BUILT_AT=str(built_at), SNOWLINE_SEASON_FROM=str(season_from.date()),
               SNOWLINE_S_SEASON_FROM=str(S.date_of(cur["S"], 0, "S").date()), SNOWLINE_GRID_FROM=str(grid_from.date()),
               SNOWLINE_SPINUP_FROM=f"{grid_from.year - 1}-01-01")
    os.environ.update(env)
    LOGS.mkdir(parents=True, exist_ok=True)
    timings = [("step", "seconds", "status", "data_local_mb")]

    def record(name, t0, ok, fatal=True):
        mb = sum(f.stat().st_size for f in DATA.rglob("*") if f.is_file()) / 1e6
        timings.append((name, f"{time.time() - t0:.0f}", "ok" if ok else "FAILED", f"{mb:.0f}"))
        print(f"{time.strftime('%H:%M:%S')} {name}: {'ok' if ok else 'FAILED'} in {time.time() - t0:.0f}s, data-local {mb:.0f} MB", flush=True)
        (DAILY / "timings.tsv").write_text("\n".join("\t".join(r) for r in timings) + "\n")
        if not ok and fatal:
            raise SystemExit(f"daily refresh: {name} failed (log in {LOGS}); nothing written to {out}")

    # 1. read back
    t0 = time.time()
    import readback as R

    read = DAILY / "readback"
    read.mkdir(parents=True, exist_ok=True)
    window = {"DAY_N_FROM": max(0, dos["N"] - S.STALE_DAYS), "DAY_N_TO": dos["N"], "DAY_S_FROM": max(0, dos["S"] - S.STALE_DAYS),
              "DAY_S_TO": dos["S"], "LAST_N": cur["N"] - 1, "LAST_S": cur["S"] - 1}
    with open(LOGS / "readback.log", "w") as log:
        for name in ("daily_area_driver", "daily_area_card", "daily_station_card", "daily_stations", "daily_us_area_facts",
                     "daily_year_clock", "daily_credits", "daily_mountain_gate", "daily_area_normals", "daily_station_normals",
                     "daily_series_normals", "daily_last_season"):
            q0 = time.time()
            df = R.query(name, window if name in ("daily_area_normals", "daily_station_normals", "daily_series_normals", "daily_last_season") else None)
            df.to_parquet(read / f"{name}.parquet", index=False)
            print(f"{name}\t{len(df)} rows\t{time.time() - q0:.1f}s", file=log, flush=True)
        stored = DAILY / "stored"
        shutil.rmtree(stored, ignore_errors=True)
        stored.mkdir(parents=True)
        for t in STORED_WHOLE + STORED_PARTS:
            q0 = time.time()
            if t in STORED_WHOLE:
                df = R.query(f"daily_stored_{t}")
            else:
                df = R.query_parts(f"daily_stored_{t}", {"THIS_N": cur["N"], "THIS_S": cur["S"]})
            df.to_parquet(stored / f"{t}.parquet", index=False)
            print(f"daily_stored_{t}\t{len(df)} rows\t{time.time() - q0:.1f}s", file=log, flush=True)
    record("readback", t0, True)
    import append as A

    newest = A.stored_built_at()
    if newest is not None and built_at <= newest:
        print(f"daily refresh refused: this run's built_at {built_at} is not newer than the newest stored, {newest}. "
              "A run for an earlier day would put older snow over newer; nothing fetched, nothing written.", flush=True)
        sys.exit(7)

    def run(steps, fatal=True) -> set[str]:
        """Runs the steps side by side. A failed fatal step stops the others and the run; otherwise the names of the
        failed steps are returned. A step's log is appended to, so a retry keeps the first try's lines."""
        procs, failed = [], set()
        for name, cmd, extra in steps:
            f = open(LOGS / f"{name}.log", "a")
            procs.append((name, time.time(), subprocess.Popen(cmd, cwd=PKG, env={**env, **extra}, stdout=f, stderr=subprocess.STDOUT), f))
        while procs:  # record each step as it ends
            for item in [x for x in procs if x[2].poll() is not None]:
                procs.remove(item)
                item[3].close()
                ok = item[2].returncode == 0
                if not ok and fatal:
                    for other in procs:
                        other[2].terminate()
                if not ok:
                    failed.add(item[0])
                record(item[0], item[1], ok, fatal)
            time.sleep(1)
        return failed

    held: dict[str, str] = {}  # source group: the step that failed and the last line of its log

    def hold(failed: set[str], kind: str):
        for group, spec in GROUPS.items():
            for name in spec.get(kind, []):
                if name in failed and group not in held:
                    held[group] = f"{name}: {last_line(LOGS / f'{name}.log')}"
                    print(f"{time.strftime('%H:%M:%S')} held {group}: {held[group]}", flush=True)
        if len(held) > MAX_HELD:
            raise SystemExit(f"daily refresh: {len(held)} of {len(GROUPS)} sources failed ({', '.join(sorted(held))}), "
                             f"more than {MAX_HELD}: the computer or its network is more likely at fault than the "
                             f"sources; nothing written to {out}")

    step = lambda name: (name, PY + [str(HERE / "steps.py"), name], {})  # noqa: E731
    g = str(PKG / "pipeline" / "global")
    # 2. fetch, side by side (different hosts, mostly network waits), then the builds that join them; each European
    # and Japanese network is a step of its own, so one that is down holds only its own stations
    run([step("prepare")])
    fetch = {name: step(name) for name in ("snotel", "ghcnd", "eccc", "bc", "ua", "era5", "mountain")}
    for src in ("meteoswiss", "slf", "meteofrance", "geosphere", "jma"):
        fetch[src] = (src, PY + [f"{g}/stations.py", src], {})
    fetch["snowgrid"] = ("snowgrid", PY + [f"{g}/stations.py", "snowgrid"], {"SNOWLINE_SINCE": str(season_from.date())})
    fetch["ims"] = ("ims", PY + [f"{g}/ims.py", "--from-year", str(season_from.year)], {})
    fetch["rutgers"] = ("rutgers", PY + [f"{g}/rutgers.py"], {})
    failed = run(list(fetch.values()), fatal=False)
    if failed:  # a source that drops a connection or answers 5xx for a minute gets one more try
        print(f"{time.strftime('%H:%M:%S')} trying again: {', '.join(sorted(failed))}", flush=True)
        failed = run([fetch[n] for n in sorted(failed)], fatal=False)
    hold(failed, "fetch")
    hold(run([step(b) for grp, spec in GROUPS.items() if grp not in held for b in spec.get("build", [])], fatal=False), "build")
    # 3. the tables, into a staging folder moved to OUT only when complete
    part = out.with_name(out.name + ".partial")
    shutil.rmtree(part, ignore_errors=True)
    held_env = {"SNOWLINE_HELD": ",".join(sorted(held))}
    run([("tables", PY + [str(HERE / "build.py"), str(part / "built")], held_env)])
    run([("append", PY + [str(HERE / "append.py"), str(part)], held_env)])
    man = json.loads((part / "manifest.json").read_text())
    man["held"] = held
    (part / "manifest.json").write_text(json.dumps(man, indent=1))
    shutil.rmtree(out, ignore_errors=True)
    part.rename(out)
    print((LOGS / "tables.log").read_text(), end="")
    print((LOGS / "append.log").read_text(), end="")
    for group, why in sorted(held.items()):
        print(f"held {group}: its stored rows stay as they were ({why})")
    print(f"daily refresh for {today.date()}, built_at {built_at}, in {time.time() - t_start:.0f}s, "
          f"{len(held)} of {len(GROUPS)} sources held: {out}")


def last_line(log: Path) -> str:
    """The last line a failed step wrote, usually the exception: what the run reports as the reason."""
    try:
        lines = [x.strip() for x in log.read_text(errors="replace").splitlines() if x.strip()]
    except OSError:
        return "no log"
    return lines[-1][:400] if lines else "no output"


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
