"""After a merge to main, wait for the version of an app that merge published, then make the app public to anyone
signed in to Credible, and write what happened as JSON for app_alert.py.

    python3 scripts/publish_public.py <package name> --commit <merge sha> --out result.json [--wait 1800]

`--commit any` takes the newest READY version instead, for a run started by hand.

It runs `cred` (CRED, default `npx -y @credibledata/cred-cli@0.0.113`) as the community-publishers group, whose token
the workflow installs: modeler on community-apps, and a member of the organization, which the grant needs. A merge
publishes each package it changes; the version that merge made carries its commit. Making an app public is a grant of
viewer to `user:*` on the package, kept across versions, so an app already public is left as it is.
"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

ENVIRONMENT = "community-apps"


def cred(*args: str) -> tuple[int, str]:
    cmd = shlex.split(os.environ.get("CRED", "npx -y @credibledata/cred-cli@0.0.113")) + list(args)
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def json_after(text: str, opener: str):
    """cred prints a line or two before its JSON."""
    i = text.find(opener)
    if i < 0:
        return None
    try:
        return json.JSONDecoder().raw_decode(text[i:])[0]
    except ValueError:
        return None


def version_of(package: str, commit: str) -> dict | None:
    code, out = cred("ls", "versions", package)
    versions = json_after(out, "[") if code == 0 else None
    if commit == "any":
        ready = [v for v in versions or [] if v.get("buildStatus") == "READY"]
        return max(ready, key=lambda v: [int(x) for x in v["id"].split(".") if x.isdigit()], default=None)
    for v in versions or []:
        if v.get("gitCommitSha") == commit:
            return v
    return None


def is_public(package: str) -> bool | None:
    code, out = cred("ls", "permission", "--environment", ENVIRONMENT, "--package", package)
    grants = json_after(out, "[") if code == 0 else None
    if grants is None:
        return None
    return any(g.get("userGroupId") == "user:*" for g in grants)


def run(package: str, commit: str, wait: int, poll: int = 30) -> dict:
    result: dict = {"package": package, "version": None, "public": False, "problems": []}
    deadline = time.monotonic() + wait
    seen = None
    while True:
        seen = version_of(package, commit) or seen
        if seen and seen.get("buildStatus") == "READY":
            break
        if time.monotonic() >= deadline:
            if seen:
                result["problems"].append(f"version {seen.get('id')} from this merge is {seen.get('buildStatus')} after "
                                          f"{wait // 60} minutes, not READY")
            else:
                result["problems"].append(f"no version from this merge after {wait // 60} minutes: the merge's publish "
                                          "failed or is still queued (a package over 20 MiB is refused)")
            return result
        time.sleep(poll)
    result["version"] = seen.get("id")
    result["latest"] = bool(seen.get("promotedAt"))
    public = is_public(package)
    if public:
        result["public"] = True
        return result
    code, out = cred("add", "permission", "user:*", "viewer", "--environment", ENVIRONMENT, "--package", package, "-y")
    if code == 0 or "already exists" in out:
        result["public"] = True
    else:
        last = [line for line in out.splitlines() if line.strip()][-1:] or ["no output"]
        result["problems"].append(f"could not make it public: {last[0].strip()}")
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("package")
    ap.add_argument("--commit", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--wait", type=int, default=1800, help="seconds to wait for the version to be READY")
    ap.add_argument("--poll", type=int, default=30)
    args = ap.parse_args(argv)
    result = run(args.package, args.commit, args.wait, args.poll)
    args.out.write_text(json.dumps(result))
    print(json.dumps(result))
    # A problem fails the step too, so the run shows red on GitHub as well as in Slack.
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
