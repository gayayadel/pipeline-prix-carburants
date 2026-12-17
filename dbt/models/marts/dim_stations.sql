select
    s.station_id,
    s.latitude,
    s.longitude,
    s.code_postal,
    s.ville,
    s.adresse,
    s.code_departement,
    d.nom_departement,
    d.code_region,
    d.nom_region,
    s.type_route,
    s.automate_24_24,
    s.nb_services,
    s.services
from {{ ref('stg_stations') }} s
left join {{ ref('departements') }} d using (code_departement)
