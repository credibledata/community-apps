# Sharing NFL Playoff Race 2026

Post date 2026-12-11 (UTC), campaign nfl-playoff-race-1211, results through week 13 of the 2026 season.

## LinkedIn

Week 14's biggest NFL game is Giants at Seahawks. In 100,000 simulations of the rest of the season, Seattle makes the playoffs 56% of the time with a win and 29% with a loss.

No other game this week moves as much: 0.84 playoff spots change hands across the league on its result. Fifteen teams control their own fate, 13 need help, 4 are out, and nobody has clinched. San Francisco wins the Super Bowl in 18.3% of the simulated seasons, Buffalo in 14.6%.

We built an app that plays out the season so you can open any team, see its chances of a playoff spot, a division title, the bye, the conference and the Super Bowl (or the first draft pick), watch them move week by week, and pick this week's winners to see the odds recount.

The schedules and results are nflverse's open data (CC BY 4.0), through week 13 and Thursday's week-14 game: 194 of 272 games played. The odds come from a simple rating model, not injuries or betting lines.

https://community.app.credibledata.com/community-apps/nfl-playoff-race/latest/data-apps/index.html?utm_source=linkedin&utm_medium=social&utm_campaign=nfl-playoff-race-1211

#NFL #DataViz

## X

Week 14's biggest NFL game is Giants at Seahawks. In 100,000 simulations of the rest of the season, Seattle makes the playoffs 56% of the time with a win and 29% with a loss. Every team's odds, from nflverse data through week 13: https://community.app.credibledata.com/community-apps/nfl-playoff-race/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=nfl-playoff-race-1211
252 characters

## Alternative hooks

LinkedIn: Fifteen NFL teams can win their way into the playoffs with no help after week 13. Thirteen more still have a path but need other results to go their way, 4 are out, and nobody has clinched yet.

X: 15 NFL teams control their own playoff fate after week 13; 13 need help, 4 are out and nobody has clinched. Every team's odds and the games that decide them, from 100,000 simulations on nflverse data: https://community.app.credibledata.com/community-apps/nfl-playoff-race/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=nfl-playoff-race-1211
223 characters

## Image

The Overview, `#/`: the headline and the "What rides on this week's biggest game" chart, with Seattle's +27 pts bar at the top. Shoot at 1200 x 627, light mode, headline and chart in frame.

Alt text: Bar chart of how Giants at Seahawks in week 14 moves six teams' playoff chances. Seattle makes the playoffs 56% of the time with a win and 29% with a loss, from 100,000 simulations of the 2026 NFL season through week 13.

## Facts

- Seattle 56% with a win, 29% with a loss; 0.84 playoff spots change hands: `run: swings -> this_week` and `run: swings -> top_game_swings` (game_swing 0.844). The Overview headline and lead chart.
- 15 control their own fate, 13 need help, 4 eliminated, 0 clinched: `run: teams -> kpis`. The Overview's "The race in numbers".
- SF 18.3%, BUF 14.6% to win the Super Bowl: `run: teams -> bracket_odds`. The Overview's bracket card.
- Through week 13 plus 1 game of week 14, 194 of 272 games: `run: games -> season_kpis`. The Overview's subhead and the masthead.

## Ledger rows

```sql
-- campaign, app, channel, account, posted_at, url, impressions, platform_clicks, numbers_read_on
, ('nfl-playoff-race-1211', 'nfl-playoff-race', 'linkedin / social', '<account>', timestamp '2026-12-11 17:00:00', null, null, null, null)
, ('nfl-playoff-race-1211', 'nfl-playoff-race', 'x / social', '<account>', timestamp '2026-12-11 17:00:00', null, null, null, null)
```

## Before posting

Check each number against the Overview (the headline, the lead chart and "The race in numbers"). Open each link once in a private window and see the app load. Check the image shows 56% and 29%. The odds are for week 14 only: once its games are played, rebuild before posting, and if the date moves, change it in both links and both ledger rows.
