-- Surcoût des stations d'autoroute par rapport aux stations classiques, par mois.
with par_type as (
    select
        date_trunc('month', f.jour)::date as mois,
        f.carburant,
        s.type_route,
        median(f.prix_litre) as prix_median
    from {{ ref('fct_prix_journalier') }} f
    join {{ ref('dim_stations') }} s using (station_id)
    group by all
)

select
    mois,
    carburant,
    round(max(prix_median) filter (where type_route = 'route'), 3) as prix_route,
    round(max(prix_median) filter (where type_route = 'autoroute'), 3) as prix_autoroute,
    round(prix_autoroute - prix_route, 3) as surcout_litre,
    round((prix_autoroute / prix_route - 1) * 100, 1) as surcout_pct
from par_type
group by mois, carburant
