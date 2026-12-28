# Add your app to the Credible community

Anyone can add a data app here. An app is one folder: a Malloy model, the public data it reads, and an HTML page
that asks the model its questions. When your pull request merges, Credible publishes the app, opens it to anyone
signed in to Credible, and gives it a card on [community.credibledata.com](https://community.credibledata.com)
with a link back to your code.

There are four steps: make the package, run it on your machine, add a card, open a pull request. Every pull
request is reviewed and then approved at Credible, as [PROCESS.md](PROCESS.md) says, and a person there helps with
whatever is in the way.

## Before you start

- Node 24 or newer, to run Publisher on your machine.
- Data the app may republish: government data, or data under a licence that allows reuse, with the licence's
  name. [PROCESS.md](PROCESS.md#sources) has the rule.
- A package of at most 20 MiB and 500 files. If your data is larger, read [Data over 20 MiB](#data-over-20-mib)
  first.

## 1. Make the package

Fork this repository and add a folder under `packages/`. The folder's name is the app's name everywhere: lowercase
letters, digits and hyphens.

| In the folder | What it is |
|---|---|
| `publisher.json` | The app's `name`, which is the folder's name, a `version` such as `0.0.1`, and a one-line `description`. Credible sets the published version itself. |
| `<topic>.malloy` | The model: sources over your data files, with the dimensions, measures and views the app uses. |
| `index.malloy` | The root model. It imports your model and exports the sources the app may query. |
| `data/` | Your data, as CSV or Parquet. The model reads a file as `duckdb.table('data/<file>')`. |
| `public/` | The app. `public/index.html` is the page a visitor opens. |
| `README.md` | What the app shows, and a Sources section: each dataset, who publishes it, its licence and a link. |
| `pipeline/` | Optional. The scripts that fetched and shaped the data, so anyone can rebuild it. |

The quickest start is to copy a small app and change it.
[`packages/ev-registrations-2026`](packages/ev-registrations-2026) is about 1 MB: a model over Parquet and CSV
files, and a page that draws every number from a query. `query()` in its `public/app.js` shows how a page asks the
model a question.

Leave out keys, passwords, personal data, and any data the rule in [PROCESS.md](PROCESS.md#sources) does not
let an app republish.

## 2. Run it on your machine

Add your package to `packages/publisher.config.json`, beside the others:

```json
{ "name": "<your-app>", "location": "./<your-app>" }
```

Then, from the repository's root:

```bash
npx @malloy-publisher/server@0.26.0 --root packages --port 4100 --mcp-port 4140 --init --watch-env community-apps
```

Open `http://localhost:4100/environments/community-apps/packages/<your-app>/index.html`.

When it is ready, Publisher prints one line that counts the packages it loaded and the load errors.
`wow-forever-market` reads a database only Credible has, so it is one load error on any other machine. Any other
load error names the file and line of the model to fix.

Publisher keeps what it loaded in `packages/publisher_data` and `packages/publisher.db`, which git ignores. The two
last options are there because of that. `--init` reads the package list again on every start; without it, a
package added after Publisher's first run is not served. `--watch-env` serves your folder in place, so a change to
a file in `public/` shows when you reload the page. After a change to the model, stop Publisher and start it again.

## 3. Add a card

A `community-card.json` in your folder puts the app on the community site:

```json
{ "name": "at most 40 characters", "blurb": "at most 60 words", "tag": "Explore", "source": "at most 40 characters" }
```

`tag` is `Explore`, `Analyse` or `Simulate`. The card does not show it. The card shows
the first sentence of `blurb`, so make that sentence say what the app is. `source` names the data, and shows at the
foot of the card, beside a Code button that opens your folder here. A `card.svg` beside it, a 240 x 110 drawing with
no words, becomes the card's picture; without one the card gets a row of bars. The README's
[Listing an app](README.md#listing-an-app-on-communitycredibledatacom) section has the details.

## 4. Open a pull request

Push to your fork and open a pull request against `main`. The form asks what the app shows, where its data comes
from, and whether the data is over 20 MiB.

What happens next:

1. **One check fails, and that is expected.** Your pull request shows a failed check named
   `Credible / fork checks not run`. Credible checks only branches inside this repository, because its check runs
   against its own live systems.
2. **A person at Credible reviews it.** They read the model, the page and the scripts, run the app, and may ask for
   changes on your pull request.
3. **The reviewer brings your branch into this repository** and opens a second pull request from it, with your
   commits. Credible's checks run there. Your first pull request is closed with a link to the second.
4. **An agent reviews the second pull request**, as [REVIEW.md](REVIEW.md) says: the numbers against their
   sources, the licences, what the app says about named people and companies, the page's script, and its refresh.
5. **The app approver approves it, and the merge publishes the app.** Credible then opens it to anyone signed in
   and lists its card on the site.

To change your app later, open another pull request the same way.

## Data over 20 MiB

A package over 20 MiB or 500 files cannot publish. Larger data lives in Credible's community database, which only
Credible can load, so the reviewer does that part with you:

- Leave the large files out of the pull request. Keep a small sample in `data/`, so the model compiles and the app
  runs for the reviewer.
- Tick the box in the pull request's form and say where the full files are, as a public link, or which script in
  `pipeline/` builds them, with the rough size of each table.
- The reviewer loads them as tables and gives you their names. The model then reads each one as
  `community.table('<name>')` in place of the file.

## For reviewers

A fork's pull request cannot merge as it is: `main` requires `Credible / package checks`, and Credible does not run
that check for a fork.

1. Review the fork's pull request where it stands. Read the page's JavaScript and every script before running
   anything: the page will run for signed-in visitors on Credible's domain.
2. Bring the branch in: `gh pr checkout <number>`, then `git push origin HEAD:contrib/<app>`, and open a pull
   request from that branch. Link the first pull request and close it.
3. For data over 20 MiB, load the tables into the `community` database, point the model at them, and push that to
   the branch.
4. Have an agent that did not build the app review the pull request, as [REVIEW.md](REVIEW.md) says.
5. The app approver ([PROCESS.md](PROCESS.md)) approves the reviewed commit. Approving and merging publishes
   the app. The [community-card workflow](.github/workflows/community-card.yml) then makes it public and lists it.
