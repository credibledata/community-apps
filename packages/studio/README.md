# studio

The agents that build the apps in this repository. It holds no app of its own.

## app-builder

Turns a topic, and any articles on it, into a public data app in a new package under `packages/`. Start it in the
community-apps environment in Credible: in a chat, pick `app-builder` and ask for an app, for example "Build an
app on this year's measles cases in the US." It finds openly licensed data, loads it into managed
tables in the environment's `community` database, models it in Malloy, builds the app in its own agent computer
and opens a pull request on this repository. The tables are not in the pull request; the app's README names them
and the scripts that rebuild them.

Merging that pull request publishes the app. The app's `community-card.json` then reaches `main`, and the
[community-card workflow](../../.github/workflows/community-card.yml) opens a pull request on the community site
listing it. Merging that one deploys the site.

- `agents/app-builder/instructions.md`: what the agent does and the rules it keeps.
- `agents/data-app-skills/`: how it finds and fetches data, builds an app, and draws its card art.
- `scripts/card_art.py`: the check a card's art must pass, run by the agent and by the listing workflow.
- `templates/data-app/`: the page, frame, chart module and styles each app starts from. The agent computer mounts
  this package read-only beside the app, and the skills copy from here.

The skills and the templates live here: change them in this package. Running the agent needs the right to edit
this package, since its agent computer mounts it.

## Its four tasks

- **Propose topics** (`agents/app-builder/tasks/propose-topics.md`) refreshes `topics.md` here: three to five
  topics people are talking about this week, each with a claim to check or something a reader can look up, and
  the open data that settles it, ranked, each with the package name it would get. It runs only on
  a schedule: on the agent's page in Credible, Add schedule on the task's row. Each run opens a pull request on
  this package; reorder or edit the list there, add your own with `Added by:`, and merge. While that pull request
  is open, later runs stop.
- **Build next topic** (`agents/app-builder/tasks/build-next-topic.md`) builds one topic from the list. Press Run
  now with the topic's package name as the note. Never schedule it: a scheduled run cannot create a package.
  Then open the run's chat and start the work it staged. A build takes several turns of up to 10 minutes each;
  when one ends with a **Progress:** note and nothing queued, send "continue". It ends by opening the app's pull
  request.
- **Revisit an app** (`agents/app-builder/tasks/revisit-app.md`) picks the app this agent built that has gone longest
  without a change (its README ends with `Built by Credible's app-builder.`), or the one named in a Run now note,
  and stages a revisit in its package: fresh data, the card's info mark, the theme, the first screen, and one more source. It ends with a
  pull request on the app, like a build. Meant to run monthly. A revisit also moves an older app whose source keeps
  publishing onto a keyed table, so the weekly refresh covers it from then on.
- **Refresh app data** (`agents/app-builder/tasks/refresh-data.md`) fetches each app's source again and appends the
  new release to its keyed table, for every app whose README has a `## Refresh` section, or the one named in a Run
  now note. It changes no package and opens no pull request: readers see the new data once the load ends. Meant to
  run weekly. A release that revised old rows without adding a period fails its load, and the run says so: only a
  person can reload that table.

The builder opens its pull request with `publish_package`. Credible holds that publish until the pull request can
merge, so **approving the pull request publishes the app**: request changes rather than approve with a note. Keep
the rule on `main` that a pull request needs an approval; without it the app would go live as soon as it is built.
Running Build next topic also asks for the app's data in managed tables; in a chat, the builder asks first.

`publisher.json` needs a `cron` beside each task. It is only the intended rhythm, weekly for proposals and refreshes
and monthly for revisits; nothing runs until someone adds a schedule on the agent's page.

## Data that grows

An app whose source keeps publishing keeps its data in a keyed table in the `community` database's `series` schema,
so the refresh can append each release. A run cannot create a schema, so before the first such app a person makes it
once, with any first table, from a laptop:

```sh
cred add load community series.<package>__<table> <file>.parquet --key <columns>
```

Each row carries `vintage`, the newest period of the release it came from, and the app reads the newest vintage of
each record. A run only appends: correcting a stored row takes a person, with `cred add load` and `--mode replace`.

## Sources that need a key

A topic or a revisit may name a source that needs a free API key. The agent never signs up for one. An environment
admin adds the key once, under API keys in Credible, with the hosts it may be sent to; from then on the builder's
agent computer can use it and never sees it written down. Credible adds the key only to a request header, so a
source that wants its key in the address cannot be used. Until a key is added the builder builds without that
source and says so.
