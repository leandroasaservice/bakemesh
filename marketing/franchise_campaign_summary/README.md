# franchise_campaign_summary

Answers: how big is the campaign at each franchise, and which offer dominates there? One row per
franchise with the number of audience members who call it home and the most frequent offer made to
them. Every franchise appears, including those with no audience. Owning team: `marketing-team` (contract
`team`, role `owner`). Part of the [marketing domain](../README.md).

## Contract

| File                                                                                           | Id                                     | Version | Status | Server                                                                   |
| ---------------------------------------------------------------------------------------------- | -------------------------------------- | ------- | ------ | ------------------------------------------------------------------------ |
| [`franchise_campaign_summary.v1.odcs.yaml`](contracts/franchise_campaign_summary.v1.odcs.yaml) | `marketing.franchise_campaign_summary` | 1.0.0   | active | DuckDB `warehouse/marketing.duckdb`, schema `franchise_campaign_summary` |

The contract also promises a daily refresh (`slaProperties`: `frequency` 1 `day`).

## Inputs

| Input (view name in the SQL) | Upstream contract                                                                       | Object              | Scope                   |
| ---------------------------- | --------------------------------------------------------------------------------------- | ------------------- | ----------------------- |
| `campaign_audience`          | [`campaign_audience.v1`](../campaign_audience/contracts/campaign_audience.v1.odcs.yaml) | `campaign_audience` | same domain (Marketing) |
| `franchises`                 | [`franchises.v1`](../../ordering/franchises/contracts/franchises.v1.odcs.yaml)          | `franchises`        | cross-domain (Ordering) |

meshkit binds each input as a temporary view named after the input, holding exactly the columns the
upstream contract declares. The `campaign_audience` view therefore has the audience contract's nine
columns, and nothing that is only in the physical table. Because the audience is in the same DuckDB file
as this product's output, meshkit reads it in place without a second attach (MK-27). The SQL reads only
`home_franchise_id` and `offer_product_name` from it; the two PII columns (`first_name`, `email`) are
visible in the view, in clear because the audience is in Marketing too (MK-24), but are not selected, so
they are not republished.

Versions: both are v1, the only version of each. This product does not read `catalog.products`
directly, so it has no deprecation warning to worry about; the price and offer names come in through
`campaign_audience`, which reads `products` v2.

## Output

Published table `franchise_campaign_summary.franchise_campaign_summary`, primary key `franchise_id`.
`quarantine_threshold_pct: 0`.

| Column                   | Type    | Classification | PII | Constraints                   |
| ------------------------ | ------- | -------------- | --- | ----------------------------- |
| `franchise_id`           | integer | internal       | no  | primary key, required, unique |
| `franchise_name`         | string  | internal       | no  | required                      |
| `audience_size`          | integer | internal       | no  | required, minimum 0           |
| `top_offer_product_name` | string  | internal       | no  | none (nullable)               |

This product has **no PII column**: no column is tagged `pii` and none is `restricted`. It publishes no
customer-level data, so there is nothing for MK-28 (restricted propagation) to carry over: it publishes
none of the audience's `restricted` property names (`first_name`, `email`).

## What the transform does

[`transform/franchise_campaign_summary.v1/franchise_campaign_summary.sql`](transform/franchise_campaign_summary.v1/franchise_campaign_summary.sql):

1. `offers`: count audience rows per `(home_franchise_id, offer_product_name)`.
2. `top`: per franchise, rank those offers by count descending, then `offer_product_name` ascending, and
   keep rank 1. So the top offer is the most frequent one; a tie goes to the alphabetically first name.
3. `sizes`: count audience rows per `home_franchise_id`. This is `audience_size`.
4. Start from `franchises` (so every published franchise gets a row) and left-join `sizes` and `top`.
   `audience_size` is `COALESCE(size, 0)`, cast to BIGINT.

Null rule: a franchise with no audience rows has no entry in `top`, so it gets `audience_size` 0 and
`top_offer_product_name` NULL. The column is not `required` and has no value rule, so the NULL is published
and not quarantined.

## Data quality in action

- The run fails (exit 1, published table unchanged) if an upstream table no longer honours its contract,
  if the transform's columns or types differ from the contract, if `franchise_id` is duplicated, if
  `datacontract test` fails, or if any row breaks a row rule (`franchise_id`, `franchise_name`,
  `audience_size` required; `audience_size >= 0`), because the threshold is 0.
- Sample data, as published at the time of writing (fixed-seed generators): **48 summary rows**, one per
  published franchise, of which **19 have `audience_size` 0** and a NULL top offer. The sizes sum to 113,
  the number of `campaign_audience` rows. 0 rows quarantined.
- Customers that `ordering/customers` quarantined are not in the audience (see
  [campaign_audience](../campaign_audience/README.md#data-quality-in-action)), so they are not counted here.
  The summary counts only audience rows and, by construction of the audience, only published customers.

## Sample data

This domain has no generator. The data comes from `marketing/campaign_audience` (itself built from
Ordering, Recommendations and Catalog products) and from `ordering/franchises`.

## Run and test

```bash
task up                                                    # build the whole mesh from a clean checkout
uv run python marketing/franchise_campaign_summary/run.py  # republish just this product (idempotent)
uv run pytest marketing/tests/test_franchise_campaign_summary.py -q
```

Run `marketing/campaign_audience/run.py` first if you rebuild by hand: this product reads its published
table. The tests need a built mesh (`task sample run`). They run the product once and read the published
tables read-only, then recompute the expected summary in Python from the published `campaign_audience`
and `ordering` franchises, not from the SQL.
[`test_franchise_campaign_summary.py`](../tests/test_franchise_campaign_summary.py) checks that:

- there is one row per published franchise (48 on the sample) with matching names;
- the audience sizes sum to the number of audience rows and match each franchise's recomputed count, all
  integers >= 0;
- the top offer is the most frequent offer with ties to the alphabetically first, and the sample contains
  such a tie;
- the top offer is NULL exactly when `audience_size` is 0, and the sample has both empty and non-empty
  franchises;
- the run exits 0 with no traceback, and the contract has the id, version and status above, exactly the
  four columns in order, `franchise_id` as the only primary key, a classification on every column, no `pii`
  tag and no `restricted` column;
- the contract declares `audience_size` as integer with minimum 0;
- the contract reads exactly the audience and franchises contracts.

## Failure demos

See [docs/demos.md](../../docs/demos.md). No demo targets this product. Every demo ends by rebuilding the
mesh (`task sample run`), which republishes it, and [`contract-v2`](../../docs/demos.md#contract-v2) shows
the products v2 migration that `campaign_audience`, its input, has made.
