---
name: pm-refresh
description: Use when running the prediction-markets package's daily refresh on the agent computer, or checking a run of it.
---

# Running the daily refresh

The daily refresh brings the app's daily tables up to one day: the board's prices beside their track records, each
tracked question's markets and price path, the biggest moves, the next FOMC meeting's odds, Kalshi's volume this
month, and the newly settled markets the track records count. It reads the newest stored version of every row back
from the published package, fetches from the venues' public APIs (no keys), and writes, per table, only the rows to
add: new or changed rows, and a row marking each key that left the table, all stamped with this run's `built_at`; and
the scored rows of markets settled since the newest stored settlement. The run then appends each file to the
`community` database. No stored row ever changes: the pages read the newest version of each key, and the track
records are measures over every scored row. It runs unattended: decide, and say what you assumed; never ask.

## Where things are

- This skill's files: `assets/box/` holds the job, its preflight and the load plan. The job copies the package's own
  `pipeline/` and `tooling/tables.txt` into its directory and runs them there.
- Read them from the package mount, `/workspace/siblings/prediction-markets/skill_sets/refresh/pm-refresh/`. Never
  write under `/workspace/siblings`: a write there discards the computer.
- The job works only in its own directory, `/workspace/jobs/<id>/work`, and keeps nothing between runs.
- The preflight and the job read the published package through Credible's API, `$CREDIBLE_DATA_URL` with
  `$CREDIBLE_TOKEN`, which the agent computer sets. Its own Publisher serves no published package on this run.

## Steps

1. **Check first, spend nothing.** Make a scratch directory under `/workspace/jobs` or `/tmp` and run
   `PM_ENVIRONMENT=<the environment this run is in> python3 -I /workspace/siblings/prediction-markets/skill_sets/refresh/pm-refresh/assets/box/preflight.py --work <it>`.
   If any line says `FAIL`, stop: report those lines and that nothing ran. Do not work around a failed check.
2. **Start the job.** `start_job` with the command
   `PM_ENVIRONMENT=<the environment this run is in> bash /workspace/siblings/prediction-markets/skill_sets/refresh/pm-refresh/assets/box/daily_job.sh <YYYY-MM-DD>`
   and a deadline of 60 minutes. The day is today in UTC unless the run's message names one. Say the job's id and
   deadline, then end the step: the run wakes when the job exits. Do not poll.
3. **Read the outcome.** Read the job's log. Exit 0 means the rows to add and `load_plan.json` are written. Exit 2
   is a refused start (a day after today among them); 3 the preflight, whose `FAIL` lines you report; 4 the install;
   5 a failed or late refresh step, which the log's last lines name; 6 a file that failed its check, or a table that
   came back empty or would remove more than half of its stored keys, or of one venue's (a source may have answered
   empty); 7 a refused day: the stored
   tables are as new as this run, so there is nothing to add. On any exit but 0, load nothing.
4. **Append, in the plan's order.** Read `/workspace/jobs/<id>/work/load_plan.json`. Take each entry of `loads` in
   order; `pm_scored` is first and `pm_meta` last, because the app dates itself from it. A table listed under
   `nothing_to_add` had no change: it is not loaded.
   - Call `load_database_table` on the `credible_modeling` server with `environment` set to the environment this
     run is in, and the entry's `database`, `table`, `key` and `files` exactly as the plan gives them. Do not
     recompute the digests: the plan's come from the files.
   - It answers `PENDING_UPLOAD` with one `curl`: run it from the entry's `dir`.
   - Call `load_database_table` again with the same arguments. `SUCCEEDED` with `rowsReplaced` and `rowsDeleted` both
     0: note its counts and go on. `LOADING`: call again. `FAILED`, any refusal, or a `SUCCEEDED` that replaced or
     deleted any row: stop loading. Load no further table, `pm_meta` above all, so the app keeps the day it had, and
     report the table and its counts. The tables loaded before it keep their new rows.
5. **Report.** One short message: the day and `built_at`, each table's rows added (and, from the job's log, how many
   were new, changed and removed keys), the markets newly scored, the tables with nothing to add, anything refused or
   not loaded and why, any step under `steps_failed` in `load_plan.json` (its tables wait for the next run; the
   settled step's log says how far it got), and the job's time from the log's last line.

## What it can and cannot do

- A run only adds rows. Every versioned row it writes has a key no stored row has (the table's key and this run's
  `built_at`); every scored row is a market settled after the newest stored one. A load that reports a row replaced
  or deleted stops the run's loads. A key that leaves a table gets a row with `removed` true, and the pages stop
  showing it. A rerun of a day adds only what changed since the last run, stamped later; a run whose `built_at` is not
  newer than every stored one is refused (exit 7).
- A market whose settlement the venue corrects after it was scored keeps its first score until a person's full
  rebuild, which also compacts the versioned tables to one row per key.
- The trust page's method comparison, the midterms, the business and strange-trading pages, the past Fed meetings and
  the economic releases change only with a person's full rebuild. The tracked questions change only when a person
  merges the weekly pick's proposal.
- The first keyed load of each table and the schedule are a person's. The preflight's read-back query answers only
  when every table the package names exists.

## What must never happen

- A load after a job that did not exit 0, or a load of `pm_meta` before the other tables.
- A replace or delete of any table, a load into any table the plan does not name, or a file the plan did not list.
- A question to a person: decide and say what you assumed.
