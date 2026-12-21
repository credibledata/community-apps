# Places tables

Built by `pipeline/places/fetch_overture.py` (caches the US extract) and `pipeline/places/build_amenities.py`
(everything else). Both run with the package venv from the package root.

## Source

- **Overture Maps Places**, published by the Overture Maps Foundation. Release `2026-12-16.0`, read on 2026-12-18
  from `s3://overturemaps-us-west-2/release/2026-12-16.0/theme=places/type=place/*` (GeoParquet, anonymous).
  Docs: https://docs.overturemaps.org/guides/places/ and https://docs.overturemaps.org/schema/reference/places/place/
- Schema used: `names.primary`, `basic_category`, `taxonomy.primary`, `taxonomy.hierarchy`, `taxonomy.alternates`,
  `confidence`, `operating_status`, `addresses[1].country`, `sources[].dataset`, `geometry`. The old `categories`
  field was removed in the September 2026 release; nothing here reads it.
- **Terms.** Places has no single license; each record carries its source's. Per
  https://docs.overturemaps.org/attribution/ the sources in the places we keep, and their terms:

  | `sources.dataset` | places kept that cite it | terms |
  |---|---:|---|
  | Overture, Overture-signals | 2,141,199 / 1,462,711 | Overture's own conflation and signal records; the attribution page lists no separate license for them |
  | meta | 1,214,472 | CDLA Permissive 2.0 |
  | Foursquare | 516,738 | Apache 2.0, with the Foursquare notice below |
  | BrightQuery | 262,711 | CDLA Permissive 2.0 |
  | Microsoft | 109,344 | CDLA Permissive 2.0 |
  | AllThePlaces | 17,876 | CC0 1.0 |
  | DAC, Uberall, RenderSEO, Birdeye, PinMeTo | 17,733 / 8,594 / 205 / 152 / 3 | CDLA Permissive 2.0 |

- **Credit line to show**: "Places: Overture Maps Foundation, overturemaps.org, release 2026-12-16. Data from Meta,
  Microsoft, BrightQuery, DAC, Uberall, RenderSEO, Birdeye and PinMeTo, available under CDLA Permissive 2.0. Data
  from Foursquare. Copyright 2024 Foursquare Labs, Inc. All rights reserved. Available under Apache 2.0. Foursquare
  data was transformed to the Overture schema. Data from AllThePlaces, available under CC0 1.0." The Foursquare
  lines are required. Its NOTICE file: https://opensource.foursquare.com/places-notice-txt/
- **County shapes**: Census Bureau 2024 cartographic boundary file, counties, 1:500,000
  (`cb_2024_us_county_500k`), https://www2.census.gov/geo/tiger/GENZ2024/shp/cb_2024_us_county_500k.zip, public
  domain. Its 3,235 GEOIDs include all 3,144 master fips; the 91 others are Puerto Rico and the island areas and are
  not used.

## The extract (`data-local/raw/overture/places_us_2026-12-16.0.parquet`)

23,458,554 rows: every place whose bbox lies inside one of four boxes (lon/lat degrees): lower 48
(-125.0, 24.3, -66.85, 49.5), Alaska (-180.0, 51.0, -129.9, 71.6), the Aleutians west of the antimeridian
(172.0, 51.0, 180.0, 53.1) and Hawaii (-160.6, 18.8, -154.7, 22.4). The boxes also catch southern Canada, northern
Mexico and some of the Bahamas; the county join drops them. Each box is its own `SELECT` with plain range filters on
`bbox` so DuckDB skips row groups by their statistics; one thread, so one request at a time to the bucket. The exact
query, as run (the same `SELECT` once per box, joined with `UNION ALL`; the fetch script prints it when it runs):

```sql
COPY (
  SELECT id,
         names."primary" AS name,
         basic_category,
         taxonomy."primary" AS taxonomy_primary,
         taxonomy.hierarchy AS taxonomy_hierarchy,
         taxonomy.alternates AS taxonomy_alternates,
         confidence,
         operating_status,
         addresses[1].country AS address_country,
         list_distinct(list_transform(sources, lambda s: s.dataset)) AS source_datasets,
         ST_X(geometry) AS lon,
         ST_Y(geometry) AS lat
  FROM read_parquet('s3://overturemaps-us-west-2/release/2026-12-16.0/theme=places/type=place/*')
  WHERE bbox.xmin >= -125.0 AND bbox.xmax <= -66.85 AND bbox.ymin >= 24.3 AND bbox.ymax <= 49.5
UNION ALL ... -180.0/-129.9/51.0/71.6 ... UNION ALL ... 172.0/180.0/51.0/53.1 ... UNION ALL ... -160.6/-154.7/18.8/22.4
) TO 'data-local/raw/overture/places_us_2026-12-16.0.parquet' (FORMAT parquet, COMPRESSION zstd)
```

## `amenities` (`data-local/tables/amenities.parquet`)

Grain: one row per master county and category. Key: (`fips`, `category`). 44,016 rows = 3,144 counties x 14
categories.

| column | meaning |
|---|---|
| `fips` | 5-character county fips from the master list |
| `category` | reader label, one of the 14 below |
| `places` | count of Overture places in the county that pass every rule below. Integer, places. **0 is a real value**: no listing passed. Rates per person are left to the model, which joins the population table |

## `amenity_examples` (`data-local/tables/amenity_examples.parquet`)

Grain: one row per county, category and example. Key: (`fips`, `category`, `example_rank`). 143,333 rows, all 3,144
counties. Only (fips, category) pairs with at least one place have rows.

| column | meaning |
|---|---|
| `fips` | 5-character county fips |
| `category` | reader label, as in `amenities` |
| `example_rank` | 1 to 5: highest `confidence` first, ties broken by name; one row per distinct name (case-insensitive) |
| `place_name` | `names.primary`, HTML entities decoded. Business and venue names; chains repeat across counties |

## Categories and the Overture values that feed each

Values are `taxonomy.primary` unless marked `basic_category` or "hierarchy contains" (`taxonomy.hierarchy`). The
categories do not overlap: a place counts in one at most.

| category | Overture values | extra rule |
|---|---|---|
| Grocery stores | hierarchy contains `grocery_store` (`grocery_store`, `organic_grocery_store`, `international_grocery_store`, `asian_grocery_store`, `mexican_grocery_store`, `indian_grocery_store`); `superstore`. Also `discount_store`, `department_store`, `specialty_foods_store`, `warehouse_club_store`, `wholesale_grocer` when the name starts with a full-line grocery chain (Aldi, Lidl, Trader Joe's, Whole Foods, Walmart Supercenter, Sam's Club, Costco, BJ's Wholesale, Grocery Outlet, Save A Lot, Meijer, WinCo, Sprouts, Smart & Final, Food 4 Less, SuperTarget); and generic `shopping` or `food_and_beverage_store` when the name says supermarket, supermercado, grocery, IGA, Piggly Wiggly, Food Lion, Lowe's Market, Super S Foods or mercantile | names with pick up, curbside, delivery, pharmacy, fuel, gas station, optical, vision center, tire, auto care, photo, or ending in bakery are dropped (store departments listed as their own place) |
| Coffee shops and cafes | `coffee_shop`, `coffee_roastery`, `cafe` | |
| Restaurants | `basic_category = restaurant` (all its cuisine values); `diner`, `gastropub`, `bistro`, `tapas_bar`, `fondue_restaurant` | fast food (`basic_category = fast_food_restaurant`) and bakeries, sandwich, ice cream and dessert shops are not counted |
| Bars and breweries | hierarchy contains both `alcoholic_beverage_venue` and `bar` (`bar`, `sports_bar`, `pub`, `cocktail_bar`, `wine_bar`, `dive_bar`, `beer_bar`, `hookah_bar`, `irish_pub`, `gay_bar`, `speakeasy`, `hotel_bar`, `tiki_bar`, `cigar_bar`, `whiskey_bar`, `drive_thru_bar` ...); `brewery`, `beer_garden` | wineries, distilleries and lounges are not counted |
| Gyms and fitness studios | hierarchy contains `fitness_studio` (`yoga_studio`, `pilates_studio`, `boot_camp`, `barre_class`, `tai_chi_studio`); `gym`, `cycle_studio`, `boxing_gym` | `fitness_trainer` is left out: most are one person |
| Parks | `park`, `state_park`, `national_park`, `nature_reserve`, `botanical_garden` | names with park district, department, dept, office, building + number, visitor page, photography dropped (agencies and pages). `dog_park`, `playground`, `water_park` are not counted here |
| Hiking and biking trails | hierarchy contains `recreational_trail_or_path` (`hiking_trail`, `mountain_bike_trail`) | Overture has no trailhead value; trailheads appear inside `hiking_trail` by name |
| Libraries | `library` | names with little free library, friends of, foundation, school, fire, rescue dropped. University and law libraries stay |
| Bookstores | hierarchy contains `bookstore` (`bookstore`, `used_bookstore`, `academic_bookstore`, `comic_books_store`) | |
| Pharmacies | `pharmacy`, `drugstore` | |
| Hospitals and urgent care | hospitals: hierarchy contains `hospital` (`hospital`, `general_hospital`, `specialty_hospital`, `childrens_hospital`, `psychiatric_hospital`, `veterans_hospital`) and the name says hospital, medical center or infirmary and no department word (clinic, cardiology, imaging, lab, rehab, therapy, surgery, cancer, institute, physician, group, foundation, unit, pavilion, building, office, a colon, and others listed in the script); `emergency_department` when the name says emergency, ER, hospital or medical center. Urgent care: `urgent_care_clinic`, `walk_in_clinic` | the generic `emergency_or_urgent_care_facility` is left out: nearly all of it is individual doctors. Hospital and ER listings within 400 m of each other count as one campus, and one name in one county counts once |
| Farmers markets | `farmers_market` | the name must say market or mercado; the rest of that value is produce wholesalers and farm stands |
| Live music and theaters | `music_venue`, `jazz_and_blues_venue`, `opera_and_ballet`, `theatre_venue`, `performing_arts_venue`, `comedy_club` | names with school, academy, education, company, productions, entertainment, festival, records, telegram, DJ, band, choir, orchestra, ensemble, players, guild, society, association, Inc or LLC dropped (troupes, events and businesses, not venues). `karaoke_venue`, `choir`, `band_orchestra_symphony` are not counted |
| Dog parks | `dog_park` | names with Dogtopia, daycare, boarding, groom, kennel, resort, hotel dropped (dog businesses) |

## Rules applied to every place, in order

1. **Open only.** `operating_status` `permanently_closed` (497,607 rows in the extract) and `temporarily_closed`
   (793) are dropped. A null status (8.7M rows, 37%) is kept: Overture leaves it null when it does not know.
2. **A name is required**; places with no `names.primary` cannot be shown or checked.
3. **Confidence at least 0.5.** `confidence` is Overture's estimate that the place exists. Read on 40 random
   categorized places with confidence 0.40 to 0.50 and 40 with 0.50 to 0.60 (2026-12-18): below the line about 21 of
   40 looked like a real place of the stated kind (others: a resort filed as a restaurant, an auto-parts maker, a
   caterer, a "Battery pack", a quilt trail, a recreation department, a photography page); above it about 30 of 40
   did. Of about 2.30M categorized, open, named US-addressed places, about 128k (5.6%) sit below 0.5, most from Meta
   alone. Raising the bar to 0.8 would cut categories by 17% (Libraries) to 46% (Trails) without fixing the
   overcounts described below.
4. **No people.** Names that read as one practitioner (`Dr. ...`, `..., MD`, `, DO`, `, PA`, `, NP`, `, FNP`,
   `, DPM`, `, DDS`, ending in `MD`) are dropped from every category: 1,620 places in the boxes before the county
   join, 473 of them in Hospitals and urgent care. None of the chosen categories is about a person; a pure name with no credential still gets through
   (one seen: an urgent care listed as a person's name).
5. **County by point in polygon** against `cb_2024_us_county_500k` (DuckDB spatial `ST_Contains`). No point fell
   in two counties. The 500k shapes are generalized and clipped to the shoreline, so a US-addressed point outside
   every county but within 0.01 degrees (about 1 km) of one goes to the nearest county: 1,648 places (piers,
   harbors, beach fronts). 39 US-addressed points stay outside every county and are dropped, as are 286,465 points
   in Canada, Mexico and the Bahamas. 32 kept points sit inside a US county but carry a non-US address; the polygon
   wins.
6. **Duplicates.** Within a category, the same name (lowercased, letters and digits only) within 100 m counts once,
   keeping the higher confidence. Hospitals as above. This removed 0.4% to 1.2% per category, and 6,343 (28%) of
   the Hospitals and urgent care listings, nearly all through the campus rule.

## Coverage (run of 2026-12-18)

All 3,144 master counties have a row for each of the 14 categories, every county has at least one place, and no fips
outside the master appears. The script exits non-zero if that breaks, if fewer than 99% of counties have any place,
or if any category's national total is under 1,000.

| category | US total | counties with at least one |
|---|---:|---:|
| Restaurants | 1,120,661 | 3,139 |
| Parks | 191,559 | 3,073 |
| Bars and breweries | 164,706 | 2,955 |
| Gyms and fitness studios | 163,261 | 2,933 |
| Coffee shops and cafes | 157,282 | 3,054 |
| Grocery stores | 123,498 | 3,111 |
| Pharmacies | 68,809 | 2,963 |
| Live music and theaters | 44,705 | 2,587 |
| Libraries | 30,996 | 3,092 |
| Bookstores | 21,581 | 2,006 |
| Hiking and biking trails | 17,731 | 1,677 |
| Hospitals and urgent care | 16,383 (9,699 hospital or ER campuses, 6,684 urgent care) | 2,414 |
| Farmers markets | 13,685 | 2,322 |
| Dog parks | 6,342 | 1,307 |

Places in these 14 categories per 10,000 people, by state, using `people.population`: lowest UT 52.9, IN 53.5,
AL 54.3, AZ 54.4; highest VT 85.7, HI 89.8, DC 118.3. No state stands out as thin.

## What the counts are and are not

- Counts are **listings in Overture**, not a census of businesses. For food, drink and fitness they run well above
  official establishment counts (Restaurants about 1.1M, Bars 165k, Grocery 123k), because Overture keeps listings
  whose closing it has not seen and small or misfiled businesses. Compare counties with each other, not with an
  outside total.
- **Grocery stores** include bodegas, ethnic and specialty grocers and some misfiled distributors, not only
  supermarkets: in two random draws of 20, about 8 and 9 were full supermarkets, about 14 and 13 were grocery
  stores of some kind. Chains that Overture files elsewhere are pulled in by name; others may be missed.
- **Hiking and biking trails** are thin: Overture's places come from business and map-listing sources, not from
  trail maps, so 1,467 counties have none. Gallatin County, MT shows 31.
- **Live music and theaters** is the noisiest category: in 20 random places after the name rule, 12 looked like a
  venue.
- **Hospitals** still count some departments and clinics that carry a hospital name; urgent care undercounts
  clinics that Overture files under other health values.
