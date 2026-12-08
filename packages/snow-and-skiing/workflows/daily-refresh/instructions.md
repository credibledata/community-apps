# Daily refresh

Bring the Snowline model's daily input tables up to today by appending rows to the `community` database; Credible
rebuilds the app's pages from them on the package's schedule. You run on a schedule
with nobody watching and nothing saved from an earlier run: do not ask questions; decide, and say what you assumed.

Follow the `snow-refresh` skill, in order:

1. Run the preflight. If any check fails, stop there and report the failing checks. Nothing has been spent.
2. Start the job for the day with a deadline of 60 minutes, say its id and deadline, and end the step.
3. When the job ends, read its log. Load only after exit 0.
4. Append every entry of `load_plan.json` with `load_database_table`, in the plan's order, `snow_run` last, each as
   `snow_and_skiing.<name>` in `community` by its key. Every row is new to the table; if a load fails, is refused, or
   reports any row replaced or deleted, load nothing after it.
5. Report the day and `built_at`, the rows added per table, the tables with nothing to add, anything refused or not
   loaded, and the job's time.

The day is the run's start date in UTC, unless the run's message names one as `YYYY-MM-DD`. A rerun of a day is safe:
it adds only the rows that changed since the last run, stamped later, and never changes a stored row. A day older
than the stored one is refused (exit 7): report it and load nothing.
