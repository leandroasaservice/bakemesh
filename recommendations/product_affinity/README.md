# recommendations/product_affinity

Part of the [Recommendations domain](../README.md).

## Purpose and owner

Which cookies are bought together? For every ordered pair of different cookies, the product counts the
distinct customers who bought both and the share of the first cookie's buyers that this is. The result
is the building block [`next_cookie`](../next_cookie/README.md) uses to suggest a cookie.

Owner: `recommendations-team` (`role: owner` in the contract `team`).

## Contract

| File                                                                       | Id                                 | Version | Status | Server                                                                        |
| -------------------------------------------------------------------------- | ---------------------------------- | ------- | ------ | ----------------------------------------------------------------------------- |
| [`product_affinity.v1.odcs.yaml`](contracts/product_affinity.v1.odcs.yaml) | `recommendations.product_affinity` | 1.0.0   | active | `local`, DuckDB `warehouse/recommendations.duckdb`, schema `product_affinity` |

The contract also declares `slaProperties` `frequency: 1 day` and the two inputs below.

## Inputs

| Input (view name in the SQL) | Upstream contract                                                                                                              | Object         | Domain                      |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------ | -------------- | --------------------------- |
| `products`                   | [`catalog/products/contracts/products.v1.odcs.yaml`](../../catalog/products/contracts/products.v1.odcs.yaml)                   | `products`     | cross-domain (Catalog), v1  |
| `transactions`               | [`ordering/transactions/contracts/transactions.v2.odcs.yaml`](../../ordering/transactions/contracts/transactions.v2.odcs.yaml) | `transactions` | cross-domain (Ordering), v1 |

meshkit reads an input only through the upstream contract
([`inputs.py`](../../meshkit/src/meshkit/inputs.py)). It finds the table from the upstream contract's
`server` (database, schema) and the object's physical name, checks that the table exists and that every
column the contract declares is there with a compatible type family, then creates a temporary view named
after the input that contains exactly those columns. A column the upstream table has but its contract
does not declare is unreachable from the SQL. This transform uses `products.product_id`,
`transactions.customer_id` and `transactions.product_id`.

**Version.** `products` is read at major 1, whose status is `deprecated`; v2 (prices in integer cents,
schema `products_v2`) is the active successor. Each run prints this line on stderr:

```text
meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
```

The run still succeeds. Had v1 been `retired`, meshkit would refuse the input (`broke input status`).
Moving to v2 means changing the `inputs` entry in this contract; the SQL only uses `product_id` and
`product_name`, which both majors declare. The [contract-v2 demo](../../docs/demos.md#contract-v2) shows
the coexistence: Recommendations reads v1 and is warned, Marketing reads v2 and is not.

## Output

Published table `product_affinity.product_affinity` in `warehouse/recommendations.duckdb`. Primary key
(`product_id`, `paired_product_id`). `quarantine_threshold_pct`: **0**.

| Column              | Type            | Classification | PII | Constraints                      |
| ------------------- | --------------- | -------------- | --- | -------------------------------- |
| `product_id`        | string          | internal       | no  | required, primary key position 1 |
| `paired_product_id` | string          | internal       | no  | required, primary key position 2 |
| `shared_customers`  | integer         | internal       | no  | required, minimum 1              |
| `confidence`        | number (DOUBLE) | internal       | no  | required, between 0 and 1        |

No column is tagged `pii`.

## What the transform does

[`transform/product_affinity.v1/product_affinity.sql`](transform/product_affinity.v1/product_affinity.sql):

1. **buyers.** Joins `transactions` to `products` on `product_id` (Ordering looks each sale's id up once
   from the till's name, so a sale under a cookie's old name, `Pecan Pies`, still counts for `ck-005`;
   AD-016) and keeps the distinct (`customer_id`, `product_id`) pairs. It is an inner join: a sale of a
   cookie that is not on the menu matches nothing and is ignored.
2. **buyer_counts.** Per `product_id`, the number of distinct buyers.
3. **pairs.** Self-joins `buyers` on the same `customer_id` with different `product_id` and counts
   customers per ordered pair. That count is `shared_customers`.
4. **Result.** `confidence = shared_customers / buyers of product_id`, where `product_id` is the first
   cookie of the pair. `shared_customers` is symmetric (A,B equals B,A); `confidence` is not. A pair
   appears only if at least one customer bought both, and a cookie is never paired with itself. There
   is no ranking or tie-break in this product; ranking happens in `next_cookie`.

## Data quality in action

- `quarantine_threshold_pct` is 0, so one row breaking a row rule (a null in a required column,
  `shared_customers` below 1, `confidence` outside 0..1) fails the run with
  `broke quarantine threshold` and nothing is published. A duplicate (`product_id`, `paired_product_id`) fails it with
  `broke primary key`. The transform must also return exactly the four declared columns, in the
  declared type families (`broke column set` / `broke column type`).
- Expected on the sample data: **30 rows** (6 cookies, so all 6 x 5 ordered pairs occur) and 0
  quarantined. `shared_customers` ranges from 186 to 215 and `confidence` from about 0.775 to 0.853.
  The latest `ops.runs` row records `published_rows = 30`, `quarantined_rows = 0`.
- **An upstream column disappears.** The run stops before the transform, naming the upstream id,
  version, object and column. The [upstream-break demo](../../docs/demos.md#upstream-break) renames
  `product_name` in the published `products.products` table and gets:

```text
meshkit: product_affinity.products [.../products.v1.odcs.yaml] broke input conformance: upstream catalog.products v1.0.0 object products: column product_name is missing
```

The published table is unchanged (30 rows still served). A column whose type leaves the contract's type
family fails the same way (`column X is <family>, expected the <type> family`).

## Sample data

This domain has no generator. The data comes from two upstream products: `catalog/products` (the menu,
published as `products.products`) and `ordering/transactions` (the sales, published as
`transactions.transactions`; 2,997 rows after quarantine). `task sample` generates their sources and
`task run` publishes them before this product runs.

## Run and test

```bash
task up                                                   # whole mesh from a clean checkout
uv run python recommendations/product_affinity/run.py     # this product alone (upstreams must be published)
uv run pytest recommendations/tests/test_product_affinity.py -q
```

[`../tests/test_product_affinity.py`](../tests/test_product_affinity.py) runs against the built
warehouse (not parallel-safe) and re-runs the product to capture its stderr. It recomputes the expected
table in Python from the published `products.products` and `transactions_v2.transactions`, on
`product_id`, not from the SQL, and checks:

- no cookie is paired with itself and every pair is unique;
- `shared_customers` and `confidence` equal the recomputed values, for exactly the same set of pairs;
- values stay in the contract ranges and `shared_customers` is symmetric;
- the contract declares `shared_customers` minimum 1 and `confidence` 0..1;
- the run exits 0, prints the products v1 deprecation line above and no traceback, and no warning
  naming `ordering.transactions`;
- `ck-005`'s buyers are the customers of either till name, `Pecan Pies` or `Pearly Pies`;
- the contract's id, version, status, two inputs and pair primary key, and a `classification` on every column;
- `ops.runs` records the latest published run with contract version 1.0.0, the published row count
  and 0 quarantined rows.

## Failure demos

Both are described in [docs/demos.md](../../docs/demos.md).

- [`upstream-break`](../../docs/demos.md#upstream-break) (`task demo:upstream-break`): half (a) runs
  this product against a `products` table that no longer honours its v1 contract and expects the
  failure above.
- [`contract-v2`](../../docs/demos.md#contract-v2) (`task demo:contract-v2`): runs this product and
  checks it prints the deprecation warning while `catalog.products` v1 and v2 coexist.
