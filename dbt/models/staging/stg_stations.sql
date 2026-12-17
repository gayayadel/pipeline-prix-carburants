-- Dernière version connue de chaque point de vente.
with ranked as (
    select
        *,
        row_number() over (partition by station_id order by fichier_source desc) as rang
    from {{ source('bronze', 'stations') }}
)

select
    station_id,
    latitude,
    longitude,
    code_postal,
    {{ departement('code_postal') }} as code_departement,
    case type_route when 'A' then 'autoroute' else 'route' end as type_route,
    adresse,
    ville,
    services,
    len(services) as nb_services,
    automate_24_24
from ranked
where rang = 1
