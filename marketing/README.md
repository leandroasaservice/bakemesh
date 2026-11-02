# Marketing domain

Marketing builds the campaign: who to write to, what to offer them, and how big the campaign is at each
franchise. It owns two data products and publishes them from `warehouse/marketing.duckdb`. It has no
operational source data of its own: both are aggregate products, built from other domains' published
tables.

Owner team: `marketing-team` (role `owner` in both contracts).

## Products

| Product                                                              | Contract id                            | Version | Published table                                         | Reads                                                                   |
| -------------------------------------------------------------------- | -------------------------------------- | ------- | ------------------------------------------------------- | ----------------------------------------------------------------------- |
| [`campaign_audience`](campaign_audience/README.md)                   | `marketing.campaign_audience`          | 1.0.0   | `campaign_audience.campaign_audience`                   | `customers`, `franchises`, `transactions`, `next_cookie`, `products` v2 |
| [`franchise_campaign_summary`](franchise_campaign_summary/README.md) | `marketing.franchise_campaign_summary` | 1.0.0   | `franchise_campaign_summary.franchise_campaign_summary` | `campaign_audience`, `franchises`                                       |

Both contracts are `status: active`, declare `quarantine_threshold_pct: 0` and promise a daily refresh
(`slaProperties` frequency 1 day). Each product folder holds `contracts/`, `transform/<contract stem>/<object>.sql`
and a `run.py` that only calls `meshkit.run_product`. No contract check is implemented in this domain;
meshkit does that (see [architecture](../docs/architecture.md#the-run-pipeline)).

## Dependencies

Edges are the `inputs` declared in the two contracts. A consumer reads an upstream table only through the
upstream contract, so it sees only the columns that contract declares.

```mermaid
graph LR
    CU[ordering/customers v1] --> CA[marketing/campaign_audience]
    FR[ordering/franchises v1] --> CA
    TX[ordering/transactions v2] --> CA
    NC[recommendations/next_cookie v1] --> CA
    PRD[catalog/products v2] --> CA
    CA --> SUM[marketing/franchise_campaign_summary]
    FR --> SUM
```

| Upstream contract                                                      | Version read | Domain                  | Read by                                           |
| ---------------------------------------------------------------------- | ------------ | ----------------------- | ------------------------------------------------- |
| `ordering/customers/contracts/customers.v1.odcs.yaml`                  | v1           | Ordering                | `campaign_audience`                               |
| `ordering/franchises/contracts/franchises.v1.odcs.yaml`                | v1           | Ordering                | `campaign_audience`, `franchise_campaign_summary` |
| `ordering/transactions/contracts/transactions.v2.odcs.yaml`            | v2           | Ordering                | `campaign_audience`                               |
| `recommendations/next_cookie/contracts/next_cookie.v1.odcs.yaml`       | v1           | Recommendations         | `campaign_audience`                               |
| `catalog/products/contracts/products.v2.odcs.yaml`                     | v2 (active)  | Catalog                 | `campaign_audience`                               |
| `marketing/campaign_audience/contracts/campaign_audience.v1.odcs.yaml` | v1           | Marketing (same domain) | `franchise_campaign_summary`                      |

Marketing reads `catalog.products` v2, so it never prints the deprecation warning that readers of v1
(Recommendations) print; see the `contract-v2` demo in [demos](../docs/demos.md#contract-v2).

Nothing downstream consumes Marketing: no contract outside `marketing/` lists a Marketing contract in its
`inputs`. Only `franchise_campaign_summary` reads `campaign_audience`, within the domain.

## Data location

All Marketing data is in one DuckDB file, `warehouse/marketing.duckdb` (generated and git-ignored).

| Schema                       | Contents                                                                                                                                                                                                                 |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `campaign_audience`          | the published table `campaign_audience`                                                                                                                                                                                  |
| `franchise_campaign_summary` | the published table `franchise_campaign_summary`                                                                                                                                                                         |
| `ops`                        | `runs` (one row per output port per run) and one quarantine table per published object: `ops.campaign_audience__campaign_audience__quarantine`, `ops.franchise_campaign_summary__franchise_campaign_summary__quarantine` |

During a run meshkit also writes `<schema>__staging` schemas, dropped after the swap or on failure.
Marketing has no operational schema (no `till` or `recipe_book` equivalent), so it has no sample-data
generator: its input data comes from the upstream products listed above.

## Run order

`task run` publishes the products in a fixed order (the Taskfile lists them; meshkit does not derive it
from the contracts). Marketing runs after everything it reads; only `procurement/supply_risk`, which
reads no Marketing product, comes after it:

```text
catalog/ingredients -> catalog/products -> ordering/franchises -> ordering/customers -> ordering/transactions
-> recommendations/product_affinity -> recommendations/next_cookie
-> marketing/campaign_audience -> marketing/franchise_campaign_summary -> procurement/supply_risk
```

`campaign_audience` must run before `franchise_campaign_summary`, which reads its published table.

```bash
task up                                                   # setup, sample data, every product
uv run python marketing/campaign_audience/run.py
uv run python marketing/franchise_campaign_summary/run.py
uv run pytest marketing/tests -q                          # needs a built mesh
```

## More

- [docs/architecture.md](../docs/architecture.md): domains, product flow, where data lives, the run pipeline.
- [docs/contracts.md](../docs/contracts.md): the contract fields meshkit reads and the guarantee each triggers.
- [docs/demos.md](../docs/demos.md): the five failure demos.
