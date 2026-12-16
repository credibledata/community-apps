# Prediction markets: the design brief

Package `prediction-markets`, a curated community app. Its plumbing follows `packages/snow-and-skiing`: a Python and
DuckDB pipeline writes Parquet to data-local, a Malloy model reads it, named queries in index.malloy feed a Preact,
Vite and d3 app built into public/, and Publisher serves it. Its tooling is reused (below); its look, type, palette,
layout, chart forms and titles are not.

## Who it is for

Someone who sees market odds quoted in the news ("Polymarket gives X a 70% chance") and wants to know what the
markets say now and how much that number has been worth. Their jobs, in order:

1. What do the markets say now on the questions in the news, and how have the odds moved?
2. How far can I trust a price like this one, on a question like this, this far out?
3. Where were the markets right and wrong (the Fed, the economy, the upsets)?
4. What is this industry really: who trades what, how much money is at risk, and how much of the trading is real?

The app is broad. It leads with jobs 1 and 2 together, and has chapters for the rest.

## The signature view: the price and its track record

Every price the app shows for an open question sits beside what that price has been worth: of past markets in the
same category, priced in the same band at the same distance from their answer, how many came true, with n:
"70 cents, 30 days out, politics: of n past markets priced like this, this share came true". The home page is a
board of the open questions in the news built on this pairing. It is the app's own idea; no venue shows it.

## Rules for everyone

- **Not public.** The app is shared within Credible's community org only and is not listed. The venues' terms,
  quoted on the About page, restrict public display; permission has not been asked. No data is committed:
  data-local/ is git-ignored, and only the page tables and the scored markets (`pm_scored`) load, into the community
  database (README).
- **Plain words.** No jargon without a one-line explanation ("calibration: of the markets priced at 70 cents, how
  many came true"). No em dashes in any prose. Titles say what the chart shows. No betting promotion: no "buy",
  "bet now", referral-style links or odds framed as tips. Link to a venue's market page only as a source.
- **A price is not a probability** until the rules below make it one; the app says "priced at 70 cents" and shows
  the track record beside it.
- **Today** is the newest timestamp in the data, read from one table (`pm_meta`), never the machine clock or a
  constant. Every page shows the time its data runs through, per venue.
- **Missing is null**, shown as a dash or its own group, never zero. Show n wherever a number rests on a sample.
- **Break ties on purpose** so reruns produce identical tables. Check key uniqueness and column types before writing.

### Scoring rules (fixed before any chart)

- **Distances are counted back from the anchor**, never from the actual settlement: a "by date Y" market can settle
  YES early but NO only at Y. Standard distances: 730, 365, 180, 90, 30, 7 and 1 days before the anchor, plus "one
  week after open". A market is scored at a distance only if it was open then.
- **The anchor is the earlier of the scheduled close and a decision time known in advance.** The scheduled close is
  Kalshi `close_time` or `expected_expiration_time` as first listed, Polymarket `endDate`, Manifold `closeTime`. The
  decision times are exactly these: US general election day, first polls closing at 23:00 UTC, for `elections_us`
  markets that are not runoffs; the FOMC statement (`pm_fomc`); the CPI release (`pm_bls_releases`; payrolls markets
  are not re-anchored); and a sports game's start plus 3 hours (Polymarket's game start). Anything else anchors on
  its scheduled close. On the board two more apply: where venues list the same contract with different closes, the
  earliest future one (`matched_venue_close`), and the hand-set decision times in `board.py` (`QUESTION_ANCHOR`).
  Record `anchor_ts` and `anchor_basis`. As a guard for markets with no known decision time, drop any point taken
  after the market's answer was public (the start of its final run at 99 cents or more, or 1 cent or less), and
  report how many points each distance lost.
- **The price at a distance** is the bid/ask midpoint where the venue gives one (for Polymarket also its end-of-day
  midpoint snapshot); otherwise the volume-weighted price over the 24 hours before. Manifold has no order book: its
  price is the probability after the last bet before the distance, or its opening probability if nobody had bet.
  Record which in `price_basis`. Last-trade-at-close is never a score.
- **Floors:** a scored price needs at least $1,000 of premium paid before the distance and, where a spread is
  known, a spread of 10 cents or less. On Manifold the floor is M$1,000 of play money and 10 traders. Markets below
  the floor are kept and shown apart as "thin", never dropped silently.
- **Multi-outcome events** (one question, several candidates) are normalised so the Yes prices sum to 1 at each
  horizon before scoring, and scored per event as well as per market. Report the raw sum too (overround).
- **Outcomes** keep the settled value (0 to 1, including scalar and fractional settlements and 50-50 voids), with
  flags for disputed, voided or refunded. A boolean is derived, never stored alone.
- **Accuracy always sits beside a baseline** that knows as much: the base rate of Yes in that category and horizon,
  and for elections, competitiveness (final margin bands). Split correlated nights (one election) by event.
- **Calibration bins** are 10 cents wide with counts; Brier score and log loss with the base-rate skill score.
- **A record needs 20 markets** in its bin, everywhere in the app: the board, the question page and the lookup on
  the trust page. Under 30 it is marked as few.

### Volume rules

- One unit everywhere: **taker side only** (each trade counted once). Show **notional** (contracts at $1) and
  **premium paid** (contracts times the price paid) together, and say which a number is.
- Combos (Kalshi multivariate and parlays) are their own category, never folded into sports.
- Wallet-level flags (Polymarket only): **wash** (round trips between linked wallets or the same wallet within a
  short window) and **after the answer** (volume after the price passed 99 cents, or after the real-world result
  date). Wallets are anonymous ids; never show a display name or link a wallet to a person.

### Categories (harmonised across venues)

`politics_us`, `elections_us`, `world`, `economy` (CPI, jobs, GDP, recession), `fed` (FOMC and rates),
`markets_finance` (stocks, indexes, commodities), `crypto`, `sports`, `combos`, `weather_climate`, `culture`
(entertainment, awards, mentions), `science_tech`, `other`. Keep each venue's own category and tags in their own
columns; the mapping is a table (`pm_category_map`) so it can be checked.

### Machine and fetching

- Shared laptop: 10 cores, 32 GB RAM, 56 GB disk free. At most three heavy processes at once. Each DuckDB process
  at most 4 GB memory and 3 threads, temp dir under data-local/work/<builder>.
- **Disk budget 30 GB in data-local in total**: kalshi 12 GB, polymarket 10 GB, open 5 GB, score and app 3 GB. Raw
  bulk files are streamed and reduced one at a time and deleted after their reduced rows are written; keep only
  small samples. Check `du -sh data-local/*` while building and stop before the budget.
- Polite fetching: retries with backoff on 429 and 5xx; honour each venue's limits (Kalshi about 20 list or 4
  candlestick calls a second without a key; Polymarket's published per-endpoint limits; Manifold 500 a minute). At
  most 4 parallel requests to one host. Downloads go under data-local/raw/<source>/ and are untrusted: read them,
  never execute them. Run Python as `pipeline/.venv/bin/python -I` (packages: duckdb, pyarrow, polars, requests,
  httpx, tenacity, huggingface_hub; add with `uv pip install --python pipeline/.venv/bin/python <pkg>`).
- Every fetch is resumable: a checkpoint file per source under data-local/work/<builder>/ so a stopped run picks up.
- No API keys, sign-ups or accounts. No posting anywhere.

## Look

Not the studio default layout, and not the earlier curated apps: no serif display plus condensed sans pairing (GDELT
and snow both used it), no dark magazine palette, no kicker-title-dek on every section by habit. The idea to work
from is **a quote board**: prices are the type, set large in tabular numerals with the cent sign; two colours carry
Yes and No (not red and green; checked for colour blindness with the dataviz validator), a neutral for the track
record. Light and dark both designed. Mobile first: the board reads as a list on a phone. Charts are thin, labelled
directly, with hover. Choose each section's form for its data (a reliability diagram, a ladder of prices, a strip of
events, a race map), not a grid of boxed cards.

## Pages (in order of importance)

1. **The board (home).** Open questions in the news across venues (politics, elections, the Fed and economy, world,
   culture, the biggest sports titles), each with price now, its move this week, a sparkline, and the track record
   beside it; first, how to read a line and how far to trust a price. Then where the two venues disagree on the same
   outcome today, and "what moved most this week" (20 largest seven-day moves above a volume floor).
2. **A question.** One event across every venue that lists it: price paths on one chart with news marks (GDELT
   volume and Wikipedia pageviews), the rules each venue settles on, volume and money at risk, and the track record
   for its kind. Bookmarkable; every state in the URL.
3. **How far to trust a price.** Calibration by horizon and category, by venue at the same horizon (Kalshi,
   Polymarket, Manifold), does more money mean a better forecast, longshots before and after fees, and how much the
   scoring choice changes the answer; how prices close in on the answer, how often the favourite changed, the confident
   prices that lost, and returns and skill year by year. One midterms chart belongs here: how often the venues' favourites won, split
   by final margin (0 to 5, 5 to 15, over 15 points) with race counts. Race-by-race detail, polls and election night are the
   midterms2026 app's job; link to it, don't repeat it.
4. **The Fed and the economy.** Each FOMC meeting's odds path and the day-before price on what happened; CPI and
   jobs markets against the first print; what the price knew in the week before each number.
5. **The business.** Volume really (notional, premium, taker-only, wash-flagged), where the money sits against
   where the trading is, sports' share by venue over time with court and CFTC dates, venue share, parlays against
   the product of their legs, the same question at two prices, venues settling differently, and on the same contract
   whose price was closer to the answer.
6. **Strange trading.** Trading after the answer was known, wash trading over time with the fee start and US launch
   marked, the 2024 whale against Kalshi's price, how deep a market had to be before one buyer could not move it,
   prices that moved before the news. Framed as patterns, never accusations; no trader named.
7. **About.** Sources and the terms each comes under, how prices are scored, the floors, what is left out, the time
   each venue's data runs through, and every rule above in plain words.

## Tables: the contract

Parquet under `data-local/tables/<name>.parquet` (or `<name>/*.parquet` when big). Prefix `pm_`. Each builder's
docstring documents the tables it writes: grain, columns with units, source and caveats. Builders may add columns
and tables; renaming or dropping one below needs a line there. `design/tables-app.md` documents the page tables. Times are UTC timestamps; money in US dollars; prices 0 to 1.

**Kalshi (builder: kalshi), Polymarket (builder: polymarket), Manifold (builder: open)** write the same shapes with
a `venue` column (`kalshi`, `polymarket`, `polymarket_us` if it can be told apart, `manifold`):
- `pm_markets_<venue>`: one row per market, combos included and flagged. venue, market_id, event_id, series_id,
  question, outcome_label, venue_category, venue_tags, category (harmonised), is_combo, is_multi (part of a
  multi-outcome event), open_ts, scheduled_close_ts, settled_ts, status, settled_value, result_flag (yes, no,
  scalar, void, disputed, refunded), volume_notional, volume_premium, open_interest_last, url.
- `pm_events_<venue>`: one row per event: event_id, title, category, n_markets, is_multi, open_ts,
  scheduled_close_ts.
- `pm_price_daily_<venue>`: market x day for every market with any trade: close price, midpoint where known, high,
  low, VWAP, trades, notional, premium, open interest.
- `pm_price_hourly_<venue>`: market x hour for markets with $10,000 or more premium (Manifold: 1,000 or more
  traders or mana equivalent; define it): price, midpoint where known, VWAP, notional, premium.
- `pm_horizon_<venue>`: market x horizon (h180, h90, h30, h7, h1, open_plus_7, last; h365 and h730 are added by
  the score step): ts, price, price_basis, spread if known,
  premium_to_date, trades_to_date, is_thin.
- `pm_category_day_<venue>`: venue x category x day: trades, contracts, notional, premium, open interest, markets
  open, combos apart. From the venue's own daily totals where it publishes them (Kalshi exchange-data), checked
  against the sum of trades.
- Polymarket only: `pm_wallet_market_day` (market x day: wallets, taker volume, wash-flagged volume, after-99
  volume, top-wallet share) and `pm_wallet_flags` (method, thresholds, counts), and for the 2024 presidential
  markets, `pm_whale_2024` (the most active wallets' daily net buys, anonymous ids).
- Kalshi only: `pm_trades_taker_sample` (taker side from `/historical/trades` for the scored political, economic
  and Fed markets, so makers against takers can be shown) and the combo legs needed for the parlay chart.

**Open data (builder: open)**:
- `pm_fomc` (meeting date, decision, target range, statement time; Federal Reserve Board), `pm_bls_releases` (series,
  reference month, release ts, first-print value, latest value; BLS API v1, CPI and payrolls), `pm_midterms_2026`
  (race, state, office, district, the market's event ids, final margin and its source; only what the midterms
  chart needs. Take races and margins from packages/midterms2026's committed data first, open sources for gaps, and say
  which. No polls, call times or election-night paths: the midterms2026 app covers those), `pm_news_daily` (GDELT article counts per day for each
  tracked question's search terms), `pm_pageviews_daily` (Wikimedia daily views for each tracked question's
  articles), `pm_weather_settle` (NWS daily climate report highs and lows for the stations weather markets settle
  on), `pm_gjp` (Good Judgment Project question outcomes and forecast summaries, CC0, as a historical baseline), and
  `pm_credits` (source, what it gives, licence or terms, link, attribution, data runs through, and a `permission`
  column: "not needed under the stated licence", "not asked", or "not asked, terms unclear").

**Scores and pages (builder: score, after the venue tables land)**: `pm_horizon_scored` (all venues, normalised
event prices, outcome, baseline), `pm_calibration` (venue x category x horizon x bin: n, mean price, yes rate,
Brier, skill), `pm_matches` (cross-venue equivalent contracts with rules compared, hand-checked sample), `pm_meta`
(data-through per venue), and the page tables the app needs, each under the build bound below.

**Size rule for page tables:** any table a page reads stays small enough that a Malloy build of it would fit in
about 700 MiB of memory: filter and aggregate in the pipeline, not in the page layer. The big per-market tables stay
pipeline inputs. One exception: `pm_scored` (1.8 million rows, about 100 MiB stored), which the model aggregates, so
the track records are measures anyone in the org can cut their own way rather than grids fixed in the pipeline. Its
queries ran under 0.4 seconds each locally; if they are slow on Credible, the calibration cells get materialized
(`#(materialize)`) rather than going back into the pipeline.

## Tooling adapted from snow

Adapted from `packages/snow-and-skiing` (prefix, ports, routes): tooling/serve.sh, restage.sh, published.mjs,
malloy_runtime.mjs, run_queries.mjs, view_sql.mjs, gen_tables.sh, load_tables.sh, app_checks.mjs (the generic checks
kept; snow's routes, units regex and planner check replaced), app/src/api.ts, ui.tsx's loading, error, empty and
sources pieces, and main.tsx's colour-scheme handshake. styles.css started empty. The local Publisher runs on its own
ports, 4330 and 4370, so it runs beside snow's (4320 and 4360).
