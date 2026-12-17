-- Échoue si des coordonnées sont hors limites géographiques
select earthquake_id
from {{ ref('fct_earthquakes') }}
where latitude  not between -90  and 90
   or longitude not between -180 and 180
