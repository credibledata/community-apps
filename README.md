# Credible community apps

Data apps built with Malloy and Credible from public data. Each one is a Malloy semantic model, the data it
reads, and an HTML app in the package's `public/` directory, served by Publisher.

| App | What it answers | Where |
|---|---|---|
| 2026 Midterms Simulation Explorer | A Monte Carlo simulation of the 2026 Senate, House and governor races with adjustable assumptions, and an election-night page comparing the count with the forecast | [`packages/midterms2026`](packages/midterms2026) |
| The 2026 Wildfire Season | How 2026's US fire season compared with every season since 2015, and where, when and why the fires burned | [`packages/wildfire-season-2026`](packages/wildfire-season-2026) |
| New York EV registrations | Whether New York's new EV registrations fell after the federal clean vehicle tax credit ended on 30 September 2025 | [`packages/ev-registrations-2026`](packages/ev-registrations-2026) |
| Project FeederWatch explorer | How winter feeder birds across North America changed from 1988-89 to 2023-24, by species, region and yard | [`packages/feederwatch`](packages/feederwatch) |
| Avalanches in Colorado | Where, when and how Colorado's avalanches run, how storms and warm-ups drive them, and who gets caught, from CAIC reports and SNOTEL | [`packages/avalanche`](packages/avalanche) |
| Forever Market | What sells, what to craft, how to level a profession, where to farm and which cross-faction trades pay on WoW: Forever's US auction houses, updated hourly | [`packages/wow-forever-market`](packages/wow-forever-market) |
| Snowline | Today's snow at the world's ski areas against each one's own normal, where to ski in a given week, every area's terrain, and sixty winters of snow cover | [`packages/snow-and-skiing`](packages/snow-and-skiing) |
| Where to live | Every US county scored on its climate, cost, safety and health, daily life and kind of place against what a reader wants, mapped and explained, with hot days by mid-century, who moves where, and counties side by side | [`packages/where-to-live`](packages/where-to-live) |

## Layout

Each app is a folder under `packages/`, and everything in it publishes: `publisher.json`, the model, `data/`,
`public/` (the app), `pipeline/` (the scripts that fetch and shape the data, where the app has them) and a
README crediting its data sources.
`packages/publisher.config.json` names them for a local Publisher. The midterms app also keeps its own tooling
in its folder: `pnpm` scripts and the container image it is deployed as. Its `.credignore` keeps that tooling
out of the published package, and [its README](packages/midterms2026/README.md) describes it. Snowline reads its
data from Credible's `community` database instead;
[its README](packages/snow-and-skiing/README.md) says how the tables are built and loaded.

## Run the apps in `packages/`

With Node 24 or newer:

```bash
npx @malloy-publisher/server@0.26.0 --root packages --port 4100 --mcp-port 4140 --init --watch-env community-apps
```

- Wildfire: http://localhost:4100/environments/community-apps/packages/wildfire-season-2026/index.html
- EV registrations: http://localhost:4100/environments/community-apps/packages/ev-registrations-2026/index.html
- Midterms: http://localhost:4100/environments/community-apps/packages/midterms2026/index.html
- FeederWatch: http://localhost:4100/environments/community-apps/packages/feederwatch/index.html
- Avalanche: http://localhost:4100/environments/community-apps/packages/avalanche/index.html

The ports differ from the midterms app's `pnpm dev`, so both can run at once. Add `?check=1` to the wildfire or EV app's URL and it
checks that the numbers it leads with are the ones the model returns, and says so at the top of the page.

## Adding an app

Every app reaches Credible by pull request: merging one that changes a folder under `packages/` publishes that
package to the community-apps environment. Credible checks each changed package on the pull request before it
merges. A package over 20 MiB or 500 files cannot publish this way; FeederWatch is one, until its data moves into
a database.

[PROCESS.md](PROCESS.md) says how an app is planned, reviewed, approved, posted and unlisted, and which data an app
may republish. [REVIEW.md](REVIEW.md) says what the review checks.

- **With the app builder.** In the community-apps environment in Credible, pick the `app-builder` skill set in a
  chat and ask for an app on a topic. It builds the app in a new package and opens the pull request here. See
  [`packages/studio`](packages/studio).
- **By hand, from inside or outside Credible.** [CONTRIBUTING.md](CONTRIBUTING.md) has the steps: the package's
  files, running it locally, its card, the pull request, and what to do when the data is over 20 MiB. Data files
  ship in the package, so each source has to be one the app may republish, and its README has to credit it. Add the app to the table above.

## Listing an app on community.credibledata.com

An app with a `community-card.json` gets a card on the community site:

```json
{ "name": "at most 40 characters", "blurb": "at most 60 words", "tag": "Explore", "source": "at most 40 characters" }
```

`tag` is `Explore`, `Analyse` or `Simulate`. The card does not show it. The card
shows the app's name, the first sentence of the blurb, and at its foot `source`, optional, which names the data. A
Code button on the card opens the package's folder here. An optional `accent` colour defaults to the app's
`--accent`. When the
app's pull request adds the card, the [app-pr workflow](.github/workflows/app-pr.yml) opens a pull request on
credibledata/community adding the app's own file, `src/content/listed/<name>.json`, so two of them never conflict,
and posts both pull requests to Slack with the posts in the app's `share.md`.
The card's picture is the package's `card.svg`, a 240 x 110 drawing of
what the app is about (the app builder draws one; see `packages/studio/skill_sets/app-builder/card-art`), checked and
rebuilt from its drawing elements alone by `packages/studio/scripts/card_art.py`. The site shows it at the top of
the card, on a light grey ground; without one, or if it fails that check, a row of bars in the accent takes its place. When
the app's pull request merges, the [community-card workflow](.github/workflows/community-card.yml) waits for the app
to publish, makes it public to anyone signed in to Credible, and merges the listing, which deploys the site; Slack
hears what went live and what did not, and an app that did not publish or could not be made public is not listed.
Closing the app's pull request unmerged closes its listing. `scripts/community_card.py`, `scripts/publish_public.py`
and `scripts/app_alert.py` do the work and run locally too; `python3 -m unittest discover tests` tests them.

## License

The code is [MIT](LICENSE). The data keeps its sources' licences:

- Midterms: the data in `packages/midterms2026/data/` and `packages/midterms2026/pipeline/data/curated/`
  is derived from third-party sources (Wikipedia-derived tables are CC BY-SA 4.0, FiveThirtyEight pollster
  ratings are CC BY 4.0); see [`packages/midterms2026/README.md`](packages/midterms2026/README.md).
- Each app under `packages/`: the Sources section of its README (Snowline lists its sources and licences on its
  About page, from its credits table). The libraries and fonts an app ships in
  `public/` keep theirs (d3 and topojson-client are ISC, Chart.js is MIT, the fonts SIL OFL 1.1), listed in
  its `public/vendor/README.md` or in the licence files beside them.
