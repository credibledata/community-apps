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

  A title is a promise the reader can check. Someone who sees the title and nothing else can say what is under
  it. A title that would fit another chart or another app as it stands has promised nothing: "State by state",
  "Counties at the top", "Explore the country". Nor has one that leans on a word the page has not given yet:
  "Its year, month by month", "How it fits what you asked for". Name the subject and say the thing: "Boulder
  County's weather, month by month", "The hottest counties in July".
- **An explanation under the chart (`read`), where the chart needs one.** A bar chart, a line chart and a plain
  table need none: a reader knows them, and "Each bar is ..." under every chart is the surest sign that nobody
  wrote the page. Those get their finding and nothing else. Give a `read` to a form a newcomer may not know (a
  dumbbell, a heatmap, a slope, arrows, the colours of a map, a chart the app draws itself), and to a plain chart
  that shows something a reader would get wrong, such as a score. Then it is one or two plain sentences, with no
  label in front of them, that tell a newcomer how to read this chart by reading one real mark from the rows:

  > Teams on the right want the Seahawks to win. Teams on the left want the Giants. The **Rams** aren't even
  > playing, but a Giants win lifts their playoff chance by **12 in 100**.

  Name the mark by the label drawn on the chart, so the reader can find it. Pick the mark that teaches, which is
  almost never the top row: the one nearest an even chance or the middle of the range, where the number takes some
  judging; a mark the reader would not expect to matter (a team that is not playing, a place far from the story);
  the step where a line moved most. The top row is the finding's. **The explanation never names the mark the
  finding names**: one teaches the chart, the other says what it shows, and a card that says the same thing twice
  has taught nothing. It is built from the rows like every sentence, with the mark and its number in bold, and a
  scope that leaves no mark to read leaves the line empty. How to write it is "Say it plainly", below.
- **Units a person can picture.**
  - A chance or a share is a count: `C.outOf(v)` writes "57 in 100", and `C.chanceWord(v)` adds how to judge it
    ("a bit better than a coin flip") where the reader must. A bare "57%" is read as "they will make it". An axis
    may stay in percent; the sentences count.
  - A gap between two percentages gives both ends ("from 30 in 100 to 57 in 100"). If the chart labels the gap
    itself, the label is "points", and the card says what a point is in `terms`.
  - A unit the app made up (a score, an index, "playoff spots that swing") says what 1 of it is, in `read` and in
    `terms`. A number nobody can picture is not a finding yet.
  - A large number gets a scale the reader owns: per person, per day, one home in every twelve.
  - A score is not the thing it scores. A bar named "Muggy summers" at 100 reads as a very muggy place, when it
    means the place fits the reader fully. Name the bar for the wish ("Summers that are not sticky"), and say in
    the `read` that longer means a better fit, not more of the thing.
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

  A word the app coined for itself ("the middle county") is a word they do not know either, and a meaning behind
  the info mark does not rescue it when the word sits in a legend or a sentence on the front. Use the everyday
  word ("the typical county"), and say what it is where it first appears: "Half of all counties sit above it and
  half below."

## The back

The info mark opens the card's explanation. The frame builds it from the card's own fields, in the order the
reader asks:

| Part | From | What to write |
|---|---|---|
| How to read it | `read`, then `sub` | As above. `sub` adds what clicking does. |
| What the words mean | `terms` | As above. |
| Why it matters | `matters` | One sentence on what the reader can notice, decide or do with this, not the finding again: "It tells you which game to watch even when your own team is not playing in it." A string, or `(results) => sentence` when it names a row. |
| What it can't tell you | `method`, `limits` | The card's limits in the reader's terms: "A complaint is a report, not a rat: one rat can draw many." What was left out and why still goes here. The frame also shows `method` under the chart, so give it only to a limit that changes what the reader should conclude ("Moves from abroad are not counted, so a big city can look as if it is shrinking when it is not"). Every other limit goes in `limits`, which only the back shows. A caveat under most charts on a view is noise, and the reader stops reading them. How the number is made (a formula, a rule of the competition, a tie-break) is not a limit: it goes in an `explain` line. |
| Where the numbers come from | `SOURCES` in `scope.js`, the data's date, the filters set | Written by the frame. A card on another source gives its own `source`. |
| For the curious | `explain`, the queries, their rows, a CSV | Folded. Each `explain` line still says what its query counts: this is where a reader who checks a number finds it. |

Inside Credible, "Ask Credible about this" follows.

## Say it plainly

Every sentence on a card is something a person could say to a friend who is looking at the chart with them: the
explanation, the finding, the method note, why it matters, the meanings of words, a view's lede. Read each one
aloud. If you would not say it, write it again. What makes a sentence read as machine-written, and what to write
in its place:

| It reads as written by a machine | Say it like this |
|---|---|
| Each bar is one game, and a longer bar means more rides on it. **Rams at 49ers** is worth **0.71** of a playoff place, where 1 is one whole place changing hands. | A longer bar means more is riding on the game. **Rams at 49ers** decides about **three quarters** of one playoff place. |
| Each row is one team; read it left to right. The **Bills** win their conference **27 in 100** times and the Super Bowl **15 in 100**. | The **Bills** win their conference **27 times in 100**. They go on to win the Super Bowl **15 times in 100**. |
| It says how much a game matters, not who wins it. | This shows which games matter. It can't tell you who will win them. |
| Bots read; people still write. | Bots do more of the reading now. People still do the writing. |
| Making the playoffs is the first step; this says who is likely to go deep. | Getting into the playoffs is only the start. This shows who is likely to keep winning once there. |

- **One idea to a sentence, and short sentences.** Two or three of them. No colon or semicolon to join two
  thoughts: end the sentence and start another.
- **Start from what this chart shows,** not from a formula. "Each bar is one ..." is for a chart whose marks are
  not obvious, at most once on a view. Three cards that open the same way read as a template.
- **Never define a unit in the middle of a sentence** ("where 1 is one whole place changing hands"). If a number
  needs a definition to be read, say it another way ("about three quarters of one playoff place"), and put the
  definition in `terms`.
- **No contrast for effect.** "Not X but Y", "X, yet Y", "it says how much, not who" and a slogan with a semicolon
  are a writer performing. Say the two things as two plain sentences, or say only the one that matters.
- **No summing-up line and no stock phrase.** Nothing "tells the story", "paints a picture" or is "worth noting".
- **Say the thing, not its outline.** A sentence written by a model often gestures at its point and trusts the
  reader to fill it in: "What a cheaper home comes with", "People move to places they know", "It shows what is
  unusual about this place". The reader who most needs the app cannot fill it in. Put the answer in the words:
  "Cheaper homes come with fewer doctors and slower internet." If a title or a sentence only makes sense once you
  know what the chart shows, it is not finished.
- **The words on the chart, and a person's numbers.** Use the labels the chart draws. Round as a person would:
  "about three quarters", "12 in 100", "nearly 2 million". Contractions are fine.
- **Different cards, different sentences.** No two explanations on a view share an opening or a shape.

## Outside the cards

The reader does not know where a card ends. Every word the app shows them is held to the same rules: the headline
and the lines under it, section heads, tables, buttons, pickers, the About page's first screen.

- **The first screen** uses no word the lead chart's `terms` do not give, and no unit the app made up. "0.84
  playoff spots change hands" belongs on a card that can say what 1 of it is, not under the headline.
- **Every title is a promise, not only a card's.** The app's name, the browser tab, the line under the name, each
  word in the menu, each view's headline and the line under it, and each section head are read by someone who
  has seen nothing else. A menu word that is a bare year or a bare noun ("2050", "Moves") does not say what is
  there: "Heat by 2050", "Who is moving". A line under the app's name that states a fact with no reason for it
  ("Home values through Nov 2026") reads as a slogan: say what it is ("Prices updated to Nov 2026").
- **The first screen says what the app is.** One or two sentences under the headline say what the reader can do
  here and what is inside, named as things: "Each county opens to its weather now and in 2050, home costs, who
  moves in and out, and where its people have friends." Nobody should have to explore to learn how much there is.
  When the app turns on what the reader chooses, the first screen says where they choose it, and the controls sit
  where their effect shows, or one click from it.
- **Names, not codes.** A code the data keys by is never shown: "Giants at Seahawks", not "NYG @ SEA"; a county's
  name, not its FIPS code; "(own)", "n/a" and a bare "@" are codes too. Write a small function that turns a row
  into the name a reader says, and use it in every label, row and sentence.
- **Dates as people say them.** "Sun, Dec 13" or "13 December 2026", never "2026-12-13". The same for a week, a
  quarter or a season: "week 14", not "Wk 14" or "2026W14".
- **A number from the reader's side.** A score is "Won 13–10" with the page's own team first, not the data's
  away-then-home order. A change says which way is better for whom.
- **A table is read too.** Its column heads are words ("Wins the conference"), each row is one named thing, and a
  table with numbers in it gets an explanation like a chart: one row read left to right.
- **A control says what it does.** A button's label is its result ("Show all 32", "Clear picks"), and a number on
  a button says what it counts in the line above it. A link's label says where it goes: "Who moves in and out",
  not "Its moves". Buttons that share a row share one height and one centre line, whether each is a button or a
  link.
- **A number tile is a sentence.** Read its label, its number and its caption aloud as one plain sentence: "962
  counties have a number for everything you asked for." A label that names a column ("Measured on all of it"), a
  caption that only parses beside its label, and a second tile that gives the first one again as a share are each
  a tile to write again or cut.
- **A question for Credible is the reader's own.** An Ask button puts words into the reader's chat as theirs:
  "What is it like to live in Boulder County, CO? What would I be giving up?" The model's file, the source and the
  view to run, a code and the reader's settings go in the context's `items`, never in the question.
- **A search box takes what a person types.** A state by its full name, a team by its city, part of a name. A
  name it does not have gets an answer: that nothing matched, and what the box does take.
- **A reason is the row's own.** In a ranked list, the line under each name says what sets that row apart from the
  rows around it. A line that fits most of the rows ("No data on clean air") is said once, for the list.
- **An empty card says why, or is left out.** When a card has no rows for this entity or this choice, its `empty`
  says so in the reader's words ("The Seahawks are still in the playoff race, so they are not in line for a top
  draft pick"). "Nothing matches these filters" is only for a filter the reader set. A card that will be empty
  for most entities is left off their pages.
- **A tag never contradicts its number.** A status beside a value ("Needs help" under 0.0%) is checked against
  the value it sits with; when the two can disagree, the card says how.

## Polish: look at every final shot for these

Each of these reached a published app. Before hand-over, open every final shot, at both widths, and look for each
in turn. Fix what you find and shoot again.

1. A label, a row or a sentence that shows a code, a raw date or a field name.
2. An empty card, or one that says "Nothing matches these filters" with no filter set.
3. A card alone in a row beside an empty column, where two were meant to sit together.
4. A gap between two cards, or inside one, much larger than the gaps around it.
5. An explanation or a word list set in the wrong face or running the full width of the page: `cards.css` is not
   linked, or is stale.
6. The header's nav wrapped onto a second line at 390 px: shorten a view's name.
7. A sentence that says the same as the one above or below it.
8. A colour typed into the app's own styles (a hex code for a warning, a white on an accent) that will not follow
   the theme or dark mode.
9. A legend or a label that names a colour or a series by its role ("Home team wins") where a name belongs.
10. A number with more precision than a person would say: "10.0 wins", "0.0%".

## The lead chart

It is the first chart a stranger sees, so it needs its explanation most, and the first screen is short. Keep its
`read` to two short sentences that fit three lines at 390 px, and trim the chart's rows or height until the headline
check passes at both sizes. The frame shows the lead chart's `method` only on its back, to leave the line room.

## Check it

- **The interaction check** (`check_interactions.mjs`) prints a `FIND` for:
  - a chart in a form a newcomer may not know with no explanation under it, a bar or line chart whose
    explanation only names its marks ("Each bar is ..."), or a tooltip that is not a sentence (tested on a chart
    with a mark to click);
  - a caveat under more than half the charts on a view;
  - buttons in one row that do not line up;
  - a page wider than the screen at 390 px, which slides sideways under the reader's thumb;
  - lines that say the same thing with only the numbers changed, or four lines in one list that open alike;
  - a search box that answers a name it does not have with nothing;
  - with the page drawn as Credible shows it (`?credible=1`), an Ask button whose question holds the model's
    words (a `.malloy` file, "givens", a `source -> view` path, a field's name);
  - a statistics word on a card's front or on the first screen with no meaning in the card's `terms`, and a term
    a card names that `TERMS` does not hold;
  - a side named by its role in the data ("home team", "prior period"), on a card, in a tooltip or on the first
    screen;
  - an explanation that gives a share or a chance as a percentage, or that names the same mark as the finding;
  - an explanation that runs past 45 words, joins its thoughts with a colon or a semicolon, or uses a stock
    phrase, and three or more explanations on one view that open with the same words, or four with the same
    first word ("Each ...");
  - a title that names a table or a statistic ("distribution", "status"), or that leans on "it", "its" or "this
    one" where the thing has a name;
  - a date shown as the data holds it;
  - a card that is empty and does not say why;
  - an info mark that does not open on how to read the card, where the card has an explanation.

  It checks every view in the nav and the first entity's page it can reach, and runs the headline check at
  1280 x 800 and 390 x 844. It also notes how many words and controls each view holds. It does not judge them:
  the cold read does.
- **The headline check** (`?check=1#/`) fails when the lead chart has no explanation, and tests the numbers in it
  against the card's rows.
- **The receipt.** Run the interaction check last, from the package's root, with
  `--receipt checks/interaction.json`. It records what the run found beside a digest of every file under
  `public/`, and it is part of the package. The pull request's own check (`scripts/app_lint.py`, in GitHub) fails
  when the receipt is missing, was made before the last edit under `public/`, holds a finding, or shows a failed
  headline check; when the cold read's record is missing, is for other files, or still holds a `STUCK` line; and
  when a shared file (`card.js`, `cards.css`, `charts.js`, `charts.css`, `themes.css`) is not
  the templates' own. A finding you mean to keep goes, word for word and with its reason, in
  `checks/accepted.md`; that is for a rule that truly does not apply, and the reviewer reads it.
- **The cold read.** No check knows whether a stranger understands the page: the subject's words, a unit nobody
  can picture, a tile that means nothing, a first screen that never says what the app is. After the final shots, a
  reader who has not seen the code reads the whole app from the shots alone, at both widths, and writes down what
  they find.

  First, the title test, before the reader has seen a page. `check_interactions.mjs <app> --titles <file>`
  writes every title the app shows and nothing else: the tab, the line under the app's name, the menu, each
  view's headline and the line under it, section heads and card titles. The reader gets that file alone, and for
  each title says in one sentence what they expect to find under it, then marks it. `CLEAR`: they can say
  exactly what is there, and the title could not sit on another chart or another app unchanged. `VAGUE`: they
  get the area but not the thing, or the title assumes something they were never told. `STUCK`: they cannot say,
  or have two guesses. Write the answers for someone with no background in the subject or in data: the most
  naive reader the app will meet.

  A vague or stuck title among the main ones (the tab, the line under the name, the menu, a view's headline)
  goes in the record as `STUCK`. A vague card or section title goes in as `SLOW`. Then the reader opens the shots
  and checks each promise: a title that promised one thing over a chart that shows another is `STUCK` too.

  Then, for each view, from its first screen:

  1. In one sentence, what is this, and what can I do here?
  2. What would I do first? Where do I say what I want?
  3. For every label, button, link, number tile and legend entry: what does it mean, in my own words?
  4. What else is in this app that I cannot see from here?

  Then for every chart card:

  1. In one sentence, what does this card say?
  2. Pick one mark. What does it stand for, and what is its number, with its unit?
  3. Which words on it would you have to guess at?
  4. What would you look at or do next?

  When a tool to start another agent is offered to you, give that agent only the final shots and these
  questions, with nothing about the app, the data or what you expect. Otherwise do it yourself: open the shots,
  not the code, and write the answers before you look at any row. Then compare each answer with the page's rows
  and fields. A wrong answer, a label the reader had to guess at, a word `terms` does not give, or a next step
  the page does not lead to, is the page's fault.

  The record is `checks/cold-read.md`, and it is part of the package:

  ```
  # Cold read
  public: <the digest in checks/interaction.json>
  read by: <a helper that had not seen the build, or the builder from the shots alone>

  ## Titles
  - "<a title>": <what the reader expected under it, from the title alone>
  - SLOW: "<a card or section title>", <what it left unsaid>
  - STUCK: "<a main title>", <what the reader could not say from it>

  ## <view>
  - What this is: <the reader's sentence>
  - First move: <what they would do>
  - "<a label, a tile, a button>": <what the reader took it to mean>
  - SLOW: "<the label or sentence>", <what slowed the reader>
  - STUCK: "<the label or sentence>", <what the reader could not say, or got wrong>
  ```

  The reader marks two kinds of trouble. `STUCK` is where they could not say what a thing means, could not choose
  between two readings, found two statements that contradict each other, or met a broken sentence. `SLOW` is
  where they got there, but only after scrolling, reading another page or thinking twice, or where the wording
  reads as written by a machine or for an insider.

  Every `STUCK` line is fixed in the app, not explained. A fix changes the files, so run the interaction check
  again, shoot again, and have the views read again for the new digest. The pull request's check fails while a
  `STUCK` line remains, so what goes in the package is the read of the files as they are. `SLOW` lines stay in
  the record for the reviewer: fix the ones on a first screen, and as many of the rest as the time allows. Expect
  a long list the first time. A strict reader found over a hundred such places in an app that had passed every
  other check. The hand-over says who read cold, and lists what was changed because of it.
