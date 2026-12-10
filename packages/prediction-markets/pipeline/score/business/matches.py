"""pm_matches: equivalent contracts across Kalshi and Polymarket, matched by meaning and settlement rule.

Events are paired by family (below), then markets inside a pair by what they pay on, never by wording alone:
- fed: Kalshi KXFEDDECISION/FEDDECISION and Polymarket "Fed decision" events, paired by FOMC meeting (pm_fomc);
  outcomes by the size and direction of the move.
- cpi: Kalshi KXCPIYOY/KXCPI thresholds ("above X") against Polymarket's one-decimal brackets. Only the open tail
  brackets are the same contract ("4.4% or more" = "above 4.3%"; "3.3% or less" = No on "above 3.3%").
- midterm: 2026 Senate, House and governor races (pm_midterms_2026 gives both venues' events); by party.
- control, pres_2024: House and Senate control 2026; 2024 president and popular vote; by party.
- sports: season champions, conference champions, the Super Bowl, the Masters, MVPs; by team or player name.
- tracked: the 43 questions in pm_tracked_questions where both venues list one; by name or threshold.
- culture: the Super Bowl LX halftime performers (the Cardi B case).
Each match carries `quality` (same: both settle on the same fact, deadline and source in every ordinary case;
close: a stated rule difference can split them), `kalshi_side` (yes: Kalshi Yes pays when Polymarket's first
outcome pays; no: Kalshi No does), the rule note, and both settlements. Hand-check verdicts from
pipeline/score/business/handcheck.txt override the family default.
"""
import csv
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import WORK, connect, t, write

HANDCHECK = Path(__file__).with_name("handcheck.txt")

# (family, kalshi event, polymarket event, quality, note)
EVENT_PAIRS = [
    ("pres_2024", "PRES-2024", "903193", "close",
     "Kalshi pays on the party's candidate being inaugurated (Trump or another Republican); Polymarket on the named person winning the election."),
    ("pres_2024", "POPVOTE-24", "903216", "close",
     "Kalshi pays on the party winning the popular vote; Polymarket on the named person."),
    ("control", "CONTROLH-2026", "32225", "same", None),
    ("control", "CONTROLS-2026", "32224", "same", None),
    ("shutdown", "KXGOVSHUT-26JAN31", "80505", "close",
     "Both ask whether the federal government is shut down on Saturday 31 January 2026; wording of what counts as a shutdown differs."),
    ("sports", "KXSB-25", "11439", "same", None),
    ("sports", "KXSB-26", "23656", "same", None),
    ("sports", "KXNFLAFCCHAMP-25", "23658", "same", None),
    ("sports", "KXNFLNFCCHAMP-25", "23657", "same", None),
    ("sports", "KXNFLMVP-26", "33682", "same", None),
    ("sports", "KXNBA-25", "12815", "same", None),
    ("sports", "KXNBA-26", "27830", "same", None),
    ("sports", "KXNHL-25", "13241", "same", None),
    ("sports", "KXNHL-26", "27829", "same", None),
    ("sports", "KXMLB-25", "19699", "same", None),
    ("sports", "KXMLB-26", "179312", "same", None),
    ("sports", "KXNCAAF-26", "30611", "same", None),
    ("sports", "KXMARMAD-25", "17242", "same", None),
    ("sports", "KXMARMAD-26", "69987", "same", None),
    ("sports", "KXMASTERS-25", "19717", "same", None),
    ("sports", "KXPGATOUR-MAST26", "34436", "same", None),
    ("sports", "KXPREMIERLEAGUE-26", "33507", "same", None),
    ("sports", "KXUCL-26", "33506", "same", None),
    ("sports", "KXMENWORLDCUP-26", "30615", "same", None),
    ("culture", "KXPERFORMSUPERBOWLB-26", "28829", "close",
     "Kalshi pays if the artist performs, or is announced to perform, at the Super Bowl; Polymarket only if the artist performs live during the halftime show."),
]

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTH_NAMES = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
               "November", "December"]


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"\(fl\)", " florida ", s)
    s = re.sub(r"\b(st)\b\.?", "state", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    s = re.sub(r"\b(the|fc|cf|afc|sc)\b", " ", s)
    return " ".join(s.split())


def name_match(k, p):
    """Kalshi label k against Polymarket label p, both normalised. Kalshi writes 'Los Angeles D' for the Dodgers."""
    if not k or not p:
        return False
    if k == p:
        return True
    kw, pw = k.split(), p.split()
    if len(kw) >= 2 and len(kw[-1]) == 1:  # city plus a team initial
        city = kw[:-1]
        return pw[:len(city)] == city and len(pw) > len(city) and pw[len(city)][0] == kw[-1]
    # one is the other plus more words (Seattle / Seattle Seahawks; Ohio State / Ohio State Buckeyes)
    short, long_ = (kw, pw) if len(kw) <= len(pw) else (pw, kw)
    return long_[:len(short)] == short and len(short) >= 1 and not (len(short) == 1 and len(short[0]) <= 3)


def pair_by_name(kms, pms):
    """Unique one-to-one name matches. kms/pms: lists of dicts with 'label'."""
    out = []
    for k in kms:
        kn = norm(k["outcome_label"])
        cands = [p for p in pms if name_match(kn, norm(p["outcome_label"]))]
        if len(cands) != 1:
            continue
        p = cands[0]
        back = [k2 for k2 in kms if name_match(norm(k2["outcome_label"]), norm(p["outcome_label"]))]
        if len(back) == 1:
            out.append((k, p, "yes"))
    return out


def party_of(label, question):
    s = f"{label or ''} {question or ''}"
    if re.search(r"\(D\)|Democrat", s):
        return "D"
    if re.search(r"\(R\)|Republican", s):
        return "R"
    return None


def pair_by_party(kms, pms):
    out = []
    for k in kms:
        kp = k["market_id"].rsplit("-", 1)[-1]
        if kp not in ("D", "R"):
            kp = party_of(k["outcome_label"], k["question"])
        cands = [p for p in pms if party_of(p["outcome_label"], p["question"]) == kp]
        if kp and len(cands) == 1:
            out.append((k, cands[0], "yes"))
    return out


FED_K = {"C25": "cut_25", "C26": "cut_gt25", "H0": "hold", "H25": "hike_25", "H26": "hike_gt25"}


def fed_p(label):
    s = (label or "").lower()
    if "no change" in s:
        return "hold"
    m = re.search(r"(\d+)(\+?)\s*bps?\s*(decrease|increase|cut|hike)", s)
    if not m:
        return None
    size, plus, d = int(m.group(1)), m.group(2), m.group(3)
    d = "cut" if d in ("decrease", "cut") else "hike"
    if size == 25 and not plus:
        return f"{d}_25"
    if size == 50 and plus:
        return f"{d}_gt25"
    if size == 25 and plus:
        return f"{d}_ge25"
    return None


def pair_fed(kms, pms):
    out = []
    for k in kms:
        kc = FED_K.get(k["market_id"].rsplit("-", 1)[-1])
        if not kc:
            continue
        for p in pms:
            pc = fed_p(p["outcome_label"])
            if pc == kc:
                out.append((k, p, "yes", "same", None))
            elif kc == "hike_25" and pc == "hike_ge25":
                out.append((k, p, "yes", "close", "Polymarket's '25+ bps increase' also pays on a larger hike; Kalshi's pays on exactly 25 bp."))
            elif kc == "hike_gt25" and pc == "hike_ge25":
                pass
    return out


def pct(label):
    m = re.search(r"(-?\d+(?:\.\d+)?)\s*%", label or "")
    return float(m.group(1)) if m else None


def pair_cpi(kms, pms):
    """Kalshi 'above X' thresholds against Polymarket's open tail brackets."""
    out = []
    ks = {round(k["floor_strike"], 1): k for k in kms if k.get("floor_strike") is not None and (k.get("strike_type") == "greater")}
    for p in pms:
        lab = p["outcome_label"] or ""
        v = pct(lab)
        if v is None:
            continue
        q = p["question"] or ""
        up = lab.startswith("≥") or (not lab.startswith("≤") and re.search(r"(or more|or higher)", q) and "decrease" not in q)
        down = lab.startswith("≤") or (not lab.startswith("≥") and re.search(r"(or less|or lower)", q))
        if up:
            k = ks.get(round(v - 0.1, 1))
            if k:
                out.append((k, p, "yes"))
        elif down:
            k = ks.get(round(v, 1))
            if k:
                out.append((k, p, "no"))
    return out


def records(c, sql, params=None):
    cur = c.execute(sql, params or [])
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def load_markets(c, kev, pev):
    kcols = "venue, market_id, event_id, question, outcome_label, settled_value, result_flag, volume_premium, volume_notional, open_ts, scheduled_close_ts, close_ts, settled_ts, status, floor_strike, cap_strike, strike_type, category"
    pcols = "venue, market_id, event_id, question, outcome_label, settled_value, result_flag, volume_premium, volume_notional, open_ts, scheduled_close_ts, settled_ts, status, category, was_disputed, url"
    c.execute("create or replace temp table kev as select unnest(?) as event_id", [list(kev)])
    c.execute("create or replace temp table pev as select unnest(?) as event_id", [list(pev)])
    km = records(c, f"select {kcols} from {t('pm_markets_kalshi')} where event_id in (select event_id from kev)")
    pm = records(c, f"select {pcols} from {t('pm_markets_polymarket')} where event_id in (select event_id from pev)")
    kd, pd_ = {}, {}
    for r in km:
        kd.setdefault(r["event_id"], []).append(r)
    for r in pm:
        pd_.setdefault(r["event_id"], []).append(r)
    return kd, pd_


def fed_pairs(c):
    fomc = c.execute(f"select meeting_date from {t('pm_fomc')} where not coalesce(is_notation_vote, false)").fetchall()
    meetings = [r[0] for r in fomc]
    ke = c.execute(f"""select event_id, scheduled_close_ts::date d from {t('pm_events_kalshi')}
                       where series_id = 'KXFEDDECISION' """).fetchall()
    pe = c.execute(f"""select event_id, scheduled_close_ts::date d, title from {t('pm_events_polymarket')}
                       where category = 'fed' and n_markets >= 3
                         and regexp_matches(title, '(?i)^(fed decision in|fed interest rates)')""").fetchall()

    def meet(d):
        best = min(meetings, key=lambda m: abs((m - d).days))
        return best if abs((best - d).days) <= 2 else None

    km = {}
    for e, d in ke:
        m = meet(d)
        if m:
            km.setdefault(m, []).append(e)
    pm = {}
    for e, d, _ in pe:
        m = meet(d)
        if m:
            pm.setdefault(m, []).append(e)
    out = []
    for m in sorted(set(km) & set(pm)):
        if len(km[m]) == 1 and len(pm[m]) == 1:
            out.append(("fed", km[m][0], pm[m][0], None, None, m))
    return out


def cpi_pairs(c):
    """KXCPIYOY-<YYMON> with Polymarket '<Month> Inflation US - Annual'; KXCPI-<YYMON> with '... - Monthly'."""
    ke = c.execute(f"""select event_id, series_id from {t('pm_events_kalshi')} where series_id in ('KXCPIYOY', 'KXCPI')""").fetchall()
    pe = c.execute(f"""select event_id, title, scheduled_close_ts from {t('pm_events_polymarket')}
                       where regexp_matches(title, '^[A-Z][a-z]+ Inflation US - (Annual|Monthly)$')""").fetchall()
    pidx = {}
    for e, title, close in pe:
        mon, kind = re.match(r"^([A-Z][a-z]+) Inflation US - (Annual|Monthly)$", title).groups()
        if mon not in MONTH_NAMES or close is None:
            continue
        mi = MONTH_NAMES.index(mon) + 1
        yr = close.year if close.month > mi else close.year - 1  # the release comes the month after the reference month
        pidx[(yr, mi, kind)] = e
    out = []
    for e, s in ke:
        m = re.match(r"^KXCPI(?:YOY)?-(\d\d)([A-Z]{3})$", e)
        if not m:
            continue
        yr, mi = 2000 + int(m.group(1)), MONTHS[m.group(2).lower()]
        kind = "Annual" if s == "KXCPIYOY" else "Monthly"
        if (yr, mi, kind) in pidx:
            out.append(("cpi", e, pidx[(yr, mi, kind)], "same", None, None))
    return out


def handcheck():
    if not HANDCHECK.exists():
        return {}
    with open(HANDCHECK) as f:
        return {(r["kalshi_market_id"], r["polymarket_market_id"]): r for r in csv.DictReader(f)}


def build(c, write_table=True):
    pairs = []  # family, kev, pev, quality, note, meeting
    for fam, k, p, q, n in EVENT_PAIRS:
        pairs.append((fam, k, p, q, n, None))
    pairs += fed_pairs(c)
    pairs += cpi_pairs(c)
    for r in c.execute(f"""select race_id, kalshi_event_ticker, polymarket_event_id from {t('pm_midterms_2026')}
                           where kalshi_event_ticker is not null and polymarket_event_id is not null""").fetchall():
        pairs.append(("midterm", r[1], r[2], "same",
                      "Kalshi pays on the party's candidate being sworn in for the term beginning in 2027; Polymarket on the party winning the race.", None))
    tracked = c.execute(f"""select slug, kalshi_event_ticker, polymarket_event_id, match_kalshi, match_polymarket, rules_note
                            from {t('pm_tracked_questions')} where kalshi_event_ticker is not null and polymarket_event_id is not null""").fetchall()
    tracked_slug = {}
    seen = {(x[1], x[2]) for x in pairs}
    for slug, k, p, mk, mp, note in tracked:
        q = "same" if (mk == "same" and mp == "same") else "close"
        tracked_slug[(k, p)] = slug
        if (k, p) not in seen:
            pairs.append(("tracked", k, p, q, note, None))
    kd, pd_ = load_markets(c, {x[1] for x in pairs}, {x[2] for x in pairs})
    hc = handcheck()
    rows = []
    for fam, kev, pev, q, note, meeting in pairs:
        kms, pms = kd.get(kev, []), pd_.get(pev, [])
        if not kms or not pms:
            print("no markets for", fam, kev, pev)
            continue
        if fam == "fed":
            got = pair_fed(kms, pms)
        else:
            if fam in ("midterm", "control"):
                got = pair_by_party(kms, pms)
            elif fam == "cpi" or (kev.startswith("KXCPI")):
                got = pair_cpi(kms, pms)
            elif len(kms) == 1 and len(pms) == 1:
                got = [(kms[0], pms[0], "yes")]  # one yes/no question on each side
            else:
                got = pair_by_name(kms, pms)
            got = [(k, p, side, q, note) for k, p, side in got]
        for k, p, side, qq, nn in got:
            key = (k["market_id"], p["market_id"])
            h = hc.get(key)
            quality = h["verdict"] if h and h.get("verdict") in ("same", "close", "different") else qq
            mnote = (h.get("note") or nn) if h else nn
            if fam == "cpi" and quality == "same" and mnote is None:
                mnote = None
            rows.append({
                "match_id": f"{k['market_id']}~{p['market_id']}",
                "family": fam, "question_id": tracked_slug.get((kev, pev)),
                "kalshi_event_id": kev, "kalshi_market_id": k["market_id"], "kalshi_question": k["question"],
                "kalshi_outcome": k["outcome_label"], "kalshi_side": side,
                "polymarket_event_id": pev, "polymarket_market_id": p["market_id"],
                "polymarket_question": p["question"], "polymarket_outcome": p["outcome_label"],
                "category": k["category"] or p["category"], "quality": quality,
                "match_note": mnote if quality != "same" else (mnote if fam in ("midterm",) else None),
                "hand_checked": h is not None, "hand_check_note": h.get("check_note") if h else None,
                "kalshi_scheduled_close_ts": k["scheduled_close_ts"], "polymarket_scheduled_close_ts": p["scheduled_close_ts"],
                "kalshi_settled_value": k["settled_value"], "kalshi_result_flag": k["result_flag"],
                "polymarket_settled_value": p["settled_value"], "polymarket_result_flag": p["result_flag"],
                "polymarket_was_disputed": p["was_disputed"],
                "kalshi_premium": k["volume_premium"], "polymarket_premium": p["volume_premium"],
                "kalshi_notional": k["volume_notional"], "polymarket_notional": p["volume_notional"],
                "fomc_meeting_date": meeting,
            })
    import pyarrow as pa
    df = pa.Table.from_pylist(rows)
    c.register("mdf", df)
    c.sql("select family, quality, count(*) n, count(distinct kalshi_event_id) events from mdf group by all order by 1, 2").show()
    sql = """select match_id, family, question_id::varchar question_id, kalshi_event_id, kalshi_market_id, kalshi_question, kalshi_outcome,
               kalshi_side, polymarket_event_id, polymarket_market_id, polymarket_question, polymarket_outcome, category,
               quality, quality = 'same' and (hand_checked or family = 'tracked' or family in (select family from mdf where hand_checked and quality = 'same')) as same_contract,
               case when hand_checked then 'pair' when family = 'tracked' then 'question'
                    when family in (select family from mdf where hand_checked) then 'family' else 'none' end as rules_checked,
               match_note::varchar match_note, hand_checked, hand_check_note::varchar hand_check_note,
               kalshi_scheduled_close_ts::timestamp kalshi_scheduled_close_ts, polymarket_scheduled_close_ts::timestamp polymarket_scheduled_close_ts,
               kalshi_settled_value::double kalshi_settled_value, kalshi_result_flag,
               case when kalshi_side = 'no' then 1 - kalshi_settled_value::double else kalshi_settled_value::double end as kalshi_settled_on_poly_side,
               polymarket_settled_value::double polymarket_settled_value, polymarket_result_flag, polymarket_was_disputed::boolean polymarket_was_disputed,
               kalshi_premium::double kalshi_premium, polymarket_premium::double polymarket_premium,
               kalshi_notional::double kalshi_notional, polymarket_notional::double polymarket_notional,
               fomc_meeting_date::date fomc_meeting_date
             from mdf"""
    if write_table:
        write(c, sql, "pm_matches", ["match_id"], 100000, page=False)
    return df


if __name__ == "__main__":
    build(connect())
