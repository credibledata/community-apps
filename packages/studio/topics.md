# Topics for the next community apps

Updated 2026-12-21. Once this list is merged, its first two topics are built on a schedule, one app a run, so put the two to build first. To build any other, pick the `app-builder` skill set in a chat and ask it to build the topic, naming its package. Reorder, edit, or
add a topic with `Added by:` your name.

## 1. A $50 million cap on college sports

- Package: `college-sports-cap`
- Talked about: The House passed an amended Protect College Sports Act and it faces a tight deadline in the Senate, with a $50 million cap on what schools pay athletes leading USA Today's sports page this morning, https://news.google.com/rss/articles/CBMi1AFBVV95cUxPeUdIZFJHeEdERWZTZ2FXak1Qc1JFQ3Z2bmVlN0JxME54VW1sN0hRZXRISFNlZFlSOVlZVTVHVVBKYzJacjJ6SnQtQ2lrOWRic1FCd2F6RTlMd2VvRVdxZHlYbWZqcW1YemxIZXhmTFMwVFM3Mk43ZUlRQi1VTi1lYWJ6bWdOTUNZOXFCOUhkNkctUHFVV0ZlbFJpQmxCWWpLTVM3MDUxU2lqN20wMkdGUVlGQTZGU0NCVC1zaC1pcGlwZS0xUk9hMDhwV3hnbDg2anBraw?oc=5 (USA Today, December 21), https://news.google.com/rss/articles/CBMilAFBVV95cUxNdjFhR0N2R21UMU8zTnNzeWtLbHhqdFJoa1VJRktWSXQ3Q2ZRUFNKckl3R0tIWk5hamNnLXhQc2hLRGY4eUxPalpTaVRib3FKbDZwLW5iRU5DWXk0WDk0VUVzbTVuMzdPZ1NfRDVFWmNGYVg3aFJwRTFNLUFyWHJiLUFlMEhyS3gxQUc4NVRHWGNWNkN2?oc=5 (The Athletic, December 16)
- Claim: USA Today reports the cap, transfer limits and a warning mean "college sports is in for a shock"; Fortune reports Congress is also trying to cap coaches' buyouts after a fired coach is set to collect $48 million
- Look up: a reader's school: what its athletic department earns and spends, by sport, against the $50 million cap, and how that compares with its conference
- Date: this week, as the bill goes back to the Senate before the session ends (The Athletic, December 16; USA Today, December 21)
- Data: Equity in Athletics Data Analysis from the US Department of Education, https://ope.ed.gov/athletics/api/dataFiles/fileList (zipped Excel, no key, 2024-25 the latest, answered this run), US government (public domain); about 2,000 schools a year with a row for each sport, revenue, expenses, coaches' pay and participants, every year since 2000-01
- More data: IPEDS institutional characteristics from NCES, https://nces.ed.gov/ipeds/datacenter/DataFiles.aspx, public domain, joined by school (UNITID), for enrollment, tuition and state beside athletic spending
- More data: the conference each school plays in, from the same EADA files' classification field, joined by school and year, for Power 4 against everyone else; payments to athletes under the House settlement are not in public data and stay open
- Needs a key: none
- First screen: how many schools spend more than $50 million on athletics, and which, with athletic spending by conference since 2001 under it
- Pages: a school, with its sports, revenue, spending and pay over time; a sport; a conference; Compare schools; About the data
- Risk: EADA lags a year (2024-25 is the latest) and reports what schools spend, not what they pay athletes; a sport topic beside `nfl-playoff-race` and `snow-and-skiing`, but on money, not results
- Added by: app-builder, 2026-12-21

## 2. Is Hollywood losing its film jobs

- Package: `hollywood-production-exodus`
- Talked about: Annie Potts said her "Young Sheldon" crew are driving Ubers and losing their insurance as production leaves California, carried by Deadline, TheWrap and Entertainment Weekly, while California reports its tax credit funded 439 productions, https://news.google.com/rss/articles/CBMinAFBVV95cUxPS0pXN05zTDJkWmpmSVRSbE1NYkhmNmF1U1lhTGlKdWs0Vm13NGNCX081OVI3anVOdFo0MTg1TUlydEdfVXZqNDV3RmFCVFVmWFFQOUo3ZUtKc2s2VjlOU3lNOENxUDlMMmxZSXVFSmRqS1pRbm1QX3l2OERPQThaR2hjbll3UXdjU3lfeWFUMkV5SlltcmQxU1V5bkg?oc=5 (Deadline, December 20), https://news.google.com/rss/articles/CBMiigFBVV95cUxPMGdTWlZmNVdTT1JJTU9ncjA2RjRRSmxGcnd6YUVKSV9iaHg0MTNqOS1TRzRjZEJDendTMzZLZmRrRzhYVkZXSzFTdXI3eERZeXpIdldaUUxQOG1jeTZxQ2VZTU5sQnFTVEV0RXBwWjBiZVMxeHljYjFuMUh3Qm55TjFObkU2VTFNYmc?oc=5 (Beverly Press, December 17)
- Claim: Annie Potts says Hollywood jobs are disappearing as production leaves California (Deadline, TheWrap); California's Film Commission says its expanded tax credit has funded 439 productions (Beverly Press)
- Look up: a reader's state or county: its film and TV production jobs, studios and wages each quarter since 2014, against Los Angeles, Georgia, New Mexico and New York
- Date: this week, as the story runs from Saturday's interviews (December 20 and 21); BLS's next county release covers 2026's third quarter
- Data: Quarterly Census of Employment and Wages from the Bureau of Labor Statistics, industry 512110 (motion picture and video production), https://data.bls.gov/cew/data/api/2026/2/industry/512110.csv (CSV, no key, answered this run through 2026's second quarter), US government (public domain); about 1,800 county and state rows a quarter with establishments, monthly jobs and wages, every quarter since 2014 in the same API
- More data: the same QCEW for industries 512191 (post-production) and 711510 (independent artists), joined by county and quarter, for the crews around the shoots
- More data: California Film Commission's approved tax credit projects, https://film.ca.gov/tax-credit/, State of California, the projects, their spending and jobs by year, joined by year, for what the credit bought; the page moved this run (404), so its new address is found at build
- Needs a key: none
- First screen: whether Los Angeles County's film production jobs have fallen since 2022 while other states' rose, with jobs by state each quarter since 2014 under it
- Pages: a county or state, with its jobs, studios and wages over time; Compare places; About the data
- Risk: QCEW suppresses small counties' figures; it counts payroll jobs, so freelance crews are missed; the culture section has no app but `wow-forever-market`
- Added by: app-builder, 2026-12-21

## 3. Are restaurants closing in blue states

- Package: `restaurant-closings`
- Talked about: Fox News reports iconic restaurants in blue states are closing "at an alarming rate", KING5 reports thousands of Washington restaurants closing as costs rise, and the Los Angeles Times listed the 102 restaurants and bars Los Angeles lost in 2026, https://news.google.com/rss/articles/CBMiywFBVV95cUxOVXUtZWsyTk5mRUdxWXV4WE5DNHVTc08tTXJ6M3c5SEdTVzJxdzByeWlKdzN6MXVrU1ZzLVNVSkYzajhGYkFJbFliaTBxZkJ1M3B6ZkpQVnZDbG14U0xKTW45ZEFlWjBrMmJGdy04ZHBmLVBqZEVRWUVEdzJza3I2T0ZtNmJ5SnhtOUxEQWpfUjg2dkFxSGxycURScGgwSVl2MHl2WjA3d1ZzNUdQeGRVQTRwQkg4WXJCT1k2YmtoUWpaTXdnNmxoY0dCWdIB0AFBVV95cUxPS2pIVTg1U2ZaXzVZcEloTGc2M0ltWlJhNkJURWotQ0M1VFhFVXlpYXNRbjBKNnRFNDVwaUlZNVdJUFBDSTFQVkN5Ykl3NDg0R3VzWE5XMnNRVmk3NzBtQjJxTDd4YjRHVWVvTlZxZW1CbGdVUGNoZVFmR2ZaNEY1Q18zQU5XWllFLTQzVzdSekliSEtRcjlDbEltWjd4ZXdZaXR6OEJjWGZnVzhoRVdReTJtLXdsM180amJVd1RIZ3RUYmd3TmltZ0tyNmRPc3VV?oc=5 (Fox News, December 21), https://news.google.com/rss/articles/CBMi9wFBVV95cUxNMUtBem1oUXNyaEZ1SldWZDl2dFlGbnBNaExVd3RmUkRxcVJZWWlILVZlODJMYUVPaWFFTVB2OW5DTEJuVmFHM2l6MHo4Y0FZd2IxM1d6X216UVo5N1BjS2liY3NDV3hSWWlMTHFVdWFDVEV1R0U5WTg1S3plZ0VfVUtMcmFITGNKeGJ2OG4zNWhjdlRHM3lFQ21zTXBuQ3ZmdGU4SEdKU1kwUVh0YzdrOGVjbWcwOUdaQmV3SDgtLWZmVFNpcHNiVmRoOTh4ejNRb2VPeXk5Q1dYTWtfbUQ4R1ZWVVI0RVZtZHIzcVpuXzY3Yi1JRUs4?oc=5 (KING5, December 15), https://news.google.com/rss/articles/CBMimAFBVV95cUxQejZSa3VoZFYxd0hkQ3hXcmhmTUNiQk1xQzZDdnVDSkVZY09fZnRLWmJtdy1DQmIwV29jd3JFV2lib096TGFFc2FfdjBta2c3Ym54LWRUNUtRZ2pZQzNuX2o2SEozTk4yS01GRVRxOWl5R1FjYTRhUXVYdDBjYUFTV0RqUHJUMHNrQ3RidGc2SFF4QkxsVWhkRw?oc=5 (Los Angeles Times, December 19)
- Claim: Fox News quotes an industry insider saying blue-state restaurants are shutting from "death by 1,000 cuts": minimum wages, rules and costs
- Look up: a reader's county: how many restaurants and bars it has, and their jobs and wages, each quarter since 2014, against its state and the country
- Date: this week, as year-end closing lists run (December 15 to 21)
- Data: Quarterly Census of Employment and Wages from the Bureau of Labor Statistics, industry 722 (food services and drinking places), https://data.bls.gov/cew/data/api/2026/2/industry/722.csv (CSV, no key, answered this run through 2026's second quarter), US government (public domain); about 3,500 county rows a quarter with establishments, jobs and wages, every quarter since 2014
- More data: state minimum wages by year from the Department of Labor, https://www.dol.gov/agencies/whd/state/minimum-wage/history, public domain, joined by state and year, for whether higher wages go with fewer restaurants
- More data: Business Employment Dynamics establishment openings and closings from BLS, https://www.bls.gov/bdm/, public domain, joined by state and quarter, for closings beside openings; the 2024 presidential vote by county, from the MIT Election Data and Science Lab, https://electionlab.mit.edu/data, CC0, joined by county, to test the "blue state" part of the claim
- Needs a key: none
- First screen: whether the number of restaurants fell more in blue states than in red ones since 2019, with restaurants per person by state under it
- Pages: a county, with its restaurants, jobs and wages over time; a state; Compare places; About the data
- Risk: QCEW counts establishments, not openings and closings, so net change is the main measure; shares the QCEW API with `hollywood-production-exodus`, for a different industry
- Added by: app-builder, 2026-12-21

## 4. Who America bars from buying its chips

- Package: `chip-export-blacklist`
- Talked about: The Senate passed chip export control bills amid a scandal over Nvidia chips reaching China through Singapore, and FactCheck.org found Commerce Secretary Lutnick misled the Senate on export controls, https://news.google.com/rss/articles/CBMingFBVV95cUxNSlBMeVdRTERMd1AtVnJTMEFlSHJ3Z0JwOFo2bGhMby11V0xtUWtzSzZ3UGxiT0pBVVlfc045d19sakEtaVZXb2RKNDIwcmFIVVpZZE9XRjFuVXo0QzJzaDZPUzRnMzdQaThyeHAwUFRncUZNNWkycjJXT0x6dkxhQ21QYVU1ZFlPaTR5ckFvRWlWNkkydEt1a01HRmphZ9IBowFBVV95cUxORGNHUkhkZXl1aWZzYW9WNFlIdlF0bGwtMFQwT1Q2OUp5R3RLQjk1WUtxck9fcG85enA1UFpPRUJYM2pSOW9fSzdpbDhYWU5tQ0lQc08xVzEwOEF6eDZLTHQzekJoZXE4a0RhOFZSZWNHTEN1RGFQVXNYUXphQzJxRHFRbmx2eGZHTFhybE84YmhadHlPWGZkSEZJemVPUDFxRjVn?oc=5 (CNBC, December 20), https://www.factcheck.org/2026/12/lutnick-misleads-on-chip-export-controls-in-senate-hearing/ (FactCheck.org, December 18)
- Claim: FactCheck.org reports Commerce Secretary Lutnick misled a Senate hearing on chip export controls; Reuters reports the US added three Japanese companies to its export control list this week
- Look up: a company or a country: whether it is on the Entity List or another US export or sanctions list, since when, and why
- Date: this week, as the bills go to the House (Senate vote December 19 and 20; Singapore opens a new probe into Megaspeed, NBC News, December 21)
- Data: Consolidated Screening List from the International Trade Administration, https://data.trade.gov/downloadable_consolidated_screening_list/v1/consolidated.csv (CSV, no key, 17 MB, answered this run), US government (public domain); every entry on eleven US export and sanctions lists, Entity List included, with name, country, list, start date, addresses and the Federal Register notice
- More data: Federal Register documents from the Bureau of Industry and Security, https://www.federalregister.gov/api/v1/documents.json?conditions[agencies][]=industry-and-security-bureau (no key), public domain, joined by notice, for when and why each group of companies was added
- More data: US exports of semiconductors (HS 8542) by country from the Census Bureau's trade API, https://api.census.gov/data/timeseries/intltrade/exports/hs, public domain, joined by country and month; it answered "Missing Key" this run, so it needs a free key sent in the URL, not a header, and stays open
- Needs a key: none for the core; the trade figures would need a Census key in the query string, which is left out
- First screen: how many Chinese and other companies the US has added to the Entity List each year since 2018, with the countries they are in under it
- Pages: a company, with its listings and notices; a country; a list; About the data
- Risk: the list shows who is barred, not what chips flowed, so the scandal's smuggling is out of reach; next to `ai-spending-race` in subject, but on different data
- Added by: app-builder, 2026-12-21

## 5. A super El Niño and the record jump in CO2

- Package: `el-nino-co2-surge`
- Talked about: Nature reports the super El Niño is spurring an "unprecedented" surge of carbon dioxide in the atmosphere, and others report Mauna Loa's fastest July-to-November rise on record, https://news.google.com/rss/articles/CBMiX0FVX3lxTE9IajBCSTVqbEI1b3haMjJ2VU5fbk13azczWEdWTFlTXzRkUWlxVUdjM1FuREhaNnZMSWp3NVBmUFpXVDA3cmFDOWsySFc3b3pXN1FZNUpkcDBWMzRjdHJr?oc=5 (Nature, December 18), https://news.google.com/rss/articles/CBMixgFBVV95cUxQRDlaMkRMa3g5N0loWEswbnBUVVM5NlJxbHpGczc4NlZOQm44X3Z5Umhrdk01QU1OSVJ3ZHVmdlZjMWE0d0FzYXY3LV9TcFV2NURSamFOeW16b3NoUlhqdUNIR2lkOE1RWUxveGRidDlxS1ZXMDZZbGVLUzhXRWpoOVdnVHVYMWhZZEJ3T1ZRTnZNNU9XbnZib3dHWDFHUC1aa2pYTE1fMUN2ZG5KVFhPUmhqcUItQXNKQjNVNjZobzJnYU9BNnc?oc=5
- Claim: Nature reports an "unprecedented" surge in atmospheric CO2 driven by the super El Niño; FactCheck.org reports President Trump incorrectly claimed "extreme" climate science was "debunked", https://www.factcheck.org/2026/12/trump-incorrectly-claims-extreme-climate-science-was-debunked/
- Look up: the CO2 level on a reader's birthday or any day since 1974, and how fast it rose in the year to it
- Date: this week, from Nature's report (December 18); NOAA's daily Mauna Loa readings run through December 20 and its annual growth figure for 2026 comes in early January
- Data: Daily mean CO2 at Mauna Loa from NOAA's Global Monitoring Laboratory, https://gml.noaa.gov/webdata/ccgg/trends/co2/co2_daily_mlo.csv (CSV, no key, answered this run through 2026-12-20), US government (public domain); about 16,000 daily rows since 1974
- More data: the Oceanic Niño Index from NOAA's Climate Prediction Center, https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt (no key, answered this run), public domain, by three-month season since 1950, joined by month, for whether El Niño years see faster CO2 growth
- More data: global monthly mean CO2 and annual growth rates from NOAA GML, https://gml.noaa.gov/ccgg/trends/gl_data.html, public domain, joined by month, for whether Mauna Loa's jump shows worldwide
- Needs a key: none
- First screen: whether 2026's CO2 rise is the fastest on record, with each year's growth since 1959 and El Niño years marked under it
- Pages: a year, with its CO2 by day and its El Niño state; an El Niño; About the data
- Risk: the year's official growth figure comes in January, so the headline uses the daily series until then; science has only `feederwatch` in the catalogue
- Added by: app-builder, 2026-12-21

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
- Added by: app-builder, 2026-12-16 (kept 2026-12-21)
