"""Tell the team in Slack about a community app: once when its pull request opens, with the listing pull request and
the posts that will share it, and once after its merge, with what went live and what did not.

    python3 scripts/app_alert.py opened packages/<name> --app-pr <url> --listing-pr <url> [--share-url <url>]
    python3 scripts/app_alert.py live packages/<name> --app-pr <url> --result <publish_public.py's JSON file>

It posts to the incoming webhook in SLACK_WEBHOOK_URL. Without it, it prints the message and posts nothing, so a run
before the webhook exists still passes. The posts come from the package's share.md, which the app builder writes.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

APP_URL = "https://community.app.credibledata.com/community-apps/{package}/latest/data-apps/index.html"
# Where a person schedules an app's own refresh workflow: only a signed-in person can.
REFRESH_URL = "https://community.app.credibledata.com/community-apps/{package}/latest/workflows/refresh"
SHARE = "share.md"
# Slack refuses a section over 3,000 characters.
LIMIT = 2900


def esc(text: str) -> str:
    """Slack's mrkdwn reads &, < and > as markup."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def link(url: str, label: str) -> str:
    return f"<{url}|{esc(label)}>" if url else esc(label)


def pr_label(url: str) -> str:
    """credibledata/community-apps#57 from its link, or the link itself."""
    m = re.search(r"github\.com/([^/]+/[^/]+)/pull/(\d+)", url or "")
    return f"{m.group(1)}#{m.group(2)}" if m else (url or "")


def posts(share_md: str) -> list[tuple[str, str]]:
    """The LinkedIn and X posts from share.md, by their `## ` headings, in the file's order."""
    found, heading, lines = [], None, []
    for line in share_md.splitlines() + ["## end"]:
        if line.startswith("## "):
            if heading and heading.split()[0].lower() in ("linkedin", "x"):
                body = "\n".join(lines).strip()
                if body:
                    found.append((heading, body))
            heading, lines = line[3:].strip(), []
        elif heading is not None:
            lines.append(line)
    return found


def section(text: str) -> dict:
    if len(text) > LIMIT:
        text = text[:LIMIT].rstrip() + " ..."
    return {"type": "section", "text": {"type": "mrkdwn", "text": text}}


def card_of(package: Path) -> dict:
    try:
        return json.loads((package / "community-card.json").read_text())
    except (OSError, ValueError):
        return {}


def refresh_of(package: Path) -> dict:
    """The app's own refresh workflow, as the app-refresh skill declares it: its schedule and why, or {}."""
    try:
        flow = json.loads((package / "publisher.json").read_text())["workflows"]["refresh"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not isinstance(flow, dict) or not str(flow.get("x-schedule") or "").strip():
        return {}
    return {"cron": str(flow["x-schedule"]).strip(), "why": " ".join(str(flow.get("x-schedule-why") or "").split())}


def refresh_words(refresh: dict) -> str:
    return f"`{esc(refresh['cron'])}`" + (f" ({esc(refresh['why'].rstrip('.'))})" if refresh["why"] else "")


def checks_words(package: Path, templates: Path) -> str:
    """What the pull request's gate (app_lint.py) says of the app, in a line or two."""
    from app_lint import lint

    problems, notes = lint(package, templates)
    if problems:
        more = f" and {len(problems) - 1} more" if len(problems) > 1 else ""
        return f"*Checks failed:* {esc(problems[0])}{more}. The pull request's check lists them."
    if notes:
        return f"Checks: {esc(notes[0])}."
    return "Checks passed: the shared files are current, and the interaction check is clean on these files."


def opened_message(package: Path, app_pr: str, listing_pr: str, share_url: str = "", templates: Path | None = None) -> dict:
    slug = package.resolve().name
    card = card_of(package)
    name = card.get("name") or slug
    blocks = [
        section(f"*New community app for review: {esc(name)}*\n{esc(' '.join(str(card.get('blurb', '')).split()))}"),
        section(
            f"App: {link(app_pr, pr_label(app_pr))}. Approving it publishes the app, makes it public to anyone signed in"
            f" and merges the listing.\nListing: "
            + (link(listing_pr, pr_label(listing_pr)) + ", merges by itself with the app." if listing_pr
               else "not opened (see the app pull request's checks).")),
    ]
    if templates:
        blocks.append(section(checks_words(package, templates)))
    refresh = refresh_of(package)
    if refresh:
        blocks.append(section(f"It refreshes itself: {refresh_words(refresh)}. The schedule is switched on by a person after the merge;"
                              " the alert that says it is live links to it."))
    share = package / SHARE
    text = share.read_text(errors="replace") if share.is_file() else ""
    found = posts(text)
    reason = next((line.strip() for line in text.splitlines() if line.startswith("No headline worth sharing")), "")
    if reason:
        blocks.append(section(f"*{esc(reason)}*"))
    elif found:
        for heading, body in found:
            blocks.append(section(f"*{esc(heading)}*\n{esc(body)}"))
        if share_url:
            blocks.append(section(f"Image, facts and ledger rows: {link(share_url, SHARE)}"))
    else:
        blocks.append(section(f"No posts: the package has no {SHARE} with a LinkedIn or X section."))
    return {"text": f"New community app for review: {name}", "blocks": blocks}


def live_message(package: Path, app_pr: str, result: dict) -> dict:
    slug = package.resolve().name
    name = card_of(package).get("name") or slug
    problems = result.get("problems") or []
    version = result.get("version")
    lines = []
    if version:
        lines.append(f"Published {esc(version)}: {link(APP_URL.format(package=slug), 'open the app')}.")
    if result.get("public"):
        lines.append("Public to anyone signed in to Credible.")
    if result.get("listing_merged"):
        lines.append(f"Listed: {link(result['listing_merged'], pr_label(result['listing_merged']))} merged, the site deploys.")
    elif result.get("already_listed"):
        lines.append("Listed: already on the site.")
    refresh = refresh_of(package)
    if refresh and version:
        lines.append(f"It refreshes itself once its schedule is on: {link(REFRESH_URL.format(package=slug), 'schedule its refresh')} for {refresh_words(refresh)}.")
    lines += [f"Not done: {esc(p)}" for p in problems]
    head = f"*{esc(name)} is live*" if version and not problems else f"*{esc(name)} needs a look*"
    return {"text": f"{name}: " + ("live" if version and not problems else "needs a look"),
            "blocks": [section(head + (f" ({link(app_pr, pr_label(app_pr))})" if app_pr else "") + "\n" + "\n".join(lines))]}


def post(message: dict) -> int:
    # A pasted secret can carry a newline, spaces or quotes around the address.
    hook = os.environ.get("SLACK_WEBHOOK_URL", "").strip().strip("'\"").strip()
    if hook and not hook.startswith("https://hooks.slack.com/"):
        print("SLACK_WEBHOOK_URL is set but is not a Slack incoming webhook (it should start "
              "https://hooks.slack.com/), so nothing was posted. Set it again with the webhook's address.")
        return 1
    if not hook:
        print("SLACK_WEBHOOK_URL is not set, so nothing was posted. The message:")
        print(json.dumps(message, indent=1))
        return 0
    req = urllib.request.Request(hook, data=json.dumps(message).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print(f"Posted to Slack: {r.status}")
            return 0
    except Exception as e:  # the webhook's own answer says why (no_text, invalid_blocks, a revoked hook)
        print(f"Slack refused the message: {e}")
        return 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("kind", choices=("opened", "live"))
    ap.add_argument("package", type=Path)
    ap.add_argument("--app-pr", default="")
    ap.add_argument("--listing-pr", default="")
    ap.add_argument("--share-url", default="")
    ap.add_argument("--result", type=Path, help="for live: the JSON publish_public.py wrote")
    ap.add_argument("--templates", type=Path, help="for opened: the studio's data-app templates, to say what the gate finds")
    args = ap.parse_args(argv)
    if args.kind == "opened":
        message = opened_message(args.package, args.app_pr, args.listing_pr, args.share_url, args.templates)
    else:
        try:
            result = json.loads(args.result.read_text()) if args.result else {}
        except (OSError, ValueError) as e:
            result = {"problems": [f"no result from the publish step ({e})"]}
        message = live_message(args.package, args.app_pr, result)
    return post(message)


if __name__ == "__main__":
    sys.exit(main())
