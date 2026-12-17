-- Table de faits : un séisme enrichi (classes de magnitude/profondeur, région).
select
    earthquake_id,
    event_at,
    event_at::date                                  as event_date,
    magnitude,
    case
        when magnitude < 3 then 'micro'
        when magnitude < 4 then 'minor'
        when magnitude < 5 then 'light'
        when magnitude < 6 then 'moderate'
        when magnitude < 7 then 'strong'
        else 'major_or_great'
    end                                             as magnitude_class,
    mag_type,
    place,
    -- Région approximative = dernier segment après la virgule de "place"
    trim(split_part(place, ',', -1))                as region,
    longitude,
    latitude,
    depth_km,
    case
        when depth_km < 70  then 'shallow'
        when depth_km < 300 then 'intermediate'
        else 'deep'
    end                                             as depth_class,
    tsunami_flag,
    alert_level,
    significance,
    felt_reports,
    stations_used,
    status,
    updated_at,
    url
from {{ ref('stg_earthquakes') }}
where event_type = 'earthquake'
  and magnitude is not null
