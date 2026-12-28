---
name: card-art
description: Draw a community app's card picture, card.svg - a 240 x 110 drawing of what the app is about, with no words, which the community site shows at the top of the app's card - by weighing three ideas first, then drawing the strongest in the app's palette, checking it with the studio's card_art.py and looking at it in its card. Use when an app is done and its community-card.json is written.
---

# Drawing the card picture

The community site lists each app as a card. The site draws the card: the picture at the top on a light grey
ground, the same ground for every card, then the app's name in the site's own typeface, the first sentence of its
blurb, and a foot with the data's source (`source` in `community-card.json`) and a Code button. You draw the
picture, as `card.svg` in the package root. When the app is listed, the workflow checks it and copies a rebuilt
drawing to the site; if it fails the check, the site draws a row of bars in the app's accent instead, which every app
without a picture shares.

The picture is the first thing a visitor sees of the app, so give it the care of the lead chart.

## The bar: the hand-drawn cards

Every listed card sits beside these, and should look like it belongs with them:

| App | Picture | Why it works |
|---|---|---|
| 2026 Midterms | 100 dots in five rows, 46 blue then red | the unit the app counts (a chamber's seats), arranged as the data says |
| 2026 Wildfire Season | the US as hexagons, darkest in the West, in a fire ramp | the place, shaded by the data |
| New York EVs | New York's counties in a teal ramp, with a round accent badge holding a lightning bolt | the place, plus one symbol that names the subject |
| FeederWatch | a northern cardinal on a tube feeder | the thing the app is about, not a chart at all |
| Avalanches in Colorado | the app's aspect rose: wedges by compass direction | a chart, but one nothing else looks like and that only this subject has |

What they share:

- **Each names its subject at a glance**, with no words: you know what the app is about before reading the title.
- **One subject, drawn large.** It fills most of the box's height. One small accent detail at most (a badge, a dot).
- **The app's own colours**, two to five of them, and the same ones the app uses.
- **Shape from the data** where the data shapes it: which counties are dark, how many dots are blue.
- **No chart furniture**: no gridlines, axes, ticks, legends or frames.

## Think before drawing

1. **Name the subject as a thing in the world**, in one line: not "acres by week" but "a country's fire season,
   worst in the West"; not "observations by aspect" but "which mountain slopes let go".
2. **Write three ideas**, one of each kind, each in a sentence:
   - **The thing:** an object, animal, building, machine or tool the subject is about (a football, a bird, a
     turbine, a ship).
   - **The place:** the shape of where it happens, shaded or marked by the data (a state, a coastline, a field, a
     night sky).
   - **The unit, arranged by the data:** what the app counts, drawn as that thing and in the data's proportions
     (seats as dots, teams as helmets in standings order, trees in a forest thinning year by year).
3. **Pick one** by asking, for each:
   - Would a visitor who has not opened the app know the subject from it, at half size?
   - Is it unlike every other card? A plain line or bar chart is like all of them.
   - Can the data give it its shape, so it is true as well as apt?

   A chart is allowed only when its shape is the story and only this subject has it (an aspect rose, a chamber).
   When the lead chart is a line or a bar, turn its shape into the subject: rising home prices as a row of houses
   of growing height, a fishery's falling catch as fish of shrinking size.
4. **Note the three ideas and your pick in one line each** in the README, under a heading `## The card`, so a reviewer
   sees what was weighed.

## Draw it

- **The box is 240 x 110**, `viewBox="0 0 240 110"`, and transparent: draw no background, since the site's ground
  shows through. Centre the subject and let it fill about 90 of the 110 units of height; keep 4 units clear at
  each edge.
- **The app's palette and nothing else.** Read its theme's light colours, the `:root[data-theme="<theme>"]` block
  in `public/themes.css` (and any override in `public/styles.css`): its ink, its `--accent`, its ramp. The ground
  behind the picture is a light grey, `#f5f5f4`, so avoid near-white and pale grey fills that vanish into it; give
  a light shape a darker outline or a darker neighbour.
- **Bold enough to read at its smallest, clean enough at its largest.** On a narrow phone the picture is about 215
  pixels wide, a little under one pixel per unit. On most cards it is up to 270 wide. The two newest apps get a wide
  card at the top of the page, where it is 350 wide, and a new app starts there. In your 240
  units: no line under 1.5, no shape under 3, gaps of at least 1.5. Ten large marks beat a hundred small ones. Round what you can
  (`rx`, `stroke-linejoin="round"`).
- **Depth with restraint.** Flat fills in two or three tones of a colour read as polished; one soft shadow (an
  ellipse at low opacity under the subject) grounds an object. No gradients across the whole picture, no
  glows or outlines on everything.
- **No words or numbers.** The card carries them in the site's typeface; text in the picture would render in a
  fallback face.
- **Draw it with a short script** that reads the app's data and writes the coordinates when the data shapes it
  (a map, dots, stacks), or by hand when it is an object. Check any number it encodes against a number the app shows.

## What the file may hold

Only drawing: `svg`, `g`, `defs`, `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `path`,
`linearGradient`, `radialGradient`, `stop` and `clipPath`, with their geometry, `fill`, `stroke`, opacity,
`transform`, `id` and `clip-path` attributes. Colours as `#rrggbb` (or `none`), with any transparency in
`fill-opacity`, `stroke-opacity` or `opacity` rather than in the colour; a gradient or clip referred to as
`url(#its-id)`. The root is `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 110">`.

Anything else makes the whole file unusable: no rectangle over the whole box, no `text`, `image`, `use`, `a`, `style`, `script` or
`foreignObject`; no `style` or `class` attribute; no link or URL to anything outside the file; no DOCTYPE. Under
64 KB and 4,000 elements; most pictures are under 15 KB (merge shapes of one colour into one `path`).

## The foot: `source`

Add `"source"` to `community-card.json`: who publishes the data and what it is, at most 40 characters, with
` · ` between them, such as `SEC EDGAR · company facts`, `nflverse · play by play`, `NOAA · storm events`. The site
writes it at the foot of the card, as you wrote it. Without it the foot holds only the Code button.

## Check it, then look at it in its card

1. From the package folder, `python3 /workspace/siblings/studio/scripts/card_art.py card.svg` prints `OK` or each
   reason the picture would not be used. Fix every reason; the workflow runs the same check.
2. Copy `/workspace/siblings/studio/skill_sets/app-builder/card-art/assets/frame-preview.html` next to `card.svg`, open
   `frame-preview.html?name=<the card's name>&lead=<the blurb's first sentence>&source=<its source>` in the
   browser, and screenshot it with the agent computer's screenshot tool. It shows the card at its three sizes (wide,
   ordinary and at its smallest), beside a hand-drawn card for comparison. Delete the copy afterwards; it is not
   part of the app.
3. Look, and ask:
   - Would someone who has not seen the app know its subject from the small card?
   - Does it sit with the hand-drawn card, or look like a screenshot of a chart beside an illustration?
   - Is anything too thin, too small or too busy at the smallest size? Does anything vanish into the ground?

   Fix and look again. If after two rounds the idea still reads poorly, draw the next of your three ideas.
