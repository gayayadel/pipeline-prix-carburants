-- Deux prix d'une même station pour un même carburant ne peuvent pas être en vigueur en même
-- temps : chaque intervalle doit se terminer avant (ou quand) le suivant commence.
select *
from (
    select
        station_id,
        carburant,
        valide_depuis,
        valide_jusqu_a,
        lead(valide_depuis) over (
            partition by station_id, carburant order by valide_depuis
        ) as debut_suivant
    from {{ ref('int_prix_intervalles') }}
)
where valide_jusqu_a > debut_suivant
