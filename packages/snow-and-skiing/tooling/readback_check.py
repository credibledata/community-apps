"""Checks of the daily refresh's read-back (pipeline/daily/readback.py) against a stand-in Publisher on this machine.

  pipeline/.venv/bin/python -I tooling/readback_check.py

A query the Publisher refuses for memory (503, "under memory pressure") is asked again after a wait and its rows
returned; one refused every time ends as an error; any other 503 is not asked again. query_parts never asks for more
than PART_DAYS days of season at once, halves a part that reaches the row limit, and returns every day's rows once.
Exit status 1 when any check fails.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PRESSURE = {"code": 503, "message": 'Publisher is under memory pressure and cannot accept new queries (environment "box").'}
state = {"refuse": [], "asked": [], "rows_on": lambda day: 3}


class Publisher(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        g = body.get("givens") or {}
        state["asked"].append((body["queryName"], g.get("PART_FROM"), g.get("PART_TO")))
        if state["refuse"]:
            code, out = 503, state["refuse"].pop(0)
        else:
            days = range(g.get("PART_FROM", 0), g.get("PART_TO", 0) + 1)
            rows = [{"record_value": [{"kind": "number_cell", "number_value": d}]} for d in days for _ in range(state["rows_on"](d))]
            fields = [{"name": "dos", "type": {"kind": "number_type", "subtype": "integer"}}]
            code, out = 200, {"result": json.dumps({"schema": {"fields": fields}, "data": {"array_value": rows}})}
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main() -> int:
    server = HTTPServer(("127.0.0.1", 0), Publisher)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ["SNOWLINE_PUBLISHER"] = f"http://127.0.0.1:{server.server_port}"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline" / "daily"))
    import readback as R

    waited: list[float] = []
    time.sleep = waited.append  # the waits are counted, not slept
    failed = []

    def check(what: str, ok: bool, detail: str = ""):
        print(f"{'ok  ' if ok else 'FAIL'} {what}{'' if ok else ': ' + detail}")
        if not ok:
            failed.append(what)

    def attempt(fn):
        try:
            return fn(), None
        except Exception as e:  # noqa: BLE001
            return None, e

    state["refuse"] = [PRESSURE, PRESSURE]
    df, err = attempt(lambda: R.query("q", {"PART_FROM": 0, "PART_TO": 1}))
    check("a query refused for memory twice is asked again and answers", err is None and len(df) == 6 and len(waited) == 2,
          f"{err!r}, waits {waited}")

    waited.clear()
    state["refuse"] = [PRESSURE] * 50
    state["asked"] = []
    _, err = attempt(lambda: R.query("q"))
    check("a query refused for memory every time ends as an error", isinstance(err, RuntimeError) and "503" in str(err)
          and len(state["asked"]) == len(waited) + 1 and len(waited) >= 1, f"{err!r}, asked {len(state['asked'])}, waits {waited}")

    waited.clear()
    state["refuse"] = [{"code": 503, "message": "CONNECTION_UNRECOVERABLE"}]
    state["asked"] = []
    _, err = attempt(lambda: R.query("q"))
    check("another 503 is not asked again", isinstance(err, RuntimeError) and len(state["asked"]) == 1 and not waited,
          f"{err!r}, asked {len(state['asked'])}, waits {waited}")

    state["refuse"] = []
    state["asked"] = []
    R.ROW_LIMIT = 100
    state["rows_on"] = lambda day: 5 if 50 <= day <= 74 else 3 if day <= 120 else 0
    df, err = attempt(lambda: R.query_parts("q", {}))
    want = sum(state["rows_on"](d) for d in range(0, 401))
    widest = max((hi - lo + 1 for _, lo, hi in state["asked"]), default=0)
    check("query_parts returns every day's rows once", err is None and len(df) == want
          and df["dos"].value_counts().to_dict() == {d: state["rows_on"](d) for d in range(0, 401) if state["rows_on"](d)},
          f"{err!r}, {None if df is None else len(df)} rows, {want} expected")
    check("query_parts asks for at most PART_DAYS days at once", 0 < widest <= R.PART_DAYS, f"widest part {widest} days")
    check("a part at the row limit is halved", any(lo == 50 and hi < 74 for _, lo, hi in state["asked"]), str(state["asked"][:8]))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
