-- One row per recipe line. An ingredient no supplier offers has no row in `ingredients` and counts as
-- blocked, the same rule Catalog uses for is_available.
WITH supply AS (
    SELECT
        ingredient_name,
        count(*) FILTER (WHERE is_approved) AS approved_suppliers,
        count(*) FILTER (WHERE NOT is_approved) AS unapproved_suppliers,
        count(DISTINCT origin_continent) FILTER (WHERE is_approved) AS approved_origin_continents
    FROM ingredients
    GROUP BY ingredient_name
)

SELECT
    r.product_id,
    r.ingredient_name,
    cast(coalesce(s.approved_suppliers, 0) AS BIGINT) AS approved_suppliers,
    cast(coalesce(s.unapproved_suppliers, 0) AS BIGINT) AS unapproved_suppliers,
    cast(coalesce(s.approved_origin_continents, 0) AS BIGINT) AS approved_origin_continents,
    CASE
        WHEN coalesce(s.approved_suppliers, 0) = 0 THEN 'blocked'
        WHEN s.approved_suppliers = 1 THEN 'single_source'
        ELSE 'diversified'
    END AS supply_status
FROM recipe_lines AS r
LEFT JOIN supply AS s ON r.ingredient_name = s.ingredient_name
