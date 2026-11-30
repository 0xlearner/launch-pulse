-- Accuracy of the sentiment model on the labelled evaluation set: overall and per platform,
-- for the production scorer (with domain lexicon) and the plain-VADER baseline.
select
    coalesce(platform, 'all') as platform,
    count(*) as n,
    round(avg((predicted = label)::int), 3) as accuracy,
    round(avg((predicted_baseline = label)::int), 3) as accuracy_baseline,
    round(avg((predicted = 'positive' and label = 'negative' or predicted = 'negative' and label = 'positive')::int), 3)
        as polarity_flip_rate
from {{ ref('int_sentiment_gold_eval') }}
group by rollup (platform)
