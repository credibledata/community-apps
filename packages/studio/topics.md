# Topics for the next community apps

Updated 2026-12-08. To build one, pick the `app-builder` skill set in a chat and ask it to build the topic, naming its package. Reorder, edit, or
add a topic with `Added by:` your name.

## 1. Gas prices after the midterms

- Package: `gas-prices-after-midterms`
- Talked about: Gas fell below $3.50 a gallon after the midterms, and the President has claimed both the credit and that the drop was timed to the election, https://news.google.com/rss/articles/CBMipgFBVV95cUxPTTVFSzJ4M1lhRnZGTjJaZVlWekJSY28taWpCdjhCdnJfUnBYalNKcnY1ZUVHWXUxYXZiZTR3ZE9YZmZEb0hxSHVRRHZ6VU8xYVZTUFpNRndqN3pTcEplbUJMcWQyWWRzbENwb2ZpakJBa2VLY1l6djNBZUVDczdYT1kwMmNjTFA3STBsWFJHNDQ2QVVaWkRhaUotcXI2NnZkSWdNR2JB?oc=5 (USA Today, "Trump wants credit for gas falling below $3.50. Does he deserve it?", 2026-12-03), https://www.factcheck.org/2026/11/trumps-misguided-claim-that-they-waited-to-lower-gas-prices-until-after-the-midterms/
- Claim: President Trump said "they" waited to lower gas prices until after the midterms and called the drop "a giant hoax" (FactCheck.org, 2026-11-20, link above)
- Look up: the price of regular gasoline in a reader's region, and in the states and cities EIA reports separately, week by week
- Date: EIA publishes new weekly prices every Monday, next on 2026-12-14 and 2026-12-21, through the holiday driving weeks
- Data: Weekly Retail Gasoline and Diesel Prices from the U.S. Energy Information Administration, https://www.eia.gov/dnav/pet/pet_pri_gnd_dcus_nus_w.htm, public domain per https://www.eia.gov/about/copyrights_reuse.php ("U.S. government publications are in the public domain"), about 30,000 weekly rows across grades and areas since 1990
- More data: Spot prices for WTI and Brent crude from EIA, https://www.eia.gov/dnav/pet/pet_pri_spt_s1_d.htm, public domain, joined by week, to show whether pump prices followed crude or the calendar
- More data: Consumer Price Index for gasoline from the Bureau of Labor Statistics, https://www.bls.gov/cpi/, public domain (license to confirm on BLS's own page), joined by month, to set gas beside other prices
- Needs a key: none (EIA's spreadsheets download without one; its API needs a key and is not needed)
- First screen: did gas prices fall faster after election day than before it, and than crude did; one weekly line of regular gasoline and crude since 2025, election day marked
- Pages: a region, state or city, with its weekly price by grade; Compare areas; About the data
- Risk: EIA reports only 10 states and 10 cities separately, the rest by region
- Added by: app-builder, 2026-12-07

## 2. Measles at a 35-year high, state by state

- Package: `measles-cases-by-state`
- Talked about: Two more children died of measles as CDC counted about 900 new cases and issued a health advisory, https://news.google.com/rss/articles/CBMiogFBVV95cUxOZFZsZmZCOGI3MmYteXExUUdiN0l0MnAtbnlmTFduaVJKalNtdGV2RDVYTmxyLTBvSGlNcGxmaWRFdnI5SExzSGNRQ0d0Z3UzNENDbG5yQ2owZGI2TXdmazFnMFJWNVJhZjdSMllPRXJCTWdHbjZZdTg0WW9KcWp0UTk4ZzQwYTgzeWp0ZlNlaEs2MUdYMHZiZnMyRjVHX1Fod2c?oc=5 (CIDRAP, 2026-12-07), https://www.factcheck.org/2026/11/with-measles-no-longer-eliminated-politicians-point-fingers/
- Claim: Some Democrats blame HHS Secretary Robert F. Kennedy Jr. for the U.S. losing measles elimination status, while federal officials point to the COVID-19 pandemic and other factors (FactCheck.org, 2026-11-30, link above); CDC's measles page reports 6,943 confirmed cases in 2026 as of 2026-12-03, https://www.cdc.gov/measles/data-research/index.html
- Look up: a reader's state, its measles cases this year week by week, imported against locally acquired, and its kindergartners' MMR coverage and exemption rate
- Date: CDC updates its case count every Thursday, next on 2026-12-10 and 2026-12-17; state health officials adopted a national measles-death definition this week (Reuters, 2026-12-08)
- Data: NNDSS Weekly Data from CDC, https://data.cdc.gov/d/x9gk-5huc, public domain per CDC's reuse page https://www.cdc.gov/other/agencymaterials.html ("not subject to copyright, is in the public domain"), about 36,000 measles rows (reporting area by week, imported and indigenous) within 2.1 million rows across all conditions
- More data: Vaccination Coverage and Exemptions among Kindergartners from CDC, https://data.cdc.gov/d/ijqb-a7ye, public domain per the same CDC page, 8,753 rows by state and school year through 2025-26, joined by state and year, to set cases beside falling MMR coverage and rising exemptions
- More data: Census Bureau state population estimates, https://www.census.gov/programs-surveys/popest.html, public domain, joined by state and year, so cases read per 100,000 people
- Needs a key: none (data.cdc.gov exports CSV without one)
- First screen: where and how fast measles is spreading in 2026 against past years; a weekly national line of cases since 2019 with this year marked, and states ranked by cases per 100,000
- Pages: a state, with its weekly cases and its kindergarten MMR coverage and exemptions by school year; Compare states; About the data
- Risk: NNDSS weekly counts are provisional and lag CDC's headline count by a week or more; the data.cdc.gov pages carry no license field, so the license rests on CDC's site-wide reuse page
- Added by: app-builder, 2026-12-08

## 3. Who gets credit for falling overdose deaths

- Package: `overdose-deaths-by-state`
- Talked about: Overdose deaths keep falling, and the White House is claiming the credit, https://news.google.com/rss/articles/CBMilgFBVV95cUxNMjdvNVBwUHZTOFlQVHo3RXY3enhRY3praUc2NlNWUGpDLXVxVDZuVDVIZ2U1RDkzOUthdFAwTnYzRXhiUWxBcmNNdjhfQTBDVW1UVl9mNWFxZlhXaDV3QzIwYWoya2UzLS01X29jR3laNHRZN3o1SzExRDNhY29taXE5YWtHZmN1bm03R1dObTZkY181U3c?oc=5 (NPR, "As overdose deaths fall, White House makes misleading claims about who deserves credit", 2026-11-18), https://www.factcheck.org/2026/11/trump-officials-overstate-role-in-drug-death-decline/
- Claim: Trump administration officials credit their policies for the decline; FactCheck.org says the decline began before they took office (2026-11-25, link above)
- Look up: a reader's state, its 12-month overdose deaths by month and by drug, and whether it is still falling
- Date: CDC's provisional counts update monthly, the next mid-December 2026
- Data: VSRR Provisional Drug Overdose Death Counts from CDC's National Center for Health Statistics, https://data.cdc.gov/d/xkb8-kh2a, "Public Domain U.S. Government" on its data.cdc.gov page, 88,182 rows (state by month by drug class, 2015 to 2026)
- More data: Census Bureau state population estimates, https://www.census.gov/programs-surveys/popest.html, public domain, joined by state and year, so deaths read per 100,000 people
- Needs a key: none
- First screen: when did the decline start, and in which states; the national 12-month death count by month since 2015, with the change of administration marked
- Pages: a state, with deaths by drug class over time; Compare states; About the data
- Risk: provisional counts for the latest months are revised upward as death investigations close
- Added by: app-builder, 2026-12-07

## 4. Toxic releases near you, after Dow's record discharge

- Package: `toxic-releases-near-you`
- Talked about: Dow's Hahnville, Louisiana plant released a record amount of ethylene oxide into the air and the Mississippi River, reported today by The Guardian and the Louisiana Illuminator, https://news.google.com/rss/articles/CBMitAFBVV95cUxQazlSOVhNSkxtMDJlQndrWFVJN1FNNnlFUy1JLUlvYnE5Z3RlSXBoLVdNZkFHd01nalpMczVhUnl3RmNVTUt4OEZWNGpNakFPQW1RQVV4LUVLVDlPdl96X2toSTZHQjlFTXlEbFY3UV9kSHRsTEdqWkE3Ri1zeFk4NmxnTTI2Tlo5WUNPZEpCNG44REhuUDhKVF9Zczc2azlIbFQyVkgycmFpMG9rVlhySXFpc3g?oc=5 (The Guardian, 2026-12-07), https://news.google.com/rss/articles/CBMiZkFVX3lxTE93aHhuMmhJTExXc3o5cG1sNHVmWjg4cm5lZ1ltTjRBbDFRT3Q4LU12THlTNVU1Q2VuM21KTlR4cjBUQnM1d0hSdS04VjJ1RlBpNng5MFkwQnh3UTFEZktRRy1hRnJFZw?oc=5 (Louisiana Illuminator, 2026-12-07)
- Claim: The Guardian reports Dow dumped a record amount of a likely cancer-causing toxin into the air and the Mississippi River (2026-12-07)
- Look up: the facilities near a reader's county or ZIP code, the chemicals each reports releasing, and whether its releases are rising
- Date: this week, the story broke on 2026-12-07
- Data: TRI Basic Data Files from the U.S. Environmental Protection Agency, https://www.epa.gov/toxics-release-inventory-tri-program/tri-basic-data-files-calendar-years-1987-present, public domain per https://www.epa.gov/web-policies-and-procedures/epa-disclaimers, about 80,000 facility-chemical rows a year since 1987
- More data: Census Bureau county population estimates, public domain, joined by county and year, so releases read beside the people living nearby
- Needs a key: none
- First screen: which facilities released the most ethylene oxide and other carcinogens last year, and where; a ranked bar of the top facilities with a map of releases by county
- Pages: a facility, with its releases by chemical and year; a county; Compare facilities; About the data
- Risk: the basic data files page reads "forms processed as of November 5, 2025", so the latest year may be 2024, behind the Dow report; the files run to several hundred MB across all years
- Added by: app-builder, 2026-12-07
