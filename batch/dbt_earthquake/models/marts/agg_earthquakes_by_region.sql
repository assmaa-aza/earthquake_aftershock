select
    region,
    count(*)                                        as nb_earthquakes,
    round(avg(magnitude), 2)                        as avg_magnitude,
    max(magnitude)                                  as max_magnitude,
    round(avg(depth_km), 1)                         as avg_depth_km,
    min(event_at)                                   as first_event_at,
    max(event_at)                                   as last_event_at
from {{ ref('fct_earthquakes') }}
group by region
