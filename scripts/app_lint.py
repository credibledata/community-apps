"""The gate on a community app's pull request: the app runs on the studio's shared files as they are, and its
interaction check was run on the files in the pull request and found nothing.

    python3 scripts/app_lint.py packages/<name> [--templates packages/studio/templates/data-app]

It reads only files, so it runs anywhere. What it checks, for an app built on the shared card (`public/card.js`):

- The shared files are the templates', byte for byte: `card.js`, `cards.css`, `charts.js`, `charts.css`,
  `themes.css`. An app never edits them; a stale one is copied again.
- `index.html` links `cards.css`, and `app.js` takes its cards from `card.js` and defines no card of its own.
- `index.html` has the header's "More apps" link, to this package's card on the community's Apps page, in a new tab.
- `checks/interaction.json`, the receipt `check_interactions.mjs --receipt` writes, is for these very files (its
  digest of `public/` is theirs), its headline check passed at both sizes, and it holds no finding, or only
  findings that `checks/accepted.md` repeats word for word beside a reason.
- `checks/cold-read.md`, the record of the cold read, someone reading the finished app as a stranger, is for these very files
  (its `public:` line is their digest), says who read it (`read by:`), and leaves nothing the reader was stuck on
  (no `- STUCK:` line).

An app from before the shared card has no `public/card.js`: it is left alone, with a note. A revisit brings the card.
Exit status 1 when anything fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

SHARED = ("card.js", "cards.css", "charts.js", "charts.css", "themes.css")
RECEIPT = Path("checks") / "interaction.json"
ACCEPTED = Path("checks") / "accepted.md"
FIRST_READ = Path("checks") / "cold-read.md"
SIZES = ("1280x800", "390x844")
APPS_PAGE = "https://community.credibledata.com/apps/#"


def digest_of(directory: Path) -> str:
    """One digest of every file under a directory: each path with its own SHA-256, in path order. The same as
    check_interactions.mjs's digestOf."""
    files = sorted(p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file())
    whole = hashlib.sha256()
    for f in files:
        whole.update(f"{f}\0{hashlib.sha256((directory / f).read_bytes()).hexdigest()}\n".encode())
    return whole.hexdigest()


def lint(package: Path, templates: Path) -> tuple[list[str], list[str]]:
    """(problems, notes) for one app package."""
    public = package / "public"
    if not (public / "app.js").is_file():
        return [], [f"{package.name} has no public/app.js: not an app built on the frame"]
    if not (public / "card.js").is_file():
        return [], [f"{package.name} is on a card from before the shared files: not checked here; a revisit brings them"]
    problems: list[str] = []
    for name in SHARED:
        ours, theirs = public / name, templates / name
        if not ours.is_file():
            problems.append(f"public/{name} is missing: copy it from the templates")
        elif not theirs.is_file():
            problems.append(f"the templates have no {name} to compare public/{name} with")
        elif ours.read_bytes() != theirs.read_bytes():
            problems.append(f"public/{name} is not the templates' {name}: copy it again, and never edit it in an app")
    index = (public / "index.html").read_text(errors="replace") if (public / "index.html").is_file() else ""
    if "cards.css" not in index:
        problems.append("public/index.html does not link cards.css, so the card's explanation and its back are unstyled")
    link = re.search(r'<a\b[^>]*href="' + re.escape(APPS_PAGE) + r'([^"]*)"[^>]*>', index)
    if not link:
        problems.append(f'public/index.html has no "More apps" link to {APPS_PAGE}{package.name}: copy the header\'s app-name block from the templates\' index.html, and its two rules from styles.css')
    elif link.group(1) != package.name:
        problems.append(f'the "More apps" link in public/index.html names {link.group(1) or "no package"}: its address ends in this package\'s name, {APPS_PAGE}{package.name}')
    elif 'target="_blank"' not in link.group(0):
        problems.append('the "More apps" link in public/index.html must open a new tab (target="_blank"): an app in Credible cannot move the page it sits in')
    app = (public / "app.js").read_text(errors="replace")
    if "from './card.js'" not in app and 'from "./card.js"' not in app:
        problems.append("public/app.js does not import its cards from ./card.js")
    for own in ("function tile(", "function howMade("):
        if own in app:
            problems.append(f"public/app.js still defines {own.rstrip('(')}() of its own: the card is card.js")
    problems += first_read(package, digest_of(public))
    receipt = package / RECEIPT
    if not receipt.is_file():
        problems.append(f"{RECEIPT} is missing: run check_interactions.mjs <package>/index.html --receipt {RECEIPT} from the package's root, and commit it")
        return problems, []
    try:
        seen = json.loads(receipt.read_text())
    except ValueError as e:
        return problems + [f"{RECEIPT} is not JSON: {e}"], []
    if seen.get("public") != digest_of(public):
        problems.append(f"{RECEIPT} was made before the last edit under public/: run the interaction check again")
    headline = seen.get("headline") or {}
    for size in SIZES:
        if headline.get(size) != "ok":
            problems.append(f"the headline check did not pass at {size} (the receipt says {headline.get(size) or 'nothing'})")
    accepted = (package / ACCEPTED).read_text(errors="replace") if (package / ACCEPTED).is_file() else ""
    for finding in seen.get("findings") or []:
        if str(finding) not in accepted:
            problems.append(f"the interaction check found: {finding}")
    return problems, []


def first_read(package: Path, digest: str) -> list[str]:
    """Problems with the record of the cold read: the app read as a stranger, on the files in the pull request."""
    record = package / FIRST_READ
    if not record.is_file():
        return [f"{FIRST_READ} is missing: read the finished app as a stranger, as the studio's reader.md says under \"The cold read\", and commit the record"]
    text = record.read_text(errors="replace")
    problems = []
    named = re.search(r"^public:\s*([0-9a-f]{64})\s*$", text, re.M)
    if not named:
        problems.append(f"{FIRST_READ} names no files: its `public:` line holds the digest that checks/interaction.json gives")
    elif named.group(1) != digest:
        problems.append(f"{FIRST_READ} was written before the last edit under public/: shoot the app again and read it again")
    if not re.search(r"^read by:\s*\S", text, re.M):
        problems.append(f"{FIRST_READ} does not say who read it: a `read by:` line")
    for stuck in re.findall(r"^\s*-\s*STUCK:\s*(.+)$", text, re.M):
        problems.append(f"the cold read was stuck on: {stuck.strip()}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("packages", nargs="+", type=Path)
    ap.add_argument("--templates", type=Path, default=Path(__file__).resolve().parent.parent / "packages" / "studio" / "templates" / "data-app")
    args = ap.parse_args(argv)
    failed = 0
    for package in args.packages:
        problems, notes = lint(package, args.templates)
        for n in notes:
            print(f"note  {n}")
        for p in problems:
            print(f"FAIL  {package.name}: {p}")
        if not problems and not notes:
            print(f"ok    {package.name}: shared files current, interaction check clean and cold read done on these files")
        failed += len(problems)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
