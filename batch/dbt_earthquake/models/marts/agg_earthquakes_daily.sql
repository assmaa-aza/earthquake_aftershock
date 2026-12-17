select
    event_date,
    count(*)                                        as nb_earthquakes,
    round(avg(magnitude), 2)                        as avg_magnitude,
    max(magnitude)                                  as max_magnitude,
    round(avg(depth_km), 1)                         as avg_depth_km,
    count_if(magnitude >= 5)                        as nb_m5_plus,
    count_if(tsunami_flag)                          as nb_tsunami_flagged
from {{ ref('fct_earthquakes') }}
group by event_date
