# Where to look

Starting points. Most serve data without a key; a source that needs one is usable only when the environment holds
that key (`SKILL.md`). Record each dataset's own terms as `sources.md` says. A URL here is a starting point, not a
promise that it still answers.

## General catalogs

| Portal | Search | Notes |
|---|---|---|
| data.gov (US) | `https://catalog.data.gov/search?q=<terms>` | A web page, not an API: the old CKAN API under `/api/3/` answers 404. Read each dataset's page for its license and download links. Federal works are public domain; state and city datasets listed here carry their own licenses. |
| data.europa.eu (EU) | `https://data.europa.eu/api/hub/search/search?q=<terms>&filter=dataset&limit=20` | Each dataset names its license. |
| data.gov.uk | `https://data.gov.uk/api/action/package_search?q=<terms>` | CKAN. Most are OGL v3. |

## Statistics offices and international bodies

| Source | Good for | Access |
|---|---|---|
| World Bank Indicators | country-level economics, health, population, by year | `https://api.worldbank.org/v2/country/<iso3 or all>/indicator/<code>?format=json&per_page=20000`; search indicators at `https://api.worldbank.org/v2/indicator?format=json&per_page=100&source=2` |
| Eurostat | EU countries and regions, often monthly | `https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/<dataset>?format=JSON` |
| US Census Bureau | US population, business and housing by geography | `https://api.census.gov/data/...`; small requests need no key. It can be slow or unreachable; give it one try with a timeout and move on. |
| US Bureau of Labor Statistics | US prices, jobs and wages | public API v1, no key, limited requests per day |
| US Energy Information Administration | energy prices and production | The API takes its key in the address, which Credible cannot add: use the spreadsheet on each series' page, which needs none. Public domain. |
| OECD | country comparisons | `https://sdmx.oecd.org/public/rest/data/...`; check the dataset's terms |

## Topic sources

| Source | Good for | Notes |
|---|---|---|
| USGS earthquake feeds | earthquakes worldwide, last hour to last 30 days | `https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php`; public domain |
| NOAA NCEI | climate and weather records | Several APIs need a token; the bulk CSV files do not. Public domain. |
| CDC data portal | US public health | `https://data.cdc.gov`, a Socrata portal; read each dataset's license |
| City portals (NYC, Chicago, San Francisco, and others) | local services, safety, transport | Socrata: `https://<portal>/resource/<id>.csv?$limit=50000`; license per dataset |
| Our World in Data | long-run global series | `https://ourworldindata.org/grapher/<chart>.csv`; their own work is CC BY 4.0, but check each series' original source |

## Money, work and companies

Public records that agencies publish carry subjects people argue about: pay, prices, companies, complaints. Several
name people (filers' contacts): keep companies, places and amounts, never a person's name, as `SKILL.md`
says.

| Source | Good for | Notes |
|---|---|---|
| SEC EDGAR | company filings and financial statements | `https://data.sec.gov/api/xbrl/frames/...` and `https://www.sec.gov/cgi-bin/browse-edgar`; public domain. SEC refuses a request whose `User-Agent` gives no contact email, so it is usable only when the environment holds a key for `www.sec.gov` and `data.sec.gov` sent as the `User-Agent` header, added like any key; never write an address into a script. At most 10 requests a second. |
| US Department of Labor, foreign labor certification (H-1B and other visa filings) | wages employers file by job, employer and city | `https://www.dol.gov/agencies/eta/foreign-labor/performance`, yearly and quarterly spreadsheets; public domain |
| CFPB Consumer Complaint Database | complaints about banks, lenders and card issuers, by company and product, updated daily | `https://www.consumerfinance.gov/data-research/consumer-complaints/`; public domain |
| FDIC BankFind | every US bank's deposits, branches and failures | `https://banks.data.fdic.gov/api/institutions?limit=10`; public domain |

## Sport

| Source | Good for | Notes |
|---|---|---|
| nflverse | NFL play-by-play since 1999, schedules, rosters, player and team stats | `https://github.com/nflverse/nflverse-data/releases`, CSV and Parquet per season; each release names its license, most CC BY 4.0 |
| Lahman Baseball Database | every MLB season since 1871: teams, players, batting, pitching, salaries | `https://sabr.org/lahman-database/`; CC BY-SA 3.0, share-alike |
| Retrosheet | MLB game logs and play-by-play back to the 1910s | `https://www.retrosheet.org/`; free to use with its own notice kept in the app, as its site says |

## Space and science

| Source | Good for | Notes |
|---|---|---|
| NASA Exoplanet Archive | every confirmed planet beyond the Sun, its star and how it was found | `https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=<ADQL>&format=csv`; NASA, asks for an acknowledgement |
| JPL Small-Body Database and close approaches | asteroids and comets, and their close approaches to Earth | `https://ssd-api.jpl.nasa.gov/cad.api` and `https://ssd-api.jpl.nasa.gov/sbdb_query.api`; NASA |
| GCAT, General Catalog of Artificial Space Objects | every orbital launch and satellite since 1957 | `https://planet4589.org/space/gcat/`, tab-separated files; CC BY 4.0 |

## Technology and the web

| Source | Good for | Notes |
|---|---|---|
| Stack Exchange data dump | questions, answers and tags on Stack Overflow and the other sites | `https://archive.org/details/stackexchange`; CC BY-SA 4.0, share-alike; large, so take one site or a recent span |
| GH Archive | every public GitHub event, by hour | `https://www.gharchive.org/`, hourly JSON files; read its terms on the site before using it as a core |

## Culture, travel and places

| Source | Good for | Notes |
|---|---|---|
| MusicBrainz | artists, releases and recordings | `https://musicbrainz.org/doc/MusicBrainz_Database/Download`; the core data is CC0 |
| OurAirports | every airport, runway and frequency in the world | `https://ourairports.com/data/`, CSV; public domain |
| OpenStreetMap | places, roads and buildings anywhere | Overpass API, `https://overpass-api.de/api/interpreter`; ODbL |

## Wikimedia

| Source | Good for | Notes |
|---|---|---|
| Wikipedia tables | lists and results the field keeps there (elections, sports, launches) | Text and tables are CC BY-SA 4.0: share-alike. Read each table's own citations: the original source may carry other terms. |
| Wikidata | facts about companies, places and works | `https://query.wikidata.org/sparql`; CC0 |
| Wikipedia page views | how much people read about a subject, by day | `https://wikimedia.org/api/rest_v1/metrics/pageviews/...`; CC0 |

## Not usable

Kaggle (needs a login), anything behind a sign-up form or terms to accept, a key the environment does not hold,
paywalled reports, and scraped tables from news sites.

## What others report

For a claim people argue about, the bodies that publish their own counts. These are reported figures (`sources.md`):
quoted as theirs, never merged with measured data.

| Source | Good for | Notes |
|---|---|---|
| Platform transparency centres (Meta, Google and YouTube, TikTok, LinkedIn, Reddit, X) | accounts and content removed, by reason and quarter | Each has its own pages; several offer a CSV. Definitions change between reports. |
| Companies' yearly reports and studies (security, advertising, streaming, analytics firms) | a share or a count the company measured on its own traffic or customers | A PDF or a blog post. Read the method note: the company sells what it measures. |
| Cloudflare Radar | traffic by bots and people, by country and over time | `https://radar.cloudflare.com`; its API needs a key. |
| Regulators' and trade bodies' studies | a sector's own count (fraud, spam, complaints) | Often one edition; check for an earlier one before calling it a trend. |
