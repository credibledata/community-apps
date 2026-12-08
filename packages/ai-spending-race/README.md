# The AI spending race

How much the biggest cloud and AI companies spend each quarter on data centers and equipment, set against what
they earn and the cash they bring in, and how that spending is financed.

## The articles

- Nvidia shares fell sharply on 7 December 2026.
- Yahoo Finance, 6 December 2026: strategists debate whether the AI trade is a bubble that is "deflating, not bursting".
- Morningstar, 4 December 2026: strong demand keeps the big cloud companies building.
- Reuters, 2 December 2026: an AI debt selloff over how the buildout is paid for.

## The questions

1. **How much are Microsoft, Alphabet, Amazon, Meta and Oracle spending now?** Quarterly capital expenditure
   (purchases of property and equipment) per company, from SEC filings. Baseline: the same companies in 2015–2022,
   before the generative-AI buildout.
2. **Can they afford it?** Capex as a share of revenue and of operating cash flow, and free cash flow (operating
   cash flow minus capex). Baseline: each company's own pre-2023 ratios, and other large companies.
3. **How fast is it growing?** Year-over-year and quarter-over-quarter growth of capex, against revenue growth.
   Baseline: the same quarter a year earlier.
4. **How is it paid for?** Debt issued and repaid, long-term debt, cash on hand, buybacks and dividends, from the
   same filings. Baseline: 2015–2022.
5. **What does it build in the real economy?** US data-center construction spending, electricity sales and prices
   to commercial customers, and imports of computers and chips, by quarter. Baseline: the years before 2023.

### The answers (from the model, 2026-12-08)

1. **Spending now:** US$230.4bn of capex across the five in 2026-Q3, up 118% on 2025-Q3 (US$105.8bn), against an average quarter of US$19.4bn in 2015–2022. Amazon 77.3, Alphabet 51.4, Microsoft 39.4, Meta 33.9, Oracle 28.5.
2. **Affordability:** capex was 1.16 times operating cash flow in 2026-Q3 (US$198.6bn), so free cash flow turned negative: −US$31.8bn, against +US$61.4bn a year earlier. Over the latest four quarters capex took 36% of the five's revenue, against 8% across all 469 companies; Oracle's capex was 105% of its revenue, with free cash flow of −US$28.7bn.
3. **Growth:** capex up 118% year over year in 2026-Q3, revenue up 19%.
4. **Financing:** net debt issued of US$216.8bn in 2026 through September, against US$104.6bn in all of 2025; buybacks fell to US$13.6bn from US$94.7bn in 2025.
5. **Real economy:** US private data-center construction put in place, US$23.5bn in 2026-Q3 against US$12.9bn in 2025-Q3 (Census C30, quarterly sum of monthly figures).

## Sources

| Dataset | Publisher | License | Source | Fetched | Rows kept | Shaping |
|---|---|---|---|---|---|---|
| Company facts (XBRL) and submissions | US SEC, EDGAR | Public domain (US federal government work) | https://www.sec.gov/edgar/sec-api-documentation | 2026-12-08 | 469 companies; 234,927 company-quarter-metric rows | Companies with $10bn+ revenue in CY2024 or CY2025, plus 11 AI-infrastructure names; 15 metrics from preferred us-gaap tags; 10-K/10-Q facts only, latest filing wins; flows turned into calendar quarters (reported 3-month figure, else difference of year-to-date or annual figures, `method` column); 2015 onward |
| Construction Spending (C30), value of private construction put in place | US Census Bureau | Public domain | https://www.census.gov/construction/c30/ | 2026-12-08 | 26,950 month-category rows | Wide monthly tables to long; NSA and SAAR side by side; `p`/`r` flags kept as `status`. Data center category from 2014-01 |
| Form EIA-861M, sales and revenue by state and sector | US EIA | Public domain | https://www.eia.gov/electricity/data/eia861m/ | 2026-12-08 | 51,255 month-state-sector rows | 2010-01 to 2026-09; five sectors to long |
| U.S. imports by end-use category and country | US Census Bureau | Public domain | https://www.census.gov/foreign-trade/statistics/product/enduse/imports/ | 2026-12-08 | 220,620 year-country-category rows | Annual 2016–2025, to long |
| PPI data hosting, PPI semiconductors, jobs in data hosting | US BLS | Public domain | https://www.bls.gov/developers/ (series PCU518210518210, PCU334413334413, CEU5051800001) | 2026-12-08 | 427 month-series rows | Monthly 2015 onward; preliminary flag kept |

Tables, in the environment's `community` database: `ai_spending_race__companies`, `ai_spending_race__company_quarters`,
`ai_spending_race__construction_months`, `ai_spending_race__electricity_months`, `ai_spending_race__imports_years`,
`ai_spending_race__bls_months`.

## Cross-source check

Run through the model on 2026-12-08:

- Data-center construction summed by quarter through the `company_quarters` join, 2025: US$49.737bn, equal to the sum of the
  twelve monthly Census rows (US$49,737M). US electricity sales (all sectors, states summed) for 2025: 4,080 TWh through the join, equal to the
  EIA monthly rows.
- Big Five capex in 2026-Q3 adds up to US$230.4bn (Amazon 77.3, Alphabet 51.4, Microsoft 39.4, Meta 33.9, Oracle 28.5), against US$105.8bn in
  2025-Q3; each company figure matches its 10-Q cash-flow statement figure for the quarter (Oracle's is its June–August fiscal quarter).
- 7 company-quarters in 2025 (62 in all) have negative derived capex, from restated year-to-date figures; they are flagged `capex_negative`.
- Big Five buybacks fall from US$94.7bn in 2025 to US$13.6bn in 2026 so far. That is what the filings say: Alphabet and Meta
  each report `PaymentsForRepurchaseOfCommonStock` of 0 for every 2026 quarter, and Oracle reports 0 since 2025-Q4. Only Microsoft
  kept buying back. Amazon does not tag buybacks.
- Not every company is current. 403 of 469 have filed through 2026-Q3; the rest lag. Exxon Mobil's company facts, for one,
  stop at its 2026-Q1 10-Q, so its latest-four-quarter totals cover only 2 quarters (`quarters_reported` says so).
- Imports are annual only (2016–2025), so they join by year, not by quarter.

## Speed

Nothing is materialized. The `company_quarters` pivot over 235k rows answers live in about a second, so a persisted
copy would add a build and a refresh for no visible gain.

## The card

The subject: five companies pouring money into AI data centres faster than their cash comes in.

- The thing: one data-centre server rack, its lights on, drawn large.
- The place: a data-centre campus seen from above, its halls shaded by spend.
- The unit, arranged by the data: server racks as a skyline, one per third quarter from 2021 to 2026, each as tall as the Big Five's capex that quarter.
- Picked: the rack skyline. The racks name the subject, and their heights are the app's lead number: 2026-Q3's rack is US$230.4bn, nearly seven times 2021-Q3's. `pipeline/draw_card.py` draws it from the `big_five` source's `cash_by_quarter` view, exported as CSV.

## Rebuild

1. `SEC_USER_AGENT="Your Name you@example.com" python3 -I pipeline/fetch_sec.py /tmp/shaped` (SEC asks every caller to name itself with a contact email)
2. `bash pipeline/fetch_supplemental.sh /tmp/raw/sup`
3. `python3 -I pipeline/shape_supplemental.py /tmp/raw/sup /tmp/shaped`

Built by Credible's app-builder.
