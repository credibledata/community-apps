import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from publish_public import run  # noqa: E402

FAKE = r'''#!/bin/sh
# Answers as cred does, from files in $FAKE_DIR, and logs each call.
echo "$*" >> "$FAKE_DIR/calls"
case "$1 $2" in
  "ls versions")   echo "Listing versions"; cat "$FAKE_DIR/versions.json" ;;
  "ls permission") echo "Listing permissions"; cat "$FAKE_DIR/grants.json" ;;
  "add permission")
    if [ -f "$FAKE_DIR/grant_fails" ]; then echo "Error: Forbidden: You're not allowed to perform this operation"; exit 1; fi
    if grep -q 'user:\*' "$FAKE_DIR/grants.json"; then echo "ERROR: Group permission already exists"; exit 1; fi
    echo "Permission granted successfully" ;;
esac
'''


class PublishPublicTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        fake = self.dir / "cred"
        fake.write_text(FAKE)
        fake.chmod(0o755)
        patch = mock.patch.dict(os.environ, {"CRED": str(fake), "FAKE_DIR": str(self.dir)})
        patch.start()
        self.addCleanup(patch.stop)
        self.grants([{"userGroupId": "group:community-publishers", "permission": "viewer"}])

    def versions(self, rows):
        (self.dir / "versions.json").write_text(json.dumps(rows))

    def grants(self, rows):
        (self.dir / "grants.json").write_text(json.dumps(rows))

    def calls(self):
        return (self.dir / "calls").read_text().splitlines()

    def test_the_merges_version_is_made_public(self):
        self.versions([{"id": "0.1.0", "gitCommitSha": "old", "buildStatus": "READY"},
                       {"id": "0.1.1", "gitCommitSha": "abc", "buildStatus": "READY", "promotedAt": "t"}])
        result = run("coffee", "abc", wait=0)
        self.assertEqual((result["version"], result["public"], result["problems"]), ("0.1.1", True, []))
        self.assertIn("add permission user:* viewer --environment community-apps --package coffee -y", self.calls())

    def test_an_app_already_public_is_left_alone(self):
        self.versions([{"id": "0.1.1", "gitCommitSha": "abc", "buildStatus": "READY"}])
        self.grants([{"userGroupId": "user:*", "permission": "viewer"}])
        result = run("coffee", "abc", wait=0)
        self.assertTrue(result["public"])
        self.assertFalse(any(c.startswith("add permission") for c in self.calls()))

    def test_no_version_from_the_merge_is_a_problem_and_grants_nothing(self):
        # An earlier version is READY, but not the one this merge should have made: a refused publish.
        self.versions([{"id": "0.1.0", "gitCommitSha": "old", "buildStatus": "READY"}])
        result = run("coffee", "abc", wait=0)
        self.assertIsNone(result["version"])
        self.assertIn("no version from this merge", result["problems"][0])
        self.assertFalse(any(c.startswith("add permission") for c in self.calls()))

    def test_a_version_that_never_becomes_ready_is_named(self):
        self.versions([{"id": "0.1.1", "gitCommitSha": "abc", "buildStatus": "BUILDING"}])
        result = run("coffee", "abc", wait=0)
        self.assertIn("version 0.1.1 from this merge is BUILDING", result["problems"][0])

    def test_a_run_by_hand_takes_the_newest_ready_version(self):
        self.versions([{"id": "0.9.0", "gitCommitSha": "a", "buildStatus": "READY"},
                       {"id": "0.10.0", "gitCommitSha": "b", "buildStatus": "READY"},
                       {"id": "0.11.0", "gitCommitSha": "c", "buildStatus": "BUILDING"}])
        self.assertEqual(run("coffee", "any", wait=0)["version"], "0.10.0")

    def test_a_refused_grant_is_reported_with_cred_s_reason(self):
        self.versions([{"id": "0.1.1", "gitCommitSha": "abc", "buildStatus": "READY"}])
        (self.dir / "grant_fails").write_text("")
        result = run("coffee", "abc", wait=0)
        self.assertFalse(result["public"])
        self.assertIn("Forbidden", result["problems"][0])


if __name__ == "__main__":
    unittest.main()
