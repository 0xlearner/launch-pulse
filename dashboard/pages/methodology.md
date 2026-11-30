---
title: Methodology and limits
sidebar_position: 9
---

{@partial "banner.md"}

## Collection

- **Reddit** with the [Reddit Scraper](https://apify.com/nextgensda/reddit-scraper): searches for the game
  plus the main game communities, one date window per event (trailers, delays, pre-orders, the 30 days before
  launch, launch to date), with comments.
- **TikTok** with the [TikTok Scraper](https://apify.com/nextgensda/tiktok-scraper): keyword searches with
  comments, in three slices: most-liked videos of all time, most-liked of the last 180 days, and the newest
  videos of the last 30 days. Known videos are re-collected so engagement can be tracked over time.
- Usernames are replaced by salted hashes before modelling. Text and the hashed author stay in private storage;
  this site only shows aggregates.

## What the sampling can and can't tell you

- **Older windows favour popular content.** For dates years back Reddit only exposes the top posts of a
  community (about 1,000) and the top ~250 results per search. More keyword variants widen the net, but early
  windows still over-represent posts that did well.
- **TikTok search can't be filtered by date**, only by "posted within N days". The older slices are videos
  that stayed popular (survivorship). TikTok before launch is thin, so its pre-launch figures are uncertain.
- **Sort order changes what you get.** Most-liked and newest searches return different videos, so engagement is
  only compared within one mode (Q3).
- **The last collection day is left out.** Each platform's most recent collection day is incomplete, and
  newest-first searches with an item cap over-sample it. It is excluded until a later run completes it.
- **Relevance filter.** Site-wide search returns off-topic results. An item counts if it is in a game
  community, its text (or its parent's) mentions the game, its characters or setting, or it replies to a
  relevant item. Content before 2023 is excluded (fan-made "trailers").

## Sentiment

```sql accuracy
select
    case platform when 'all' then 'Both' when 'reddit' then 'Reddit' else 'TikTok' end as platform,
    n,
    accuracy,
    accuracy_baseline,
    polarity_flip_rate
from launch_pulse.ops_sentiment_accuracy
order by n desc
```

VADER with a gaming lexicon: words that VADER reads as negative but are neutral in a crime game (kill, gun,
crime) are neutralised, and gamer slang is added. Scores between −0.3 and +0.3 count as neutral. Only English
text is scored. Checked against a labelled evaluation set of <Value data={accuracy} column=n row=0 /> Reddit and TikTok texts:

<DataTable data={accuracy} rows=all>
    <Column id=platform />
    <Column id=n title="Texts" />
    <Column id=accuracy title="Accuracy (3 classes)" fmt=pct0 />
    <Column id=accuracy_baseline title="Plain VADER" fmt=pct0 />
    <Column id=polarity_flip_rate title="Positive ↔ negative swaps" fmt=pct1 />
</DataTable>

Guessing would score about 33%. The model gets the direction right far more often than the exact class: it
rarely swaps positive and negative but often confuses mild opinions with neutral. Sarcasm and memes remain
hard. Treat sentiment as a trend indicator, not a per-post verdict. A dbt test fails the build if accuracy
falls below 50% or below plain VADER.

## Topics and features

Keyword rules (in `transform/seeds/`), several per item allowed. Simple and auditable, but they miss
paraphrases and can't tell praise from complaint: that is what sentiment is for.

## Statistics

Confidence intervals are 95% normal approximations. Lead-lag correlations use only days where both platforms
have data. Attention half-life is measured on daily volume and flagged when another event follows within
7 days.

{@partial "footer.md"}
