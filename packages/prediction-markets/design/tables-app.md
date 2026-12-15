# Page tables: the contract between the score step and the app

The app reads only the tables below, through the named queries in `index.malloy`. The score step builds them from
the venue and open-data tables; the app builder's stub versions live in `data-local/work/app/stub/` (made by
`tooling/make_stub.py`, every number invented) until a real one lands in `data-local/tables/`. `tooling/gen_tables.sh`
reads the real file when there is one and the stub otherwise, so tables can land one at a time.

## Rules for every page table

- Parquet at `data-local/tables/<name>.parquet`. Prefix `pm_app_` for page tables; `pm_meta` and `pm_credits` keep
  the names DESIGN.md gives them.
- **Size.** Every table here is pre-filtered and pre-aggregated in the pipeline. The bound in each table's heading is a
  ceiling; past it, aggregate further or ask. None needs more than a few MB.
- **Tables the daily refresh writes** (`tooling/tables.txt` lists each with its key): the score step builds them as
  for any page table; the load stamps each row with `built_at` and `removed` false, and the refresh adds new versions
  of rows, which the pages read newest first (`tables.malloy`). Their columns change only with a person's full rebuild.
- **`is_sample` (boolean, not null) on every `pm_app_` table.** The score step writes `false`; the stubs write `true`.
  The app stamps any section whose rows say `true` as sample data. `pm_meta` and `pm_credits` may omit it.
- Times are UTC `TIMESTAMP`; days are `DATE`; prices are `DOUBLE` 0 to 1; money is `DOUBLE` US dollars, taker side
  only; shares and rates are 0 to 1; counts are `BIGINT`. Missing is null, never 0.
- Keys are unique (stated per table). Ties are broken on purpose (stated where a rank is stored).
- Values the app matches on:
  - `venue`: `kalshi`, `polymarket`, `polymarket_us`, `manifold`, and `all` where a row pools venues.
  - `category`: the harmonised categories in DESIGN.md, plus `all` where a row pools them.
  - `horizon`: `h730`, `h365`, `h180`, `h90`, `h30`, `h7`, `h1`, `open_plus_7`. h365 and h730 rest on few markets. The app
    shows "no record this far out" when a row has none.
  - `bin_lo`: the lower edge of a 10-cent price bin, `0.0` to `0.9`. The 0.9 bin includes 1.0.
- **The track record**, wherever a row carries one (`rec_*` columns): of scored, non-thin markets in the same
  `category` (all venues pooled, event-normalised prices), at the standard horizon nearest the row's days to its
  anchor (`days_to_anchor` on the board and the question page: the scheduled close, or an earlier decision time
  known in advance, DESIGN.md "Scoring rules") on a log
  scale (none past 1.5 times 730 days, and none when the bin holds fewer than 20 markets; then every `rec_*` is null),
  whose price fell in the same 10-cent
  bin: `rec_n` markets, `rec_yes_rate` the share that settled Yes (settled value averaged, voids excluded),
  `rec_lo`/`rec_hi` its 95% Wilson interval, `rec_base_rate` the share of Yes over all bins in that category and
  horizon. The model attaches it (`pm_record_cells` in `model/records.malloy`, joined in `model/pages.malloy`): a
  table stores only where to look it up, `record_horizon_at` (the nearest standard horizon) and `record_bin_at` (the
  price's bin). `tooling/parity.mjs` checks every record against the score step's own `pm_app_calibration`.

## Givens

| Given | Type | Default | Used by |
| --- | --- | --- | --- |
| `Q` | string | `fed-jan-2027` | the question page: `q_header`, `q_markets`, `q_path`, `q_news`, `q_record` |
| `CAT` | string | `all` | trust page: `track_grid`, `calibration_by_horizon`; question page: `q_record` |
| `HZ` | string | `h7` | trust page: `calibration_by_venue` |

Everything else is small enough to load whole; the page filters it in the browser and keeps the filter in the URL.

## Shared

### `pm_meta` (score): one row per venue, under 10 rows
| column | type | meaning |
| --- | --- | --- |
| venue | string | key |
| data_through_ts | timestamp | the newest price or trade time in that venue's tables. The app's "today" is the max over venues |
| markets | bigint | markets in `pm_markets_<venue>` |
| settled | bigint | of those, settled |
| scored_h7 | bigint | scored at h7 above the floors |
| thin_h7 | bigint | scored at h7 but below a floor, shown apart |

### `pm_credits` (open): as DESIGN.md defines it, one row per source
`source, gives, terms, link, attribution, data_through, permission` (`not needed under the stated licence`, `not
asked`, or `not asked, terms unclear`). The About page reads every column.

## The board (home)

### `pm_app_board`: one row per question x venue x outcome on the board; key (question_id, venue, outcome_label); under 400 rows
| column | type | meaning |
| --- | --- | --- |
| question_id | string | a slug the question page uses (`#/q/<question_id>`), stable across rebuilds |
| board_section | string | `politics`, `elections`, `fed_economy`, `world`, `culture`, `sports` |
| section_rank | bigint | order inside the section, 1 first (most premium in the last 7 days; ties by question_id) |
| title | string | the question in plain words, as the board shows it |
| outcome_label | string | the outcome for a multi-outcome question ("Cut 25 bp"); null for a yes/no question |
| outcome_rank | bigint | 1 for the highest-priced outcome of the question; the board shows ranks 1 to 3 |
| venue | string | |
| market_id | string | the venue's own id |
| url | string | the venue's market page, shown only as a source link |
| category | string | harmonised |
| is_lead | boolean | the venue row the board shows large (most premium in 7 days); the others sit beside it |
| price_now | double | the latest price, by the scoring rule's basis |
| price_basis | string | `midpoint` or `vwap_24h` |
| price_ts | timestamp | when `price_now` was taken |
| price_7d_ago | double | same basis, 7 days before `price_ts`; null if the market was not open |
| move_7d | double | `price_now - price_7d_ago` |
| premium_7d | double | premium paid in the last 7 days |
| open_interest | double | dollars, latest |
| scheduled_close_ts | timestamp | |
| days_to_close | double | from `price_ts` to `scheduled_close_ts` |
| anchor_ts | timestamp | the earlier of `scheduled_close_ts` and a decision time known in advance |
| days_to_anchor | double | from `price_ts` to `anchor_ts`; the record's distance |
| is_thin | boolean | below a floor now (premium under $1,000 or spread over 10 cents) |
| record_horizon_at | string | the standard horizon nearest `days_to_anchor`; null when none is near enough |
| record_bin_at | double | the price bin of `price_now` |
| outcome_key | string | the cross-venue outcome key (see `pm_app_q_markets`) |
| is_new | boolean | no price 7 days before (`price_7d_ago` null) |

The model adds, from the track record as defined above: `rec_horizon` (null when the cell has fewer than 20
markets), `rec_bin_lo`, `rec_n`, `rec_yes_rate`, `rec_lo`, `rec_hi`, `rec_base_rate`, `has_record` (a record is shown)
and `rec_verdict` (`about_right`: the price is inside the record's 95% range; `came_true_more`: below it;
`came_true_less`: above it; null with no record).
| is_sample | boolean | |

### `pm_app_spark`: market x day, the last 30 days, for every market in `pm_app_board` and `pm_app_movers`; key (venue, market_id, day); under 30,000 rows
`venue, market_id, day (date), price (double, the day's close on the scoring basis), is_sample`.

### `pm_app_movers`: the 20 largest 7-day moves; key rank; 20 rows
Markets open now that a reader would recognise: Kalshi with $100,000 or more premium in the 7 days, Polymarket with
Gamma's own week volume of 250,000 or more (contracts); mentions, combos and crypto strikes listed for under a day
left out; one row per question (event), its largest move. Ranked by `abs(move_7d)`, ties by notional_7d then
market_id. `rank, venue, market_id, question_id (null unless tracked), title (short: no "Will ...?", no week
boilerplate), outcome_label, category, price_now, price_7d_ago, move_7d, premium_7d (null on Polymarket unless known),
url, notional_7d, notional_7d_source, is_sample`.

## A question

### `pm_app_questions`: one row per tracked question; key question_id; under 200 rows
`question_id, title, short_title (under 40 characters, for the picker), category, board_section, kind (binary or
multi), blurb (the question's note, up to 299 characters: its first sentence says what settles it, the rest how the venues differ), scheduled_close_ts, n_venues, first_day (date of the earliest
price), news_terms (the GDELT query), wiki_article (title), is_sample`.

### `pm_app_q_markets`: question x venue x outcome; key (question_id, venue, outcome_label); under 1,000 rows
`question_id, venue, market_id, outcome_label, outcome_rank, category (the question's), price_now, price_7d_ago, price_basis,
scheduled_close_ts, days_to_close, anchor_ts and days_to_anchor (as on the board; the page states the record's
distance from `days_to_anchor`), rules (the venue's settlement rule, shortened to plain words, under 300
characters), settles_on (the source the venue names), same_contract (boolean from pm_matches: true when the rules
were hand-checked as the same), match_note (what differs, plain words; null when the same), volume_notional,
volume_premium, open_interest, url, is_thin, record_horizon_at, record_bin_at, outcome_key, is_sample`, and the
model adds the record as on the board. `rules` is each market's own text (Kalshi `rules_primary`); Polymarket's is
the event's. `outcome_key` (also in `pm_app_board` and `pm_app_q_path`) joins one outcome across venues: two markets
share it only when `pm_matches` reads them as the same contract with Kalshi's Yes paying when Polymarket's outcome
pays (the Kalshi ticker, lower case), or when a hand-checked pair in `pipeline/score/trust/outcome_pairs.txt` says so;
any other market keeps a key of its own (`<venue>:<market_id>`). `same_terms` (boolean) is false where the venue's own
rules contradict the question (a month, threshold or date; `pipeline/score/trust/venue_terms.txt`), with a
reader-facing `terms_note`; `same_contract` is then false too.

### `pm_app_q_path`: question x venue x outcome x day; key (question_id, venue, outcome_label, day); under 250,000 rows
Daily, from the question's first day; outcomes limited to the 4 highest-priced now.
`question_id, venue, outcome_label, day, price, premium (that day), outcome_key, is_sample`. Read with given `Q`.

### `pm_app_q_news`: question x day; key (question_id, day); under 80,000 rows
`question_id, day, news_articles (GDELT article count; null when not fetched), page_views (Wikipedia daily views of
wiki_article; null when none), is_sample`. Read with given `Q`.

## How far to trust a price

### `pm_scored` (score): one row per scored market and horizon; key (venue, market_id, horizon); about 1.8 million rows
Not a page table: the track records are measures over it (`model/records.malloy`), so any cut of them is a query.
`pipeline/score/trust/scored.py` writes it from `pm_horizon_scored`, keeping the rows that passed the scoring rules
(`is_scored`: a standard horizon, priced, not dropped, settled, not void). `venue, market_id, horizon, event_key
(venue:event, so a multi-outcome question counts once), category, question, outcome_label, url, currency, ts (when the
price was taken), anchor_ts, anchor_basis, days_to_anchor, scheduled_close_ts, answer_ts, settled_ts (when the venue
settled the market; Manifold's is the whole question's resolution; the daily refresh appends markets settled after the
newest stored), price (event-normalised),
price_raw (the venue's own), y (the settled value), is_thin, is_multi, spread, premium_to_date, base_rate (the Yes share
of its category and horizon, all venues, above the floor), fee and half_spread (per contract, what a buyer of Yes paid
the venue and the market: Kalshi's taker fee and half its quoted spread, else the bucket's median quoted spread;
Polymarket's fee where the market charged one), built_at, is_sample`. The trust page's queries
(`track_grid`, `calibration_by_horizon`, `calibration_by_venue`, `skill_grid`, `money`, `money_all`, `longshot`) and
the question page's `q_record` read it.

The score step still writes `pm_app_calibration`, `pm_app_skill`, `pm_app_money` and `pm_app_longshot`
(`calibration.py`): they do not load, and `tooling/parity.mjs` compares every number the model's queries return with
them.

### `pm_app_scoring`: scoring method x venue; key (method_key, venue); under 60 rows
`method_key, method_label, method_order, venue, n, brier, baseline_brier, is_sample`. Methods: last trade before
close (to show why it is never used), h1, h7, h30, open_plus_7, per event instead of per market (h7), all markets
including thin (h7), premium over $10,000 only (h7), from the listed close with no anchor (h7), after-answer prices
kept (h7). The horizon rows score one common set of markets; each other row reads "this choice moves Brier from
`baseline_brier` to `brier`" (`pipeline/score/trust/calibration.py` builds each method).

### `pm_app_mid_margin`: venue x final-margin band for the 2026 midterms; key (venue, band); under 20 rows
How often the venues' favourites won: every 2026 Senate, House and governor race a venue priced, the
favourite being the candidate priced highest at 9 a.m. ET on 3 Nov 2026, the margin the winner's final margin in
points (certified, else latest; from `pm_midterms_2026`). `venue (kalshi, polymarket, and all: each race once, priced
by the venue with the most premium), band (0_5, 5_15, over_15, and all), band_label, band_order, races, fav_wins,
win_rate, margin_source (certified, latest or mixed), is_sample`. Race-by-race detail stays in the midterms2026 app;
the page links to it.

### `pm_app_facts`: one row per stated number that lives in no other page table; key fact_key; under 100 rows
`fact_key, value (double), n (bigint, what the value rests on), note (plain words), is_sample`. Keys:
`led_news_n_checked`, `led_news_n_over_30`, `led_news_max_move_pts`, `led_news_median_move_pts` (strange page),
`poly_share_after_answer` (strange page), `listed_close_h7_markets` (trust page),
`same_contract_settled_differently` (business page), `led_news_n_fomc_statements`, `led_news_n_cpi_releases`,
`led_news_n_<venue>_<fomc|cpi>`, `led_news_max_move_detail` (the note names it); `funnel_<venue>_<listed|traded|paid_1k|
scored_h7|thin_h7>` (about page); `thin_h7_<venue>_<reason>`; `macro_<series>_top_bracket_hits`,
`macro_<series>_naive_hits`, `macro_<series>_top_bracket_hits_same_releases` (Fed page). Built by score-trust
(`pipeline/score/trust/facts.py`).

## The Fed and the economy

### `pm_app_fed_next`: next meeting: outcome x venue x day; key (outcome, venue, day); under 2,000 rows
`meeting_date (date), outcome (cut_50, cut_25, hold, hike_25, hike_50), outcome_label, outcome_order, venue, day,
price (raw: Kalshi daily VWAP, Polymarket end-of-day midpoint; an outcome's last price carried at most 3 days; on
Kalshi the last day equals the board's price), price_norm (the venue's outcomes scaled to sum to 1, only on days when
every listed outcome has a price; null otherwise), is_normalised, is_carried, is_sample`.

### `pm_app_fed_past`: past meeting x venue; key (meeting_date, venue); under 100 rows
`meeting_date, decision, decision_label, venue, price_1d, price_7d, price_30d (each the normalised price on the
outcome that happened, that many days before the statement), n_outcomes, is_sample`.

### `pm_app_macro`: release x bracket; key (series, reference_month, venue, bracket_lo); under 2,000 rows
`series (cpi_yoy, payrolls), series_label, unit (percent, thousand jobs), reference_month (date), release_ts,
first_print, venue, bracket_lo, bracket_hi (null for an open top bracket), bracket_label, price_1d (the day before
release, normalised), has_print (true for the bracket holding the first print), prev_print (the previous month's
first print), has_prev_print (true for the bracket holding it: the naive "same as last month" guess), is_sample`.

### `pm_app_release_hours`: series x event x hour before the number; key (series, event_id, hours_before); under 3,000 rows
Kalshi's Fed decisions (KXFEDDECISION), CPI (KXCPIYOY) and payrolls (KXPAYROLLS) events that settled, at 14 set hours
from a week before the number to the last hour before it (`pipeline/score/trust/release_hours.py` has the rules).
`series (fed, cpi, payrolls), series_label, event_id, release_ts (the FOMC statement or the BLS release; payrolls a
minute after Kalshi's close), hours_before (168, 120, 96, 72, 48, 36, 24, 18, 12, 6, 3, 2, 1, 0), n_markets (the event's
markets in doubt a week out, priced 5 to 95 cents, with a price at that hour), price_on_outcome (the price on the side
that happened, averaged over them), is_sample`. Rebuilt by a person; the daily refresh does not touch it.

## The business

### `pm_app_volume_month`: venue x month x category; key all three; under 3,000 rows
Taker side only. `venue, month (date, first day), category, category_group (sports, combos, politics (politics_us,
elections_us, world), economy (economy, fed, markets_finance), crypto, other), trades, notional, premium,
premium_ex_wash (Polymarket only; null elsewhere), open_interest_end, is_sample`. The current month is partial; the
app marks it from `pm_meta`.

### `pm_app_money_vs_trading`: category group, the last 30 days, all venues; key group; 6 rows
`category_group, group_label, share_premium, share_notional, share_open_interest, turnover_7d (premium in 7 days
over open interest), window_end (date), is_sample`.

### `pm_app_parlays`: a sample of combo prices; key combo_id; under 2,000 rows
Kalshi combos with every leg's price known at the same minute. `combo_id, n_legs, combo_price, legs_product,
ts, premium, is_sample`.

### `pm_app_two_prices`: price-gap bin over matched contracts; key gap_lo; under 50 rows
Kalshi minus Polymarket, same minute, contracts hand-checked as the same. `gap_lo (cents, -20 to 19 by 1; ends hold
beyond), n_pairs, fee_band_cents (the combined round-trip fee and half-spreads, one value repeated), inside_fee_band,
is_sample`.

### `pm_app_settle_diff`: matched pairs that settled differently or not at 0 or 1; key match_id; under 100 rows
`match_id, title, venue_a, settled_a, venue_b, settled_b, premium_total, note (plain words), is_sample`.

### `pm_app_venue_pairs`: matched pair x distance; key (match_id, horizon); under 5,000 rows
The same contract on Kalshi and Polymarket (`pm_matches`, same_contract), both scored above the money floor at the
same distance (h30, h7, h1 in `pm_scored`), priced within 24 hours of each other, and settled the same way at 0 or 1. `match_id, horizon, family, category,
question (Polymarket's), outcome_label, price_kalshi (Kalshi's price_raw on Polymarket's side), price_polymarket,
y, gap (the absolute difference), closer (kalshi, polymarket or tie: whose price was nearer y), is_sample`. Built by
`pipeline/score/business/venue_pairs.py`; rebuilt by a person; the daily refresh does not touch it.

### `pm_app_dates`: dated events for chart marks; key (day, label); under 60 rows
`day (date), label (under 40 characters), kind (court, regulator, venue), pages (comma list: business, strange),
link, is_sample`.

## Strange trading

### `pm_app_after_answer`: top 25 markets by share of premium after the answer; key rank; 25 rows
Markets with $100,000 or more premium. `rank, venue, market_id, title, trigger (price_over_99 or result_date),
answer_ts, premium_total, premium_after, share_after, days_after, is_sample`.

### `pm_app_wash_week`: week; key week; under 200 rows
Polymarket only. `week (date, Monday), premium, premium_wash, share_wash, is_sample`.

### `pm_app_whale_2024`: day, 1 to 31 Oct 2024 and to 6 Nov; key day; under 40 rows
`day, poly_price, kalshi_price, gap (poly minus kalshi, Trump wins), whale_net_buy (dollars, the four most active
wallets' net Yes buying that day), is_sample`.

### `pm_app_depth`: market x week since listing; key (market_key, week); under 1,500 rows
`market_key, market_label, venue, week (0 up), impact_cents_per_100k (price change per $100,000 of net buying,
median over that week's hours), premium_week, is_sample`.

## Built, not loaded

The pipeline also writes `pm_app_status_quo` (`pipeline/score/trust/calibration.py`), `pm_app_multi_sums`
(`pipeline/score/business/multi_sums.py`) and `pm_app_led_news` (`pipeline/score/business/led_news.py`). No page
reads them and they do not load; the strange page states the led-news finding from `pm_app_facts`.
