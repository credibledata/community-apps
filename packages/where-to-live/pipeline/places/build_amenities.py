"""Everyday places per county from Overture Maps Places: how many grocery stores, coffee shops, trails and so on
each county has, and a few example names for each.

    python -I pipeline/places/fetch_overture.py     # once: caches the US extract
    python -I pipeline/places/build_amenities.py
downloads the Census 2024 cartographic boundary counties into data-local/raw/places-boundaries/ (cached) and writes
data-local/tables/amenities.parquet (fips, category, places) and
data-local/tables/amenity_examples.parquet (fips, category, example_rank, place_name).
See TABLES.md for every rule below and why.
"""
import html, importlib.util, io, pathlib, sys, urllib.request, zipfile
import duckdb
import numpy as np
import pandas as pd

PKG = pathlib.Path(__file__).resolve().parents[2]
# python -I leaves the script's folder off sys.path, so load the fetch script's constants by path.
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("fetch_overture", pathlib.Path(__file__).with_name("fetch_overture.py"))
_fetch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_fetch)
EXTRACT, RELEASE = _fetch.OUT, _fetch.RELEASE
BND = PKG / "data-local/raw/places-boundaries"
WORK = PKG / "data-local/work/places"
MASTER = PKG / "data-local/tables/counties.parquet"
PEOPLE = PKG / "data-local/tables/people.parquet"
OUT = PKG / "data-local/tables/amenities.parquet"
OUT_EX = PKG / "data-local/tables/amenity_examples.parquet"
CB_URL = "https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip"
UA = {"User-Agent": "community-apps-where-to-live"}

MIN_CONFIDENCE = 0.5      # see TABLES.md: examples were read on both sides of it
SAME_NAME_M = 100         # same category, same name, closer than this: one place
HOSPITAL_CAMPUS_M = 400   # hospital and ER listings closer than this: one hospital
COAST_SNAP_DEG = 0.01     # US-addressed points just outside the generalized shoreline: nearest county within ~1 km


def q(*values):
    return ", ".join(f"'{v}'" for v in values)


# Reader label -> SQL predicate over the extract's columns. Every Overture value that feeds a category is named here.
# The categories do not overlap, so a place counts in at most one.
GROCERY_CHAINS = (r"^(aldi|lidl|trader joe|whole foods|walmart supercenter|sam'?s club|costco|bj'?s wholesale"
                  r"|grocery outlet|save[- ]?a[- ]?lot|meijer|winco|sprouts|smart ?& ?final|food 4 less|supertarget)")
# Real grocers that Overture files under the generic `shopping` or `food_and_beverage_store` value, found by name.
GROCERY_WORDS = (r"(?i)supermarket|supermercado|grocery|groceries|\biga\b|piggly wiggly|food lion|lowe'?s market"
                 r"|super s foods|\bmercantile\b")
NOT_A_STORE = r"(?i)pick ?up|curbside|delivery|pharmacy|fuel|gas station|optical|vision cent|tire|auto care|photo|bakery$"
HOSPITAL_NAME = r"(?i)hospital|medical cent(er|re)|infirmary"
HOSPITAL_PART = (r"(?i)clinic|department|dept|cardiolog|oncolog|radiolog|imaging|laborator|\blab\b|pharmacy|rehab"
                 r"|therap|surg|cancer|institute|physician|associates|group|practice|wound|sleep|pediatric"
                 r"|orthop|women|birth|heart|vascular|foundation|auxiliary|gift|cafeteria|parking|garage"
                 r"|volunteer|animal|pet|veterinar|equine|dental|unit|wing|pavilion|building|office|suite"
                 r"|patholog|nuclear|:|^hospital$")
ER_NAME = r"(?i)emergency|\ber\b|hospital|medical cent"
# Listings filed as a venue, park or library that are an organization, a school, an event or an office instead.
NOT_A_VENUE = (r"(?i)school|academy|education|company|productions|entertainment|festival|records|telegram|\bdj\b"
               r"|\bband\b|choir|orchestra|ensemble|players|guild|society|association|\binc\b|\bllc\b")
NOT_A_PARK = r"(?i)park district|department|\bdept\b|\boffice\b|building \d|visitor page|photography"
NOT_A_LIBRARY = r"(?i)little free library|friends of|foundation|school|fire|rescue"
NOT_A_DOG_PARK = r"(?i)dogtopia|daycare|day care|boarding|groom|kennel|resort|hotel"

CATEGORIES = {
    "Grocery stores": f"""
        (list_contains(taxonomy_hierarchy, 'grocery_store') OR taxonomy_primary = 'superstore'
         OR (taxonomy_primary IN ({q('discount_store', 'department_store', 'specialty_foods_store',
                                      'warehouse_club_store', 'wholesale_grocer')})
             AND regexp_matches(lower(name), '{GROCERY_CHAINS.replace("'", "''")}'))
         OR (taxonomy_primary IN ({q('shopping', 'food_and_beverage_store')})
             AND regexp_matches(name, '{GROCERY_WORDS.replace("'", "''")}')))
        AND NOT regexp_matches(name, '{NOT_A_STORE}')""",
    "Coffee shops and cafes": f"taxonomy_primary IN ({q('coffee_shop', 'coffee_roastery', 'cafe')})",
    "Restaurants": f"""basic_category = 'restaurant'
        OR taxonomy_primary IN ({q('diner', 'gastropub', 'bistro', 'tapas_bar', 'fondue_restaurant')})""",
    "Bars and breweries": f"""(list_contains(taxonomy_hierarchy, 'alcoholic_beverage_venue')
                                AND list_contains(taxonomy_hierarchy, 'bar'))
        OR taxonomy_primary IN ({q('brewery', 'beer_garden')})""",
    "Gyms and fitness studios": f"""list_contains(taxonomy_hierarchy, 'fitness_studio')
        OR taxonomy_primary IN ({q('gym', 'cycle_studio', 'boxing_gym')})""",
    "Parks": f"""taxonomy_primary IN ({q('park', 'state_park', 'national_park', 'nature_reserve', 'botanical_garden')})
        AND NOT regexp_matches(name, '{NOT_A_PARK}')""",
    "Hiking and biking trails": "list_contains(taxonomy_hierarchy, 'recreational_trail_or_path')",
    "Libraries": f"taxonomy_primary = 'library' AND NOT regexp_matches(name, '{NOT_A_LIBRARY}')",
    "Bookstores": "list_contains(taxonomy_hierarchy, 'bookstore')",
    "Pharmacies": f"taxonomy_primary IN ({q('pharmacy', 'drugstore')})",
    "Hospitals and urgent care": f"""
        (list_contains(taxonomy_hierarchy, 'hospital')
         AND regexp_matches(name, '{HOSPITAL_NAME}') AND NOT regexp_matches(name, '{HOSPITAL_PART}'))
        OR (taxonomy_primary = 'emergency_department' AND regexp_matches(name, '{ER_NAME}'))
        OR taxonomy_primary IN ({q('urgent_care_clinic', 'walk_in_clinic')})""",
    "Farmers markets": "taxonomy_primary = 'farmers_market' AND regexp_matches(name, '(?i)market|mercado')",
    "Live music and theaters": f"""taxonomy_primary IN ({q('music_venue', 'jazz_and_blues_venue', 'opera_and_ballet',
                                                      'theatre_venue', 'performing_arts_venue', 'comedy_club')})
        AND NOT regexp_matches(name, '{NOT_A_VENUE}')""",
    "Dog parks": f"taxonomy_primary = 'dog_park' AND NOT regexp_matches(name, '{NOT_A_DOG_PARK}')",
}

# A listing named for one practitioner ("Jane Roe, MD", "Dr. John Doe") is a person, not a place; Overture files
# many under the emergency and urgent care categories. Dropped from every category.
PERSON = r"(?i)^dr\.?\s|,\s*(m\.?d|d\.?o|p\.?a(-c)?|n\.?p|fnp(-c)?|aprn|d\.?p\.?m|d\.?d\.?s)\.?(\s|,|\||$)|\s(md|m\.d\.)$"


def boundaries():
    shp = BND / "cb_2024_us_county_500k.shp"
    if not shp.exists():
        BND.mkdir(parents=True, exist_ok=True)
        data = urllib.request.urlopen(urllib.request.Request(CB_URL, headers=UA), timeout=300).read()
        (BND / "cb_2024_us_county_500k.zip").write_bytes(data)
        zipfile.ZipFile(io.BytesIO(data)).extractall(BND)
    return shp


def greedy_dedupe(df, radius_m, key_cols):
    """Keep the highest-confidence place and drop any later one with the same key closer than radius_m.
    Distances use a local equirectangular projection, good to well under 1% at these radii."""
    df = df.sort_values(["confidence", "id"], ascending=[False, True])
    x = np.radians(df.lon.to_numpy()) * np.cos(np.radians(df.lat.to_numpy())) * 6_371_000
    y = np.radians(df.lat.to_numpy()) * 6_371_000
    cx, cy = np.floor(x / radius_m).astype(np.int64), np.floor(y / radius_m).astype(np.int64)
    keys = list(zip(*[df[c].to_numpy() for c in key_cols])) if key_cols else [()] * len(df)
    kept_cells, keep = {}, np.zeros(len(df), dtype=bool)
    for i in range(len(df)):
        k, hit = keys[i], False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in kept_cells.get((k, cx[i] + dx, cy[i] + dy), ()):
                    if (x[i] - x[j]) ** 2 + (y[i] - y[j]) ** 2 < radius_m ** 2:
                        hit = True
                        break
                if hit:
                    break
            if hit:
                break
        if not hit:
            keep[i] = True
            kept_cells.setdefault((k, cx[i], cy[i]), []).append(i)
    return df[keep]


def main():
    shp = boundaries()
    WORK.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")
    case = "CASE " + " ".join(f"WHEN {pred} THEN '{label}'" for label, pred in CATEGORIES.items()) + " END"

    # 1. Filter and categorize.
    con.execute(f"""
    CREATE TABLE cand AS
    SELECT id, trim(name) AS name, basic_category, taxonomy_primary, confidence, address_country, lon, lat,
           {case} AS category
    FROM '{EXTRACT}'
    WHERE name IS NOT NULL AND trim(name) <> ''
      AND coalesce(operating_status, 'open') NOT IN ('permanently_closed', 'temporarily_closed')
    """)
    con.execute("DELETE FROM cand WHERE category IS NULL")
    funnel = con.execute(f"""
      SELECT category, count(*) AS open_named,
             count(*) FILTER (WHERE confidence >= {MIN_CONFIDENCE}) AS confident,
             count(*) FILTER (WHERE confidence >= {MIN_CONFIDENCE} AND regexp_matches(name, '{PERSON}')) AS person
      FROM cand GROUP BY 1 ORDER BY 1""").df()
    con.execute(f"DELETE FROM cand WHERE confidence < {MIN_CONFIDENCE} OR regexp_matches(name, '{PERSON}')")

    # 2. Point in polygon against Census 2024 cartographic boundary counties.
    con.execute(f"""
    CREATE TABLE cty AS
    SELECT GEOID AS fips, geom FROM ST_Read('{shp}') WHERE GEOID IN (SELECT fips FROM '{MASTER}')""")
    con.execute("""
    CREATE TABLE pts AS SELECT *, ST_Point(lon, lat) AS pt FROM cand;
    CREATE TABLE joined AS
    SELECT p.id, c.fips FROM pts p JOIN cty c ON ST_Contains(c.geom, p.pt);
    """)
    # The 500k file is generalized and clipped to the shoreline, so a pier or a harbor-front business can fall just
    # outside every county. A US-addressed point within ~1 km of a county goes to the nearest one; the rest
    # (Canada, Mexico, offshore) are dropped.
    con.execute(f"""
    CREATE TABLE snapped AS
    SELECT id, arg_min(fips, d) AS fips FROM (
      SELECT p.id, c.fips, ST_Distance(c.geom, p.pt) AS d
      FROM pts p JOIN cty c ON ST_DWithin(c.geom, p.pt, {COAST_SNAP_DEG})
      WHERE p.address_country = 'US' AND p.id NOT IN (SELECT id FROM joined))
    GROUP BY id""")
    multi = con.execute("SELECT count(*) FROM (SELECT id FROM joined GROUP BY id HAVING count(*) > 1)").fetchone()[0]
    con.execute("""
    CREATE TABLE placed AS
    SELECT c.*, j.fips FROM cand c
    JOIN (SELECT id, min(fips) AS fips FROM joined GROUP BY id UNION ALL SELECT id, fips FROM snapped) j USING (id)""")
    unplaced = con.execute("""
      SELECT count(*) FILTER (WHERE address_country = 'US'), count(*) FILTER (WHERE address_country <> 'US'),
             (SELECT count(*) FROM snapped)
      FROM cand WHERE id NOT IN (SELECT id FROM placed)""").fetchone()
    us_outside_placed = con.execute("SELECT count(*) FROM placed WHERE address_country <> 'US'").fetchone()[0]

    # 3. Duplicates: the same name in the same category within 100 m is one place; hospital and ER listings within
    # 400 m of each other are one hospital campus.
    df = con.execute("SELECT * FROM placed").df()
    df["name"] = df.name.map(html.unescape)  # a few names arrive HTML-escaped ("&amp;")
    df["name_key"] = df.name.str.lower().str.replace(r"[^a-z0-9]+", "", regex=True)
    before = df.groupby("category").size()
    df = greedy_dedupe(df, SAME_NAME_M, ["category", "name_key"])
    hosp = (df.category == "Hospitals and urgent care") & df.taxonomy_primary.isin(
        ["hospital", "general_hospital", "specialty_hospital", "childrens_hospital", "psychiatric_hospital",
         "veterans_hospital", "emergency_department"])
    # A hospital listed twice under one name in one county (two campus entrances, one misplaced pin) is one hospital.
    campuses = greedy_dedupe(df[hosp], HOSPITAL_CAMPUS_M, []).drop_duplicates(["fips", "name_key"])
    df = pd.concat([df[~hosp], campuses])
    after = df.groupby("category").size()
    df.drop(columns=["name_key"]).to_parquet(WORK / "places_kept.parquet", index=False)

    # 4. Counts on the full grid of master counties x categories: no listing is a real 0 here.
    master = pd.read_parquet(MASTER, columns=["fips", "state_abbr"])
    grid = master[["fips"]].merge(pd.DataFrame({"category": list(CATEGORIES)}), how="cross")
    counts = df.groupby(["fips", "category"]).size().rename("places").reset_index()
    amen = grid.merge(counts, on=["fips", "category"], how="left")
    amen["places"] = amen.places.fillna(0).astype("int32")
    amen = amen.sort_values(["fips", "category"]).reset_index(drop=True)
    amen.to_parquet(OUT, index=False)

    # 5. Up to five example names per county and category: highest confidence first, one per distinct name.
    ex = df.assign(name_key=df.name.str.lower().str.strip())
    ex = ex.sort_values(["fips", "category", "confidence", "name"], ascending=[True, True, False, True])
    ex = ex.drop_duplicates(["fips", "category", "name_key"])
    ex["example_rank"] = ex.groupby(["fips", "category"]).cumcount() + 1
    ex = ex[ex.example_rank <= 5][["fips", "category", "example_rank", "name"]].rename(columns={"name": "place_name"})
    ex["example_rank"] = ex.example_rank.astype("int8")
    ex.reset_index(drop=True).to_parquet(OUT_EX, index=False)

    # Report.
    print(f"Overture release {RELEASE}; confidence >= {MIN_CONFIDENCE}")
    funnel = funnel.set_index("category")
    funnel["placed"] = before
    funnel["after_dedupe"] = after
    print(funnel.to_string())
    print(f"points in two counties at once: {multi}")
    print(f"snapped to the nearest county (US address, within ~1 km): {unplaced[2]}; "
          f"left outside every county: US-addressed {unplaced[0]}, other countries {unplaced[1]}; "
          f"placed in a US county with a non-US address: {us_outside_placed}")
    tot = amen.groupby("category").places.sum()
    print("\nUS totals:\n" + tot.to_string())

    if PEOPLE.exists():
        pop = pd.read_parquet(PEOPLE, columns=["fips", "population"])
        st = amen.groupby("fips").places.sum().rename("places").reset_index().merge(master, on="fips").merge(pop, on="fips")
        st = st.groupby("state_abbr")[["places", "population"]].sum()
        st["per_10k"] = (st.places / st.population * 1e4).round(1)
        print("\nchosen-category places per 10k people, by state (lowest and highest):")
        s = st.sort_values("per_10k")
        print(s.head(8).to_string())
        print(s.tail(8).to_string())

    # Coverage check: every master county, every category, nothing outside the master.
    n_fips = amen.fips.nunique()
    any_place = (amen.groupby("fips").places.sum() > 0).sum()
    print(f"\ncoverage: {n_fips} of {len(master)} master counties have a row for each of {len(CATEGORIES)} categories; "
          f"{any_place} have at least one place; examples for {ex.fips.nunique()} counties")
    for cat in CATEGORIES:
        print(f"  {cat}: {int((amen[amen.category == cat].places > 0).sum())} counties with at least one")
    bad = (set(amen.fips) != set(master.fips)) or len(amen) != len(master) * len(CATEGORIES) \
        or not set(ex.fips) <= set(master.fips) or any_place < 0.99 * len(master) \
        or (tot < 1000).any()
    if bad:
        sys.exit("coverage below what Overture should give; see above")


if __name__ == "__main__":
    main()
