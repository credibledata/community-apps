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
LISTING_OVERHEAD = 5  # _LISTING_ENTRY_OVERHEAD: the separator the listing spends on each skill
# The agent computer refuses a skill set, and every workflow that lists it, when a SKILL.md holds text the CLI's
# preprocessor could run as a command (_INLINE_SHELL and "```!" in package_agent.py).
INLINE_SHELL = re.compile(r"(?<![A-Za-z0-9_])![`$]")
# get_skill answers in at most 35,000 characters of JSON, so a skill file whose JSON-escaped text is about 33,600 or more
# may not come back whole (malloy-define-workflow, "The budgets").
SKILL_FILE_JSON_MAX = 33600


def frontmatter(skill_md: Path, key: str) -> str | None:
    """A top-level frontmatter value: plain, quoted, or a YAML block scalar (>, |, with - or +)."""
    m = re.match(r"\A---\n(.*?)\n---\n", skill_md.read_text(), re.S)
    if not m:
        return None
    lines = m.group(1).split("\n")
    for i, line in enumerate(lines):
        hit = re.match(rf"^{key}:\s*(.*?)\s*$", line)
        if not hit:
            continue
        value = hit.group(1)
        if value[:1] in (">", "|") and set(value[1:]) <= {"-", "+"}:
            block = []
            for nxt in lines[i + 1:]:
                if nxt.strip() and not nxt[:1].isspace():
                    break
                block.append(nxt.strip())
            return (" " if value[0] == ">" else "\n").join(b for b in block if b)
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        return value
    return None


def known(decl: dict) -> set:
    # Publisher ignores keys that start with x-, for notes and tool metadata.
    return {k for k in decl if not k.startswith("x-")}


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
                self.assertLessEqual(known(decl), SET_KEYS, f"{name}: a key Publisher does not know refuses the set")
                if "description" in decl:
                    self.assertTrue(str(decl["description"]).strip(), f"{name}: an empty description refuses the set")
                root = STUDIO / decl["path"]
                self.assertTrue(root.is_dir(), f"{name}: {decl['path']} is not a folder")
                skills = sorted(p.parent for p in root.glob("*/SKILL.md"))
                self.assertTrue(skills, f"{name}: no skills under {decl['path']}")
                inline = 0
                listing = 0
                for skill in skills:
                    self.assertEqual(frontmatter(skill / "SKILL.md", "name"), skill.name,
                                     f"{name}: {skill.name}/SKILL.md frontmatter name must be its folder's")
                    description = frontmatter(skill / "SKILL.md", "description") or ""
                    self.assertTrue(description, f"{name}: {skill.name} has no description, so it is not chosen by one")
                    listing += len(skill.name) + len(description) + LISTING_OVERHEAD
                    text = (skill / "SKILL.md").read_text()
                    self.assertFalse(INLINE_SHELL.search(text) or "```!" in text,
                                     f"{name}: {skill.name}/SKILL.md has text the agent computer reads as a shell command")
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
                self.assertLessEqual(known(decl), WORKFLOW_KEYS, f"{name}: a key Publisher does not know refuses it")
                if "description" in decl:
                    self.assertTrue(str(decl["description"]).strip(), f"{name}: an empty description refuses the workflow")
                path = STUDIO / decl["instructions"]
                self.assertEqual(path.suffix, ".md")
                self.assertTrue(path.is_file(), f"{name}: {decl['instructions']} is missing")
                size = path.stat().st_size
                self.assertLessEqual(size, TEXT_MAX, f"{name}: instructions are {size} bytes, over {TEXT_MAX}")
                listed = decl.get("skillSets", [])
                self.assertLessEqual(set(listed), sets, f"{name}: lists a set the package does not declare")
                self.assertEqual(len(listed), len(set(listed)), f"{name}: lists a set twice")

    def test_every_skill_file_comes_back_whole(self):
        for name, decl in self.manifest.get("skillSets", {}).items():
            for f in sorted((STUDIO / decl["path"]).rglob("*.md")):
                with self.subTest(set=name, file=str(f.relative_to(STUDIO))):
                    size = len(json.dumps(f.read_text()))
                    self.assertLess(size, SKILL_FILE_JSON_MAX, f"{f.name} is {size} characters as JSON; get_skill may cut it")

    def test_readme_names_every_workflow(self):
        # The README is where a person learns how each job starts, so a workflow it leaves out is one nobody runs.
        named = set(re.findall(r"\(workflow `([a-z0-9-]+)`\)", (STUDIO / "README.md").read_text()))
        self.assertEqual(named, set(self.manifest.get("workflows", {})),
                         "studio's README names each declared workflow as (workflow `name`), and no other")

    def test_texts_name_no_old_paths(self):
        # A staged turn or a skill that names a path from the agents layout reads a file that is gone.
        texts = [*STUDIO.rglob("*.md"), *(STUDIO / "templates").rglob("*.js"), STUDIO / "publisher.json"]
        for f in texts:
            if "vendor" in f.parts:
                continue
            text = f.read_text()
            for old in ("agents/app-builder", "agents/data-app-skills", "package_agent", "agent_package", "as the note",
                        "pick the workflow"):
                self.assertNotIn(old, text, f"{f.relative_to(STUDIO)} still names {old}")


if __name__ == "__main__":
    unittest.main()
