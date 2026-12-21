"""The gate on an app's pull request: shared files as the templates have them, and a clean interaction check on the
very files in the pull request."""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "packages" / "studio" / "templates" / "data-app"
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "scripts"))
from app_lint import digest_of, lint  # noqa: E402


class AppLintTest(unittest.TestCase):
    def setUp(self):
        self.pkg = Path(tempfile.mkdtemp()) / "coffee-prices"
        self.public = self.pkg / "public"
        self.public.mkdir(parents=True)
        for f in ("card.js", "cards.css", "charts.js", "charts.css", "themes.css", "index.html", "app.js"):
            shutil.copy(TEMPLATES / f, self.public / f)
        self.page(lambda html: html.replace("/apps/#nyc-rats", "/apps/#coffee-prices"))

    def page(self, change):
        index = self.public / "index.html"
        index.write_text(change(index.read_text()))
        self.receipt()

    def receipt(self, **change):
        (self.pkg / "checks").mkdir(exist_ok=True)
        seen = {"check": "check_interactions", "public": digest_of(self.public), "headline": {"1280x800": "ok", "390x844": "ok"}, "findings": []}
        (self.pkg / "checks" / "interaction.json").write_text(json.dumps({**seen, **change}))
        self.first_read()

    def first_read(self, public=None, by="a helper that had not seen the build", stuck=()):
        lines = ["# Cold read", f"public: {public or digest_of(self.public)}", f"read by: {by}" if by else "", "", "## overview", "- What this is: coffee prices by country."]
        (self.pkg / "checks" / "cold-read.md").write_text("\n".join(lines + [f"- STUCK: {s}" for s in stuck]) + "\n")

    def problems(self):
        return lint(self.pkg, TEMPLATES)[0]

    def failing(self, needle):
        found = self.problems()
        self.assertTrue(any(needle in p for p in found), found)

    def test_an_app_on_the_shared_files_with_a_clean_receipt_passes(self):
        self.assertEqual(self.problems(), [])

    def test_an_edited_shared_file_fails(self):
        with open(self.public / "card.js", "a") as f:
            f.write("// a tweak\n")
        self.receipt()
        self.failing("public/card.js is not the templates' card.js")

    def test_a_missing_shared_file_and_an_unlinked_stylesheet_fail(self):
        (self.public / "cards.css").unlink()
        (self.public / "index.html").write_text((self.public / "index.html").read_text().replace("cards.css", "x.css"))
        self.receipt()
        self.failing("public/cards.css is missing")
        self.failing("does not link cards.css")

    def test_no_link_back_to_the_apps_page_fails(self):
        self.page(lambda html: html.replace('class="app-community" href="https://community.credibledata.com/apps/#coffee-prices"', 'class="app-community" href="#/"'))
        self.failing('has no "More apps" link to https://community.credibledata.com/apps/#coffee-prices')

    def test_a_link_naming_another_package_fails(self):
        self.page(lambda html: html.replace("/apps/#coffee-prices", "/apps/#nyc-rats"))
        self.failing('names nyc-rats')

    def test_a_link_that_would_leave_the_page_fails(self):
        self.page(lambda html: html.replace('/apps/#coffee-prices" target="_blank"', '/apps/#coffee-prices"'))
        self.failing('must open a new tab')

    def test_a_card_of_the_apps_own_fails(self):
        with open(self.public / "app.js", "a") as f:
            f.write("function tile(spec) {}\n")
        self.receipt()
        self.failing("still defines function tile() of its own")

    def test_no_receipt_fails(self):
        (self.pkg / "checks" / "interaction.json").unlink()
        self.failing("checks/interaction.json is missing")

    def test_a_receipt_from_before_the_last_edit_fails(self):
        with open(self.public / "app.js", "a") as f:
            f.write("// one more line\n")
        self.failing("was made before the last edit under public/")

    def test_a_finding_fails_unless_it_is_accepted_word_for_word(self):
        finding = "explore | Seeds | a chart with no explanation under it (the card's read)"
        self.receipt(findings=[finding])
        self.failing("the interaction check found: explore | Seeds")
        (self.pkg / "checks" / "accepted.md").write_text(f"- {finding}\n  The chart is a picture of the logo, with nothing to read.\n")
        self.assertEqual(self.problems(), [])

    def test_no_first_read_fails(self):
        (self.pkg / "checks" / "cold-read.md").unlink()
        self.failing("checks/cold-read.md is missing")

    def test_a_first_read_of_other_files_fails(self):
        self.first_read(public="0" * 64)
        self.failing("checks/cold-read.md was written before the last edit under public/")

    def test_a_first_read_by_nobody_fails(self):
        self.first_read(by="")
        self.failing("does not say who read it")

    def test_a_first_read_that_was_stuck_fails_until_it_is_not(self):
        self.first_read(stuck=['"Out of every 100: 31", I cannot say what the 31 counts'])
        self.failing("the cold read was stuck on: \"Out of every 100: 31\"")
        self.first_read()
        self.assertEqual(self.problems(), [])

    def test_a_failed_or_missing_headline_check_fails(self):
        self.receipt(headline={"1280x800": "ok", "390x844": "fail"})
        self.failing("did not pass at 390x844")
        self.receipt(headline={})
        self.failing("did not pass at 1280x800")

    def test_an_app_from_before_the_shared_card_is_left_alone(self):
        (self.public / "card.js").unlink()
        problems, notes = lint(self.pkg, TEMPLATES)
        self.assertEqual(problems, [])
        self.assertIn("before the shared files", notes[0])

    def test_the_digest_follows_a_change_and_a_new_file(self):
        before = digest_of(self.public)
        (self.public / "vendor").mkdir()
        (self.public / "vendor" / "x.js").write_text("1")
        self.assertNotEqual(before, digest_of(self.public))


if __name__ == "__main__":
    unittest.main()
