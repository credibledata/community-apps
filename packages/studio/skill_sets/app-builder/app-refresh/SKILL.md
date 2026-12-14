---
name: app-refresh
description: Give a community app a refresh of its own when its source keeps publishing and its headline goes stale - run-dated tables the scheduled run can add to, a model that reads the newest finished run, and a `refresh` workflow and skill set written into the app's package. Use while planning any app, to decide whether it needs one, and when building or revisiting an app that does.
---

# App refresh

**Only in a data app's own package** (a root `publisher.json` that declares no `skillSets`, `workflows` or `agents`, or only the `refresh` set and workflow this skill writes); anywhere else, do nothing and say so.

An app is posted once and read for weeks. When its source moves on, its headline, its numbers and the post that
sent the reader there are all wrong, and nobody is told. An app whose data moves carries its own refresh: a
workflow in its package that a schedule runs on the agent computer, with no person and no pull request.

## Decide in the plan

Write one line in the plan (`data-app-explorer`, "Plan the app"): **Refresh:** the cadence and why, or "none" and
why.

- **It needs one** when the source publishes again on a known rhythm (a game week, a weekly release, a monthly
  report) and the headline or the lead chart is about the latest period. Give the source's own timetable and the
  hour, in UTC, by which a new period is reliably out.
- **It needs none** when the data is a finished record (a past season, a census year, an archive), or the next
  release is more than three months away: the monthly revisit covers that. A workflow nobody needs is clutter, and
  each one spends tables in a shared database.

## What a refresh can and cannot do

The scheduled run has no person and no draft. That fixes the design:

- **It cannot change the package.** No file edit, no publish, no pull request. So nothing in the package may hold
  data or a date: every sentence, the headline and "Data through" are built from rows, as `data-app-explorer`
  already asks. A typed number is now a wrong number within the week.
- **It can only add rows, and only to a keyed table.** A table made with `create_database_table` is one file and
  takes no more rows. `load_database_table` adds rows to a keyed table by its key, and a run that would change a
  stored row is refused. So every row carries its run's `built_at`, the key ends in `built_at`, and each run
  writes its tables whole.
- **Keyed tables live in the `live` area of the `community` database,** named `live.<package>__<table>`, the
  package's hyphens as underscores. The area exists; a run cannot make another.
- **A run that stops halfway must not show.** Each run adds its own row to `live.refresh_runs` last, and the
  model reads only the newest run named there.
- **Only a person can schedule a workflow.** You write the workflow and say when it should run; the pull
  request's reviewer switches it on.

## What is refreshed, and what is not

List the app's tables in two groups, in the plan and later in the README:

- **Refreshed**: every table a new period changes, and every table computed from one (odds, ranks, totals). Each is
  written whole by every run. Keep each under 200,000 rows a run; the check refuses more. Work out rows a run times
  runs a year and say it in the README.
- **Loaded once**: a table that does not change with a new period (the teams, the places, a boundary file, the
  finished past). It stays a plain table from `create_database_table`, as `data-fetch` says.

A refreshed table too large to write whole every run needs versioned rows, where a run adds only what changed.
`packages/snow-and-skiing` in this repository does that, and this skill does not cover it: build the app without
a refresh, and say first in the hand-over that it needs one a person designs.

## When a source fails

A run here is whole or nothing: when any fetch fails, nothing loads and the app keeps its last finished run. That is
safe, and it makes the refresh as reliable as its least reliable source, so:

- **Refresh only from the sources the refreshed tables cannot do without.** A source that adds context (a lookup, a
  boundary, a label) is loaded once. Two sources at most. A refresh that needs more must hold a failed source on its
  own and load the rest, which this skill does not cover (`packages/snow-and-skiing` does it): build the app without
  a refresh and say first in the hand-over that it needs one a person designs.
- **Leave the network to the fetch.** Do not test a source's host before the job: `refresh.sh`'s own fetch, with
  retries, is the test, and a separate check can stop every run over something the fetch would get past.
- **Know which certificates the agent computer trusts.** It points `SSL_CERT_FILE`, `REQUESTS_CA_BUNDLE`,
  `CURL_CA_BUNDLE` and the other CA variables at its own bundle: the sandbox image's system roots and the sandbox
  proxy's CA. Python's `ssl`, `requests` (which reads `REQUESTS_CA_BUNDLE` before its own `certifi`) and `curl` use
  it. A source whose certificate chains to a root newer than that image fails in all of them. Snowline's
  BC source did, from December 2026, on a SwissSign root Mozilla added in July 2025. A job that installs a pinned
  `certifi` can join its roots to that bundle, as `packages/snow-and-skiing`'s `daily_job.sh` does. Otherwise, name
  the certificate error as the cause and do not work around it.
- **The log's last lines name what failed:** the source and the error's own words (the host, and the HTTP status,
  timeout or certificate message), not only "a fetch failed". The run reports those words as the cause, and nothing
  more.

## Build it

1. **One entry point, `pipeline/refresh.sh <out>`.** It fetches every source afresh into a directory of its own
   making, runs the shaping scripts, and writes into `<out>` one Parquet file per refreshed table and
   `manifest.json`. `BUILT_AT` is in the environment: the run's start in UTC, such as `2026-12-15T15:00:03`. Every
   row of every file carries it as `built_at`, a timestamp, written `timestamp '<BUILT_AT>'` in DuckDB.

   ```json
   {"built_at": "2026-12-15T15:00:03", "data_through": "week 14",
    "tables": [{"table": "team_odds", "file": "team_odds.parquet", "key": ["team", "built_at"],
                "min_rows": 32, "max_rows": 32}]}
   ```

   - `key`: the columns that name one row, then `built_at`.
   - `min_rows` and `max_rows`: what a good run writes. They are the guard against a source that answers empty or
     short, which would otherwise blank the live app, so set them from what the table must hold (32 teams, at
     least 250 games), never 1 and a large number.
   - `data_through`: the newest period in the data, in the reader's words, read from the data.
   - The script stops with a non-zero status and a plain last line when a fetch fails or a check of its own does:
     the source and, just above it, the error it printed (see "When a source fails").
     It needs no key or secret, takes no argument but `<out>`, and reads nothing an earlier run left.
2. **Copy the job and write the app's own skill and brief.** The studio is mounted beside the app:

   ```sh
   T=$(ls -d /workspace/siblings/*/templates/refresh | head -1)
   test -d "$T" || { echo "No refresh templates under /workspace/siblings: stop, and say so in the hand-over."; exit 1; }
   P=$(python3 -c "import json; print(json.load(open('publisher.json'))['name'])")
   mkdir -p skill_sets/refresh/$P-refresh/assets workflows/refresh
   cp "$T"/refresh_job.sh "$T"/load_plan.py skill_sets/refresh/$P-refresh/assets/
   [ -e skill_sets/refresh/$P-refresh/SKILL.md ] || cp "$T"/refresh-skill.md skill_sets/refresh/$P-refresh/SKILL.md
   [ -e workflows/refresh/instructions.md ] || cp "$T"/instructions.md workflows/refresh/instructions.md
   ```

   In both Markdown files replace `PACKAGE` with the package's name and `JOB_MINUTES` with three times the job's
   measured time, at least 15. In the skill, write `WHAT_IT_REFRESHES` (two or three sentences: the tables, the
   sources, what a reader sees change), `USUAL_TIME` ("A run takes about 4 minutes.") and
   `TABLES_NOT_REFRESHED` (the tables loaded once, which only a revisit changes). Never edit the two scripts: a
   revisit copies them again.
3. **Declare them in `publisher.json`,** keeping `name`, `version` and `description` as they are:

   ```json
   "skillSets": {
     "refresh": { "path": "skill_sets/refresh", "description": "How to run this app's refresh on the agent computer." }
   },
   "workflows": {
     "refresh": {
       "description": "Adds a new run of the app's tables from its public sources, so its numbers follow the latest week.",
       "instructions": "workflows/refresh/instructions.md",
       "skillSets": ["refresh"],
       "x-schedule": "0 15 * * 2",
       "x-schedule-why": "Tuesdays 15:00 UTC: Monday night's game is in the source by Tuesday morning US time.",
       "x-job-minutes": 15
     }
   }
   ```

   `x-schedule` is a five-field cron in UTC. Publisher ignores the `x-` keys; the alert that says the app is live
   reads them and asks a person to schedule the workflow. Any other key refuses the workflow.
4. **The first run is the build's.** Make the first load with the same job, so the path a schedule will take has
   run once:

   ```sh
   mkdir -p /tmp/refresh-run && cd /tmp/refresh-run && bash "$OLDPWD"/skill_sets/refresh/$P-refresh/assets/refresh_job.sh
   ```

   On exit 0, load each entry of `/tmp/refresh-run/load_plan.json` with `load_database_table`, in order, exactly
   as the app's own skill says, `live.refresh_runs` last. The first load of a table makes it, with the plan's key.
   Load once the shape is final: a keyed table's key and columns are fixed when it is made.

   If the first `load_database_table` is refused because the table or its area cannot be made from here, stop.
   Load the tables plain with `create_database_table` as `data-fetch` says, build the app without a refresh,
   remove the `refresh` set and workflow, and say first in the hand-over that the refresh was refused, with the
   refusal's words.
5. **The model reads the newest finished run.** A refreshed table is never read bare:

   ```malloy
   // The newest finished run. A refresh adds its row to live.refresh_runs last, so a run that stopped halfway is
   // never read.
   source: newest_run is community.table('live.refresh_runs') -> {
     where: package = 'nfl-playoff-race'
     aggregate: built_at is max(built_at)
   }

   source: teams is community.table('live.nfl_playoff_race__team_odds') extend {
     join_cross: run is newest_run
   } -> { where: built_at = run.built_at; select: * } extend {
     primary_key: team
     // dimensions, measures and views as on any source
   }
   ```

   Every refreshed table gets the same three lines, so all of them move to a new run together. The filter sits in
   the query stage, not in the `extend`. A table loaded once is read as before.
6. **Every run is kept, so the app can show how a number moved.** The rows of earlier runs stay in the table.
   When the story has a past (a chance week by week, a rank over a season), read them:

   ```malloy
   source: finished_runs is community.table('live.refresh_runs') -> {
     where: package = 'nfl-playoff-race'
     select: built_at, data_through
   }

   source: team_history is community.table('live.nfl_playoff_race__team_odds') extend {
     join_one: run is finished_runs on built_at = run.built_at
   } -> { where: run.built_at is not null; select: *, data_through is run.data_through } extend {
     // one row per team and finished run; label a run by data_through, never by built_at
   }
   ```

   A history made only of the runs since the build starts thin. When the past can be computed (the same odds as of
   each earlier week), the first run's `refresh.sh` writes those rows too, in a table of their own keyed by the
   period.
7. **The app dates itself from the data.** "Data through" in the header and every "this week" on the first screen
   come from a view over the refreshed tables. The headline is written from rows for whatever the newest period
   is: after a refresh it names a different game, team or week, and must still be true and still read well. Read
   it for two different periods before hand-over (the history table has them).
8. **The README gets `## Refresh`:** the cadence and why, each refreshed table with its key and rows a run, the
   tables loaded once, what the job fetches, and how to run it by hand (the two commands of step 4).

## Check it

- The job runs clean a second time from an empty directory, and its plan names the same tables with row counts
  inside their bounds. Do not load the second run.
- `run: newest_run -> { select: built_at }` answers the first run's `built_at`, and each refreshed source's row
  count is the plan's.
- Make a file wrong and see the job refuse it: point `min_rows` above what the table holds, run the job, and read
  exit 6 and its line. Put the bound back.
- The package's load warnings name no `workflow-not-served` or `skill-set-not-served`.
- No number, date, week or name of a period is typed anywhere in `public/`: search for the newest period's own
  words (`grep -rn "week 14" public/`) and find none.

## In the hand-over and the pull request

Say first, with the app's headline: that the app refreshes itself, on what schedule and why; that the schedule is
not on yet and a person switches it on from the workflow's page in Credible after the merge; each refreshed table
with its rows a run; and what a reader sees change after a run.
