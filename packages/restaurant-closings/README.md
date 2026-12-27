# Are restaurants closing in blue states?

A data app that checks the claim, made in December 2026 coverage of year-end restaurant closings, that restaurants
in Democratic-voting states are shutting "at an alarming rate", and lets a reader look up their own county.

Articles it responds to:

- Fox News, December 21, 2026: an industry insider blames "death by 1,000 cuts" (minimum wages, rules and costs)
  for iconic blue-state restaurants closing, https://www.foxnews.com/politics/insider-diagnoses-key-culprits-iconic-blue-state-restaurants-shutter-alarming-rate-death-1000-cuts
- KING5, December 15, 2026: thousands of Washington restaurants close as costs rise,
  https://www.king5.com/article/money/business/small-business/last-call-for-thousands-of-washington-restaurants-as-costs-soar/281-46ec7397-1f0a-4e9c-b493-ecd59a61aa7e
- Los Angeles Times, December 19, 2026: the restaurants and bars Los Angeles lost in 2026 (linked through Google News)

## The questions

**1. Did the number of restaurants fall more in blue states than in red ones?** The claim itself. It needs a count
of restaurant and bar establishments by state over time, and each state's 2024 presidential result. The fair
baseline is 2019, the last year before the pandemic, against the latest quarter, compared like for like (the same
quarter of the year, since restaurants are seasonal).
*Answer:* No. Blue states had 319,217 restaurants and bars in 2026 Q2 against 298,989 in 2019 Q2 (+6.8%, net
+20,228); red states 409,390 against 353,177 (+15.9%, net +56,213). Blue states grew more slowly, but they grew. New
York is the only state with fewer than in 2019 (−1.8%). *Rests on:* QCEW, MEDSL 2024 vote. *Baseline:* 2019 Q2. *View:*
`by_lean`, `by_state`.

**2. Where are restaurants growing or shrinking?** A reader's county: its restaurants, jobs and wages each quarter
since 2014, against its state and the country. Needs the same count at county grain, and population to turn it
into restaurants per person.
*Answer:* Each county's page shows it beside its state and the nation. King County, Washington, the county in the
KING5 story, had 6,027 in 2026 Q2 against 5,902 in 2019 Q2 (+2.1%, net +125), and 25.7 per 10,000 residents against
21.4 for Washington and 21.3 for the nation. *Rests on:* QCEW, Census population estimates. *Baseline:* 2019 Q2, and
the state and the nation. *View:* `place_trend`, `by_county`.

**3. Is it closures or fewer jobs?** A state can keep its restaurants while each employs fewer people, or the
reverse. Needs establishments, jobs and wages together, over the same years.
*Answer:* Jobs are where blue states lag. Restaurant jobs fell 0.7% in blue states since 2019 Q2 and rose 5.5% in red
ones. 12 of the 46 states whose jobs BLS discloses in both quarters have fewer restaurant jobs than in 2019. *Rests
on:* QCEW establishments and jobs. *Baseline:* 2019 Q2. *View:* `by_lean`, `by_state`.

**4. Do higher minimum wages go with fewer restaurants?** The cause the insider names. Needs each state's
minimum wage by year beside its restaurant count, compared across states over the same 2019-to-now span. It can
show whether the two move together, not that one causes the other.
*Answer:* Not in the restaurant count. 7 of the 8 states with a minimum wage of $15 or more on January 1, 2024
gained restaurants since 2019; New York is the one that did not. Jobs tell more: 5 of those 8 have fewer restaurant
jobs than in 2019, against 7 of the other 43 states. A comparison, not a cause. *Rests on:* QCEW, DOL minimum wage
history. *Baseline:* 2019 Q2. *View:* `by_state`.

**5. What comes next?** The latest quarter against the same quarter a year before, to show whether a fall is still
under way or has levelled off.
*Answer:* Still growing, slowly. From 2025 Q2 to 2026 Q2 restaurants rose 0.6% in blue states, 1.7% in red ones and
1.2% nationwide. *Rests on:* QCEW. *Baseline:* the same quarter a year before. *View:* `by_lean`, `kpis`. The data
ends in 2026 Q2, before the year-end closings the articles describe.

## Sources

| Dataset | Publisher | Terms, as its page states them | Source | Fetched | Rows kept | Shaping |
|---|---|---|---|---|---|---|
| Quarterly Census of Employment and Wages, industry 722 | US Bureau of Labor Statistics | US government work, public domain | https://www.bls.gov/cew/additional-resources/open-data/ | 2026-12-23 | 162,800 (private ownership; nation, states, counties) | 2014 Q1 to 2026 Q2; suppressed county jobs and wages blank, not 0; `pipeline/shape_qcew.py` |
| County population estimates, vintages 2020 and 2025 | US Census Bureau | US government work, public domain | https://www.census.gov/programs-surveys/popest.html | 2026-12-23 | 38,346 | yearly 2014 to 2025; states and nation summed from counties; `pipeline/shape_context.py` |
| State minimum wage history | US Department of Labor, Wage and Hour Division | US government work, public domain | https://www.dol.gov/agencies/whd/state/minimum-wage/history | 2026-12-23 | 561 | 2014 to 2024; the federal $7.25 where a state's is lower or absent |
| 2024 presidential vote by state | MIT Election Data and Science Lab | CC0 (per the topic brief; the GitHub repository states no licence) | https://github.com/MEDSL/2024-elections-official | 2026-12-23 | 51 | Harris and Trump shares; `lean` is whichever led |

Business Employment Dynamics (establishment openings and closings) publishes food services and drinking places
for the nation only, not by state, so closings beside openings by state stay open.

## The card

- The thing: a restaurant storefront with a striped awning.
- The place: the US as state tiles, shaded blue and red.
- The unit, arranged by the data: two storefronts, blue and red, their heights in proportion to the 2026 Q2 counts
  (319,217 and 409,390).
- Picked: the two storefronts. The awnings say "restaurant" at a glance, and their heights carry the finding.

## Rebuild

Tables in the environment's `community` database: `restaurant_closings__qcew` (162,800 rows),
`restaurant_closings__places` (3,204), `restaurant_closings__population` (38,346), `restaurant_closings__states` (51),
`restaurant_closings__min_wage` (561).

```
pipeline/fetch.sh /tmp/raw
python3 -I pipeline/shape_qcew.py /tmp/raw /tmp/shaped
python3 -I pipeline/shape_context.py /tmp/raw /tmp/shaped
```

Built by Credible's app-builder.
