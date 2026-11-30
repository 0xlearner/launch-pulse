-- Q1: how sentiment changed before vs after launch, per platform, with a 95% CI on the mean compound
-- (normal approximation) and on the net share (positive - negative).
with scored as (
    select
        coalesce(platform, 'all') as platform,
        launch_phase,
        count(*) as n_scored,
        avg(sentiment_compound) as avg_compound,
        stddev_samp(sentiment_compound) as sd_compound,
        avg((sentiment_label = 'positive')::int) as pct_positive,
        avg((sentiment_label = 'negative')::int) as pct_negative,
        avg((sentiment_label = 'positive')::int - (sentiment_label = 'negative')::int) as net_sentiment,
        stddev_samp((sentiment_label = 'positive')::int - (sentiment_label = 'negative')::int) as sd_net
    from {{ ref('fct_content') }}
    where is_scored and launch_phase in ('pre_launch_30d', 'launch_week', 'post_launch_30d')
    group by grouping sets ((platform, launch_phase), (launch_phase))
)

select
    platform,
    launch_phase,
    case launch_phase when 'pre_launch_30d' then 1 when 'launch_week' then 2 else 3 end as phase_order,
    n_scored,
    avg_compound,
    avg_compound - 1.96 * sd_compound / sqrt(n_scored) as avg_compound_ci_low,
    avg_compound + 1.96 * sd_compound / sqrt(n_scored) as avg_compound_ci_high,
    pct_positive,
    pct_negative,
    net_sentiment,
    net_sentiment - 1.96 * sd_net / sqrt(n_scored) as net_sentiment_ci_low,
    net_sentiment + 1.96 * sd_net / sqrt(n_scored) as net_sentiment_ci_high,
    n_scored < 30 as is_small_sample
from scored
