-- Part des stations distribuant un carburant qui sont en rupture de stock, chaque jour à midi.
-- Le dénominateur et le numérateur portent sur la même population : les stations ayant un prix
-- en vigueur ce jour-là pour ce carburant.
with en_rupture as (
    select distinct f.jour, f.carburant, f.station_id
    from {{ ref('fct_prix_journalier') }} f
    join {{ ref('stg_ruptures') }} r
        on r.station_id = f.station_id
        and r.carburant = f.carburant
        and r.debut <= f.jour + interval 12 hour
        and coalesce(r.fin, timestamp '9999-12-31') > f.jour + interval 12 hour
        -- Une rupture "en cours" depuis plus de 60 jours = carburant arrêté, pas une pénurie.
        and r.debut > f.jour - interval 60 day
),

stations as (
    select jour, carburant, count(*) as nb_stations
    from {{ ref('fct_prix_journalier') }}
    group by all
),

ruptures as (
    select jour, carburant, count(*) as nb_stations_en_rupture
    from en_rupture
    group by all
)

select
    s.jour,
    s.carburant,
    s.nb_stations,
    coalesce(r.nb_stations_en_rupture, 0) as nb_stations_en_rupture,
    round(coalesce(r.nb_stations_en_rupture, 0) / s.nb_stations * 100, 2) as pct_en_rupture
from stations s
left join ruptures r using (jour, carburant)
