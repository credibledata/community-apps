# Prediction markets: prices and their track records

A community data app on Credible. What Kalshi, Polymarket and Manifold say now on the questions in the news, and
how far a price like each one has been worth trusting: every price sits beside how often past markets priced like
it came true. Then where the markets were right and wrong on the Fed and the economy, what the industry trades and
how much of that trading is real.

**Shared within Credible's community org only, and not listed publicly.** The venues' terms, quoted under Sources,
restrict public display, and none of the three venues has been asked for permission. So the package publishes to
the community-apps environment of the community org, and there is no community card and no row in the root README.

## Pages

Every number comes from a named query in `index.malloy`. Most read one small page table; the track records are
Malloy measures over `pm_scored`, one row per scored market and distance, defined in `model/records.malloy`. That one
source is also on the package's surface as `scored_markets`, so an agent can cut a track record its own way; every
other source stays behind the named queries.

- **The board** (`#/board`): first, how to read a line and how far a price has been worth trusting, a week before the
  answer. Then the open questions in the news by section (politics, elections, the Fed and the economy, world,
  culture, sports), each venue's price now, its move this week, a 30-day line, and the track record beside it; where
  Kalshi and Polymarket price the same outcome differently today; and the week's biggest moves.
- **A question** (`#/q/<id>`): one question across every venue that lists it: price paths on one chart, news
  articles and Wikipedia views a day, the rules each venue settles on, the money traded, and the track record for
  its kind of question.
- **How far to trust a price** (`#/trust`): calibration by distance from the answer, by kind of question and by
  venue; how prices close in on the answer; how often the favourite changed in the last month; the confident prices
  that lost; what longshots return before and after fees, and year by year; each venue's skill year by year; whether
  more money means a better forecast; how much the scoring choice changes the answer; and the 2026 midterm
  favourites by final margin.
- **The Fed and the economy** (`#/fed`): the next FOMC meeting's prices, the day-before price on every past
  decision, CPI and payrolls brackets against the first published number, and what the price knew in the week
  before each Fed decision, CPI release and payrolls release.
- **How much is traded** (`#/business`): volume counted at $1 a contract against what traders paid, by venue and
  kind of market; where the money sits against where the trading is; combos against the product of their legs;
  the same contract at two prices; contracts the two venues settled differently; and, on contracts both settled
  the same way, whose price was closer to the answer.
- **Strange trading** (`#/strange`): wash trading on Polymarket over time, trading after the answer was known, the
  2024 presidential markets against the largest wallets' buying, and how much money it took to move a price. These
  are patterns, never findings about anyone: no trader or wallet is named.
- **About** (`#/about`): the definitions, how many markets reach a score, what the data cannot say, why the app
  is not public, and every source with its terms.

## How prices are scored

The app never calls a price a probability. It says "priced at 70 cents" and shows what such prices have been worth.

- **The record.** Of past markets in the same kind of question, priced in the same 10-cent band at the same
  distance from their answer, the share that came true, with the number of markets. A record needs 20 markets on
  every page (the board, a question and the trust page's lookup); with fewer the app says there is too little
  history. Under 30 it is marked as few.
- **The distance is counted back from when the answer is fixed**, where that is known in advance: US general
  election day (first polls close, 23:00 UTC), the FOMC statement, the CPI release, and a sports game's start plus 3
  hours. Otherwise from the market's scheduled close, never from its actual settlement, because a "by date Y" market
  can settle Yes early but No only at Y. On the board, where the other venue lists the same contract with an earlier
  close, the earlier close is used. A price taken after the answer was public (the start of the final run at 99
  cents or more, or 1 cent or less) is dropped. Distances: two years, a year, 180, 90, 30, 7 and 1 days, and a week
  after the market opened.
- **The price at a distance** is the bid and ask midpoint where the venue gives one, else the volume-weighted price
  over the 24 hours before. Manifold has no order book: its price is the probability after the last bet before the
  distance, or its opening probability if nobody had bet. The last trade before close is never a score.
- **Floors.** A scored price needs at least $1,000 paid before it and, where the spread is known, a spread of 10
  cents or less. On Manifold the floor is M$1,000 of play money and 10 traders. Markets under a floor are kept and
  shown apart as thin.
- **Questions with several outcomes** (one Fed meeting, several candidates) have their prices scaled to add up to
  $1 before scoring.
- **Accuracy sits beside a baseline**: the skill score against the base rate of Yes for that kind of question and
  distance, since a venue whose questions mostly come out No scores well just by pricing them low.
- **Volume** counts each trade once, on the taker's side, as contracts at $1 (notional) and as dollars paid
  (premium), and says which. Combos are their own category.
- **Today** is the newest time in the data (`pm_meta`), per venue. The board's "now" is Polymarket's latest quote
  and Kalshi's 24-hour average of trades. Manifold is play money: it is in the track records but not on the board.

`design/DESIGN.md` has the rules in full and `design/tables-app.md` documents every page table. Each pipeline
script's docstring documents the tables it writes.

## Sources and their terms

As read in December 2026, quoted from `pm_credits`, which the About page shows. The last column says whether
permission is needed under the source's stated licence, or whether it has been asked.

| Source | Gives | Terms | Permission |
|---|---|---|---|
| [Kalshi](https://kalshi-public-docs.s3.amazonaws.com/kalshi-data-terms-of-service.pdf) | Markets, prices, volume and outcomes | Data Terms of Use (2024-09-11): "You may access content only for your personal use for non-commercial purposes." ... "strictly prohibited from ... publicly displaying, publishing, ... creating derivative works ... compiling (including ... databases or directories) ... in relation to any Kalshi Data" | Not asked |
| [Polymarket](https://polymarket.com/tos) | Markets, prices, trades and outcomes | Terms of Use (effective 2026-08-11): no one may "Access or use any data ... if you are (i) a non-retail, professional entity that engages in capital markets activities ... financial technology companies ... or (ii) a market data distributor, in each case unless otherwise agreed to in writing by us" | Not asked, terms unclear |
| [Manifold Markets](https://docs.manifold.markets/terms) | Every market and resolution, bets rebuilt into price paths (play money) | Terms of Service (2026-01-31): "no part of the Site and no Content or Marks may be copied, reproduced, aggregated, republished, uploaded, posted, publicly displayed ... for any commercial purpose whatsoever, without our express prior written permission." Data dumps: "provided for personal and non-commercial use only." | Not asked |
| [Federal Reserve Board](https://www.federalreserve.gov/disclaimer.htm) | FOMC dates, decisions and target ranges | "Unless otherwise indicated, information on Board's website is in the public domain and may be copied and distributed without permission. Please cite to the Board as the source of the information." | Not needed under the stated licence |
| [U.S. Bureau of Labor Statistics](https://www.bls.gov/opub/copyright-information.htm) | CPI and payroll values | "everything that we publish, both in hard copy and electronically, is in the public domain" and "we do ask that you cite the Bureau of Labor Statistics as the source." | Not needed under the stated licence |
| [Federal Reserve Bank of Cleveland](https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting) | CPI first prints and release dates | No terms page found: the terms-of-use URL returned 404 when read in December 2026 | Not asked, terms unclear |
| [Federal Reserve Bank of Philadelphia](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/employ) | Payroll first prints | Page footer: "Copyright 2026. All rights reserved." No data licence found | Not asked, terms unclear |
| [National Weather Service](https://www.weather.gov/disclaimer), via the [Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/disclaimer.php) | Highs and lows at the stations weather markets settle on | NWS: "in the public domain, unless specifically noted otherwise". IEM: "in the public domain and may be used freely by anyone for any lawful purpose." | Not needed under the stated licence |
| [Wikimedia pageviews](https://dumps.wikimedia.org/other/analytics/) | Daily Wikipedia views per question | "All Analytics datasets are available under the Creative Commons CC0 dedication." | Not needed under the stated licence |
| [Wikipedia](https://dumps.wikimedia.org/legal.html) | Vote counts for races the midterms snapshot left open | CC BY-SA 4.0 and GFDL; attribution and share-alike on reused text | Not needed under the stated licence |
| [GDELT Project](https://www.gdeltproject.org/about.html) | Daily news article counts per question | "available for unlimited and unrestricted use for any academic, commercial, or governmental use of any kind without fee" ... "must include a citation to the GDELT Project and a link to this website" | Not needed under the stated licence |
| [Good Judgment Project, Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/BPCDH5) | Question outcomes, 2011 to 2015 | Dataverse licence field: "CC0 1.0" | Not needed under the stated licence |
| [Polymarket on-chain fills, SII-WANGZJ/Polymarket_data on Hugging Face](https://huggingface.co/datasets/SII-WANGZJ/Polymarket_data) | Every on-chain Polymarket fill to 4 Oct 2026, for dollars paid, wash trading, trading after the answer, the 2024 wallets and depth | Dataset card: "MIT License - Free for commercial and research use." The fills are trades on Polymarket, whose terms are quoted above | Not needed under the stated licence |
| `packages/midterms2026`: race list and Kalshi tickers | 2026 races and the Kalshi market for each | Race list curated from Wikipedia (CC BY-SA 4.0); the Kalshi tickers are from Kalshi's API, whose terms are quoted above | Not asked |
| `packages/midterms2026`: election-night count | Vote counts as of 7 November 2026 | The Associated Press, as published by The New York Times; no licence or terms found on the results feed | Not asked, terms unclear |

No data file is committed here: the tables live in the `community` database, loaded by a person (below).

## What publishes

`publisher.json`, `README.md`, `index.malloy`, `model/`, `tables.malloy` (the tables in the `community` database:
those the daily refresh writes in the schema `prediction_markets`, the rest prefixed `prediction_markets__`),
`public/` (the built app), and `skill_sets/` and `workflows/` (the daily refresh and the weekly pick, below). The
daily refresh and the weekly pick also read `pipeline/` and `tooling/tables.txt` from the published package. A merge
into `main` publishes every committed file; `cred publish` leaves out the app source, the design notes and local data
(`.credignore`). The rest is local tooling the app never reads. The pipeline's three hand-checked lists hold market ids, verdicts and short reasons in our own
words, with no prices or venue rule text. `tables.local.malloy`, `data-local/` and `.credible/` never enter git
(`.gitignore`).

## Load the tables (before a merge)

Merging publishes the package, and every named query reads the `community` database, so its 28 tables load first,
by a person: the `pm_app_*` page tables, `pm_meta` and `pm_credits`, about 1 MB, and `pm_scored`, about 80 MB. The
venue tables stay on the machine that built them. The tables `tooling/tables.txt` lists with a key load into the
schema `prediction_markets`, stored by that key, so the daily refresh can add to them; the rest load whole.

1. Rebuild the tables (below), or keep the last build in `data-local/tables`.
2. `tooling/load_tables.sh plan`: copies the files and lists each table, its rows and size; loads nothing. It
   refuses a table that is missing (the local twin may be reading a stub), is empty or holds sample rows.
3. `tooling/load_tables.sh first` the first time (it skips a table already loaded with the same rows), or
   `tooling/load_tables.sh refresh` after a rebuild (it refuses a whole table that would lose more than a tenth of
   its rows).
4. `tooling/load_tables.sh verify`: each table's row count on Credible against the file's. It compares row counts
   only, not contents, so a table with the same count but older rows passes.

`CRED` is the CLI with table commands (default `npx -y @credibledata/cred-cli@0.0.113`). cred takes its target from
a `--cell` flag, then the nearest `.credible/config.json` at or above the package, then your global settings. So
every mode first prints what `cred status --json` reports, and stops unless it is organization community,
environment community-apps, on production. To point it there, run `cred set cell production`, `cred login
community` and `cred set environment community-apps`, then check with `cred status`. Every mode also stops when the
tables `tables.malloy` reads differ from `tooling/tables.txt`, repeat a name or come to none. `first` and `refresh`
wait 20 seconds before each load after the first, because creating many tables at once is heavy on the service; set
`PACE_SECONDS` to change it. Undo: `cred rm table community <name> -y` for each name the plan prints.

## The daily refresh and the weekly pick

Two workflows run on Credible's agent computer, each on a workspace schedule; neither runs on GitHub.

- **daily-refresh** (the `pm-refresh` skill): rebuilds the board, the question pages, the biggest moves, the next
  FOMC meeting's odds and Kalshi's volume this month from the venues' public APIs, and scores the markets settled
  since the last run. It reads the stored tables back through Publisher, writes only the rows that changed, each
  stamped with the run's `built_at`, and appends them to the `prediction_markets` tables, `pm_meta` last. It never
  replaces or deletes a stored row; the pages read the newest version of each key. A run for a day not newer than
  the stored one is refused. Kalshi and Polymarket score at most 36 hours of settlements a run, and a late scoring
  step leaves the day's prices to load: the next run scores from where the stored ones stop. `pipeline/daily/run.py` documents the steps; `tooling/rehearse_daily.sh` runs the whole
  job on this machine against the local Publisher and loads nothing.
- **weekly-questions** (the `pm-weekly` skill): proposes the week's tracked questions as a pull request that
  changes only `pipeline/daily/questions.json`. It drops questions closed on every venue and adds the most-traded
  open ones of the last seven days, matched across venues by the rule in `pipeline/weekly/pick.py`. A person reads
  the matches it flags, edits and merges; the daily refresh reads the list from the published package.

A full rebuild and `tooling/load_tables.sh refresh` replace every keyed table whole, which drops the versions the
daily refresh added: the next daily run starts from the rebuilt rows.

## Rebuild the data locally

Python with DuckDB writes Parquet into `data-local/tables/` (git-ignored). Run every script as
`pipeline/.venv/bin/python -I <script>`. Every fetch is polite, needs no key or account, and resumes from a
checkpoint under `data-local/work/<builder>/`. A full build was held to 30 GB of disk and leaves about 12 GB in
`data-local`; the page tables are about 1 MB. Each script's docstring says what it reads and writes, and the
rules behind each column. In order:

1. **Kalshi** (`pipeline/kalshi/`): `fetch_catalog.py` and `build_markets.py`; `tape.py` then `build_prices.py`;
   `horizon.py plan`, `fetch`, `build`; `build_category_day.py`; `taker_sample.py`; `combos.py`. Checks:
   `table_stats.py`, `spotcheck.py`.
2. **Polymarket** (`pipeline/polymarket/`): `run_all.sh` runs the steps in order, from the market list and the
   on-chain fills to the price tables and their checks.
3. **Open data and Manifold** (`pipeline/open/`): `fomc.py`, `bls.py`, `weather_stations.py`, `weather.py`,
   `gjp.py`, `midterms.py` (it reads `packages/midterms2026`'s committed data); then Manifold, `manifold_list.py`,
   `manifold_dump_bets.py`, `manifold_bets_api.py`, `manifold_topics.py`, `manifold_detail.py`,
   `manifold_build.py`; then `tracked_candidates.py`, `tracked_questions.py`, `pageviews.py`, `news.py`; and
   `credits.py` last, then `checks.py`.
4. **Scores, trust and the board** (`pipeline/score/trust/`): `horizon.py answers`, `horizon.py build`,
   `calibration.py`, `scored.py`, `meta.py`, `gamma_week.py`, `board.py`, `fed.py`, `release_hours.py`, `facts.py`,
   then `checks.py`.
5. **The business and strange trading** (`pipeline/score/business/`): `volume.py`, `dates.py`, `parlays.py fetch`
   and `build`, `multi_sums.py`, `matches.py`, `settle_diff.py`, `two_prices.py fetch` and `build`, `strange.py`,
   `depth.py`, `venue_pairs.py` (after `scored.py`), then `checks.py`. `matches.py` also reads the hand-checked verdicts in
   `pipeline/score/business/handcheck.txt`, which override each family's default.

`design/tables-app.md` is the contract between the score step and the app: every page table, its grain and columns.

## Run it locally

- Which tables the queries read: `tooling/tables.txt`. `tooling/gen_tables.sh` writes `tables.malloy` and its local
  twin `tables.local.malloy` from it. Locally a table is read from `data-local/tables`, or from its stub (invented
  numbers, stamped "Sample" on the page) until the score step has written it.
- App: Preact, d3 and Vite in `app/`, built into `public/` (`npm install`, then `npm run build`).
- Serve: `tooling/serve.sh` stages the published file set with the local tables and runs Publisher 0.18.9 (Node 24
  or newer) on http://localhost:4330/environments/community-apps/packages/prediction-markets/index.html.
  `tooling/restage.sh` rebuilds the table list and the app, runs every named query and restages for the running
  Publisher.
- Checks: `node tooling/run_queries.mjs` runs every named query and times it; `node tooling/app_checks.mjs` walks
  every page at phone and desktop width, light and dark, and reports console errors, horizontal scroll, overlapping
  labels, empty charts, slow queries, prices over 100 cents, betting language and records on the board that differ
  from the calibration table, with screenshots in `data-local/work/app/shots`.
