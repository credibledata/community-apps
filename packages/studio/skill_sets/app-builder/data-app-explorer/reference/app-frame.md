# The app frame

The shell every app is built in: a header with the app's name, its views and a search box; a scope bar;
one view at a time, each at its own address; a footer. Copy the page and the module below to `public/index.html`
and `public/app.js`, keep the frame, and write the views for this app. It uses `scope.js`
(`reference/scope-module.md`), `charts.js` and `charts.css` (the d3 chart module, `reference/charts.md`),
`styles.css` (`reference/design.md`) and `fonts.css` (`reference/fonts.md`); an app that draws a map adds the
boundary files from `reference/maps.md`.

The views are the ones `SKILL.md` lists, and it says why the app is views, not one long page.

## Copy it

The agent's own package is mounted read-only beside the app at `/workspace/siblings/<package>`; the briefing names it.
Its `templates/data-app/` holds the page, the frame and the files every app shares. Copy the page, the frame, the
scope module and the stylesheet once, when you start the app; a file already in `public/` is the app's own and stays:

```sh
T=$(ls -d /workspace/siblings/*/templates/data-app | head -1)
test -d "$T" || { echo "No templates under /workspace/siblings: stop, and say so in the hand-over."; exit 1; }
mkdir -p public && for f in index.html app.js scope.js styles.css; do [ -e public/$f ] || cp "$T/$f" public/; done
cp "$T"/card.js "$T"/cards.css public/
chmod -R u+w public
```

The card is two shared files, `card.js` and `cards.css`: every card, the explanation under its chart, its info mark and the back it
turns over to. Then the chart module, `themes.css` and d3 as `reference/charts.md` says, and `fonts.css` as
`reference/fonts.md` says. All of those are shared, not the app's own: never edit them in an app, and copy them
again whenever the templates change, as a revisit does. The pull request's check fails an app whose shared file is
not the templates' own.

The header's credit line ends in **More apps**, the reader's way back to the community's other apps. Its address is
`https://community.credibledata.com/apps/#<package>`: put this package's name after the `#`, so the Apps page opens
on this app's card. Keep `target="_blank"`, since an app in Credible cannot move the page it sits in. The pull
request's check fails an app without the link, or with another package's name in it.

## What `app.js` holds

Read it once. Everything above `// ---- Views` is the frame; keep it as it is:

- **Queries**: one request per distinct text, at most four in flight, kept for the session.
- **The address**: `go()`, `setScope()`, `toggleScope()`; every view and filter can be shared.
- **Compare**: `picked`, `inCompare()`, `toggleCompare()`, `goCompare()`. The header's Compare link carries the
  picks and counts them, "Compare · 2", so the + on a ranked list shows where it went.
- **`tile()`**, from `card.js` (the line `const { tile, shareView, askCredible, inCredible } = cards({ … })` hands
  it the app's `query`, `linkTo`, state and paint counter; never write a `tile()` in `app.js`): a card that loads as it nears the screen, with loading, empty and error states, a plain explanation under its chart where the form needs one (`read`), a finding, a caveat only where it changes what the reader should conclude (`method`) and an info mark (ⓘ) in its corner that turns it over
  to the card explained for its reader: how to read it, what its words mean (`terms`, by name from `TERMS` in
  `scope.js`), why it matters (`matters`), what it cannot tell them (`method`, and `limits` for what only the back shows), where the numbers come from (`SOURCES`
  in `scope.js`); then, folded, each query with what it counts (`explain`), its rows and a CSV of them, and, inside
  Credible, "Ask Credible about this". Its `say` turns each mark's tooltip into a sentence, and its `empty` says, in
  the reader's words, why a card has no rows. `reference/reader.md` says what to write in each. When the scope changes on the same
  view, every card is drawn again in place: its chart stays, dimmed, until the rows arrive, then marks move and
  numbers count.
- **`chartBox()`**, the scope bar, search.
- **`paint()` and `keepInView()`**: a new scope never takes a card out of the page, and the card the reader clicked
  keeps its place on screen; another view fades in. A part of a view that is not a card but follows the address,
  such as Compare's picks, is marked `data-redraw="<name>"` and swapped in place. Inside Credible, `paint()` ends with
  `shareView()`, which tells Credible's agent the view and the filters set, so a question typed into Credible's own
  chat knows what the reader is looking at.
- **`selfCheck()`**: open the app at `?check=1#/` in the box and the page says whether every number in its
  headline, the lines under it, its answer, its lead chart's card and its headline numbers (`cls: 'numbers'`) is a
  value its own view returns, and whether the headline, the lead chart and the find box fit on the first screen.
  Each first-screen sentence names its view in `data-query`, which the check reads; a headline number outside the
  lead card, those sentences and the `numbers` card fails it, and so does a lead chart with no explanation. Run it in the box at the shot's size: inside Credible the frame is as tall as the app, so nothing is
  below its first screen.
- **`wireSearch(input, list)`**: the header's search box, and the Overview's find box, which `overview()` wires
  the same way.

Below it, `boot()` (its lists and the "Data through" line are marked ADAPT) and the views, a sketch to replace with
this app's. The sketch's cards show `read`, `say`, `terms` and `matters` in use; `scope.js` holds `SOURCES` and
`TERMS`, and the sketch's About lists the terms.

## Before you build on it

- Load the app in the box at `#/`, `#/explore`, an entity's address and `#/about`; each shows data, and the console
  has no errors.
- Click a nav link from low on a long view and see the new view open at its top.
- Press the + on a ranked list: the header's Compare link counts it, and opens Compare with it.
- Change a filter on Explore, open an entity, go back: the filter is still set, and the address says so.
