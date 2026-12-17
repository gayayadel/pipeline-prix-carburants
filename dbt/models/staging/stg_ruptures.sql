-- Ruptures de stock. Une rupture ancienne non close est répétée dans chaque fichier annuel :
-- on déduplique sur (station, carburant, début).
select
    station_id,
    carburant,
    cast(debut as timestamp) as debut,
    cast(fin as timestamp) as fin,
    fin is null as en_cours
from {{ source('bronze', 'ruptures') }}
where debut is not null
qualify row_number() over (
    partition by station_id, carburant, debut
    order by fichier_source desc
) = 1
