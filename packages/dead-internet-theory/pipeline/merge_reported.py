"""Merge pipeline/reported_parts/*.csv into pipeline/reported.csv (reported figures, never joined to measured data).

Usage: python3 -I pipeline/merge_reported.py pipeline/reported_parts pipeline/reported.csv
"""
import csv, glob, os, sys

COLS = ["domain", "reporter", "reporter_sells", "measure", "metric_kind", "period", "period_start", "value", "unit",
        "edition", "published", "url", "accessed", "quote", "caveat"]


def keep(row):
    # Graphite's Nov 2024 "crossover" was not stated as a number on the page read: drop it.
    return not (row["reporter"].startswith("Graphite") and row["value"] == "50")


src, out = sys.argv[1], sys.argv[2]
rows = []
for path in sorted(glob.glob(os.path.join(src, "*.csv"))):
    with open(path, newline="") as f:
        r = csv.DictReader(f)
        assert r.fieldnames == COLS, (path, r.fieldnames)
        rows += [row for row in r if keep(row)]
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, COLS)
    w.writeheader()
    w.writerows(rows)
print(len(rows), "rows ->", out)
