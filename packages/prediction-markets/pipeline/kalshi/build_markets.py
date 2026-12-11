"""Build pm_category_map (Kalshi part), pm_markets_kalshi, pm_events_kalshi and pm_market_rules_kalshi.

Inputs: the catalogue chains (fetch_catalog.py), the series catalogue, the exchange-data series
file, and the reduced trade tape (tape.py) for traded volume and premium.

category_rows and market_rows hold the rules; the daily refresh (pipeline/daily/settled_kalshi.py) calls them on the
same shapes fetched from Kalshi's API.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, TABLES, WORK, duck  # noqa: E402

CAT = WORK / "catalog"
TAPE = WORK / "tape"

FED_TICKER_PREFIXES = ("FED", "KXFED", "FOMC", "KXFOMC", "RATECUT", "KXRATECUT", "RATEHIKE", "KXRATEHIKE")
WORLD_TAGS_POLITICS = {"International", "Europe & EU", "Asia & Pacific", "Israel & Middle East", "World leaders",
                       "International politics"}
WORLD_TAGS_ELECTIONS = {"International elections", "Foreign Elections", "International"}
SIMPLE = {
    "Economics": "economy", "Financials": "markets_finance", "Commodities": "markets_finance",
    "Companies": "markets_finance", "Business": "markets_finance", "Crypto": "crypto", "Sports": "sports",
    "Exotics": "combos", "Climate and Weather": "weather_climate", "Entertainment": "culture",
    "Mentions": "culture", "Social": "culture", "Culture": "culture", "Science and Technology": "science_tech",
    "Health": "science_tech", "World": "world", "Transportation": "other", "Education": "other",
    "Unmapped": "other",
}


def harmonise(series: str, vcat: str | None, tags: list[str]) -> tuple[str, str]:
    """Return (category, rule). Rules are checked in this order and named in the map."""
    tagset = set(tags)
    if series.startswith("KXMVE") or vcat == "Exotics":
        return "combos", "series KXMVE* or category Exotics"
    if vcat in ("Economics", "Politics", "World") and (
            tagset & {"Fed", "Federal Reserve", "Interest rates"} or series.startswith(FED_TICKER_PREFIXES)):
        return "fed", "Economics/Politics/World with tag Fed, Federal Reserve or Interest rates, or FED/FOMC/RATECUT ticker"
    if vcat == "Elections":
        if tagset & WORLD_TAGS_ELECTIONS:
            return "world", "Elections with an international tag"
        return "elections_us", "Elections without an international tag"
    if vcat == "Politics":
        if tagset & WORLD_TAGS_POLITICS:
            return "world", "Politics with an international tag"
        return "politics_us", "Politics without an international tag"
    if vcat in SIMPLE:
        return SIMPLE[vcat], f"category {vcat}"
    return "other", "no category"


def build_category_map(con) -> None:
    cat = json.loads((RAW / "catalog" / "series.json").read_text())["series"]
    ex = json.loads((RAW / "exchange" / "series.json").read_text())
    ev = con.execute("select series_ticker, any_value(category order by event_ticker) from ev group by 1").fetchall()
    out = category_rows(cat, ex, ev)
    d = TABLES / "pm_category_map"
    d.mkdir(exist_ok=True)
    pq.write_table(pa.Table.from_pylist(out), d / "kalshi.parquet", compression="zstd")
    print("category map", len(out))


def category_rows(cat: list[dict], ex: dict, ev: list[tuple]) -> list[dict]:
    """pm_category_map's Kalshi rows from the series catalogue, the exchange-data series file and (series, category)
    pairs seen on events."""
    rows = {}
    for s in cat:
        rows[s["ticker"]] = (s.get("category"), s.get("tags") or [], s.get("title"), s.get("frequency"), "series_catalog")
    for k, v in ex.items():
        if k not in rows:
            rows[k] = (v.get("category"), [], v.get("title"), None, "exchange_series")
    # series seen only on events (old or delisted series): the event's own (deprecated) category
    for k, c in ev:
        if k and k not in rows:
            rows[k] = (c, [], None, None, "event_category")
        elif k and rows[k][0] in (None, "Unmapped") and c:
            r = rows[k]
            rows[k] = (c, r[1], r[2], r[3], "event_category")
    out = []
    for k in sorted(rows):
        vcat, tags, title, freq, src = rows[k]
        c, rule = harmonise(k, vcat, tags)
        out.append({"venue": "kalshi", "series_id": k, "series_title": title, "venue_category": vcat,
                    "venue_tags": "|".join(tags), "frequency": freq, "category": c, "rule": rule,
                    "category_source": src})
    return out


MARKET_COLS = """venue, market_id, event_id, series_id, question, outcome_label, venue_category,
          venue_tags, category, is_combo, is_multi, open_ts, scheduled_close_ts, settled_ts, status, settled_value,
          result_flag, volume_notional, volume_premium, open_interest_last, url,
          scheduled_close_basis, close_ts, expected_expiration_ts, occurrence_ts, n_trades, api_volume_contracts,
          last_price, yes_bid, yes_ask, first_trade_ts, last_trade_ts, trade_days, can_close_early, market_type,
          strike_type, floor_strike, cap_strike, created_ts, catalog_source"""


def market_rows(con) -> None:
    """Temp tables m (with rules_primary) and m2 (pm_markets_kalshi's rows) from temp tables mk (catalogue market
    rows, text fields as fetched), ev (catalogue event rows), cmap (pm_category_map's Kalshi rows), em (event_ticker,
    n_markets), vol (traded totals per market) and oil (last open interest per market)."""

    def ts(col: str) -> str:
        return f"try_cast({col} as timestamptz)::timestamp"

    con.execute(f"""create temp table m as
        select 'kalshi' venue, mk.ticker market_id, mk.event_ticker event_id,
          coalesce(ev.series_ticker, split_part(mk.event_ticker, '-', 1)) series_id,
          mk.title question, nullif(mk.yes_sub_title, '') outcome_label,
          cmap.venue_category, cmap.venue_tags, coalesce(cmap.category, 'other') category,
          false is_combo,
          coalesce(ev.mutually_exclusive = 'True', false) and coalesce(em.n_markets, 1) > 1 is_multi,
          {ts('mk.open_time')} open_ts,
          case when mk.can_close_early = 'True' and {ts('ev.strike_date')} is not null
                    and {ts('ev.strike_date')} > {ts('mk.open_time')} then {ts('ev.strike_date')}
               else {ts('mk.close_time')} end scheduled_close_ts,
          case when mk.can_close_early = 'True' and {ts('ev.strike_date')} is not null
                    and {ts('ev.strike_date')} > {ts('mk.open_time')} then 'event_strike_date'
               when mk.can_close_early = 'True' then 'close_time_may_be_early'
               else 'close_time' end scheduled_close_basis,
          {ts('mk.close_time')} close_ts,
          {ts('mk.expected_expiration_time')} expected_expiration_ts,
          {ts('mk.occurrence_datetime')} occurrence_ts,
          {ts('mk.settlement_ts')} settled_ts,
          mk.status,
          coalesce(try_cast(mk.settlement_value_dollars as double), try_cast(mk.settlement_value as double) / 100.0)
            filter_settled,
          nullif(lower(mk.result), '') result_raw,
          coalesce(vol.contracts, 0) volume_notional,
          coalesce(vol.premium, 0) volume_premium,
          coalesce(vol.trades, 0) n_trades,
          coalesce(try_cast(mk.volume_fp as double), try_cast(mk.volume as double)) api_volume_contracts,
          coalesce(try_cast(mk.open_interest_fp as double), try_cast(mk.open_interest as double), oil.oi_last) open_interest_last,
          coalesce(try_cast(mk.last_price_dollars as double), try_cast(mk.last_price as double) / 100.0) last_price,
          try_cast(mk.yes_bid_dollars as double) yes_bid, try_cast(mk.yes_ask_dollars as double) yes_ask,
          vol.first_trade_ts, vol.last_trade_ts, vol.trade_days,
          mk.can_close_early = 'True' can_close_early, mk.market_type, mk.strike_type,
          try_cast(mk.floor_strike as double) floor_strike, try_cast(mk.cap_strike as double) cap_strike,
          {ts('mk.created_time')} created_ts, mk.source catalog_source,
          'https://kalshi.com/markets/' || lower(coalesce(ev.series_ticker, split_part(mk.event_ticker, '-', 1))) url,
          mk.rules_primary
        from mk left join ev on ev.event_ticker = mk.event_ticker
        left join cmap on cmap.series_id = coalesce(ev.series_ticker, split_part(mk.event_ticker, '-', 1))
        left join em on em.event_ticker = mk.event_ticker
        left join vol on vol.market_id = mk.ticker
        left join oil on oil.market_id = mk.ticker""")
    con.execute("""create temp table m2 as
        select * exclude (filter_settled, result_raw, rules_primary),
          case when status in ('finalized', 'determined', 'settled') then filter_settled end settled_value,
          case when result_raw in ('yes', 'no', 'scalar') then result_raw
               when result_raw in ('void', 'voided') then 'void'
               when result_raw is not null then result_raw end result_flag
        from m""")


def main() -> None:
    con = duck("4GB", 3)
    con.execute(f"""create temp table ev as
        select * from read_parquet('{CAT}/events_meta/p*.parquet')
        qualify row_number() over (partition by event_ticker order by last_updated_ts desc nulls last, fetched_at desc) = 1""")
    build_category_map(con)
    sources = [f"'{CAT}/events/p*.parquet'", f"'{CAT}/historical/p*.parquet'"]
    if list((CAT / "tickers").glob("*.parquet")):
        sources.append(f"'{CAT}/tickers/*.parquet'")
    con.execute(f"""create temp table mk as
        select * from read_parquet([{','.join(sources)}], union_by_name=true)
        qualify row_number() over (partition by ticker
            order by updated_time desc nulls last, (source='live') desc, fetched_at desc) = 1""")
    # Traded totals from the tape (non-combo markets).
    con.execute(f"""create temp table vol as
        select market_id, sum(trades)::bigint trades, sum(contracts) contracts, sum(premium) premium,
               min(first_ts) first_trade_ts, max(last_ts) last_trade_ts, count(*) trade_days
        from read_parquet('{TAPE}/daily/*.parquet') group by 1""")
    con.execute(f"""create temp table oil as
        select market_id, arg_max(open_interest, day) oi_last, max(day) oi_last_day
        from read_parquet('{TAPE}/oi/*.parquet') group by 1""")
    con.execute(f"create temp view cmap as select * from read_parquet('{TABLES}/pm_category_map/kalshi.parquet')")
    con.execute("""create temp table em as
        select event_ticker, count(*) n_markets from mk group by 1""")
    market_rows(con)
    n, nk = con.execute("select count(*), count(distinct market_id) from m2").fetchone()
    assert n == nk, f"market_id not unique: {n} vs {nk}"
    out = TABLES / "pm_markets_kalshi.parquet"
    con.execute(f"""copy (select {MARKET_COLS} from m2 order by market_id) to '{out}' (format parquet, compression zstd)""")
    con.execute(f"""copy (select market_id, rules_primary from m where rules_primary is not null and volume_premium >= 1000
        order by market_id) to '{TABLES}/pm_market_rules_kalshi.parquet' (format parquet, compression zstd)""")
    # Events: every event the /events chain returned, with counts from the markets we hold.
    con.execute(f"""copy (
        select ev.event_ticker event_id, ev.series_ticker series_id, ev.title, nullif(ev.sub_title,'') sub_title,
          cmap.venue_category, coalesce(cmap.category, 'other') category,
          coalesce(a.n_markets, 0)::bigint n_markets,
          coalesce(ev.mutually_exclusive = 'True', false) and coalesce(a.n_markets, 0) > 1 is_multi,
          ev.mutually_exclusive = 'True' mutually_exclusive,
          a.open_ts, a.scheduled_close_ts, try_cast(ev.strike_date as timestamptz)::timestamp strike_ts,
          coalesce(a.volume_notional, 0) volume_notional, coalesce(a.volume_premium, 0) volume_premium,
          a.n_settled, 'kalshi' venue
        from ev left join cmap on cmap.series_id = ev.series_ticker
        left join (select event_id, count(*) n_markets, min(open_ts) open_ts, max(scheduled_close_ts) scheduled_close_ts,
                          sum(volume_notional) volume_notional, sum(volume_premium) volume_premium,
                          count(settled_value) n_settled
                   from m2 group by 1) a on a.event_id = ev.event_ticker
        order by event_id) to '{TABLES}/pm_events_kalshi.parquet' (format parquet, compression zstd)""")
    # Traded markets the catalogue does not hold: written for fetch_catalog.py tickers.
    miss = con.execute("""select market_id from vol anti join mk on mk.ticker = vol.market_id order by 1""").fetchall()
    (CAT / "missing_tickers.txt").write_text("\n".join(r[0] for r in miss))
    print("markets", n, "missing traded tickers", len(miss))
    print(con.execute(f"select count(*), count(distinct event_id) from '{TABLES}/pm_events_kalshi.parquet'").fetchall())


if __name__ == "__main__":
    main()
