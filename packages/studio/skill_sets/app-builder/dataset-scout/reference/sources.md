# Sources and credit

What a source's page says about use decides how the app may use it. The reader can see where every number came
from, and the app never passes off someone else's figure as its own measurement.

## What the app may republish

An app republishes a source when it copies the source's data: into a managed table, into a file in `data/`, or into
a download. It republishes only:

- **Government data**: data a government body publishes for the public, such as a statistics office, a regulator,
  an agency, a court or a legislature. Where its page sets conditions, such as an open government licence or a
  credit in set words, follow them. Where its page limits reuse, the limit holds, and the source counts as
  anything else below.
- **Data under a licence that allows reuse**: a public domain dedication, CC0, CC BY, CC BY-SA, ODbL, an open
  government licence, or another licence that lets anyone copy and reshape the data. Follow its conditions: credit
  the source as the licence asks, and under share-alike say in the README that the shaped tables carry the same
  licence. A licence that bars commercial use or derived works does not allow this reuse: Credible is a company,
  and the app reshapes what it loads.

**Anything else, or anything unclear, is not republished**: a page that reserves all rights, terms that allow
personal use only, a page that states no terms, or terms you cannot settle from the page. Such a source can be used
in two ways only:

- **Quoted as a figure with a link.** A few figures, typed by hand and shown as the source's own, as "Measured data
  and reported figures" below says. Never its dataset.
- **With permission.** A person at Credible gets the publisher's written permission. You never ask for it yourself:
  build without the source, and name it under "What is next" with what the app would gain. When permission is
  given, the README's sources entry records who gave it, when, and what it covers. That entry is the record
  the reviewer checks, and the app approver sees it before approving.

## Record, for every source

| What | Example |
|---|---|
| The publisher, and the original when the publisher passes it on | US CDC; or "Our World in Data, from the Global Carbon Project" |
| What its page says about use, in its own words, with the URL where it says so | "CC BY 4.0"; "© 2025 Imperva, all rights reserved"; "none stated" |
| The ground for using it | government data; a licence that allows reuse; permission, from whom, when and what it covers; or reported figures only |
| The page you read and the file or call you fetched | both URLs |
| The date you fetched it | 2026-12-11 |

These go in the README's sources table, the ground beside the terms, and on About the data. Never write that a source is open, free or public
domain unless its page says so.

## Credit

- The page and the README credit every source by its publisher's name, with a link: "Source: <publisher>,
  <dataset or report>". When the source's page asks for particular wording, use it.
- Say that the data was reshaped whenever it was.
- The app is not the publisher: never its logo, its name as a brand, or its palette.

## Measured data and reported figures

Two kinds of source, never mixed:

- **Measured data** is records or counts the app works from: one row per event, place and period, or a published
  series with its method. The app computes on it, and its numbers are the app's own.
- **A reported figure** is a number a body published about itself or about what it saw: a company's annual
  report, a platform's count of the accounts it removed, a study's headline share. The app cannot check it. A
  figure quoted from a source the app may not republish is a reported figure too.
  - Each one is a row in a table of its own, `<package>__reported`: who reported it, what they say they measured
    (in their words where short), the period it covers, the figure and its unit, the date it was published, and
    the link.
  - It is shown as theirs, in every sentence and label: "Imperva reported that 51 in 100 requests were
    automated", never "51 in 100 requests are automated".
  - Two bodies' figures never share one line or one total, and a reported figure never extends a measured series.
    Where they count the same thing differently (requests against bandwidth, accounts removed against accounts
    active), each card says how.
  - A card of reported figures says, under what it cannot tell the reader, who is counting and what they sell.

## Getting it right

- **Find the original.** An aggregator, a news article or an encyclopedia page that quotes a figure is a pointer.
  Open the body that published it, read the figure there, and credit that body. When the original cannot be
  opened, keep the figure only if two independent pages quote it the same way, and say in the README that it is
  second-hand and from where.
- **A compilation names its own sources.** A workbook's description sheet, a report's footnotes or a portal's
  notes can credit a series to someone else. Credit that someone.
- **Definitions change between editions.** A yearly report that changes what it counts makes a broken series.
  Record each edition's definition, and mark the break on the chart.

## Refused

- A source that needs a login.
- A source that needs an API key the environment does not hold, or one whose key goes in the address.
- Data about identifiable people, as `SKILL.md` says.
