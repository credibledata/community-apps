---
name: pm-weekly
description: Use when running the prediction-markets package's weekly pick of tracked questions on the agent computer, or reading a run's proposal or pull request.
---

# Running the weekly pick

Once a week the app's list of tracked questions, `pipeline/daily/questions.json`, is checked against the venues. A
job drops the questions that closed or settled, adds the open questions with the most money traded, matches each
new one across Kalshi, Polymarket and Manifold by a stated rule, and writes the proposed list with a plain summary.
The run copies the list into the package's draft and opens a pull request; a person reads it, fixes what the rule
could not know, and merges. Merging publishes the package, and the daily refresh tracks the new list from its next
run. It runs unattended: decide, and say what you assumed; never ask.

## Where things are

- This skill's files: `assets/box/` holds the job and its preflight. The job copies `pipeline/weekly/pick.py` from
  the package into its own directory and runs it there with the standard library; nothing is installed.
- The draft's checkout is `/workspace/checkout`, the package root (it holds `publisher.json`, named
  `prediction-markets`). The skill's files are under it at `skill_sets/refresh/pm-weekly/`.
- The job works only in its own directory, `/workspace/jobs/<id>/work`, and keeps nothing between runs. It reads
  the list on the repository's main branch, not the draft's copy, so a draft left from an earlier run cannot skew it.

## Steps

1. **On a draft.** A run that starts with no draft calls `edit_package` for `prediction-markets` and ends the turn;
   the next turn holds the draft at `/workspace/checkout`. A draft that is behind or conflicts is synced with
   `sync_with_base` first; a conflict stops the run.
2. **Start the job.** `start_job` with the command
   `bash /workspace/checkout/skill_sets/refresh/pm-weekly/assets/box/weekly_job.sh <YYYY-MM-DD>` and a deadline
   of 30 minutes. The day is today in UTC unless the run's message names one. A cold run on 2026-12-10 took about 2.5
   minutes on a laptop, most of it the Kalshi listing at one request a second; the deadline leaves room for slow
   venues. Say the job's id and deadline, then end the step: the run wakes when the job exits. Do not poll.
3. **Read the outcome.** Read the job's log. Exit 0 means `out/` holds `questions.json`, `summary.md` and
   `proposal.json`. Exit 2 is a refused start; 3 the preflight, whose `FAIL` lines you report (a venue or GitHub
   did not answer); 5 a failed pick, which the log's last lines name; 6 a proposal that failed its own check (it
   would have changed a kept question, repeated a slug or an id, or missed a field). On any exit but 0, change
   nothing in the draft.
4. **Nothing changed.** When `proposal.json` has `changed` false, report that and publish nothing.
5. **Write the list.** Copy `/workspace/jobs/<id>/work/out/questions.json` over
   `/workspace/checkout/pipeline/daily/questions.json`. It is the whole list, not a patch. Change no other file.
6. **Check the draft.** `publish_package` with `preview: true`. The files it would change must be
   `pipeline/daily/questions.json` alone; anything else means the draft carries other edits, so stop and name them.
7. **Open the pull request.** `publish_package` with `summary` "propose the tracked questions for the week of
   <YYYY-MM-DD>" (the pull request's title) and `description` the whole of `out/summary.md` (its body). The answer
   is queued or not ready, with the link. An unattended run does not merge: that is the person's step.
8. **Report.** The day; the counts; one line per change with its numbers; the possible matches and suggestions the
   summary lists for a person; the job's time from the log's last line; the pull request's link.

## The rule, in short

`pipeline/weekly/pick.py`'s docstring is the rule; this is its gist.

- **Drop** a question when none of its real-money venues is open: every Kalshi market closed or settled, the
  Polymarket event closed. Manifold is play money and keeps nothing on the list by itself.
- **Keep** every other question as it is. Volume never drops a question.
- **Add** at most 5 a week, and never past 45 on the list, from the open Kalshi and Polymarket events with the most
  money traded in the last 7 days that traded in the last day and stay open two more weeks. The week's figure:
  Polymarket's event field `volume1wk`; Kalshi has none, so the job sums `volume_fp` over the event's daily
  candlesticks for the last 7 days, for the 60 eligible Kalshi events busiest in the last 24 hours. Never a single sports game, short-dated
  crypto, a combo or a mention market, nor an event a kept question covers: its own event, or the
  high-confidence match the rule writes for it on the other real-money venue. Resembling a kept question covers
  nothing.
- **Match** across venues on the titles' rarer words and the outcomes both venues name, refused outright when the
  years, months, countries, leagues or the kind of thing asked differ. Only a high-confidence match is written; a
  medium one is listed for a person. A matched venue gets "close", or "partial" when one venue lists many outcomes
  and the other one: the rule never writes "same" for a matched venue.
- **Never** change a kept question's ids or verdicts, "different" included. A confident match for a venue a person
  left empty is listed as a suggestion, not written.

## What a person does with the pull request

For each added question: read each venue's rules, set the verdicts ("same" where they settle alike), reword the
title, check the category and the GDELT query, add Wikipedia articles, and write `rules_note` in place of the rule's:
plain sentences, the first saying what the question is and what settles it (the question page shows it under the
title), the rest saying how the venues differ.
Read the possible matches and suggestions. Then merge, or close to keep the list as it is.

## What must never happen

- A change to any file but `pipeline/daily/questions.json`, or a hand-edited list: the job's file goes in whole.
- A merge, a table load, a publish other than the pull request, or a question to a person.
- A write under `/workspace/siblings`: it discards the agent computer.
