import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from app_alert import LIMIT, live_message, main, opened_message, posts, topics, topics_message  # noqa: E402

SHARE = """# Sharing Coffee prices

## LinkedIn

Coffee costs 40% more than a year ago <in 12 cities> & rising.

<link to the app>

## X

Coffee: +40% in a year.

## Image

final-first-phone.jpg

## Facts

- 40%: coffee_yoy
"""

TOPICS = """# Topics for the next community apps

Updated 2026-12-14. To build one, pick the `app-builder` skill set in a chat. Reorder, edit, or
add a topic with `Added by:` your name.

## 1. How safe are robotaxis <city by city>

- Package: `robotaxi-safety`
- Talked about: a study, https://example.com/a-study
- Date: this week, as the study (https://example.com/a-study) runs in the news (AP, https://example.com/ap)
- Data: crash reports from NHTSA, https://example.com/data

## 2. A 10% cap on credit card interest

- Package: `credit-card-rate-cap` (lowercase, hyphens)
- Date: this week

## 7. The Christmas Eve supermoon

- Package: `supermoon-distances`
- Date: full moon December 24
"""


class AlertTest(unittest.TestCase):
    def setUp(self):
        self.pkg = Path(tempfile.mkdtemp()) / "coffee-prices"
        self.pkg.mkdir()
        (self.pkg / "community-card.json").write_text(json.dumps({"name": "Coffee prices", "blurb": "What  coffee costs."}))
        self.app = "https://github.com/credibledata/community-apps/pull/61"
        self.site = "https://github.com/credibledata/community/pull/33"

    def text(self, message):
        return "\n".join(b["text"]["text"] for b in message["blocks"])

    def test_only_the_linkedin_and_x_sections_are_posts(self):
        self.assertEqual([h for h, _ in posts(SHARE)], ["LinkedIn", "X"])

    def test_the_opened_message_carries_both_pull_requests_and_the_posts(self):
        (self.pkg / "share.md").write_text(SHARE)
        text = self.text(opened_message(self.pkg, self.app, self.site, "https://example.test/share.md"))
        self.assertIn("New community app for review: Coffee prices", text)
        self.assertIn("<https://github.com/credibledata/community-apps/pull/61|credibledata/community-apps#61>", text)
        self.assertIn("<https://github.com/credibledata/community/pull/33|credibledata/community#33>", text)
        # Slack markup in a post is escaped, so the post reads as written.
        self.assertIn("40% more than a year ago &lt;in 12 cities&gt; &amp; rising", text)
        self.assertIn("Coffee: +40% in a year.", text)
        self.assertNotIn("final-first-phone.jpg", text)

    def test_an_app_without_share_md_says_so(self):
        self.assertIn("No posts", self.text(opened_message(self.pkg, self.app, self.site)))

    def test_an_app_with_no_headline_says_why(self):
        (self.pkg / "share.md").write_text("# Sharing Coffee prices\n\nNo headline worth sharing: prices barely moved.\n")
        text = self.text(opened_message(self.pkg, self.app, self.site))
        self.assertIn("No headline worth sharing: prices barely moved.", text)
        self.assertNotIn("No posts", text)

    def test_a_long_post_stays_within_slacks_section_limit(self):
        (self.pkg / "share.md").write_text("## LinkedIn\n\n" + "word " * 2000)
        message = opened_message(self.pkg, self.app, self.site)
        self.assertTrue(all(len(b["text"]["text"]) <= LIMIT + 4 for b in message["blocks"]))

    def test_live_names_what_was_not_done(self):
        good = live_message(self.pkg, self.app, {"version": "0.1.0", "public": True, "problems": [],
                                                  "listing_merged": self.site})
        self.assertIn("*Coffee prices is live*", self.text(good))
        bad = live_message(self.pkg, self.app, {"version": None, "public": False,
                                                 "problems": ["no version from this merge after 30 minutes"]})
        self.assertIn("needs a look", self.text(bad))
        self.assertIn("Not done: no version from this merge", self.text(bad))

    def test_a_pasted_webhook_with_spaces_or_quotes_is_still_used(self):
        for value in ("  https://hooks.slack.com/services/T/B/x\n", "'https://hooks.slack.com/services/T/B/x'"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"SLACK_WEBHOOK_URL": value}), \
                    mock.patch("urllib.request.urlopen") as sent:
                sent.return_value.__enter__.return_value.status = 200
                self.assertEqual(main(["opened", str(self.pkg), "--app-pr", self.app]), 0)
                self.assertEqual(sent.call_args[0][0].full_url, "https://hooks.slack.com/services/T/B/x")

    def test_a_secret_that_is_not_a_webhook_fails_with_a_reason(self):
        with mock.patch.dict(os.environ, {"SLACK_WEBHOOK_URL": "xoxb-not-a-webhook"}), \
                mock.patch("urllib.request.urlopen") as sent:
            self.assertEqual(main(["opened", str(self.pkg), "--app-pr", self.app]), 1)
            sent.assert_not_called()

    def test_live_without_a_pull_request_links_none(self):
        text = self.text(live_message(self.pkg, "", {"version": "0.1.0", "public": True, "problems": []}))
        self.assertTrue(text.startswith("*Coffee prices is live*\n"))

    def test_live_says_a_listing_merged_by_hand_is_on_the_site(self):
        self.assertIn("Listed: already on the site.", self.text(live_message(self.pkg, self.app, {"version": "0.0.1", "public": True, "already_listed": True})))
        self.assertNotIn("Listed", self.text(live_message(self.pkg, self.app, {"version": "0.0.1", "public": True})))

    def test_the_opened_message_says_what_the_gate_finds(self):
        templates = Path(__file__).resolve().parent.parent / "packages" / "studio" / "templates" / "data-app"
        public = self.pkg / "public"
        public.mkdir()
        (public / "app.js").write_text("import { cards } from './card.js'\n")
        (public / "card.js").write_text("// an edited card\n")
        text = self.text(opened_message(self.pkg, self.app, self.site, templates=templates))
        self.assertIn("*Checks failed:* public/card.js is not the templates' card.js", text)
        (public / "card.js").unlink()
        self.assertIn("Checks: coffee-prices is on a card from before the shared files", self.text(opened_message(self.pkg, self.app, self.site, templates=templates)))
        self.assertNotIn("Checks", self.text(opened_message(self.pkg, self.app, self.site)))

    def refreshing(self, flow):
        (self.pkg / "publisher.json").write_text(json.dumps({"name": "coffee-prices", "workflows": {"refresh": flow}}))

    def test_an_app_that_refreshes_itself_asks_for_its_schedule(self):
        self.refreshing({"instructions": "workflows/refresh/instructions.md", "x-schedule": "0 15 * * 2",
                         "x-schedule-why": "Tuesdays 15:00 UTC: the week's <last> price is out."})
        opened = self.text(opened_message(self.pkg, self.app, self.site))
        self.assertIn("It refreshes itself: `0 15 * * 2` (Tuesdays 15:00 UTC: the week's &lt;last&gt; price is out)", opened)
        live = self.text(live_message(self.pkg, self.app, {"version": "0.0.1", "public": True}))
        self.assertIn("<https://community.app.credibledata.com/community-apps/coffee-prices/latest/workflows/refresh|schedule its refresh> for `0 15 * * 2`", live)
        # An app that did not publish has nothing to schedule yet.
        self.assertNotIn("schedule its refresh", self.text(live_message(self.pkg, self.app, {"problems": ["no version"]})))

    def test_an_app_with_no_refresh_or_no_schedule_says_nothing_of_one(self):
        for flow in (None, {"instructions": "workflows/refresh/instructions.md"}, "refresh"):
            with self.subTest(flow=flow):
                if flow is None:
                    (self.pkg / "publisher.json").write_text(json.dumps({"name": "coffee-prices"}))
                else:
                    self.refreshing(flow)
                self.assertNotIn("refreshes itself", self.text(opened_message(self.pkg, self.app, self.site)))
                self.assertNotIn("refresh", self.text(live_message(self.pkg, self.app, {"version": "0.0.1"})))

    def topics_file(self, text, name="topics.md"):
        path = self.pkg.parent / name
        path.write_text(text)
        return str(path)

    def test_topics_come_in_the_files_order_with_package_and_date_and_no_links(self):
        self.assertEqual(topics(TOPICS), [
            {"title": "How safe are robotaxis <city by city>", "package": "robotaxi-safety",
             "date": "this week, as the study runs in the news (AP)"},
            {"title": "A 10% cap on credit card interest", "package": "credit-card-rate-cap", "date": "this week"},
            {"title": "The Christmas Eve supermoon", "package": "supermoon-distances", "date": "full moon December 24"},
        ])

    def test_the_topics_message_links_the_pull_request_and_says_which_one_gets_built(self):
        message = topics_message(TOPICS, self.app)
        head, built, rest = (b["text"]["text"] for b in message["blocks"])
        self.assertIn("proposed 2026-12-14", head)
        self.assertIn(f"<{self.app}|credibledata/community-apps#61>", head)
        self.assertIn("then merge it", head)
        self.assertIn("the first topic is built", head)
        self.assertIn("1. *How safe are robotaxis &lt;city by city&gt;* (`robotaxi-safety`)", built)
        self.assertNotIn("credit-card-rate-cap", built)
        self.assertIn("2. *A 10% cap on credit card interest* (`credit-card-rate-cap`)", rest)
        # A person's order stands, whatever number the heading still carries.
        self.assertIn("3. *The Christmas Eve supermoon* (`supermoon-distances`)", rest)
        self.assertNotIn("example.com", self.text(message))

    def test_a_list_of_one_has_no_rest(self):
        one = TOPICS[:TOPICS.index("## 2.")]
        self.assertEqual(len(topics_message(one, self.app)["blocks"]), 2)

    def test_a_list_the_alert_cannot_read_still_points_at_the_pull_request(self):
        message = topics_message("# Topics\n\nUpdated 2026-12-14.\n", self.app)
        self.assertIn("found no topic", self.text(message))
        self.assertIn(self.app, self.text(message))

    def test_a_long_date_line_is_cut(self):
        long = TOPICS.replace("- Date: this week\n", "- Date: " + "word " * 80 + "\n")
        self.assertTrue(topics(long)[1]["date"].endswith(" ..."))
        self.assertLessEqual(len(topics(long)[1]["date"]), 164)

    def test_a_push_that_keeps_the_lists_date_posts_nothing(self):
        # A person reordered the list: the same date, another order.
        reordered = TOPICS.replace("## 7. The Christmas Eve supermoon", "## 1. The Christmas Eve supermoon")
        with mock.patch.dict(os.environ, {"SLACK_WEBHOOK_URL": "https://hooks.slack.com/services/T/B/x"}), \
                mock.patch("urllib.request.urlopen") as sent:
            code = main(["topics", self.topics_file(reordered), "--app-pr", self.app,
                         "--before", self.topics_file(TOPICS, "before.md")])
            self.assertEqual(code, 0)
            sent.assert_not_called()

    def test_a_push_with_a_new_date_or_nothing_before_it_posts(self):
        newer = TOPICS.replace("Updated 2026-12-14", "Updated 2026-12-21")
        for before in (self.topics_file(TOPICS, "before.md"), str(self.pkg.parent / "absent.md"), None):
            with self.subTest(before=before), \
                    mock.patch.dict(os.environ, {"SLACK_WEBHOOK_URL": "https://hooks.slack.com/services/T/B/x"}), \
                    mock.patch("urllib.request.urlopen") as sent:
                sent.return_value.__enter__.return_value.status = 200
                args = ["topics", self.topics_file(newer), "--app-pr", self.app] + (["--before", before] if before else [])
                self.assertEqual(main(args), 0)
                sent.assert_called_once()
                self.assertIn("proposed 2026-12-21", json.loads(sent.call_args[0][0].data)["blocks"][0]["text"]["text"])

    def test_without_a_webhook_nothing_is_posted_and_the_run_passes(self):
        with mock.patch.dict(os.environ, {"SLACK_WEBHOOK_URL": ""}), mock.patch("urllib.request.urlopen") as sent:
            self.assertEqual(main(["opened", str(self.pkg), "--app-pr", self.app]), 0)
            sent.assert_not_called()


if __name__ == "__main__":
    unittest.main()
