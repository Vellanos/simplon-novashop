select dbt_scd_id as client_sk, client_id,
       nom, prenom, email, telephone, adresse, ville, code_postal, date_naissance,
       dbt_valid_from as date_debut_validite, dbt_valid_to as date_fin_validite,
       (dbt_valid_to is null) as est_courant
from {{ ref('snap_clients') }}
