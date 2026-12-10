"""pm_credits: one row per source, with the terms it comes under, quoted from each source's terms page as read in
December 2026, and `permission`: "not needed under the stated licence", "not asked", or "not asked, terms unclear".
The rows state what each source's terms say and whether permission has been asked; they draw no legal conclusion.
`data_runs_through` is read from the tables this builder wrote; the Kalshi and Polymarket builders own their tables,
so theirs is left null here (pm_meta has it).
"""
import sys
from pathlib import Path

import pyarrow as pa

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import TABLES, db, write_table  # noqa: E402


def through(con, table, col):
    p = TABLES / f"{table}.parquet"
    if not p.exists():
        return None
    v = con.execute(f"select max({col}) from '{p}'").fetchall()[0][0]
    return str(v)[:19] if v is not None else None


def main():
    con = db()
    C = [
        dict(source="Kalshi", gives="Event and market lists, prices, volume and outcomes for Kalshi's markets (pm_*_kalshi, the Kalshi ids in pm_tracked_questions and pm_midterms_2026, the station list behind pm_weather_settle)",
             terms="Kalshi Data Terms of Use (last modified 2024-09-11) and the API agreement",
             quote='"You may access content only for your personal use for non-commercial purposes." ... "strictly prohibited from ... publicly displaying, publishing, ... creating derivative works ... compiling (including ... databases or directories) ... in relation to any Kalshi Data"',
             link="https://kalshi-public-docs.s3.amazonaws.com/kalshi-data-terms-of-service.pdf",
             attribution="Data: Kalshi", permission="not asked", note="Permission has not been asked. The app is shared within Credible's community org and is not listed.",
             through_table=None),
        dict(source="Polymarket", gives="Event and market lists, prices, trades and outcomes (pm_*_polymarket, the Polymarket ids in pm_tracked_questions and pm_midterms_2026, the station list behind pm_weather_settle)",
             terms="Polymarket Terms of Use, effective 2026-08-11 (covers API use)",
             quote='"Access or use any data ... (the "Data") if you are (i) a non-retail, professional entity that engages in capital markets activities ... financial technology companies ... or (ii) a market data distributor, in each case unless otherwise agreed to in writing by us"',
             link="https://polymarket.com/tos", attribution="Data: Polymarket", permission="not asked, terms unclear",
             note="Permission has not been asked. The app is shared within Credible's community org and is not listed.",
             through_table=None),
        dict(source="Manifold Markets", gives="Every Manifold market and resolution, bets rebuilt into probability paths (pm_*_manifold)",
             terms="Manifold Terms of Service (2026-01-31) section 2; data dump terms; API licensing note",
             quote='"no part of the Site and no Content or Marks may be copied, reproduced, aggregated, republished, uploaded, posted, publicly displayed ... for any commercial purpose whatsoever, without our express prior written permission." Dumps: "provided for personal and non-commercial use only."',
             link="https://docs.manifold.markets/terms", attribution="Data: Manifold Markets (play money, mana)", permission="not asked",
             note="Permission has not been asked. The app is shared within Credible's community org and is not listed.",
             through_table=("pm_price_daily_manifold", "day_utc")),
        dict(source="Board of Governors of the Federal Reserve System", gives="FOMC meeting dates, statements, decisions and target ranges (pm_fomc)",
             terms="Public domain unless otherwise indicated",
             quote='"Unless otherwise indicated, information on Board\'s website is in the public domain and may be copied and distributed without permission. Please cite to the Board as the source of the information."',
             link="https://www.federalreserve.gov/disclaimer.htm", attribution="Source: Board of Governors of the Federal Reserve System",
             permission="not needed under the stated licence", note=None, through_table=("pm_fomc", "statement_ts")),
        dict(source="U.S. Bureau of Labor Statistics", gives="Latest CPI and payroll values (pm_bls_releases), BLS Public Data API v1",
             terms="Public domain; citation requested",
             quote='"everything that we publish, both in hard copy and electronically, is in the public domain" and "we do ask that you cite the Bureau of Labor Statistics as the source."',
             link="https://www.bls.gov/opub/copyright-information.htm", attribution="Source: U.S. Bureau of Labor Statistics",
             permission="not needed under the stated licence", note=None, through_table=("pm_bls_releases", "reference_month")),
        dict(source="Federal Reserve Bank of Cleveland, Inflation Nowcasting", gives="CPI first prints as released and their release dates (pm_bls_releases first_print for CPI)",
             terms="No terms page found (the terms-of-use URL returned 404)",
             quote='No terms page found: the terms-of-use URL returned 404 when read in December 2026.',
             link="https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting", attribution="Source: Federal Reserve Bank of Cleveland",
             permission="not asked, terms unclear", note="The underlying figures are BLS's; the compilation is the Cleveland Fed's.", through_table=None),
        dict(source="Federal Reserve Bank of Philadelphia, Real-Time Data Set for Macroeconomists", gives="Payroll first prints (pm_bls_releases first_print for payrolls)",
             terms="Page footer: 'Copyright 2026. All rights reserved.' No data licence found",
             quote='Page footer: "Copyright 2026. All rights reserved. Federal Reserve Bank of Philadelphia". Preferred citation: Croushore and Stark, Journal of Econometrics 105 (2001).',
             link="https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/employ", attribution="Source: Federal Reserve Bank of Philadelphia, Real-Time Data Set for Macroeconomists",
             permission="not asked, terms unclear", note="Checked on the data page on 2026-12-09.", through_table=None),
        dict(source="National Weather Service Daily Climate Reports, via the Iowa Environmental Mesonet", gives="Daily highs, lows and precipitation for 26 settlement stations (pm_weather_settle)",
             terms="NWS: public domain. IEM: public domain",
             quote='NWS: "The information on National Weather Service (NWS) Web pages are in the public domain, unless specifically noted otherwise, and may be used without charge for any lawful purpose." IEM: "The materials found on this website are in the public domain and may be used freely by anyone for any lawful purpose."',
             link="https://www.weather.gov/disclaimer ; https://mesonet.agron.iastate.edu/disclaimer.php", attribution="Source: National Weather Service, archived by the Iowa Environmental Mesonet",
             permission="not needed under the stated licence", note="Do not present modified content as official NWS output.", through_table=("pm_weather_settle", "climate_date")),
        dict(source="Wikimedia pageviews", gives="Daily English Wikipedia views for each tracked question's articles (pm_pageviews_daily)",
             terms="CC0", quote='"All Analytics datasets are available under the Creative Commons CC0 dedication."',
             link="https://dumps.wikimedia.org/other/analytics/", attribution="Source: Wikimedia Foundation pageviews",
             permission="not needed under the stated licence", note=None, through_table=("pm_pageviews_daily", "day_utc")),
        dict(source="Wikipedia (article text)", gives="Vote counts for 2026 races the midterms snapshot left unsettled (pm_midterms_2026, margin_source Wikipedia)",
             terms="CC BY-SA 4.0 and GFDL",
             quote='"all original textual content is licensed under the GNU Free Documentation License (GFDL) and the Creative Commons Attribution-Share-Alike 4.0 License"',
             link="https://dumps.wikimedia.org/legal.html", attribution="Source: Wikipedia, CC BY-SA 4.0 (revision linked per race)",
             permission="not needed under the stated licence", note="The licence asks for attribution and share-alike on reused text. The articles cite state election offices for the counts.", through_table=None),
        dict(source="GDELT Project", gives="Daily article counts for each tracked question's search terms (pm_news_daily)",
             terms="Unrestricted use with citation and link",
             quote='"all datasets released by the GDELT Project are available for unlimited and unrestricted use for any academic, commercial, or governmental use of any kind without fee." ... "any use or redistribution of the data must include a citation to the GDELT Project and a link to this website"',
             link="https://www.gdeltproject.org/about.html", attribution="Source: The GDELT Project (https://www.gdeltproject.org/)",
             permission="not needed under the stated licence", note=None, through_table=("pm_news_daily", "day_utc")),
        dict(source="Good Judgment Project data (IARPA ACE), Harvard Dataverse", gives="Question outcomes and crowd forecast summaries, 2011 to 2015 (pm_gjp)",
             terms="CC0 1.0 (Dataverse licence field)", quote='Dataverse licence field: "CC0 1.0"',
             link="https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/BPCDH5", attribution="Source: Good Judgment Project, Harvard Dataverse doi:10.7910/DVN/BPCDH5",
             permission="not needed under the stated licence", note=None, through_table=("pm_gjp", "date_closed")),
        dict(source="midterms2026 package: race list and Kalshi race tickers", gives="2026 races, candidates and the Kalshi market per race (pm_midterms_2026)",
             terms="Credible's own curation from Wikipedia (CC BY-SA 4.0) and Kalshi's public API",
             quote='races.csv source column: "https://en.wikipedia.org/wiki/2026_United_States_Senate_elections" (and the House and governor pages)',
             link="packages/midterms2026/pipeline/data/curated/", attribution="Race list: Wikipedia, CC BY-SA 4.0",
             permission="not asked", note="The race list is from Wikipedia, CC BY-SA 4.0. The Kalshi tickers are from Kalshi's API; the Kalshi row quotes its terms.", through_table=None),
        dict(source="midterms2026 package: election-night count (AP via The New York Times results feed)", gives="Vote counts for most 2026 races as of 2026-11-07 19:26 UTC (pm_midterms_2026, margin_source 'midterms2026 package snapshot')",
             terms="No licence stated on the results feed",
             quote='No licence or terms found on the results feed; not checked further.',
             link="https://static01.nyt.com/elections-assets/pages/data/2026-11-03/", attribution="Vote counts: The Associated Press, as published by The New York Times",
             permission="not asked, terms unclear", note="Used because margins come from the midterms2026 package's committed data first. Replace with certified state results (MIT Election Lab, CC0) when they publish.",
             through_table=None),
        dict(source="Polymarket on-chain fills, SII-WANGZJ/Polymarket_data on Hugging Face", gives="Every on-chain Polymarket fill to 4 Oct 2026, read by column (pm_wallet_market_day, pm_wallet_flags, pm_whale_2024, Polymarket dollars paid)",
             terms="MIT License, as stated on the dataset card",
             quote='Dataset card: "MIT License - Free for commercial and research use." The card links the MIT LICENSE in the GitHub repository SII-WANGZJ/Polymarket_data.',
             link="https://huggingface.co/datasets/SII-WANGZJ/Polymarket_data", attribution="Data: SII-WANGZJ/Polymarket_data (Shanghai Innovation Institute), MIT License",
             permission="not needed under the stated licence", note="The fills are trades on Polymarket; the Polymarket row quotes Polymarket's terms.",
             through_table=None),
    ]
    rows = []
    for c in C:
        t = c.pop("through_table")
        c["data_runs_through"] = through(con, *t) if t else None
        rows.append(c)
    con.register("c", pa.Table.from_pylist(rows))
    write_table(con, "select source, gives, terms, quote, link, attribution, data_runs_through, permission, note from c",
                "pm_credits", ["source"])


if __name__ == "__main__":
    main()
