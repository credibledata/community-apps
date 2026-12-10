"""Polymarket tags -> harmonised categories. Rules run in priority order; a market takes the first rule any of its
tag slugs (or, for old markets with no tags, its legacy `category` field, or its question text) matches.

The order matters: combos (conditional markets) first, then crypto and sports (they dominate counts and their tags are reliable), then mentions
(culture, so "Will Powell say 'crypto'" is not Fed or crypto), then the economic families, then US elections before
world (US races carry generic "politics" and "elections" tags), world before generic US politics.
"""

# (category, rule name, tag slugs, legacy category values, question regex or None); UNLESS below lists tags that
# stop a rule from matching (a market about the Strait of Hormuz tagged "economy" and "geopolitics" is world news)
RULES = [
    ("combos", "conditional and combo markets (one contract on two outcomes)",
     ["midterm-conditionals", "combos", "combo-markets", "parlays", "conditionals",
      "conditional-markets"], [], None),
    ("crypto", "crypto tags or crypto market config",
     ["crypto", "crypto-prices", "bitcoin", "ethereum", "solana", "xrp", "ripple", "dogecoin", "up-or-down", "bnb",
      "hype", "zcash", "stablecoins", "crypto-culture", "memecoins", "airdrops", "nft", "nfts", "defi", "pump-fun",
      "microstrategy", "eth", "btc", "sol", "crypto-policy", "token-launch", "fdv", "pre-market", "litecoin",
      "cardano", "polkadot", "chainlink", "avalanche", "tron", "sui", "toncoin", "pepe", "shiba-inu"],
     ["Crypto", "NFTs", "Coins"], None),
    ("sports", "sports or esports tags",
     ["sports", "sport", "esports", "euro-2024", "subway-series", "games", "soccer", "basketball", "nba", "nfl", "tennis", "football", "hockey", "nhl", "mlb",
      "baseball", "cricket", "ufc", "golf", "f1", "formula1", "formula-1", "mma", "boxing", "ncaa", "ncaa-basketball",
      "cfb", "epl", "premier-league", "counter-strike-2", "cs2", "dota-2", "league-of-legends", "valorant", "chess",
      "olympics", "world-cup", "fifa-world-cup", "super-bowl", "wnba", "rugby", "cycling", "nascar", "pga-tour",
      "wimbledon", "us-open", "atp", "wta", "la-liga", "bundesliga", "serie-a", "ligue-1", "ucl", "uel", "mls",
      "march-madness", "darts", "snooker", "horse-racing", "kentucky-derby", "aussie-rules", "afl"],
     ["Sports", "NBA Playoffs", "Olympics", "Chess", "Esports"], None),
    ("culture", "mentions markets (what someone will say or post)",
     ["mention-markets", "mentions", "politics-mentions", "tweets-markets", "elon-tweets", "earnings-calls-mentions",
      "what-will-x-say"], [], None),
    ("fed", "Fed, FOMC and rates",
     ["fed", "fed-rates", "fomc", "interest-rates", "jerome-powell", "powell", "fed-chair", "federal-reserve",
      "rate-cuts", "rate-hike"], [], r"\b(fed|fomc|federal reserve|fed funds|interest rates?)\b"),
    ("economy", "macro data, recession, tariffs and trade",
     ["economy", "economics", "economic-policy", "cpi", "inflation", "jobs", "jobs-report", "nonfarm-payroll",
      "unemployment", "gdp", "recession", "tariffs", "trade-war", "ism", "pce", "macro", "global-rates", "ecb", "boe",
      "boj"],
     ["Economics"], r"\b(cpi|inflation|unemployment rate|nonfarm|payrolls|gdp|recession)\b"),
    ("markets_finance", "stocks, indexes, commodities, companies",
     ["finance", "financials", "stocks", "equities", "business", "ipos", "ipo", "commodities", "oil", "gold", "silver",
      "natural-gas", "earnings", "corporate-financials", "indicies", "indices", "sp500", "s-p-500", "nasdaq", "dow",
      "finance-updown", "gpu-prices", "compute", "pyth-finance", "etf", "forex", "gbpusd", "eurusd", "daily-close",
      "acquisitions", "mergers", "banks", "banking-industry",
      "derivatives", "capital-expenditures", "ceo", "treasuries", "bonds", "usa500", "usa100", "dax", "nvda", "nflx",
      "h100", "h200", "b200", "b300", "ornn"],
     ["Business", "Finance"], None),
    ("elections_us", "US elections: presidential, midterms, primaries, governors, mayors",
     ["us-election", "us-elections", "us-presidential-election", "elections-2024", "2024-election",
      "presidential-election", "midterms", "midterm-elections", "2026-midterms", "senate-elections", "house-elections",
      "governor", "governor-elections", "gubernatorial", "primaries", "us-primaries", "primary-elections",
      "democratic-primary", "republican-primary", "electoral-college", "swing-states", "nyc-mayor", "mayoral-elections",
      "chicago-mayor", "pennsylvania-primary", "senate-races", "house-races", "us-house", "us-senate",
      "battleground-states", "2028-election", "2028-presidential-election", "popular-vote", "vp-pick",
      "running-mate", "house-control", "senate-control", "balance-of-power", "deprec-us-election",
      "midterms-control", "us-presidential-election-2024", "2024-us-presidential-election", "2024-presidential-election",
      "swing-state", "margin-of-victory"],
     [], None),
    ("world", "world politics, geopolitics and non-US elections",
     ["geopolitics", "world", "world-elections", "global-elections", "middle-east", "ukraine", "russia", "israel",
      "iran", "china", "taiwan", "gaza", "hamas", "hezbollah", "israel-x-iran", "foreign-policy", "nato", "europe",
      "uk", "uk-election", "france", "germany", "canada", "india", "brazil", "mexico", "venezuela", "north-korea",
      "south-korea", "japan", "military", "military-action", "military-strikes", "diplomacy", "diplomacy-ceasefire",
      "ceasefire", "peace-deal", "war", "coups", "purges", "putin", "zelensky", "netanyahu", "xi-jinping", "xi",
      "khamenei-out", "pope", "pope-leo-xiv", "vatican", "world-affairs", "israel-election", "romania",
      "romania-election", "poland", "argentina", "colombia", "ethiopia", "syria", "lebanon", "yemen", "houthis",
      "bab-el-mandeb", "south-africa", "australia", "local-elections", "main-election"],
     ["Global Politics", "World", "Ukraine & Russia"], None),
    ("politics_us", "US politics: Trump, Congress, courts, cabinet",
     ["politics", "us-politics", "us-current-affairs", "trump", "trump-presidency", "congress", "scotus",
      "supreme-court", "doge", "biden", "white-house", "cabinet", "trump-cabinet", "epstein", "impeachment",
      "executive-orders", "immigration", "deportation", "us-government", "senate", "house", "democrats",
      "republicans", "pardons", "gov-shutdown", "government-shutdown", "debt-ceiling", "trump-xi", "trump-putin", "trump-iran", "elections", "polls", "approval-rating",
      "ilhan-omar", "zohran-mamdani", "marco-rubio", "rfk", "vance", "musk-politics"],
     ["US-current-affairs", "Politics", "US Politics"], None),
    ("weather_climate", "weather, temperature, storms, climate",
     ["weather", "daily-temperature", "highest-temperature", "lowest-temperature", "climate", "climate-science",
      "snow-storm", "hurricanes", "hurricane", "earthquakes", "natural-disasters", "global-temp", "temperature",
      "precipitation", "snow"], [], None),
    ("science_tech", "AI, tech companies' products, science, space, health",
     ["tech", "ai", "science", "space", "spacex", "nasa", "openai", "anthropic", "claude", "gemini", "deepseek",
      "chatgpt", "gpt-5", "ai-models", "ai-benchmarks", "ai-rankings", "ai-math", "ai-bubble", "google", "x-ai",
      "grok", "sonnet", "math", "riemann-hypothesis", "millennium-prize", "cryptography", "encryption", "quantum",
      "pandemic", "covid", "coronavirus", "health", "medicine", "biotech", "pharma", "bird-flu", "measles",
      "starship", "aliens", "uap", "robotics", "self-driving", "apps", "app-store", "downtime"],
     ["Science", "Tech", "Coronavirus", "AI", "Space"], None),
    ("culture", "entertainment, awards, media, celebrities, gaming",
     ["pop-culture", "culture", "movies", "music", "awards", "oscars", "oscars-2027", "grammys", "emmys",
      "golden-globes", "tv", "celebrities", "entertainment", "youtube", "mrbeast", "spotify", "box-office",
      "time-poty", "poty", "magazine", "gaming", "video-games", "game-awards", "gta", "gta-streamers", "streamer",
      "live-streams", "ishowspeed", "kai", "tweets", "elon-musk", "religion", "eurovision", "sanremo", "netflix",
      "taylor-swift", "kanye", "drake", "kardashians", "best-of-2026", "thanksgiving", "christmas", "views",
      "collectibles", "sothebys", "fashion", "books", "nobel-prize", "nobel", "reality-tv", "the-bachelor",
      "survivor", "rankings"],
     ["Pop-Culture", "Pop Culture", "Art", "Entertainment", "Poker"], None),
]

UNLESS = {
    "economy": ["geopolitics", "military-strikes", "middle-east", "military-action", "china", "trump-xi",
                "trump-xi-summit", "congress", "gov-shutdown", "government-shutdown"],
    "markets_finance": ["politics", "elections", "geopolitics", "world", "global-elections", "movies", "entertainment",
                        "hollywood", "film-industry", "box-office", "movie-gross"],
}

CATEGORIES = ["politics_us", "elections_us", "world", "economy", "fed", "markets_finance", "crypto", "sports",
              "combos", "weather_climate", "culture", "science_tech", "other"]


def sql_case(tags="tag_slugs", legacy="category", question="question"):
    """A SQL CASE over a row with a list of tag slugs, the legacy category and the question text."""
    parts = []
    for cat, _, slugs, leg, rx in RULES:
        conds = []
        lst = ",".join("'" + s.replace("'", "''") + "'" for s in slugs)
        conds.append(f"list_has_any({tags}, [{lst}])")
        if leg:
            conds.append(f"{legacy} in ({','.join(chr(39) + x + chr(39) for x in leg)})")
        cond = " or ".join(conds)
        if cat in UNLESS:
            ul = ",".join("'" + x + "'" for x in UNLESS[cat])
            cond = f"({cond}) and not list_has_any({tags}, [{ul}])"
        parts.append(f"when {cond} then '{cat}'")
    # question-text fallbacks run only after every tag rule failed
    for cat, _, _, _, rx in RULES:
        if rx:
            parts.append(f"when regexp_matches(lower({question}), '{rx}') then '{cat}'")
    return "case " + " ".join(parts) + " else 'other' end"


def rule_index_case(tags="tag_slugs", legacy="category"):
    parts = []
    for i, (cat, _, slugs, leg, _) in enumerate(RULES):
        lst = ",".join("'" + s + "'" for s in slugs)
        cond = f"list_has_any({tags}, [{lst}])"
        if leg:
            cond += f" or {legacy} in ({','.join(chr(39) + x + chr(39) for x in leg)})"
        if cat in UNLESS:
            ul = ",".join("'" + x + "'" for x in UNLESS[cat])
            cond = f"({cond}) and not list_has_any({tags}, [{ul}])"
        parts.append(f"when {cond} then {i}")
    return "case " + " ".join(parts) + " else null end"


def map_rows():
    """One row per (rule, key): the checkable mapping table."""
    out = []
    for i, (cat, name, slugs, leg, rx) in enumerate(RULES):
        if cat in UNLESS:
            name = name + " (not when tagged " + ", ".join(UNLESS[cat]) + ")"
        for s in slugs:
            out.append({"venue": "polymarket", "key_type": "tag_slug", "key": s, "category": cat, "priority": i + 1,
                        "rule": name})
        for s in leg:
            out.append({"venue": "polymarket", "key_type": "legacy_category", "key": s, "category": cat,
                        "priority": i + 1, "rule": name})
        if rx:
            out.append({"venue": "polymarket", "key_type": "question_regex", "key": rx, "category": cat,
                        "priority": 100 + i, "rule": name + " (question text, only when no tag rule matched)"})
    out.append({"venue": "polymarket", "key_type": "default", "key": "*", "category": "other", "priority": 999,
                "rule": "no rule matched"})
    return out
