# Bakehouse Mesh Design

**Spec**: `.specs/features/bakehouse-mesh/spec.md`
**Depends on**: `.specs/features/meshkit/design.md` (component and table names used below)
**Status**: Draft — awaiting approval
**Constraints honoured**: AD-001..AD-008 (`.specs/STATE.md`)

---

## Approaches Considered

| Question | Options | Choice |
| --- | --- | --- |
| Where a source-aligned product's own data comes from | **A** an operational schema inside the domain's DuckDB file (`till`, `recipe_book`) · B internal CSV files | **A**: AD-003 keeps CSV for external data only; the operational schema is visibly inside the bounded context |
| Run order | **A** explicit list in `Taskfile.yml` · B meshkit derives a DAG from `inputs` | **A**: orchestration is out of meshkit's scope; nine products are easy to list |
| Demo harness | **A** one Python script per demo plus a small shared helper · B shell one-liners in the Taskfile | **A**: demos must assert exit codes, messages and row counts and restore in `finally`, which shell can't do readably |

---

## Architecture Overview

```mermaid
graph LR
    CSV[(external/supplier/<br/>ingredients_feed.csv)] -- ACL contract --> ING[catalog/ingredients]
    RB[(catalog.duckdb<br/>recipe_book.*)] --> PRD[catalog/products<br/>v1 deprecated · v2]
    ING -- ingredients.v1 --> PRD
    TILL[(ordering.duckdb<br/>till.*)] --> FR[ordering/franchises]
    TILL --> CU[ordering/customers]
    TILL --> TX[ordering/transactions]
    PRD -- products.v1 --> AFF[recommendations/product_affinity]
    TX -- transactions.v1 --> AFF
    TX -- transactions.v1 --> NC[recommendations/next_cookie]
    AFF -- product_affinity.v1 --> NC
    PRD -- products.v1 --> NC
    CU -- customers.v1 --> CA[marketing/campaign_audience]
    FR -- franchises.v1 --> CA
    TX -- transactions.v1 --> CA
    NC -- next_cookie.v1 --> CA
    PRD -- products.v2 --> CA
    CA -- campaign_audience.v1 --> SUM[marketing/franchise_campaign_summary]
    FR -- franchises.v1 --> SUM
```

Every arrow labelled with a contract is a meshkit input view (MK-19); the CSV arrow is an ACL
input (MK-15); unlabelled arrows are a domain reading its own operational schema.

---

## Repository Layout (`bakemesh/`, the future repo root)

```
bakemesh/
├── pyproject.toml              # virtual workspace root; dev group: pytest
├── uv.lock
├── Taskfile.yml
├── LICENSE                     # AGPL-3.0 (BH-25)
├── README.md                   # commands only (BH-24)
├── .gitignore                  # warehouse/ external/ .venv/ __pycache__/ .pytest_cache/
├── docs/{architecture,contracts,demos}.md
├── meshkit/                    # see meshkit design
├── demos/{_harness,supplier_rename,quarantine,duplicate_key,upstream_break,contract_v2}.py
├── catalog/
│   ├── pyproject.toml          # virtual member: dependencies = ["meshkit>=0.1,<0.2"]
│   ├── tests/test_ingredients.py, test_products.py
│   ├── ingredients/
│   │   ├── contracts/supplier_feed.acl.odcs.yaml, ingredients.v1.odcs.yaml
│   │   ├── transform/ingredients.v1/ingredient_sources.sql
│   │   ├── generate_sample.py  # writes the supplier's CSV
│   │   └── run.py
│   └── products/
│       ├── contracts/products.v1.odcs.yaml, products.v2.odcs.yaml
│       ├── transform/products.v1/{products,recipe_lines}.sql
│       ├── transform/products.v2/{products,recipe_lines}.sql
│       ├── generate_sample.py  # writes recipe_book.*
│       └── run.py
├── ordering/{franchises,customers,transactions}/…   # same shape; tests/ per domain
├── recommendations/{product_affinity,next_cookie}/…
└── marketing/{campaign_audience,franchise_campaign_summary}/…
```

`run.py` is identical in every product:

```python
from pathlib import Path

import meshkit

if __name__ == "__main__":
    raise SystemExit(meshkit.run_product(Path(__file__).parent))
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --- | --- | --- |
| meshkit | `bakemesh/meshkit` | The only enforcement code; every product calls `run_product` |
| Bikeshare contract style | dataproduct-sdk `examples/duckdb-bikeshare/contracts/bikeshare.odcs.yaml` | Reference for contract layout, comments, `examples:`, enum-as-`pattern` |
| Bakehouse vocabulary | Databricks `samples.bakehouse` (public docs) | Column names, cookie names, payment methods, franchise sizes, rebuilt synthetically (AD-005) |

---

## Contracts (Data Models)

Shared by every output contract: `apiVersion: v3.1.0`, `kind: DataContract`, `status: active`
(except products v1), `version: 1.0.0` (products v2: `2.0.0`), `domain: <folder>`,
`team: [{username: <domain>-team, role: owner}]`, `slaProperties: [{property: frequency, value: 1, unit: day}]`,
and one server `{server: local, type: duckdb, database: warehouse/<domain>.duckdb, schema: <schema>}`.
Legend: **PK** primaryKey (+ `required`, and `unique` when single-column) · **R** required ·
cls = classification (`pub`/`int`/`res`) · **PII** = `pii: true`.

### catalog — ACL `supplier_feed.acl.odcs.yaml` (id `catalog.supplier-feed`)

Server `{type: local, format: csv, path: external/supplier/ingredients_feed.csv}`; object `ingredients_feed`; `quarantine_threshold_pct: 20`. The supplier's vocabulary, owned by Catalog alone.

| Column | Type | Rules |
| --- | --- | --- |
| SUPPLIER_ID | integer | R |
| SUPPLIER_NAME | string | R |
| INGREDIENT | string | R |
| CONTINENT | string | R, pattern `^(Africa\|Asia\|Europe\|North America\|South America\|Oceania)$` |
| CITY, DISTRICT | string | — |
| SIZE | string | pattern `^(S\|M\|L\|XL)$` |
| LONGITUDE | number | min -180, max 180 |
| LATITUDE | number | min -90, max 90 |
| APPROVED | string | R, pattern `^(Y\|N)$` |

### catalog.ingredients v1 — schema `ingredients`, object `ingredient_sources` (threshold 10)

Inputs: `supplier_feed` → the ACL contract above, object `ingredients_feed`.

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| supplier_id | integer | PK pos 1 | int |
| ingredient_name | string | PK pos 2, pattern `^[a-z ]+$` | pub |
| supplier_name | string | R | int |
| origin_continent | string | R | int |
| origin_city | string | — | int |
| is_approved | boolean | R | int |

SQL: `lower(trim(INGREDIENT))`, `APPROVED = 'Y'`, renames; no supplier column name survives.

### catalog.products v2 — schema `products_v2` (threshold 0); v1 — schema `products`, `status: deprecated`, `superseded_by: catalog/products/contracts/products.v2.odcs.yaml`

Inputs (declared in v2): `ingredients` → `catalog/ingredients/contracts/ingredients.v1.odcs.yaml`, `ingredient_sources`. Also reads `recipe_book.cookies` and `recipe_book.recipe_lines`.

| Object.Column | v1 type | v2 type | Rules | cls |
| --- | --- | --- | --- | --- |
| products.product_id | string | string | PK, pattern `^ck-[0-9]{3}$` | pub |
| products.product_name | string | string | R | pub |
| products.unit_price | number `DECIMAL(10,2)` | — | R, min 0.01 | pub |
| products.unit_price_cents | — | integer | R, min 1 | pub |
| products.is_available | boolean | boolean | R | pub |
| recipe_lines.product_id | string | string | PK pos 1 | pub |
| recipe_lines.ingredient_name | string | string | PK pos 2 | pub |

`is_available` = no recipe line whose ingredient lacks an approved supplier. Expected: Tokyo Tidbits false (matcha's only supplier is unapproved); the other five true.

### ordering.franchises v1 — schema `franchises` (threshold 10)

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| franchise_id | integer | PK, min 1 | pub |
| franchise_name, city, country | string | R | pub |
| district | string | — | pub |
| size | string | R, pattern `^(S\|M\|L\|XL)$` | int |
| longitude | number `DOUBLE` | R, min -180, max 180 | pub |
| latitude | number `DOUBLE` | R, min -90, max 90 | pub |

### ordering.customers v1 — schema `customers` (threshold 5)

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| customer_id | integer | PK | int |
| first_name, last_name | string | R | res, PII |
| email | string | R, pattern `^[^@\s]+@[^@\s]+\.[a-z]{2,}$` | res, PII |
| phone, postal_code | string | — | res, PII |
| city, country | string | R | int |
| marketing_opt_in | boolean | R | int |

### ordering.transactions v1 — schema `transactions` (threshold 5)

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| transaction_id | integer | PK | int |
| customer_id, franchise_id | integer | R | int |
| transacted_at | timestamp | R | int |
| product_name | string | R | int |
| quantity | integer | R, min 1 | int |
| unit_price, total_price | number `DECIMAL(10,2)` | R, min 0 | int |
| payment_method | string | R, pattern `^(visa\|mastercard\|amex)$` | int |
| card_last4 | string | R, pattern `^[0-9]{4}$` | res, PII |

Object-level `quality: [{type: sql, description: "total_price = quantity × unit_price", query: "SELECT COUNT(*) FROM {model} WHERE total_price <> quantity * unit_price", mustBe: 0}]` (BH-05). SQL: `right(card_number, 4) AS card_last4`. `card_number` is never selected otherwise.

### recommendations.product_affinity v1 — schema `product_affinity`

Inputs: `products` (products.v1, `products`), `transactions` (transactions.v1).

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| product_id, paired_product_id | string | PK pos 1, 2 | int |
| shared_customers | integer | R, min 1 | int |
| confidence | number `DOUBLE` | R, min 0, max 1 | int |

SQL: `buyers` = distinct (customer_id, product_id) from transactions ⋈ products on name; pairs = self-join on customer with a ≠ b; `confidence = shared / count(distinct buyers of a)`.

### recommendations.next_cookie v1 — schema `next_cookie`

Inputs: `transactions`, `products` (v1), `product_affinity` (same domain, MK-27).

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| customer_id | integer | PK | int |
| product_id, basis_product_id | string | R | int |
| score | number `DOUBLE` | R, min 0, max 1 | int |

SQL per BH-11: `basis` = arg-max quantity per customer (`ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY qty DESC, product_id)`); candidates = affinity rows from basis, joined with available products, anti-joined with bought products; pick `ROW_NUMBER() … ORDER BY confidence DESC, paired_product_id` = 1.

### marketing.campaign_audience v1 — schema `campaign_audience`

Inputs: `customers`, `franchises`, `transactions`, `next_cookie`, `products` → **products.v2** (`products`).

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| customer_id | integer | PK | int |
| first_name, email | string | R | res, PII (MK-28 holds) |
| home_franchise_id | integer | R | int |
| home_franchise_name | string | R | int |
| offer_product_id, offer_product_name | string | R | int |
| offer_price_cents | integer | R, min 1 | int |
| score | number `DOUBLE` | R, min 0, max 1 | int |

### marketing.franchise_campaign_summary v1 — schema `franchise_campaign_summary`

Inputs: `campaign_audience` (same domain), `franchises`.

| Column | Type | Rules | cls |
| --- | --- | --- | --- |
| franchise_id | integer | PK | int |
| franchise_name | string | R | int |
| audience_size | integer | R, min 0 | int |
| top_offer_product_name | string | — | int |

SQL: franchises LEFT JOIN audience counts; top offer by `count DESC, offer_product_name`.

---

## Sample Generators

All are stdlib plus duckdb only, use `random.Random(20261025)` where randomness is needed, and
write with `CREATE OR REPLACE` (or overwrite the CSV), so a rerun yields identical rows (BH-01).
Each one takes `--scenario NAME` for the demos and `--root PATH` (default: two levels up).

| Generator | Writes | Baseline content | Scenarios |
| --- | --- | --- | --- |
| catalog/ingredients | `external/supplier/ingredients_feed.csv` | Literal table of 30 rows. Thirteen ingredients (flour, butter, sugar, eggs, ginger, molasses, oats, raisins, almonds, matcha, pecans, apples, cinnamon) across 12 suppliers; matcha's only supplier has `APPROVED=N`. Three planted bad rows: null `INGREDIENT`, `LATITUDE` 123.4, `CONTINENT` `Atlantis` | `rename-column` (header `INGREDIENT` → `INGREDIENT_NAME`) |
| catalog/products | `recipe_book.cookies`, `recipe_book.recipe_lines` | The six Bakehouse cookies `ck-001`..`ck-006` with USD prices; recipes from the ingredient list (Tokyo Tidbits uses matcha) | — |
| ordering/franchises | `till.franchises` | 48 rows over a fixed list of Bakehouse-like cities; sizes S/M/L/XL | — |
| ordering/customers | `till.customers` | 300 rows; ~60% opted in; planted malformed emails at `customer_id` 17 and 211 | — |
| ordering/transactions | `till.transactions` | 3,000 rows (ids 1..3000) over existing customers and franchises, the six cookie names at the till's own prices, `quantity` 1..12, `total_price = quantity × unit_price`, 16-digit `card_number`; planted `quantity = 0` at ids 100, 1500, 2900 | `duplicate-key` (append a copy of id 42) · `over-threshold` (200 more rows get `quantity = 0` → 203/3000 = 6.8% > 5%) |

---

## Demos (`demos/`)

`_harness.py` holds the shared helpers:
- `sh(*cmd) -> CompletedProcess`: runs from the mesh root and captures output.
- `expect_failure(proc, *needles)`: non-zero exit and every needle in stderr.
- `count(db, table) -> int`: read-only DuckDB connection, closed straight after.
- `restoring(*paths)`: a context manager that copies files aside and restores them in `finally`.
- `rebuild()`: runs `task sample run`.
- `step(text)`: narration on stdout.

Each demo is `main() -> int` inside `try/finally: rebuild()`, plus `raise SystemExit(main())`.
`KeyboardInterrupt` still reaches `finally`.

| Demo | Steps | Pass condition |
| --- | --- | --- |
| `supplier_rename` (BH-18) | count `ingredients.ingredient_sources` → generate with `rename-column` → run catalog/ingredients | exit ≠ 0, stderr ∋ `INGREDIENT`, count unchanged |
| `quarantine` (BH-19) | rebuild → read the latest run's quarantine counts → generate transactions `over-threshold` → run ordering/transactions | baseline counts: `ops.acl__supplier_feed__quarantine` = 3, `ops.customers__customers__quarantine` = 2, `ops.transactions__transactions__quarantine` = 3, each with its rule label; breaker run exits ≠ 0, stderr ∋ `quarantine threshold`, published count still 2,997, new run's quarantine = 203 |
| `duplicate_key` (BH-20) | generate transactions `duplicate-key` → run | exit ≠ 0, stderr ∋ `transaction_id` and `42`, published count unchanged |
| `upstream_break` (BH-21) | (a) RW-connect `catalog.duckdb`, `ALTER TABLE products.products RENAME COLUMN product_name TO name` → run recommendations/product_affinity; (b) `restoring(products.v1)`: rename the property in the file → `python -m meshkit.versioning --before <backup> --after <file>` | (a) exit ≠ 0 and stderr ∋ `catalog.products`, `1.0.0`, `product_name`; (b) exit 1 and stdout ∋ `product_name` |
| `contract_v2` (BH-22) | `versioning --before products.v1 --after products.v2` → compare `product_id` sets of `products.products` and `products_v2.products` → run recommendations/product_affinity and marketing/campaign_audience | versioning exits 0 and stdout ∋ `unit_price` and `allowed`; id sets equal (6); product_affinity stderr ∋ `deprecated`; campaign_audience stderr ∌ `deprecated` |

---

## Taskfile (`bakemesh/Taskfile.yml`)

| Task | Runs |
| --- | --- |
| `setup` | `uv sync --all-packages` |
| `sample` | the five generators, in the table's order |
| `run` | the nine `run.py`, in BH-15 order, each `uv run python <domain>/<product>/run.py` |
| `up` | `setup`, `sample`, `run` |
| `lint` | `uv run datacontract lint` on every `*/*/contracts/*.odcs.yaml` |
| `breaking` | `uv run python -m meshkit.versioning --ref {{.REF \| default "main"}}` |
| `test` | `up`, then `uv run pytest meshkit/tests */tests` |
| `demo:supplier-rename` … `demo:contract-v2` | `uv run python demos/<name>.py` |
| `demos` | the five demos in sequence |
| `clean` | `rm -rf warehouse external` |

---

## Domain Tests (BH-23)

The tests live in `<domain>/tests/` and read the published tables after `task up`. Each one
derives its expected value from the spec's rule, written independently of the transform SQL:

| Product | Assertions |
| --- | --- |
| ingredients | 27 rows; no column in the supplier vocabulary; ACL quarantine 3 with the three planted rules |
| products | v1 and v2 hold the same 6 ids; `unit_price_cents = unit_price × 100`; only Tokyo Tidbits unavailable |
| franchises | 48 rows |
| customers | 298 published; ids 17 and 211 quarantined on `email pattern` |
| transactions | 2,997 published; no `card_number` column; `card_last4` four digits; the total rule holds |
| product_affinity | no self-pairs; confidence recomputed in Python from the transactions equals the published value |
| next_cookie | never suggests a bought or unavailable product; basis is the most-bought product (tie → lowest id) |
| campaign_audience | every row opted in; row count = opted-in ∩ next_cookie ∩ published customers; home franchise rule |
| franchise_campaign_summary | 48 rows; Σ audience_size = audience row count; null top offer iff size 0 |

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| `task run` before `task sample` | meshkit fails on the missing CSV / `till` table (MK-18, MK-14) | One-line message naming what is missing |
| A demo's expected failure doesn't happen | Demo exits 1 with `expected <x>, got <y>`, then rebuilds | The demo run is red; the mesh is restored |
| A demo is interrupted | `finally` restores files and rebuilds | Mesh back to `task up` state |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| `task breaking` against `main` passes everything until contracts are committed in the new repo | MK-32 | False green before the first commit | Demos use `--before/--after` with a backup copy, so they don't depend on git state; `docs/demos.md` notes it |
| Generated numbers (affinity, audience size) depend on the seed | generators | Tests that hard-code them break on a seed change | Domain tests recompute expectations from published inputs; only planted counts are literal |
| Demos write to the warehouse the user may be inspecting | demos | An open DuckDB UI session blocks the run | Harness prints "close other connections to warehouse/*.duckdb" on a lock error |

---

## Tech Decisions

| Decision | Choice | Rationale |
| --- | --- | --- |
| Product ids | `ck-001`..`ck-006` in Catalog; Ordering's till keeps cookie **names** | Realistic seam: Recommendations translates names to ids through the catalog contract |
| Money | `DECIMAL(10,2)` in USD; v2 moves to integer cents | Exact equality for BH-05; a concrete breaking change for v2 |
| Inputs declaration for a two-contract product | Declared once, in the v2 contract | meshkit unions inputs across contracts (meshkit design) |
| Generator randomness | One fixed seed per generator | Reproducible sample data and stable planted defects |
