# Catalog

Catalog owns two things: what Bakehouse can buy and what it sells. It guards itself from the
supplier's ingredient feed with an anti-corruption layer (ACL), and it publishes the cookie menu with
a flag saying which cookies can be baked today. The owner of every contract in the domain is
`catalog-team` (`team` with `role: owner`).

This page covers the domain. Each product has its own README with the contract, columns, transform,
data-quality behaviour and tests.

## Products

| Product                                | Contract id and version     | Status     | Published tables                                                                | Reads                                                                  |
| -------------------------------------- | --------------------------- | ---------- | ------------------------------------------------------------------------------- | ---------------------------------------------------------------------- |
| [`ingredients`](ingredients/README.md) | `catalog.ingredients` 1.0.0 | active     | `ingredients.ingredient_sources`                                                | the supplier's CSV, through ACL contract `catalog.supplier-feed` 1.0.0 |
| [`products`](products/README.md)       | `catalog.products` 2.1.0    | active     | `products_v2.products`, `products_v2.recipe_lines`, `products_v2.product_names` | `ingredients`, plus `recipe_book.*`                                    |
| [`products`](products/README.md)       | `catalog.products` 1.0.0    | deprecated | `products.products`, `products.recipe_lines`                                    | the same input as v2                                                   |

`products` publishes two contracts from one run: v1 (decimal dollars) is kept beside v2 (integer
cents) until every consumer has migrated.

## How the domain fits in the mesh

```text
external/supplier/ingredients_feed.csv
        |  ACL contract catalog.supplier-feed
        v
catalog/ingredients  --- ingredients.v1 (same domain) --->  catalog/products
                                                              ^
recipe_book.* (catalog.duckdb, uncontracted, own schema) -----+
                                                              |
        products.v1 (deprecated) --> recommendations/product_affinity
        products.v1 (deprecated) --> recommendations/next_cookie
        products.v2              --> marketing/campaign_audience
        products.v2              --> procurement/supply_risk  (products, recipe_lines)
        products.v2              --> ordering/transactions    (product_names)
catalog/ingredients  --- ingredients.v1 --->  procurement/supply_risk
```

The edges are the `inputs` entries declared in the contracts:

| Edge                                                | Declared in                                                    | Notes                                                                                           |
| --------------------------------------------------- | -------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| supplier CSV to `ingredients`                       | `ingredients.v1.odcs.yaml` (input `supplier_feed`)             | read through [`supplier_feed.acl.odcs.yaml`](ingredients/contracts/supplier_feed.acl.odcs.yaml) |
| `ingredients` to `products`                         | `products.v2.odcs.yaml` (input `ingredients`)                  | same domain; v1 uses it too because meshkit unions the inputs of a product's contracts          |
| `recipe_book` to `products`                         | none                                                           | Catalog's own operational schema, internal and uncontracted                                     |
| `products` v1 to `recommendations/product_affinity` | `product_affinity.v1.odcs.yaml`                                | deprecated upstream: meshkit prints a warning and continues                                     |
| `products` v1 to `recommendations/next_cookie`      | `next_cookie.v1.odcs.yaml`                                     | deprecated upstream: warning                                                                    |
| `products` v2 to `marketing/campaign_audience`      | `campaign_audience.v1.odcs.yaml`                               | no warning                                                                                      |
| `products` v2 to `procurement/supply_risk`          | `supply_risk.v1.odcs.yaml` (inputs `products`, `recipe_lines`) | no warning                                                                                      |
| `products` v2 to `ordering/transactions`            | `transactions.v2.odcs.yaml` (input `product_names`)            | no warning; Ordering looks each sale's `product_id` up by the till's name (AD-016)              |
| `ingredients` to `procurement/supply_risk`          | `supply_risk.v1.odcs.yaml` (input `ingredients`)               | the only reader of `ingredients` outside Catalog                                                |

Catalog reads no other domain. No other domain reads `recipe_book` or the ACL view, and the transform
sandbox makes that a rule (MK-34); other domains see only the published tables, and only through the
contracts: `products` (Recommendations at v1, Marketing and Procurement at v2) and `ingredients`
(Procurement).

## Data location

| What                                               | Where                                                                                  | Written by                                                                           |
| -------------------------------------------------- | -------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------ |
| Supplier feed (external CSV, outside every domain) | `external/supplier/ingredients_feed.csv`                                               | `ingredients/generate_sample.py`                                                     |
| Domain database                                    | `warehouse/catalog.duckdb`                                                             | meshkit (published schemas, `ops`) and `products/generate_sample.py` (`recipe_book`) |
| `ingredients` schema                               | published `ingredient_sources`                                                         | `ingredients/run.py`                                                                 |
| `products` schema                                  | published v1 `products`, `recipe_lines` (deprecated)                                   | `products/run.py`                                                                    |
| `products_v2` schema                               | published v2 `products`, `recipe_lines`                                                | `products/run.py`                                                                    |
| `recipe_book` schema                               | `cookies`, `recipe_lines`: the source data of `products`                               | `products/generate_sample.py`                                                        |
| `ops` schema                                       | `runs`, `acl__supplier_feed__quarantine` and one quarantine table per published object | meshkit                                                                              |

`warehouse/` and `external/` are generated and git-ignored; `task clean` deletes them.

## Run order

The Taskfile `run` task runs the products in dependency order, and Catalog comes first:

```text
catalog/ingredients  ->  catalog/products  ->  ordering/...  ->  recommendations/...  ->  marketing/...  ->  procurement/...
```

`ingredients` must run before `products` because `products` reads the published
`ingredients.ingredient_sources`. `task sample` generates the data in the same order (ingredients
feed, then recipe book). Meshkit does not derive the order from the contracts; the Taskfile lists it.

```sh
task up                                   # setup, sample, run: the whole mesh
uv run python catalog/ingredients/run.py  # one product (needs the sample data first)
uv run pytest catalog/tests -q            # this domain's tests (build the mesh first)
```

## Folder layout

```text
catalog/
  pyproject.toml            the domain's package (depends on meshkit)
  ingredients/              contracts/, transform/, generate_sample.py, run.py
  products/                 contracts/, transform/, generate_sample.py, run.py
  tests/                    test_ingredients*.py, test_products*.py
```

## Further reading

- [Architecture](../docs/architecture.md): domains, flows, where data lives, the run pipeline.
- [Contracts](../docs/contracts.md): contract conventions and the guarantee each field triggers.
- [Demos](../docs/demos.md): the failure demos; `supplier-rename`, `quarantine`, `upstream-break` and `contract-v2` involve Catalog.
