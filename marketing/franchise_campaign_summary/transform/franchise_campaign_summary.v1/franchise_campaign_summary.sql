-- Every franchise, with how many audience members call it home and the offer most often made there
-- (tie: alphabetical by product name). A franchise with no audience has size 0 and no top offer.
WITH offers AS (
    SELECT home_franchise_id AS franchise_id, offer_product_name, COUNT(*) AS n
    FROM campaign_audience
    GROUP BY home_franchise_id, offer_product_name
),
top AS (
    SELECT franchise_id, offer_product_name
    FROM (
        SELECT franchise_id, offer_product_name,
               ROW_NUMBER() OVER (PARTITION BY franchise_id ORDER BY n DESC, offer_product_name) AS rn
        FROM offers
    )
    WHERE rn = 1
),
sizes AS (
    SELECT home_franchise_id AS franchise_id, COUNT(*) AS audience_size
    FROM campaign_audience
    GROUP BY home_franchise_id
)
SELECT
    f.franchise_id,
    f.franchise_name,
    CAST(COALESCE(s.audience_size, 0) AS BIGINT) AS audience_size,
    t.offer_product_name AS top_offer_product_name
FROM franchises AS f
LEFT JOIN sizes AS s ON s.franchise_id = f.franchise_id
LEFT JOIN top AS t ON t.franchise_id = f.franchise_id
