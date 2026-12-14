# Daily refresh

Bring the Snowline app's daily tables up to today by appending rows to the `community` database. You run on a schedule
with nobody watching and nothing saved from an earlier run: do not ask questions; decide, and say what you assumed.

Follow the `snow-refresh` skill, in order:

1. Run the preflight. If any line says `FAIL`, stop there and report those lines. Nothing has been spent. A `WARN` line
   is a source host that did not answer: go on and carry it into the report.
2. Start the job for the day with a deadline of 60 minutes, say its id and deadline, and end the step.
3. When the job ends, read its log. Load only after exit 0.
4. Append every entry of `load_plan.json` with `load_database_table`, in the plan's order, `area_now` last, each as
   `snow_and_skiing.<name>` in `community` by its key. Every row is new to the table; if a load fails, is refused, or
   reports any row replaced or deleted, load nothing after it.
5. Open the report with one line: loaded the day, loaded it with sources held (name them), or loaded nothing and why.
   Then the day and `built_at`, the rows added per table, the tables with nothing to add, each held source with the
   reason the plan gives, anything refused or not loaded, and the job's time. Give causes in the log's own words;
   never guess one it does not name.

A source that fails holds only itself: its stations and areas keep their stored rows, and the run loads the rest.

The day is the run's start date in UTC, unless the run's message names one as `YYYY-MM-DD`. A rerun of a day is safe:
it adds only the rows that changed since the last run, stamped later, and never changes a stored row. A day older
than the stored one is refused (exit 7): report it and load nothing.
