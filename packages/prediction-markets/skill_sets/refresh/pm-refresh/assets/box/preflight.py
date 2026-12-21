"""Preflight for the daily-refresh job on Credible's agent computer: checks what the job needs before it spends
anything (no install, no fetch, no load). Writes preflight.json in the work directory and exits 1 when any check
fails, so the run stops early and says why.

  python3 -I preflight.py --work /workspace/jobs/<id>/work [--skip-network]

Reads PM_PUBLISHER, PM_ENVIRONMENT and $CREDIBLE_TOKEN as the job does (defaults: Credible's API at
$CREDIBLE_DATA_URL, environment community-apps). Standard library only: it runs before anything is installed.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# the job's tree: the Python 3.12 uv downloads, its cache and the libraries, about 0.9 GB, and the day's fetches and
# tables, well under 0.5 GB
NEED_DISK_GB = 2.0
PACKAGE = "prediction-markets"
# every host the job reaches: the installs, then each daily step's (pipeline/daily/now.py and settled.py)
HOSTS = {
    "PyPI (the pinned libraries)": "https://pypi.org/simple/duckdb/",
    "PyPI files": "https://files.pythonhosted.org/",
    "Kalshi API": "https://api.elections.kalshi.com/trade-api/v2/exchange/status",
    "Kalshi exchange data": "https://kalshi-public-docs.s3.amazonaws.com/exchange-data/v1/meta.json",
    "Polymarket Gamma": "https://gamma-api.polymarket.com/events?limit=1",
    "Polymarket data API": "https://data-api.polymarket.com/",
    "Polymarket CLOB": "https://clob.polymarket.com/",
    "Manifold": "https://api.manifold.markets/v0/markets?limit=1",
    "GDELT": "https://api.gdeltproject.org/api/v2/doc/doc",
    "Wikimedia pageviews": "https://wikimedia.org/api/rest_v1/",
    "Federal Reserve": "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
    "Cleveland Fed (CPI release days)": "https://www.clevelandfed.org/-/media/files/webcharts/inflationnowcasting/nowcast_month.json",
    "BLS API": "https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0",
}
# uv downloads Python 3.12 from here when the computer has none
PYTHON_DOWNLOAD = "https://github.com/astral-sh/python-build-standalone/releases"


def reach(url: str) -> str | None:
    """None when the host answers at all (any status below 500), else why not."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "prediction-markets-preflight"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return None if r.status < 500 else f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return None if e.code < 500 else f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001 - any failure to connect is the answer
        return f"{type(e).__name__}: {e}"[:160]


def run(cmd: list[str]) -> str | None:
    if not shutil.which(cmd[0]):
        return None
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return (r.stdout.strip().splitlines() or ["present"])[0] if r.returncode == 0 else None
    except Exception:  # noqa: BLE001
        return None


def publisher_answers() -> tuple[bool, str]:
    """The read-back Publisher serves the package and answers a daily_* query with rows. The model compiles only when
    every table tables.malloy names exists, so an answer also means a person has made each table the job loads."""
    base = (os.environ.get("PM_PUBLISHER") or os.environ.get("CREDIBLE_DATA_URL") or "").rstrip("/")
    env = os.environ.get("PM_ENVIRONMENT", "community-apps")
    if not base:
        return False, "no Publisher to read back from: $CREDIBLE_DATA_URL is not set here, and PM_PUBLISHER names none"
    url = f"{base}/api/v0/environments/{env}/packages/{PACKAGE}/models/index.malloy/query"
    body = json.dumps({"queryName": "daily_stored_pm_meta", "givens": {}}).encode()
    try:
        headers = {"Content-Type": "application/json"}
        if os.environ.get("CREDIBLE_TOKEN"):
            headers["Authorization"] = f"Bearer {os.environ['CREDIBLE_TOKEN']}"
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=120) as r:
            rows = json.loads(json.loads(r.read())["result"])["data"]["array_value"]
    except urllib.error.HTTPError as e:
        return False, f"{url}: HTTP {e.code} {e.read()[:200]!r}"
    except Exception as e:  # noqa: BLE001
        return False, f"{url}: {type(e).__name__}: {e}"[:300]
    return (len(rows) > 0), f"daily_stored_pm_meta: {len(rows)} rows from {base}, environment {env}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--skip-network", action="store_true")
    a = ap.parse_args(argv)
    work = pathlib.Path(a.work).resolve()
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    pipe = pathlib.Path(__file__).resolve().parents[5] / "pipeline" / "daily" / "run.py"
    add("the package's pipeline on the mount", pipe.is_file(), str(pipe.parents[1]))
    add("work directory outside the package mount", "/workspace/siblings" not in str(work) and os.access(work, os.W_OK), str(work))
    free = shutil.disk_usage(work).free / 2**30
    add("disk", free >= NEED_DISK_GB, f"{free:.1f} GB free, {NEED_DISK_GB} needed")
    add("python3", True, sys.version.split()[0])
    uv = run(["uv", "--version"])
    add("uv (installs Python 3.12 and the pinned libraries)", uv, uv or "missing")
    py312 = run(["uv", "python", "find", "3.12"]) if uv else None
    if py312:
        add("Python 3.12", True, py312)
    elif not a.skip_network:
        err = reach(PYTHON_DOWNLOAD)
        add("Python 3.12", err is None, "none here; uv downloads it from GitHub, which answers" if err is None
            else f"none here, and uv cannot download it: {PYTHON_DOWNLOAD}: {err}")
    ok, detail = publisher_answers()
    add("read-back Publisher answers a daily_* query", ok, detail)
    if not a.skip_network:
        with ThreadPoolExecutor(8) as ex:
            errs = dict(zip(HOSTS, ex.map(reach, HOSTS.values())))
        for name, url in HOSTS.items():
            add(f"egress to {name}", errs[name] is None, url if errs[name] is None else f"{url}: {errs[name]}")
    out = {"ok": all(c["ok"] for c in checks), "checks": checks}
    (work / "preflight.json").write_text(json.dumps(out, indent=1))
    for c in checks:
        print(f"ok   {c['check']}: {c['detail']}" if c["ok"] else f"FAIL {c['check']}: {c['detail']}; nothing ran")
    if not out["ok"]:
        print(f"preflight failed ({sum(not c['ok'] for c in checks)} of {len(checks)} checks): nothing was installed, fetched or loaded")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
