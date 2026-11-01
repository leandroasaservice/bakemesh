# Procurement domain

Procurement watches the supply behind the menu: which cookies depend on an ingredient with one approved
supplier or none, and how much of the tills' revenue that puts at risk. It owns no source data: its
product is an aggregate product, built from Catalog's and Ordering's published tables, and nothing reads
it yet.

Owner: `procurement-team` (`role: owner` in the contract `team`).

## Products

| Product                                | Contract id               | Version | Published tables                                              | Reads                                                                     |
| -------------------------------------- | ------------------------- | ------- | ------------------------------------------------------------- | ------------------------------------------------------------------------- |
| [`supply_risk`](supply_risk/README.md) | `procurement.supply_risk` | 1.0.0   | `supply_risk.product_risk`, `supply_risk.ingredient_exposure` | `ingredients`, `products` v2 (`products`, `recipe_lines`), `transactions` |

The contract is `status: active`, declares `quarantine_threshold_pct: 0` and promises a daily refresh
(`slaProperties` frequency 1 day). The product folder holds `contracts/`,
`transform/<contract stem>/<object>.sql` and a `run.py` that only calls `meshkit.run_product`.

## Dependencies

Edges are the `inputs` declared in the contract.

```mermaid
graph LR
    ING[catalog/ingredients v1] --> SR[procurement/supply_risk]
    PRD[catalog/products v2] -- products, recipe_lines --> SR
    TX[ordering/transactions v1] --> SR
```

| Upstream contract                                           | Version read | Domain   | Objects                    |
| ----------------------------------------------------------- | ------------ | -------- | -------------------------- |
| `catalog/ingredients/contracts/ingredients.v1.odcs.yaml`    | v1           | Catalog  | `ingredient_sources`       |
| `catalog/products/contracts/products.v2.odcs.yaml`          | v2 (active)  | Catalog  | `products`, `recipe_lines` |
| `ordering/transactions/contracts/transactions.v1.odcs.yaml` | v1           | Ordering | `transactions`             |

Procurement is the first domain outside Catalog to read `catalog.ingredients`.

## Data location

All Procurement data is in one DuckDB file, `warehouse/procurement.duckdb` (generated and git-ignored).

| Schema        | Contents                                                                                                                                                   |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `supply_risk` | the published tables `product_risk` and `ingredient_exposure`                                                                                              |
| `ops`         | `runs` (one row per output port per run) and the quarantine tables `supply_risk__product_risk__quarantine`, `supply_risk__ingredient_exposure__quarantine` |

During a run meshkit also writes a `supply_risk__staging` schema, dropped after the swap or on failure.
The domain has no operational schema and no generator.

## Run order

meshkit does not derive an order from the contracts. `supply_risk` must run after `catalog/ingredients`,
`catalog/products` and `ordering/transactions`; it does not depend on Recommendations or Marketing. The
Taskfile `run` lists it last, after Marketing, so `task up` and `task test` build and test it.

```bash
task up                                        # setup, sample data, every product
uv run python procurement/supply_risk/run.py   # upstreams must be published
uv run pytest procurement/tests -q             # needs a built mesh
```

## More

- [docs/architecture.md](../docs/architecture.md): domains, product flow, where data lives, the run pipeline.
- [docs/contracts.md](../docs/contracts.md): the contract fields meshkit reads and the guarantee each triggers.
