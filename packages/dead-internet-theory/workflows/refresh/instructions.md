# Refresh

Bring the dead-internet-theory app up to date by adding one new run of its tables to the `community` database. You run on a
schedule with nobody watching and nothing saved from an earlier run: do not ask questions; decide, and say what you
assumed.

Follow the `dead-internet-theory-refresh` skill, in order:

1. Start the job with a deadline of 30 minutes, say its id and deadline, and end the step.
2. When the job ends, read its log. Load only after exit 0.
3. Load every entry of `load_plan.json` with `load_database_table`, in the plan's order, `live.refresh_runs` last. Every
   row is new to its table; if a load fails, is refused, or reports any row replaced or deleted, load nothing after
   it.
4. Open the report with one line: loaded a new run, or loaded nothing and why. Then the run's `built_at`, what the
   data now runs through, the rows added per table, anything refused or not loaded and why, and the job's time. Give
   causes in the log's own words; never guess one it does not name.

A run that stops before `live.refresh_runs` changes nothing a reader sees: the app keeps showing the last finished
run. Never change a file of the package, publish, or open a pull request.
