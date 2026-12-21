"""Counties like this one: for every county, the 10 most similar counties on ten standardized features.

    pipeline/.venv/bin/python -I pipeline/model/build_similar.py
writes data-local/tables/similar_counties.parquet

Reads only tables the other pipeline scripts already wrote (climate, people, risk). See pipeline/model/TABLES.md for
the features, how missing values are handled and the checks.
"""
import pathlib
import sys

import duckdb
import numpy as np
import pandas as pd

PKG = pathlib.Path(__file__).resolve().parents[2]
TABLES = PKG / "data-local/tables"
OUT = TABLES / "similar_counties.parquet"
TOP_N = 10
MIN_SHARED = 7  # a pair is compared only when both counties have at least 7 of the 10 features

# name -> SQL expression over the joined county row. Logs where a variable spans orders of magnitude.
FEATURES = {
    "july_high_f": "c.july_high_f",
    "jan_low_f": "c.jan_low_f",
    "july_dewpoint_f": "c.july_dewpoint_f",
    "log_snow": "ln(1 + c.annual_snow_in)",
    "log_density": "ln(p.pop_density_per_sqmi)",
    "median_age": "p.median_age",
    "log_home_value": "ln(p.median_home_value_usd)",
    "log_income": "ln(p.median_household_income_usd)",
    "loss_rate_percentile": "r.loss_rate_percentile",
    "share_broadband": "p.share_broadband",
}


def main():
    con = duckdb.connect()
    cols = ",\n  ".join(f"{expr} AS {name}" for name, expr in FEATURES.items())
    df = con.execute(f"""
        SELECT m.fips,
          {cols}
        FROM read_parquet('{TABLES / "counties.parquet"}') m
        LEFT JOIN read_parquet('{TABLES / "climate.parquet"}') c USING (fips)
        LEFT JOIN read_parquet('{TABLES / "people.parquet"}') p USING (fips)
        LEFT JOIN read_parquet('{TABLES / "risk.parquet"}') r USING (fips)
        ORDER BY m.fips
    """).df()
    fips = df["fips"].to_numpy()
    x = df[list(FEATURES)].to_numpy(dtype=float)

    # Standardize each feature over the counties that have it: mean 0, standard deviation 1.
    mu = np.nanmean(x, axis=0)
    sd = np.nanstd(x, axis=0)
    z = (x - mu) / sd
    have = ~np.isnan(z)
    z0 = np.where(have, z, 0.0)
    print("features (mean, sd, counties with a value):")
    for i, name in enumerate(FEATURES):
        print(f"  {name:16s} {mu[i]:10.3f} {sd[i]:9.3f} {have[:, i].sum():5d}")

    rows = []
    n = len(fips)
    for start in range(0, n, 256):
        a = slice(start, min(start + 256, n))
        za, ha = z0[a][:, None, :], have[a][:, None, :]
        both = ha & have[None, :, :]
        shared = both.sum(axis=2)
        sq = np.where(both, (za - z0[None, :, :]) ** 2, 0.0).sum(axis=2)
        # Root mean squared difference over the shared features, so pairs with 9 and 10 shared features compare.
        dist = np.sqrt(sq / np.maximum(shared, 1))
        dist[shared < MIN_SHARED] = np.inf
        for k, i in enumerate(range(a.start, a.stop)):
            dist[k, i] = np.inf  # never similar to itself
            order = np.argsort(dist[k], kind="stable")[:TOP_N]
            for rank, j in enumerate(order, start=1):
                if np.isfinite(dist[k, j]):
                    rows.append((fips[i], fips[j], rank, float(dist[k, j]), int(shared[k, j])))

    out = pd.DataFrame(rows, columns=["fips", "similar_fips", "rank", "distance", "features_compared"])
    out["rank"] = out["rank"].astype("int8")
    out["features_compared"] = out["features_compared"].astype("int8")
    out["distance"] = out["distance"].round(4)
    out.to_parquet(OUT, index=False)

    per = out.groupby("fips").size()
    print(f"wrote {OUT.relative_to(PKG)}: {len(out):,} rows, {per.size:,} counties, "
          f"{(per == TOP_N).sum():,} with all {TOP_N}")
    print("distance quantiles (rank 1, rank 10):",
          out[out["rank"] == 1]["distance"].quantile([.05, .5, .95]).round(3).tolist(),
          out[out["rank"] == TOP_N]["distance"].quantile([.05, .5, .95]).round(3).tolist())
    print("pairs on fewer than 10 features:", int((out["features_compared"] < 10).sum()))
    if per.size < n - 5 or (per < TOP_N).sum() > 5:
        sys.exit(f"coverage too low: {per.size} of {n} counties")


if __name__ == "__main__":
    main()
