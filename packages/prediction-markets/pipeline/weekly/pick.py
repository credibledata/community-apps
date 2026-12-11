"""The weekly pick of the tracked questions: proposes this week's list and says what changed and why.

Reads the current list, `pipeline/daily/questions.json` (this package's, or `--current` a path or URL, or `--from-main`
the one on the repository's main branch), and the venues' public APIs, no keys:
  Kalshi   GET /trade-api/v2/events (open, nested markets, closing 14 days out or later) and /events/{ticker}
  Kalshi   GET /series/{series}/events/{ticker}/candlesticks (daily, the last 7 days) for the week's volume
  Polymarket Gamma GET /events (open, top 1,000 by volume and top 500 by volume1wk) and /events/{id}
  Manifold GET /v0/search-markets and /v0/market/{id}
Writes into `--out`: questions.json (the proposed list, in questions.json's shape), summary.md (what changed and why,
in plain words, with the numbers behind each line) and proposal.json (every decision with its numbers, every match
with its reason and confidence). Exit 0 with or without changes; `changed` in proposal.json says which. Exit 6, with
nothing written, when the proposal fails `verify`: a kept question changed, a slug or venue id repeated, a field
missing.

The rules:
- Drop a question when none of its real-money venues is still open: every Kalshi market closed or settled, the
  Polymarket event closed. Manifold is play money and not on the board, so its market alone keeps nothing.
- Keep every other question as it is, ids and verdicts untouched. Volume never drops a question.
- Add at most ADD_MAX new questions a week, and never past LIST_MAX, from the open Kalshi and Polymarket events with
  the most money traded in the last 7 days that traded in the last 24 hours and stay open at least MIN_DAYS more.
  The week's figure per venue: Polymarket's event field `volume1wk` (dollars). Kalshi has no week field, so it is
  the sum of `volume_fp` (contracts, each paying $1) over the event's daily candlesticks for the last 7 days,
  fetched for the KALSHI_WEEK_SHORTLIST eligible events with the most `volume_24h_fp`; a Kalshi event outside that
  shortlist is not ranked unless it is the match of a Polymarket candidate. A question's figure is the sum over
  its matched real-money venues. Left out: single sports games (any sports event
  that is a game, a spread or a total, or that closes within SPORTS_MIN_DAYS), short-dated crypto (any crypto event
  closing within CRYPTO_MIN_DAYS), Kalshi's combos and mention markets, and any event a kept question covers
  (`covered_by_kept`): its own event, or the high-confidence match the rule writes for it on the other real-money
  venue. Resemblance alone covers nothing, so a second event on a kept question's venue is an ordinary candidate.
- Match a new question across venues by `compare` and `match_events`. Evidence: how much of the titles' weighted
  words the two share (rarer words weigh more) and, when both name three or more outcomes, the share of outcomes
  named on both. A candidate is refused outright when the two differ in year, month, country, league or the kind of
  thing asked (top 4 against winner, nominees against winner, net cuts against cuts, a conference against the title). High confidence: titles share
  0.6, or 0.25 with 60% of outcomes on both. Medium: titles share 0.45, or 0.35 with 40% of outcomes, or 0.6 with
  20%. A Manifold market that names no year against one that does is at most medium. Two near-equal candidates are
  no match unless their own titles share 0.8 (two listings of one question), when the busier is taken. Only a high
  match is written; a medium one is listed in the summary for a person. The venue that defines a new question gets
  "same"; a matched venue gets "close", or "partial" when one venue lists many outcomes and the other one. The rule
  never writes "same" for a matched venue: a person reads the rules and upgrades it in the pull request.
  `check_matches.py` scores this rule against the hand matches of 2026-12-09.
- A venue a person judged (any verdict, "different" included, or no market after looking) is never changed. A
  confident match for an empty venue of a kept question is listed in the summary as a suggestion, not written.
Standard library only: it runs on the agent computer before anything is installed.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

PKG = Path(__file__).resolve().parents[2]
LIST_MAX = 45
ADD_MAX = 5
MIN_DAYS = 14
SPORTS_MIN_DAYS = 30
CRYPTO_MIN_DAYS = 90
SHORTLIST = 80
KALSHI_WEEK_SHORTLIST = 60
MANIFOLD_MIN_TRADERS = 10
MANIFOLD_MIN_VOLUME = 1000
FIELDS = ["slug", "title", "category", "kalshi_event_ticker", "polymarket_event_id", "manifold_market_id",
          "match_kalshi", "match_polymarket", "match_manifold", "rules_note", "gdelt_query", "wikipedia_articles",
          "picked_on"]
VENUES = ("kalshi", "polymarket", "manifold")
ID_FIELD = {"kalshi": "kalshi_event_ticker", "polymarket": "polymarket_event_id", "manifold": "manifold_market_id"}
UA = "pm-weekly-pick/0.1 (community prediction-markets app; weekly list refresh)"
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
GAMMA = "https://gamma-api.polymarket.com"
MANIFOLD = "https://api.manifold.markets/v0"
MAIN_LIST = ("https://raw.githubusercontent.com/credibledata/community-apps/main/packages/prediction-markets/"
             "pipeline/daily/questions.json")
KALSHI_CLOSED = {"closed", "settled", "finalized", "determined"}


class Http:
    """GET with a minimum gap per host, gzip (Gamma serves large pages only compressed), backoff on 429 and 5xx, and
    an optional cache directory."""

    def __init__(self, cache: Path | None = None, gap: float = 1.0):
        self.cache, self.gap, self.last, self.calls = cache, gap, {}, 0

    def get(self, url: str, params: dict | None = None, ok404: bool = False):
        full = url + ("?" + urllib.parse.urlencode(params) if params else "")
        key = None
        if self.cache:
            key = self.cache / (re.sub(r"[^A-Za-z0-9]+", "_", full)[-180:] + ".json")
            if key.exists():
                return json.loads(key.read_text())
        host = urllib.parse.urlsplit(full).netloc
        delay = 2.0
        for attempt in range(6):
            wait = self.gap - (time.monotonic() - self.last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            self.last[host] = time.monotonic()
            self.calls += 1
            try:
                req = urllib.request.Request(full, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read()
                    body = json.loads(gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw)
                break
            except urllib.error.HTTPError as e:
                if e.code == 404 and ok404:
                    return None
                if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                    raise
            except (urllib.error.URLError, TimeoutError):
                if attempt == 5:
                    raise
            time.sleep(delay)
            delay *= 2
        if key:
            key.write_text(json.dumps(body))
        return body


def iso(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def fnum(x) -> float:
    try:
        return float(x or 0)
    except (TypeError, ValueError):
        return 0.0


# ---------- the current list ----------

def load_current(current: str | None) -> list[dict]:
    src = current or str(PKG / "pipeline/daily/questions.json")
    if src.startswith("https://"):
        with urllib.request.urlopen(urllib.request.Request(src, headers={"User-Agent": UA}), timeout=60) as r:
            rows = json.loads(r.read())
    else:
        rows = json.loads(Path(src).read_text())
    if not isinstance(rows, list) or not all(isinstance(r, dict) and r.get("slug") for r in rows):
        raise SystemExit(f"{src}: not a list of questions with a slug each")
    return rows


# ---------- events, one shape across venues ----------

def kalshi_event(e: dict) -> dict:
    ms = e.get("markets") or []
    closes = [iso(m.get("close_time")) for m in ms if m.get("close_time")]
    live = [m for m in ms if (m.get("status") or "active") not in KALSHI_CLOSED]
    labels = sorted(ms, key=lambda m: -fnum(m.get("last_price_dollars")))
    return dict(venue="kalshi", id=e["event_ticker"], title=e.get("title") or "", sub=e.get("sub_title") or "",
                category=e.get("category") or "", series=e.get("series_ticker") or "",
                n=len(ms), open=bool(live) if ms else None,
                close=max(closes) if closes else None,
                volume=sum(fnum(m.get("volume_fp") or m.get("volume")) for m in ms),
                volume_24h=sum(fnum(m.get("volume_24h_fp") or m.get("volume_24h")) for m in ms), volume_week=None,
                labels=[m.get("yes_sub_title") or m.get("title") or "" for m in labels[:15]],
                labels_all=[m.get("yes_sub_title") or m.get("title") or "" for m in ms],
                tags=[], url=f"https://kalshi.com/markets/{(e.get('series_ticker') or e['event_ticker'].split('-')[0]).lower()}")


def poly_event(e: dict) -> dict:
    ms = e.get("markets") or []

    def yes(m):
        try:
            return fnum(json.loads(m.get("outcomePrices") or "[]")[0])
        except (ValueError, IndexError, TypeError):
            return 0.0
    live = [m for m in ms if not m.get("closed")]
    labels = sorted(live or ms, key=lambda m: -yes(m))
    return dict(venue="polymarket", id=str(e["id"]), title=e.get("title") or "", sub="", category="",
                series=e.get("slug") or "", n=len(ms), open=not e.get("closed") and (bool(live) or not ms),
                close=iso(e.get("endDate")), volume=fnum(e.get("volume")), volume_24h=fnum(e.get("volume24hr")),
                volume_week=fnum(e.get("volume1wk")),
                labels=[m.get("groupItemTitle") or m.get("question") or "" for m in labels[:15]],
                labels_all=[m.get("groupItemTitle") or m.get("question") or "" for m in ms],
                tags=[t.get("slug") or "" for t in e.get("tags") or []], url=f"https://polymarket.com/event/{e.get('slug')}")


def manifold_market(m: dict, as_of: datetime | None = None) -> dict:
    at = (as_of or datetime.now(timezone.utc)).timestamp()
    closed = m.get("isResolved") or (m.get("closeTime") and m["closeTime"] / 1000 < at)
    return dict(venue="manifold", id=m["id"], title=m.get("question") or "", sub="", category="", series="",
                n=len(m.get("answers") or []) or 1, open=not closed,
                close=datetime.fromtimestamp(min(m["closeTime"] / 1000, 4e9), timezone.utc) if m.get("closeTime") else None,
                volume=fnum(m.get("volume")), volume_24h=fnum(m.get("volume24Hours")), volume_week=None,
                labels=[a.get("text") or "" for a in sorted(m.get("answers") or [], key=lambda a: -fnum(a.get("probability")))][:15],
                labels_all=[a.get("text") or "" for a in m.get("answers") or []],
                tags=[], url=m.get("url"), traders=m.get("uniqueBettorCount") or 0, outcome_type=m.get("outcomeType"))


def kalshi_pool(http: Http, now: datetime) -> list[dict]:
    out, cursor = [], None
    min_close = int((now + timedelta(days=MIN_DAYS)).timestamp())
    while True:
        params = {"status": "open", "with_nested_markets": "true", "limit": 200, "min_close_ts": min_close}
        if cursor:
            params["cursor"] = cursor
        r = http.get(f"{KALSHI}/events", params)
        out += [kalshi_event(e) for e in r.get("events") or []]
        cursor = r.get("cursor")
        if not cursor or not r.get("events"):
            return out


def poly_pool(http: Http) -> list[dict]:
    """The open events with the most money over their life (1,000) and over the last week (500), each once."""
    out = {}
    for order, top in (("volume", 1000), ("volume1wk", 500)):
        for off in range(0, top, 100):
            page = http.get(f"{GAMMA}/events", {"closed": "false", "active": "true", "order": order,
                                                "ascending": "false", "limit": 100, "offset": off})
            for e in page:
                out.setdefault(str(e["id"]), poly_event(e))
            if len(page) < 100:
                break
    return list(out.values())


def kalshi_week(http: Http, e: dict, now: datetime) -> float:
    """Kalshi's contracts traded in an event over the 7 days before `now`: the sum of `volume_fp` over its markets'
    daily candlesticks (GET /series/{series}/events/{ticker}/candlesticks, period_interval 1440). Kalshi reports no
    week figure of its own."""
    start = int((now - timedelta(days=7)).timestamp())
    r = http.get(f"{KALSHI}/series/{e['series']}/events/{e['id']}/candlesticks",
                 {"start_ts": start, "end_ts": int(now.timestamp()), "period_interval": 1440}, ok404=True) or {}
    return sum(fnum(c.get("volume_fp") or c.get("volume")) for market in r.get("market_candlesticks") or []
               for c in market or [] if (c.get("end_period_ts") or 0) > start)


# ---------- matching ----------

STOP = set("""a an the of in on by for to will be who what which how many much before after end at is are does do did and or
with next win wins won winner year yes no than more less this that it its from as get gets out new any one over under
above below between least most other others""".split())
SYN = {"presidential": "president", "presidency": "president", "nomination": "nominee", "nominated": "nominee",
       "democrats": "democratic", "democrat": "democratic", "dem": "democratic", "republicans": "republican",
       "gop": "republican", "rep": "republican", "fomc": "fed", "federal": "fed", "reserve": "", "rates": "rate",
       "cuts": "cut", "hikes": "hike", "elections": "election", "champions": "champion", "championship": "champion",
       "pm": "prime", "minister": "", "u": "", "s": "", "usa": "us", "america": "us", "united": "",
       "states": "", "invades": "invade", "invasion": "invade", "recessions": "recession", "jan": "january",
       "feb": "february", "mar": "march", "apr": "april", "jun": "june", "jul": "july", "aug": "august",
       "sep": "september", "sept": "september", "oct": "october", "nov": "november", "dec": "december",
       "btc": "bitcoin", "eth": "ethereum", "oscars": "oscar", "academy": "oscar", "awards": "award",
       "resigns": "out", "leave": "out", "leaves": "out", "removed": "out", "inflation": "cpi", "annual": "yoy",
       "basketball": "nba", "hockey": "nhl", "stanley": "nhl", "football": "nfl", "bowl": "nfl", "super": "",
       "baseball": "mlb", "pro": "", "impeached": "impeach", "impeachment": "impeach", "acquires": "acquire",
       "acquired": "acquire", "ncaa": "college", "ncaaf": "college"}
MONTHS = {"january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december"}
COUNTRIES = {"japan", "china", "chinese", "uk", "britain", "british", "canada", "canadian", "germany", "german",
             "france", "french", "india", "israel", "russia", "ukraine", "iran", "mexico", "brazil", "venezuela",
             "taiwan", "korea", "eu", "europe", "european", "australia", "argentina", "turkey", "italy", "spain",
             "poland", "colombia", "chile", "peru", "hungary", "romania", "netherlands", "portugal", "denmark",
             "greenland", "cuba", "syria", "gaza", "lebanon", "egypt", "nigeria", "south", "africa", "philippines"}
LEAGUES = {"nba", "nfl", "nhl", "mlb", "epl", "ucl", "wnba", "ncaa", "college", "mls", "f1", "ufc", "pga"}
ASKS = {"top", "finishers", "relegated", "relegation", "playoffs", "make", "qualify", "advance", "phase", "nominees",
        "candidate", "arrested", "arrest", "successor", "visit", "vote", "votes", "named", "score", "bills", "dissent",
        "seats", "margin", "turnout", "approval", "net", "month", "revived", "mention", "say", "says", "tweet",
        "rank", "ranking", "count", "medal", "medals", "mvp", "rookie", "coach", "draft", "seed", "division",
        "conference", "group", "stage", "round", "quarterfinal", "semifinal", "nominated", "nominee", "nfc", "afc",
        "vp", "vice", "qualifiers", "east", "west", "north", "central"}
GENERIC_LABEL = {"bps", "cut", "hike", "change", "decrease", "increase", "higher", "lower", "rise", "fall", "none",
                 "percent", "price", "points", "times", "cent", "cents", "hold", "unchanged", "basis", "emergency",
                 "inter", "meeting", "yes", "party"}
PLACEHOLDER = re.compile(r"^(film|team|game|party|person|player|candidate|company|country|option|other|answer|"
                         r"movie|club|nominee|driver)\s+[a-z]{1,2}$|^other$", re.I)


def tokens(text: str) -> list[str]:
    text = text.lower().replace("u.s.", "us").replace("'s", "")
    out = []
    for w in re.findall(r"[a-z]+|\d+", text):
        w = SYN.get(w, w)
        if w and w not in STOP and not re.fullmatch(r"20[2-3]\d", w):
            out.append(w)
    return out


def text_of(ev: dict) -> str:
    return f"{ev['title']} {ev['sub']}"


def years_of(ev: dict) -> set:
    """Years in the title, the subtitle and every outcome label: a ladder names its dates in its labels."""
    text = " ".join([text_of(ev), *ev.get("labels_all", ev["labels"])])
    seasons = {"20" + m for m in re.findall(r"\b20[2-3]\d\s*[-\u2013/]\s*([2-3]\d)\b", text)}
    return set(re.findall(r"\b(20[2-3]\d)\b", text)) | seasons


def clean_labels(labels: list[str]) -> list[set]:
    """Each outcome label's name words: no placeholders, numbers, months or filler."""
    out = []
    for x in labels:
        if not x or PLACEHOLDER.match(x.strip()):
            continue
        t = {w for w in tokens(x) if len(w) >= 3 and not w.isdigit() and w not in MONTHS and w not in GENERIC_LABEL}
        if t:
            out.append(t)
    return out


class Idf:
    def __init__(self, events: list[dict]):
        df = Counter()
        for e in events:
            df.update(set(tokens(text_of(e))))
        self.n, self.df = max(len(events), 1), df

    def w(self, t: str) -> float:
        return math.log((self.n + 1) / (self.df.get(t, 0) + 1)) + 1


def dice(a: set, b: set, idf: Idf) -> float:
    sa, sb = sum(idf.w(t) for t in a), sum(idf.w(t) for t in b)
    return 2 * sum(idf.w(t) for t in a & b) / (sa + sb) if sa + sb else 0.0


def label_overlap(a: list[str], b: list[str]) -> float | None:
    """Of the shorter outcome list, the share of outcomes that share a name word with an outcome on the other side.
    None unless both sides name at least three outcomes."""
    ta, tb = clean_labels(a), clean_labels(b)
    if len(ta) < 3 or len(tb) < 3:
        return None
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    words = set().union(*big)
    return sum(1 for s in small if s & words) / len(small)


def compare(a: dict, b: dict, idf: Idf) -> dict:
    """The evidence that events a and b, on two venues, are one question, and the confidence it gives."""
    ta, tb = set(tokens(text_of(a))), set(tokens(text_of(b)))
    sim = dice(ta, tb, idf)
    conflict = []
    ya, yb = years_of(a), years_of(b)
    if ya and yb and not ya & yb:
        conflict.append(f"years differ ({'/'.join(sorted(ya))} against {'/'.join(sorted(yb))})")
    ma, mb = ta & MONTHS, tb & MONTHS
    if ma and mb and not ma & mb:
        conflict.append(f"months differ ({'/'.join(sorted(ma))} against {'/'.join(sorted(mb))})")
    if (ta ^ tb) & COUNTRIES:
        conflict.append(f"only one names {', '.join(sorted((ta ^ tb) & COUNTRIES))}")
    asks = (ta ^ tb) & ASKS
    if asks:
        conflict.append(f"they ask different things ({', '.join(sorted(asks))} on one side only)")
    la, lb = ta & LEAGUES, tb & LEAGUES
    if la and lb and la != lb:
        conflict.append(f"leagues differ ({'/'.join(sorted(la))} against {'/'.join(sorted(lb))})")
    ov = label_overlap(a.get("labels_all", a["labels"]), b.get("labels_all", b["labels"]))
    conf = None
    if conflict:
        pass
    elif ov is not None:
        if ov >= 0.6 and sim >= 0.25:
            conf = "high"
        elif ov >= 0.4 and sim >= 0.35 or ov >= 0.2 and sim >= 0.6:
            conf = "medium"
    elif sim >= 0.6:
        conf = "high"
    elif sim >= 0.45:
        conf = "medium"
    reason = [f"titles share {sim:.2f} of their weighted words ({', '.join(sorted(ta & tb)) or 'none'})"]
    if ov is not None:
        reason.append(f"{ov:.0%} of outcomes named on both")
    reason += conflict
    if conf == "high" and b["venue"] == "manifold" and bool(ya) != bool(yb):
        conf = "medium"
        reason.append("a year on one side only")
    return dict(id=b["id"], title=b["title"], score=round(sim + 0.5 * (ov or 0), 3), sim=round(sim, 3), overlap=ov,
                conflict=bool(conflict),
                volume=b["volume"], traders=b.get("traders"), confidence=conf,
                verdict="partial" if (a["n"] >= 3) != (b["n"] >= 3) else "close", reason="; ".join(reason))


def match_events(a: dict, pool: list[dict], idf: Idf, index: dict | None = None) -> dict:
    """The best match for a in pool, or why there is none. Conservative: a candidate with a conflict is no candidate;
    a weak best is no match; two near-equal candidates are no match unless they are two listings of one question
    (titles sharing 0.8 or more), when the one with more traders, or more money, is taken."""
    ta = set(tokens(text_of(a)))
    if index is not None:
        rare = sorted(ta, key=lambda t: -idf.w(t))[:4]
        pool = [pool[i] for i in {i for t in rare for i in index.get(t, ())}]
    scored = [compare(a, b, idf) for b in pool if b["id"] != a["id"]]
    scored = sorted((c for c in scored if c["sim"] >= 0.2 and not c["conflict"]),
                    key=lambda c: -c["score"])[:5]
    if not scored:
        return dict(match=None, why="no event there shares enough of the title without a conflict of year, month, "
                                    "place or league", candidates=[])
    best = scored[0]
    if not best["confidence"]:
        return dict(match=None, why=f"best candidate too weak: {best['title']!r}, {best['reason']}", candidates=scored)
    rival = next((c for c in scored[1:] if c["confidence"] and best["score"] - c["score"] < 0.1), None)
    if rival:
        if dice(set(tokens(best["title"])), set(tokens(rival["title"])), idf) < 0.8:
            return dict(match=None, why=f"two candidates too close to call: {best['title']!r} and {rival['title']!r}",
                        candidates=scored)
        size = (lambda c: (c["traders"] or 0, c["volume"]))
        best = max((best, rival), key=size)
        best = dict(best, reason=best["reason"] + "; the busier of two listings of one question")
    return dict(match=best, why=best["reason"], candidates=scored)


def build_index(pool: list[dict]) -> dict:
    index: dict[str, list[int]] = {}
    for i, e in enumerate(pool):
        for t in set(tokens(text_of(e))):
            index.setdefault(t, []).append(i)
    return index


def manifold_candidates(http: Http, a: dict, idf: Idf, as_of: datetime, filt: str = "open") -> list[dict]:
    """Manifold markets found by searching the anchor's rarest words, with and without its year, that have at least
    the floor of traders and play money, were open at `as_of`, with answers for multiple-choice ones."""
    words = sorted(set(tokens(text_of(a))), key=lambda t: -idf.w(t))
    year = sorted(set(re.findall(r"\b(20[2-3]\d)\b", text_of(a))))
    terms = [" ".join(words[:3] + year[-1:]), " ".join(words[:2] + year[-1:]), " ".join(words[:3])]
    seen, out = set(), []
    for term in dict.fromkeys(t for t in terms if t.strip()):
        for m in http.get(f"{MANIFOLD}/search-markets", {"term": term, "filter": filt, "sort": "score",
                                                         "limit": 20}) or []:
            if m["id"] in seen or (m.get("uniqueBettorCount") or 0) < MANIFOLD_MIN_TRADERS \
                    or fnum(m.get("volume")) < MANIFOLD_MIN_VOLUME \
                    or (m.get("closeTime") and m["closeTime"] / 1000 < as_of.timestamp()):
                continue
            seen.add(m["id"])
            out.append(m)
    full = []
    for m in out:
        if m.get("outcomeType") == "MULTIPLE_CHOICE":
            m = http.get(f"{MANIFOLD}/market/{m['id']}", ok404=True) or m
        full.append(manifold_market(m, as_of))
    return full


# ---------- the pick ----------

def covered_by_kept(kept_events: list, pools: dict, idf: Idf) -> dict:
    """The events a kept question already covers, {(venue, id): (slug, why)}: its own event on each venue, and on
    each other real-money venue the match the rule would write for it (high confidence, from `match_events` over that
    venue's pool). Nothing else: an event that only resembles a kept one, such as a second event on the same venue,
    is an ordinary candidate."""
    out = {}
    for slug, ke in kept_events:
        out.setdefault((ke["venue"], ke["id"]), (slug, "its own event"))
        for v, (pool, idx) in pools.items():
            if v == ke["venue"]:
                continue
            m = match_events(ke, pool, idf, idx)
            if m["match"] and m["match"]["confidence"] == "high":
                out.setdefault((v, m["match"]["id"]), (slug, m["match"]["reason"]))
    return out


def left_out_kind(e: dict, now: datetime) -> str | None:
    """Why an event is never a tracked question, whatever its money: a combo, a mention market, a single sports game,
    short-dated crypto."""
    days = (e["close"] - now).days if e["close"] else None
    cat = (e["category"] or "").lower()
    tags = set(e["tags"])
    sports = cat == "sports" or "sports" in tags
    crypto = cat == "crypto" or "crypto" in tags or "crypto-prices" in tags
    if e["venue"] == "kalshi" and (e["series"].startswith("KXMVE") or cat == "mentions"):
        return "a combo or a mention market"
    if "mention-markets" in tags or "mentions" in tags:
        return "a mention market"
    if sports and (days is not None and days < SPORTS_MIN_DAYS or "games" in tags
                   or re.search(r"GAME|SPREAD|TOTAL|MATCH", e["series"].upper())
                   or re.search(r"\b(vs\.?|v\.?)\s", e["title"]) or re.search(r"\b[A-Z][\w.]* at [A-Z]", e["title"])):
        return "a single sports game"
    if crypto and days is not None and days < CRYPTO_MIN_DAYS:
        return f"short-dated crypto (closes within {CRYPTO_MIN_DAYS} days)"
    return None


def excluded(e: dict, now: datetime) -> str | None:
    """Why an open event cannot be added this week, or None."""
    if e["open"] is False:
        return "closed"
    kind = left_out_kind(e, now)
    if kind:
        return kind
    days = (e["close"] - now).days if e["close"] else None
    if days is not None and days < MIN_DAYS:
        return f"closes within {MIN_DAYS} days"
    if e["volume_24h"] <= 0:
        return "no trades in the last 24 hours"
    return None


def target_pool(pool: list[dict], now: datetime) -> list[dict]:
    """The events a match may name: open, and not a kind that is never tracked."""
    return [e for e in pool if e["open"] is not False and not left_out_kind(e, now)]


CATEGORY_WORDS = [
    ("fed", r"\bfed\b|fomc|federal reserve|rate cut|rate hike|interest rate"),
    ("crypto", r"bitcoin|ethereum|crypto|solana|\bbtc\b|\beth\b"),
    ("weather_climate", r"hurricane|temperature|hottest|climate|snow|weather"),
    ("economy", r"recession|inflation|\bcpi\b|gdp|unemployment|jobs report|payroll|tariff"),
    ("markets_finance", r"s&p|nasdaq|\boil\b|crude|gold|stock|ipo|market cap|treasury"),
    ("science_tech", r"\bai\b|openai|anthropic|spacex|nasa|virus|pandemic|outbreak|launch"),
]


def category_for(e: dict) -> str:
    text = f"{e['title']} {e['sub']}".lower()
    cat = (e["category"] or "").lower()
    tags = set(e["tags"])
    if cat == "sports" or "sports" in tags:
        return "sports"
    for name, pat in CATEGORY_WORDS:
        if re.search(pat, text):
            return name
    if cat in ("entertainment",) or tags & {"pop-culture", "culture", "movies", "music", "awards"}:
        return "culture"
    if cat in ("science and technology", "ai", "health") or tags & {"tech", "science", "ai"}:
        return "science_tech"
    if cat == "world" or tags & {"world", "geopolitics", "world-elections", "middle-east", "ukraine", "china"}:
        return "world"
    if cat == "elections" or "elections" in tags:
        return "elections_us"
    if cat in ("financials", "companies", "commodities") or tags & {"finance", "business", "stocks"}:
        return "markets_finance"
    if cat == "economics" or "economy" in tags:
        return "economy"
    return "politics_us"


def slug_for(title: str, taken: set) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", title.lower().replace("u.s.", "us")) if w not in STOP][:5]
    base = "-".join(words)[:48].strip("-") or "question"
    slug, i = base, 2
    while slug in taken:
        slug, i = f"{base}-{i}", i + 1
    return slug


def status_of(http: Http, q: dict) -> dict:
    """Each listed venue's state now: open or not, and its volume."""
    out = {}
    if q.get("kalshi_event_ticker"):
        r = http.get(f"{KALSHI}/events/{q['kalshi_event_ticker']}", {"with_nested_markets": "true"}, ok404=True)
        if r is None:
            out["kalshi"] = dict(open=None, missing=True)
        else:
            ev = dict(r.get("event") or r)
            ev.setdefault("markets", r.get("markets") or [])
            out["kalshi"] = kalshi_event(ev)
    if q.get("polymarket_event_id"):
        r = http.get(f"{GAMMA}/events/{q['polymarket_event_id']}", ok404=True)
        out["polymarket"] = poly_event(r) if r else dict(open=None, missing=True)
    if q.get("manifold_market_id"):
        r = http.get(f"{MANIFOLD}/market/{q['manifold_market_id']}", ok404=True)
        out["manifold"] = manifold_market(r) if r else dict(open=None, missing=True)
    return out


def money(x: float) -> str:
    return f"${x / 1e6:,.1f}M" if x >= 1e6 else f"${x / 1e3:,.0f}k"


def pick(current: list[dict], http: Http, now: datetime, log=print) -> dict:
    today = now.date().isoformat()
    log(f"status of the {len(current)} questions on the list")
    kept, dropped, kept_events = [], [], []
    for q in current:
        st = status_of(http, q)
        real = {v: s for v, s in st.items() if v != "manifold"}
        still = [v for v, s in real.items() if s.get("open") is not False]
        vol = sum(s.get("volume", 0) for s in real.values())
        v24 = sum(s.get("volume_24h", 0) for s in real.values())
        row = dict(slug=q["slug"], title=q["title"], venues={v: dict(open=s.get("open"), volume=s.get("volume"),
                                                                       volume_24h=s.get("volume_24h"),
                                                                       missing=s.get("missing", False))
                                                            for v, s in st.items()},
                   volume=vol, volume_24h=v24)
        if real and not still:
            row["why"] = "every real-money venue that lists it has closed or settled (" + \
                ", ".join(f"{v} closed" for v in real) + ")"
            dropped.append(row)
        else:
            row["why"] = "open on " + ", ".join(still) + (
                "; " + ", ".join(f"{v} closed" for v in real if v not in still) if len(still) < len(real) else "")
            kept.append(row)
            kept_events += [(q["slug"], s) for v, s in real.items() if s.get("venue")]
    kept_slugs = {r["slug"] for r in kept}
    kept_q = [q for q in current if q["slug"] in kept_slugs]
    listed = {v: {str(q.get(ID_FIELD[v])) for q in current if q.get(ID_FIELD[v])} for v in VENUES}

    log("open events on Kalshi and Polymarket")
    kp, pp = kalshi_pool(http, now), poly_pool(http)
    idf = Idf(kp + pp)
    tk, tp = target_pool(kp, now), target_pool(pp, now)
    kidx, pidx = build_index(tk), build_index(tp)
    log(f"  {len(kp)} Kalshi events closing {MIN_DAYS}+ days out, {len(pp)} Polymarket events")

    left_out = Counter()
    eligible = []
    for e in kp + pp:
        if e["id"] in listed[e["venue"]]:
            continue
        why = excluded(e, now)
        if why:
            left_out[why] += 1
            continue
        eligible.append(e)
    kal = sorted((e for e in eligible if e["venue"] == "kalshi"), key=lambda e: -e["volume_24h"])[:KALSHI_WEEK_SHORTLIST]
    log(f"  a week of Kalshi candlesticks for the {len(kal)} eligible events busiest in the last 24 hours")
    for e in kal:
        e["volume_week"] = kalshi_week(http, e, now)
    ranked = [e for e in eligible if e["volume_week"] is not None]
    ranked.sort(key=lambda e: -e["volume_week"])
    short = ranked[:SHORTLIST]

    covered = covered_by_kept(kept_events, {"kalshi": (tk, kidx), "polymarket": (tp, pidx)}, idf)
    groups, used, already, examined = [], set(), [], []
    for e in short:
        if (e["venue"], e["id"]) in used:
            continue
        other_pool, other_idx = (tp, pidx) if e["venue"] == "kalshi" else (tk, kidx)
        other = "polymarket" if e["venue"] == "kalshi" else "kalshi"
        if (e["venue"], e["id"]) in covered:
            slug, why = covered[(e["venue"], e["id"])]
            already.append(dict(venue=e["venue"], id=e["id"], title=e["title"], volume=e["volume_week"],
                                slug=slug, reason=why))
            used.add((e["venue"], e["id"]))
            continue
        m = match_events(e, other_pool, idf, other_idx)
        partner, possible = None, None
        if m["match"] and m["match"]["id"] in listed[other]:
            why = f"its best match {m['match']['title']!r} is already on the list"
        elif m["match"] and m["match"]["confidence"] == "high":
            partner, why = next(x for x in other_pool if x["id"] == m["match"]["id"]), None
            if partner["volume_week"] is None:
                partner["volume_week"] = kalshi_week(http, partner, now)
        elif m["match"]:
            possible, why = m["match"], "no high-confidence match"
        else:
            why = m["why"]
        g = dict(anchor=e, partner=partner, partner_match=m if partner else None, possible=possible, partner_why=why,
                 volume=e["volume_week"] + (partner["volume_week"] if partner else 0))
        used.add((e["venue"], e["id"]))
        if partner:
            used.add((partner["venue"], partner["id"]))
        groups.append(g)
        examined.append(e["id"])
    groups.sort(key=lambda g: -g["volume"])
    room = max(0, min(ADD_MAX, LIST_MAX - len(kept_q)))
    chosen, passed = groups[:room], groups[room:room + 10]

    log(f"  {len(groups)} candidate questions; room for {room}; matching Manifold for those added")
    taken = {q["slug"] for q in current}
    added = []
    for g in chosen:
        a, p = g["anchor"], g["partner"]
        k_ev = a if a["venue"] == "kalshi" else p
        p_ev = a if a["venue"] == "polymarket" else p
        mm = match_events(a, manifold_candidates(http, a, idf, now), idf)
        if mm["match"] and mm["match"]["confidence"] != "high":
            mm = dict(mm, possible=mm["match"], match=None, why="no high-confidence match")
        title = re.sub(r"\?$", "", a["title"]).strip()
        slug = slug_for(title, taken)
        taken.add(slug)
        verdict = {a["venue"]: "same"}
        if p:
            verdict[p["venue"]] = g["partner_match"]["match"]["verdict"]
        if mm["match"]:
            verdict["manifold"] = mm["match"]["verdict"]
        notes = [f"Picked by rule on {today} from {a['venue'].capitalize()}'s event, the venue whose terms define it."]
        if p:
            mt = g["partner_match"]["match"]
            notes.append(f"{p['venue'].capitalize()} matched by rule ({mt['confidence']} confidence): {mt['reason']}.")
        if mm["match"]:
            notes.append(f"Manifold matched by rule ({mm['match']['confidence']} confidence): {mm['match']['reason']}.")
        notes.append("Rules not read by a person yet.")
        words = sorted(set(tokens(a["title"] + " " + a["sub"])), key=lambda t: -idf.w(t))[:3]
        q = dict(slug=slug, title=title, category=category_for(a),
                 kalshi_event_ticker=k_ev["id"] if k_ev else None, polymarket_event_id=p_ev["id"] if p_ev else None,
                 manifold_market_id=mm["match"]["id"] if mm["match"] else None,
                 match_kalshi=verdict.get("kalshi"), match_polymarket=verdict.get("polymarket"),
                 match_manifold=verdict.get("manifold"), rules_note=" ".join(notes),
                 gdelt_query=" ".join(words), wikipedia_articles=[], picked_on=today)
        added.append(dict(question=q, volume=g["volume"], anchor=a, partner=p,
                          partner_match=g["partner_match"]["match"] if p else None, partner_why=g["partner_why"],
                          possible=g["possible"], manifold=mm))

    log("suggestions for empty venues of kept questions")
    suggestions = []
    for q in kept_q:
        anchor = next((e for s, e in kept_events if s == q["slug"]), None)
        if not anchor:
            continue
        for v, pool, idx in (("kalshi", tk, kidx), ("polymarket", tp, pidx)):
            if q.get(ID_FIELD[v]) or q.get(f"match_{v}") or v == anchor["venue"]:
                continue
            m = match_events(anchor, pool, idf, idx)
            if m["match"] and m["match"]["confidence"] == "high" and m["match"]["id"] not in listed[v]:
                suggestions.append(dict(slug=q["slug"], venue=v, id=m["match"]["id"], title=m["match"]["title"],
                                        reason=m["match"]["reason"]))

    proposed = [{f: q.get(f) for f in FIELDS} for q in kept_q] + [{f: a["question"][f] for f in FIELDS} for a in added]
    return dict(as_of=now.isoformat(timespec="seconds"), changed=bool(dropped or added), rules=dict(
        LIST_MAX=LIST_MAX, ADD_MAX=ADD_MAX, MIN_DAYS=MIN_DAYS, SPORTS_MIN_DAYS=SPORTS_MIN_DAYS,
        CRYPTO_MIN_DAYS=CRYPTO_MIN_DAYS), kept=kept, dropped=dropped, added=added, passed=passed, already=already,
        suggestions=suggestions, left_out=dict(left_out), pools=dict(kalshi=len(kp), polymarket=len(pp)),
        calls=http.calls, proposed=proposed)


def summary_md(r: dict) -> str:
    L = [f"# Weekly pick, {r['as_of'][:10]}", ""]
    n0 = len(r["kept"]) + len(r["dropped"])
    n1 = len(r["proposed"])
    L.append(f"{n0} questions on the list; {len(r['dropped'])} dropped, {len(r['added'])} added, {n1} proposed. "
             f"Read {r['pools']['kalshi']:,} open Kalshi events (closing {r['rules']['MIN_DAYS']}+ days out) and the "
             f"{r['pools']['polymarket']:,} open Polymarket events with the most money traded.")
    L += ["", "## Dropped", ""]
    if not r["dropped"]:
        L.append("None: every question is still open on at least one real-money venue.")
    for d in r["dropped"]:
        L.append(f"- **{d['title']}** (`{d['slug']}`): {d['why']}.")
    L += ["", "## Added", ""]
    if not r["added"]:
        L.append("None.")
    for a in r["added"]:
        q, an, p = a["question"], a["anchor"], a["partner"]
        L.append(f"- **{q['title']}** (`{q['slug']}`, {q['category']}): {money(a['volume'])} traded in the last 7 days "
                 f"({an['venue'].capitalize()} {money(an['volume_week'])}, {money(an['volume'])} over its life"
                 + (f"; {p['venue'].capitalize()} {money(p['volume_week'])}, {money(p['volume'])} over its life"
                    if p else "") + "), closes "
                 f"{an['close'].date().isoformat() if an['close'] else 'unknown'}. Defined by {an['venue'].capitalize()}'s "
                 f"event `{an['id']}`.")
        if p:
            m = a["partner_match"]
            L.append(f"  - {p['venue'].capitalize()} `{p['id']}` {p['title']!r}: \"{m['verdict']}\", {m['confidence']} "
                     f"confidence: {m['reason']}.")
        else:
            other = "Polymarket" if an["venue"] == "kalshi" else "Kalshi"
            L.append(f"  - {other}: no match written. {a['partner_why']}.")
            if a["possible"]:
                c = a["possible"]
                L.append(f"    Possible, for a person to read: `{c['id']}` {c['title']!r}, {c['reason']}.")
        mm = a["manifold"]
        if mm["match"]:
            L.append(f"  - Manifold `{mm['match']['id']}` {mm['match']['title']!r}: \"{mm['match']['verdict']}\", "
                     f"{mm['match']['confidence']} confidence: {mm['match']['reason']}.")
        else:
            L.append(f"  - Manifold: no match written. {mm['why']}.")
            if mm.get("possible"):
                c = mm["possible"]
                L.append(f"    Possible, for a person to read: `{c['id']}` {c['title']!r}, {c['reason']}.")
        L.append("  - To do before merging: read each venue's rules and set the verdicts (the rule never writes "
                 "\"same\" for a matched venue), reword the title if needed, check the category and the GDELT "
                 "query, and add Wikipedia articles.")
    L += ["", "## Kept", ""]
    for k in r["kept"]:
        L.append(f"- {k['title']} (`{k['slug']}`): {k['why']}; {money(k['volume'])} traded, "
                 f"{money(k['volume_24h'])} in the last 24 hours.")
    if r["passed"]:
        L += ["", "## Next in line, not added", "",
              f"The list holds at most {r['rules']['LIST_MAX']} and takes at most {r['rules']['ADD_MAX']} new a week."]
        for g in r["passed"]:
            a = g["anchor"]
            L.append(f"- {a['title']} ({a['venue'].capitalize()} `{a['id']}`): {money(g['volume'])} traded in the last 7 days.")
    if r["already"]:
        L += ["", "## Big events already covered", ""]
        for x in r["already"]:
            L.append(f"- {x['venue'].capitalize()} `{x['id']}` {x['title']!r} ({money(x['volume'])} in the last 7 days) matches "
                     f"`{x['slug']}`, the match the rule writes for it: {x['reason']}. Not added.")
    if r["suggestions"]:
        L += ["", "## Suggested, not applied", "",
              "A kept question has no market here, as a person judged; the rule found a confident candidate. "
              "Add it by hand if the rules agree."]
        for s in r["suggestions"]:
            L.append(f"- `{s['slug']}`: {s['venue'].capitalize()} `{s['id']}` {s['title']!r}: {s['reason']}.")
    L += ["", "## Left out", ""]
    for why, n in sorted(r["left_out"].items(), key=lambda x: -x[1]):
        L.append(f"- {n:,} events: {why}.")
    return "\n".join(L) + "\n"


def verify(current: list[dict], proposed: list[dict]) -> list[str]:
    """Why the proposal must not be written: a kept question whose fields moved, a repeated slug or id, a missing field."""
    problems = []
    before = {q["slug"]: q for q in current}
    slugs = Counter(q.get("slug") for q in proposed)
    problems += [f"slug {s!r} appears {n} times" for s, n in slugs.items() if n > 1]
    for v in VENUES:
        ids = Counter(str(q[ID_FIELD[v]]) for q in proposed if q.get(ID_FIELD[v]))
        problems += [f"{v} id {i} appears on {n} questions" for i, n in ids.items() if n > 1]
    for q in proposed:
        missing = [f for f in FIELDS if f not in q]
        if missing:
            problems.append(f"{q.get('slug')}: missing {', '.join(missing)}")
        old = before.get(q.get("slug"))
        if old is not None:
            moved = [f for f in FIELDS if f in old and old[f] != q.get(f)]
            if moved:
                problems.append(f"{q['slug']}: a kept question's {', '.join(moved)} changed")
    return problems


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--current", help="questions.json, a path or an https URL (default: this package's)")
    ap.add_argument("--from-main", action="store_true", help="read the list on the repository's main branch")
    ap.add_argument("--cache", help="keep API answers here and reuse them")
    ap.add_argument("--today", help="YYYY-MM-DD, for a rerun; default now, UTC")
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cache = Path(a.cache) if a.cache else None
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc) if not a.today else datetime.fromisoformat(a.today).replace(tzinfo=timezone.utc)
    t0 = time.monotonic()
    current = load_current(MAIN_LIST if a.from_main else a.current)
    r = pick(current, Http(cache), now, log=lambda s: print(s, flush=True))
    problems = verify(current, r["proposed"])
    if problems:
        print("the proposal failed its check, nothing written:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 6
    (out / "questions.json").write_text(json.dumps(r["proposed"], indent=1, ensure_ascii=False) + "\n")
    (out / "summary.md").write_text(summary_md(r))
    (out / "proposal.json").write_text(json.dumps({k: v for k, v in r.items() if k != "proposed"}, indent=1,
                                                  default=str, ensure_ascii=False))
    print(f"done in {time.monotonic() - t0:.0f}s, {r['calls']} API calls: {len(r['dropped'])} dropped, "
          f"{len(r['added'])} added, {len(r['proposed'])} proposed; changed={r['changed']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
