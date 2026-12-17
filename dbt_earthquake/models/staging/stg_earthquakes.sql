-- Nettoyage et typage des données brutes. Une ligne = un séisme (dédupliqué).
with source as (

    select * from {{ source('usgs', 'earthquakes') }}

),

deduplicated as (

    select *,
        row_number() over (partition by id order by updated_ms desc) as rn
    from source

)

select
    id                                              as earthquake_id,
    magnitude,
    mag_type,
    place,
    title,
    to_timestamp_ntz(event_time_ms, 3)              as event_at,
    to_timestamp_ntz(updated_ms, 3)                 as updated_at,
    longitude,
    latitude,
    depth_km,
    alert                                           as alert_level,   -- NULL = non renseigné
    (tsunami = 1)                                   as tsunami_flag,
    status,
    sig                                             as significance,
    felt                                            as felt_reports,
    cdi,
    mmi,
    nst                                             as stations_used,
    gap                                             as azimuthal_gap,
    rms,
    dmin,
    net                                             as network,
    event_type,
    url
from deduplicated
where rn = 1
