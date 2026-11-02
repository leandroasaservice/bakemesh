-- Co-purchase affinity. A buyer is a distinct (customer, cookie) pair; sales carry Catalog's product_id, and
-- a sale of a cookie that is not on the menu joins to nothing and is ignored. confidence = shared customers /
-- distinct buyers of the first cookie.
WITH buyers AS (
    SELECT DISTINCT
        t.customer_id,
        p.product_id
    FROM transactions AS t
    INNER JOIN products AS p ON t.product_id = p.product_id
),

buyer_counts AS (
    SELECT
        product_id,
        count(*) AS buyers
    FROM buyers
    GROUP BY product_id
),

pairs AS (
    SELECT
        a.product_id,
        b.product_id AS paired_product_id,
        count(*) AS shared_customers
    FROM buyers AS a
    INNER JOIN buyers AS b ON a.customer_id = b.customer_id AND a.product_id <> b.product_id
    GROUP BY a.product_id, b.product_id
)

SELECT
    pairs.product_id,
    pairs.paired_product_id,
    cast(pairs.shared_customers AS INTEGER) AS shared_customers,
    cast(pairs.shared_customers AS DOUBLE) / buyer_counts.buyers AS confidence
FROM pairs
INNER JOIN buyer_counts ON pairs.product_id = buyer_counts.product_id
