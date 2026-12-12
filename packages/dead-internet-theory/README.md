# Is the internet dead? Testing the dead internet theory

The dead internet theory says most of the internet is now bots and AI-generated content, and that people are
quietly leaving. This app puts what organisations report beside what open data can measure, one domain at a time,
and says for each whether the claim holds.

## The questions

1. **Is most web traffic now bots?** Bot-mitigation and CDN vendors publish yearly shares of automated traffic.
   Answered by their reported figures, side by side for the same year with who is counting and what they sell,
   against Wikimedia's own split of page views into user, spider and automated agents (monthly since 2016; the
   automated class starts April 2020). Baseline: the years before generative AI, 2016 to 2022.
   *Answer: partly true.* Vendors disagree for the same year (Imperva/Incapsula about half, Cloudflare, Akamai and F5
   lower), each counting its own customers' traffic. On Wikimedia, bots made 51.1% of page views from January to
   November 2026, against 20.7% in the same months of 2019 (`wikimedia -> headline`), while views by people fell 22.0%.
   Datasets: reported vendor figures; Wikimedia page views. Baseline: 2019 and the years before.
2. **Are AI crawlers taking over?** Reported crawler shares from network operators, against Wikimedia spider and
   automated views. Baseline: 2016 to 2022 spider share.
   *Answer: true, and rising.* Cloudflare reports AI crawlers taking many pages per visitor sent back; on Wikipedia
   both declared bots and bots disguised as people grew, the disguised share most since 2022
   (`wikimedia -> by_year`). Datasets: Cloudflare figures; Wikimedia page views by agent.
3. **Are social platforms full of fake accounts?** Platform enforcement counts (accounts actioned or removed), which
   measure what was caught, not what exists. Baseline: each platform's own earlier quarters.
   *Answer: not measurable from open data.* TikTok and LinkedIn publish removal counts, which are enforcement,
   not prevalence; Meta's own estimate of false accounts (about 5% of monthly users) is from FY2023, filed
   2 February 2024, and has not been updated. Meta, TikTok and YouTube removals per quarter (`reported ->
   removals_by_quarter`) show what each caught, not how many fake accounts exist. Pew Research Center's 66% (tweeted
   links to popular sites posted by suspected bots, July to September 2017) is dated. Dataset: reported figures.
4. **Is music and writing now mostly AI-made?** Deezer's dated statements on AI tracks, Graphite's monthly AI share of
   new articles, NewsGuard's count of AI news sites, against PubMed abstracts that use words that mark AI-written
   text ("delve") beside a control word. Baseline: 2010 to 2022 rates.
   *Answer: some truth, often overstated.* Spotify's 75 million removed tracks are spam, not AI music; Ahrefs' 74%
   is pages with any AI text, and far fewer are wholly AI. In PubMed, "delve" jumped after ChatGPT's release against
   a flat control word (`pubmed -> rates_by_year`); 2026 is partial. The "Europol 90% by 2026" line is a forecast
   Europol quoted from a 2020 book, not its own estimate. Deezer (15 October 2026) reports about 90,000 fully AI tracks
   delivered a day, but those draw at most about 3% of streams: uploads yes, listening no. Datasets: reported figures; PubMed.
5. **Are people posting less?** Stack Overflow questions per month and Wikipedia edits by registered and anonymous
   people against bots. Baseline: 2015 to 2019.
   *Answer: mixed.* Questions on Stack Overflow collapsed from 2019 to 2026 (`stackoverflow -> by_year_jan_nov`), as people
   asked chatbots instead, but edits by people on Wikipedia fell only 1.8% (January to November, 2026 against
   2019). Datasets: Stack Exchange API; Wikimedia edits. GH Archive shows bots making a growing share of public GitHub activity up to December 2025
   (`gharchive -> by_month_kept`); 2026 is left out because the public feed changed what it carries. Views of the "Dead Internet theory" article show when
   the theory was in the news.

Interest in the theory itself: monthly views of the English "Dead Internet theory" article.


## Sources (measured data)

| Dataset | Publisher | Terms, as its page states them | Source | Fetched | Rows kept | Shaping |
|---|---|---|---|---|---|---|
| Page views by agent, monthly | Wikimedia Foundation, Analytics (Pageviews API) | "CC0" for the pageview data, per the Analytics datasets page (to confirm on About) | https://wikimedia.org/api/rest_v1/metrics/pageviews/aggregate/ | 2026-12-12 | 18,810 (all-projects, Wikidata, Commons, 52 Wikipedias × user/spider/automated, 2016-01 to 2026-11) | as published; `automated` exists only from 2020-04 |
| Edits by editor type, monthly | Wikimedia Foundation (Edits API) | as above | https://wikimedia.org/api/rest_v1/metrics/edits/aggregate/ | 2026-12-12 | 44,177 (same projects × user/anonymous/group-bot/name-bot, 2010-01 to 2026-11) | project names mapped to the pageviews form; stored with page views in one long table (`metric`, `agent`, `value`) |
| "Dead Internet theory" article views | Wikimedia Foundation (per-article Pageviews API) | as above | https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/ | 2026-12-12 | 46 months (2023-03, when the article was created, to 2026-12, partial) | the two title spellings summed; user agent only |
| PubMed records per year by word | US National Library of Medicine, NCBI E-utilities | NLM: PubMed data free to use (to confirm on About) | https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi (rettype=count) | 2026-12-12 | 270 (2000-2026 × 10 terms) | counts as returned; `[tiab]` title/abstract search, `[dp]` publication year |
| Stack Overflow questions per month | Stack Exchange API | content CC BY-SA; API terms of use | https://api.stackexchange.com/2.3/questions?site=stackoverflow&filter=total | 2026-12-12 | 221 months, 2008-08 to 2026-12 (partial) | none |
| GitHub public events by bot accounts | GH Archive | "data is licensed under CC-BY" per gharchive.org (to confirm on About) | https://data.gharchive.org/YYYY-MM-15-12.json.gz | 2026-12-12 | 143 sampled hours, 2015-01 to 2026-11 | one hour a month (the 15th, 12:00 UTC); counted, not kept |

Managed tables in the `community` database: `dead_internet_theory__wikimedia` (62,987 rows), `__projects` (55),
`__pubmed` (270), `__stackoverflow` (221), `__gharchive` (143), `__article_views` (46).

Found while shaping: from January 2026 GH Archive's bot-app events fall from about a third of events to under a
tenth while total events hold steady; actors collapse in 2026-08, and from 2026-09 the sampled hours hold far fewer
events (3,192 in 2026-10). That points to a change in what GitHub's public feed carries, not bots leaving, so the
app ends the series at December 2025 (`archive_changed` in the model).

## Reported figures

`pipeline/reported.csv` (155 rows, loaded as `dead_internet_theory__reported_v2` in the `community` database) holds
figures organisations published about themselves or their customers: Imperva/Incapsula, Cloudflare, Akamai and F5 bot
shares; Meta 10-K false-account estimates (the last is FY2023, filed 2024-02-02); LinkedIn and TikTok fake-account
enforcement; Spotify, Ahrefs, Graphite and NewsGuard. Added since the first load:

| Reporter | What | Source | Published |
|---|---|---|---|
| Meta, Community Standards Enforcement Report | Fake accounts actioned on Facebook, quarterly, 2017 Q4 to 2026 Q2 (enforcement) | https://transparency.meta.com/reports/community-standards-enforcement/fake-accounts/facebook/ | quarterly |
| YouTube, Google Transparency Report | Channels removed, quarterly, 2019 Q1 to 2026 Q3 (enforcement) | https://transparencyreport.google.com/youtube-policy/removals | quarterly |
| Deezer newsroom | Fully AI tracks delivered per day, share of deliveries on peak days, share of streams | https://newsroom-deezer.com/2026/10/ai-music-detection-time-best-inventions-2026/ | 2026-10-15 |
| Pew Research Center | 66% of tweeted links to popular sites posted by suspected bots, summer 2017 | https://www.pewresearch.org/short-reads/2018/04/09/5-things-to-know-about-bots-on-twitter/ | 2018-04-09 | Each row records the URL actually read, the edition, a short quote and a caveat. They are
never joined to the measured data. `pipeline/merge_reported.py` builds the file from `pipeline/reported_parts/`.

The "Europol 90% by 2026" line: Europol's 2022 deepfakes report (archived April 2022 PDF, p. 5) says "Experts
estimate that as much as 90 % of online content may be synthetically generated by 2026", citing Nina Schick's 2020
book; the edition Europol serves now drops the sentence. See `pipeline/reported_parts/europol_trace.md`.

Still missing: an example page that misattributes the 90% to Europol (web search was not available to this build);
Barracuda, Arkose Labs, HUMAN and Fastly bot figures (behind sign-up forms or pages we could not read); YouTube's
counts are channel removals, not how many fake accounts or AI videos it has.

## The card

- The thing: a robot at a keyboard, typing into a browser.
- The place: a globe of the web, its links half lit.
- The unit, arranged by the data: 100 page views as 100 figures, 51 robots and 49 people (bots' 51.1% share of
  Wikimedia page views, January to November 2026, `wikimedia -> headline`). Picked: it names the subject and is true.

Built by Credible's app-builder.
