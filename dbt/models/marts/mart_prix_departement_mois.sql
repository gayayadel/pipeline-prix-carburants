select
    date_trunc('month', f.jour)::date as mois,
    s.code_departement,
    s.nom_departement,
    s.nom_region,
    f.carburant,
    count(distinct f.station_id) as nb_stations,
    round(median(f.prix_litre), 3) as prix_median
from {{ ref('fct_prix_journalier') }} f
join {{ ref('dim_stations') }} s using (station_id)
where s.nom_departement is not null
group by all
