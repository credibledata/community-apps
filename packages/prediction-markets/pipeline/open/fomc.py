"""pm_fomc: every FOMC meeting 2021 to 2027 with its decision, from the Federal Reserve Board site.

Sources (public domain, cite the Board):
- https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm  meeting dates and statement links
- each statement https://www.federalreserve.gov/newsevents/pressreleases/monetaryYYYYMMDDa.htm
  for the release time, the target range and the vote
- https://www.federalreserve.gov/monetarypolicy/openmarket.htm  target-range changes, as a cross-check
"""
import re
import sys
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, RateLimiter, db, get, write_table  # noqa: E402

BASE = "https://www.federalreserve.gov"
D = RAW / "fed"
D.mkdir(parents=True, exist_ok=True)
lim = RateLimiter(30, min_gap=1.0)
ET = ZoneInfo("America/New_York")
MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
     "November", "December"], 1)}


class _Text(HTMLParser):
    """A page's visible text: every tag becomes a space, and script and style contents are dropped."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def text(h):
    p = _Text()
    p.feed(h)
    p.close()
    h = "".join(p.parts).replace("\u2011", "-").replace("\u2013", "-").replace("\u2014", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", h).strip()


def fetch(path, name):
    p = D / name
    if not p.exists():
        p.write_text(get(BASE + path, limiter=lim, as_json=False))
    return p.read_text()


def meetings():
    return calendar(fetch("/monetarypolicy/fomccalendars.htm", "fomccalendars.html"))


def calendar(t):
    """Every meeting on the calendar page t: year, start and end dates, flags and the statement link."""
    heads = [(m.start(), int(m.group(1))) for m in re.finditer(r'<h4><a id="\d+">(\d{4}) FOMC Meetings</a></h4>', t)]
    out = []
    for i, (pos, year) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(t)
        seg = t[pos:end]
        parts = re.split(r'(?=<div class="[^"]*fomc-meeting__month)', seg)[1:]
        for p in parts:
            month = re.search(r"<strong>([^<]+)</strong>", p).group(1).strip()
            date = re.search(r'fomc-meeting__date[^>]*>([^<]+)<', p).group(1).strip()
            st = re.search(r'href="(/newsevents/pressreleases/monetary(\d{8})a\.htm)"', p)
            raw = text(p)
            sep = "*" in date
            date_clean = date.replace("*", "").strip()
            unsched = "unscheduled" in raw.lower() or "unscheduled" in date_clean.lower()
            notation = "notation vote" in raw.lower() or "notation vote" in date_clean.lower()
            date_clean = re.sub(r"\(.*?\)", "", date_clean).strip()
            # month may be "Apr/May" or "Oct/Nov"
            mnames = month.split("/")
            days = [int(x) for x in re.findall(r"\d+", date_clean)]
            m_end = mnames[-1]
            m_end_full = next(k for k in MONTHS if k.startswith(m_end[:3]))
            m_start_full = next(k for k in MONTHS if k.startswith(mnames[0][:3]))
            end_d = datetime(year, MONTHS[m_end_full], days[-1]).date()
            start_d = datetime(year, MONTHS[m_start_full], days[0]).date()
            out.append(dict(year=year, start=start_d, end=end_d, sep=sep, unscheduled=unsched, notation=notation,
                            statement_path=st.group(1) if st else None, label=f"{month} {date}"))
    return out


NUM = r"(\d+-\d/\d|\d/\d|\d+(?:\.\d+)?)"
RANGE = re.compile(r"target range for the federal funds rate (?:by [\d/\-]+ percentage points? )?(?:at|to) " + NUM + " to " + NUM + " percent")


def frac(s):
    tot = 0.0
    for tok in s.strip().replace("-", " ").split():
        if "/" in tok:
            a, b = tok.split("/")
            tot += int(a) / int(b)
        else:
            tot += float(tok)
    return round(tot, 4)


def parse_statement(h):
    t = text(h)
    rel = re.search(r"For (?:immediate )?release at (\d{1,2}):(\d{2}) ([ap])\.m\. (EDT|EST|ET)", t)
    if not rel:
        rel = re.search(r"For release at (\d{1,2}):(\d{2}) ([ap])\.m\.", t)
    decided = re.search(r"(?:decided|voted) to (maintain|keep|raise|lower|reduce|increase)[^.]*?target range for the federal funds rate[^.]*?\.", t)
    rng = RANGE.search(decided.group(0)) if decided else RANGE.search(t)
    tally = re.search(r"for release by a (\d+) ?- ?(\d+) vote", t)
    votes_for = re.search(r"Voting for (?:the|this) (?:monetary policy )?action were:? (.*?)\.\s*(?:Voting against|Implementation|For media|Attachment|$)", t)
    against = re.search(r"Voting against (?:the|this) (?:monetary policy )?action (?:was|were):? (.*?)(?:, who|\. )", t)
    return dict(text=t, rel=rel, decided=decided, rng=rng, votes_for=votes_for, against=against, tally=tally)


def decisions(ms, page):
    """One row per meeting in ms (calendar's rows): the statement's release time, decision and range, read with
    page(path, name) -> html. Rows sorted by meeting date; change_bp is set by the caller."""
    rows = []
    today = datetime.now(timezone.utc).date()
    for m in ms:
        r = dict(meeting_start_date=m["start"], meeting_date=m["end"], is_sep_meeting=m["sep"],
                 is_unscheduled=m["unscheduled"], is_notation_vote=m["notation"], calendar_label=m["label"],
                 statement_url=None, statement_ts=None, decision=None, change_bp=None, target_low=None,
                 target_high=None, votes_for=None, votes_against=None, dissent_text=None, status="scheduled")
        if m["statement_path"]:
            name = Path(m["statement_path"]).name
            h = page(m["statement_path"], name)
            p = parse_statement(h)
            r["statement_url"] = BASE + m["statement_path"]
            stmt_date = datetime.strptime(re.search(r"(\d{8})", name).group(1), "%Y%m%d").date()
            if p["rel"]:
                hh, mm, ap = int(p["rel"].group(1)), int(p["rel"].group(2)), p["rel"].group(3)
                hh = hh % 12 + (12 if ap == "p" else 0)
                r["statement_ts"] = datetime(stmt_date.year, stmt_date.month, stmt_date.day, hh, mm, tzinfo=ET).astimezone(timezone.utc)
            if p["decided"]:
                verb = p["decided"].group(1)
                r["decision"] = {"maintain": "hold", "keep": "hold", "raise": "hike", "increase": "hike", "lower": "cut", "reduce": "cut"}[verb]
            if p["rng"]:
                r["target_low"], r["target_high"] = frac(p["rng"].group(1)), frac(p["rng"].group(2))
            if p["tally"]:
                r["votes_for"], r["votes_against"] = int(p["tally"].group(1)), int(p["tally"].group(2))
            elif p["votes_for"]:
                r["votes_for"] = len([x for x in p["votes_for"].group(1).split(";") if x.strip()])
                r["votes_against"] = len([x for x in re.split(r",? and |, ", p["against"].group(1)) if x.strip()]) if p["against"] else 0
            if p["against"]:
                r["dissent_text"] = "Voting against: " + p["against"].group(1)[:400]
            r["status"] = "decided" if r["target_low"] is not None else "no rate decision"
            if r["status"] == "no rate decision":
                r["decision"] = None
        elif m["end"] < today:
            r["status"] = "no statement link found"
        rows.append(r)
    rows.sort(key=lambda r: r["meeting_date"])
    return rows


def main():
    ms = [m for m in meetings() if m["year"] >= 2021]
    rows = decisions(ms, fetch)

    # the range in force entering 2021: 0 to 1/4 percent since 16 March 2020 (openmarket.htm)
    prev = 0.0
    for r in rows:
        if r["target_low"] is not None:
            if prev is not None:
                r["change_bp"] = int(round((r["target_low"] - prev) * 100))
            prev = r["target_low"]

    # cross-check with openmarket.htm (effective dates are the day after the decision)
    om = text(fetch("/monetarypolicy/openmarket.htm", "openmarket.html"))
    changes = {}
    for y in range(2021, 2028):
        seg = re.search(rf" {y} Date Increase Decrease Level \(%\) (.*?) Back to year navigation", om)
        if not seg:
            continue
        for mon, day, inc, dec, lo, hi in re.findall(r"([A-Z][a-z]+) (\d{1,2})\s*\*? (\d+|\.\.\.) (\d+|\.\.\.) ([\d\.]+)-([\d\.]+)", seg.group(1)):
            changes[datetime(y, MONTHS[mon], int(day)).date()] = (float(lo), float(hi))
    for r in rows:
        if r["decision"] in ("hike", "cut"):
            eff = [d for d in changes if timedelta(0) < d - r["meeting_date"] <= timedelta(days=2)]
            r["openmarket_check"] = "match" if eff and changes[eff[0]] == (r["target_low"], r["target_high"]) else "MISMATCH"
        elif r["decision"] == "hold":
            eff = [d for d in changes if timedelta(0) < d - r["meeting_date"] <= timedelta(days=2)]
            r["openmarket_check"] = "MISMATCH" if eff else "match"
        else:
            r["openmarket_check"] = None
    con = db()
    import pyarrow as pa
    con.register("f", pa.Table.from_pylist(rows))
    write_table(con, """
        select meeting_date, meeting_start_date, calendar_label, is_sep_meeting, is_unscheduled, is_notation_vote,
               status, decision, change_bp::INTEGER as change_bp, target_low, target_high,
               statement_ts::TIMESTAMP as statement_ts, votes_for::INTEGER as votes_for,
               votes_against::INTEGER as votes_against, dissent_text, statement_url, openmarket_check,
               'Board of Governors of the Federal Reserve System' as source
        from f""", "pm_fomc", ["meeting_date"])
    for r in rows:
        print(r["meeting_date"], r["status"], r["decision"], r["target_low"], r["target_high"], r["change_bp"],
              r["statement_ts"], r["votes_for"], r["votes_against"], r["openmarket_check"])


if __name__ == "__main__":
    main()
