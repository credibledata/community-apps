# Sources and credit

Any public source may be used: a statistics office, a regulator, a research group, a company's report, a platform's
transparency page, a study, a press release, an archive, an API that answers without a login. What a source's page
says about use does not decide whether the app may use it. What matters is that the reader can see where every
number came from, and that the app never passes off someone else's figure as its own measurement.

## Record, for every source

| What | Example |
|---|---|
| The publisher, and the original when the publisher passes it on | US CDC; or "Our World in Data, from the Global Carbon Project" |
| What its page says about use, in its own words, with the URL where it says so | "CC BY 4.0"; "© 2025 Imperva, all rights reserved"; "none stated" |
| The page you read and the file or call you fetched | both URLs |
| The date you fetched it | 2026-12-11 |

These go in the README's sources table and on About the data. Never write that a source is open, free or public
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
  report, a platform's count of the accounts it removed, a study's headline share. The app cannot check it.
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

## Still refused

- A source that needs a login.
- A source that needs an API key the environment does not hold, or one whose key goes in the address.
- Data about identifiable people, as `SKILL.md` says.
