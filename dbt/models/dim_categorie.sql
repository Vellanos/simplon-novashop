select categorie_id, libelle from {{ source('staging','categories') }}
