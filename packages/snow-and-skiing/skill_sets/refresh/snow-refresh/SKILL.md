---
name: snow-refresh
description: Use when running the snow-and-skiing package's daily refresh on the agent computer, or checking a run of it.
---

# Running the daily refresh

The daily refresh rebuilds this winter's rows of the app's twelve daily tables for one day: today's snow at every
ski area and station against its stored normal, this season's curves, the year clock, the US area facts, the
satellite snow cover and the credits. It reads the normals, the tables it carries forward and the newest stored
version of every row back from the published package, fetches this season from public sources that need no keys, and
writes, per table, only the rows to add: new or changed rows, and a row marking each key that left the table, all
stamped with this run's `built_at`. The run then appends each file to the `community` database. No stored row ever
changes: the pages read the newest version of each key. It runs unattended: decide, and say what you assumed; never
ask.

## Where things are

- This skill's files: `assets/box/` holds the job, its preflight and the load plan. The job copies the package's
  own `pipeline/` into its directory and runs it there.
- Read them from the package mount, `/workspace/siblings/snow-and-skiing/skill_sets/refresh/snow-refresh/`. Never
  write under `/workspace/siblings`: a write there discards the computer.
- The job works only in its own directory, `/workspace/jobs/<id>/work`, and keeps nothing between runs.
- The preflight and the job read the published package through Credible's API, `$CREDIBLE_DATA_URL` with
  `$CREDIBLE_TOKEN`, which the agent computer sets. Its own Publisher serves no published package on this run.

## Steps

1. **Check first, spend nothing.** Make a scratch directory under `/workspace/jobs` or `/tmp` and run
   `SNOWLINE_ENVIRONMENT=<the environment this run is in> python3 -I /workspace/siblings/snow-and-skiing/skill_sets/refresh/snow-refresh/assets/box/preflight.py --work <it>`.
   If any line says `FAIL`, stop: report those lines and that nothing ran. Do not work around a failed check. A
   `WARN` line is a source host that did not answer: go on, and carry the line into the report. The job tries that
   source anyway and holds it alone if its fetch fails.
2. **Start the job.** `start_job` with the command
   `SNOWLINE_ENVIRONMENT=<the environment this run is in> bash /workspace/siblings/snow-and-skiing/skill_sets/refresh/snow-refresh/assets/box/daily_job.sh <YYYY-MM-DD>`
   and a deadline of 60 minutes. The day is today in UTC unless the run's message names one. A cold run takes about
   9 minutes, most of it one slow source; the deadline leaves room for slow upstreams and still frees the computer
   within the hour if a fetch hangs. Say the job's id and deadline, then end the step: the run wakes when the job
   exits. Do not poll.
3. **Read the outcome.** Read the job's log. Exit 0 means the rows to add and `load_plan.json` are written. Exit 2
   is a refused start (a day after today among them); 3 the preflight, whose `FAIL` lines you report; 4 the install;
   5 a failed refresh step, which the log's last lines name, or more than a third of the sources held at once, which
   points at the computer or its network rather than the sources; 6 a file that failed its check, or a table that would
   remove more than a tenth of its stored keys (a source may have answered empty); 7 a refused day: the stored tables
   are as new as this run, so there is nothing to add. On any exit but 0, load nothing.
   Exit 0 with sources held is a good run: `load_plan.json`'s `held_sources` names each source whose fetch or build
   failed, with the last line of its log. Its stations and areas keep their stored rows and dates, and the tables
   under `held_tables` are not loaded. Load the plan as usual.
4. **Append, in the plan's order.** Read `/workspace/jobs/<id>/work/load_plan.json`. Take each entry of `loads` in
   order; `area_now` is last, because the app dates itself from it. A table listed under `nothing_to_add` had no
   change: it is not loaded.
   - Call `load_database_table` on the `credible_modeling` server with `environment` set to the environment this
     run is in, and the entry's `database`, `table`, `key` and `files` exactly as the plan gives them. Do not recompute the
     digests: the plan's come from the files.
   - It answers `PENDING_UPLOAD` with one `curl`: run it from the entry's `dir`.
   - Call `load_database_table` again with the same arguments. `SUCCEEDED` with `rowsReplaced` and `rowsDeleted` both
     0: note its counts and go on. `LOADING`: call again. `FAILED`, any refusal, or a `SUCCEEDED` that replaced or
     deleted any row: stop loading. Load no further table, `area_now` above all, so the app keeps the day it had, and
     report the table and its counts. The tables loaded before it keep their new rows.
5. **Report.** Open with one line that says how it went: "Loaded the day.", "Loaded the day, with N sources held:
   <names>." or "Loaded nothing: <the reason>." Then the day and `built_at`, each table's rows added (and, from the
   job's log, how many were new, changed, removed and held keys), the tables with nothing to add, each held source
   with the line the plan gives for it, anything refused or not loaded and why, and the job's time from the log's
   last line. Give the cause in the log's own words. Do not add a cause the log does not name: say what failed, and
   that the reason beyond that line is not known.

## What it can and cannot do

- A run only adds rows. Every row it writes has a key no stored row has (the table's key and this run's
  `built_at`), so its merge finds no stored row to change; a load that reports one replaced or deleted stops the run's
  loads. A key that leaves the table gets a row with `removed` true, and the pages stop showing it. A rerun of a day
  adds only what changed since the last run, stamped later; a run whose `built_at` is not newer than every stored one
  is refused (exit 7).
- A source that is down holds only itself. Its stations and areas, and its date in the credits, stay as the last good
  run left them, so the app shows them a day older rather than wrong or gone. The next run tries it again.
- Each run adds rows; a person's full refresh replaces each table with one version per key, which compacts it.
- The normals, the analogs and every table that is not daily change only with a person's full refresh.
- The first keyed load of each table and the schedule are a person's. The preflight's read-back query answers only
  when every table the package names exists.

## What must never happen

- A load after a job that did not exit 0, or a load of `area_now` before the other tables.
- A replace or delete of any table, a load into any table the plan does not name, or a file the plan did not list.
- A question to a person: decide and say what you assumed.
