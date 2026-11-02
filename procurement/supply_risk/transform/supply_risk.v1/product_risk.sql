-- One row per cookie on the menu. Sales carry Catalog's product_id, so they are matched to the menu on it,
-- old till names included; a sale of a cookie that is not on the menu is ignored.
WITH supply AS (
    SELECT
        ingredient_name,
        count(*) FILTER (WHERE is_approved) AS approved_suppliers
    FROM ingredients
    GROUP BY ingredient_name
),

exposure AS (
    SELECT
        r.product_id,
        count(*) AS ingredient_count,
        count(*) FILTER (WHERE coalesce(s.approved_suppliers, 0) = 0) AS blocked_ingredients,
        count(*) FILTER (WHERE s.approved_suppliers = 1) AS single_source_ingredients
    FROM recipe_lines AS r
    LEFT JOIN supply AS s ON r.ingredient_name = s.ingredient_name
    GROUP BY r.product_id
),

sales AS (
    SELECT
        p.product_id,
        count(*) AS sales_count,
        sum(t.quantity) AS units_sold,
        round(sum(t.total_price) * 100) AS revenue_cents
    FROM transactions AS t
    INNER JOIN products AS p ON t.product_id = p.product_id
    GROUP BY p.product_id
),

scored AS (
    SELECT
        p.product_id,
        p.product_name,
        p.is_available,
        cast(coalesce(e.ingredient_count, 0) AS BIGINT) AS ingredient_count,
        cast(coalesce(e.blocked_ingredients, 0) AS BIGINT) AS blocked_ingredients,
        cast(coalesce(e.single_source_ingredients, 0) AS BIGINT) AS single_source_ingredients,
        CASE
            WHEN coalesce(e.blocked_ingredients, 0) > 0 THEN 'blocked'
            WHEN coalesce(e.single_source_ingredients, 0) > 0 THEN 'single_source'
            ELSE 'diversified'
        END AS risk_level,
        cast(coalesce(s.sales_count, 0) AS BIGINT) AS sales_count,
        cast(coalesce(s.units_sold, 0) AS BIGINT) AS units_sold,
        cast(coalesce(s.revenue_cents, 0) AS BIGINT) AS revenue_cents
    FROM products AS p
    LEFT JOIN exposure AS e ON p.product_id = e.product_id
    LEFT JOIN sales AS s ON p.product_id = s.product_id
)

SELECT
    *,
    CASE WHEN risk_level = 'diversified' THEN 0 ELSE revenue_cents END AS revenue_at_risk_cents
FROM scored
