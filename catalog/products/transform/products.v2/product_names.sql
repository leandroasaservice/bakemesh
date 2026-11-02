-- Every name a cookie has been sold under, current and retired, and the cookie it means.
SELECT
    name AS product_name,
    cookie_code AS product_id,
    valid_from,
    valid_to
FROM recipe_book.cookie_names
