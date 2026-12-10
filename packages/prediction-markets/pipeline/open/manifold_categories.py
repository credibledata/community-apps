"""Map Manifold topic slugs to the harmonised categories in design/DESIGN.md.

A market takes the highest-priority category among its topics. The rule that matched is kept so the mapping
can be checked (pm_category_map). Slugs are matched whole, or by a dash-separated token for short words.
"""
PRIORITY = ["elections_us", "fed", "economy", "crypto", "weather_climate", "sports", "markets_finance", "world",
            "politics_us", "science_tech", "culture", "other"]

EXACT = {
    "elections_us": {"us-congressional-elections-2024", "2024-gop-primaries", "us-2022-elections", "nikki-haley", "2024-us-presidential-election", "2024-us-election", "2024-republican-primaries", "2024-primaries",
                     "2026-us-election", "2026-midterms", "26-midterm-contest", "2028-us-presidential-election",
                     "2028-election", "us-elections", "future-us-presidents", "2022-us-midterms", "us-midterms",
                     "midterms", "us-presidential-election", "2024-democratic-primaries", "us-senate-elections",
                     "us-house-elections", "governor-elections", "electoral-college", "2026-senate", "2026-house",
                     "2028-democratic-primary", "2028-republican-primary"},
    "fed": {"federal-reserve", "fed", "fomc", "interest-rates", "jerome-powell", "fed-rates"},
    "economy": {"economics-default", "inflation", "global-macro", "recession", "gdp", "unemployment", "jobs-report",
                "cpi", "economy", "us-economy", "tariffs", "trade-war", "housing-market"},
    "crypto": {"ftx", "sbf-trial", "sbf", "crypto-speculation", "crypto-prices", "bitcoin", "bitcoin-maxi", "ethereum", "cryptocurrency",
               "ftx-liquidity-crisis-nov-2022", "crypto", "solana", "dogecoin", "-sircryptomind-crypto-stock"},
    "weather_climate": {"natural-disasters", "extreme-weather", "weather", "climate", "climate-change", "hurricanes", "environment-243810591da2",
                        "temperature", "global-warming"},
    "sports": {"uefa", "2023-womens-world-cup", "rugby", "rugby-union", "tour-de-france", "athletics", "fighting", "march-madness-2024", "euros-2024", "bundesliga-c6b3a5db36d2", "league-of-legends", "sports-default", "soccer", "football", "nfl", "nba", "basketball", "premiere-league", "formula-1",
               "baseball", "mlb", "hockey", "nhl", "chess", "college-football", "college-basketball", "march-madness",
               "tennis", "golf", "cricket", "olympics", "2024-summer-olympics", "uefa-champions-league", "la-liga",
               "mma", "ufc", "combat-sports", "boxing", "motorsports", "road-bicycle-racing", "esports",
               "2022-fifa-world-cup", "super-bowl", "nfl-futures", "premier-league-20232024", "campeonato-brasileiro-2023",
               "soccer-friendlies", "sports-betting", "world-cup", "2026-fifa-world-cup", "wnba", "f1"},
    "markets_finance": {"ftse-100", "sp-500-439f18dbc885", "stock-marketweekly", "nifty", "startups", "stocks", "finance", "tech-stocks", "stock-marketdaily", "nasdaq", "wall-street-bets",
                        "sp-500", "stock-market", "business", "commodities", "oil", "gold"},
    "world": {"poland", "nato", "spain", "uk-conservative-party", "german-politics", "new-zealand", "china-taiwan-potential-conflict", "who-does-xi-think-he-is", "terrorism", "world-leaders", "world-default", "ukrainerussia-war", "israel", "wars", "russia", "israelhamas-conflict-2023", "china",
              "geopolitics", "ukraine", "arabisraeli-conflict", "uk-politics", "uk", "europe", "india", "asia",
              "taiwan", "germany", "european-union", "middle-east", "palestine", "military", "nuclear-risk", "canada",
              "japan", "australia", "brazil-3292d24d179f", "elections-world", "vladimir-putin", "israeli-politics",
              "hawsbollah", "uk-2024-general-election-constituen", "iran", "france", "venezuela", "gaza",
              "north-korea", "south-korea", "mexico", "africa", "world-elections"},
    "politics_us": {"scotus", "us-congress", "us-senate", "democratic-party", "ron-desantis", "trial-of-the-century", "us-politics", "politics-default", "donald-trump", "magaland", "the-life-of-biden", "118th-congress",
                    "119th-congress", "supreme-court", "trump-indictments", "joe-biden", "kamala-harris", "congress",
                    "united-states", "speaker-of-the-house-election", "trump-administration", "doge", "us-government",
                    "jimmy-carter", "elon-musk-14d9d9498c7e"},
    "science_tech": {"physics", "biology", "mars", "github", "microsoft", "gpu", "apple-vision-pro", "iphone", "virtual-reality", "robotics", "meta-facebook", "public-health", "big-tech", "starship-launch-party", "technology-default", "ai", "openai", "science-default", "space", "spacex", "space-exploration",
                     "technical-ai-timelines", "ai-safety", "apple", "internet", "mathematics", "programming", "llms",
                     "chatgpt", "gpt4-speculation", "gpt5-speculation", "agi", "superconductivity", "lk99", "rockets",
                     "moon", "medicine", "health", "biotech", "longevity", "covid-d7a9361d772d", "selfdriving-vehicles",
                     "google-ef2cf716540e", "nvidia", "energy", "nuclear", "twitter", "sam-altman", "ai-impacts",
                     "ai-alignment", "ai-risk", "openai-crisis", "tesla", "aviation", "automotive", "ai-model-releases",
                     "anthropic", "competition-math", "social-media"},
    "culture": {"cinema", "awards-shows", "streaming-b160dddff0ab", "vtubers", "entertainment", "movies", "music-f213cbf1eab5", "television-film", "tv", "celebrities", "boxoffice",
                "books", "anime", "manga", "video-games", "gaming", "youtube", "taylor-swift", "hollywood", "nintendo",
                "magic-the-gathering", "podcasts", "culture-default", "music-artists", "entertainment-12ba84d9b720",
                "one-piece-stocks", "oscars", "academy-awards", "grammys", "eurovision", "awards", "music"},
}
TOKENS = {  # a dash-separated token anywhere in the slug
    "elections_us": {"midterm", "midterms"},
    "fed": {"fomc", "fed"},
    "crypto": {"crypto", "bitcoin", "ethereum", "btc", "eth"},
    "sports": {"nfl", "nba", "mlb", "nhl", "ufc", "soccer", "football", "basketball", "baseball", "hockey", "tennis",
               "olympics", "f1"},
    "science_tech": {"ai", "gpt", "llm", "spacex"},
    "culture": {"oscars", "grammys", "movies", "music", "anime"},
}


def classify(slug: str):
    """(category, rule) for one topic slug, or (None, None) when no rule matches."""
    for cat in PRIORITY:
        if slug in EXACT.get(cat, ()):
            return cat, f"exact:{slug}"
    toks = set(slug.split("-"))
    for cat in PRIORITY:
        hit = toks & TOKENS.get(cat, set())
        if hit:
            return cat, f"token:{sorted(hit)[0]}"
    return None, None


def rank(cat: str) -> int:
    return PRIORITY.index(cat)
