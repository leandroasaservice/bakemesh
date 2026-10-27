-- A cookie is available when every ingredient in its recipe has at least one approved supplier.
SELECT
    c.code AS product_id,
    c.name AS product_name,
    cast(c.price_usd * 100 AS BIGINT) AS unit_price_cents,
    NOT EXISTS (
        SELECT 1
        FROM recipe_book.recipe_lines AS l
        WHERE
            l.cookie_code = c.code
            AND NOT EXISTS (
                SELECT 1 FROM ingredients AS i
                WHERE i.ingredient_name = l.ingredient_name AND i.is_approved
            )
    ) AS is_available
FROM recipe_book.cookies AS c
