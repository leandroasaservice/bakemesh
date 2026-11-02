-- The till's sales with Catalog's product id, looked up once by the name the till rang up (AD-016). A name Catalog
-- has not listed leaves product_id NULL, so the contract quarantines that sale. product_name is unique in
-- product_names, so the lookup never repeats a sale. The full card number is never selected whole: only its last
-- four digits leave the till.
SELECT
    t.transaction_id,
    t.customer_id,
    t.franchise_id,
    t.date_time AS transacted_at,
    t.product AS product_name,
    n.product_id,
    t.quantity,
    t.unit_price,
    t.total_price,
    t.payment_method,
    right(t.card_number, 4) AS card_last4
FROM till.transactions AS t
LEFT JOIN product_names AS n ON t.product = n.product_name
