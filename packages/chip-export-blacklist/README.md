# Who America bars from buying its chips

A lookup and explorer over the US government's export and sanctions screening lists: which companies, in which
countries, the US has barred from receiving its technology, since when and why, with the Entity List (the list
that bars advanced chips) at the centre.

## The articles

- [Lutnick Misleads on Chip Export Controls in Senate Hearing](https://www.factcheck.org/2026/12/lutnick-misleads-on-chip-export-controls-in-senate-hearing/), FactCheck.org, December 18, 2026
- Senate passes chip export control bills amid the Nvidia–Megaspeed scandal, CNBC, December 20, 2026

At a December 17 Senate hearing, Commerce Secretary Howard Lutnick said Nvidia's private no-sell list was
"effectively the same" as the Commerce Department's Entity List; senators asked why Megaspeed, investigated since
late 2024, was only added to the list in November 2026.

## The questions

**1. Is the US barring more companies than it used to?** How many entities the Bureau of Industry and Security has
added to the Entity List each year. Needs one row per listing with its start date. Baseline: the years before
2018, when chip controls on China began in earnest, against 2018 onward.

*Answer:* yes, by about six times. 273 listings a year were added in 2018–2025, against 47 a year in 2008–2017 (`entity_list -> kpis`); 2022 was the peak, with 473. Rests on the Consolidated Screening List.

**2. Where are they?** The countries the listed companies are in: China against everyone else, and the hubs that
chips are said to pass through (Singapore, Malaysia, Thailand, the UAE). Needs each listing's addresses. Baseline:
each country's share of all listings, and the years before 2022.

*Answer:* mainland China holds 1,004 of the 2,806 listings (36 in 100); Russia is next. The transit hubs hold 194, and all 7 listings added so far in 2026 are in hubs (Malaysia, Singapore, Thailand), Megaspeed among them (`by_country_group`, `records`). Rests on the Consolidated Screening List.

**3. Why were they added?** The reasons and batches BIS gives for each addition. Needs the Federal Register
notices the listings cite, joined by citation. Baseline: the mix of reasons across all years.

*Answer:* rules about Russia and Belarus added 1,596 listings, 57 in 100; rules about advanced chips and AI added 137. The biggest single rule, 89 FR 96837 of 2024-12-05, a chips rule, added 135 (`by_reason`, `biggest_batches`). Rests on the screening list joined to the Federal Register.

**4. Is this company on a list?** A reader's lookup: whether a company, or its subsidiaries, is on the Entity List
or another US export or sanctions list, since when, and under what licence policy. Needs every entry of the
consolidated list. Baseline: none; it is a lookup.

*Answer:* the Records view searches 16,050 listings on 11 lists by name and other names. 1,638 Entity List listings, 58 in 100, carry a presumption of denial (`by_policy`). Rests on the Consolidated Screening List.

**5. Compared with how much tech they trade?** Listings set against a country's high-technology exports, so a
small hub with many listings stands out from a large exporter. Needs high-tech exports by country and year,
joined by country code. Baseline: listings per US$10 billion of high-tech exports, across countries.

*Answer:* Pakistan has 4,022 listings per US$10 billion of yearly high-tech exports, China 11.7, Singapore 1.9 and Germany 0.78 (`per_hightech`, 19 countries with at least 10 listings). Rests on the screening list joined to World Bank high-tech exports.

## Sources

| Dataset | Publisher | Terms | Fetched | Joins on |
|---|---|---|---|---|
| [Consolidated Screening List](https://www.trade.gov/consolidated-screening-list) (core: 26,391 entries on 11 lists; 16,050 organisation listings kept, 2,806 on the Entity List) | International Trade Administration, US Department of Commerce | US government work, public domain | 2026-12-24 | listing; country (ISO alpha-2 of the first address) |
| [Federal Register documents of the Bureau of Industry and Security](https://www.federalregister.gov/agencies/industry-and-security-bureau) (3,009 documents, 1994–2026) | Office of the Federal Register | US government work, public domain | 2026-12-24 | citation `<volume> FR <page>`, matched by volume and page range |
| [High-technology exports, current US$ (TX.VAL.TECH.CD)](https://data.worldbank.org/indicator/TX.VAL.TECH.CD) and the country list | World Bank, World Development Indicators | CC BY 4.0 | 2026-12-24 | ISO alpha-2 / alpha-3 |

**Refresh: none.** The screening list updates daily, but the headline is listings per year since 2018, which moves
only when the Bureau of Industry and Security publishes a batch, every few weeks to months; the monthly revisit
loads a new month's tables.

**Speed: no materialization.** The tables are small (16,050 listings at most), so every view queries them live; no
`#@ persist` is declared.

**Personal data.** Entries that name a person are removed: those typed `Individual`, and, on the lists with no type
column, names with no organisation marker such as Co., Ltd, Institute or Technology. 10,341 of 26,391 entries were
dropped; a few companies with bare names go with them. Addresses are cut to their country code.

**Limits.** The list is today's: companies later removed are gone, so early years count only those still listed.
Each listing's reason is read from the title and summary of the first rule it cites.

Left out: Census Bureau semiconductor exports (HS 8542) by country, which needs a key in the URL that Credible cannot add.

## The card

- The thing: a microchip with a "barred" sign over it. **Picked**: it names chips and the ban at a glance, unlike any other card.
- The place: a world map shaded by listings; China would dominate and it reads as any map.
- The unit: 2,806 small chips, mostly purple; too small to read at card size.

## Rebuild

```sh
bash pipeline/fetch.sh /tmp/raw
python3 -I pipeline/shape_lists.py /tmp/raw /tmp/shaped
python3 -I pipeline/shape_countries.py /tmp/raw /tmp/shaped
```

Managed tables in the `community` database, loaded 2026-12-24 from those files:

| Table | Rows | Written by |
|---|---|---|
| `chip_export_blacklist__listings` | 16,050 | shape_lists.py |
| `chip_export_blacklist__listing_countries` | 14,948 | shape_lists.py |
| `chip_export_blacklist__listing_notices` | 4,211 | shape_lists.py |
| `chip_export_blacklist__notices` | 3,009 | shape_lists.py |
| `chip_export_blacklist__countries` | 220 | shape_countries.py |
| `chip_export_blacklist__hightech_exports` | 2,846 | shape_countries.py |

Built by Credible's app-builder.
