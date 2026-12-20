"""Preflight for the daily-refresh job on Credible's agent computer: checks what the job cannot start without
before it spends anything (no install, no fetch, no load). Writes preflight.json in the work directory and exits 1
when any of those fails, so the run stops early and says why. A source host that does not answer is a warning, not
a failure: the job tries its fetch anyway and holds that source alone if it fails (pipeline/daily/sources.py).

  python3 -I preflight.py --work /workspace/jobs/<id>/work [--skip-network]

Reads SNOWLINE_PUBLISHER, SNOWLINE_ENVIRONMENT and $CREDIBLE_TOKEN as the job does (defaults: Credible's API at
$CREDIBLE_DATA_URL, environment community-apps). Standard library only: it runs before anything is installed.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

# the job's tree at its largest in the 2026-12-06 local run, about 1.3 GB: the Python 3.12 uv downloads, its cache and
# the libraries, 0.9 GB; data-local at its peak, 0.4 GB; DuckDB's httpfs extension and the tables, a few MB
NEED_DISK_GB = 3.0
PACKAGE = "snow-and-skiing"
# the hosts the install needs: without them nothing can run
NEEDED = {
    "PyPI (the pinned libraries)": "https://pypi.org/simple/duckdb/",
    "PyPI files": "https://files.pythonhosted.org/",
}
# each daily fetcher's hosts (pipeline/daily/steps.py and the steps run.py starts): one that does not answer holds
# only its own source
HOSTS = {
    "DuckDB extensions (httpfs, for GHCN-Daily)": "https://extensions.duckdb.org/",
    "NRCS SNOTEL": "https://wcc.sc.egov.usda.gov/awdbRestApi/services/v1/",
    "GHCN-Daily on AWS": "https://noaa-ghcn-pds.s3.amazonaws.com/",
    "ECCC": "https://api.weather.gc.ca/collections",
    "BC snow data": "https://www.env.gov.bc.ca/wsd/data_searches/snow/asws/data/",
    "BC open maps": "https://openmaps.gov.bc.ca/geo/pub/wfs",
    "University of Arizona SWE": "https://climate.arizona.edu/data/UA_SWE/",
    "Open-Meteo on AWS (ERA5, ERA5-Land, ECMWF IFS)": "https://openmeteo.s3.us-west-2.amazonaws.com/",
    "Open-Meteo bucket, default region": "https://openmeteo.s3.amazonaws.com/",
    "MeteoSwiss": "https://data.geo.admin.ch/ch.meteoschweiz.ogd-nime/",
    "SLF": "https://measurement-data.slf.ch/",
    "Meteo-France": "https://meteofrance.s3.sbg.io.cloud.ovh.net/",
    "GeoSphere Austria (stations, SNOWGRID)": "https://dataset.api.hub.geosphere.at/v1/",
    "JMA": "https://www.data.jma.go.jp/stats/etrn/",
    "NOAA IMS at NSIDC": "https://noaadata.apps.nsidc.org/NOAA/G02156/4km/",
    "Rutgers snow cover": "https://climate.rutgers.edu/snowcover/",
    "NOAA snow cover CDR": "https://www.ncei.noaa.gov/data/snow-cover-extent/access/",
}
# uv downloads Python 3.12 from here when the computer has none
PYTHON_DOWNLOAD = "https://github.com/astral-sh/python-build-standalone/releases"


def reach(url: str) -> tuple[bool, str]:
    """Whether the host answers at all (any status below 500), and what it said. A certificate this computer's own list
    does not know still counts as an answer: the job adds the roots of the certifi it pins to that list
    (daily_job.sh), and a source that still fails is held alone. www.env.gov.bc.ca has a SwissSign root that Mozilla
    added in July 2025, which the agent computer's list lacks."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "snow-and-skiing-preflight"})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status < 500, f"HTTP {r.status}"
    except urllib.error.HTTPError as e:
        return e.code < 500, f"HTTP {e.code}"
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            return True, (f"answered with a certificate this computer's list does not know ({e.reason.verify_message}); "
                          "the job adds the roots of the certifi it pins")
        return False, f"URLError: {e}"[:160]
    except Exception as e:  # noqa: BLE001 - any failure to connect is the answer
        return False, f"{type(e).__name__}: {e}"[:160]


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
    base = (os.environ.get("SNOWLINE_PUBLISHER") or os.environ.get("CREDIBLE_DATA_URL") or "").rstrip("/")
    env = os.environ.get("SNOWLINE_ENVIRONMENT", "community-apps")
    if not base:
        return False, "no Publisher to read back from: $CREDIBLE_DATA_URL is not set here, and SNOWLINE_PUBLISHER names none"
    url = f"{base}/api/v0/environments/{env}/packages/{PACKAGE}/models/index.malloy/query"
    body = json.dumps({"queryName": "daily_credits", "givens": {}}).encode()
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
    return (len(rows) > 0), f"daily_credits: {len(rows)} rows from {base}, environment {env}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--skip-network", action="store_true")
    a = ap.parse_args(argv)
    work = pathlib.Path(a.work).resolve()
    checks = []

    def add(name, ok, detail, needed=True):
        checks.append({"check": name, "ok": bool(ok), "detail": detail, "needed": needed})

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
        ok, said = reach(PYTHON_DOWNLOAD)
        add("Python 3.12", ok, "none here; uv downloads it from GitHub, which answers" if ok
            else f"none here, and uv cannot download it: {PYTHON_DOWNLOAD}: {said}")
    duck = run(["duckdb", "--version"])
    add("duckdb CLI (the IMS step, pipeline/app/build.sh)", duck, duck or "missing from PATH")
    ok, detail = publisher_answers()
    add("read-back Publisher answers a daily_* query", ok, detail)
    if not a.skip_network:
        hosts = {**NEEDED, **HOSTS}
        with ThreadPoolExecutor(8) as ex:
            answers = dict(zip(hosts, ex.map(reach, hosts.values())))
        for name, url in hosts.items():
            ok, said = answers[name]
            add(f"egress to {name}", ok, f"{url}: {said}", needed=name in NEEDED)
    out = {"ok": all(c["ok"] for c in checks if c["needed"]), "checks": checks}
    (work / "preflight.json").write_text(json.dumps(out, indent=1))
    for c in checks:
        if c["ok"]:
            print(f"ok   {c['check']}: {c['detail']}")
        elif c["needed"]:
            print(f"FAIL {c['check']}: {c['detail']}; nothing ran")
        else:
            print(f"WARN {c['check']}: {c['detail']}; the job tries it anyway and holds this source alone if its fetch fails")
    if not out["ok"]:
        failed = sum(not c["ok"] for c in checks if c["needed"])
        print(f"preflight failed ({failed} of {sum(c['needed'] for c in checks)} needed checks): nothing was installed, fetched or loaded")
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
