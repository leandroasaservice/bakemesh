# procurement/supply_risk

Answers: how exposed is each cookie to its ingredient supply, and how much of what the tills sold
depends on an ingredient with one approved supplier or none? It joins Catalog's approved suppliers and
recipes to Ordering's sales ledger, the first product in the mesh to connect the supplier feed to
revenue. Owning team: `procurement-team` (contract `team`, role `owner`). Part of the
[procurement domain](../README.md).

## Contract

| File                                                             | Id                        | Version | Status | Server                                                      |
| ---------------------------------------------------------------- | ------------------------- | ------- | ------ | ----------------------------------------------------------- |
| [`supply_risk.v1.odcs.yaml`](contracts/supply_risk.v1.odcs.yaml) | `procurement.supply_risk` | 1.0.0   | active | DuckDB `warehouse/procurement.duckdb`, schema `supply_risk` |

The contract declares `slaProperties` `frequency` of 1 day and `quarantine_threshold_pct: 0`.

## Inputs

| Input (view name in the SQL) | Upstream contract                                                                    | Object               | Scope                   |
| ---------------------------- | ------------------------------------------------------------------------------------ | -------------------- | ----------------------- |
| `ingredients`                | [`ingredients.v1`](../../catalog/ingredients/contracts/ingredients.v1.odcs.yaml)     | `ingredient_sources` | cross-domain (Catalog)  |
| `products`                   | [`products.v2`](../../catalog/products/contracts/products.v2.odcs.yaml)              | `products`           | cross-domain (Catalog)  |
| `recipe_lines`               | [`products.v2`](../../catalog/products/contracts/products.v2.odcs.yaml)              | `recipe_lines`       | cross-domain (Catalog)  |
| `transactions`               | [`transactions.v2`](../../ordering/transactions/contracts/transactions.v2.odcs.yaml) | `transactions`       | cross-domain (Ordering) |

meshkit binds each input as a view holding exactly the columns the upstream contract declares, and
fails the run with `input conformance` before the transform if an upstream table no longer honours its
contract. `catalog.products` and `ordering.transactions` are read at **v2** (active), so the run prints no
deprecation warning. Two
inputs come from the same contract, one per schema object.

This is the first product outside Catalog to read `catalog.ingredients`. It uses
`ingredient_name`, `is_approved` and `origin_continent`; supplier ids and names are not republished.

## Output

Two tables, published together in one transaction. No column is PII; none is `restricted`.

### `supply_risk.product_risk`

One row per cookie on the menu. Primary key `product_id`.

| Column                      | Type    | Classification | Constraints                                                 | Meaning                                                                                                   |
| --------------------------- | ------- | -------------- | ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `product_id`                | string  | public         | required, unique, primary key, pattern `^ck-[0-9]{3}$`      |                                                                                                           |
| `product_name`              | string  | public         | required                                                    |                                                                                                           |
| `is_available`              | boolean | public         | required                                                    | Catalog's flag, copied from `products` v2                                                                 |
| `ingredient_count`          | integer | internal       | required, minimum 0                                         | recipe lines of the cookie                                                                                |
| `blocked_ingredients`       | integer | internal       | required, minimum 0                                         | ingredients with no approved supplier                                                                     |
| `single_source_ingredients` | integer | internal       | required, minimum 0                                         | ingredients with exactly one approved supplier                                                            |
| `risk_level`                | string  | internal       | required, pattern `^(blocked\|single_source\|diversified)$` | `blocked` if any ingredient is blocked, else `single_source` if any is single-sourced, else `diversified` |
| `sales_count`               | integer | internal       | required, minimum 0                                         | published transactions of the cookie                                                                      |
| `units_sold`                | integer | internal       | required, minimum 0                                         | sum of their `quantity`                                                                                   |
| `revenue_cents`             | integer | internal       | required, minimum 0                                         | sum of their `total_price`, in cents                                                                      |
| `revenue_at_risk_cents`     | integer | internal       | required, minimum 0                                         | `revenue_cents` if `risk_level` is not `diversified`, else 0                                              |

### `supply_risk.ingredient_exposure`

One row per recipe line. Primary key (`product_id`, `ingredient_name`).

| Column                       | Type    | Classification | Constraints                                                 | Meaning                                                                   |
| ---------------------------- | ------- | -------------- | ----------------------------------------------------------- | ------------------------------------------------------------------------- |
| `product_id`                 | string  | public         | required, primary key (position 1), pattern `^ck-[0-9]{3}$` |                                                                           |
| `ingredient_name`            | string  | public         | required, primary key (position 2), pattern `^[a-z ]+$`     |                                                                           |
| `approved_suppliers`         | integer | internal       | required, minimum 0                                         | suppliers of the ingredient with `is_approved`                            |
| `unapproved_suppliers`       | integer | internal       | required, minimum 0                                         | suppliers that offer it but are not approved: the candidates for approval |
| `approved_origin_continents` | integer | internal       | required, minimum 0                                         | distinct origin continents among the approved suppliers                   |
| `supply_status`              | string  | internal       | required, pattern `^(blocked\|single_source\|diversified)$` | 0, 1, or 2 or more approved suppliers                                     |

## What the transform does

One `SELECT` per object in [`transform/supply_risk.v1/`](transform/supply_risk.v1/).

1. **supply** (both files): per `ingredient_name` in `ingredients`, count the approved suppliers (and,
   for `ingredient_exposure`, the unapproved ones and the approved suppliers' distinct continents).
2. **[`ingredient_exposure.sql`](transform/supply_risk.v1/ingredient_exposure.sql)**: every recipe
   line, left-joined to `supply`. An ingredient no supplier offers has no `supply` row and counts as 0
   approved, so `blocked`. This is the same rule Catalog uses for `is_available`.
3. **[`product_risk.sql`](transform/supply_risk.v1/product_risk.sql)**:
   - **exposure**: per cookie, the recipe lines and how many of them are blocked or single-sourced.
   - **sales**: inner-joins `transactions` to `products` on `product_id` (Ordering looks each sale's id
     up once from the till's name, so the `Pecan Pies` sales count for `ck-005`; AD-016) and sums count,
     `quantity` and `total_price` per `product_id`. A sale of a cookie that is not on the menu is ignored.
   - Starts from `products`, so every cookie gets a row; left-joins exposure and sales with 0 for a
     missing value. A cookie with no recipe lines is `diversified`, consistent with Catalog calling it
     available.
   - `revenue_cents` is `round(sum(total_price) * 100)`. Revenue is what the tills charged over the
     whole published ledger, not a rolling window and not Catalog's `unit_price_cents`.

## Data quality in action

- **Row rules and the circuit breaker.** The threshold is 0: a null in a required column, a negative
  count, a malformed id or an unknown status fails the run with `broke quarantine threshold`, and the
  previous snapshot stays published.

- **Dataset rules.** A duplicate `product_id` fails with `broke unique`; a duplicate recipe line with
  `broke primary key`.

- **Quality checks** (`datacontract test`, before publishing):

  - `product_risk`: `risk_level` follows from the ingredient counts; a cookie is `blocked` exactly
    when Catalog marks it unavailable; `revenue_at_risk_cents` is the whole revenue of an at-risk
    cookie and 0 otherwise.
  - `ingredient_exposure`: `supply_status` follows from `approved_suppliers`.

  The second check holds this product's definition of "blocked" to Catalog's. If Catalog changes its
  availability rule, this run fails with
  `broke datacontract test: a cookie is blocked exactly when Catalog marks it unavailable` instead of
  publishing two disagreeing answers.

- **Expected on the sample data:** 6 `product_risk` rows and 33 `ingredient_exposure` rows, 0
  quarantined (`ops.runs`: 6 / 6 / 0 and 33 / 33 / 0).

What the sample says:

| Status          | Ingredients                                                              |
| --------------- | ------------------------------------------------------------------------ |
| `blocked`       | matcha (its only supplier is not approved)                               |
| `single_source` | eggs, molasses, oats (each has one approved and one unapproved supplier) |
| `diversified`   | almonds, apples, butter, cinnamon, flour, ginger, pecans, raisins, sugar |

Tokyo Tidbits (`ck-004`) is `blocked`; every other cookie is `single_source`, through eggs (4 cookies),
oats (2) or molasses (1). So the whole menu, all 2,997 published sales, is at risk: approving the
second egg and oat supplier would move four cookies to `diversified`.

## Sample data

This domain has no generator. The data comes from `catalog/ingredients`, `catalog/products` and
`ordering/transactions`.

## Run and test

```sh
task up                                              # build the whole mesh from a clean checkout
uv run python procurement/supply_risk/run.py         # this product alone (upstreams must be published)
uv run pytest procurement/tests -q
```

`run.py` prints `supply_risk.supply_risk.product_risk v1.0.0: published 6, quarantined 0` and
`supply_risk.supply_risk.ingredient_exposure v1.0.0: published 33, quarantined 0`.

[`../tests/test_supply_risk.py`](../tests/test_supply_risk.py) runs the product once against the built
warehouse (not parallel-safe), then recomputes both tables in Python from the published
`ingredients.ingredient_sources`, `products_v2.products`, `products_v2.recipe_lines` and
`transactions_v2.transactions`, matching sales to cookies on `product_id`. It checks:

- the run exits 0, publishes 6 and 33 rows, and prints no deprecation warning and no traceback;
- both tables equal the recomputation, row for row;
- `blocked` is exactly the set of unavailable cookies (`ck-004` on the sample), matcha is blocked, and
  all three statuses occur;
- sales count, units and revenue add up to the published ledger;
- `ck-005`'s sales count both its till names, `Pecan Pies` and `Pearly Pies`;
- the latest `ops.runs` rows are 6 / 6 / 0 and 33 / 33 / 0, `published`;
- the contract's id, version, status, domain, owner, threshold, four inputs (products and transactions at v2), primary
  keys, quality checks, and no column tagged `pii` or classified `restricted`.

[`../tests/test_supply_risk_isolated.py`](../tests/test_supply_risk_isolated.py) needs no built
warehouse. Each test copies the product and its three upstream contracts into a temporary mesh root
and writes the upstream tables by hand. It checks:

- the edge cases the sample never produces, row for row: a cookie with no sales, a cookie with no
  recipe lines (`diversified`), an ingredient no supplier offers (`blocked`), a sale under a cookie's
  old name (counted for that cookie), and two approved suppliers on one continent;
- an upstream column dropped or moved out of its type family stops the run with `input conformance`,
  and a missing upstream table does too;
- an upstream row that breaks this product's `product_id` pattern is quarantined (with its rule) and
  trips the threshold of 0;
- Catalog marking an unavailable cookie available fails the run with `datacontract test`;
- a `retired` upstream contract stops the run with `input status`;
- in every failure after a good run, the published tables are left as they were.

## Failure demos

None of the five [demos](../../docs/demos.md) targets this product. They break or exercise what it reads:
`supplier-rename` the supplier feed behind `catalog/ingredients`, `quarantine` and `duplicate-key` Ordering's
`transactions`, and `contract-v2` the coexistence of `products` v1 and v2. `upstream-break` corrupts the
published `products` v1 table, which this product does not read (it reads v2), so it is unaffected. Every
demo ends by rebuilding the mesh (`task sample run`), which republishes this product.
