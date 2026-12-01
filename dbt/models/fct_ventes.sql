{{ config(materialized='incremental', incremental_strategy='append', unique_key='vente_id', full_refresh=false,
          post_hook='create unique index if not exists fct_ventes_vente_id_uidx on {{ this }} (vente_id)') }}
select v.vente_id, c.client_sk, p.produit_sk,
       to_char(v.date_vente,'YYYYMMDD')::integer as date_id, v.quantite, v.montant
from {{ source('staging','ventes') }} v
join {{ ref('dim_client') }} c on c.client_id=v.client_id and c.est_courant
join {{ ref('dim_produit') }} p on p.produit_id=v.produit_id and p.est_courant
join {{ ref('dim_date') }} d on d.date_complete=v.date_vente
{% if is_incremental() %}
where not exists (select 1 from {{ this }} existing where existing.vente_id=v.vente_id)
{% endif %}
