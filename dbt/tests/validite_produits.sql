with versions as (
 select *, lead(dbt_valid_from) over (partition by produit_id order by dbt_valid_from,dbt_scd_id) as next_start
 from {{ ref('snap_produits') }}
)
select produit_id from versions
where dbt_valid_from is null or dbt_scd_id is null
   or (dbt_valid_to is not null and dbt_valid_to <= dbt_valid_from)
   or (next_start is not null and (dbt_valid_to is null or dbt_valid_to > next_start))
union all
select produit_id from {{ ref('snap_produits') }}
group by produit_id having count(*) filter (where dbt_valid_to is null) <> 1
union all
select produit_id from {{ ref('snap_produits') }}
group by produit_id,dbt_valid_from having count(*) > 1
