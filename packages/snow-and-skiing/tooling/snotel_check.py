"""Checks of the SNOTEL report fetch (pipeline/na/fetch_snotel.py report) against stand-in answers.

  pipeline/.venv/bin/python -I tooling/snotel_check.py

An answer that is not the report (an error page) is asked for again and the report's rows returned; a site that
answers that way every time ends as an error naming the site; a site with no data stays an empty table, asked once.
Exit status 1 when any check fails.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPORT = """#------------------------------------------------- WARNING --------------------------------------------
# Daily data are provisional
Date,Snow Water Equivalent (in) Start of Day Values,Median Snow Water Equivalent (1991-2020) (in) Start of Day Values,Snow Depth (in) Start of Day Values
2026-12-08,4.1,3.6,17
2026-12-09,4.3,3.7,19
"""
NO_DATA = "# no data for this site\nDate,Snow Water Equivalent (in) Start of Day Values\n"
PAGE = "<!DOCTYPE html>\n<html>\n<head><title>Error</title></head>\n<body>\n" + "<p>line</p>\n" * 30 + "<p>Service unavailable, try again</p>\n</body></html>\n"


class Answer:
    def __init__(self, text):
        self.text = text


def main() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline" / "na"))
    import fetch_snotel as F

    answers: list[str] = []
    asked: list[str] = []
    waited: list[float] = []

    def get(url, **kw):
        asked.append(url)
        return Answer(answers.pop(0) if len(answers) > 1 else answers[0])

    F.get = get
    F.time.sleep = waited.append
    F.log = lambda *a: None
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

    answers[:] = [PAGE, PAGE, REPORT]
    df, err = attempt(lambda: F.report("u", "302:OR:SNTL"))
    check("an error page is asked for again and the report's rows returned", err is None and len(df) == 2
          and [round(float(x), 1) for x in df["swe_in"]] == [4.1, 4.3] and len(asked) == 3, f"{err!r}, asked {len(asked)}")

    asked.clear()
    answers[:] = [PAGE]
    _, err = attempt(lambda: F.report("u", "302:OR:SNTL"))
    check("a site that never answers the report ends as an error naming it", isinstance(err, RuntimeError)
          and "302:OR:SNTL" in str(err) and "DOCTYPE" in str(err) and len(asked) > 1, f"{err!r}, asked {len(asked)}")

    asked.clear()
    answers[:] = [NO_DATA]
    df, err = attempt(lambda: F.report("u", "302:OR:SNTL"))
    check("a site with no data stays an empty table, asked once", err is None and len(df) == 0 and "swe_in" in df.columns
          and len(asked) == 1, f"{err!r}, asked {len(asked)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
