-- Audience = customers who opted in AND have a next_cookie row. Home franchise = the franchise with the most of the
-- customer's transactions (tie: lowest franchise_id). The offer is the suggested cookie, named and priced from
-- catalog.products v2 (cents).
WITH visits AS (
    SELECT customer_id, franchise_id, COUNT(*) AS n
    FROM transactions
    GROUP BY customer_id, franchise_id
),
home AS (
    SELECT customer_id, franchise_id
    FROM (
        SELECT customer_id, franchise_id,
               ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY n DESC, franchise_id) AS rn
        FROM visits
    )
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
JOIN next_cookie AS n ON n.customer_id = c.customer_id
JOIN home AS h ON h.customer_id = c.customer_id
JOIN franchises AS f ON f.franchise_id = h.franchise_id
JOIN products AS p ON p.product_id = n.product_id
WHERE c.marketing_opt_in
