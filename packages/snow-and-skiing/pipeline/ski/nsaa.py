"""nsaa_season from NSAA's free industry-stats PDFs, transcribed once into pipeline/ski/nsaa/*.csv.

Source: NSAA, 2025/26 Kottke End of Season & Guest Experience Report (via the free PDFs "Historical U.S. Skier
Visits by Region: 1978/79-2025/26" and "Number of Ski Areas in Operation, 2025/26"). The PDFs stay in
data-local/raw/nsaa and are never republished. The CSVs were read from the PDF text and checked: the five
regions add up to the national total in every season (within rounding).
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script dir; our own modules only
from common import SKI, write_parquet  # noqa: E402

REGIONS = {  # column: (label, level)
    "northeast": ("Northeast", "region"), "southeast": ("Southeast", "region"), "midwest": ("Midwest", "region"),
    "rocky_mountain": ("Rocky Mountain", "region"), "pacific_west": ("Pacific West", "region"),
    "pacific_south": ("Pacific South", "part of Pacific West"),
    "pacific_north": ("Pacific North", "part of Pacific West"),
    "national_total": ("United States", "national"),
}


def main():
    v = pd.read_csv(SKI / "nsaa" / "us_skier_visits_by_region.csv")
    regions = ["northeast", "southeast", "midwest", "rocky_mountain", "pacific_west"]
    gap = (v[regions].sum(axis=1) - v["national_total"]).abs()
    assert gap.max() < 0.006, v[gap >= 0.006]
    both = v.dropna(subset=["pacific_south"])
    assert ((both.pacific_south + both.pacific_north - both.pacific_west).abs() < 0.006).all()
    ops = pd.read_csv(SKI / "nsaa" / "us_ski_areas_operating.csv")
    long = v.melt(id_vars=["season_label", "season", "national_rank"], value_vars=list(REGIONS),
                  var_name="col", value_name="visits_m").dropna(subset=["visits_m"])
    long["region"] = long.col.map(lambda c: REGIONS[c][0])
    long["region_level"] = long.col.map(lambda c: REGIONS[c][1])
    long["visits"] = (long.visits_m * 1_000_000).round().astype("int64")
    long = long.merge(ops[["season", "areas_operating"]], on="season", how="left")
    long.loc[long.region_level != "national", ["areas_operating", "national_rank"]] = None
    long["areas_operating"] = long["areas_operating"].astype("Int64")
    long["national_rank"] = long["national_rank"].astype("Int64")
    long["source"] = "NSAA, 2025/26 Kottke End of Season & Guest Experience Report"
    out = long[["season", "season_label", "region", "region_level", "visits_m", "visits", "national_rank",
                "areas_operating", "source"]].sort_values(["season", "region_level", "region"])
    write_parquet(out, "nsaa_season")


if __name__ == "__main__":
    main()
