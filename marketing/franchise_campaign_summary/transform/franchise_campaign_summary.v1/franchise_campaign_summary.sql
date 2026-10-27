-- Every franchise, with how many audience members call it home and the offer most often made there
-- (tie: alphabetical by product name). A franchise with no audience has size 0 and no top offer.
WITH offers AS (
    SELECT
        home_franchise_id AS franchise_id,
        offer_product_name,
        count(*) AS n
    FROM campaign_audience
    GROUP BY home_franchise_id, offer_product_name
),

top AS (
    SELECT
        franchise_id,
        offer_product_name
    FROM (
        SELECT
            franchise_id,
            offer_product_name,
            row_number() OVER (PARTITION BY franchise_id ORDER BY n DESC, offer_product_name ASC) AS rn
        FROM offers
    ) AS ranked
    WHERE rn = 1
),

sizes AS (
    SELECT
        home_franchise_id AS franchise_id,
        count(*) AS audience_size
    FROM campaign_audience
    GROUP BY home_franchise_id
)

SELECT
    f.franchise_id,
    f.franchise_name,
    cast(coalesce(s.audience_size, 0) AS BIGINT) AS audience_size,
    t.offer_product_name AS top_offer_product_name
FROM franchises AS f
LEFT JOIN sizes AS s ON f.franchise_id = s.franchise_id
LEFT JOIN top AS t ON f.franchise_id = t.franchise_id
