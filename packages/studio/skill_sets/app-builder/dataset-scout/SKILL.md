---
name: dataset-scout
description: Find the public datasets that answer the brief's questions (a topic, often a story in the news), a core dataset and supplemental ones that join it, with the figures others have reported on the subject, and record where each came from. Use at the start of a data app, after writing its questions. Shortlists up to six datasets, each tied to a question, or stops with the reasons nothing answered them.
---

# Dataset scout

**Only in a data app's own package** (a root `publisher.json` that declares no `skillSets`, `workflows` or `agents`, or only the `refresh` set and workflow the `app-refresh` skill writes); anywhere else, do nothing and say so.

## What you are looking for

The data an analyst would gather to understand the subject: a core dataset a reader could use to check what the
brief claims and explore past it, and supplemental datasets that answer the questions the core cannot. Start from
the questions under "The questions" in the README, not from the topic's name, and search for each in turn. A good
core dataset:

- **Answers a question the brief raises.** "Are measles cases rising?" needs case counts over time, not
  vaccination policy text.
- **Goes deep.** One row per record, such as each complaint, case or inspection, with fields to filter and
  group by: place, type, date, outcome. Prefer it to a summary table of the same thing, even when the brief only
  quotes a total. When the publisher offers both, take the records.
- **Has the right grain.** Time and place at least as fine as the brief talks about: monthly by state, not
  yearly by country, when the brief is about one state this spring.
- **Is current.** It covers the period the brief covers. Note the last date it holds.
- **Comes from the body that collects it.** A statistics office, a regulator, a research group publishing its
  own measurements, a company or a platform reporting on itself. Prefer it to a re-publisher, and record the
  original.
- **Says where it comes from.** You can name its publisher and the page it was read on. See below.

## How to search

Search the portals in `reference/portals.md` with the place, the measure and the time span, not the
headline. Read each candidate's own page: its description, its fields, its last update, and what it says about
use. A search result's summary is not evidence of any of these.

When an article cites a source ("according to CDC data"), look for that source first.

## Supplemental data

Most questions a reader brings need data beyond the core. Look for, in this order of how often they matter:

- **The denominator.** Population, households, beds, vehicles, acres: whatever turns a count into a rate, for the
  same places and years.
- **A fair baseline.** The years before the core begins, or a longer series of the same measure from another
  body, when the core's own years are unusual (a pandemic, a change in what had to be reported).
- **Who and where.** A breakdown the core lacks: age, income, land cover, industry.
- **Why.** A cause or condition beside the outcome: weather beside fires, prices beside sales, vaccination beside
  cases, strains beside admissions.
- **What comes next.** An earlier signal of the same thing: outpatient visits before admissions, permits before
  construction, wastewater before cases.

A supplemental dataset must join the core by place or time at a grain both have (state and week, county and year).
Read its place codes and period boundaries on its own page before keeping it: a week ending Saturday against one
ending Sunday, or county names against FIPS codes, is a join `data-fetch` has to fix and say it fixed.

## Sources, and what stops one

Read `reference/sources.md`. A dataset the app will load is republished, so keep one only when it is government
data or under a licence that allows reuse, and note the licence's conditions. A source with other terms, or terms
you cannot settle, gives the app reported figures only, unless a person at Credible has the publisher's written
permission. For each source, record its publisher, what its page says about use in its own words (or "none
stated"), the URL where you read it, and the ground for using it; the app credits every one.

When the subject is a claim people argue about, look also for the figures others have reported on it: a company's
yearly report, a platform's count of what it removed, a study's headline number. Those are **reported figures**,
kept apart from measured data and always shown as theirs, as `reference/sources.md` says. They count beside the
six datasets, not among them.

Stop on a dataset when:

- its terms do not let the app republish it, as above: keep it for reported figures if it has any, and carry on,
- getting the data needs a login,
- getting it needs an API key the environment does not hold (your briefing lists the ones it does, each as an
  environment variable with the hosts it may be sent to): keep it as a source for later, with the key's name, its
  host and where to get a free one, and carry on without it,
- its key goes in the address (`?api_key=…`) rather than a header: Credible adds a key to a request's
  `Authorization` header or the header the key names, never to the address, so such a source cannot be used,
- the data is about identifiable people. A record that names a person beside what the app uses (a contact on a
  filing) passes only when the shaped data keeps nothing that picks out a person: no name, no address, and no mix
  of fields such as ZIP code, employer and date that together would.

## What to hand to the next step

For each dataset you keep, at most six, the core first:

| Field | Example |
|---|---|
| Name and publisher | "Measles cases by state", US CDC |
| Dataset page | the URL you read |
| Download URL | the file or API call you will fetch |
| Terms | what its page says about use, as worded ("Public domain (US federal government work)", "© Imperva", "none stated"), with the URL where it says so |
| Ground | government data, a licence that allows reuse, permission (from whom, when and what it covers), or reported figures only |
| Kind | measured data, or reported figures |
| Grain and span | weekly by state, 2019-01 to 2026-10 |
| Fields you will use | `week`, `state`, `cases` |
| Role | core, or the supplemental kind above |
| The question it answers | from "The questions" |
| Joins on | the place code and period it shares with the core, such as state FIPS and the week ending Saturday |
| Key | the environment variable it reads and the host it goes to, or none |

If no core dataset answers the brief, stop the build. Report each candidate you rejected and the reason, and suggest what
kind of source would answer the brief's questions. A question with no supplemental dataset stays open:
name it, and what kind of source would answer it.
