# Sharing NFL Playoff Race 2026

Post date 2026-12-11 (UTC), campaign nfl-playoff-race-1211, results through week 13 of the 2026 season.

## LinkedIn

Week 14's biggest NFL game is Giants at Seahawks. In 21,000 simulations of the rest of the season, Seattle makes the playoffs 57% of the time with a win and 30% with a loss.

No other game this week moves as much: 0.88 playoff spots change hands across the league on its result. Sixteen teams control their own fate after week 13, 12 need help, 4 are out, and nobody has clinched.

We built an app that plays out the season so you can open any team, see its chances of a playoff spot, a division title and the first-round bye, and find the remaining games that swing them most, its own and others'.

The schedules and results are nflverse's open data (CC BY 4.0), through week 13: 193 of 272 games played. The odds come from a simple rating model, not injuries or betting lines.

https://community.app.credibledata.com/community-apps/nfl-playoff-race/latest/data-apps/index.html?utm_source=linkedin&utm_medium=social&utm_campaign=nfl-playoff-race-1211

#NFL #DataViz

## X

Week 14's biggest NFL game is Giants at Seahawks. In 21,000 simulations of the rest of the season, Seattle makes the playoffs 57% of the time with a win and 30% with a loss. Every team's odds, from nflverse data through week 13: https://community.app.credibledata.com/community-apps/nfl-playoff-race/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=nfl-playoff-race-1211
252 characters

## Alternative hooks

LinkedIn: Sixteen NFL teams can win their way into the playoffs with no help after week 13. Twelve more still have a path but need other results to go their way, 4 are out, and nobody has clinched yet.

X: 16 NFL teams control their own playoff fate after week 13; 12 need help, 4 are out and nobody has clinched. Every team's odds and the games that decide them, from 21,000 simulations on nflverse data: https://community.app.credibledata.com/community-apps/nfl-playoff-race/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=nfl-playoff-race-1211
223 characters

## Image

The Overview, `#/`: the headline and the "What rides on this week's biggest game" chart, with Seattle's +27 pts bar at the top. Shoot at 1200 x 627, light mode, headline and chart in frame.

Alt text: Bar chart of how Giants at Seahawks in week 14 moves six teams' playoff chances. Seattle makes the playoffs 57% of the time with a win and 30% with a loss, from 21,000 simulations of the 2026 NFL season through week 13.

## Facts

- Seattle 57% with a win, 30% with a loss; 0.88 playoff spots change hands: `run: swings -> top_game_swings` (p_playoffs_if_home_wins 0.574, p_playoffs_if_away_wins 0.303, game_swing 0.878). The Overview headline and lead chart.
- 16 control their own fate, 12 need help, 4 eliminated, 0 clinched: `run: teams -> kpis`. The Overview's "The race in numbers".
- Through week 13, 193 of 272 games: `run: games -> season_kpis`. The Overview's subhead and the masthead.

## Ledger rows

```sql
-- campaign, app, channel, account, posted_at, url, impressions, platform_clicks, numbers_read_on
, ('nfl-playoff-race-1211', 'nfl-playoff-race', 'linkedin / social', '<account>', timestamp '2026-12-11 17:00:00', null, null, null, null)
, ('nfl-playoff-race-1211', 'nfl-playoff-race', 'x / social', '<account>', timestamp '2026-12-11 17:00:00', null, null, null, null)
```

## Before posting

Check each number against the Overview (the headline, the lead chart and "The race in numbers"). Open each link once in a private window and see the app load. Check the image shows 57% and 30%. The odds are for week 14 only: once its games are played, rebuild before posting, and if the date moves, change it in both links and both ledger rows.
