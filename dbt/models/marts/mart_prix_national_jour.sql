select
    jour,
    carburant,
    count(*) as nb_stations,
    round(median(prix_litre), 3) as prix_median,
    round(avg(prix_litre), 3) as prix_moyen,
    round(quantile_cont(prix_litre, 0.10), 3) as prix_p10,
    round(quantile_cont(prix_litre, 0.90), 3) as prix_p90
from {{ ref('fct_prix_journalier') }}
group by jour, carburant
