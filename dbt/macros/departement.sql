{# Code département à partir du code postal (Corse : 2A/2B, outre-mer : 3 chiffres). #}
{% macro departement(code_postal) %}
case
    when {{ code_postal }} like '97%' then left({{ code_postal }}, 3)
    when {{ code_postal }} like '20%' then
        case when {{ code_postal }} < '20200' then '2A' else '2B' end
    else left({{ code_postal }}, 2)
end
{% endmacro %}
