{% snapshot snap_produits %}
{{ config(target_schema='snapshots', unique_key='produit_id', strategy='check',
    check_cols=['libelle','categorie_id','prix']) }}
select * from {{ source('staging', 'produits') }}
{% endsnapshot %}
