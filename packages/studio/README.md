# studio

The skills and workflows that build the apps in this repository. It holds no app of its own.

## app-builder

Turns a topic, and any articles on it, into a public data app in a new package under `packages/`. Start it in the
community-apps environment in Credible: in a chat, pick the `app-builder` skill set and ask for an app, for example "Build an
app on this year's measles cases in the US." It finds openly licensed data, loads it into managed
tables in the environment's `community` database, models it in Malloy, builds the app in its own agent computer
and opens a pull request on this repository. The tables are not in the pull request; the app's README names them
and the scripts that rebuild them.

Merging that pull request publishes the app. The app's `community-card.json` then reaches `main`, and the
[community-card workflow](../../.github/workflows/community-card.yml) opens a pull request on the community site
listing it. Merging that one deploys the site.

- `skill_sets/app-builder/`: the `app-builder` skill set. Its `app-builder` skill holds what the builder does and
  the rules it keeps, and its editor's read; the other skills say how it finds and fetches data, builds an app, and
  draws its card art.
- `workflows/`: the three jobs below, one brief each.
- `scripts/card_art.py`: the check a card's art must pass, run by the builder and by the listing workflow.
- `templates/data-app/`: the page, frame, chart module and styles each app starts from. The agent computer mounts
  this package read-only beside the app, and the skills copy from here.

The skills and the templates live here: change them in this package. Running the builder needs the right to edit
this package, since its agent computer mounts it.

## Its three workflows

- **Propose topics** (`propose-topics`) refreshes `topics.md` here: three to five
  topics people are talking about this week, each with a claim to check or something a reader can look up, and
  the open data that settles it, ranked, each with the package name it would get. It runs only on
  a schedule: in Credible, give the workflow a schedule in a workspace, which makes it that workspace's agent. Each run opens a pull request on
  this package; reorder or edit the list there, add your own with `Added by:`, and merge. While that pull request
  is open, later runs stop.
- **Build next topic** (`build-next-topic`) builds one topic from the list. Start a chat, pick the workflow, and
  name the topic's package in your message. Never schedule it: a scheduled run cannot create a package. Then start
  the work it staged in that chat. A build takes several turns of up to 10 minutes each;
  when one ends with a **Progress:** note and nothing queued, send "continue". It ends by opening the app's pull
  request.
- **Revisit an app** (`revisit-app`) picks the app the builder made that has gone longest
  without a change (its README ends with `Built by Credible's app-builder.`), or the one named in a chat that picks it,
  and stages a revisit in its package: fresh data, the card's info mark, the theme, the first screen, and one more source. It ends with a
  pull request on the app, like a build. Meant to run monthly, as a workspace agent on a schedule.

The builder opens its pull request with `publish_package`. Credible holds that publish until the pull request can
merge, so **approving the pull request publishes the app**: request changes rather than approve with a note. Keep
the rule on `main` that a pull request needs an approval; without it the app would go live as soon as it is built.
Running Build next topic also asks for the app's data in managed tables; in a chat, the builder asks first.

Schedules live in Credible, not in `publisher.json`: a workflow given a schedule in a workspace is that workspace's
agent, with its own cron and budget, and Run now on its row. The intended rhythm is weekly for proposals (Mondays
14:00 UTC, `0 14 * * MON`) and monthly for revisits (the 1st, 15:00 UTC, `0 15 1 * *`); nothing runs until someone
adds one.

## Sources that need a key

A topic or a revisit may name a source that needs a free API key. The builder never signs up for one. An environment
admin adds the key once, under API keys in Credible, with the hosts it may be sent to; from then on the builder's
agent computer can use it and never sees it written down. Credible adds the key only to a request header, so a
source that wants its key in the address cannot be used. Until a key is added the builder builds without that
source and says so.
