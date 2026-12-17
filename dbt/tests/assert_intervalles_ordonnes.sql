select *
from {{ ref('int_prix_intervalles') }}
where valide_jusqu_a <= valide_depuis
