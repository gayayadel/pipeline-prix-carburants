-- Quand les stations changent-elles leurs prix ? (jour de la semaine x heure)
select
    dayofweek(valide_depuis) as jour_semaine,  -- 0 = dimanche
    hour(valide_depuis) as heure,
    count(*) as nb_changements,
    count(*) filter (where variation > 0) as nb_hausses,
    count(*) filter (where variation < 0) as nb_baisses
from {{ ref('int_prix_intervalles') }}
where variation is not null and variation <> 0
group by all
