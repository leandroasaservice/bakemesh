-- Audience = customers who opted in AND have a next_cookie row. Home franchise = the franchise with the most of the
-- customer's transactions (tie: lowest franchise_id). The offer is the suggested cookie, named and priced from
-- catalog.products v2 (cents).
WITH visits AS (
    SELECT
        customer_id,
        franchise_id,
        count(*) AS n
    FROM transactions
    GROUP BY customer_id, franchise_id
),

home AS (
    SELECT
        customer_id,
        franchise_id
    FROM (
        SELECT
            customer_id,
            franchise_id,
            row_number() OVER (PARTITION BY customer_id ORDER BY n DESC, franchise_id ASC) AS rn
        FROM visits
    ) AS ranked
    WHERE rn = 1
)

SELECT
    c.customer_id,
    c.first_name,
    c.email,
    f.franchise_id AS home_franchise_id,
    f.franchise_name AS home_franchise_name,
    p.product_id AS offer_product_id,
    p.product_name AS offer_product_name,
    p.unit_price_cents AS offer_price_cents,
    n.score
FROM customers AS c
INNER JOIN next_cookie AS n ON c.customer_id = n.customer_id
INNER JOIN home AS h ON c.customer_id = h.customer_id
INNER JOIN franchises AS f ON h.franchise_id = f.franchise_id
INNER JOIN products AS p ON n.product_id = p.product_id
WHERE c.marketing_opt_in
