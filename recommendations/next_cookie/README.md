# recommendations/next_cookie

Part of the [Recommendations domain](../README.md).

## Purpose and owner

Which one cookie should each customer try next? For every customer, the product takes the cookie they
bought most, looks at which available cookie that one is most often bought with
([`product_affinity`](../product_affinity/README.md)), and suggests it if the customer has never bought
it. A customer for whom no such cookie exists gets no row. [`marketing/campaign_audience`](../../marketing/campaign_audience/contracts/campaign_audience.v1.odcs.yaml)
reads this table to build its offers.

Owner: `recommendations-team` (`role: owner` in the contract `team`).

## Contract

| File                                                             | Id                            | Version | Status | Server                                                                   |
| ---------------------------------------------------------------- | ----------------------------- | ------- | ------ | ------------------------------------------------------------------------ |
| [`next_cookie.v1.odcs.yaml`](contracts/next_cookie.v1.odcs.yaml) | `recommendations.next_cookie` | 1.0.0   | active | `local`, DuckDB `warehouse/recommendations.duckdb`, schema `next_cookie` |

The contract also declares `slaProperties` `frequency: 1 day` and the three inputs below.

## Inputs

| Input (view name in the SQL) | Upstream contract                                                                                                                         | Object             | Domain                      |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | ------------------ | --------------------------- |
| `transactions`               | [`ordering/transactions/contracts/transactions.v2.odcs.yaml`](../../ordering/transactions/contracts/transactions.v2.odcs.yaml)            | `transactions`     | cross-domain (Ordering), v1 |
| `products`                   | [`catalog/products/contracts/products.v1.odcs.yaml`](../../catalog/products/contracts/products.v1.odcs.yaml)                              | `products`         | cross-domain (Catalog), v1  |
| `product_affinity`           | [`recommendations/product_affinity/contracts/product_affinity.v1.odcs.yaml`](../product_affinity/contracts/product_affinity.v1.odcs.yaml) | `product_affinity` | same domain, v1             |

meshkit reads an input only through the upstream contract
([`inputs.py`](../../meshkit/src/meshkit/inputs.py)). It finds the table from the upstream contract's
`server` and the object's physical name, checks that the table exists and that every column the
contract declares is there with a compatible type family, then creates a temporary view named after the
input that contains exactly those columns. A column the upstream table has but its contract does not
declare is unreachable from the SQL. For the same-domain input the already-open
`recommendations.duckdb` is reused, so `product_affinity` is read in place from its published schema.
This transform uses `transactions.customer_id`, `.product_id`, `.quantity`; `products.product_id`,
`.is_available`; and `product_affinity.product_id`, `.paired_product_id`,
`.confidence`.

**Version.** `products` is read at major 1, whose status is `deprecated`; v2 (prices in integer cents,
schema `products_v2`) is the active successor. Each run prints this line on stderr:

```text
meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
```

The run still succeeds. Had v1 been `retired`, meshkit would refuse the input (`broke input status`).
Moving to v2 means changing the `inputs` entry in this contract; the SQL only uses columns that both
majors declare. The [contract-v2 demo](../../docs/demos.md#contract-v2) shows the coexistence:
Recommendations reads v1 and is warned, Marketing reads v2 and is not.

## Output

Published table `next_cookie.next_cookie` in `warehouse/recommendations.duckdb`. Primary key
`customer_id`. `quarantine_threshold_pct`: **0**.

| Column             | Type            | Classification | PII | Constraints                                     |
| ------------------ | --------------- | -------------- | --- | ----------------------------------------------- |
| `customer_id`      | integer         | internal       | no  | required, unique, primary key                   |
| `product_id`       | string          | internal       | no  | required; the suggested cookie                  |
| `basis_product_id` | string          | internal       | no  | required; the cookie the suggestion is based on |
| `score`            | number (DOUBLE) | internal       | no  | required, between 0 and 1                       |

No column is tagged `pii`.

## What the transform does

[`transform/next_cookie.v1/next_cookie.sql`](transform/next_cookie.v1/next_cookie.sql):

1. **bought.** Joins `transactions` to `products` on `product_id` (Ordering looks each sale's id up once
   from the till's name; AD-016) and sums `quantity` per (`customer_id`, `product_id`). It is an inner
   join: a sale of a cookie that is not on the menu is ignored.
   Customers come from the transactions, not from the customers product.
2. **basis.** Per customer, the cookie with the highest bought quantity (`qty`). Tie: the lowest
   `product_id` (string order).
3. **candidates.** From `product_affinity`, the cookies paired with the customer's basis
   (`product_id = basis`), keeping only those that are **available** (`products.is_available`) and
   that the customer **has not bought** (no row in `bought` for that customer and cookie).
4. **suggestion.** Per customer, the candidate with the highest `confidence`. Tie: the lowest
   `product_id`. `product_id` is the suggestion, `basis_product_id` the basis, and `score` is that
   affinity `confidence` (the share of the basis cookie's buyers who also bought the suggestion).
5. A customer with no candidate (their basis has no available, untried pair) produces no row.

## Data quality in action

- `quarantine_threshold_pct` is 0, so one row breaking a row rule (a null in a required column,
  `score` outside 0..1) fails the run with `broke quarantine threshold` and nothing is published. A
  duplicate `customer_id` fails it with `broke unique`. The transform must also return exactly the four
  declared columns, in the declared type families (`broke column set` / `broke column type`).
- Expected on the sample data: **300 customers with transactions, 187 rows published, 113 customers
  without a suggestion**, 0 quarantined. All scores lie between about 0.775 and 0.853. The unavailable
  cookie (`ck-004`, Tokyo Tidbits) is never suggested, although it can be a basis (44 customers have it
  as their most-bought cookie; 36 of them get a suggestion).
- **An upstream column disappears.** The run stops before the transform, naming the upstream id,
  version, object and column, with the input name as the port, for example
  `meshkit: next_cookie.products [...products.v1.odcs.yaml] broke input conformance: upstream catalog.products v1.0.0 object products: column product_name is missing`. The same applies to
  `transactions` and, in the same domain, to `product_affinity`
  (`upstream recommendations.product_affinity v1.0.0 object product_affinity: column ... is missing`). The
  [upstream-break demo](../../docs/demos.md#upstream-break) exercises this on `product_affinity`'s
  `products` input; the mechanism for `next_cookie` is the same code path, not a separate demo.
  The published table stays as it was.

## Sample data

This domain has no generator. The data comes from three upstream products: `catalog/products` (the menu
and availability, `products.products`), `ordering/transactions` (the sales, `transactions.transactions`;
2,997 rows after quarantine) and `recommendations/product_affinity` (30 pairs). `task sample` generates
the sources and `task run` publishes the products in order; `next_cookie` runs right after
`product_affinity`.

## Run and test

```bash
task up                                              # whole mesh from a clean checkout
uv run python recommendations/next_cookie/run.py     # this product alone (upstreams must be published)
uv run pytest recommendations/tests/test_next_cookie.py -q
```

[`../tests/test_next_cookie.py`](../tests/test_next_cookie.py) runs against the built warehouse
(not parallel-safe) and re-runs the product to capture its stderr. It recomputes the expected table in
Python from the published `products.products`, `transactions_v2.transactions` (on `product_id`) and
`product_affinity.product_affinity`, not from the SQL, and checks:

- no customer is suggested a cookie they bought or one that is unavailable (and the catalog has an
  unavailable cookie to test against);
- the basis is the most-bought cookie by quantity, ties to the lowest id;
- suggestion, basis and score equal the best-confidence available untried candidate, ties to the lowest
  id, and every score is within 0..1;
- the published customers are exactly those with a candidate, there is one row per customer, and some
  customers have no row;
- the contract declares `score` between 0 and 1;
- the run exits 0 and prints the products v1 deprecation line above, and no warning naming
  `ordering.transactions`;
- the contract's id, version, status, three inputs, `customer_id` as the only primary key, a
  classification on every column and no `pii` tag.

## Failure demos

Both are described in [docs/demos.md](../../docs/demos.md).

- [`contract-v2`](../../docs/demos.md#contract-v2) (`task demo:contract-v2`): runs this product and
  checks it prints the deprecation warning while `catalog.products` v1 and v2 coexist.
- [`upstream-break`](../../docs/demos.md#upstream-break) (`task demo:upstream-break`): breaks the
  `products` v1 table. The demo runs `product_affinity`, not this product; `next_cookie` reads the same
  table through the same contract.
