# Metrics

Definitions behind the dashboard. Models are in `transform/models/marts/`.

## Scope

- **Relevant content**: an item is in a game community (`relevance_community_pattern`), its text or its
  parent's matches `relevance_pattern`, or it replies to a relevant item. Off-topic search results are dropped.
  Content created before `min_created_at` (2023-01-01) is out of scope.
- **Complete days only**: each platform's latest collection day is excluded until a later run completes it. That
  day is incomplete, and newest-first runs with an item cap over-sample it.
- **Launch phases** (days from the `launch` event in `seeds/events.csv`): `earlier` (before day −30),
  `pre_launch_30d` (−30 to −1), `launch_week` (0 to 3), `post_launch_30d` (4 to 30), `later`.

## Sentiment (Q1, Q5)

- **Compound score**: VADER's −1…+1 score with the domain lexicon in `seeds/sentiment_lexicon_overrides.csv`.
  English text only (TikTok comments in other languages are left unscored).
- **Label**: positive above +0.3, negative below −0.3, neutral in between.
- **Net sentiment**: share positive − share negative among scored items, −100%…+100%.
- **95% interval**: normal approximation, net ± 1.96 × sd / √n. Phases with overlapping intervals are not
  reliably different.
- **Feature sentiment** (Q5): net sentiment of items that mention a feature (`seeds/feature_keywords.csv`);
  `is_reliable` = at least 20 scored mentions.
- **Accuracy** (`ops_sentiment_accuracy`): 3-class accuracy on the labelled evaluation set
  (`seeds/sentiment_gold.csv`), next to plain VADER and the rate of positive ↔ negative swaps. The build fails
  below 50% or below plain VADER.

## Topics (Q2)

- **Topic**: keyword rules in `seeds/topic_keywords.csv`; an item can have several.
- **Topic share**: items mentioning the topic / all relevant items in the period (per day or per phase).

## TikTok engagement (Q3)

- **Sample mode**: how the videos were found: `likes` (most-liked search) or `latest` (newest-first search).
  The two return different kinds of videos, so topics are only compared within one mode.
- **Plays vs typical** (`plays_lift_vs_mode`): median plays of videos on a topic / median plays of all videos in
  the same mode. 1× = a typical video. `is_reliable` = at least 15 videos.
- **Engagement rate**: (likes + comments + shares) / plays, per video; medians are reported.

## Reddit → TikTok (Q4)

- **Lead-lag correlation**: for each topic, Pearson correlation of Reddit's daily topic share on day *d* with
  TikTok's on day *d + lag*, lags −7…+7, using days where both have data (launch onward; at least 7 days).
  A peak at a positive lag would mean Reddit moves first.
- **Term emergence**: words (4+ characters) first seen at least 3 days after launch and used at least 5 times on
  each platform; `lead_days` > 0 means Reddit used the term first.

## Attention decay (Q6)

- **Volume**: relevant items per day from the event day onward (up to 30 days).
- **Peak**: the highest day within 7 days of the event.
- **Half-life**: days from the peak until volume first drops to 50% of it or lower.
- **Fitted half-life**: from a log-linear fit of the 14 days after the peak.
- **Confounded**: another event falls within the 7 days after, so the curve measures both.
- **Days seen**: how many days after the event have data. Old events were collected in fixed windows.

## Operations

See [observability.md](observability.md): run status and cost, rows reported vs landed, freshness (warn > 36 h,
error > 72 h), the row funnel, volume anomalies (latest day vs 7-day median, warn outside 0.3×–5×).
