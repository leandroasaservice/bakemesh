# Architecture

bakemesh is a data mesh for a fictional cookie franchise. Five domains own their data, publish it as
data products, and read each other only through the products' contracts. A self-serve platform
library, `meshkit`, enforces those contracts on every run, together with governance policies written
as code, and a second package, `meshportal`, helps people find the products. The commands are in the
[README](../README.md); the contract fields meshkit reads are in
[contracts.md](contracts.md).

## Data mesh vocabulary

The docs use the data mesh terms below. Each one maps to a folder, a contract field or a schema.

| Term                                  | In bakemesh                                                                                                                                                                                                                                                                                                                                                                                                                       |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Domain                                | A folder at the mesh root (`catalog/`, `ordering/`, ...), with one DuckDB file, `warehouse/<domain>.duckdb`. Every contract's `domain` must name its folder (MK-21)                                                                                                                                                                                                                                                               |
| Data product                          | A folder inside a domain, `<domain>/<product>/`: contracts, transforms and a `run.py`. "Product" for short                                                                                                                                                                                                                                                                                                                        |
| Data contract                         | An ODCS file in the product's `contracts/`: an output contract describes output ports, an ACL contract an external feed ([contracts.md](contracts.md))                                                                                                                                                                                                                                                                            |
| Output port                           | One published table: one schema object of an output contract, named `<schema>.<object>` in messages and in `ops.runs`. A product has one per object per contract, so `products` has four (two objects, two majors)                                                                                                                                                                                                                |
| Input port                            | One entry of a contract's `customProperties` `inputs`: a view the product's SQL reads, bound to another product's output port through that product's contract, or to an external CSV through an ACL contract. The product's SQL can read nothing from another product except through its input ports (MK-34)                                                                                                                      |
| Anti-corruption layer (ACL)           | An input port over a feed from outside the mesh, checked against an ACL contract the consuming product owns alone. Catalog's `ingredients` has the only one                                                                                                                                                                                                                                                                       |
| Open Host Service, Published Language | The published schemas are the open host service, and the output contracts are the published language: other domains read a product only through its contract. The transform sandbox enforces this (MK-34)                                                                                                                                                                                                                         |
| Operational source                    | A domain's own internal schema (`till` in Ordering, `recipe_book` in Catalog), copied into the transform sandbox for its products' SQL. It is not an input port, and no contract checks it. A product can read only its own domain's operational schemas (every schema in the domain's file except `ops`, the `<schema>__staging` schemas and the schemas the domain's products publish); other domains' are out of reach (MK-34) |
| Source-aligned product                | Built from its domain's operational source or an external feed: Catalog's and Ordering's five products. `transactions` v2 also reads one port of another domain, Catalog's `product_names`, to give each sale Catalog's `product_id` (AD-016)                                                                                                                                                                                     |
| Aggregate product                     | Built only from other products' output ports, combining two or more of them: the products of Recommendations, Marketing and Procurement                                                                                                                                                                                                                                                                                           |
| Consumer-aligned product              | The third kind of data product in the data mesh literature, alongside source-aligned and aggregate: shaped for one consumer's specific use case. bakemesh classes every product built only from other products as aggregate, so it names none consumer-aligned, though in the book's terms `next_cookie` (a suggestion per customer) and `campaign_audience` (one campaign's audience) would fit it too                           |
| Self-serve data platform              | Two planes. **meshkit** is the data product experience plane: a library each domain installs as a versioned dependency and runs itself from `run.py`, with no platform team in a run. **meshportal** is the mesh experience plane: the tool people use to find products across the mesh. It indexes the contracts and the run logs, and no product run needs it                                                                   |
| Computational governance              | The governance policies (MK-02, MK-05, MK-21–23, MK-28, MK-35 to MK-38): code in meshkit that checks every contract of a product before any of its data is read. Domains do not vote on these rules; they are fixed in meshkit's `policies.py`, so the federated half of federated computational governance is not modelled. The policies are cataloged in [governance.md](governance.md)                                         |
| Observability                         | `ops.runs` (one row per output port per run) and the quarantine tables, in each domain's `ops` schema ([below](#where-data-lives))                                                                                                                                                                                                                                                                                                |

### Data product qualities

Zhamak Dehghani's *Data Mesh* (O'Reilly, 2022) lists eight baseline usability attributes a data product
should have. The table shows how bakemesh meets each one, and where it does not.

| Quality                      | In bakemesh                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Discoverable                 | `meshportal` builds a discovery index from every output contract and each domain's `ops.runs`: a SQLite file, `discovery/index.sqlite`, with full-text search, and a one-page portal, `discovery/index.html`, that searches and ranks the same way. The index is pulled and rebuilt from the contracts, not filled by the products. A contract states its purpose (MK-37) and every column (MK-38), so there is something to search. `task discover` builds the index and the portal (`task run` ends with it), `task find -- WORDS` lists the best-matching products, `task show -- ID` prints a product's card with its owner, columns, lineage and last run, and `task portal` builds and opens the page. Missing: the index is a snapshot, stale until rebuilt, and it knows only declared consumers, not who actually queries a product                                                                                                                                                               |
| Addressable                  | Each output port has a stable address: `warehouse/<domain>.duckdb`, then the schema and table (`<schema>.<object>`). A major version gets its own schema (`products` and `products_v2`). A contract id is `<domain>.<name>`, and `task show -- ID` finds a product's card by it. Missing: the address is a path on the local disk, and only the tables have one; the book gives a product's documentation and its promises an address under the same convention                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Understandable               | Each port is described by an ODCS contract: a purpose (MK-37), typed and described properties (MK-38), a classification and an owner ([contracts.md](contracts.md)). Missing: no sample rows and no example queries, which the book also counts; a reader learns the data from the descriptions alone                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| Trustworthy and truthful     | Every run checks the output against its contract, quarantines bad rows, trips the circuit breaker, runs `datacontract test` on the staged rows and publishes atomically. `ops.runs` records what each run observed, and the portal shows where each product's data comes from (the lineage on its card and the lineage graph). Missing: what a product promises is thin. Every output contract states a `slaProperties` `frequency`, and a late upstream is only a warning (MK-33); two contracts (`transactions` and `supply_risk`) add `quality` rules. No contract promises completeness, accuracy or availability                                                                                                                                                                                                                                                                                                                                                                                      |
| Natively accessible          | DuckDB tables, read with SQL. Missing: tables are the only access mode; there are no files, events or APIs for readers who work in another mode                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| Interoperable and composable | Every contract is ODCS v3.1.0 (MK-01), and every port declares a primary key that the gate checks on each publish (MK-05). Products compose: an aggregate product reads other products only through their output ports (MK-34). Sales carry Catalog's `product_id`: Catalog publishes `product_names`, every name a cookie has been sold under, and `transactions.v2` looks each sale's name up there once, so every reader joins sales to the menu on the key, a renamed cookie keeps its sales, and a name Catalog has not listed is quarantined instead of dropped by each reader (AD-016). Column names follow the same snake_case style across domains, by convention, not by a policy. Missing: the identifiers shared across domains (`product_id` in ten objects, `customer_id` in five, `franchise_id` in four) are the same by name only, and no contract declares that one refers to another's key or no policy checks it; time is not handled the same way across products ([below](#history)) |
| Valuable on its own          | A design matter, not something meshkit checks. Each product's README says what question it answers and who reads it. A product read only by people, such as `supply_risk`, can be valuable on its own; the test is whether a product is useful to someone beyond the one product built on it, which `product_affinity`, read only by `next_cookie`, has yet to show                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| Secure                       | Every output property needs a `classification`, and a column tagged `pii` must be `restricted` (MK-23). A product of another domain reads `restricted` columns as SHA-256 digests unless the producer grants it in `roles` (MK-24), and a product that republishes an upstream `restricted` column must keep it `restricted` (MK-28). Inputs from other domains are attached read-only, and transforms run in the transform sandbox (MK-34). Missing: the masking is applied by meshkit, not by the storage, so anyone who opens a domain's DuckDB file reads every column in clear; and no contract sets a retention period                                                                                                                                                                                                                                                                                                                                                                               |

#### History

The book asks a data product to serve its data read-only and immutable, with the time each fact happened and
the time the product learned it, so a reader can see an earlier state and rerun a query on it. Readers of
bakemesh get the tables read-only, but nothing more: each run replaces the published tables fully, so
earlier states cannot be read, and only one column in the mesh, `transacted_at` in `transactions`, records
when something happened. This is the
largest gap between bakemesh and the book's data product.

## Domains and products

A domain is a folder; a product is a folder inside it: `<domain>/<product>/`. Each product holds
`contracts/` (ODCS data contracts), `transform/<contract file stem>/<object>.sql` (one `SELECT` per
published table) and a `run.py` of a few lines that hands the folder to `meshkit.run_product`. The five
source-aligned products (Catalog's and Ordering's) also hold a `generate_sample.py` that writes their
synthetic source data; the aggregate products have none. No domain file implements a contract check; that is
meshkit's job.

| Domain          | Product                      | Publishes (schema.object)                                                                                                                          | Reads                                                                        |
| --------------- | ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Catalog         | `ingredients`                | `ingredients.ingredient_sources`                                                                                                                   | the supplier's CSV, through an anti-corruption layer (ACL) contract          |
| Catalog         | `products`                   | v1 (deprecated): `products.products`, `products.recipe_lines`; v2: `products_v2.products`, `products_v2.recipe_lines`, `products_v2.product_names` | `ingredients`, plus its own `recipe_book` schema                             |
| Ordering        | `franchises`                 | `franchises.franchises`                                                                                                                            | its own `till` schema                                                        |
| Ordering        | `customers`                  | `customers.customers`                                                                                                                              | its own `till` schema                                                        |
| Ordering        | `transactions`               | v1 (deprecated): `transactions.transactions`; v2: `transactions_v2.transactions`                                                                   | its own `till` schema, plus `products` v2 (`product_names`)                  |
| Recommendations | `product_affinity`           | `product_affinity.product_affinity`                                                                                                                | `products` v1, `transactions` v2                                             |
| Recommendations | `next_cookie`                | `next_cookie.next_cookie`                                                                                                                          | `transactions` v2, `products` v1, `product_affinity`                         |
| Marketing       | `campaign_audience`          | `campaign_audience.campaign_audience`                                                                                                              | `customers`, `franchises`, `transactions` v2, `next_cookie`, `products` v2   |
| Marketing       | `franchise_campaign_summary` | `franchise_campaign_summary.franchise_campaign_summary`                                                                                            | `campaign_audience`, `franchises`                                            |
| Procurement     | `supply_risk`                | `supply_risk.product_risk`, `supply_risk.ingredient_exposure`                                                                                      | `ingredients`, `products` v2 (`products`, `recipe_lines`), `transactions` v2 |

That is ten products, twelve output contracts (`products` and `transactions` publish two each, one per
major version) and one ACL contract (`supplier_feed.acl.odcs.yaml`), thirteen contract files in all.

- **Catalog** guards itself from the supplier and serves the menu. `ingredients` translates the
  supplier's vocabulary (`SUPPLIER_ID`, `INGREDIENT`, `APPROVED` as `Y`/`N`, ...) into Catalog's own
  (`supplier_id`, `ingredient_name`, `is_approved` as a boolean); no supplier column name survives into
  the published table. `products` publishes the six cookies with `is_available`, true when every
  ingredient of the recipe has at least one approved supplier.
- **Ordering** publishes what the tills recorded: franchises, customers (with PII tagged) and
  transactions (only the last four card digits, `card_last4`, are published). The tills record a
  cookie by name; `transactions` v2 adds Catalog's `product_id`, looked up in `product_names`.
- **Recommendations** correlates the other domains. `product_affinity` counts, per ordered pair of
  cookies, the customers who bought both; `next_cookie` suggests each customer one available cookie
  they have not bought, paired with the cookie they buy most.
- **Marketing** builds the campaign. `campaign_audience` holds the opted-in customers that have a
  suggestion, with an offer and a home franchise; `franchise_campaign_summary` counts the audience per
  franchise.
- **Procurement** watches the supply behind the menu. `supply_risk` scores each cookie by its
  ingredients' approved suppliers (`blocked`, `single_source` or `diversified`), sums what the tills
  sold of it as the revenue at risk, and lists each recipe line's supplier counts. Nothing reads it yet.

## Flow between products

```mermaid
graph LR
    CSV[(external/supplier/<br/>ingredients_feed.csv)] -- ACL contract --> ING[catalog/ingredients]
    RB[(catalog.duckdb<br/>recipe_book.*)] --> PRD[catalog/products<br/>v1 deprecated · v2]
    ING -- ingredients.v1 --> PRD
    TILL[(ordering.duckdb<br/>till.*)] --> FR[ordering/franchises]
    TILL --> CU[ordering/customers]
    TILL --> TX[ordering/transactions<br/>v1 deprecated · v2]
    PRD -- product_names --> TX
    PRD -- products.v1 --> AFF[recommendations/product_affinity]
    TX -- transactions.v2 --> AFF
    TX -- transactions.v2 --> NC[recommendations/next_cookie]
    AFF -- product_affinity.v1 --> NC
    PRD -- products.v1 --> NC
    CU -- customers.v1 --> CA[marketing/campaign_audience]
    FR -- franchises.v1 --> CA
    TX -- transactions.v2 --> CA
    NC -- next_cookie.v1 --> CA
    PRD -- products.v2 --> CA
    CA -- campaign_audience.v1 --> SUM[marketing/franchise_campaign_summary]
    FR -- franchises.v1 --> SUM
    ING -- ingredients.v1 --> SR[procurement/supply_risk]
    PRD -- products.v2 --> SR
    TX -- transactions.v2 --> SR
```

An arrow labelled with a contract is a declared `inputs` entry of the reading product (see
[contracts.md](contracts.md#customproperties)): meshkit finds the table through that contract's
`servers` entry, exposes only the columns the contract declares, and fails the run before any
transform if the table does not honour it. The CSV arrow is the same declaration, pointing at an ACL
contract. An unlabelled arrow is a domain reading its own operational schema; no other domain may read
`till` or `recipe_book`, and the [transform sandbox](#the-run-pipeline) enforces it: a transform reads
only its declared inputs and its own domain's operational schemas, and anything else fails the run
(MK-34). Every edge, as declared in the contracts' `inputs`:

| Edge                                                | Declared in                     | View name in the SQL       | Notes                                                                                                                                                                       |
| --------------------------------------------------- | ------------------------------- | -------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| supplier CSV to `ingredients`                       | `ingredients.v1`                | `supplier_feed`            | ACL contract `catalog.supplier-feed`; rows that break its rules go to quarantine, never into the view                                                                       |
| `ingredients` to `products`                         | `products.v2`                   | `ingredients`              | Same domain: read in place (no second attach). Declared once, in v2; meshkit unions the inputs of all of a product's contracts, so v1 uses it too                           |
| `recipe_book` to `products`                         | none                            | `recipe_book.*`            | Own operational schema, uncontracted; copied into the sandbox                                                                                                               |
| `till` to `franchises`, `customers`, `transactions` | none                            | `till.*`                   | Own operational schema, uncontracted; copied into the sandbox; each transform renames till columns into the published model                                                 |
| `products` v2 to `transactions` v2                  | `transactions.v2`               | `product_names`            | Cross-domain: each sale's name is looked up once; a name Catalog has not listed leaves `product_id` empty and the sale is quarantined in v2, still published in v1 (AD-016) |
| `products` v1 to `product_affinity`                 | `product_affinity.v1`           | `products`                 | Deprecated upstream: meshkit prints a warning and continues                                                                                                                 |
| `transactions` v2 to `product_affinity`             | `product_affinity.v1`           | `transactions`             | Sales are joined to the menu on `product_id`; a cookie not on the menu is ignored                                                                                           |
| `transactions` v2 to `next_cookie`                  | `next_cookie.v1`                | `transactions`             | Basis cookie: most bought by quantity, matched to the menu on `product_id`                                                                                                  |
| `product_affinity` to `next_cookie`                 | `next_cookie.v1`                | `product_affinity`         | Same domain: read in place                                                                                                                                                  |
| `products` v1 to `next_cookie`                      | `next_cookie.v1`                | `products`                 | Deprecated upstream: warning                                                                                                                                                |
| `customers` to `campaign_audience`                  | `campaign_audience.v1`          | `customers`                | `customers` grants `campaign_audience` its `restricted` columns in clear; `first_name` and `email` are republished `restricted` and tagged `pii`                            |
| `franchises` to `campaign_audience`                 | `campaign_audience.v1`          | `franchises`               | Home franchise name                                                                                                                                                         |
| `transactions` v2 to `campaign_audience`            | `campaign_audience.v1`          | `transactions`             | Home franchise: the one with most of the customer's transactions                                                                                                            |
| `next_cookie` to `campaign_audience`                | `campaign_audience.v1`          | `next_cookie`              | The offer                                                                                                                                                                   |
| `products` v2 to `campaign_audience`                | `campaign_audience.v1`          | `products`                 | Marketing has migrated to v2: no warning, price in cents                                                                                                                    |
| `campaign_audience` to `franchise_campaign_summary` | `franchise_campaign_summary.v1` | `campaign_audience`        | Same domain: read in place                                                                                                                                                  |
| `franchises` to `franchise_campaign_summary`        | `franchise_campaign_summary.v1` | `franchises`               | One summary row per franchise, including those without an audience                                                                                                          |
| `ingredients` to `supply_risk`                      | `supply_risk.v1`                | `ingredients`              | Approved suppliers per ingredient; an ingredient no supplier offers counts as blocked                                                                                       |
| `products` v2 to `supply_risk`                      | `supply_risk.v1`                | `products`, `recipe_lines` | Two inputs on one contract, one per object; no warning                                                                                                                      |
| `transactions` v2 to `supply_risk`                  | `supply_risk.v1`                | `transactions`             | Sales joined to the menu on `product_id`, so a sale under a cookie's old name counts for it                                                                                 |

`products` v1 and v2 describe the same six cookies and are both published, so Recommendations can
migrate on its own schedule while Marketing already reads v2 (see [the contract-v2
demo](demos.md#contract-v2)).

The Taskfile lists the products in dependency order; meshkit does not derive an order from the
contracts. `task run` publishes: `catalog/ingredients`, `catalog/products`, `ordering/franchises`,
`ordering/customers`, `ordering/transactions`, `recommendations/product_affinity`,
`recommendations/next_cookie`, `marketing/campaign_audience`, `marketing/franchise_campaign_summary`,
`procurement/supply_risk`.

## Where data lives

```text
external/supplier/ingredients_feed.csv     the supplier's feed (generated; outside every domain)
discovery/index.sqlite                     the discovery index (generated; owned by no domain)
discovery/index.html                       the portal page (generated; owned by no domain)
warehouse/catalog.duckdb                   one DuckDB file per domain
warehouse/ordering.duckdb
warehouse/recommendations.duckdb
warehouse/marketing.duckdb
warehouse/procurement.duckdb
```

`warehouse/` and `external/` are generated and git-ignored; `task clean` deletes both and `task up`
recreates them from the generators, which produce identical rows every time: the Ordering generators
draw from a fixed-seed `random.Random`, and the Catalog generators write literal lists.

`discovery/` is the platform's folder, beside `external/`. No domain owns it. `meshportal` generates it
from the contracts and the domain files, `task discover` rebuilds it whole, and it is git-ignored.
`task clean` deletes it with the other two. It is never the source of anything: delete it and nothing
else changes.

Inside a domain's file, the contract's `servers` entry is the only place a location is written:

| Schema                                                                                                                        | Written by                        | Contents                                                                           |
| ----------------------------------------------------------------------------------------------------------------------------- | --------------------------------- | ---------------------------------------------------------------------------------- |
| one per output contract, named by the contract's server `schema` (`ingredients`, `products`, `products_v2`, `customers`, ...) | meshkit, on publish               | The published tables, one per schema object: the only schema other domains read    |
| `<schema>__staging`                                                                                                           | meshkit                           | Clean rows awaiting the audit; dropped after the swap or on failure                |
| `ops`                                                                                                                         | meshkit                           | `runs`, and the quarantine tables (below)                                          |
| `till` (Ordering), `recipe_book` (Catalog)                                                                                    | the domain's `generate_sample.py` | The operational source data of a source-aligned product; internal and uncontracted |

The `ops` schema holds:

- `ops.runs`: one row per output port per run, with `run_id`, `product`, `port`, `contract_id`,
  `contract_version`, `started_at`, `finished_at`, `input_rows`, `published_rows`, `quarantined_rows`,
  `status` (`published` or `failed`) and `error`.
- `ops.<schema>__<object>__quarantine`: the rows an output port kept out of its published table, e.g.
  `ops.transactions__transactions__quarantine` or `ops.products_v2__products__quarantine`.
- `ops.acl__<input name>__quarantine`: the rows of an external feed kept out of the ACL view, e.g.
  `ops.acl__supplier_feed__quarantine`.

A quarantine table has the columns `run_id`, `audit_ts`, `rule`, `reason` and `payload` (the row as
JSON, with the values in clear, `restricted` ones included: the `ops` schema is the producer's own). It
is append-only: every run
adds its own rows under its own `run_id`, so the latest run's quarantine is
`WHERE run_id = <latest run_id from ops.runs>`. Quarantine and the run log stay until `task clean`.

## The run pipeline

`run.py` calls `meshkit.run_product(<product folder>)`. The mesh root is two folders above it and the
domain is its parent folder's name. The steps, in the order `meshkit/src/meshkit/product.py` runs them:

01. **Lint.** `datacontract lint` on every `contracts/*.odcs.yaml`; the run stops before reading data if
    any fails.
02. **Policies.** The checks that need no data: every input name is declared once, each contract has an
    owner and the right `domain`, output servers are the domain's own DuckDB file, output properties
    are classified, every output object has a primary key and a transform file, and a `pii` tag implies
    `restricted`. All violations are reported in one message.
03. **Open** `warehouse/<domain>.duckdb` for writing.
04. **Bind inputs.** Every input across the product's contracts becomes a temporary view named after
    the input: upstream contracts first (location from the upstream's contract, only its declared
    columns, existence and type families checked, deprecation warning or retired failure, and its
    `restricted` columns hashed when the upstream is another domain that does not grant the product
    clear access), then ACL feeds (header check, type casts, row quarantine, circuit breaker).
05. **Restricted propagation.** A published property named like an upstream `restricted` property
    must itself be `restricted`.
06. **Sandbox.** Copy into a private temporary DuckDB file each declared input's view and the domain's
    operational schemas (every schema except `ops`, staging and those the domain's products publish).
    Transforms run on this file, on a connection with external access disabled, so they can read only
    those tables: not another domain's database, not an undeclared column, not a file (MK-34). A
    transform that reads anything else breaks the `transform` guarantee. The file is deleted when step 7
    ends, however it ends.
07. **Build and stage**, for each output contract and each of its objects: run the transform in the
    sandbox and copy its rows back; check the result has exactly the declared columns and the declared
    type families; flag the rows that break a row rule and append them to the quarantine table; trip the
    circuit breaker if too large a share was quarantined; check that published plus quarantined equals
    the input rows; check `unique` and primary-key duplicates; write the clean rows to
    `<schema>__staging`. Nothing here touches the published schema.
08. **Close** the connection, because `datacontract test` opens the database file itself.
09. **Audit and publish**, one contract at a time in file-name order (so `products.v1` before
    `products.v2`): `datacontract test` against the staging schema (this is what runs the contract's own
    `quality` checks), reopen the file, replace the contract's published tables from staging in one
    transaction, close.
10. **Record** the run in `ops.runs` and print one line per port:
    `<product>.<schema>.<object> v<version>: published N, quarantined M`. ACL quarantine is not counted
    here; it sits in its own `ops.acl__...` table.

Any broken guarantee ends the run with exit code 1 and a single stderr line of the form
`meshkit: <product>.<port> [<contract file>] broke <guarantee>: <detail>`. Staging is discarded, a
`failed` row per unpublished port goes to `ops.runs`, and the tables published earlier are untouched.
A contract already published earlier in the same run (the file-name order of step 9) stays published.
