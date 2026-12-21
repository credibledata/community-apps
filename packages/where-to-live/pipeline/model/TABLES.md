# Model tables

Tables the model needs that no source publishes, computed from the other pipeline tables. Run from the package
root after the tables they read exist:

```
pipeline/.venv/bin/python -I pipeline/model/build_similar.py   # data-local/tables/similar_counties.parquet
```

## similar_counties

Counties like this one. Grain: one row per county and one of its 10 most similar counties. Key: `fips`,
`similar_fips` (or `fips`, `rank`). 31,440 rows: all 3,144 master counties have 10.

| Column | Meaning | Unit |
|---|---|---|
| `fips` | The county | 5-char FIPS |
| `similar_fips` | A similar county | 5-char FIPS |
| `rank` | 1 = most similar, to 10 | rank |
| `distance` | Root mean square of the two counties' differences over the features both have, each feature in standard deviations across counties. 0 is identical | standard deviations |
| `features_compared` | Features both counties have, 7 to 10 | count |

### Features

Ten, each standardized to mean 0 and standard deviation 1 over the counties that have it (mean and standard
deviation printed by the script):

| Feature | From | Transform |
|---|---|---|
| July high | `climate.july_high_f` | none |
| January low | `climate.jan_low_f` | none |
| July dew point | `climate.july_dewpoint_f` | none |
| Snow | `climate.annual_snow_in` | ln(1 + inches), so 0 against 10 inches counts more than 150 against 160 |
| Density | `people.pop_density_per_sqmi` | ln |
| Median age | `people.median_age` | none |
| Home value | `people.median_home_value_usd` (ACS, covers Connecticut) | ln |
| Household income | `people.median_household_income_usd` | ln |
| FEMA expected loss rate | `risk.loss_rate_percentile` (size-free; FEMA's composite `risk_score` grows with county size, so it is not used) | none |
| Broadband | `people.share_broadband` | none |

### Choices

- **Equal weights.** Every feature counts the same; there is no reason in the data to rank one over another.
- **Missing values.** A pair is compared on the features both counties have; the distance is the root mean square
  over those, so a pair on 9 features and a pair on 10 are on the same scale. A pair with fewer than 7 shared
  features is never matched. In practice Alaska and Hawaii lack dew point (9 features), Lexington city VA lacks the
  NOAA temperatures, and 21 counties lack snow; 736 of the 31,440 pairs use fewer than 10.
- **A county is never similar to itself.** Ties in distance keep the lower fips first.
- **What it is not.** Similar on these ten numbers only: not on jobs, politics, landscape or anything else.

### Checks (run of 2026-12-18)

- Closest match, median distance 0.25 (5th to 95th percentile 0.14 to 0.48); the 10th match, median 0.38.
- Travis TX: Denton, Williamson, Hays, Montgomery and Collin TX. Gallatin MT: Larimer CO, Missoula MT, Teton ID,
  Bonneville ID, Wasatch UT. San Francisco: San Mateo, Santa Cruz, Marin and Alameda CA. All read as the right kind
  of place.

The script exits non-zero if more than 5 counties end up with fewer than 10 matches.
