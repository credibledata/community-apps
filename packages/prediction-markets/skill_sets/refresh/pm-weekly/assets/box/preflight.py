"""Preflight for the weekly-questions job on Credible's agent computer: checks what the job needs before it fetches
anything. Writes preflight.json in the work directory and exits 1 when any check fails, so the run stops early and
says why.

  python3 -I preflight.py --work /workspace/jobs/<id>/work [--skip-network]

Standard library only: nothing is installed for this job.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request

# every host the pick reaches (pipeline/weekly/pick.py), and the list on main it starts from
HOSTS = {
    "Kalshi": "https://api.elections.kalshi.com/trade-api/v2/events?limit=1",
    "Polymarket Gamma": "https://gamma-api.polymarket.com/events?limit=1",
    "Manifold": "https://api.manifold.markets/v0/search-markets?term=fed&limit=1",
    "the list on main (GitHub)": "https://raw.githubusercontent.com/credibledata/community-apps/main/packages/"
                                 "prediction-markets/pipeline/daily/questions.json",
}


def reach(url: str) -> str | None:
    """None when the host answers 200, else why not."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "pm-weekly-preflight"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return None if r.status == 200 else f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001 - any failure to connect is the answer
        return f"{type(e).__name__}: {e}"[:160]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--skip-network", action="store_true")
    a = ap.parse_args(argv)
    work = pathlib.Path(a.work).resolve()
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    pick = pathlib.Path(__file__).resolve().parents[5] / "pipeline" / "weekly" / "pick.py"
    add("the package's weekly pick", pick.is_file(), str(pick))
    inside = str(work).startswith(("/workspace/siblings", "/workspace/checkout"))
    add("work directory outside the package", not inside and os.access(work, os.W_OK), str(work))
    add("python3 3.9 or later", sys.version_info >= (3, 9), sys.version.split()[0])
    if not a.skip_network:
        for name, url in HOSTS.items():
            err = reach(url)
            add(f"reach {name}", err is None, url if err is None else f"{url}: {err}")
    out = {"ok": all(c["ok"] for c in checks), "checks": checks}
    (work / "preflight.json").write_text(json.dumps(out, indent=1))
    for c in checks:
        print(f"ok   {c['check']}: {c['detail']}" if c["ok"] else f"FAIL {c['check']}: {c['detail']}")
    if not out["ok"]:
        print(f"preflight failed ({sum(not c['ok'] for c in checks)} of {len(checks)} checks): nothing was fetched")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
