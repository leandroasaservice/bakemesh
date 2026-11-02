# Recommendations domain

Recommendations correlates what the other domains publish. It learns which cookies are bought together
and suggests each customer one cookie they have not tried. It owns no source data: both are aggregate
products, built from products published by Catalog and Ordering, and are read in turn by Marketing.

Owner: `recommendations-team` (the `owner` in the `team` of both contracts).

For how domains, products and meshkit fit together see [../docs/architecture.md](../docs/architecture.md);
for the contract fields meshkit reads and enforces see [../docs/contracts.md](../docs/contracts.md).

## Products

| Product                                          | Contract id                        | Version | Published table                     | Question it answers                                  |
| ------------------------------------------------ | ---------------------------------- | ------- | ----------------------------------- | ---------------------------------------------------- |
| [`product_affinity`](product_affinity/README.md) | `recommendations.product_affinity` | 1.0.0   | `product_affinity.product_affinity` | Which cookies are bought together, and how strongly? |
| [`next_cookie`](next_cookie/README.md)           | `recommendations.next_cookie`      | 1.0.0   | `next_cookie.next_cookie`           | Which cookie should each customer try next?          |

Each product folder holds `contracts/` (one ODCS contract), `transform/<contract file stem>/<object>.sql`
(one `SELECT`) and a `run.py` of a few lines that hands the folder to `meshkit.run_product`. The domain
folder also has [`tests/`](tests/) and a `pyproject.toml` that depends only on meshkit.

## Data location

Both products publish into one DuckDB file, `warehouse/recommendations.duckdb` (generated and
git-ignored). The contract's `servers` entry is the only place the location is written.

| Schema             | Contents                                                                                                                                                |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `product_affinity` | the published table `product_affinity`                                                                                                                  |
| `next_cookie`      | the published table `next_cookie`                                                                                                                       |
| `ops`              | `runs` (one row per product run), and the quarantine tables `product_affinity__product_affinity__quarantine` and `next_cookie__next_cookie__quarantine` |

Both contracts set `quarantine_threshold_pct` to 0: any quarantined row fails the run. A
`<schema>__staging` schema exists only during a run. The domain has no operational source schema and no
generator.

## Dependencies between domains

Taken from the `inputs` in the two contracts:

```mermaid
graph LR
    PRD[catalog/products<br/>products.v1, deprecated] -- products.v1 --> AFF[product_affinity]
    TX[ordering/transactions<br/>transactions.v2] -- transactions.v2 --> AFF
    TX -- transactions.v2 --> NC[next_cookie]
    PRD -- products.v1 --> NC
    AFF -- product_affinity.v1 --> NC
    NC -- next_cookie.v1 --> CA[marketing/campaign_audience]
```

| Direction  | Domain and product            | Contract read                                                          | Used by       |
| ---------- | ----------------------------- | ---------------------------------------------------------------------- | ------------- |
| Upstream   | Catalog `products`            | `catalog/products/contracts/products.v1.odcs.yaml` (deprecated)        | both products |
| Upstream   | Ordering `transactions`       | `ordering/transactions/contracts/transactions.v2.odcs.yaml`            | both products |
| Downstream | Marketing `campaign_audience` | reads `recommendations/next_cookie/contracts/next_cookie.v1.odcs.yaml` | `next_cookie` |

`product_affinity` is read inside the domain only, by `next_cookie`. Recommendations reads
`catalog.products` at major 1, which is `deprecated` (v2 is active), so each run of either product
prints
`meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml`. Marketing already reads v2. Every input is read
only through the upstream contract: meshkit exposes only the columns the contract declares and fails the
run before any transform if the table does not honour it.

## Run order in the mesh

meshkit does not derive an order from the contracts; the Taskfile `run` lists the products in
dependency order. Recommendations runs after Ordering and before Marketing, and `product_affinity`
before `next_cookie`:

```text
catalog/ingredients -> catalog/products -> ordering/franchises -> ordering/customers -> ordering/transactions
  -> recommendations/product_affinity -> recommendations/next_cookie
  -> marketing/campaign_audience -> marketing/franchise_campaign_summary -> procurement/supply_risk
```

```bash
task up                                                   # setup, sample, run: the whole mesh
uv run python recommendations/product_affinity/run.py     # one product (upstreams must be published)
uv run python recommendations/next_cookie/run.py
uv run pytest recommendations/tests -q                    # this domain's tests (mesh must be built)
```

`task test` builds the mesh and runs every suite, including `recommendations/tests`. The tests read the
published tables of the shared warehouse, so they are not parallel-safe.

## Failure demos

[`upstream-break`](../docs/demos.md#upstream-break) and [`contract-v2`](../docs/demos.md#contract-v2) in
[../docs/demos.md](../docs/demos.md) involve this domain; the product READMEs say how.
