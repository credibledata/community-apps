# studio

The skills and workflows that build the apps in this repository. It holds no app of its own.

## app-builder

Turns a topic, and any articles on it, into a public data app in a new package under `packages/`. Start it in the
community-apps environment in Credible: in a chat, pick the `app-builder` skill set and ask for an app, for example "Build an
app on this year's measles cases in the US." It finds public data, loads it into managed
tables in the environment's `community` database, models it in Malloy, builds the app in its own agent computer
and opens a pull request on this repository. The tables are not in the pull request; the app's README names them
and the scripts that rebuild them.

When that pull request opens, the [app-pr workflow](../../.github/workflows/app-pr.yml) opens a pull request on the
community site listing the app, and posts both, with the posts from the app's `share.md`, to Slack. Merging the
app's pull request publishes the app; the [community-card workflow](../../.github/workflows/community-card.yml) then
makes it public to anyone signed in to Credible and merges the listing, which deploys the site.

- `skill_sets/app-builder/`: the `app-builder` skill set. Its `app-builder` skill holds what the builder does and
  the rules it keeps, and its editor's read; the other skills say how it finds and fetches data, builds an app,
  draws its card art, and drafts the posts that share an app (`social-posts`), which a build writes as the app's
  `share.md`.
- `workflows/`: the jobs below, one brief each.
- `scripts/card_art.py`: the check a card's art must pass, run by the builder and by the listing workflow.
- `templates/refresh/`: the job, its file check and the two briefs an app that refreshes itself copies into its own
  package (`app-refresh`).
- `templates/data-app/`: the page, frame, shared card (`card.js`, `cards.css`), chart module and styles each app starts from, and the interaction check. A pull request on an app is gated by [`scripts/app_lint.py`](../../scripts/app_lint.py), which the [app-check workflow](../../.github/workflows/app-check.yml) runs. The agent computer mounts
  this package read-only beside the app, and the skills copy from here.

The skills and the templates live here: change them in this package. Running the builder needs the right to edit
this package, since its agent computer mounts it.

## What it does, and how each job starts

- **Build an app on a topic.** In a chat, pick the `app-builder` skill set and ask for the app.
- **Build next topic** builds one topic from `topics.md`. In a chat, pick the `app-builder` skill set and ask it to
  build the topic, naming its package ("Build the next topic: measles-2026"). Then start the work it staged in that
  chat. A build takes several turns of up to 10 minutes each; when one ends with a **Progress:** note and nothing
  queued, send "continue". It ends by opening the app's pull request.
- **Build next topic, on a schedule** (workflow `build-next-topic`) builds the first two topics of the merged
  `topics.md` with nobody asking, one app a run. A run on Monday to Wednesday (UTC) takes the first topic, or the
  second when the first is built or has an open pull request; a run later in the week takes the second, or else
  the first. So two runs a week, one in each half, build both, and a build that stops does not hold up the other
  topic. A run has at most 20 steps; a build it does not finish is carried on by the next run that picks the
  topic. It builds nothing from a list whose `Updated` date is more than 14 days old, and nothing below the second
  topic. Merging the topics pull request is the go-ahead; each build still ends in a pull request for review.
- **Propose topics** (workflow `propose-topics`) refreshes `topics.md` here: three to six topics people are
  talking about this week, one per news section, each with a claim to check or something a reader can look up, and the public data that
  settles it, ranked, each with the package name it would get. It first maps what the catalogue already holds, by
  subject and by data, and ranks a subject with no app above one with two or more. It runs on a schedule. Each run opens a pull
  request on this package; reorder or edit the list there, add your own with `Added by:`, and merge. While that
  pull request is open, a later run puts its list in the same pull request. The
  [topics-pr workflow](../../.github/workflows/topics-pr.yml) posts the proposed list to Slack when the pull
  request opens, and again when a push gives it a list with a new date.
- **Revisit an app** (workflow `revisit-app`) picks the app the builder made that has gone longest without a change
  (its README ends with `Built by Credible's app-builder.`) and stages a revisit in its package: fresh data, the
  card's info mark, the theme, the first screen, and one more source. It ends with a pull request on the app, like a
  build. It runs monthly. To revisit one app now, ask for it by name in a chat that picks the `app-builder` skill
  set.
- **Draft posts** (workflow `draft-posts`) drafts the LinkedIn and X posts that share a published app, and replies
  with them in the chat. In a chat in the community-apps environment, ask for them by app: "Draft posts for
  us-power-grid", naming a date if they go out on another day. Naming it picks the `app-builder` skill set. Each
  number in a draft comes from a query the chat ran on the app's model, the links go straight to the app, tagged
  with the post date, and the reply ends with the rows to add to the posts ledger in Credible's
  `community_engagement` package once the posts are out. It writes nothing and posts nothing.

A chat picks a skill set, never a workflow: a workflow runs only from a workspace agent, by its schedule or by Run
now on its row.

The builder opens its pull request with `publish_package`. Credible holds that publish until the pull request can
merge, so **approving the pull request publishes the app**: request changes rather than approve with a note. Keep
the rule on `main` that a pull request needs an approval; without it the app would go live as soon as it is built.
Build next topic also asks for the app's data in managed tables; for any other app, the builder asks first.

Schedules live in Credible, not in `publisher.json`: a workflow given a schedule in a workspace is that workspace's
agent, with its own cron and budget, and Run now on its row. The intended rhythm is weekly for proposals (Mondays
14:00 UTC, `0 14 * * MON`), twice a week for builds (Tuesdays and Thursdays 14:00 UTC, `0 14 * * TUE,THU`, with the
run's steps left at the most a run may have) and monthly for revisits (the 1st, 15:00 UTC, `0 15 1 * *`); nothing
runs until someone adds one. Create each workspace agent as someone who models the community-apps environment: a run whose creator does not
model it runs on the host, with no agent computer, and propose-topics, build-next-topic and revisit-app then stop.

## Sources that need a key

A topic or a revisit may name a source that needs a free API key. The builder never signs up for one. An environment
admin adds the key once, under API keys in Credible, with the hosts it may be sent to; from then on the builder's
agent computer can use it and never sees it written down. Credible adds the key only to a request header, so a
source that wants its key in the address cannot be used. Until a key is added the builder builds without that
source and says so.
