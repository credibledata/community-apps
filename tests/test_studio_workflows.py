"""The studio's skill sets and workflows stay inside what Publisher serves.

Publisher refuses a workflow whose instructions file is missing, not Markdown or over 16 KiB, or that lists a set
it does not serve, and skips a skill whose SKILL.md frontmatter `name` is not its folder's name or that would take
the set's inline Markdown (SKILL.md and every .md outside assets/, at any depth) past 256 KiB. Each refusal shows
only as a package load warning, so an edit that crosses one silently stops every build, proposal and revisit.
See docs/packages.md, "Skill sets and workflows", in malloydata/publisher.
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

STUDIO = Path(__file__).resolve().parent.parent / "packages" / "studio"
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TEXT_MAX = 16 * 1024
INLINE_MAX = 256 * 1024
WORKFLOW_KEYS = {"description", "instructions", "skillSets"}
SET_KEYS = {"path", "description", "overrides"}
# The agent computer installs at most 16 skills and 4,000 characters of names and descriptions per turn, in listed
# order, and drops the rest with one warning (SKILL_LISTING_BUDGET in ms2data/service agent/sandbox/package_agent.py).
LISTING_SKILLS = 16
LISTING_CHARS = 4000


def frontmatter(skill_md: Path, key: str) -> str | None:
    m = re.match(r"\A---\n(.*?)\n---\n", skill_md.read_text(), re.S)
    if not m:
        return None
    values = re.findall(rf"^{key}:\s*(.+?)\s*$", m.group(1), re.M)
    return values[0] if values else None


class StudioWorkflows(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((STUDIO / "publisher.json").read_text())

    def test_no_package_agents(self):
        self.assertNotIn("agents", self.manifest, "Publisher 0.18.9 no longer reads agents; declare workflows")

    def test_every_skill_set_is_served(self):
        sets = self.manifest.get("skillSets", {})
        self.assertTrue(sets)
        for name, decl in sets.items():
            with self.subTest(set=name):
                self.assertRegex(name, NAME)
                self.assertLessEqual(set(decl), SET_KEYS, f"{name}: a key Publisher does not know refuses the set")
                root = STUDIO / decl["path"]
                self.assertTrue(root.is_dir(), f"{name}: {decl['path']} is not a folder")
                skills = sorted(p.parent for p in root.glob("*/SKILL.md"))
                self.assertTrue(skills, f"{name}: no skills under {decl['path']}")
                inline = 0
                listing = 0
                for skill in skills:
                    self.assertEqual(frontmatter(skill / "SKILL.md", "name"), skill.name,
                                     f"{name}: {skill.name}/SKILL.md frontmatter name must be its folder's")
                    listing += len(skill.name) + len(frontmatter(skill / "SKILL.md", "description") or "")
                    inline += sum(f.stat().st_size for f in skill.rglob("*.md")
                                  if "assets" not in f.relative_to(skill).parts)
                self.assertLessEqual(inline, INLINE_MAX, f"{name}: inline Markdown is {inline} bytes, over {INLINE_MAX}")
                self.assertLessEqual(len(skills), LISTING_SKILLS, f"{name}: {len(skills)} skills; the agent computer installs {LISTING_SKILLS}")
                self.assertLessEqual(listing, LISTING_CHARS, f"{name}: names and descriptions are {listing} characters, over {LISTING_CHARS}")
                self.assertFalse(list(root.rglob("publisher.json")), f"{name}: a nested publisher.json refuses the set")

    def test_every_workflow_is_served(self):
        workflows = self.manifest.get("workflows", {})
        self.assertTrue(workflows)
        sets = set(self.manifest.get("skillSets", {}))
        for name, decl in workflows.items():
            with self.subTest(workflow=name):
                self.assertRegex(name, NAME)
                self.assertLessEqual(set(decl), WORKFLOW_KEYS, f"{name}: a key Publisher does not know refuses it")
                path = STUDIO / decl["instructions"]
                self.assertEqual(path.suffix, ".md")
                self.assertTrue(path.is_file(), f"{name}: {decl['instructions']} is missing")
                size = path.stat().st_size
                self.assertLessEqual(size, TEXT_MAX, f"{name}: instructions are {size} bytes, over {TEXT_MAX}")
                listed = decl.get("skillSets", [])
                self.assertLessEqual(set(listed), sets, f"{name}: lists a set the package does not declare")
                self.assertEqual(len(listed), len(set(listed)), f"{name}: lists a set twice")

    def test_texts_name_no_old_paths(self):
        # A staged turn or a skill that names a path from the agents layout reads a file that is gone.
        texts = [*STUDIO.rglob("*.md"), *(STUDIO / "templates").rglob("*.js")]
        for f in texts:
            if "vendor" in f.parts:
                continue
            text = f.read_text()
            for old in ("agents/app-builder", "agents/data-app-skills", "package_agent", "agent_package"):
                self.assertNotIn(old, text, f"{f.relative_to(STUDIO)} still names {old}")


if __name__ == "__main__":
    unittest.main()
