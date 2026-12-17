-- Un relevé de prix par (station, carburant, horodatage de mise à jour).
-- Les doublons (même relevé présent dans deux fichiers annuels) sont supprimés et les
-- valeurs physiquement impossibles sont marquées, pas silencieusement supprimées.
with source as (
    select
        station_id,
        carburant,
        cast(maj as timestamp) as maj,
        valeur as prix_litre,
        fichier_source
    from {{ source('bronze', 'prix') }}
    where valeur is not null and maj is not null
),

dedup as (
    select *
    from source
    qualify row_number() over (
        partition by station_id, carburant, maj
        order by fichier_source desc
    ) = 1
)

select
    station_id,
    carburant,
    maj,
    prix_litre,
    -- Bornes de plausibilité par carburant (l'E85 et le GPL sont structurellement moins chers).
    case
        when carburant in ('E85', 'GPLc') then prix_litre not between 0.40 and 2.00
        else prix_litre not between 0.90 and 3.00
    end as est_aberrant,
    fichier_source
from dedup
