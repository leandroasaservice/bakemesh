-- basis = the customer's most-bought cookie by quantity (tie: lowest id). Candidates = cookies paired with
-- the basis in the affinity table that are available and that the customer never bought. Suggestion = the
-- candidate with the highest confidence (tie: lowest id); a customer without a candidate gets no row.
WITH bought AS (
    SELECT
        t.customer_id,
        p.product_id,
        sum(t.quantity) AS qty
    FROM transactions AS t
    INNER JOIN products AS p ON t.product_name = p.product_name
    GROUP BY t.customer_id, p.product_id
),

basis AS (
    SELECT
        customer_id,
        product_id AS basis_product_id
    FROM (
        SELECT
            customer_id,
            product_id,
            row_number() OVER (PARTITION BY customer_id ORDER BY qty DESC, product_id ASC) AS rn
        FROM bought
    ) AS ranked
    WHERE rn = 1
),

candidates AS (
    SELECT
        b.customer_id,
        b.basis_product_id,
        a.paired_product_id AS product_id,
        a.confidence
    FROM basis AS b
    INNER JOIN product_affinity AS a ON b.basis_product_id = a.product_id
    INNER JOIN products AS p ON a.paired_product_id = p.product_id AND p.is_available
    WHERE NOT EXISTS (
        SELECT 1 FROM bought AS x
        WHERE x.customer_id = b.customer_id AND x.product_id = a.paired_product_id
    )
),

ranked AS (
    SELECT
        *,
        row_number() OVER (PARTITION BY customer_id ORDER BY confidence DESC, product_id ASC) AS rn
    FROM candidates
)

SELECT
    customer_id,
    product_id,
    basis_product_id,
    confidence AS score
FROM ranked
WHERE rn = 1
