# Bakehouse Mesh Specification

**Scope:** Large · **Status:** Confirmed · **Date:** 2026-10-25
**Depends on:** `.specs/features/meshkit/spec.md` (MK-xx IDs below refer to it)

## Problem Statement

The data mesh series needs working code that a reader can run on a laptop and see the
30,000-foot view come alive: four domains serving data products to each other through ODCS
contracts (Open Host Service + Published Language), one of them protecting itself from an external
supplier feed with an Anti-Corruption Layer, all on one self-serve platform library (meshkit). The
code must also break on purpose, so each guarantee can be shown failing safely.

## The Story

Bakehouse is a cookie franchise. Franchises bake with ingredients bought from outside suppliers and
sell at their tills. Bakehouse wants to suggest each customer's next cookie and run campaigns built
on those suggestions. The data is synthetic, shaped after Databricks' `samples.bakehouse` tables
(`sales_suppliers`, `sales_franchises`, `sales_customers`, `sales_transactions`) and its six cookies:
Golden Gate Ginger, Outback Oatmeal, Austin Almond Biscotti, Tokyo Tidbits, Pearly Pies, Orchard
Oasis.

```
 supplier CSV ──ACL──▶ catalog/ingredients ──▶ catalog/products (v1 deprecated, v2) ──┐
                                                    │v1                               │v2
 ordering/franchises ─────────────────────────┐     ▼                                 ▼
 ordering/customers ──────────────────────────┼──▶ recommendations/product_affinity   │
 ordering/transactions ──┬────────────────────┘     │                                 │
                         └──▶ recommendations/next_cookie ──▶ marketing/campaign_audience
                                                                       │
                                                    marketing/franchise_campaign_summary
```

## Goals

- [ ] `task up` on a clean checkout generates all sample data and publishes all 9 data
      products (10 contracts) through meshkit, exiting 0.
- [ ] Every cross-product read goes through the upstream's contract (MK-19); only the external
      supplier feed is read through an ACL contract (MK-15).
- [ ] Five self-checking demos show each failure the series discusses, and leave the mesh as they
      found it.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Copying the real Bakehouse dataset | Redistribution terms unclear; synthetic data also lets us plant defects |
| CI workflows | Decided: no CI |
| A fifth domain (franchises/customers stay in Ordering) | Decided by user; the figure has four domains |
| Dashboards, notebooks, BI | The products are the deliverable |
| ML-based recommendations | A transparent co-purchase rule is enough and fits in SQL |
| Mapping code to individual posts | Decided: the code lands complete |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Folder layout | `bakemesh/<domain>/<product>/{contracts/, transform/, generate_sample.py, run.py}`; meshkit in `bakemesh/meshkit/` | User: domain folders hold product folders; machinery separate | y |
| Each domain is a uv workspace member | `bakemesh/<domain>/pyproject.toml` depends on `meshkit>=0.1,<0.2` | Domains consume meshkit as a library product | y |
| Operational (system-of-record) data | Ordering's tills write `till.*` and Catalog's recipe book writes `recipe_book.*` into the domain's own DuckDB file; these schemas are internal and uncontracted | Source-aligned products need a source; it stays inside the bounded context | y |
| External data location | `bakemesh/external/supplier/ingredients_feed.csv`, written by `catalog/ingredients/generate_sample.py` (simulating the supplier) | Sample generation lives in domain folders (user); the file sits outside every domain | y |
| Generated files in git | `warehouse/` and `external/` are listed in `bakemesh/.gitignore` | They are reproducible from the generators | y |
| Data volume | 30 supplier rows, 6 cookies, 48 franchises, 300 customers, 3,000 transactions; fixed seed | Same order of magnitude as Bakehouse; runs in seconds | y |
| Transform file location | `transform/<contract file stem>/<object>.sql`, e.g. `transform/products.v2/products.sql` | Two contracts of one product may share object names (v1 and v2) | y |
| Contract file naming | `<name>.v<major>.odcs.yaml`; ACL contracts `<name>.acl.odcs.yaml` | Major version is visible in the path consumers pin | y |
| Contract `id` | `<domain>.<name>` (e.g. `catalog.products`); v1 and v2 share the id, differ in `version` | One product, two majors | y |
| Run order | Explicit list in `bakemesh/Taskfile.yml` | meshkit does not orchestrate (meshkit spec, out of scope) | y |
| Demo harness location | `bakemesh/demos/<name>.py`; data mutations come from scenario flags on the domains' `generate_sample.py` | Demos are the series' teaching harness, not platform or domain code; generation stays in domains | y |
| Taskfile wiring | A standalone `Taskfile.yml` at the `bakemesh/` root; nothing wired into the site repo | `bakemesh/` moves to its own repository before implementation | y (user) |

**Open questions:** none — all rows confirmed 2026-10-25.

---

## User Stories

### P1: Ordering publishes what the tills sold ⭐ MVP

**User Story**: As the Ordering team, I want to publish franchises, customers and transactions from
our tills as products so that other domains stop asking us for extracts.

**Acceptance Criteria**:

1. **BH-01** WHEN `ordering/*/generate_sample.py` run (franchises, customers, transactions, in that
   order) THEN they SHALL write `till.franchises` (48 rows), `till.customers` (300 rows) and
   `till.transactions` (3,000 rows, each referencing an existing customer and franchise, products
   drawn from the six cookie names, full 16-digit `card_number`) into `warehouse/ordering.duckdb`;
   running them again SHALL produce identical rows.
2. **BH-02** WHEN `ordering/franchises/run.py` runs THEN it SHALL publish contract
   `ordering.franchises` v1 (`franchises` schema, object `franchises`: `franchise_id` PK, name, city,
   district, country, `size` ∈ {S, M, L, XL}, longitude ∈ [-180, 180], latitude ∈ [-90, 90]; no PII).
3. **BH-03** WHEN `ordering/customers/run.py` runs THEN it SHALL publish contract
   `ordering.customers` v1 (`customer_id` PK; `first_name`, `last_name`, `email` (pattern),
   `phone`, `postal_code` declared `pii: true`/`restricted`; city, country; `marketing_opt_in`
   boolean required), quarantining exactly the **2** planted customers with malformed emails.
4. **BH-04** WHEN `ordering/transactions/run.py` runs THEN it SHALL publish contract
   `ordering.transactions` v1 (`transaction_id` PK, `customer_id`, `franchise_id`, `transacted_at`,
   `product_name`, `quantity` ≥ 1, `unit_price` ≥ 0, `total_price` ≥ 0, `payment_method` ∈ {visa,
   mastercard, amex}, `card_last4` `^[0-9]{4}$` `pii: true`), never publishing the full card number,
   and quarantining exactly the **3** planted transactions with `quantity = 0`.
5. **BH-05** WHEN transactions are audited THEN the contract SHALL carry an ODCS `quality` SQL check
   that `total_price = quantity × unit_price` for every row, executed by `datacontract test` (MK-13).

---

### P1: Catalog guards itself from the supplier and serves the menu ⭐ MVP

**User Story**: As the Catalog team, I want the supplier feed translated into our model behind an
ACL, and our cookie menu published with availability, so that nobody downstream speaks the
supplier's language.

**Acceptance Criteria**:

1. **BH-06** WHEN `catalog/ingredients/generate_sample.py` runs THEN it SHALL write
   `external/supplier/ingredients_feed.csv` (30 data rows) in the supplier's vocabulary — columns
   `SUPPLIER_ID, SUPPLIER_NAME, INGREDIENT, CONTINENT, CITY, DISTRICT, SIZE, LONGITUDE, LATITUDE,
   APPROVED` (`Y`/`N`) — with exactly **3** planted bad rows: null `INGREDIENT`, `LATITUDE` of
   123.4, `CONTINENT` of `Atlantis`.
2. **BH-07** WHEN `catalog/ingredients/run.py` runs THEN it SHALL read the feed only through ACL
   contract `catalog.supplier-feed` (`supplier_feed.acl.odcs.yaml`, owned by Catalog alone),
   quarantine the 3 planted rows in ACL quarantine, and publish contract `catalog.ingredients` v1
   (object `ingredient_sources`: PK (`supplier_id`, `ingredient_name`), `supplier_name`,
   `origin_continent`, `origin_city`, `is_approved` boolean) — no supplier column name or `Y`/`N`
   code appears in the published table.
3. **BH-08** WHEN `catalog/products/generate_sample.py` runs THEN it SHALL write
   `recipe_book.cookies` (the six cookies, code, name, price in USD) and `recipe_book.recipe_lines`
   (cookie code, ingredient name) into `warehouse/catalog.duckdb`.
4. **BH-09** WHEN `catalog/products/run.py` runs THEN it SHALL read `catalog.ingredients` v1 through
   its contract (same domain, MK-27) and publish two contracts:
   - `catalog.products` **v2** (`products.v2.odcs.yaml`, schema `products_v2`, `status: active`):
     objects `products` (`product_id` PK `^ck-[0-9]{3}$`, `product_name`, `unit_price_cents` integer
     ≥ 1, `is_available` boolean) and `recipe_lines` (PK (`product_id`, `ingredient_name`)).
   - `catalog.products` **v1** (`products.v1.odcs.yaml`, schema `products`, `status: deprecated`,
     `superseded_by` → the v2 file): same objects with `unit_price` (number, USD) instead of
     `unit_price_cents`.
   `is_available` SHALL be true iff every ingredient in the cookie's recipe has at least one approved
   supplier in `catalog.ingredients`.

---

### P1: Recommendations correlates the other domains ⭐ MVP

**User Story**: As the Recommendations team, I want to learn which cookies are bought together and
suggest each customer one cookie they have not tried.

**Acceptance Criteria**:

1. **BH-10** WHEN `recommendations/product_affinity/run.py` runs THEN it SHALL read
   `catalog.products` v1 and `ordering.transactions` v1 through their contracts and publish
   `recommendations.product_affinity` v1 (PK (`product_id`, `paired_product_id`), `shared_customers`
   integer ≥ 1, `confidence` ∈ [0, 1]) where `shared_customers` = number of distinct customers who
   bought both, `confidence` = shared_customers / distinct buyers of `product_id`, and
   `product_id ≠ paired_product_id`. Transactions whose `product_name` is not in the catalog SHALL be
   ignored.
2. **BH-11** WHEN `recommendations/next_cookie/run.py` runs THEN it SHALL read
   `ordering.transactions` v1, `recommendations.product_affinity` v1 and `catalog.products` v1 and
   publish `recommendations.next_cookie` v1 (`customer_id` PK, `product_id`, `basis_product_id`,
   `score` ∈ [0, 1]) where: basis = the customer's most-bought product by quantity (tie → lowest
   `product_id`); suggestion = the **available** product with the highest `confidence` paired with
   the basis that the customer never bought (tie → lowest `product_id`); score = that confidence;
   a customer with no such product gets no row.
3. **BH-12** WHEN either Recommendations product reads `catalog.products` v1 THEN the deprecation
   warning of MK-25 SHALL be printed (Recommendations has not migrated yet).

---

### P1: Marketing builds the campaign ⭐ MVP

**User Story**: As the Marketing team, I want an audience of opted-in customers, each with an offer
and a home franchise, and a per-franchise summary, so that we can plan the campaign.

**Acceptance Criteria**:

1. **BH-13** WHEN `marketing/campaign_audience/run.py` runs THEN it SHALL read
   `ordering.customers`, `ordering.franchises`, `ordering.transactions`,
   `recommendations.next_cookie` (all v1) and `catalog.products` **v2** through their contracts and
   publish `marketing.campaign_audience` v1 (`customer_id` PK, `first_name` and `email` declared
   `pii: true`, `home_franchise_id`, `home_franchise_name`, `offer_product_id`, `offer_product_name`,
   `offer_price_cents`, `score`) containing only customers with `marketing_opt_in = true` and a
   `next_cookie` row; home franchise = the franchise with most of the customer's transactions (tie →
   lowest `franchise_id`).
2. **BH-14** WHEN `marketing/franchise_campaign_summary/run.py` runs THEN it SHALL read
   `marketing.campaign_audience` v1 and `ordering.franchises` v1 and publish
   `marketing.franchise_campaign_summary` v1 with one row per franchise (`franchise_id` PK,
   `franchise_name`, `audience_size` integer ≥ 0, `top_offer_product_name` = most frequent offer, tie
   → alphabetical, null when `audience_size = 0`) and no PII column.

---

### P1: One command to run the mesh ⭐ MVP

**Acceptance Criteria**:

1. **BH-15** WHEN `task up` runs on a clean checkout THEN it SHALL install the workspace, run every
   generator, then run every product in this order — catalog/ingredients, catalog/products,
   ordering/franchises, ordering/customers, ordering/transactions,
   recommendations/product_affinity, recommendations/next_cookie, marketing/campaign_audience,
   marketing/franchise_campaign_summary — and exit 0.
2. **BH-16** The Taskfile SHALL also provide `setup`, `sample`, `run`, `lint`
   (`datacontract lint` on every contract), `breaking` (MK-32), `test`, `demos`, one
   `demo:<name>` per demo, and `clean` (delete `warehouse/` and `external/`).
3. **BH-17** No file under a domain folder, except its `tests/`, SHALL import anything but meshkit,
   the standard library and duckdb; no domain file SHALL implement a contract check.

---

### P1: Five failures, shown on purpose ⭐ MVP

Each demo runs from a freshly built mesh, makes one change, runs the affected product(s), **exits 0
only if the expected failure happened** (non-zero otherwise), and on exit (pass or fail) restores
every file it touched and rebuilds the mesh to the `up` state.

1. **BH-18 `supplier-rename`** — the supplier renames `INGREDIENT` to `INGREDIENT_NAME`. Expected:
   `catalog/ingredients` fails before its transform naming the missing `INGREDIENT`; the published
   `ingredient_sources` table's row count is unchanged.
2. **BH-19 `quarantine`** — expected on the baseline: ACL quarantine 3 rows, customers 2,
   transactions 3, each labelled with its rule; then the till writes enough `quantity = 0` rows to
   exceed the transactions contract's `quarantine_threshold_pct` (5): the run fails, the published
   transactions table is unchanged, and the new bad rows are in quarantine.
3. **BH-20 `duplicate-key`** — the till duplicates one `transaction_id`. Expected: the run fails
   naming `transaction_id` and the duplicated value; published transactions unchanged.
4. **BH-21 `upstream-break`** — two halves: (a) Catalog renames `product_name` in its published v1
   table without the gate: `recommendations/product_affinity` fails before its transform naming
   `catalog.products` 1.0.0, object `products`, column `product_name`; (b) Catalog renames the
   property in `products.v1.odcs.yaml` in place without a major bump: `breaking` fails listing
   the removed property.
5. **BH-22 `contract-v2`** — the shipped v1/v2 coexistence. Expected: `datacontract breaking` between
   v1 and v2 reports breaking changes and the breaking check passes because the major was bumped;
   both `products.products` and `products_v2.products` hold the same `product_id`s; Recommendations
   prints the deprecation warning; Marketing reads v2 without one.

---

### P2: Domain tests

1. **BH-23** WHEN `task test` runs THEN it SHALL run meshkit's tests and, per product, a test
   asserting its spec-defined business outcome on the sample data (BH-02..BH-14), e.g. no
   `next_cookie` suggests a product the customer already bought.

---

### P2: Reader-facing docs and license

1. **BH-24** `bakemesh/README.md` SHALL hold only the setup/run/demo commands; reference material
   (architecture and flows, contract conventions, demos explained) SHALL live in `bakemesh/docs/*.md`.
2. **BH-25** `bakemesh/LICENSE` SHALL be AGPL-3.0, and `meshkit`'s `pyproject.toml` SHALL declare
   `license = "AGPL-3.0-only"`.

---

## Edge Cases

- WHEN `run` runs before `sample` THEN the first product SHALL fail naming the missing CSV
  or `till`/`recipe_book` table (MK-18/MK-14), not crash with a stack trace only.
- WHEN a demo is interrupted (Ctrl-C) THEN its restore step SHALL still run.
- WHEN a customer bought every available cookie THEN they SHALL be absent from `next_cookie` and
  therefore from `campaign_audience`.
- WHEN a franchise has no audience THEN it SHALL still appear in the summary with `audience_size = 0`.

---

## Implicit-Requirement Dimensions

| Dimension | Resolution |
| --- | --- |
| Input validation & bounds | Contracts per product (BH-02..14); ACL (BH-07) |
| Failure / partial failure | Demos BH-18..22 assert "published unchanged" |
| Idempotency / retry | BH-01 deterministic generators; full-refresh publish (meshkit) |
| Auth boundaries & rate limits | N/A because the mesh is local files; PII is declared (BH-03, BH-04, BH-13) |
| Concurrency / ordering | BH-15 fixed sequential order |
| Data lifecycle / expiry | `clean` (BH-16); nothing else retained |
| Observability | meshkit run log and summary lines (MK-29, MK-30) |
| External-dependency failure | Missing feed edge case; supplier rename BH-18 |
| State transitions | v1 `deprecated` → v2 `active` (BH-09, BH-12, BH-22) |

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| BH-01..BH-05 | P1: Ordering | Design | Pending |
| BH-06..BH-09 | P1: Catalog | Design | Pending |
| BH-10..BH-12 | P1: Recommendations | Design | Pending |
| BH-13, BH-14 | P1: Marketing | Design | Pending |
| BH-15..BH-17 | P1: Run the mesh | Design | Pending |
| BH-18..BH-22 | P1: Demos | Design | Pending |
| BH-23 | P2: Domain tests | Design | Pending |
| BH-24, BH-25 | P2: Docs & license | Design | Pending |

**Coverage:** 25 total, 0 mapped to tasks, 25 unmapped ⚠️ (tasks not yet written)

---

## Success Criteria

- [ ] `task up` then `task demos` both exit 0 on a clean checkout.
- [ ] `git status` is clean after `task demos`.
- [ ] Every domain folder is SQL, YAML and a few lines of Python per product.
