
## 1. Share of all web traffic that is automated / Imperva (Thales) Bad Bot Report, by data year

What a reader must know. Imperva, now part of Thales (Thales announced the 2024 edition), sells bot protection, and the series is the mix of traffic on its own customers' sites, built from requests its product classified ("hundreds of billions of blocked bad bot requests, anonymized over thousands of domains" in the 2022 report). The definition of the denominator drifts: "all website traffic" (2019), "all traffic across web, mobile, and APIs" (2021), "all observed web traffic" (2025). The restated chart does not match the original reports in three places: 2015 bad bots are 15% in the chart against 18.6% in the original table (and the chart's 2015 column sums to 96), 2023 is 33% in the chart against 32% in the text, and the 2023 look back says good bots "grew from 20.98% to 36.32%" in 2014 although it gives 19.4% for 2013. Use the original tables, not the chart.


## 1. Share of all web traffic that is automated / Imperva Incapsula Bot Traffic Report (a second Imperva series for 2012 to 2016)

What a reader must know. This series counts visits (sessions) over one 90-day window each year, on sites using Incapsula's CDN (the 2013 sample says "from all available plans (Free to Enterprise)"). I found no edition after 2016. For 2014 to 2016 Imperva therefore has two published answers for the same years: humans at 40.9%, 54.4% and 61.3% in the Bad Bot Report series, and at 44% (100 minus 56), 51.5% and 48.2% (100 minus 51.8) here. The good and bad split for 2016 is only in an infographic image and was not read.


## 1. Share of all web traffic that is automated / Other vendors and networks

What a reader must know. Every organisation here sells bot defence or a network that includes it, and each measures only its own customers. For the same period they disagree by a factor of two or more: for 2023 Imperva says 49.6% bots, Cloudflare 31.2%, Barracuda nearly 50% with bad bots falling, and Arkose 73% malicious. Barracuda's bad bot share falls from 39% to 24% over the years in which Imperva's rises from 27.7% to 37%. The units differ too: Imperva and Fastly count requests seen by their security products, Incapsula counted visits, Cloudflare counted all HTTP requests in its 2022 to 2024 figures, and its 2025 Year in Review reports requests for HTML pages, where the bot share is much higher than its "about 30%" for all requests. None of these is a share of bandwidth, of time spent, or of content. Cloudflare's jump from about 30% to 57.5% between mid 2025 and June 2026 is across that change of measure, so it is not one series.


## 2. AI crawlers specifically

What a reader must know. Declared AI crawlers are a small share of requests wherever a network counts everything: 4.2% of HTML requests on Cloudflare in 2025, nearly 1% of bot traffic on Akamai, 8% of the 1% of bots Fastly calls wanted. The large numbers (65% at Wikimedia, 70% at Diaspora, 97% at GNOME) come from single operators of content-heavy sites and measure cost or load, not a share of the web; they also include scrapers that hide their identity, which the network figures put under "unverified" or "unwanted" bots instead. Cloudflare's shares "by crawler" use three different denominators in three posts (AI-only crawlers, a cohort of AI and search crawlers, and all Verified Bots), so GPTBot is 30%, 7.7% or 7.5% depending on the table. Cloudflare sells AI crawler blocking and a pay-per-crawl product, and Fastly and Akamai sell bot management.


## 3. Fake accounts and spam removed by platforms / Meta

Data file: https://transparency.meta.com/reports/community-standards-enforcement/ has a "Download (CSV)" control. Format: one CSV (`app,policy_area,metric,period,value`), about 430 KB, current file name `CSER-2026_Q2.csv`, covering 2017Q4 to 2026Q2. The old direct address https://transparency.meta.com/sr/community-standards/ (earlier https://transparency.fb.com/sr/community-standards/) returned a zip until at least 2025-04-14 and now returns an HTML error page (HTTP 200, title "Error"); the last archived zip is https://web.archive.org/web/20250414190450/https://transparency.meta.com/sr/community-standards/ (CSER-2024_Q4). Today the file is delivered by the page's own data query (`TransparencyReportCSERRootCSVQuery`, POST to https://transparency.meta.com/api/graphql/, no login), which was confirmed to return the file on 2026-12-11. License or terms line beside the download: none found in the page data.


## 3. Fake accounts and spam removed by platforms / TikTok

Data file: https://sf16-va.tiktokcdn.com/obj/eden-va2/zkyhviozhk_YLNJ/ljhwZthlaukjlkulzlp/2026_Q2/26Q2USexcl/2026Q2_CGER_English.zip (linked from the "Download data" button on https://www.tiktok.com/safety/en/transparency/cg-report). Format: zip, 0.9 MB, holding one long-format CSV (`Metric,Period type,Period,Policy type,Issue,Task type,Task,Location,Market,Result`, 114,923 rows, 15 MB unzipped, quarters Jul-Sep 2020 to Apr-Jun 2026), a README, a narrative PDF and dashboard templates. Counts are stored with a trailing `.0`, dropped here. License or terms line: none found beside the button or in the README.


## 3. Fake accounts and spam removed by platforms / YouTube (Google)

Data file: none found. https://transparencyreport.google.com/youtube-policy/removals has no download button for this report (other Google Transparency Report sections do link zips under https://storage.googleapis.com/transparencyreport/). The page reads public JSON, one small response per quarter, from `https://transparencyreport.google.com/transparencyreport/api/v3/youtubepolicy/<endpoint>?period=2026Q3` (endpoints used here: totalchannelsremoved, channelremovalsbyreason, videoremovalsbyreason, commentsremoved, commentsremovedbyreason; period list at `https://transparencyreport.google.com/transparencyreport/api/v3/youtubepolicy/periodlistenhanced`). Each response starts with the line `)]}'` before the JSON. Reason codes are numbers; the labels come from the site's own script. License or terms line: none found.


## 3. Fake accounts and spam removed by platforms / LinkedIn

Data file: none found. https://about.linkedin.com/transparency/community-report shows each half year as a chart image (SVG) inside a tab; the current page carries Jul-Dec 2021 to Jan-Jun 2026 and older half years survive only in web.archive.org copies. Figures above were read from the chart labels, so they carry LinkedIn's own rounding (M and K). License or terms line: none found.


## 3. Fake accounts and spam removed by platforms / X (Twitter)

Data file: Twitter published per-report CSVs and zips until the Jul-Dec 2021 report. The platform manipulation CSV read here: https://web.archive.org/web/20211207091202/https://transparency.twitter.com/content/dam/transparency-twitter/download/2020-jul-dec/Twitter_Transparency-PlatformManipulation_Jul-Dec-2020.csv (250 bytes, half years Jan 2018 to Dec 2020). Full report zips exist in the archive for Jan-Jun 2021 (`.../download/2021-jan-jun/Twitter_Transparency_Report-19_Jan-Jun-2021.zip`, 33 MB) and Jul-Dec 2021 (`.../download/2021-jul-dec/Twitter-Transparency-Report-20-Jul-Dec-2021.zip`, 50 MB); both are over the size limit for this task and were not opened. X's Global Transparency Reports for 2024 are PDFs only: https://transparency.x.com/content/dam/transparency-twitter/2024/x-global-transparency-report-h1.pdf and https://transparency.x.com/content/dam/transparency-twitter/2025/x-global-transparency-report_h2_2024.pdf. transparency.x.com answers scripted requests with HTTP 403, so the PDFs were read from web.archive.org. License or terms line: none found.


## 3. Fake accounts and spam removed by platforms / Reddit

Data file: only for the 2020 report: https://redditinc.com/hubfs/Reddit%20Inc/CSV/2020-Reddit-Transparency-Report-Data.csv (CSV, 9 KB, section headings followed by label and value rows). The link sits in the site navigation of most report pages. Every other report is an HTML page with chart images; from 2022 on the spam chart shows percentages only. License or terms line: none found.


## 4. AI-generated music and streaming

What a reader must know to compare these figures:

- Deezer counts tracks arriving at Deezer ("delivered", "uploaded", "received" are used for the same thing), not what people listen to. The detector is Deezer's own, covers only "fully AI-generated" music (Suno and Udio style output, not AI-assisted work), and has been sold under licence since January 2026, so Deezer is both the counter and a vendor. Its own listening figures are small: about 0.5% of streams in the 2025 statements and "between 1% and 3%" from January 2026. The fraud share is an upper bound ("up to 70%", then "up to 85% ... depending on the month"), though Deezer's own headlines sometimes drop the "up to". The "more than 50%" of 2026 is a peak-day or peak-level figure for June 2026, not an average.

- Deezer and Luminate do not share a denominator. Dividing Deezer's daily AI counts by its stated shares (my arithmetic) implies total daily deliveries to Deezer rising from about 100,000 in January 2025 to about 180,000 in mid 2026, while Luminate reports 106K new ISRCs a day delivered to services across the industry in 2025. The two series cannot be combined without an explanation neither source gives.

- Spotify's 75 million is "spammy tracks" of every kind removed in 12 months, and its 50 million is tracks kept out of recommendations in 2026. Neither is a count of AI tracks. Fraud shares also differ by who counts: the French CNM range of 1% to 3% is fraud that platforms themselves detected in France in 2021 (a floor, three platforms, three methods); Deezer's 7% (2022) and 8% (2025) is Deezer's own global detection; Beatdapp's "at least 10%" comes from a company that sells fraud detection and has no published method. The CISAC numbers are forecasts.


## 5. AI-generated text on the web / The "90% synthetic by 2026" claim, traced

Europol did not estimate anything. Its April 2022 deepfakes report carried one sentence saying "experts estimate" that as much as 90% of online content "may be synthetically generated by 2026", and the only source was a footnote to Nina Schick's 2020 book, with no page and no method. The earliest forms of the claim found here are narrower: in November 2020 Al Jazeera described Schick predicting that 90 percent of online videos would be synthetic in five to seven years, and in April 2021 she said on a podcast that "some experts who I was talking to" think up to 90% of audiovisual content will be synthetic by the end of the decade, calling it "a really punchy stat". Europol reissued the report in January 2024 with the sentence deleted, and its publication page says the statement came "from an inaccurate source". Articles in 2025 and 2026 still write that Europol "estimated" or "predicted" 90% by 2026, and the scope has drifted from synthetic video, to all synthetic media, to "generated by AI".

What a reader must know to compare the figures in this section:

- "AI content" means different things. Graphite counts an article only when more than half of it is predicted AI. Ahrefs counts a page when any part is, which is why its figure is 74.2% while only 2.5% of the same pages are "pure AI". Pew uses a low threshold on a 0 to 1 score and measures all pages in a crawl, old and new, which is why its figure is 10% while its figure for pages dated after ChatGPT is 35%. Liang et al. estimate a share of text across a whole corpus and do not label single documents. Thompson et al. measure machine translation, not generative AI.

- Every share rests on a detector, and the error rates are mostly self-reported. Graphite states a 4.2% false positive rate for Surfer, and its own pre-ChatGPT months read about 1% to 10% AI, so early values are noise. Brooks et al. calibrate to 1% false positives and call their result a lower bound. Pew says its 2021 and 2022 values of about 1% are likely misclassified human text. Originality.ai publishes no error rate on the study pages read here, and Wired reports its chief executive describing a 3.4% reading on 2018 text as the false positive rate.

- Several sources sell what they measure with. Originality.ai, Pangram, GPTZero and Copyleaks sell AI detectors. Surfer and Ahrefs sell SEO tools and each has its own detector. Graphite is an SEO agency. NewsGuard sells ratings and its count is a list of sites it has found, not a share of anything, and its label changed twice (Unreliable AI-Generated News, then Undisclosed AI-Generated News in late 2025, then AI Content Farm in March 2026). Pew, Liang et al., Brooks et al. and Dolezal et al. are the sources here with no product to sell. Pew and Dolezal et al. still depend on Pangram models (Pew on the open-weight one, Dolezal et al. on the commercial one, with a Pangram grant for API use), and Russell et al. has Pangram staff as co-authors.


## 6. Reddit and social posts written by bots or AI

What a reader must know to compare these figures:

- Measured with a stated method, by researchers with nothing to sell: Varol et al. (9% to 15% of active Twitter accounts, 2017), Pew (66% of tweeted links to popular sites, 2017 data), Ng and Carley (20% of chatter on 7 events), Sun et al. (Reddit 1.31% to 2.45%, Medium and Quora near 37% to 39% by October 2024), the Guardian (9 of 100 fastest growing YouTube channels) and the Stanford Facebook study (a count of 125 Pages). These measure different things: accounts, links, chatter, posts, channels. The bot studies are all Twitter and all rest on a bot classifier.

- Measured with a stated method, by companies that sell AI detection or content tools: Originality.ai, GPTZero, Pangram and Kapwing. Their numbers depend on the sample and the threshold. Reddit alone ranges from 2.45% (all posts, academic detector, October 2024) to 4% (posts GPTZero users scrolled past, 2026) to about one in ten (long posts, Pangram, 2026) to 13% and 14.7% (posts of 50 words or more, Originality.ai, 2024 and 2025) to 29% to 31% (posts of 100 words or more where the tool is at least 50% confident that 15% or more is AI-written, Originality.ai, mid 2026). Longer posts score higher in every study, so the minimum length sets most of the gap. Kapwing's figures come from one fresh account and human judgement.

- Enforcement counts and assertions: Meta's and OpenAI's reports count networks and accounts taken down, not the share of posts written by bots or AI. Reddit's "100,000 account removals per day" and the Medium chief executive's "up tenfold" are statements with no method. The University of Zurich case is one documented operation (1,783 AI comments from over a dozen accounts in one subreddit over almost four months, as reported), not a prevalence estimate.


## 7. The claim itself: figures that dead internet articles lean on

Tally. The table covers 24 articles and papers from 2024 to 2026, plus three origin texts (the 2018 New York Magazine article, the 2021 forum post, the 2021 Atlantic article) and the Altman post. An article that uses several figures is counted once under each. Of the 24:

- Imperva Bad Bot Report, any year ("nearly half" for 2022, 49.6% for 2023, 51% for 2024, or the 2016 report's 52%): 11 (IFLScience, Laptop Mag, The Conversation, Live Science, CNET, Popular Mechanics, TIME, Windows Central, Decrypt, Gizmodo April 2026, Wikipedia).

- Cloudflare ("nearly one-third" in September 2025, 57.5% of webpage requests in June 2026, "around 64%" on Wikipedia): 5 (Gizmodo September 2025, Gizmodo April 2026, Fortune, The Next Web, Wikipedia).

- Thales Bad Bot Report (53%): 3 (Fortune, The Next Web, Engadget).

- Graphite ("more AI than human articles", "86% human in Google", "around 52 percent"): 3 (Axios, Decrypt, UTS).

- A range or threshold with no named source ("40% to 60%", "passed 50 percent in 2016"): 3 (Muzumdar et al., Daily Dot, Decrypt).

- Europol "90% by 2026": 2 (Axios, UTS).

- Originality.ai: 2 (Live Science, TIME).

- The AWS machine translation paper, "57%": 2 (Live Science, Windows Central).

- HUMAN Security agent traffic growth: 2 (Fortune, The Next Web).

- Dolezal et al. "35.3% of new websites": 1 (Gizmodo April 2026).

- No figure on bot share or AI share at all: 5 (Forbes, AI & Society, The Guardian, New York Magazine "Drowning in Slop", Futurism).

- Meta fake account removals: 0. The exact 2016 Imperva Incapsula "51.8%": 0 (Wikipedia gives that report as 52%).

Of the three origin texts, none gives a sourced percentage: the forum post has no number, The Atlantic has none of its own, and the 2018 New York Magazine line "less than 60 percent of web traffic is human" has no link behind it.

What a reader must know to compare the figures in this section:

- Almost every number in these articles is a share of web traffic, which is requests to servers. None of them is a share of content, of accounts or of people. The theory's claim is about content and conversation, so the most cited figure does not measure the thing claimed. IFLScience is the only article read here that says so in the sentence itself.

- The bot traffic figures come from companies that sell bot protection (Imperva, Thales, Cloudflare, HUMAN Security), each measuring its own customers' traffic. They disagree widely for the same period: Cloudflare was quoted at nearly one-third in September 2025 while Imperva was quoted at 51% for 2024.

- The content figures arrived late. Before October 2025 the articles had no measured share of AI text to cite, and used a forecast (Europol's 90%) or a mislabelled machine translation figure (57%). From late 2025 they cite Graphite and, in 2026, Dolezal et al.

