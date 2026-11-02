# campaign_audience

Answers: which customers does the campaign write to, which cookie do we offer each of them at what
price, and which franchise do they buy from most? Each row is one opted-in customer who has a suggested
next cookie, with that cookie's name and price and their home franchise. Owning team: `marketing-team`
(contract `team`, role `owner`). Part of the [marketing domain](../README.md).

## Contract

| File                                                                         | Id                            | Version | Status | Server                                                          |
| ---------------------------------------------------------------------------- | ----------------------------- | ------- | ------ | --------------------------------------------------------------- |
| [`campaign_audience.v1.odcs.yaml`](contracts/campaign_audience.v1.odcs.yaml) | `marketing.campaign_audience` | 1.0.0   | active | DuckDB `warehouse/marketing.duckdb`, schema `campaign_audience` |

The contract also promises a daily refresh (`slaProperties`: `frequency` 1 `day`).

## Inputs

| Input (view name in the SQL) | Upstream contract                                                                        | Object         | Scope                          |
| ---------------------------- | ---------------------------------------------------------------------------------------- | -------------- | ------------------------------ |
| `customers`                  | [`customers.v1`](../../ordering/customers/contracts/customers.v1.odcs.yaml)              | `customers`    | cross-domain (Ordering)        |
| `franchises`                 | [`franchises.v1`](../../ordering/franchises/contracts/franchises.v1.odcs.yaml)           | `franchises`   | cross-domain (Ordering)        |
| `transactions`               | [`transactions.v2`](../../ordering/transactions/contracts/transactions.v2.odcs.yaml)     | `transactions` | cross-domain (Ordering)        |
| `next_cookie`                | [`next_cookie.v1`](../../recommendations/next_cookie/contracts/next_cookie.v1.odcs.yaml) | `next_cookie`  | cross-domain (Recommendations) |
| `products`                   | [`products.v2`](../../catalog/products/contracts/products.v2.odcs.yaml)                  | `products`     | cross-domain (Catalog)         |

How meshkit binds them: for each input it finds the table from the upstream contract's `servers` entry
and creates a temporary view named after the input. The view holds exactly the columns the upstream
contract declares, so a column that exists in the upstream table but not in its contract cannot be
reached from the SQL. Before the transform runs, meshkit checks that the table, those columns and their
type families exist, and fails the run (`input conformance`) if not. See
[contracts.md](../../docs/contracts.md#what-a-contract-author-can-trigger) (MK-19, MK-20).

Versions: everything is read at v1 except `catalog.products`, read at **v2** (`products.v2.odcs.yaml`,
`status: active`, price as integer `unit_price_cents`), and `ordering.transactions`, read at **v2**
(`transactions.v2.odcs.yaml`, `status: active`). Both are active, so the run prints no deprecation
warning. Recommendations still reads `products` v1 (deprecated) and prints the
warning naming the successor. The `contract-v2` demo asserts this difference.

## Output

Published table `campaign_audience.campaign_audience`, primary key `customer_id`.
`quarantine_threshold_pct: 0`: a single quarantined row fails the run and nothing is published.

| Column                | Type            | Classification | PII     | Constraints                   |
| --------------------- | --------------- | -------------- | ------- | ----------------------------- |
| `customer_id`         | integer         | internal       | no      | primary key, required, unique |
| `first_name`          | string          | restricted     | **yes** | required                      |
| `email`               | string          | restricted     | **yes** | required                      |
| `home_franchise_id`   | integer         | internal       | no      | required                      |
| `home_franchise_name` | string          | internal       | no      | required                      |
| `offer_product_id`    | string          | internal       | no      | required                      |
| `offer_product_name`  | string          | internal       | no      | required                      |
| `offer_price_cents`   | integer         | internal       | no      | required, minimum 1           |
| `score`               | number (DOUBLE) | internal       | no      | required, between 0 and 1     |

**Clear access (MK-24).** `ordering.customers` is another domain, so by default this product would read
its `restricted` columns as SHA-256 digests. The campaign has to write to real people, so the customers
contract grants `marketing.campaign_audience` clear access under `roles`. `card_last4` in
`ordering.transactions` is not granted, but this product does not read it.

**Restricted propagation (MK-28).** `ordering.customers` classifies `first_name` and `email` as
`restricted` and tags them `pii`. This product republishes both, so it classifies them `restricted` too,
tags them `pii` and describes them. meshkit enforces the classification by name: if a published property
has the same name as an upstream `restricted` property but is not itself `restricted`, the run is refused
(`restricted propagation`). A renamed column would not be caught. Products in Marketing, such as
`franchise_campaign_summary`, read these columns in clear. See
[contracts.md](../../docs/contracts.md#classification-and-pii).

## What the transform does

[`transform/campaign_audience.v1/campaign_audience.sql`](transform/campaign_audience.v1/campaign_audience.sql):

1. `visits`: count the rows of the `transactions` view (published transactions, one count per transaction
   regardless of quantity) per `(customer_id, franchise_id)`.
2. `home`: per customer, rank those franchises by count descending, then `franchise_id` ascending, and
   keep rank 1. So the home franchise is the one with the most transactions; a tie goes to the lowest
   `franchise_id`.
3. Start from `customers` and keep only rows with `marketing_opt_in` true.
4. Inner-join `next_cookie` on `customer_id`: a customer without a suggestion is dropped. `score` is
   copied from it.
5. Inner-join `home` and then `franchises` to get `home_franchise_id` and `home_franchise_name`. A
   customer with no transactions has no home franchise and is dropped; so is one whose home franchise is
   not a published franchise (there is no fallback to the next franchise).
6. Inner-join `products` (v2) on the suggested `product_id` to get `offer_product_id`,
   `offer_product_name` and `offer_price_cents` (v2 `unit_price_cents`). A suggestion whose product is not
   in the published `products` v2 is dropped.

The audience is therefore: opted in AND has a `next_cookie` row AND is a published customer (the
`customers` view holds only published rows; the transform has no other source of customers) AND has at
least one published transaction AND its home franchise is a published franchise AND the suggested product
is a published `products` v2 row. On the sample data only the first three rules remove anyone.

## Data quality in action

- The run fails (exit 1, published table unchanged) if an upstream table no longer honours its contract,
  if the transform's columns or types differ from the contract, if `customer_id` is duplicated, if
  `datacontract test` fails, or if any row breaks a row rule (required, `offer_price_cents >= 1`,
  `score` in [0, 1]), because the threshold is 0. Failure messages have the form
  `meshkit: <product>.<port> [<contract>] broke <guarantee>: <detail>`.
- Sample data, as published at the time of writing (the generators use fixed seeds): 298 published
  customers, 182 opted in; 187 `next_cookie` rows; **113 audience rows**, 0 quarantined.
  The 113 are the 182 opted-in customers minus the 69 who have no `next_cookie` row.
- Quarantined customers do not appear. `ordering/customers` quarantines two sample customers (malformed
  email) and does not publish them, but `next_cookie` still has rows for both. Since this product only
  reads the published `customers` view, they get no audience row. The test checks that some
  `next_cookie` customer is not a published customer.

## Sample data

This domain has no generator. The data comes from the products it reads: Ordering (customers,
franchises, transactions, from `ordering/*/generate_sample.py`), Recommendations (`next_cookie`) and
Catalog (`products` v2).

## Run and test

```bash
task up                                          # build the whole mesh from a clean checkout
uv run python marketing/campaign_audience/run.py # republish just this product (idempotent)
uv run pytest marketing/tests/test_campaign_audience.py -q
```

`run.py` is a short script whose only work is one call to `meshkit.run_product`; on the sample data it
prints `campaign_audience.campaign_audience.campaign_audience v1.0.0: published 113, quarantined 0`.
The tests need a built mesh (`task sample run`). They run the product once and read the published tables
read-only, then recompute the expected result in Python from the published upstream tables, not from the
SQL.
[`test_campaign_audience.py`](../tests/test_campaign_audience.py) checks that:

- every audience row is an opted-in customer, and the audience is exactly the opted-in customers with a
  `next_cookie` row among the published customers (one row each; the sample has opted-out customers and
  quarantined customers with a `next_cookie` row, and opted-in customers without one);
- the home franchise is the one with the most transactions, ties to the lowest id, and its name matches
  `franchises`;
- the offer id, name and price equal the suggested product's values in `products_v2`, and `score` equals
  the `next_cookie` score, with `offer_price_cents >= 1`;
- `first_name` and `email` equal the published customers' values;
- the run exits 0 and prints no "deprecated" warning;
- the contract id, version and status, the five `inputs` (including `products.v2`), the column list and
  order, the primary key, that every column declares a `classification`, and the set tagged `pii`
  (`first_name`, `email`, both restricted).

## Failure demos

See [docs/demos.md](../../docs/demos.md).

- [`contract-v2`](../../docs/demos.md#contract-v2) (`task demo:contract-v2`) runs this product and
  asserts that it prints no deprecation warning because it reads `products` v2.
- Every demo ends by rebuilding the mesh (`task sample run`), which republishes this product. None of the
  other demos breaks an input of this product directly; [`upstream-break`](../../docs/demos.md#upstream-break)
  shows, on `product_affinity`, the `input conformance` failure that any consumer gets when an upstream
  table stops honouring its contract.
