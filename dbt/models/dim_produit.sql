select dbt_scd_id as produit_sk, produit_id, libelle, prix, categorie_id,
       dbt_valid_from as date_debut_validite, dbt_valid_to as date_fin_validite,
       (dbt_valid_to is null) as est_courant
from {{ ref('snap_produits') }}
