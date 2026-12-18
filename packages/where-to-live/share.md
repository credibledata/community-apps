# Sharing Where to live

Post date 2026-12-18, campaign where-to-live-1218; home values through November 2026, moves through the IRS 2023-2024 files, climate normals 1991-2020.

## LinkedIn

Tell it you want mild summers, winters around 25°F, some snow and a $350,000 home, and the best of all 3,144 US counties is Buncombe County, North Carolina, at 87 out of 100.

Ask for a big city with mild weather and rent up to $2,500 instead, and Multnomah County, Oregon comes first at 97.

We built an app for this. Set what matters to you, from July heat to property tax to a National Park nearby, and every county is scored and mapped. Open any county to see why it fits, what it gives up, and how many more days over 95°F the climate models add by mid-century.

The data is public: the Census Bureau, NOAA, FEMA's National Risk Index (not endorsed by FEMA), Zillow, the IRS and others. A county's numbers are averages over the whole county.

https://community.app.credibledata.com/community-apps/where-to-live/latest/data-apps/index.html?utm_source=linkedin&utm_medium=social&utm_campaign=where-to-live-1218

#OpenData #Housing

## X

Want a big city, mild weather and rent up to $2,500? Of all 3,144 US counties, Multnomah County, Oregon scores 97 of 100. Set your own wishes and see every county scored, from Census, NOAA, FEMA and Zillow data. https://community.app.credibledata.com/community-apps/where-to-live/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=where-to-live-1218

235 characters, counting the link as 23.

## Alternative hooks

LinkedIn opening: Among US counties of 100,000 people or more, Charlotte County, Florida gains the most heat by mid-century: about 51 more days over 95°F a year than the same climate models give for 1991 to 2020.

X: Cheap homes come with trade-offs. The cheapest fifth of US counties sits around 30 in 100 for family doctors per person and 26 in 100 for homes online; the priciest fifth, 72 and 81. See which cheap counties beat it: https://community.app.credibledata.com/community-apps/where-to-live/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=where-to-live-1218 (240 characters)

## Image

The first screen, `#/`, light mode, at 1200 x 627: the headline naming Buncombe County, NC at 87, the map of every county by match, and the top matches beside it.

Alt text: Map of all 3,144 US counties shaded by how well each fits a balanced set of wishes, with a ranked list beside it. The best match is Buncombe County, North Carolina, at 87 out of 100.

## Facts

- 3,144 counties, Buncombe County, NC at 87: `match -> kpis` and `match -> top_matches` with the model's default givens; the first screen's headline.
- Multnomah County, OR at 97: `match -> top_matches` with the app's "Big city, mild weather" start; the headline after pressing that button.
- Charlotte County, FL, about 51 more days over 95°F: `run: county -> { where: hot_days_95f_added is not null and population >= 100000; select: county_label, hot_days_95f_added; order_by: hot_days_95f_added desc; limit: 20 }`; the 2050 view's "Big places heating up most".
- Cheapest fifth 30 and 26, priciest 72 and 81: the Explore view's trade-off card (average place among counties by home value fifth).
- Home values through November 2026: `county -> data_facts`, `zillow_latest_month`; the header's "Home values through Nov 2026".

## Ledger rows

```sql
-- campaign, app, channel, account, posted_at, url, impressions, platform_clicks, numbers_read_on
, ('where-to-live-1218', 'where-to-live', 'linkedin / social', '<account>', timestamp '2026-12-18 17:00:00', null, null, null, null)
, ('where-to-live-1218', 'where-to-live', 'x / social', '<account>', timestamp '2026-12-18 17:00:00', null, null, null, null)
```

## Before posting

Check each number against the app on the view named under Facts; the app is not yet published, so check it after the merge on the community environment. Open each link once in a private window and see the app load. Check the image shows Buncombe County and 87. If the date moves, change it in the links and the ledger rows.
