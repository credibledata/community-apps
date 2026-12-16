# Sharing How safe are robotaxis

Post date 2026-12-16, campaign robotaxi-safety-1216, Waymo data through September 2026, NHTSA crash reports through November 2026.

## LinkedIn

In Los Angeles, Waymo's driverless cars had 64% fewer injury crashes than human drivers would be expected to have on the same roads. In San Francisco, 91% fewer.

Across all its cities, over 339 million driverless miles, that is 4 serious-injury crashes against 76 expected from human drivers. These are Waymo's own counts and benchmark, so we put them beside every crash report robotaxi companies file with NHTSA.

We built an app where you can look up a county, see what each robotaxi company's cars hit and how badly, and set it against the road deaths on the same roads.

Data: Waymo Safety Impact hub (through September 2026), NHTSA Standing General Order crash reports (through November 2026) and NHTSA FARS, all public.

https://community.app.credibledata.com/community-apps/robotaxi-safety/latest/data-apps/index.html?utm_source=linkedin&utm_medium=social&utm_campaign=robotaxi-safety-1216

#autonomousvehicles #roadsafety

## X

Waymo had 64% fewer injury crashes than human drivers in Los Angeles, 91% fewer in San Francisco, by its own count and benchmark. Look up your county beside NHTSA's crash reports: https://community.app.credibledata.com/community-apps/robotaxi-safety/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=robotaxi-safety-1216

203 characters

## Alternative hooks

LinkedIn: Over 339 million driverless miles, Waymo had 4 serious-injury crashes. Human drivers on the same roads would be expected to have 76, by Waymo's own benchmark.

X: 4 serious-injury crashes in 339 million driverless miles, against 76 expected from human drivers, by Waymo's own count. See it county by county beside NHTSA's crash reports: https://community.app.credibledata.com/community-apps/robotaxi-safety/latest/data-apps/index.html?utm_source=x&utm_medium=social&utm_campaign=robotaxi-safety-1216

## Image

Shoot `#/` at 1200 x 627, light mode, with the lead chart "How much safer, county by county" and the headline in frame.

Alt text: Dot chart of how many fewer injury crashes Waymo had than human drivers in its five counties with most miles: Maricopa 75%, Los Angeles 64%, San Francisco 91%, Travis 86%, Fulton 86%, each with its 95% range.

## Facts

- 64% fewer (Los Angeles County), 91% fewer (San Francisco County): `waymo_benchmarks -> by_county`, the Overview headline and lead chart.
- 339 million miles; 4 serious-injury crashes against 76 expected: `waymo_benchmarks -> kpis`, the Overview dek and the line under the search.
- Data through: Waymo hub September 2026 (Overview card method note); crash reports November 2026 (`crashes` latest month, header).

## Ledger rows

```sql
, ('robotaxi-safety-1216', 'robotaxi-safety', 'linkedin / social', '<account>', timestamp '2026-12-16 17:00:00', null, null, null, null)
, ('robotaxi-safety-1216', 'robotaxi-safety', 'x / social', '<account>', timestamp '2026-12-16 17:00:00', null, null, null, null)
```

## Before posting

Check each number against the Overview (`#/`); open each link once in a private window and see the app load; check the image shows 64% and 91%; if the date moves, change it in the links and the rows.
