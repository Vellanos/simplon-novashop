select dbt_scd_id from {{ ref('snap_produits') }} group by dbt_scd_id having dbt_scd_id is null or count(*) > 1
