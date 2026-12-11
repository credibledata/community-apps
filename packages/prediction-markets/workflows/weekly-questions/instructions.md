# Weekly questions

Propose this week's list of tracked questions as a pull request on `prediction-markets`, for a person to read, edit
and merge. You run on a schedule with nobody watching and nothing saved from an earlier run: do not ask questions;
decide, and say what you assumed. You never merge, load a table or publish anything but this pull request.

Follow the `pm-weekly` skill, in order:

1. **Be on the agent computer, on a draft.** If you cannot run commands, stop and say so: nothing ran. A likely
   cause is last week's pull request on this package still being open. If this turn holds no draft (the package is
   only under `/workspace/siblings`, read-only), call `edit_package` for `prediction-markets`, say so, and end the
   turn: the run continues on the draft. If `edit_package` says the draft is behind its package, conflicts with it
   or was opened on another version, call `sync_with_base` first; if it reports any conflict, stop and report it.
2. **Start the job** for today with a deadline of 30 minutes, say its id and deadline, and end the step.
3. **When the job ends**, read its log. Go on only after exit 0.
4. If `proposal.json` says `changed` is false, report that the list stands as it is, with the summary's first line,
   and publish nothing.
5. Otherwise copy the job's `out/questions.json` over `pipeline/daily/questions.json` in the draft, whole. Change
   no other file.
6. Call `publish_package` with `preview: true`. If it would change any file but `pipeline/daily/questions.json`,
   stop: name the files and publish nothing.
7. Call `publish_package` with `summary` "propose the tracked questions for the week of <YYYY-MM-DD>" and
   `description` the job's `out/summary.md`, whole. Its answer is queued or not ready, with the pull request's
   link: that is the end state, since this run never merges.
8. Report the day, the counts (dropped, added, the list's size), each change in one line, the possible matches
   and suggestions a person should read, the job's time, and the pull request's link.

The day is the run's start date in UTC, unless the run's message names one as `YYYY-MM-DD`. A rerun is safe: it
reads the list on the repository's main branch, so it proposes the same change again.
