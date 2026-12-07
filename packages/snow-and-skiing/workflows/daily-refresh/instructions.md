# Daily refresh

Bring the Snowline app's daily tables up to today and merge them into the `community` database. You run on a schedule
with nobody watching and nothing saved from an earlier run: do not ask questions; decide, and say what you assumed.

Follow the `snow-refresh` skill, in order:

1. Run the preflight. If any check fails, stop there and report the failing checks. Nothing has been spent.
2. Start the job for the day with a deadline of 60 minutes, say its id and deadline, and end the step.
3. When the job ends, read its log. Load only after exit 0.
4. Merge every entry of `load_plan.json` with `load_database_table`, in the plan's order, `area_now` last, each as
   `snow_and_skiing.<name>` in `community` by its key. If one fails or is refused, load nothing after it.
5. Report the day, the rows per table (inserted, replaced, unchanged), anything refused or not loaded, and the job's
   time.

The day is the run's start date in UTC, unless the run's message names one as `YYYY-MM-DD`. A rerun of a day is safe:
its rows have the same keys and replace the same rows.
