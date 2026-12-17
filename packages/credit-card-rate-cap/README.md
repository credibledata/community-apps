# A 10% cap on credit card interest

Banks are lobbying against a 10% cap on credit card interest that Senator Sanders and President Trump both back
(AP, December 13, 2026; USA Today). Free-market groups such as the Cato Institute say a cap would end rewards and
cut credit for poorer borrowers. This app sets the cap beside what card plans actually charge, by issuer and credit
tier, what the average card rate has been since the 1990s, and what borrowers complain about to the regulator.

## The questions

**1. How many card plans charge more than 10%?** The cap's reach depends on how many plans sit above it, and how
far. It needs one row per card plan with its APR by credit tier, from the issuers themselves. Baseline: the cap,
10%, and the same survey's earlier releases.

**2. How far above 10% is the average card rate, today and in the past?** A cap at 10% is far below today's rates;
was it ever normal? It needs the average rate charged on card accounts over decades. Baseline: the years before
the pandemic and before the 2022 rate rises, back to the 1990s, not only the last few years.

**3. Who would a cap hit hardest?** Critics say lower-score borrowers would lose credit and rewards would go. It
needs the APR each plan charges a borrower with a poor, good or great score, and whether the plan pays rewards or
charges an annual fee. Baseline: plans for great-score borrowers, and plans without rewards.

**4. What do card borrowers complain about, issuer by issuer and state by state?** It needs complaints filed with
the regulator, one row per complaint, by company, state, issue and date. Baseline: each issuer's own complaints in
earlier years, and other issuers.

**5. How much card debt is there to carry these rates?** A rate matters by the balance it is charged on. It needs
revolving credit outstanding over the same decades. Baseline: the same series before 2020.

## The answers

1. **556 of 625 plans** in the latest release (2025 H2) that report a rate charge more than 10% even at their
   lowest APR, 89%. In 2023 H1 it was 577 of 600, 96%. The average lowest APR is 18.9%. (Terms of Credit Card
   Plans survey, views `latest_plans.kpis` and `plans.by_release`.)
2. **21.0% in 2026 so far** (January to August), against a low of 11.9% in 2014; the monthly range since 1994 is
   11.82% to 21.76%. No month in the series is below 11.8%. (G.19, `rates.by_year`.)
3. **Rewards plans charge more.** For a great-score borrower, rewards plans average 20.6% against 14.9% without
   rewards; for a good score 24.9% against 18.2%. 18 of the 21 poor-score plans that report a rate (86%) and 52 of 62 great-score plans (84%)
   start above 10%. Plans sold in one state average 11.7%, national plans 20.6%. (Survey,
   `plans.by_rewards`, `plans.tiers`, `plans.reach`.)
4. **Statement problems lead, not interest.** Since 2023 the top issue is "Problem with a purchase shown on your
   statement", 79,765 complaints, against 28,929 on "Fees or interest". Capital One drew 37,695, Citi 32,653 and
   Chase 23,038; California sent the most, 43,396. (Complaint Database, through 2026-12-16.)
5. **$1,301 billion** of revolving credit in 2026, against $338 billion in 1994. (G.19, `rates.by_year`.)

**Cross-source check.** The survey's average lowest APR (18.9%) sits below the Fed's card rate (21.0%), as it
should: the Fed averages what accounts are charged, the survey lists each plan's lowest offered rate.

## Caveats

- The survey lists plans, not balances or holders: a plan with ten cardholders counts as much as one with ten
  million. The latest release is 2025 H2, a year old.
- Complaints are what consumers chose to send, not a sample of cardholders, and not findings of wrongdoing.
  Credit One, in the survey, has no match in the complaint companies.
- The Fed card rate was quarterly before 2017 and is through August 2026.
- Claims about the cap (Cato Institute, Fox Business against; Senator Sanders and President Trump for) are theirs;
  the app shows rates and plans, not what a cap would do.

## The card

- The thing: a credit card with a red line at 10% across it.
- The place: a map of states shaded by complaints.
- The unit arranged by the data: ten cards, one per ten plans, nine red for the plans above the cap.
- Pick: the ten cards, because 89% above the cap reads at a glance as nine of ten.

## Rebuild

1. `bash pipeline/fetch.sh /tmp/raw` downloads the six survey releases, the G.19 release and the complaints CSV.
2. `python3 pipeline/shape_plans.py /tmp/raw /tmp/shaped`, then `shape_rates.py` and `shape_complaints.py` with
   the same arguments, write `plans.parquet`, `rates.parquet` and `complaints.parquet`.
3. Load each into the `community` managed database as `credit_card_rate_cap__plans`, `credit_card_rate_cap__rates`
   and `credit_card_rate_cap__complaints`; `credit-card-rate-cap.malloy` reads them.

## Sources

| Dataset | Publisher | Terms, as its page states them | Source | Fetched | Rows kept | Shaping |
|---|---|---|---|---|---|---|
| Terms of Credit Card Plans survey | US Consumer Financial Protection Bureau | "Our data is public, and anyone can use it." | https://www.consumerfinance.gov/data-research/credit-card-data/terms-credit-card-plans-survey/ | 2026-12-17 | 3,781 plans in 6 releases (2023 H1 to 2025 H2) | `pipeline/shape_plans.py`; 2022 H2 left out (no APR by credit tier); APRs as percent; 999% "not offered" marker blanked; free text and contacts dropped |
| Consumer Credit G.19 | Board of Governors of the Federal Reserve System | "Information on Board's website is in the public domain and may be copied and distributed without permission. Please cite to the Board as the source of the information." (https://www.federalreserve.gov/disclaimer.htm) | https://www.federalreserve.gov/releases/g19/current/default.htm | 2026-12-17 | 962 (card rates 1994-11 to 2026-08, quarterly then; revolving credit 1968-01 to 2026-10) | `pipeline/shape_rates.py`; three series; -9999 "no observation" dropped |
| Consumer Complaint Database | US Consumer Financial Protection Bureau | "All complaint data we publish is freely available for anyone to use, analyze, and build on." Not a statistical sample of consumers' experiences | https://www.consumerfinance.gov/data-research/consumer-complaints/ | 2026-12-17 | 560,274 complaints (2011-12-01 to 2026-12-16) | `pipeline/shape_complaints.py`; credit card products only, prepaid and gift cards out; ZIP code dropped |

Built by Credible's app-builder.
