---
name: snow-refresh
description: Use when running the snow-and-skiing package's daily refresh on the agent computer, or checking a run of it.
---

# Running the daily refresh

The daily refresh rebuilds this winter's rows of the app's twelve daily tables for one day: today's snow at every
ski area and station against its stored normal, this season's curves, the year clock, the US area facts, the
satellite snow cover and the credits. It reads the normals and the tables it carries forward back from the published
package, fetches this season from public sources that need no keys, and writes one Parquet file per table. The run then merges
each file into the `community` database by its key. It runs unattended: decide, and say what you assumed; never ask.

## Where things are

- This skill's files: `assets/box/` holds the job, its preflight and the load plan; `assets/pkg/` holds a copy of
  the package's daily pipeline, whose `.src` suffixes the job renames back.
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
3. **Read the outcome.** Read the job's log. Exit 0 means the tables and `load_plan.json` are written. Exit 2 is a
   refused start; 3 the preflight, whose `FAIL` lines you report; 4 the install; 5 a failed refresh step, which the
   log's last lines name; 6 a file that failed its check. On any exit but 0, load nothing.
4. **Load, in the plan's order.** Read `/workspace/jobs/<id>/work/load_plan.json`. Take each entry of `loads` in
   order; `area_now` is last, because the app dates itself from it:
   - Call `load_database_table` on the `credible_modeling` server with `environment` set to the environment this
     run is in, and the entry's `database`, `table`, `key` and `files` exactly as the plan gives them. Do not recompute the
     digests: the plan's come from the files.
   - It answers `PENDING_UPLOAD` with one `curl`: run it from the entry's `dir`.
   - Call `load_database_table` again with the same arguments. `SUCCEEDED`: note its counts and go on. `LOADING`: call
     again. `FAILED`, or any refusal: stop loading. Load no further table, `area_now` above all, so the app keeps
     the day it had.
5. **Report.** One short message: the day, each table's rows inserted, replaced and unchanged, anything refused or
   not loaded and why, and the job's time from the log's last line.

## What it can and cannot do

- A merge replaces a stored row by its key and adds new ones. It never deletes: an area or station that leaves the
  set keeps its last rows until a person's full refresh replaces the table.
- The normals, the analogs and every table that is not daily change only with a person's full refresh.
- The first keyed load of each table and the schedule are a person's. The preflight's read-back query answers only
  when every table the package names exists.

## What must never happen

- A load after a job that did not exit 0, or a load of `area_now` before the other tables.
- A replace or delete of any table, or a load into any table the plan does not name.
- A question to a person: decide and say what you assumed.
