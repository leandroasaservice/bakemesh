-- The till's register in Ordering's published model: the till calls the franchise's name `name`.
SELECT
    franchise_id,
    name AS franchise_name,
    city,
    district,
    country,
    size,
    longitude,
    latitude
FROM till.franchises
