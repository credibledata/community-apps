# The look: a quote board

**The idea.** Prices are the type: each one set large in a monospaced face with the cent sign, in ruled rows like a
board of quotes. Beside every price sits its track record on one 0 to 100 cent track, so the eye reads "priced here,
came true there" in one glance.

## Type

- **Geist** (Vercel, SIL Open Font License) for all text: headings at 600 with tight tracking, body at 400.
- **Geist Mono** for every price, move, count, axis tick and table number. A monospaced face is tabular by
  construction, so prices align down the board without relying on a font feature. Large standalone figures (the
  lookup's answer, a question's headline percentage) stay in Geist, proportional, as the dataviz rules ask.
- Self-hosted from `@fontsource/geist-sans` and `@fontsource/geist-mono` 5.2.5, Latin subset, in
  `public/vendor/fonts/` with the licence beside them. No serif display face, no condensed sans.

## Palette

Two colours carry Yes and No, a warm grey carries the track record, and nothing else on the board is coloured. Light
is a warm paper; dark is a near-black slate, each picked for its mode, not inverted.

| Role | Light | Dark | Used for |
| --- | --- | --- | --- |
| Surface | `#fbfaf7` | `#121416` | page and chart surface |
| Ink, ink 2, ink 3 | `#16181b`, `#555a61`, `#7a7f86` | `#eceae6`, `#a9adb3`, `#868b92` | text, secondary text, axes |
| **Yes** | `#00809a` (petrol teal) | `#2a9ab8` | the price tick, a rise, "came true more than priced" |
| **No** | `#d4621c` (burnt orange) | `#e5762e` | a fall, a loss, "came true less than priced" |
| **Track record** | `#5f646b` | `#a3a8af` | the record dot and its 95% range, the calibration curve of a question's kind |
| Venues | Kalshi `#4f5bd5`, Polymarket `#b0408a`, Polymarket US `#2f8fc0`, Manifold `#a77a00` | `#7d87f0`, `#d466a9`, `#3fa6dc`, `#b88d12` | one colour per venue wherever venues are compared |
| Category stacks | sports `#4a8f2a`, combos `#8f4a2a`, crypto `#555c63`, politics, economy and the rest `#c4c0b7` | `#3f8a2a`, `#dca06e`, `#a9adb3`, `#4a4f55` | the business page's two stacks only; never a venue colour or the up and down colours. Green and brown are close for deutan readers, so every band is labelled at its end and the legend stays |
| Distance from the answer | far `#b0aba1` (dashed), middle `#77736c`, near `#2b2d31` | `#5a5e63`, `#8e9297`, `#eceae6` | the calibration curves by distance; a neutral ramp, because indigo is Kalshi's |
| Fed outcomes | hold `#2b2d31`, hike 25 bp `#8f4a2a`, the three small outcomes `#a19d95` dashed | `#eceae6`, `#dca06e`, `#6c7177` | the next-meeting chart, every line labelled at its end |
| Sample stamp | `#f2e3a6` on `#4b3b00` | `#4a3e10` on `#f3e3a3` | the "Sample" stamp and banner only |

Not red and green: teal and orange stay apart for protanopes and deuteranopes (check 4 below), and neither reads as a
tip to buy. Every colour-only distinction also has a second channel: ▲ and ▼ on moves, a legend on every chart with
two or more series, direct end labels on lines that fit, and a "Show the numbers" table under the charts that need it.
Text is never set in a series colour.

### Validator output

`validate_palette.js`, the dataviz skill's palette validator, run against each mode's surface.

```
$ validate_palette.js "#00809a,#d4621c" --mode light --surface #fbfaf7          (Yes, No)
  [PASS] Lightness band         all 2 inside L 0.43–0.78
  [PASS] Chroma floor           all 2 >= 0.1
  [PASS] CVD separation         worst adjacent #d4621c↔#00809a ΔE 16.5 (protan) · tritan 30.1
  [PASS] Normal-vision floor    worst adjacent #d4621c↔#00809a ΔE 27.2 (normal)
  [PASS] Contrast vs surface    all 2 >= 3:1
  → ALL CHECKS PASS
$ validate_palette.js "#2a9ab8,#e5762e" --mode dark --surface #121416           (Yes, No)
  [PASS] Lightness band         all 2 inside L 0.48–0.7
  [PASS] Chroma floor           all 2 >= 0.1
  [PASS] CVD separation         worst adjacent #e5762e↔#2a9ab8 ΔE 18.0 (protan) · tritan 30.5
  [PASS] Normal-vision floor    worst adjacent #e5762e↔#2a9ab8 ΔE 26.8 (normal)
  [PASS] Contrast vs surface    all 2 >= 3:1
  → ALL CHECKS PASS
$ validate_palette.js "#4f5bd5,#b0408a,#2f8fc0,#a77a00" --mode light --surface #fbfaf7   (venues, lines)
  [PASS] Lightness band         all 4 inside L 0.43–0.78
  [PASS] Chroma floor           all 4 >= 0.1
  [PASS] CVD separation         worst adjacent #2f8fc0↔#b0408a ΔE 8.6 (deutan) · tritan 20.3
  [PASS] Normal-vision floor    worst adjacent #b0408a↔#4f5bd5 ΔE 20.2 (normal)
  [PASS] Contrast vs surface    all 4 >= 3:1
  → ALL CHECKS PASS
$ validate_palette.js "#7d87f0,#d466a9,#3fa6dc,#b88d12" --mode dark --surface #121416    (venues, lines)
  [PASS] Lightness band         all 4 inside L 0.48–0.7
  [PASS] Chroma floor           all 4 >= 0.1
  [PASS] CVD separation         worst adjacent #3fa6dc↔#d466a9 ΔE 8.1 (deutan) · tritan 21.3
  [PASS] Normal-vision floor    worst adjacent #d466a9↔#7d87f0 ΔE 17.4 (normal)
  [PASS] Contrast vs surface    all 4 >= 3:1
  → ALL CHECKS PASS
$ validate_palette.js "#4f5bd5,#b0408a,#a77a00" --mode light --surface #fbfaf7 --pairs all   (venues on scatters and calibration curves)
  [PASS] CVD separation         worst all-pairs #b0408a↔#4f5bd5 ΔE 12.4 (protan) · tritan 9.4
  [PASS] Normal-vision floor    worst all-pairs #b0408a↔#4f5bd5 ΔE 20.2 (normal)
  → ALL CHECKS PASS (band, chroma and contrast pass too)
$ validate_palette.js "#7d87f0,#d466a9,#b88d12" --mode dark --surface #121416 --pairs all
  [PASS] CVD separation         worst all-pairs #d466a9↔#7d87f0 ΔE 11.1 (protan) · tritan 7.1
  [PASS] Normal-vision floor    worst all-pairs #d466a9↔#7d87f0 ΔE 17.4 (normal)
  → ALL CHECKS PASS (band, chroma and contrast pass too)
$ validate_palette.js "#4f5bd5,#d9622b,#2f8fc0,#c27c00,#b0408a" --mode light --surface #fbfaf7   (category groups)
  [PASS] CVD separation         worst adjacent #b0408a↔#c27c00 ΔE 19.7 (deutan) · tritan 10.7
  [PASS] Normal-vision floor    worst adjacent #b0408a↔#c27c00 ΔE 23.2 (normal)
  → ALL CHECKS PASS (band, chroma and contrast pass too)
$ validate_palette.js "#7d87f0,#e8703a,#3fa6dc,#b88d12,#d466a9" --mode dark --surface #121416
  [PASS] CVD separation         worst adjacent #d466a9↔#b88d12 ΔE 16.2 (deutan) · tritan 7.1
  [PASS] Normal-vision floor    worst adjacent #d466a9↔#b88d12 ΔE 22.5 (normal)
  → ALL CHECKS PASS (band, chroma and contrast pass too)
$ validate_palette.js "#a3abeb,#6b76dc,#3b45b3,#232a7a" --ordinal --mode light --surface #fbfaf7
  [PASS] Lightness monotone · [PASS] Adjacent ΔL >= 0.06 · [PASS] Light-end contrast 2.10:1 · [PASS] Single hue (6°)
$ validate_palette.js "#4b56b8,#6873da,#959df0,#c3c8fa" --ordinal --mode dark --surface #121416
  [PASS] Lightness monotone · [PASS] Adjacent ΔL >= 0.06 · [PASS] Light-end contrast 2.92:1 · [PASS] Single hue (6°)
```

The category stacks fold politics, economy and the rest into one neutral band and use green, brown and two
neutrals, so no stack colour is a venue colour or the No orange. `validate_palette.js "#4a8f2a,#8f4a2a"` passes light
(CVD 9.2) and dark `"#3f8a2a,#dca06e"` passes (CVD 13.3, lightness band just over). No third hue clears every venue
and up/down colour by 15 in normal vision, so crypto is a dark neutral. The five-hue category groups above keep the
order with the largest smallest adjacent CVD distance in both modes (16.2); a sixth hue held the floor only at 7.4,
so "everything else" is a neutral grey rather than a sixth colour. The neutrals are text-contrast checked with the
validator's `contrast` and `apca`: track record `#5f646b` 5.71:1 (APCA 76.8) light, `#a3a8af` 7.72:1 (APCA -54.2)
dark; axis ink `#7a7f86` 3.86:1 light, `#868b92` 5.38:1 dark; the "other" grey `#8a8f96` 3.12:1 light, `#7d8288`
4.77:1 dark.

## Type scale and rhythm

One scale on every page:

| Role | Size and weight | Colour |
| --- | --- | --- |
| Page title (h1) | 26 to 36 px (fluid), 600, tracking -0.024em | ink |
| Page opening (lede) | 16.5 px, 400, line height 1.55, at most 700 px wide | ink 2 |
| Section title (h2): what the chart shows | 19 px, 600 | ink |
| Finding: one sentence with its number | 16 px, 400, plain: no rule or bar, so it reads as a dek, not a template block | ink |
| How to read, under the chart: one real mark read aloud | 14.5 px | ink |
| Method, under that: what the chart leaves out | 13 px | ink 2 |
| Notes, legends, axis titles | 12 to 13.5 px | ink 2 or ink 3 |
| Prices on the board | 30 px Geist Mono 500 (27 px on a phone); 46 px on a question's quote row | ink |

Sections are separated by a hairline rule with 34 px above it and 30 px below. Every page opens with two sentences:
what the page answers and what it shows. Every section reads title, finding, chart, how to read, method, in that
order, following the studio's reader guide: the how-to-read line has no label in front, reads one real mark from the
rows, never the one the finding names, and says chances and shares as counts. The finding and the how-to-read line are
computed from the rows the chart draws, so they change when the data does.

## Form, section by section

Titles say what the chart shows. The finding under each says what it found, with the number. No grid of boxed cards.
A small kicker sits above a page title only where it says how current or how large the page is. On a wide screen
(1,000 px and up) a section with a square chart or a short list sets its words in a column beside the chart; a
section with a wide chart runs it across the page with the explanation and the method side by side under it; two
related sections sit side by side in a row. Marks rise in once and move to their new places on a redraw, with no
motion when the reader asks for less. Where a number would be invented or a chart would be empty, the finding is stated in words instead (the
strange page's "prices before the news").

**The board (home)**
- *The front page*: a first screen in two columns. On the left a kicker with the count of open questions, the title,
  one sentence, and how to read a line (the strip's key and three plain sentences, the sentences left off on a phone).
  On the right, how far to trust a price: the record a week before the answer, all kinds of question, as a small
  reliability chart with its finding and explanation, and a link to the lookup. Then a row of section chips ("Top of each", "Politics 5",
  "World 15" ...), the only control on the home view. Each section sits under a heavy rule whose label links to the
  section and whose right end says "All 5 →". The home view shows the two most traded questions per section with two
  outcomes each; on a phone, one question per section. On a phone the first screen holds the title, the strip's key
  and the start of how far to trust a price; the first line follows it. A section's own view (`?s=`) shows every question with three outcomes, adds the venue and order controls, and
  ends with a link back.
- *A line*: outcome and venue, the price large in mono, the week's move with ▲ or ▼ ("new this week" when the market
  was not open a week ago), a 30-day sparkline (hollow dot at 7 days ago, end dot in the move's colour), then the record strip
  and its two-line sentence. Venues share a line only when the table's `outcome_key` says they are the same contract;
  the other venue's price sits after the venue as ", and 21¢ on Polymarket". A market with under $1,000 paid carries
  the tag "under $1,000 traded". A venue label that is a whole
  question loses its "?" and is set smaller. On a phone the row becomes a list item: price and spark above, strip and
  sentence below.
- *The record sentence*: a record (the share that came true, then "of n past <kind> markets priced 20 to 30¢ with 7
  days to go"; "a year to go" and "two years to go" for the long distances; where the record's distance is not the
  market's own, the hover says so in plain words); a thin record, under 30 markets ("few enough to read loosely",
  hollow dot); too little history, the case for every line without a record, kept to one quiet line ("Too little
  history to judge", the full reason on hover) so it takes less room than a line with a record; and, kept for when the data has them, past the
  listed close and beyond 1,095 days. Decided-looking prices read the same way.
- One note under the board says Manifold is not on it and why, and that the front page leaves out markets with under
  $1,000 traded and those new this week.
- *Where Kalshi and Polymarket disagree now*: the outcomes both list, a dot for each venue's price, the ten widest
  gaps, words beside the chart.
- *The biggest moves*: the ladder, one row per question as the table gives it, ten shown and a link to all twenty. Each
  label is the cleaned title with its outcome joined on (or set bold after a colon) and a second line with the venue and
  the week's contracts traded; the how-to-read line says what "busy" means on each venue in dollars and contracts.
**A question**
- The title under a kicker with the kind of question and its listed close; the question's note in one sentence as
  the lede. On a wide screen the quotes sit beside the signature panel.
- Outcome picker (outcomes joined by `outcome_key`): segments up to four outcomes, a select beyond that, labelled "(Kalshi only)" where only one venue
  lists it. Quote row, then the signature panel. A Manifold listing without a price is one line, not an outcome.
- Price paths: venue lines with a legend, then page views (and news articles, where counted) on exactly the same dates,
  with the three days attention peaked marked on all of them.
- Rules side by side, each market's own text. The finding says how the venues differ, from the question's note past
  its first sentence, once; a venue whose own rules make it a different contract says so on its card.
- Money: a four-column table (paid, contracts at $1, money at risk), dashes where a venue does not publish a figure.
  The paired-bar chart was cut: with Polymarket's open interest missing, half its bars were dashes.
- The record for its kind: the reliability diagram at the question's horizon with a line at today's price, its label
  above the plot. Money and the record sit side by side on a wide screen.

**How far to trust a price** (strongest first)
- *Look up a price* beside calibration at 180, 30 and 1 day before the answer (three curves on the indigo ramp, light
  far out, dark near; the diagonal explained in a key under every reliability diagram, since the curves hug it);
  how prices close in on the answer (two lines over 90, 30, 7 and 1 day, one fixed set of markets, Yes and No
  colours); how often the favourite changed in the last month (a flow from stayed or changed to right or wrong)
  beside each venue at one distance (venue colours); the confident prices that lost (the ladder, from the price a
  week out to where it settled); what a dollar on Yes returned by price paid (an arrow per venue and band, from the
  return before fees to the return after, the value after fees in its own column at the right); longshots and
  favourites year by year beside each venue's skill year by year (lines with dots); skill by kind of question (a dot plot sorted
  best to worst, all venues in ink, each venue in its colour, a venue dot only above 100 markets); skill by money paid
  (the same dot plot by premium band); the midterms by final margin (bars with "favourites won x of n races" in the
  label); when the price
  is taken (Brier dot plot on one common set of markets) with three plain lines on which markets count.
- Cut: the calibration-slope dot plot (a second number for the reliability diagram's own story) and the status-quo
  diagram (too few markets in most middle bins).

**The Fed and the economy**
- Next meeting: lines per outcome, cuts in indigo, hold grey, hikes ochre and orange, legend below.
- Past meetings: an upright line per meeting and venue from the price 30 days before through 7 days to the day
  before, the picked distance filled, a line at 50¢ and the lowest picked price labelled directly.
- CPI and payrolls: one strip per release on a shared value axis, the last 12 releases, each range a cell placed where
  its values are and shaded by its price, the first print an ink tick. Ranges change from month to month, so cells sit
  by value, never in fixed columns.
- The week before the number: one line per kind of number (Fed decisions, CPI, payrolls), the price on what happened
  averaged over releases, from a week out to the last hour, on a 50 to 100¢ axis.

**The business**
- Volume counted two ways (one venue at a time; the partial month is left off the lines, not off the totals); what is
  traded as two stacked areas on one scale; sports' share by venue with dated marks; money held against money paid
  (Kalshi, a slope from each group's share of dollars paid to its share of money held); combo markups as strip rows on a log axis (one faint dot per combo, the median a dark tick, the
  share above fair at the right); the price gap on matched contracts as a histogram with the fee band shaded; matched
  contracts that paid differently as a plain table; the same contract on both venues as a square scatter, Kalshi
  across and Polymarket up, Yes and No colours, a distance picker, words beside it.
- Cut: venue share (Polymarket's dollar figures end months before Kalshi's, so the stack turned all Kalshi) and the
  multi-outcome sums (a method detail; About says prices are scaled to add up to $1).

**Strange trading**
- Wash share by week (area line, dated marks); dollars paid after the answer (ranked bars, the ten largest); October
  2024 as two panels on the same dates, prices zoomed to their range and net buying as columns; prices before scheduled
  news as a stated finding with three large figures; depth as lines on a log axis for the two 2024 markets, with the
  2026 markets in words.

**About**: why the app is not public first, then coverage per venue, the rules as a definition list, what the data cannot
say, and sources with the terms each states and whether permission was asked.

## Hover, states and phone

- Every mark has a tip in plain words with its n; line charts have a crosshair tip; every chart has an aria label.
- Loading is a skeleton, a failed query says so and asks for a reload, an empty result says what is missing ("No
  matched contracts paid out differently"), and a link to an unknown question says so and offers the picker.
- At 390 px: no horizontal scroll, labels above bars and ladders instead of beside them, long words wrap, wide tables
  scroll inside their own box.
- Dark is its own palette (table above), checked by eye on the board and the trust page.

## States and sample data

Every chart has loading (a skeleton), "coming soon" (a named query the model lacks), error and empty states. Every
`pm_app_` table carries `is_sample`; while the stubs are in place each section shows a yellow **Sample** stamp and
the masthead says "Sample data ... Do not quote any of it". The stamp disappears table by table as real ones land.
