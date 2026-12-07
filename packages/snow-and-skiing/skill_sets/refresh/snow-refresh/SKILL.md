---
name: snow-refresh
description: Use when running the snow-and-skiing package's daily refresh on the agent computer, or checking a run of it.
---

# Running the daily refresh

The daily refresh brings the model's daily input tables up to one day: this season's readings at the stations,
ERA5-Land cells, University of Arizona cells, the mountain model and the satellite snow cover, today's snow at every
series against its stored normal, the Northern Hemisphere snow cover and the run's day. It reads the normals and the
newest stored version of every row back from the published package, fetches this season from public sources that need
no keys, and writes, per table, only the rows to add: new or changed rows, and a row marking each series that stopped
reporting, all stamped with this run's `built_at`. The run then appends each file to the `community` database. No
stored row ever changes: the model reads the newest version of each key, and Credible rebuilds the pages from the
inputs on the package's schedule (09:30 UTC). It runs unattended: decide, and say what you assumed; never ask.

## Where things are

- This skill's files: `assets/box/` holds the job, its preflight and the load plan. The job copies the package's
  own `pipeline/` into its directory and runs it there.
- Read them from the package mount, `/workspace/siblings/snow-and-skiing/skill_sets/refresh/snow-refresh/`. Never
  write under `/workspace/siblings`: a write there discards the computer.
- The job works only in its own directory, `/workspace/jobs/<id>/work`, and keeps nothing between runs.

## Steps

1. **Check first, spend nothing.** Make a scratch directory under `/workspace/jobs` or `/tmp` and run
   `python3 -I /workspace/siblings/snow-and-skiing/skill_sets/refresh/snow-refresh/assets/box/preflight.py --work <it>`.
   If any line says `FAIL`, stop: report those lines and that nothing ran. Do not work around a failed check.
2. **Start the job.** `start_job` with the command
   `bash /workspace/siblings/snow-and-skiing/skill_sets/refresh/snow-refresh/assets/box/daily_job.sh <YYYY-MM-DD>`
   and a deadline of 60 minutes. The day is today in UTC unless the run's message names one. A cold run takes about
   9 minutes, most of it one slow source; the deadline leaves room for slow upstreams and still frees the computer
   within the hour if a fetch hangs. Say the job's id and deadline, then end the step: the run wakes when the job
   exits. Do not poll.
3. **Read the outcome.** Read the job's log. Exit 0 means the rows to add and `load_plan.json` are written. Exit 2
   is a refused start (a day after today among them); 3 the preflight, whose `FAIL` lines you report; 4 the install;
   5 a failed refresh step, which the log's last lines name; 6 a file that failed its check, or a table that would
   remove more than a tenth of its stored keys (a source may have answered empty); 7 a refused day: the stored tables
   are as new as this run, so there is nothing to add. On any exit but 0, load nothing.
4. **Append, in the plan's order.** Read `/workspace/jobs/<id>/work/load_plan.json`. Take each entry of `loads` in
   order; `snow_run` is last, because its day is the model's today. A table listed under `nothing_to_add` had no
   change: it is not loaded.
   - Call `load_database_table` on the `credible_modeling` server with `environment` set to the environment this
     run is in, and the entry's `database`, `table`, `key` and `files` exactly as the plan gives them. Do not recompute the
     digests: the plan's come from the files.
   - It answers `PENDING_UPLOAD` with one `curl`: run it from the entry's `dir`.
   - Call `load_database_table` again with the same arguments. `SUCCEEDED` with `rowsReplaced` and `rowsDeleted` both
     0: note its counts and go on. `LOADING`: call again. `FAILED`, any refusal, or a `SUCCEEDED` that replaced or
     deleted any row: stop loading. Load no further table, `snow_run` above all, so the model keeps the day it had, and
     report the table and its counts. The tables loaded before it keep their new rows.
5. **Report.** One short message: the day and `built_at`, each table's rows added (and, from the job's log, how many
   were new, changed and removed keys), the tables with nothing to add, anything refused or not loaded and why, and
   the job's time from the log's last line.

## What it can and cannot do

- A run only adds rows. Every row it writes has a key no stored row has (the table's key and this run's
  `built_at`), so its merge finds no stored row to change; a load that reports one replaced or deleted stops the run's
  loads. A key that leaves the table gets a row with `removed` true, and the pages stop showing it. A rerun of a day
  adds only what changed since the last run, stamped later; a run whose `built_at` is not newer than every stored one
  is refused (exit 7).
- Each run adds rows; a person's full refresh replaces each table with one version per key, which compacts it.
- The normals, the analogs and every input that is not daily change only with a person's full refresh.
- The first keyed load of each table and the schedule are a person's. The preflight's read-back query answers only
  when every table the package names exists.

## What must never happen

- A load after a job that did not exit 0, or a load of `snow_run` before the other tables.
- A replace or delete of any table, a load into any table the plan does not name, or a file the plan did not list.
- A question to a person: decide and say what you assumed.
