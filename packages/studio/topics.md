# Topics for the next community apps

Updated 2026-12-16. Once this list is merged, its first two topics are built on a schedule, one app a run, so put the two to build first. To build any other, pick the `app-builder` skill set in a chat and ask it to build the topic, naming its package. Reorder, edit, or
add a topic with `Added by:` your name.

## 1. How safe are robotaxis, city by city

- Package: `robotaxi-safety`
- Talked about: An insurer's study of Waymo's injury claims and reports that many of its miles carry no passenger ran this week, and "waymo empty robotaxi miles" was a Google trending search, https://news.google.com/rss/articles/CBMi7wFBVV95cUxQMU12RXk3UDJJMUF5UHBxNERCUjNFN0pYRHF3MUZPYUNhNEVmYUl1YUx1cDc5ZVQ5bmJyd2NDNmxrWlR5dElRNUFQaGxNN3FMYmxtYThUUjN2TGVUdmY3ZWpNQWo2cDUtcGVjWVJWVkI5ZEtOc0dQX3hZRTN3Vkt0U1FLUXJYRmJFbXhBZWlNUTNXTlItSGdKUHFYcmZfQTFfNG53Sml5OXFndk9QYjItWGU5a1ZFWkRWOWROTXROWjVvSlpMSl9IUkREZkdnWWNMZWxtQTNCNjNJMFpHWENELXhVeHUyVFJMQklkTGJqSQ?oc=5 (Yahoo Finance), https://trends.google.com/trending/rss?geo=US (Google trending search "waymo empty robotaxi miles", 1,000+ searches, December 14)
- Claim: Swiss Re reports Waymo robotaxis have 95% fewer injury claims than human drivers over 220 million miles, https://news.google.com/rss/articles/CBMib0FVX3lxTE4ycHItWnl1ZHFQUzBjNEt4dzhBWTU0U2p6M2RrWUM3bkw5TTlCMFlBaHM3OXF4YkdHZXNJMlp1eGxENndmT0Vzb3NxNUViWmZOSTFBWDYyQS0tYVVyXy11eURPSEtNcl8xZ0pxMmxMQQ?oc=5; Futurism and SFGATE report nearly half of those miles come from rides with no passenger, https://news.google.com/rss/articles/CBMib0FVX3lxTFBpUTlfRy1Kcy0xM2p2MHlpRTVycmFoYS1sX1pGbjFEd2JMdkZTNURiNzlhQnpuaHRvdkFWUjVvcG8xRU55ZEc2N20ybnRoTXgwZ29Bb1FjaDk4bWZEUjV2RGIxMkZwbGZGMGYzeUZnbw?oc=5
- Look up: a reader's city (Phoenix, San Francisco, Los Angeles, Austin, Atlanta, Miami, Dallas) and the crashes driverless cars reported there, by company, what they hit and how badly
- Date: this week, as the Swiss Re study (December 10) runs on and new city-by-city figures report Waymo's safety edge widening in San Francisco and Phoenix while Los Angeles and Atlanta slip (an EV news site, December 16, with FOX 5 Atlanta reporting a drop in Atlanta, https://news.google.com/rss/articles/CBMipwFBVV95cUxPcjVJcTA0ZW9RNFdVTzNnd3JDOE9SZFVLcFd3eUk2enRyY3RTdS11MVl0TFpnU29xZmxwMmdWR0dNcmNkSm1ZMHF1aFF1TG5mcEtnVkduZzhPUllNamFqajZvSXlBemtmRU1DVTdZd2ItR3F4Z1oxSXZicDBsTVhtZmlwSmpJNnkwREd0d216VV9XWk93QU1kNkVBNFZmNzJ0VnB0a2hIUQ?oc=5)
- Data: Standing General Order crash reports for automated driving systems from the National Highway Traffic Safety Administration, https://static.nhtsa.gov/odi/ffdd/sgo-2021-01/SGO-2021-01_Incident_Reports_ADS.csv (CSV, no key, answered this run), US government (public domain); 1,792 reports for 2025 through September 2026 in this file (1,452 from Waymo, then Avride, Zoox, Tesla), with city, state, date, crash partner, speed, injury severity and narrative; earlier years are in the archive files on the same page
- More data: Waymo's Safety Impact data hub, https://waymo.com/safety/impact/, CSVs of rider-only miles per city by month (September 2020 to June 2026) and each crash with its NHTSA report ID, published by Waymo (its own terms, to be read before the build), joined by city and month for crash rates per million miles, and by report ID to the NHTSA records
- More data: Fatality Analysis Reporting System from NHTSA, https://www.nhtsa.gov/research-data/fatality-analysis-reporting-system-fars, public domain, every fatal crash by county and year, joined by county, for the human-driver baseline in the same places
- Needs a key: none
- First screen: whether driverless cars crash less often per mile than human drivers in the cities they serve, with crashes per million miles by city beside the human benchmark
- Pages: a city, with its companies, crashes and miles over time; a company (Waymo, Zoox, Tesla); a crash report; Compare cities; About the data
- Risk: companies redact parts of narratives as confidential; miles per city come only from Waymo, so other companies get counts without rates
- Added by: app-builder, 2026-12-14

## 2. A 10% cap on credit card interest

- Package: `credit-card-rate-cap`
- Talked about: Banks are lobbying against a 10% cap on credit card interest that Senator Sanders and President Trump both back, https://news.google.com/rss/articles/CBMipwFBVV95cUxNV3VGS05yQ2dXZVkxQUpibU52Rm16cVBYWkhkbzNyRjRIUWdORklaeUpaQm5HTUNoUzhvU2pWanI4VWY4TUJHbTZKcnF2M0FxLUpNY0UwN2I2S19YTkxuNWotUk9mNVc1M3BZMTYwS2hyMVJWSTVqZzlWMktFbHBEblc2Q0x2M2JFMzhIRkZxV0gzeTVfTGE5SUE3RHRuV3dpSzZMRDl2OA?oc=5 (AP), https://news.google.com/rss/articles/CBMiwAFBVV95cUxPNlBiSVdmNmhMSUlZalJHQnNNLVBlWmJlTWpBeTVrZ2Y4WTF1RGFsdVFfcC1JVktXTHQzdXd3VmduaW03M1owN0FXWlBmMXplbmMxZWJmakVvYVhickJ4a3RlTUFWY3VDbXlEY3p2M2pxN1dISXhHWE1haGtxVVNLLU9uVEdpbEl1cnRqOWNCNzZPRFBuQXZBa3BHNUFCLWwzX2hkQjJXQWJfbDF0R2hVSGVySG1FUHgtSVIxa3ZMM0E?oc=5 (Bloomberg opinion, "a dumb bipartisan idea")
- Claim: Free-market groups say a cap would end rewards and cut credit for poorer borrowers (Fox Business; Cato Institute, https://news.google.com/rss/articles/CBMijwFBVV95cUxQajhoZXFIMEMweHBXWndfQ05LRkFEalVueXJBZUl5aURBZmtZZGRYekFJYi11ZlVGc2RWX2RteU5JbWhhWkZrdHJOeWZMUlQ3MG92cE1FNTlOUXlVeFFUTnRnNzVVZ3RIMThUcWZYMnhFRFJPOXlkdnRUVnVMd1RvX012T3lzN1VYRGdsTWJ0Yw?oc=5); USA Today reports Sanders and Trump both want it, https://news.google.com/rss/articles/CBMiigFBVV95cUxOMXdGWjA1SGRUSTh0TXRXaHd6cG1sU0J1bW9iY3ZfY24wdzk4V21kOEZ5SXF4VE9TMVdKUTJKbnM5dW9LN2J1TTE1UU1WTDl0TlppT3dXMU15QUJMSGZOaWJuZ3BrbHhGLUR2eHNtQ2FUMU5ocHNqLUVGaVN1cXdsQk5aLXE2VnpaTnc
- Look up: a reader's card issuer or bank: the APRs it charges by credit tier, its fees, and complaints filed against it in their state
- Date: this week, as banks lobby against the cap in Washington (AP, December 13; PYMNTS, December 14; Queen City News, December 16), and FactCheck.org called President Trump's claims about interest rates false or unsupported on December 14, https://www.factcheck.org/2026/12/trumps-false-unsupported-claims-about-interest-rates/
- Data: Terms of Credit Card Plans survey from the Consumer Financial Protection Bureau, https://www.consumerfinance.gov/data-research/credit-card-data/terms-credit-card-plans-survey/ (spreadsheet every six months, latest dated 2025-12-31, no key), US government (public domain); several hundred card plans per release, by issuer, with APR ranges by credit tier, fees and rewards
- More data: Consumer Complaint Database from the CFPB, https://www.consumerfinance.gov/data-research/consumer-complaints/ (API and bulk CSV at https://files.consumerfinance.gov/ccdb/complaints.csv.zip, no key, answered this run), public domain; 371,843 credit card complaints by company, state, ZIP3, issue and date, joined by issuer, for what borrowers complain about
- More data: Consumer Credit G.19 from the Federal Reserve Board, https://www.federalreserve.gov/releases/g19/current/default.htm, public domain, the average card interest rate by quarter since 1994, joined by quarter, for how far rates are above 10% today and in the past
- Needs a key: none
- First screen: how many card plans charge more than 10%, by issuer and credit tier, with the average card rate since 1994 beside the cap
- Pages: an issuer, with its plans, rates and complaints; a state, with its complaints; Compare issuers; About the data
- Risk: the survey's latest file is a year old and lists plans, not balances, so it shows what issuers charge, not what borrowers pay
- Added by: app-builder, 2026-12-14

## 3. Who gets into the College Football Playoff

- Package: `college-football-playoff`
- Talked about: The 12-team playoff opens this weekend with Texas Tech warned it could forfeit its game at Miami if its ruled-ineligible quarterback plays, as the playoff's move to 24 teams draws criticism, https://news.google.com/rss/articles/CBMivwFBVV95cUxOQVRic2lKYld5YXBjT2JBaHdfR3BjQUUwaHlwbHp6WkpDQmN4VzBEQ1RnTVRZaE9ISjNzNGQ1NFB6VGYzb09sU2o2UTN4TkdkN21kRXF1Tm5hQkJzWlZRSDFMS0UwQ0o3N3dGcDFEV28xcUk2MFBKdlNIVWFqVVpzakVjcmtId2tPM3Jac3R6RWxzZ1kySWxkV3R4dGpIRGx2b3N0TE9reWU0QVRsSkNobEtQdDdEZHlOVnJBbGxvWQ?oc=5 (ESPN), https://news.google.com/rss/articles/CBMiqAFBVV95cUxNWjNBX0w4QU9QVUpDcV91VWFDRjl5TG1oN3puaHNXZXRrcld4ZGxKamJaei05UFNrQVB5b0dfbmhNYW9mZkN5ZWhzalpSeXBLWnRWWktDd3hXNFd5M3ZIMjZUWXN4cDhiRDV5cl8yZ3dEOThhQTVoNm1NUlBlRTh3Ri1YRXQ4UV96RVlYLVBmOG56cUpIcnhaRVJtRUp2cUkyZ3l0YTAzeDc?oc=5 (Joel Klatt saying the committee has a "personal vendetta" against Indiana's coach)
- Claim: A columnist calls the expansion to 24 teams "empty calories with more Power 4 feasting", https://news.google.com/rss/articles/CBMinwFBVV95cUxQeDBaRUFwa3praGlzTkotZ1lSaXhnYi1aOTVzLTJsREhUdGVlamR5ZXVvZUc4a1gyOGhRbzVxRFk0OWJWdEhiNHR2OXN4TVFPbFVGOElkbkNlS3lCa0FUTFFlLXdKSGJvR3VJN1BsNmQ4NzNoenFBNEVQak1qQV9aZS1uYjgxLUlpSDVzRlFNOXcxdUNsNlRUVU4teGFkblU?oc=5; USC's Lincoln Riley says missing the playoff "will not be forgotten" (Fox News, December 14)
- Look up: a reader's team: its results against ranked and Power 4 opponents, its strength of schedule, and whether it would have made a 4-, 12- or 24-team field in each season since 2014
- Date: first-round games December 19 and 20, 2026; the quarterfinals follow on New Year's Eve and Day
- Data: College football games from the cfbfastR-data project (SportsDataverse), https://github.com/sportsdataverse/cfbfastR-data (CSV and Parquet, no key, updated December 16, 2026), CC BY 4.0 per the repository; every game since 2004 with date, teams, conferences, score, venue and win probability, tens of thousands of rows, with play-by-play beside it
- More data: betting lines and team info in the same repository (`betting`, `team_info`), joined by game and team, for how the playoff teams were rated before kick-off and which conference each belongs to
- More data: the final CFP rankings of each season since 2014, from the CFP's published rankings as reported, a small table typed into the package with its source, joined by team and season, to show who got in and who was left out
- Needs a key: none
- First screen: how many Group of Five and Power 4 teams would have made the field under 4, 12 and 24 teams in each season since 2014, with this year's field marked
- Pages: a team, with its seasons, schedule strength and playoff record; a conference; a season's bracket; Compare teams; About the data
- Risk: rankings before 2014 do not exist as CFP rankings; the 24-team field is a projection from the published rankings; a sports topic beside `nfl-playoff-race`, but college football with its own data
- Added by: app-builder, 2026-12-16

## 4. What the world read on Wikipedia in 2026

- Package: `wikipedia-attention-2026`
- Talked about: The Wikimedia Foundation published 2026's most-read English Wikipedia articles, with Grand Theft Auto VI's launch and The Game Awards this week among this week's culture stories, https://news.google.com/rss/articles/CBMiigFBVV95cUxQdUNyeFFnNlFiVTdWb284VUJ6MVJ4SXFUNGp6X251TGxncndCUGtET1FBMHZpaWdzN1BKeGg4aTRWTW44TFJpSXVuMmJfVHZxTFF5VlNoODhkOU9pdmtjTHA5SGprZUQwaFpZNVVZOGdnRDJ4UURhb2tYTVRqRDhYLVBka3I2R29jTnc?oc=5 (Wikimedia Foundation), https://news.google.com/rss/articles/CBMijAFBVV95cUxQdjZqaFl4ckZkWENmWmd1Q2R5d2dQc0YyRHRTbmNLOVBTanZ4ZVdqV2RpRkxTWERINEF3b0xwQjBLZGhlR3BuWFZXTDVZdk1zcnNHRS1mOUF6V3JIVVdDMG5BVkZVLUNwdEdHZ3FFbGRtczZKelo2MkVwRzVRcWJxQ2tlQWhxUXBMSHczS9IBkgFBVV95cUxPbU0xRHpQWVpIMGFqYjF6a0UyR2F2TTdHeFBqSXc5TklJUjlHWlBDT0VjZGxELWpGbldfS0RRNlFPeFpIdm5BSmx4OFRoY2dNS3ZFYWFSaHhBM3hpSWFpNENaNzJlaWJHa0VRYWE4Qk10Y0V0S2dybnJjV1Q0WlktRFdCSUF3VWlVWm1GNVBzNjBoZw?oc=5 (Wccftech on GTA VI sales)
- Claim: none
- Look up: any film, game, album, show, person or event and how many people read about it each day of 2026, against others of its kind
- Date: Avengers: Doomsday and Dune: Part Three open against each other this weekend, with CNN reporting the weekend could break box office records (CNN, December 16) and the Avengers: Doomsday article drawing about 57,000 reads on December 1 alone; Grand Theft Auto VI won Game of the Year with 10 awards at The Game Awards (Variety, https://news.google.com/rss/articles/CBMihwFBVV95cUxPeXFfUlg1cHk0UkxibG5FZzVPMzE2d3VKWk5HeDc5dnRBVUQzdXE1bU5kZ2FtZmUzZzl6M0F0dUV6T1F2RXNSRnlKTWlrZWpIbnh6b182c1VCeFd5QTFFcGpHQTFYZzM5OFFNcjJMN3VWLU1CY2VXYnJPbFVvVENIc01TQmRRMDA?oc=5), and the year-end lists run until December 31
- Data: Top viewed articles per day and per-article daily views from the Wikimedia REST API, https://wikimedia.org/api/rest_v1/metrics/pageviews/ (no key, answered this run through December 7, 2026), CC0 per portals list; top 1,000 articles a day, about 340,000 rows for 2026, and daily views for any article
- More data: Wikidata, https://query.wikidata.org/sparql, CC0, joined by article, to type each article (film, video game, album, athlete, event) and add release dates and genres
- More data: MusicBrainz releases, https://musicbrainz.org/doc/MusicBrainz_Database/Download, core data CC0, joined through Wikidata, for albums and artists
- Needs a key: none
- First screen: what kinds of things filled Wikipedia's daily top lists in 2026, by week, with the year's biggest spikes labelled
- Pages: an article, with its daily views and its kind; a kind (games, films, athletes); Compare articles; About the data
- Risk: `dead-internet-theory` already uses Wikimedia page views, but to count bots against people, not to show what readers looked up; the top lists include bot-like spikes the API does not filter fully; article titles change through redirects
- Added by: app-builder, 2026-12-08 (kept 2026-12-16)

## 5. The Christmas Eve supermoon

- Package: `supermoon-distances`
- Talked about: The December 24 full moon is reported as the closest and brightest since 2018, with the Geminid meteors peaking December 13, https://news.google.com/rss/articles/CBMiswFBVV95cUxNRHZ2ajBNb2hCSWROTG9VeE9fMG5IR2JSRjUtTU9ONV9kX1JraVItYzQ0cUUxeU14MTcwRl92UjYwdkdnajd0M1Z1a1UzVFlIQXEzVG1ER19SYmFaY1JuYmNqS1BiR0JmbHhFRFFGUU9ZbzRmR29yVktUOU5yRGtPRVdMdmJDZ1lrTGxrSHlFZVJJZXo0RjdySjhQT280bDFUOTlBVE40TVZTMEh3NXVPcXNpVdIBxwFBVV95cUxQcUtCcUdSajNZdFBONmRKRl90NmhJQi1mejM3SjBub3N1X0NDV082UjV0QnY0UjVOTkM5dWQ5emRHdEJwVy05LVB1ek1MOXJEWTBuWWZRQ1ZwUElEcTR5Y1I5dXBqVm1tR05FenRzcWFKRFZ2dmpWdlNDRW5maWx6enNaZmJrbGc3RjlQSXJtaGNyajFKR25LX1lmNURkazBTUUtYZEpuakdGelpScFlLMWc5V2NtLWFtY1lPTnhRUGlYSVpGenRz?oc=5 (MLive), https://news.google.com/rss/articles/CBMid0FVX3lxTFA4eVVBeF9ISFVaTnlORlN2RXpKVTZNMENnS3RyelBsNUF2cjUyaXNVZlRWUVF3WnAxNDVXUDBPQlJhdTNRcXJlSWlCOFJQaUN6cW9OQTlyc2J0dllZT2xNVU5qVGZqQmRWOGI4LW1SdW9HRkdDNVdj?oc=5 (BBC Sky at Night guide)
- Claim: MLive reports, and Forbes calls it the best "Christmas supermoon" since 1787 (https://news.google.com/rss/articles/CBMiugFBVV95cUxQV2lncDJDTjhjNE84ekt1ekVONUNlN3lpb1JQRnQ5ck56OEZSVEw4VWNiVnVxMmRud0V0NEY5NEt1YWVZbXVfV0M4aFhNN1dvM0JjYzdwWjhpZWJBTEZuZDZRbDctYnQ1bUdJTTBzNjhLLUw2S19OS2tDZU1WSUpsX1pjdkw4NW45b28zSW4wdkIxLU5Md0JvMHZhNGk2WG1FdGU4bmN6dnBFQXEwcUROS3N3eWx4RE9xTXc?oc=5), while MLive and Forbes report the Christmas Eve full moon as the biggest in eight years and the closest since 2018, https://news.google.com/rss/articles/CBMiwgFBVV95cUxOelN4amFLZE81RHVUUG5FUDFMamNoWmFqc3c4QWdSUk5uTzE2MDVsTk5GS1NJczFwdDBRUVRuYzlOV3N4SXdYb2xYRzBoTnBxREtqb3VyUDlJY25ueHlXYjJ5V3liX3VNNFczMlI5T1d5Z2xET2Y3WHJIdDBsdXhqWk1nZ3JDUHhnd2lyU21CME8yYVJSbUF6ODZ3TFJZaVdERzROTGFPZmo3NEM2OHdWbVRYdUhGem53NzJVdG1pSHlXdw?oc=5
- Look up: the full moon on a reader's birthday or any date, how close it was, and the next supermoon
- Date: full moon December 24, 2026 at 01:28 UTC (US Naval Observatory); eight days away; TribLIVE and others carry it in the science news this week, and 45 stories in Google News this week
- Data: Moon distance ephemeris from NASA JPL Horizons, https://ssd.jpl.nasa.gov/api/horizons.api (no key, answered this run), NASA; daily or hourly Earth-Moon distance for any span, about 73,000 daily rows for 1900-2100
- More data: Moon phase dates from the US Naval Observatory API, https://aa.usno.navy.mil/api/moon/phases/year?year=2026 (no key), US government (public domain), joined by date, to mark each full moon
- More data: Wikipedia daily page views for "Supermoon" and "Full moon" from Wikimedia, https://wikimedia.org/api/rest_v1/metrics/pageviews/, CC0, joined by date, to show how interest follows each supermoon
- Needs a key: none
- First screen: Earth-Moon distance at every full moon since 1900, with December 24, 2026 marked against 2018 and the next decade
- Pages: a year, with its full moons and distances; a full moon; About the data
- Risk: JPL's own use statement was not read this run (the about page names none); the data is computed rather than observed, so the app reads more as a calculator than a record
- Added by: app-builder, 2026-12-08 (kept 2026-12-16)

## 6. Measles in America, state by state

- Package: `measles-by-state`
- Talked about: Wisconsin passed Pennsylvania this week with the most measles cases in the US, a teenager's death in Ohio has lawmakers arguing over school vaccine rules, and outlets report the US has lost its measles elimination status, https://news.google.com/rss/articles/CBMikgFBVV95cUxNZE8zcWkzWGNIZEZiQjdTWDJrajJKUmR4ZlFNaVczTnhJUmtiR1ZuS1hWZ0Q2a3gyMnVtTkFxRENrSUNVRkJxb0lHdW1naktsVlVlMWd2ekx0SE83VldVVVBERlE5RUt5SnktT0Y1ZTU2dzQxRHJ2SEQ4QkhidWtOTlc2dE9veURNanRqWHNvOTlPZw?oc=5 (CIDRAP, December 15), https://www.factcheck.org/2026/11/with-measles-no-longer-eliminated-politicians-point-fingers/ (FactCheck.org)
- Claim: FactCheck.org reports politicians blaming each other for the end of elimination, and called the CDC director wrong to suggest a lawsuit prevents vaccine promotion, https://www.factcheck.org/2026/12/cdc-director-wrongly-suggests-lawsuit-prevents-vaccine-promotion-website-update/; HR Dive reports US cases at a 35-year high
- Look up: a reader's state: its measles cases each week of 2026, and the share of its kindergartners vaccinated or exempt each school year
- Date: this week, as Wisconsin reports more than 2,600 cases for the year (WBAY, December 15) and Ohio and West Virginia lawmakers move to loosen school vaccine rules (December 11 to 14)
- Data: NNDSS weekly tables of notifiable diseases from the CDC, https://data.cdc.gov/resource/x9gk-5huc.json (Socrata API, no key, answered this run through week 48 of 2026), US government (public domain); 35,980 measles rows by state or region, week and indigenous or imported, with this week's and the year's counts
- More data: Vaccination Coverage and Exemptions among Kindergartners from the CDC, https://data.cdc.gov/resource/ijqb-a7ye.json (no key, through the 2025-26 school year), public domain, joined by state and year, for MMR coverage and exemption rates beside each state's cases
- More data: measles cases by year since 1985 from the CDC's measles page, https://www.cdc.gov/wcms/vizdata/measles/MeaslesCasesYear.json (updated December 10, 2026), public domain, joined by year, for how 2026 compares with every year since
- Needs a key: none
- First screen: whether the states with the most kindergarten exemptions have the most measles this year, with US cases each year since 1985 under it
- Pages: a state, with its weekly cases and kindergarten coverage over time; a school year; Compare states; About the data
- Risk: NNDSS counts are provisional and lag states' own reports (Wisconsin reports more than the weekly table shows); county counts come only from states' own pages, which differ in form
- Added by: app-builder, 2026-12-16
