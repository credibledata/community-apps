# NFL playoff race, 2026

Every team's chances of making the playoffs, winning its division, earning the first-round bye, winning its
conference and the Super Bowl, or landing a top draft pick, from 100,000 simulations of the rest of the 2026
season through the playoffs; how those chances moved week by week; the remaining games that decide them; and a
view where the reader picks this week's winners.

## The questions

1. **Who is going to make it?** Each team's chance of a playoff spot, a division title and the #1 seed (the
   only bye in the 14-team format). Needs every result so far and the remaining schedule. Baseline: the 7 of 16
   spots per conference, 43.75% for a team picked at random.
   **Answer:** through week 13 plus Thursday's week-14 game (194 of 272 games played) San Francisco is all but in
   (>99.9%), with Buffalo at 99.98%, Minnesota at 99.0% and Kansas City at 98.6%; Seattle is a coin flip at 46.9%.
   Nobody has clinched yet. *Rests on:* nflverse schedules and results, nflverse teams.
2. **Who wins the conference and the Super Bowl?** Each simulated season is played on through the bracket.
   Baseline: 1 in 16 (6.25%) to win a conference, 1 in 32 (3.1%) to win the Super Bowl.
   **Answer:** San Francisco (11-1) wins the NFC 34.1% of the time and the Super Bowl 18.3%; Buffalo (10-2) wins
   the AFC 27.4% and the Super Bowl 14.6%, ahead of Jacksonville (19.3%, 10.5%) and Kansas City (17.7%, 9.5%).
   *Rests on:* the simulation, run through the playoffs.
3. **Who controls their own fate?** The teams that reach a goal by winning every remaining game, whatever else
   happens; and who has clinched or is out. Needs the schedule and the NFL's tiebreaking rules.
   **Answer:** 15 teams control their own playoff fate, 13 can still make it but need help, 4 are eliminated and 0
   have clinched. Baseline: 14 playoff spots. *Rests on:* the same two datasets and the win-out simulations.
4. **Which remaining games decide it?** For each team, the games whose result moves its odds most, its own and
   other teams'. Needs the simulation run game by game.
   **Answer:** the two biggest games left are CLE @ NYG in week 15 (0.99 playoff spots change hands on its result)
   and LA @ SEA in week 16 (0.98); a 1.00 swing is one whole spot changing hands. *Rests on:* the simulation,
   split game by game.
5. **Which game this weekend matters most?** The next week's game with the largest total swing in playoff odds
   across all 32 teams between its two outcomes.
   **Answer:** NYG @ SEA in week 14: the Seahawks make the playoffs 56% of the time with a win and 29% with a
   loss, and 0.84 playoff spots change hands on its result, more than any other game this week (ATL @ CLE is next
   at 0.75). *Rests on:* the simulation, split game by game.
6. **How has each team's chance moved?** Each week's point is computed as of that week, from the results known
   then, not looked back on. **Answer:** Seattle has hovered near a coin flip all season: 46.3% after week 1
   (1-0), 46.7% after week 9 (5-4) and 47.8% after week 13 (7-5), while its division chance fell from 22.7% to
   0.03%. *Rests on:* the simulation re-run as of every week (20,000 seasons each).
7. **Who gets the top draft pick?** For the 18 teams that miss the playoffs, the chance of the first pick and of
   a top-five pick. Baseline: 1 in 18 (5.6%) for the first pick.
   **Answer:** the Chargers (1-11) get the first pick 51.2% of the time and a top-five pick 97.8% (average pick
   1.9); Miami (1-11) 32.5% and 95.6%; Tennessee (2-10) 14.2% and 90.7%. *Rests on:* the simulation's final
   standings.
8. **What if I pick the winners?** The reader picks up to 5 of this week's results and the chances are
   recounted over only the stored seasons that match. Five picks leave a few thousand of the 100,000 seasons
   (2,143 in one test), so a result with fewer than about 1,000 matching seasons is flagged as rough.
   *Rests on:* the 100,000 stored play-throughs, queried live.

## Sources

| Dataset | Publisher | License | Source | Fetched | Rows kept | Shaping |
|---|---|---|---|---|---|---|
| NFL schedules and results | nflverse (nflverse-data `schedules` release, maintained from Lee Sharpe's nfldata) | CC BY 4.0 ([LICENSE](https://github.com/nflverse/nflverse-data/blob/main/LICENSE.md)) | [games.parquet](https://github.com/nflverse/nflverse-data/releases/tag/schedules) | 2026-12-11 | 272 of 7,548 (2026 regular season) | columns kept: ids, week, date, teams, scores, margin, location, division game, spread |
| NFL teams | nflverse (nflverse-data `teams` release) | CC BY 4.0 | [teams_colors_logos.csv](https://github.com/nflverse/nflverse-data/releases/tag/teams) | 2026-12-11 | 32 of 36 (drops OAK, SD, STL, LA duplicate abbreviations) | conference, division, colours |

Data reshaped. nflverse's `nfldata` repository states no license, so the data is taken from the
nflverse-data release, which is CC BY 4.0.

No supplemental source fits. FiveThirtyEight's NFL Elo ratings (CC BY 4.0) stopped before 2026; the betting
spread is already in the nflverse schedules file, and other odds feeds have no open licence or need a key;
Open-Meteo weather (CC BY 4.0) would answer none of the questions, because the ratings ignore weather.

## How the odds are made

Each team gets a rating, in points against an average team on a neutral field, from a ridge regression of every
2026 game margin so far (penalty 5, so early blowouts don't dominate), with a fitted home-field edge. A game's
chance is the normal curve of the rating gap over a spread of 13.5 points. Each simulated season draws its own
ratings from the regression's posterior, so the odds carry the doubt in the ratings as well as in the games.

The rest of the season is played out 100,000 times with random seed 20261211. In each, every remaining game is
decided by its chance, the standings are ranked with the NFL's tiebreakers, and seeds 1-7 are given in each
conference. The bracket is then played: wild card 2 v 7, 3 v 6 and 4 v 5 at the higher seed, the divisional
round reseeded with the #1 seed hosting the lowest seed left, the conference final at the higher seed and the
Super Bowl on a neutral field. The 18 teams that miss the playoffs are given draft picks 1-18 by worst record,
then lower strength of schedule, then a coin flip. A team's chance is its share of those seasons. A game's swing
splits the seasons by its result and sums each team's change in playoff chance between the two halves.

Each season's results for the next week's games are stored with its outcome for every team (100,000 x 32 rows),
which is what "Pick the winners" filters. The week-by-week history re-runs 20,000 seasons as of each week played,
using only the results known then.

"Controls own fate" comes from 4,000 more simulations per team in which it wins every remaining game: if it reaches
the goal in all of them, it controls its fate. "Clinched" means it reached the goal in every one of the 100,000
seasons and in every rival's win-out runs; "Eliminated" means it never did, even winning out.

### Cross-source check

The 32 teams in the schedules match the 32 current teams in nflverse's teams file, each in one of 8 divisions of
4 (checked in the model: 8 divisions, 4 teams each), and the 272 games are the 17-game schedule of 32 teams
(32 x 17 / 2).

### Caveats

- Fate, clinch and elimination flags are simulation tests, not proofs: a path in fewer than about 1 in 4,000
  seasons can be missed.
- Tiebreakers follow the NFL order (head-to-head, division record, common games, conference record, strength of
  victory, strength of schedule); net points and touchdowns are skipped and a coin flip settles the rest.
- No ties are simulated in remaining games; ties already played count as half a win.
- Ratings are fixed for the rest of the season: no injuries, rest or weather.
- The draft order skips the NFL's division and conference tiebreaks between teams with the same record and
  strength of schedule; a coin flip settles them.
- A week's history point uses 20,000 seasons, so it can sit a point or so from the 100,000-season figure.

## The card

- The thing: a football. The place: none fits a league spread over the country. The unit: a seven-team
  conference bracket.
- Picked: a football beside the bracket it is racing to, in the app's graphite and blue.

## Refresh

The app refreshes itself on the NFL week's cadence: Monday, Tuesday and Friday at 15:00 UTC (after Sunday's,
Monday's and Thursday's games), through the `refresh` workflow. Each run fetches nflverse, re-simulates and
appends a run to these tables in the `community` database, which the model reads at the newest finished run:
`live.nfl_playoff_race__games`, `__team_odds`, `__seed_odds`, `__game_swings`, `__week_games`, `__sim_picks`,
`__team_history` and `refresh_runs`. A run writes about 103,500 rows, nearly all of them the 100,000 stored seasons.

Runs per year: 3 a week over the 18 weeks of the regular season is 3 x 18 = 54 runs; the schedule keeps firing
through the 5 weeks of playoffs (3 x 5 = 15 more) unless it is switched off, 69 in all. At about 103,500 rows a
run, that is about 5.6 million rows over the regular season and 7.1 million if left on through the Super Bowl.
The schedule needs a person to switch it on.

## Rebuild

```
pipeline/fetch.sh /tmp/raw                                   # nflverse release files
python3 -I pipeline/shape_games.py /tmp/raw /tmp/shaped      # games.parquet, 272 rows
python3 -I pipeline/simulate.py /tmp/raw /tmp/shaped         # odds, seeds, swings, sim_meta.json
```

Then `pipeline/refresh.sh` appends each Parquet file as one run of the live tables above (schema `live` of the
`community` database). The earlier one-off tables there (`community.nfl_playoff_race__games`, `__team_odds`,
`__seed_odds`, `__game_swings`) are no longer read.

Built by Credible's app-builder.
