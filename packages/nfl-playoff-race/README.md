# NFL playoff race, 2026

Every team's chances of making the playoffs, winning its division and earning the first-round bye, from a
simulation of the rest of the 2026 regular season, and the remaining games that decide them.

## The questions

1. **Who is going to make it?** Each team's chance of a playoff spot, a division title and the #1 seed (the
   only bye in the 14-team format). Needs every result so far and the remaining schedule. Baseline: the 7 of 16
   spots per conference, 43.75% for a team picked at random.
   **Answer:** through week 13 (193 of 272 games played) San Francisco is all but in (>99.9%), with Buffalo at
   99.9% and Chicago at 98.5%; Seattle is a coin flip at 48.0%. Nobody has clinched yet. *Rests on:* nflverse
   schedules and results, nflverse teams.
2. **Who controls their own fate?** The teams that reach a goal by winning every remaining game, whatever else
   happens; and who has clinched or is out. Needs the schedule and the NFL's tiebreaking rules.
   **Answer:** 16 teams control their own playoff fate, 12 can still make it but need help, 4 are eliminated and 0
   have clinched. Baseline: 14 playoff spots. *Rests on:* the same two datasets and the win-out simulations.
3. **Which remaining games decide it?** For each team, the games whose result moves its odds most, its own and
   other teams'. Needs the simulation run game by game.
   **Answer:** the two biggest games left are CLE @ NYG in week 15 and LA @ SEA in week 16, each moving 1.01
   playoff spots across the league (a 1.00 swing is one whole spot changing hands). For Seattle, LA @ SEA is
   worth 69% with a win against 23% with a loss. *Rests on:* the simulation, split game by game.
4. **Which game this weekend matters most?** The next week's game with the largest total swing in playoff odds
   across all 32 teams between its two outcomes.
   **Answer:** NYG @ SEA in week 14: the Seahawks make the playoffs 57% of the time with a win and 30% with a
   loss, and 0.88 playoff spots change hands on its result, more than any other game this week (LA @ SF is next
   at 0.79). *Rests on:* the simulation, split game by game.

## Sources

| Dataset | Publisher | License | Source | Fetched | Rows kept | Shaping |
|---|---|---|---|---|---|---|
| NFL schedules and results | nflverse (nflverse-data `schedules` release, maintained from Lee Sharpe's nfldata) | CC BY 4.0 ([LICENSE](https://github.com/nflverse/nflverse-data/blob/main/LICENSE.md)) | [games.parquet](https://github.com/nflverse/nflverse-data/releases/tag/schedules) | 2026-12-11 | 272 of 7,548 (2026 regular season) | columns kept: ids, week, date, teams, scores, margin, location, division game, spread |
| NFL teams | nflverse (nflverse-data `teams` release) | CC BY 4.0 | [teams_colors_logos.csv](https://github.com/nflverse/nflverse-data/releases/tag/teams) | 2026-12-11 | 32 of 36 (drops OAK, SD, STL, LA duplicate abbreviations) | conference, division, colours |

Data reshaped. nflverse's `nfldata` repository states no license, so the data is taken from the
nflverse-data release, which is CC BY 4.0.

## How the odds are made

Each team gets a rating, in points against an average team on a neutral field, from a ridge regression of every
2026 game margin so far (penalty 5, so early blowouts don't dominate), with a home-field edge fitted at 0.81
points. A game's chance is the normal curve of the rating gap over a spread of 13.5 points.

The rest of the season is played out 21,000 times with random seed 20261211. In each, every remaining game is
decided by its chance, the standings are ranked with the NFL's tiebreakers, and seeds 1-7 are given in each
conference. A team's chance is its share of those seasons. A game's swing splits the seasons by its result and
sums each team's change in playoff chance between the two halves.

"Controls own fate" comes from 4,000 more simulations per team in which it wins every remaining game: if it reaches
the goal in all of them, it controls its fate. "Clinched" means it reached the goal in every one of the 21,000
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
- Thursday's week-14 game (MIN @ NE) had no result in the data when it was fetched, so it counts as unplayed.

## The card

- The thing: a football. The place: none fits a league spread over the country. The unit: a seven-team
  conference bracket.
- Picked: a football beside the bracket it is racing to, in the app's graphite and blue.

## Rebuild

```
pipeline/fetch.sh /tmp/raw                                   # nflverse release files
python3 -I pipeline/shape_games.py /tmp/raw /tmp/shaped      # games.parquet, 272 rows
python3 -I pipeline/simulate.py /tmp/raw /tmp/shaped         # odds, seeds, swings, sim_meta.json
```

Then load each Parquet file into a managed table in the `community` database:

| Table | Rows |
|---|---|
| `nfl_playoff_race__games` | 272 |
| `nfl_playoff_race__team_odds` | 32 |
| `nfl_playoff_race__seed_odds` | 256 |
| `nfl_playoff_race__game_swings` | 2,528 |

Built by Credible's app-builder.
