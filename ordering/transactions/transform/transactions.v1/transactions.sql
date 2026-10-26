-- The till's sales in Ordering's published model. The full card number is never selected whole:
-- only its last four digits leave the till.
SELECT
    transaction_id,
    customer_id,
    franchise_id,
    date_time AS transacted_at,
    product AS product_name,
    quantity,
    unit_price,
    total_price,
    payment_method,
    right(card_number, 4) AS card_last4
FROM till.transactions
