# The reader

Who every card is written for, what each card owes them, and how to check it. The frame's `tile()` carries the
parts (`reference/app-frame.md`); this says what goes in them.

The reader opened the app from a post, on a phone, knowing nothing but the post. They do not read charts for a
living and may never have heard the subject's words. They are not slow: they are new. That is no reason for a
simpler chart. Keep the form the finding deserves (a dumbbell, a heatmap, a slope) and teach it where it stands.

They ask five things, in this order. The front of a card answers the first three without a click; the info mark
turns it over to all five.

1. What am I looking at?
2. How do I read it?
3. What do these words mean?
4. So what?
5. Can I trust it?

## The front

- **The title is the reader's question or its answer, in their words.** Never the name of a statistic, a chart or
  a table. Not "Seed distribution" but "Which seed each team gets". Not "Odds and status" but "Who is in, and who
  needs help". Not "Complaints by borough, normalized" but "Where people complain most, for their size".
- **"Read it like this" (`read`).** One real mark, read aloud from the rows, under the chart. It says what one mark
  is, what bigger, darker or further right means, and one named mark's number in a unit a person can picture:

  > Each bar is one game, and a longer bar means more rides on it. **Giants at Seahawks** is worth **0.88** playoff
  > spots: close to one whole place in the playoffs changing hands on the result.

  Name the mark by the label drawn on the chart, so the reader can find it. Pick the mark that teaches: the one
  the headline names, the longest, or the one nearest the middle when the lesson is how to judge a value. A chart
  with two sides says both, by name ("bars to the right gain if the Seahawks win, bars to the left if the Giants
  do"). One or two sentences, at most about forty words. It is built from the rows like every sentence, with the
  mark and its number in bold, and a scope that leaves no mark to read leaves the line empty.
- **Units a person can picture.**
  - A chance or a share is a count: `C.outOf(v)` writes "57 in 100", and `C.chanceWord(v)` adds how to judge it
    ("a bit better than a coin flip") where the reader must. A bare "57%" is read as "they will make it". An axis
    may stay in percent; the sentences count.
  - A gap between two percentages gives both ends ("from 30 in 100 to 57 in 100"). If the chart labels the gap
    itself, the label is "points", and the card says what a point is in `terms`.
  - A unit the app made up (a score, an index, "playoff spots that swing") says what 1 of it is, in `read` and in
    `terms`. A number nobody can picture is not a finding yet.
  - A large number gets a scale the reader owns: per person, per day, one home in every twelve.
- **The reader's names, not the data's.** An outcome, a group or a period is named as the reader would say it: "if
  the Seahawks win", never "if the home team wins"; "a year earlier", never "the prior period"; "homes built
  before 1980", never "cohort A". A colour is never named alone ("blue"): the words say what it stands for. Once
  the reader is on an entity's page, sentences speak of it by name.
- **Every tooltip is a sentence (`say`).** A hover or a tap answers "what is this one?" in words, with its subject
  and its unit, not a name over a number. Not "SEA / +27 pts" but "Seattle Seahawks: in the playoffs 57 in 100
  times if the Seahawks win this game, 30 in 100 if the Giants do." `say(lines, d, results)` gets what the tooltip
  would have listed (the mark's name first, then its values as text), the mark's own record, and the card's rows;
  it returns the sentence. The line that says what a click does stays under it.
- **Every word they may not know is replaced or explained (`terms`).** Two kinds:
  - the subject's own words (a seed, a bye, a wild card, a watershed, a ZIP code against a neighbourhood);
  - words from statistics (median, per capita, index, percentage points, simulation, seasonally adjusted).

  Replace a word when a plain one says the same ("typical" will not do for median; "the middle one, when they are
  lined up" will). Otherwise define it once in `TERMS` in `scope.js` and list it in each card that uses it:
  `terms: ['Seed', 'Bye']`, or a pair for a meaning only this card needs. A meaning is one or two sentences someone
  could repeat to a friend, with a small worked example where it helps ("from 30 in 100 to 57 in 100 is 27
  points"). It is typed, so it holds no number a refresh would change. About the data lists them all.

## The back

The info mark opens the card's explanation. The frame builds it from the card's own fields, in the order the
reader asks:

| Part | From | What to write |
|---|---|---|
| How to read it | `read`, then `sub` | As above. `sub` adds what clicking does. |
| What the words mean | `terms` | As above. |
| Why it matters | `matters` | One sentence on what the reader can notice, decide or do with this, not the finding again: "It tells you which game to watch even when your own team is not playing in it." A string, or `(results) => sentence` when it names a row. |
| What it can't tell you | `method` | The card's limits in the reader's terms: "A complaint is a report, not a rat: one rat can draw many." What was left out and why still goes here. |
| Where the numbers come from | `SOURCES` in `scope.js`, the data's date, the filters set | Written by the frame. A card on another source gives its own `source`. |
| For the curious | `explain`, the queries, their rows, a CSV | Folded. Each `explain` line still says what its query counts: this is where a reader who checks a number finds it. |

Inside Credible, "Ask Credible about this" follows.

## The lead chart

It is the first chart a stranger sees, so it needs its reading line most, and the first screen is short. Keep its
`read` to one sentence that fits three lines at 390 px, and trim the chart's rows or height until the headline
check passes at both sizes. The frame shows the lead chart's `method` only on its back, to leave the line room.

## Check it

- **The interaction check** (`check_interactions.mjs`) prints a `FIND` for a chart with no "Read it like this"
  line, a tooltip that is not a sentence, a statistics word on a card's front with no meaning in its `terms`, a
  term a card names that `TERMS` does not hold, and an info mark that does not open on how to read the card. It
  tests the tooltip only on a chart with a mark to click.
- **The headline check** (`?check=1#/`) fails when the lead chart has no reading line, and tests the numbers in it
  against the card's rows.
- **The cold read.** Neither check knows the subject's words or whether a unit can be pictured. After the final
  shots, a reader who has not seen the code answers four questions for every chart card, from the shots alone:

  1. In one sentence, what does this card say?
  2. Pick one mark. What does it stand for, and what is its number, with its unit?
  3. Which words on it would you have to guess at?
  4. What would you look at or do next?

  When a tool to start another agent is offered to you, give that agent only the final phone shots and these
  questions, with nothing about the app, the data or what you expect. Otherwise do it yourself: open the shots,
  not the code, and write the answers before you look at any row. Then compare each answer with the card's rows
  and fields. A wrong answer to 1 or 2, any word under 3 that `terms` does not give, or a 4 the card does not
  lead to, is the card's fault: fix the card and shoot it again. The hand-over says who read cold, and lists each
  card that was changed because of it.
