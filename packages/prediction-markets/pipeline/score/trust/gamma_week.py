"""One fetch of Gamma's weekly volume for the open Polymarket markets that traded most this week, for the movers list.

Gamma /markets?closed=false ordered by volume1wk, pages of 500, until a page falls under the floor. Gamma's volume is
contracts (notional at $1). Cached at data-local/raw/score-trust/gamma_week.json
(untrusted data: parsed, never executed). Delete the file to fetch again.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PKG  # noqa: E402

OUT = PKG / "data-local" / "raw" / "score-trust" / "gamma_week.json"
FLOOR = 250_000
API = "https://gamma-api.polymarket.com/markets"


def fetch() -> list[dict]:
    """Gamma's open markets by volume1wk, down to the first page under the floor."""
    rows, offset = [], 0
    while True:
        for attempt in range(5):
            r = requests.get(API, params={"closed": "false", "order": "volume1wk", "ascending": "false",
                                          "limit": 500, "offset": offset},
                             headers={"User-Agent": "pm-local-research"}, timeout=60)
            if r.status_code == 200:
                break
            time.sleep(2 ** attempt * 2)
        r.raise_for_status()
        page = r.json()
        keep = [{"id": str(m.get("id")), "question": m.get("question"), "volume1wk": float(m.get("volume1wk") or 0),
                 "endDate": m.get("endDate"), "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
                for m in page]
        rows += keep
        if not page or min(k["volume1wk"] for k in keep) < FLOOR or offset > 10000:
            break
        offset += len(page)  # Gamma returns at most 100 a page whatever the limit
        time.sleep(1)
    return rows


def main() -> None:
    if OUT.exists():
        print("cached", OUT)
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = fetch()
    OUT.write_text(json.dumps(rows))
    print(len(rows), "markets,", sum(r["volume1wk"] >= FLOOR for r in rows), "over", FLOOR)


if __name__ == "__main__":
    main()
