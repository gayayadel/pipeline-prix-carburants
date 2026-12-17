-- Transforme les relevés ponctuels en intervalles de validité [valide_depuis, valide_jusqu_a[ :
-- un prix reste en vigueur jusqu'au relevé suivant, dans la limite de N jours.
with prix as (
    select station_id, carburant, maj, prix_litre
    from {{ ref('stg_prix') }}
    where not est_aberrant
),

avec_suivant as (
    select
        *,
        lead(maj) over (partition by station_id, carburant order by maj) as maj_suivante,
        lag(prix_litre) over (partition by station_id, carburant order by maj) as prix_precedent
    from prix
)

select
    station_id,
    carburant,
    maj as valide_depuis,
    least(
        coalesce(maj_suivante, maj + interval {{ var('jours_validite_max_prix') }} day),
        maj + interval {{ var('jours_validite_max_prix') }} day
    ) as valide_jusqu_a,
    prix_litre,
    prix_precedent,
    prix_litre - prix_precedent as variation
from avec_suivant
