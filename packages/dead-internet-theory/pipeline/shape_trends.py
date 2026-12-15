"""Shape the research team's reported figures into one long table of trends for the app.

Usage: python3 -I pipeline/shape_trends.py <reported_raw.csv> <out.csv>

Every value is read from the `figure` text of a row of reported_raw.csv; nothing is computed except parsing.
One row per point: series_key names the chart, part names the line or bar within it.
"""
import csv
import re
import sys
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    ['january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december'], 1)}
SHORT = {k[:3]: v for k, v in MONTHS.items()}
SHORT['sept'] = 9

COLS = ['series_key', 'part', 'reporter_name', 'what_reporter_sells', 'measure_name', 'period_label', 'period_first_day',
        'reported_value', 'value_unit', 'qualifier', 'edition', 'statement_date', 'is_restatement', 'step_order', 'claim_text',
        'scope_text', 'checked', 'source_url', 'caveat']


def first_url(s):
    m = re.search(r'https?://[^\s;,)]+', s or '')
    return m.group(0) if m else ''


def iso(s):
    m = re.search(r'(\d{4})-(\d{2})-(\d{2})', s or '')
    return m.group(0) if m else ''


def pct(text, word):
    m = re.search(word + r'\s+(\d+(?:\.\d+)?)%', text)
    return float(m.group(1)) if m else None


def row(**kw):
    out = {c: '' for c in COLS}
    out.update({k: ('' if v is None else v) for k, v in kw.items()})
    return out


def imperva(rows):
    out = []
    for x in rows:
        if not x['series'].startswith('Imperva (Thales) Bad Bot Report') or 'bad' not in x['figure']:
            continue
        ed = x['published'][:4]
        if x['period'] == '2015 to 2025':
            parts = dict(re.findall(r'(bad|good|human):\s*([\d,\s]+?)(?:\.|$)', x['figure']))
            for part, vals in parts.items():
                for i, v in enumerate([v.strip() for v in vals.split(',') if v.strip()]):
                    yr = 2015 + i
                    out.append(row(series_key='imperva_mix', part=part, reporter_name='Imperva (Thales)', what_reporter_sells='Bot protection',
                                   measure_name='Share of traffic on its customers’ sites, restated in the 2026 report', period_label=str(yr),
                                   period_first_day=f'{yr}-01-01', reported_value=float(v), value_unit='percent', edition=ed,
                                   statement_date=iso(x['published']), is_restatement='true', checked=x['checked'], source_url=first_url(x['url']),
                                   caveat='Read from the chart in the 2026 report, in whole percentages.'))
            continue
        if not re.fullmatch(r'\d{4}', x['period']):
            continue
        for part in ('bad', 'good', 'human'):
            v = pct(x['figure'], part)
            if v is None:
                continue
            out.append(row(series_key='imperva_mix', part=part, reporter_name='Imperva (Thales)', what_reporter_sells='Bot protection',
                           measure_name='Share of traffic on its customers’ sites, as first published', period_label=x['period'],
                           period_first_day=f"{x['period']}-01-01", reported_value=v, value_unit='percent', edition=ed,
                           statement_date=iso(x['published']), is_restatement='false', checked=x['checked'], source_url=first_url(x['url'])))
    return out


DAY = re.compile(r'(roughly|over|more than|around|almost|nearly)\s+(\d[\d,]*)\s*(?:tracks)?\s*(a day)?')


def deezer(rows):
    best = {}
    for x in rows:
        if x['reporter'] != 'Deezer' or 'day' not in x['measure'].lower() + x['figure']:
            continue
        if 'all kinds' in x['measure'] or 'World Cup' in x['measure']:
            continue
        hits = [m for m in DAY.finditer(x['figure']) if int(m.group(2).replace(',', '')) >= 1000]
        if not hits:
            continue
        m = next((h for h in hits if h.group(3)), hits[0])
        d = iso(x['published'])
        score = 1 if m.group(3) else 0
        if d not in best or score > best[d][0]:
            best[d] = (score, x, m)
    out = []
    first = {}
    for d in sorted(best):
        _, x, m = best[d]
        v = int(m.group(2).replace(',', ''))
        repeat = first.get(v) is not None
        first.setdefault(v, d)
        out.append(row(series_key='deezer_daily', part='AI tracks a day', reporter_name='Deezer', what_reporter_sells='Music streaming, and its AI detector under licence',
                       measure_name='Fully AI-generated tracks delivered to Deezer each day', period_label=x['period'], period_first_day=d,
                       reported_value=v, value_unit='tracks a day', qualifier=m.group(1), statement_date=d, is_restatement='true' if repeat else 'false',
                       checked=x['checked'], source_url=first_url(x['url'])))
    return out


def month_day(s):
    """'January 2020' -> 2020-01-01; '2020-Q3' -> 2020-07-01."""
    m = re.fullmatch(r'([A-Za-z]+) (\d{4})', s)
    if m:
        return f'{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}-01'
    m = re.fullmatch(r'(\d{4})-Q(\d)', s)
    if m:
        return f'{m.group(1)}-{(int(m.group(2)) - 1) * 3 + 1:02d}-01'
    return ''


def graphite(rows):
    out = []
    for x in rows:
        if x['reporter'] != 'Graphite':
            continue
        if x['measure'].startswith('Share of sampled'):
            monthly = 'that month' in x['measure']
            out.append(row(series_key='graphite_monthly' if monthly else 'graphite_quarterly', part='Surfer, 2025 study' if monthly else 'Three detectors, 2026 redo',
                           reporter_name='Graphite', what_reporter_sells='SEO and content services', measure_name='Share of new English-language articles that are mostly AI-written',
                           period_label=x['period'], period_first_day=month_day(x['period']), reported_value=float(x['figure'].rstrip('%')), value_unit='percent',
                           edition=x['published'][:4], statement_date=iso(x['published']), is_restatement='false' if monthly else 'true', checked=x['checked'],
                           source_url=first_url(x['url'])))
        elif x['measure'].startswith('Notice now at the top'):
            m = re.match(r'(\d+(?:\.\d+)?) points lower', x['figure'])
            out.append(row(series_key='graphite_redo_gap', part='points lower', reporter_name='Graphite', measure_name='How far the 2026 redo moved the estimate, on average',
                           period_label=x['period'], reported_value=float(m.group(1)), value_unit='points', checked=x['checked'], source_url=first_url(x['url'])))
        elif x['measure'].startswith('False positive rate of Surfer'):
            out.append(row(series_key='graphite_false_positive', part='Surfer', reporter_name='Graphite', measure_name='Human articles from before ChatGPT that Surfer calls AI',
                           period_label=x['period'], reported_value=float(x['figure'].rstrip('%')), value_unit='percent', checked=x['checked'], source_url=first_url(x['url'])))
    return out


def pew(rows):
    out = []
    for x in rows:
        if x['reporter'] != 'Pew Research Center':
            continue
        m = re.match(r'six months from (\d{4}-\d{2}-\d{2})', x['period'])
        if m:
            for dom, v in re.findall(r'(\.\w+) (\d+(?:\.\d+)?)', x['figure']):
                y, mo = m.group(1)[:4], int(m.group(1)[5:7])
                out.append(row(series_key='pew_pages', part=dom, reporter_name='Pew Research Center', what_reporter_sells='Nothing (a nonprofit research centre)',
                               measure_name='Share of crawled web pages with clear signs of AI writing or editing', period_label=f"{'Jan' if mo == 1 else 'Jul'}–{'Jun' if mo == 1 else 'Dec'} {y}",
                               period_first_day=m.group(1), reported_value=float(v), value_unit='percent', edition='2026', statement_date=iso(x['published']),
                               is_restatement='false', checked=x['checked'], source_url=first_url(x['url'])))
        elif x['period'] == 'July 2026 crawl' and x['figure'].endswith('%'):
            part = 'pages dated after ChatGPT' if 'after 30 November 2022' in x['measure'] else 'all pages'
            out.append(row(series_key='pew_latest', part=part, reporter_name='Pew Research Center', measure_name='AI share of pages in the July 2026 crawl',
                           period_label=x['period'], period_first_day='2026-07-01', reported_value=float(x['figure'].rstrip('%')), value_unit='percent',
                           statement_date=iso(x['published']), checked=x['checked'], source_url=first_url(x['url'])))
    return out


def newsguard(rows):
    out = []
    for x in rows:
        if x['reporter'] != 'NewsGuard':
            continue
        m = re.search(r'last updated (\w+)\.? (\d+), (\d{4})', x['period'])
        if m:
            d = date(int(m.group(3)), SHORT[m.group(1).lower()[:4] if m.group(1).lower().startswith('sept') else m.group(1).lower()[:3]], int(m.group(2)))
        else:
            m = re.fullmatch(r'(\d+) (\w+) (\d{4})', x['period'])
            if not m:
                continue
            d = date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
        label = re.search(r"'([^']+)'", x['measure'])
        out.append(row(series_key='newsguard_sites', part='sites', reporter_name='NewsGuard', what_reporter_sells='Ratings of news sites',
                       measure_name='Websites NewsGuard has listed as AI-generated news', period_label=x['period'], period_first_day=d.isoformat(),
                       reported_value=int(x['figure'].replace(',', '')), value_unit='sites', qualifier=label.group(1) if label else '',
                       statement_date=d.isoformat(), checked=x['checked'], source_url=first_url(x['url'])))
    return out


def chain(rows):
    out = []
    steps = [x for x in rows if x['series'].startswith('The "90%')]
    when = lambda x: '2024-01-01' if 'withdrawn' in x['figure'] else iso(x['published']) or iso(x['published'].split('revision of')[-1])
    for i, x in enumerate(sorted(steps, key=when), 1):
        d = iso(x['published']) or iso(x['published'].split('revision of')[-1])
        withdrawn = 'withdrawn' in x['figure'] or 'inaccurate source' in x['quote']
        if withdrawn:
            d = '2024-01-01'  # the reissue is dated January 2024
        beside = x['reporter'].startswith(('Gartner', 'Timothy Shoup'))
        out.append(row(series_key='chain_90', part='withdrawal' if withdrawn else 'beside' if beside else 'step', reporter_name=x['reporter'], step_order=i,
                       statement_date=d, period_label=x['period'], claim_text=x['figure'], scope_text=x['measure'].split('.')[0],
                       checked=x['checked'], source_url=first_url(x['url'])))
    return out


# All-bot shares by vendor, for a same-year comparison. Each entry: reporter, period as written, the word before the
# percent in the figure ('' for the first percent), the data year it falls in.
VENDOR = [
    ('Imperva (Thales)', '2022', 'all bots', 2022), ('Imperva (Thales)', '2023', 'all bots', 2023), ('Imperva (Thales)', '2024', 'all bots', 2024),
    ('Thales (Imperva)', '2025', 'all bots', 2025), ('Imperva', '2021', 'all bots', 2021), ('Imperva', '2022', 'all bots', 2022),
    ('Cloudflare', 'last week of February 2023', '', 2023), ('Cloudflare', '1 April 2023 to 31 March 2024', '', 2023),
    ('Cloudflare', 'mid 2025', '', 2025), ('Cloudflare', '1 December 2021 to 1 March 2022', '', 2022),
    ('Barracuda', 'January to June 2023', 'bots nearly', 2023), ('Fastly', 'about November 2024 to April 2025', '', 2025),
    ('Fastly', 'January 2026', 'bots', 2026), ('DataDome', 'July 2025 to June 2026', '', 2025),
    ('Cloudflare (chief executive on', 'early June 2026', 'bots', 2026),
]


def vendors(rows):
    out = []
    for rep, period, word, yr in VENDOR:
        for x in rows:
            if not x['section'].startswith('1.') or not x['reporter'].startswith(rep) or x['period'] != period:
                continue
            f = x['figure']
            m = re.search((re.escape(word) + r'\s+' if word else r'') + r'(\d+(?:\.\d+)?)%', f)
            if not m:
                continue
            q = re.match(r'(about|around|approximately|nearly)\b', f.replace('bots ', ''))
            name = 'Imperva' if 'Imperva' in x['reporter'] else re.split(r'[ (]', x['reporter'])[0]
            out.append(row(series_key='vendor_year', part=name, reporter_name=name, measure_name=x['measure'].split('.')[0],
                           period_label=period, period_first_day=f'{yr}-01-01', reported_value=float(m.group(1)), value_unit='percent',
                           qualifier=q.group(1) if q else ('nearly' if 'nearly' in word else ''), statement_date=iso(x['published']),
                           checked=x['checked'], source_url=first_url(x['url'])))
    seen, uniq = set(), []
    for r in out:
        k = (r['reporter_name'], r['period_label'])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


def main(src, dst):
    rows = list(csv.DictReader(open(src, newline='', encoding='utf-8')))
    out = imperva(rows) + deezer(rows) + graphite(rows) + pew(rows) + newsguard(rows) + chain(rows) + vendors(rows)
    with open(dst, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(out)
    from collections import Counter
    print(Counter(r['series_key'] for r in out))


if __name__ == '__main__':
    main(*sys.argv[1:3])
