# How a community app is made, reviewed and published

For anyone who proposes, builds, reviews, approves or posts a community app, person or agent. The studio's own
mechanics are in [`packages/studio`](packages/studio/README.md); what a review checks is in [REVIEW.md](REVIEW.md).

## The steps

| Step | What happens | Who |
|---|---|---|
| Plan | The topics list, `packages/studio/topics.md`. Each entry is one app's brief: the claim or lookup, its date, the data and its terms, and the risk. | The `propose-topics` run, or a person who adds a topic |
| Go-ahead | A person edits the list and merges it. The merge is the go-ahead to build its first topic. | A person |
| Build | One branch and one pull request for each app. The builder checks its own work before the pull request opens. | The app builder, or a person who builds by hand |
| Review | An agent that did not build the app reviews the pull request against [REVIEW.md](REVIEW.md) and leaves one comment with its verdict. | A reviewing agent |
| Approval | The app approver approves the reviewed commit. The approval publishes the app, opens it to anyone signed in to Credible and lists it on the site. The approver has the final say. | The app approver |
| Post | The posting owner posts the app and has each post logged. | The posting owner |
| Result | Credible's records count the app's readers. The posting owner reads each app's results every week, at 48 hours and 7 days after its post. | The posting owner |
| Lesson | The posting owner puts what the results show in the pull request that updates the engagement notes, `packages/studio/engagement.md`. The next topics run reads the notes before ranking. | The posting owner |

An app that is really several pieces of work, such as a new data pipeline or a change to the app builder, gets a
written brief and a plan first, each reviewed, before any of it is built.

## Who does what

| Role | Person |
|---|---|
| App approver | James Swirhun |
| Posting owner | Girish Jeswani |

- **The app approver** is the one person who approves a pull request that adds or changes an app. Nobody else
  approves one. Where [the review](#the-review) applies, the approver approves only a commit that carries a review
  comment with the verdict `ready for approval`, and asks for changes instead of approving with a note.
- **The posting owner** sees that each published app is posted, from the drafts in its `share.md`, and that each
  post is logged so its result can be read. Every week the posting owner reads each app's results, at 48 hours and
  7 days after its post, and puts the lesson in the pull request that updates the engagement notes.
- **Any Credible engineer** can unlist an app at once. See [Unlisting an app](#unlisting-an-app).

## The review

Every pull request that adds an app, or changes what a listed app shows, is reviewed by an agent that took no part
in building it, before the approver looks at it. The builder's own editor's read does not count as this review.

1. A person starts the review in a new agent session that has not seen the build, and gives it the pull request and
   [REVIEW.md](REVIEW.md).
2. The reviewer changes nothing. It leaves one comment on the pull request: the commit it reviewed, a verdict, and
   its findings. The comment says that an agent wrote it.
3. Findings are fixed on the same pull request. A commit made after the review needs another review.
4. The approver approves the commit whose review says `ready for approval`.

## Sources

An app republishes a source when it copies the source's data: into a table, into a file in the package, or into a
download. The rule below is checked on every pull request that adds an app or changes one.

- **An app republishes only government data, or data under a licence that allows reuse.** It follows the licence's
  conditions, such as a credit in set words or share-alike.
- **Anything else, or anything unclear, is not republished.** The app may quote a figure from it, shown as the
  source's own with a link, or use the data with the publisher's written permission. The app approver sees that
  permission before approving. `sources.md` says where it is recorded.

The full rule, and what to record for each source, is in
[`sources.md`](packages/studio/skill_sets/app-builder/dataset-scout/reference/sources.md).

## Pace

The scheduled build makes one new app a week, until three apps have been posted and measured. An app is measured
when its posts are logged and its 7-day result has been read. The pace is then set again from those results.

The limit is on that build only. It takes the first topic of the merged list and no other. An app a
person asks for in a chat does not count towards the week's one. It still goes through the same review and the
same approval.

## Unlisting an app

Unlisting takes an app off the site and closes it to the public. It deletes nothing: the package, its tables and
its history stay, and the app can be listed again. Any Credible engineer unlists an app as soon as they doubt a
number, a source's terms, a statement about a named person or company, or what the page does. Unlist first, then
sort out the doubt.

1. **Take the card off the site.** Remove the app's listing and its picture from the community site, and deploy
   the site.
2. **Close the app to the public.** Signed in to the `community` organization:

   ```bash
   cred rm permission 'user:*' --environment community-apps --package <name>
   cred ls permission --environment community-apps --package <name>
   ```

   The second command lists the grants that are left. The app is closed when `user:*` is not among them.
3. **Stop its refresh, if it has one.** Turn off the schedule of the app's `refresh` workspace agent in Credible.
4. **Record it.** Comment on the app's merged pull request: what was unlisted, why and when. Tell the app approver.

A later pull request on an unlisted app republishes its package when approved, but does not list it or open it to
the public again. The app approver decides when an app is listed again, after the fix has gone through a reviewed
pull request: run the [community-card workflow](.github/workflows/community-card.yml) by hand with the app's name,
which opens the app to the public and lists it.
