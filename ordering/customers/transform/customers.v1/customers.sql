-- The till's customers in Ordering's published model. A malformed email passes through untouched:
-- the contract's pattern quarantines it, the transform does not repair it.
SELECT
    customer_id,
    first_name,
    last_name,
    email_address AS email,
    phone_number AS phone,
    postal_zip_code AS postal_code,
    city,
    country,
    marketing_opt_in
FROM till.customers
