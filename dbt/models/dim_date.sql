with bounds as (
    select min(date_vente) as first_day, max(date_vente) as last_day
    from {{ source('staging', 'ventes') }}
), days as (
    select day::date as date_complete
    from bounds cross join lateral generate_series(first_day::timestamp, last_day::timestamp, interval '1 day') as series(day)
)
select to_char(date_complete,'YYYYMMDD')::integer as date_id, date_complete,
       extract(year from date_complete)::integer as annee,
       extract(quarter from date_complete)::integer as trimestre,
       extract(month from date_complete)::integer as mois,
       extract(isodow from date_complete)::integer as jour_semaine
from days
