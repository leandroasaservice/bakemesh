# Ordering

Ordering publishes what the Bakehouse tills recorded: which franchises run a till, which customers bought
at one, and every sale. It is a source-aligned domain: each product is a thin transform over the domain's
own operational `till` schema, and the transform renames the till's vocabulary into the published one.
`transactions` v2 also reads one Catalog port, `product_names`, to give each sale Catalog's `product_id`
(AD-016).
The owner of all three contracts is the team `ordering-team` (`team: [{username: ordering-team, role: owner}]`).

## Products

| Product                                | Contract (id, version)                     | Published table                | Quarantine threshold | Sample data in / published / quarantined |
| -------------------------------------- | ------------------------------------------ | ------------------------------ | -------------------- | ---------------------------------------- |
| [franchises](franchises/README.md)     | `ordering.franchises` 1.0.0                | `franchises.franchises`        | 10 %                 | 48 / 48 / 0                              |
| [customers](customers/README.md)       | `ordering.customers` 1.0.0                 | `customers.customers`          | 5 %                  | 300 / 298 / 2                            |
| [transactions](transactions/README.md) | `ordering.transactions` 2.0.0              | `transactions_v2.transactions` | 5 %                  | 3,000 / 2,997 / 3                        |
| [transactions](transactions/README.md) | `ordering.transactions` 1.0.0 (deprecated) | `transactions.transactions`    | 5 %                  | 3,000 / 2,997 / 3                        |

Every contract but `transactions` v1 (`deprecated`, superseded by v2) has `status: active`; all promise a daily refresh (`slaProperties`: `frequency` 1 `day`).
Each product folder holds `contracts/`, `transform/<contract file stem>/<object>.sql`, `generate_sample.py`
and a `run.py` that only hands its folder to `meshkit.run_product`. The checks themselves live in
[meshkit](../meshkit/README.md), not in this domain.

## Data location

Everything lives in one DuckDB file, `warehouse/ordering.duckdb` (generated and git-ignored).

| Schema                                    | Written by                             | Contents                                                                                                                                                                                                               |
| ----------------------------------------- | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `till`                                    | the three `generate_sample.py` scripts | `till.franchises`, `till.customers`, `till.transactions`: the operational source (system of record). Internal to Ordering and uncontracted; no `inputs` entry points at it                                             |
| `franchises`, `customers`, `transactions` | meshkit, on publish                    | The published tables. This is the only part of Ordering other domains read, and only through the contracts' `servers` entry                                                                                            |
| `<schema>__staging`                       | meshkit                                | Clean rows awaiting the audit; dropped after the swap or on failure                                                                                                                                                    |
| `ops`                                     | meshkit                                | `ops.runs` (one row per port per run) and one append-only quarantine table per product: `ops.franchises__franchises__quarantine`, `ops.customers__customers__quarantine`, `ops.transactions__transactions__quarantine` |

See [architecture.md](../docs/architecture.md#where-data-lives) for the columns of `ops.runs` and of a
quarantine table.

## Products and their consumers

The arrows into Ordering's products are the till (an own operational schema, so no declared input). The arrows
out are the `inputs` entries of the reading products' contracts.

```mermaid
graph LR
    TILL[(ordering.duckdb<br/>till.*)] --> FR[franchises]
    TILL --> CU[customers]
    TILL --> TX[transactions]
    PN[catalog/products] -- product_names --> TX
    TX -- transactions.v2 --> AFF[recommendations/product_affinity]
    TX -- transactions.v2 --> NC[recommendations/next_cookie]
    CU -- customers.v1 --> CA[marketing/campaign_audience]
    FR -- franchises.v1 --> CA
    TX -- transactions.v2 --> CA
    FR -- franchises.v1 --> SUM[marketing/franchise_campaign_summary]
    TX -- transactions.v2 --> SR[procurement/supply_risk]
```

| Consumer                               | Reads (view name in its SQL)              | Declared in                                                                                                                            |
| -------------------------------------- | ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `recommendations/product_affinity`     | `transactions`                            | [`product_affinity.v1.odcs.yaml`](../recommendations/product_affinity/contracts/product_affinity.v1.odcs.yaml)                         |
| `recommendations/next_cookie`          | `transactions`                            | [`next_cookie.v1.odcs.yaml`](../recommendations/next_cookie/contracts/next_cookie.v1.odcs.yaml)                                        |
| `marketing/campaign_audience`          | `customers`, `franchises`, `transactions` | [`campaign_audience.v1.odcs.yaml`](../marketing/campaign_audience/contracts/campaign_audience.v1.odcs.yaml)                            |
| `marketing/franchise_campaign_summary` | `franchises`                              | [`franchise_campaign_summary.v1.odcs.yaml`](../marketing/franchise_campaign_summary/contracts/franchise_campaign_summary.v1.odcs.yaml) |
| `procurement/supply_risk`              | `transactions`                            | [`supply_risk.v1.odcs.yaml`](../procurement/supply_risk/contracts/supply_risk.v1.odcs.yaml)                                            |

For each of these, meshkit finds the table through the Ordering contract's `servers` entry, exposes only
the columns the contract declares, and fails the consumer's run before its transform if the table does not
honour the contract. `customers` and `transactions` have `restricted` columns (their PII): a consumer of
another domain reads them as SHA-256 digests unless the contract grants it clear access, as `customers`
grants `marketing.campaign_audience`. A consumer that republishes a column of the same name must also
classify it `restricted` (see [contracts.md](../docs/contracts.md#classification-and-pii)).

## Run order in the mesh

The Taskfile lists the products in dependency order; meshkit does not derive one.

```sh
task sample   # ... ordering/franchises, ordering/customers, ordering/transactions generate_sample.py
task run      # ... ordering/franchises, ordering/customers, ordering/transactions run.py, then the consumers
task up       # setup, sample, run
```

- In `task sample`, the Ordering generators run after the two Catalog ones, in the order franchises,
  customers, transactions. That order is a real dependency: the transactions generator reads the ids in
  `till.customers` and `till.franchises`.
- In `task run`, Ordering's three products come after `catalog/products` and before every consumer
  (`recommendations/*`, `marketing/*`, `procurement/*`). The order after Catalog is a real dependency:
  `transactions` v2 reads Catalog's `product_names`. The three Ordering runs do not read each other, but
  the consumers read all of them.

## Tests

The domain's tests are in [`tests/`](tests/) (one file per product for the real mesh, one per generator).
`ordering/pyproject.toml` sets `--import-mode=importlib`. After `task up`:

```sh
uv run pytest ordering/tests -q
```

The `test_<product>.py` files read the published warehouse (run `task sample run` first; they share the
warehouse and are not parallel-safe). The `test_<product>_sample.py` files run a generator against a temporary
mesh root and need no warehouse. Details are in each product's README.

## Failure demos

Two of the five [demos](../docs/demos.md) act on this domain, both on `ordering/transactions`:
[`quarantine`](../docs/demos.md#quarantine) and [`duplicate-key`](../docs/demos.md#duplicate-key).
Each one rebuilds the mesh when it ends.

## More

- [Architecture](../docs/architecture.md): domains, products, flow between products, where data lives, the run pipeline.
- [Contracts](../docs/contracts.md): the contract conventions and the guarantee each field triggers.
