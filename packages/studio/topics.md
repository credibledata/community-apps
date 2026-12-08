# Topics for the next community apps

Updated 2026-12-08. To build one, pick the `app-builder` skill set in a chat and ask it to build the topic, naming its package. Reorder, edit, or
add a topic with `Added by:` your name.

## 1. Prices and the Fed's rate hike, by city

- Package: `inflation-and-rates`
- Talked about: The Fed is expected to raise rates at its December 8-9 meeting, with November's CPI out the next day, https://news.google.com/rss/articles/CBMilgFBVV95cUxPRXR2YUp5QlBSUElXcVZGb3hTM3lHUlFuSXdfUFhOMlg5LTNpVkFQTEhCMHJ2MFBvYTM0Q2VLUmxfNVlMY2hUQ0hFclpiSXNHejFqTU04YmU5cXBEMXFDY2tHV0RqX3hXc0NHQ19rMThUUXFmUUZiUmlGMVZfN2xGaUdId0ZXZ3JZeEVhYmhyR05UZ0xfMGc?oc=5 (AP), https://www.factcheck.org/2026/11/trumps-misguided-claim-that-they-waited-to-lower-gas-prices-until-after-the-midterms/ (FactCheck.org)
- Claim: President Trump has called the government's GDP figures "fake" and said gas prices were held up until after the midterms; FactCheck.org found no evidence for the first and called the second misguided, https://www.factcheck.org/2026/12/trump-offers-no-evidence-to-support-his-claims-of-fake-gdp-figures/
- Look up: how prices have risen in a reader's metro area and region, by category (food, rent, gasoline, energy)
- Date: FOMC decision December 9, November CPI December 10, 2026
- Data: Consumer Price Index series from the Bureau of Labor Statistics, public API v1 at https://api.bls.gov/publicAPI/v1/timeseries/data/ (no key, answered this run with October 2026 as latest), US federal government work (public domain); thousands of series (item by area, monthly since 1913 for the headline), each a few hundred to a thousand monthly rows
- More data: Federal funds effective rate and Treasury yields from the Federal Reserve Board's H.15 release, https://www.federalreserve.gov/datadownload/ (CSV, no key, answered this run through December 2026), public domain, joined by month, to set rates beside inflation
- More data: Weekly retail gasoline prices by region from the Energy Information Administration, https://www.eia.gov/dnav/pet/pet_pri_gnd_dcus_nus_w.htm (spreadsheet, no key), public domain, joined by region and week, to check the gas price claim
- Needs a key: none (BLS API v1 caps requests per day; a free v2 key would raise the cap but goes in the address, so it is not used)
- First screen: how far prices have risen since the Fed began hiking, with CPI's year-over-year line beside the federal funds rate
- Pages: a metro area, with its prices by category; a category (rent, food, gasoline) across metros; Compare metros; About the data
- Risk: bls.gov web pages refused this agent computer ("Access Denied") while the API answered; the daily request cap on API v1 means the series list must be chosen with care
- Added by: app-builder, 2026-12-08

## 2. Software flaws hackers are exploiting

- Package: `exploited-vulnerabilities`
- Talked about: Microsoft's December Patch Tuesday fixed 1,541 flaws including four zero days, and CISA gave agencies until December 10 to mitigate an unpatched Exchange flaw it added to its exploited list, https://news.google.com/rss/articles/CBMiuwFBVV95cUxQQkZTcTZQdGVSLXFuQ2RhSnFMNUV6OTg5OEhPYmpmTjBwTzV3UjdMZEEyQ2xEcTlaeHhDcmpKcmpRUW5ZQVdPaGNhOWhCblFnaGwyQVZWOFlQX0tzRUNtNWJaTU1keFpmb0pWek1aS3c0SFQ3NF9uU0J2eHFSTFB2aGVuRlJleEhJRzVBaTNpUWF4bC12eUkyVVdVM2RVTmpKN1RyYUM3QVlDYWtHR21sblNtUUY4dkZLcVRn?oc=5 (BleepingComputer), https://news.ycombinator.com/item?id=50807594 (Hacker News thread on HashiCorp's CI security update)
- Claim: none
- Look up: a vendor or product a reader runs (Microsoft Exchange, Fortinet, Ivanti, Chrome) and its exploited flaws, how fast they were added and whether ransomware used them
- Date: CISA's Exchange mitigation deadline December 10, 2026; this week's Patch Tuesday
- Data: Known Exploited Vulnerabilities catalog from CISA, https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json, CC0 1.0 per https://github.com/cisagov/kev-data/blob/develop/LICENSE; 1,815 rows (one per exploited CVE, catalog version 2026.12.08) with vendor, product, date added, due date and known ransomware use
- More data: EPSS daily exploit-probability scores from FIRST and Empirical Security, https://epss.empiricalsecurity.com/epss_scores-current.csv.gz, "published freely ... no registration required", attribution requested per https://www.first.org/epss/faq; about 300,000 CVEs a day with daily history, joined by CVE, to ask whether flaws were flagged before they were exploited
- More data: CVE records from NIST's National Vulnerability Database API, https://services.nvd.nist.gov/rest/json/cves/2.0, US government (public domain), 442,435 CVEs with severity scores, weakness types and publish dates, joined by CVE, to compare exploited flaws with all published ones
- Needs a key: none (NVD's free key only raises its rate limit and is not needed)
- First screen: how many flaws CISA has added to its exploited list each month, by vendor, with 2026 marked
- Pages: a vendor, with its products and flaws over time; a CVE, with its EPSS history before and after it was listed; Compare vendors; About the data
- Risk: NVD is slow without a key, so its full history runs as a job; EPSS history is one file per day
- Added by: app-builder, 2026-12-08

## 3. The NFL playoff race, game by game

- Package: `nfl-playoff-race`
- Talked about: With five weeks left, the playoff picture is shifting after Week 14, and power rankings ask whether the 49ers are "inevitable", https://news.google.com/rss/articles/CBMizwFBVV95cUxQQmgwa01VZm9qajEwLVgzdDItakE4c01TYlM1b05WR2FqeHU0X1J5SFdtdWd2U2ZlTnk2TzlraHNnTTV3Z0VUX2pWVUtfOFVJMGxRdnZYT1JjUjIyMWd5cHNoUHh2NThBMGFBbmdpbkJXWmlBb054STM5TDFFV28wSFpoVDVpazRzZ0NzYjhMZmEyLWdnT0Q1QXFLN0lVMlBJNjJTSzZqdG9zSi1UbDF2N0pjVmZESXpsVkRtTHRtVmFwTGxMNXpWYzFzYlFlaTQ?oc=5 (Yahoo Sports), https://news.google.com/rss/articles/CBMisAFBVV95cUxQdW5TUW8xd3l5bHlJVWUybWJuUFEzNlZZWnJFSHg0U2pjZS00NEtmNW9ETGpNTG1ITm5YTTQ3aUk3MDBXQ3VNNHhKbEVzMlJZNi1mZDRsSVNkajF5bzVudGpRT0hvMG9SNjJmdlhVYkZzUXpGdEFpYWpWTWdhU29DY1V4M1RLVkZENGpkZXFEQXkwa0xaWnlwY2FkZ3JBdW9yMGx4ck5xU2JtWThURUozZA?oc=5 (The Athletic power rankings)
- Claim: The Athletic asks whether the 49ers are "inevitable" as the NFC's top seed, a debate the record, point margins and remaining schedule can weigh
- Look up: a reader's team: its record, point margin, results against the spread, rest days and the strength of its remaining schedule
- Date: Week 15 on December 13-14; regular season ends January 10, 2027
- Data: NFL schedules and results from nflverse (Lee Sharpe's nfldata), https://github.com/nflverse/nflverse-data/releases/tag/schedules, CC BY 4.0 per the nflverse-data repository license; 7,548 games since 1999 including the rest of the 2026 season, with scores, spread and total lines, rest days, roof, surface, weather and quarterbacks
- More data: nflverse play-by-play, https://github.com/nflverse/nflverse-data/releases/tag/pbp, CC BY 4.0, one row per play since 1999 (about 50,000 a season), joined by game, for each team's efficiency (EPA per play)
- More data: nflverse injuries and weekly rosters, same releases and license, joined by team and week, for who missed which games
- Needs a key: none
- First screen: each team's point margin this season against its record, showing who has been lucky and who is better than its record
- Pages: a team, with its games, margins and remaining schedule; a game; Compare teams; About the data
- Risk: nflverse updates during the season, so the app needs a weekly refresh to stay current; the release's own license note should be read on each release it uses
- Added by: app-builder, 2026-12-08

## 4. The Christmas Eve supermoon

- Package: `supermoon-distances`
- Talked about: The December 24 full moon is reported as the closest and brightest since 2018, with the Geminid meteors peaking December 13, https://news.google.com/rss/articles/CBMiswFBVV95cUxNRHZ2ajBNb2hCSWROTG9VeE9fMG5IR2JSRjUtTU9ONV9kX1JraVItYzQ0cUUxeU14MTcwRl92UjYwdkdnajd0M1Z1a1UzVFlIQXEzVG1ER19SYmFaY1JuYmNqS1BiR0JmbHhFRFFGUU9ZbzRmR29yVktUOU5yRGtPRVdMdmJDZ1lrTGxrSHlFZVJJZXo0RjdySjhQT280bDFUOTlBVE40TVZTMEh3NXVPcXNpVdIBxwFBVV95cUxQcUtCcUdSajNZdFBONmRKRl90NmhJQi1mejM3SjBub3N1X0NDV082UjV0QnY0UjVOTkM5dWQ5emRHdEJwVy05LVB1ek1MOXJEWTBuWWZRQ1ZwUElEcTR5Y1I5dXBqVm1tR05FenRzcWFKRFZ2dmpWdlNDRW5maWx6enNaZmJrbGc3RjlQSXJtaGNyajFKR25LX1lmNURkazBTUUtYZEpuakdGelpScFlLMWc5V2NtLWFtY1lPTnhRUGlYSVpGenRz?oc=5 (MLive), https://news.google.com/rss/articles/CBMid0FVX3lxTFA4eVVBeF9ISFVaTnlORlN2RXpKVTZNMENnS3RyelBsNUF2cjUyaXNVZlRWUVF3WnAxNDVXUDBPQlJhdTNRcXJlSWlCOFJQaUN6cW9OQTlyc2J0dllZT2xNVU5qVGZqQmRWOGI4LW1SdW9HRkdDNVdj (BBC Sky at Night guide)
- Claim: MLive and Forbes report the Christmas Eve full moon as the biggest in eight years and the closest since 2018, https://news.google.com/rss/articles/CBMiwgFBVV95cUxOelN4amFLZE81RHVUUG5FUDFMamNoWmFqc3c4QWdSUk5uTzE2MDVsTk5GS1NJczFwdDBRUVRuYzlOV3N4SXdYb2xYRzBoTnBxREtqb3VyUDlJY25ueHlXYjJ5V3liX3VNNFczMlI5T1d5Z2xET2Y3WHJIdDBsdXhqWk1nZ3JDUHhnd2lyU21CME8yYVJSbUF6ODZ3TFJZaVdERzROTGFPZmo3NEM2OHdWbVRYdUhGem53NzJVdG1pSHlXdw?oc=5
- Look up: the full moon on a reader's birthday or any date, how close it was, and the next supermoon
- Date: full moon December 24, 2026 at 01:28 UTC (US Naval Observatory); Geminids December 13
- Data: Moon distance ephemeris from NASA JPL Horizons, https://ssd.jpl.nasa.gov/api/horizons.api (no key, answered this run), NASA; daily or hourly Earth-Moon distance for any span, about 73,000 daily rows for 1900-2100
- More data: Moon phase dates from the US Naval Observatory API, https://aa.usno.navy.mil/api/moon/phases/year?year=2026 (no key), US government (public domain), joined by date, to mark each full moon
- More data: Wikipedia daily page views for "Supermoon" and "Full moon" from Wikimedia, https://wikimedia.org/api/rest_v1/metrics/pageviews/, CC0, joined by date, to show how interest follows each supermoon
- Needs a key: none
- First screen: Earth-Moon distance at every full moon since 1900, with December 24, 2026 marked against 2018 and the next decade
- Pages: a year, with its full moons and distances; a full moon; About the data
- Risk: JPL's own use statement was not read this run (the about page names none); the data is computed rather than observed, so the app reads more as a calculator than a record
- Added by: app-builder, 2026-12-08

## 5. What the world read on Wikipedia in 2026

- Package: `wikipedia-attention-2026`
- Talked about: The Wikimedia Foundation published 2026's most-read English Wikipedia articles, with Grand Theft Auto VI's launch and The Game Awards this week among this week's culture stories, https://news.google.com/rss/articles/CBMiigFBVV95cUxQdUNyeFFnNlFiVTdWb284VUJ6MVJ4SXFUNGp6X251TGxncndCUGtET1FBMHZpaWdzN1BKeGg4aTRWTW44TFJpSXVuMmJfVHZxTFF5VlNoODhkOU9pdmtjTHA5SGprZUQwaFpZNVVZOGdnRDJ4UURhb2tYTVRqRDhYLVBka3I2R29jTnc?oc=5 (Wikimedia Foundation), https://news.google.com/rss/articles/CBMijAFBVV95cUxQdjZqaFl4ckZkWENmWmd1Q2R5d2dQc0YyRHRTbmNLOVBTanZ4ZVdqV2RpRkxTWERINEF3b0xwQjBLZGhlR3BuWFZXTDVZdk1zcnNHRS1mOUF6V3JIVVdDMG5BVkZVLUNwdEdHZ3FFbGRtczZKelo2MkVwRzVRcWJxQ2tlQWhxUXBMSHczS9IBkgFBVV95cUxPbU0xRHpQWVpIMGFqYjF6a0UyR2F2TTdHeFBqSXc5TklJUjlHWlBDT0VjZGxELWpGbldfS0RRNlFPeFpIdm5BSmx4OFRoY2dNS3ZFYWFSaHhBM3hpSWFpNENaNzJlaWJHa0VRYWE4Qk10Y0V0S2dybnJjV1Q0WlktRFdCSUF3VWlVWm1GNVBzNjBoZw?oc=5 (Wccftech on GTA VI sales)
- Claim: none
- Look up: any film, game, album, show, person or event and how many people read about it each day of 2026, against others of its kind
- Date: The Game Awards this week (previewed by Forbes and IGN on December 7-8), and the year-end lists running this month
- Data: Top viewed articles per day and per-article daily views from the Wikimedia REST API, https://wikimedia.org/api/rest_v1/metrics/pageviews/ (no key, answered this run through December 7, 2026), CC0 per portals list; top 1,000 articles a day, about 340,000 rows for 2026, and daily views for any article
- More data: Wikidata, https://query.wikidata.org/sparql, CC0, joined by article, to type each article (film, video game, album, athlete, event) and add release dates and genres
- More data: MusicBrainz releases, https://musicbrainz.org/doc/MusicBrainz_Database/Download, core data CC0, joined through Wikidata, for albums and artists
- Needs a key: none
- First screen: what kinds of things filled Wikipedia's daily top lists in 2026, by week, with the year's biggest spikes labelled
- Pages: an article, with its daily views and its kind; a kind (games, films, athletes); Compare articles; About the data
- Risk: the top lists include bot-like spikes the API does not filter fully; article titles change through redirects
- Added by: app-builder, 2026-12-08

## 6. Measles and school vaccine exemptions, by state

- Package: `measles-vaccine-exemptions`
- Talked about: States are urging CDC to raise its measles death count as the outbreak grows and the US has lost its elimination status, https://news.google.com/rss/articles/CBMisAFBVV95cUxQOC1KMU1wZmFMcFM2V0pleGRibGRJQWc3VHJIYzRsS0g2WnlBY2ZFdjc5OFFvQ1kzcEFZSnFMQmZ1NzdaU2d5UkxGSEFyNHlNWHRoWjhyYmY5aHdLN0QzUHM1WjZIWjdPR0owMVl1NTR6WHJIYV9faVJINGtiLU1kMTNwOTdOeW5zX2NGOW5KNnBiNEtHR2JFWldrcnFyRUNpYWJ5VjdOY2xJaWszanNIZQ?oc=5 (The Washington Post), https://www.factcheck.org/2026/11/with-measles-no-longer-eliminated-politicians-point-fingers/ (FactCheck.org)
- Claim: Politicians of both parties blame each other for the loss of measles elimination, as FactCheck.org reports; HHS Secretary Kennedy says the US is "committed to regaining measles elimination status" (The Hill)
- Look up: a reader's state: its kindergarten MMR coverage and exemption rate by school year, and measles detections in its wastewater
- Date: this week, as states press CDC on the death count (December 8) and CDC posts its weekly update on Wednesdays
- Data: Vaccination Coverage and Exemptions among Kindergartners from CDC's National Center for Immunization and Respiratory Diseases, https://data.cdc.gov/Vaccinations/Vaccination-Coverage-and-Exemptions-among-Kinderga/ijqb-a7ye, a federal compilation of state reports (license field blank; credited as a CDC compilation per dataset-scout's licenses.md); 8,753 rows by state, school year and vaccine
- More data: CDC Wastewater Data for Measles, https://data.cdc.gov/d/akvg-8vrb, CDC (license field blank, same treatment), 87,740 samples by site, county and date, updated December 4, 2026, joined by state and week, as an early signal of spread
- More data: Census Bureau state population estimates, public domain, joined by state, for rates
- Needs a key: none
- First screen: kindergarten MMR exemption rates by state over the last decade, with the 95% coverage line marked
- Pages: a state, with its coverage, exemptions and wastewater detections; Compare states; About the data
- Risk: CDC's weekly measles case counts (cdc.gov JSON) refused this agent computer, so cases by state may need another route; wastewater sites cover only part of the country
- Added by: app-builder, 2026-12-08
