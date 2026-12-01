select v.vente_id
from {{ source('staging','ventes') }} v
left join {{ ref('fct_ventes') }} f on f.vente_id=v.vente_id
where f.vente_id is null
