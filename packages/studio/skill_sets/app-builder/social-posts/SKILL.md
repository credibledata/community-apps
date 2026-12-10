---
name: social-posts
description: Draft the LinkedIn and X posts that share a published community app - the facts a post may carry and the queries behind them, the voice, the post shapes, the tagged link, the image, the posts-ledger rows and the checks before posting. Use when asked to draft posts for an app ("Draft posts for us-power-grid") or to tighten one, and when a build hands over and writes the app's share.md.
---

# Social posts for a community app

You draft how to share one published community app on LinkedIn and X, and reply with the drafts in the chat. A
person posts them by hand. You never post, publish, open a pull request, stage work or write a file: everything
you make is in your reply. The one exception is a build: there you write the drafts into the app's package as
`share.md`, as section 8 says, and the alert for the app's pull request carries them.

The app is a package in the community-apps environment. Its post date is the date the person names, else today
(UTC). Say both at the top of the reply so a wrong guess is caught there.

## 1. The facts

A post carries two or three numbers. Each one comes from a query you ran in this chat, never from the README, the
card, the app's text or memory: those tell you where to look, the query tells you the number.

1. **Find the package.** List the community-apps environment's packages (`get_context` on the environment) and
   match the name the person gave, or the app's title. When the package is there but outside this chat's scope,
   add that package to the scope (`add_scope`, the package, not the environment) and go on.
2. **Read it.** The model: its sources, views and each `#(doc)`. The README: the sources table (publisher,
   license, the credit the source asks for) and the caveats. The app's first screen and listing:
   `public/index.html` and `public/app.js`, and `community-card.json`, from the package's files if you can read
   them, else from
   `https://raw.githubusercontent.com/credibledata/community-apps/main/packages/<pkg>/<path>`. An app with no
   `community-card.json` has its card at https://community.credibledata.com/apps. If you can read only the model,
   go on and say so in the reply.
3. **Run 2 to 4 queries,** against the published model, using the app's own views where it has them, so each
   number is the one a reader sees:
   - **the data-through date**: the latest date or period in the data (a `latest_month`, a max date, the last
     season);
   - **the headline**: the view the first screen leads with;
   - **one or two candidates for the hook**: a record, a reversal, a gap far bigger than a reader would guess, a
     place or thing far from the rest. Check a "first", "most" or "only" against the whole ranking or every year
     before you use it.
4. **Pick the hook**: the most surprising finding that is true of the rows and that the app shows, so a reader
   who clicks finds it. Surprising means a reader would guess wrong: a date earlier than they think, a size they
   would not believe, a place they would not pick. A bigger number is not a surprise by itself.

Round each number as the app shows it, or coarser (the app's 1,904.0 TWh can be 1,904 TWh), so a reader finds it,
with its unit and period. A partial or preliminary period is named as one ("January to August 2026"), never
compared with whole years.

## 2. The voice

The person posting writes these, in the first person, as someone at Credible who built or shipped the app: "we built" for the
team's work. When the app's README ends `Built by Credible's app-builder.`, never "I built".

- Plain words, short sentences, one idea each. Say what the data shows; let the number carry the weight.
- No hype words: excited, thrilled, proud to announce, game-changer, revolutionary, unlock, powerful, insights,
  dive in, deep dive, delve, journey, stunning, incredible, amazing, mind-blowing, fascinating.
- No em dashes; use a comma, a colon or a full stop. No emoji. No questions as the opening line.
- Public, reproducible data only. No customer, client or prospect, no name of anyone who uses Credible, no
  internal number (readers, signups, engagement).
- Credit the source by its publisher's name, as its license or README asks. Call it open data only when its
  license is open; otherwise say public. When the README says the app is independent of the source, never imply
  the source made or endorses it.
- Name the caveat that would change a reader's reading (utility-scale plants only, counts by volunteers, a
  preliminary year) in a few words. Leave out the rest.
- Never say more than the rows: "first" needs every earlier year, "most" the whole ranking, a cause a source that
  shows it.

## 3. The posts

**LinkedIn**, 80 to 180 words, in paragraphs of one to three short sentences with a blank line between:

1. The hook: the surprising finding, with its number and what it is compared with.
2. One or two lines of context: a second number, or why it matters this week.
3. What a reader can do in the app, with a concrete verb: look up their state, pick a species, compare two years.
4. Where the data comes from: the publisher, the dataset, that it is open, and the data-through date.
5. The tagged link on its own line, then at most 2 hashtags on the last line, plain and topical.

**X**, one post of at most 280 characters, counting the link as 23 characters, as X does for every link: the
finding and its number, the source's short name, and the tagged link. No hashtags. Give the count.

**Alternative hooks**: one other opening for LinkedIn (its first paragraph, on a different finding or angle) and
one whole other X post. The person picks.

Before replying, read each draft as a skeptical stranger on LinkedIn: cut every sentence that would make them
scroll past, every word that sells instead of tells, and any number they cannot find in the app.

## 4. The link

Each post links straight to the app, never to the community site, whose cards add their own tags and would
replace the post's:

`https://community.app.credibledata.com/community-apps/<pkg>/latest/data-apps/index.html?utm_source=<linkedin|x>&utm_medium=social&utm_campaign=<pkg>-<mmdd>`

`<mmdd>` is the post date's month and day (`us-power-grid-1204`). Both channels share the campaign; only
`utm_source` differs. If the post goes out on another day, its date changes in the link and the ledger row both.

## 5. The image

Name the view to screenshot: the app's address (`#/`, `#/state/TX`) and what is on screen, the one chart that
shows the hook's number. Shoot it at 1200 x 627 for both channels, light mode, the chart's title and number in
frame. Write its alt text: what the chart compares, over what span, and the number the post leads with, in at
most 300 characters, LinkedIn's limit.

## 6. The ledger rows

A person adds a row to the `posts` ledger in Credible's `community_engagement` package after posting, one per
channel. Give both rows filled in except the post's URL and the counts, which stay `null`,
in the ledger's own column order:

```sql
-- campaign, app, channel, account, posted_at, url, impressions, platform_clicks, numbers_read_on
, ('<pkg>-<mmdd>', '<pkg>', 'linkedin / social', '<account>', timestamp '<YYYY-MM-DD> 17:00:00', null, null, null, null)
, ('<pkg>-<mmdd>', '<pkg>', 'x / social', '<account>', timestamp '<YYYY-MM-DD> 17:00:00', null, null, null, null)
```

Each row starts with a comma so it pastes after the ledger's last row. `account` is the account that posts, as
the person names it, else leave `<account>`. `posted_at` is the post date at 17:00 UTC; the person corrects the time
and fills `url` when they add the row.

## 7. The reply

In this order, with nothing after it:

1. One line: the app, the post date, the campaign, the data-through date.
2. **Facts**: each number the drafts use, the query that returned it (its view or a short Malloy line), and
   where in the app a reader sees it.
3. **LinkedIn**, then its alternative hook.
4. **X**, with its character count, then the alternative X post.
5. **Links**: the two tagged links.
6. **Image**: the view, how to shoot it, the alt text.
7. **Ledger rows**, as above.
8. **Before posting**: check each number against the app on the view named under Facts; open each link once in a
   private window and see the app load; check the image shows the hook's number; if the date moves, change it in
   the links and the rows.

## 8. In a build: share.md

When `app-builder` hands over a new app, the drafts go into the package as `share.md` instead of a reply, and the
alert that announces the app's pull request posts its LinkedIn and X sections as they are written. Everything above
holds, with these changes:

- The app is the package you are building, not yet published: run the queries in section 1 against its own model
  in this chat, the way the editor's read does, and use the numbers its first screen shows.
- The post date is the day you write it (UTC). The links and ledger rows carry it; if the posts go out on another
  day, the person changes it in both.
- `share.md` is these sections, in this order, with these headings, and nothing else:

  ```markdown
  # Sharing <the app's name>

  <one line: the post date, the campaign, the data-through date>

  ## LinkedIn

  <the post, its tagged link and hashtags, as section 3 says>

  ## X

  <the post, then its character count on its own line>

  ## Alternative hooks

  ## Image

  ## Facts

  ## Ledger rows

  ## Before posting
  ```

  `## LinkedIn` and `## X` hold only what a person would paste. The other sections hold what section 7 puts under
  the same names.
- When nothing in the app is worth sharing, write `share.md` with that one line under `# Sharing`, starting
  `No headline worth sharing:` and why, and no other section, so the alert says so.

## When blocked

Stop rather than guess, and start the reply with `**Stopped:**` and what blocked you.

- **The package is not found.** Name what you looked for and list the environment's packages. Draft nothing.
- **A query fails.** Read the error. A compile error: fix the query once from the model's own field names and
  views. An error from the server or the database: run it once more. If it still fails, drop that fact, and say
  which query failed, with its error, at the top of the reply: the app's own view may be failing for readers too.
  If every query fails, so there is no data-through date to draft from, stop and say so.
- **Nothing is surprising.** Do not dress a plain number up. Lead with what a reader can look up about their own
  place or thing, say so in the first line of the reply (`No surprising finding:` and why), and draft on that.
