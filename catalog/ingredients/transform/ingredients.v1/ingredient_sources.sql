-- The anti-corruption layer's translation: the supplier's vocabulary in, Catalog's model out.
SELECT
    SUPPLIER_ID AS supplier_id,
    lower(trim(INGREDIENT)) AS ingredient_name,
    SUPPLIER_NAME AS supplier_name,
    CONTINENT AS origin_continent,
    CITY AS origin_city,
    APPROVED = 'Y' AS is_approved
FROM supplier_feed
