-- Prix en vigueur à la fin de chaque journée, pour chaque station et chaque carburant.
-- C'est la table de faits centrale : une ligne = (jour, station, carburant).
-- Le "range join" calendrier x intervalles est exécuté efficacement par DuckDB (IEJoin).
with bornes as (
    select
        cast(min(valide_depuis) as date) as debut,
        cast(max(valide_depuis) as date) as fin
    from {{ ref('int_prix_intervalles') }}
),

calendrier as (
    select cast(unnest(generate_series(debut, fin, interval 1 day)) as date) as jour
    from bornes
)

select
    c.jour,
    i.station_id,
    i.carburant,
    i.prix_litre
from calendrier c
join {{ ref('int_prix_intervalles') }} i
    on i.valide_depuis < c.jour + interval 1 day
    and i.valide_jusqu_a >= c.jour + interval 1 day
