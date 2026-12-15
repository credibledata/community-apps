---
name: dead-internet-theory-refresh
description: Use when running the dead-internet-theory app's refresh on the agent computer, or checking a run of it.
---

# Running the refresh

It refreshes the app's Wikimedia page views and edits (52 Wikipedias, Wikidata, Commons and all projects), the monthly views of the English "Dead Internet theory" article, and Stack Overflow questions per month, from the Wikimedia Analytics API and the Stack Exchange API. After a run, the headline's bot share, the views and edits by people and "Data through" move to the newest whole month.

Every run fetches the sources again, rebuilds each of the app's refreshed tables whole, stamps every row with the
run's `built_at`, and adds them to the `community` database. No stored row ever changes. The app's model shows the
newest run that has a row in `live.refresh_runs`, which is loaded last. It runs unattended: decide, and say what you
assumed; never ask.

## Where things are

- This skill's files: `assets/refresh_job.sh` and `assets/load_plan.py`. The job copies the package's own
  `pipeline/` into its directory and runs `pipeline/refresh.sh` there.
- Read them from the package mount, `/workspace/siblings/dead-internet-theory/skill_sets/refresh/dead-internet-theory-refresh/`. Never write
  under `/workspace/siblings`: a write there discards the computer.
- The job works only in its own directory, `/workspace/jobs/<id>/work`, and keeps nothing between runs.

## Steps

1. **Start the job.** `start_job` with the command
   `bash /workspace/siblings/dead-internet-theory/skill_sets/refresh/dead-internet-theory-refresh/assets/refresh_job.sh` and a deadline of
   30 minutes. A run takes about 8 minutes. Say the job's id and deadline, then end the step: the run wakes when the job
   exits. Do not poll.
2. **Read the outcome.** Read the job's log. Exit 0 means the files and `load_plan.json` are written. Exit 2 is a
   refused start; 5 a failed refresh, which the log's last lines name (a source that did not answer, a script that
   stopped); 6 a file that failed its check, such as a table with too few rows because a source answered empty or
   short. On any exit but 0, load nothing and report the log's last lines.
3. **Load, in the plan's order.** Read `/workspace/jobs/<id>/work/load_plan.json`. Take each entry of `loads` in
   order; `live.refresh_runs` is last.
   - Call `load_database_table` on the `credible_modeling` server with `environment` set to the environment this run
     is in, and the entry's `database`, `table`, `key` and `files` exactly as the plan gives them. Do not recompute
     the digests: the plan's come from the files.
   - It answers `PENDING_UPLOAD` with one `curl`: run it from the entry's `dir`.
   - Call `load_database_table` again with the same arguments. `SUCCEEDED` with `rowsReplaced` and `rowsDeleted` both
     0: note its counts and go on. `LOADING`: call again. `FAILED`, any refusal, or a `SUCCEEDED` that replaced or
     deleted any row: stop loading. Load no further table, `live.refresh_runs` above all, so the app keeps the run
     it had, and report the table and its counts.
4. **Report.** Open with one line that says how it went: "Loaded a new run." or "Loaded nothing: <the reason>.", so
   a reader of the run list sees a failed run without opening it. Then the run's `built_at`, what the data now runs
   through (the plan's `data_through`), each table's rows added, anything refused or not loaded and why, and the job's
   time from the log's last line. Give a cause in the log's own words: the source, and the error it printed. Do not
   add a cause the log does not name; say that the reason beyond that line is not known.

## What it can and cannot do

- A run only adds rows. Every row carries this run's `built_at`, so no stored row shares its key; a load that
  reports a row replaced or deleted stops the run's loads.
- A run that stops before `live.refresh_runs` is not shown: the app keeps the last finished run, and the next
  scheduled run starts again from the sources.
- Loaded once, changed only by a revisit: the reported vendor and platform figures (`dead_internet_theory__reported_v2`), the trend tables built from them, the project list (`__projects`), PubMed counts (`__pubmed`, yearly) and GH Archive samples (`__gharchive`, stopped at December 2025).

## What must never happen

- A load after a job that did not exit 0, or a load of `live.refresh_runs` before every other table of the plan.
- A replace or delete of any table, a load into a table the plan does not name, or a file the plan did not list.
- A change to any file of the package, a publish, or a pull request.
- A question to a person: decide and say what you assumed.
