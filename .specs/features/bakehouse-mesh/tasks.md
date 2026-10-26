# Bakehouse Mesh Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Spec**: `.specs/features/bakehouse-mesh/spec.md`
**Design**: `.specs/features/bakehouse-mesh/design.md`
**Status**: Approved — not started. **Starts after `meshkit/tasks.md` is Done** (every product needs `meshkit.run_product`).

All paths are relative to the `bakemesh/` root. The Taskfile grows task by task: each generator task appends to `sample`, each product task appends to `run`, so `task sample run` always builds everything implemented so far.

---

## Test Coverage Matrix

> Generated from project guidelines and spec — confirm before Execute. Guidelines found: none in `bakemesh/` — strong defaults applied; pytest fixed by BH-23.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| --- | --- | --- | --- | --- |
| Sample generators | integration | Row counts, planted defects, determinism (two runs → identical rows), each `--scenario` | `<domain>/tests/test_<product>_sample.py` (write to `tmp_path` via `--root`) | `uv run pytest <domain>/tests -q -k sample` |
| Data products (contracts + SQL + `run.py`) | e2e | Every BH AC of the product on the real mesh after `task sample run`; expectations derived from the spec rule, not the transform SQL | `<domain>/tests/test_<product>.py` | `task sample run && uv run pytest <domain>/tests -q` |
| Mesh rules (BH-15, BH-17) | e2e | `task up` exits 0; import scan over domain files | `tests/test_mesh.py` | `task up && uv run pytest tests -q` |
| Demo harness helpers | unit | Every helper incl. restore-on-exception | `demos/tests/test_harness.py` | `uv run pytest demos/tests/test_harness.py -q` |
| Demos | e2e | Each demo exits 0, and `git status --porcelain` is empty afterwards | `demos/tests/test_demos.py` | `uv run pytest demos/tests/test_demos.py -q -k <demo>` |
| Workspace config, Taskfile, docs | none | build gate only | — | `uv sync --all-packages` / `task --list` |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --- | --- | --- | --- |
| integration (generators) | Yes | `--root tmp_path` | design: generators take `--root` |
| e2e (products, mesh, demos) | **No** | Shared `warehouse/*.duckdb`; DuckDB allows one writer per file | design: AD-003, demos rebuild the shared mesh |
| unit (harness) | Yes | Temp files only | design: `restoring` works on given paths |

## Gate Check Commands

| Gate Level | When to Use | Command |
| --- | --- | --- |
| Quick | Generator and harness tasks | `uv run pytest <domain or demos>/tests -q -k "sample or harness"` |
| Full | Product and demo tasks | `task sample run && uv run pytest meshkit/tests */tests tests -q` |
| Build | Phase ends, config/docs tasks | `uv sync --all-packages && task up && task lint && uv run pytest meshkit/tests */tests tests -q` |

---

## Execution Plan

```text
Phase 1 Mesh scaffolding:  B1 → B2
Phase 2 Catalog:           B2 → B3 → B4 → B5 → B6 → B7
Phase 3 Ordering:          B7 → B8 → B9 → B10 → B11 → B12 → B13
Phase 4 Recommendations:   B13 → B14 → B15
Phase 5 Marketing:         B15 → B16 → B17
Phase 6 Mesh & demos:      B17 → B18 → B19 → B20 → B21 → B22 → B23 → B24
Phase 7 Docs:              B24 → B25 → B26 → B27 → B28
```

Seven phases → at Execute, offer one sub-agent worker per phase. Everything runs sequentially (shared warehouse).

Product-task template (B4, B6, B7, B9, B11, B13–B17): the contract(s) in `contracts/`, the SQL in `transform/<stem>/`, the identical `run.py`, its line in the Taskfile `run` list, and its domain test.

---

## Task Breakdown

### B1: Domain workspace members

**What**: Four virtual domain projects depending on `meshkit>=0.1,<0.2` from the workspace.
**Where**: `{catalog,ordering,recommendations,marketing}/pyproject.toml`, root `pyproject.toml` (members)
**Depends on**: meshkit T20
**Requirement**: AD-001; BH-17 (dependency surface)

**Done when**:

- [x] `uv sync --all-packages` succeeds and `uv run python -c "import meshkit"` works from each domain folder
**Tests**: none · **Gate**: build
**Status**: Done
**Commit**: `build: add the four domains as workspace members that depend on meshkit.`

---

### B2: Taskfile skeleton

**What**: `setup`, `sample` (empty list), `run` (empty list), `up`, `lint`, `breaking`, `test`, `demos` (empty), `clean`.
**Where**: `Taskfile.yml`
**Depends on**: B1
**Requirement**: BH-16

**Done when**:

- [x] `task --list` shows every task; `task up` exits 0 on the empty mesh; `task clean` removes `warehouse/` and `external/`
**Tests**: none · **Gate**: build
**Status**: Done
**Commit**: `build: add the mesh Taskfile.`

---

### B3: Supplier feed generator

**What**: `catalog/ingredients/generate_sample.py` writing the 30-row CSV in the supplier's vocabulary, scenario `rename-column`.
**Where**: `catalog/ingredients/generate_sample.py`, `catalog/tests/test_ingredients_sample.py`, Taskfile `sample`
**Depends on**: B2
**Requirement**: BH-06, AD-005

**Done when**:

- [x] 30 rows; exactly the three planted bad rows; matcha's only supplier `APPROVED=N`; byte-identical on rerun; `rename-column` header has `INGREDIENT_NAME`, no `INGREDIENT`
- [x] Gate check passes: `uv run pytest catalog/tests -q -k sample` · Test count ≥4
**Tests**: integration · **Gate**: quick
**Status**: Done
**Commit**: `feat(catalog): generate the supplier's ingredient feed as an external CSV.`

---

### B4: `catalog/ingredients` product

**What**: ACL contract `supplier_feed.acl.odcs.yaml`, output contract `ingredients.v1.odcs.yaml`, `transform/ingredients.v1/ingredient_sources.sql`, `run.py`.
**Where**: `catalog/ingredients/…`, `catalog/tests/test_ingredients.py`, Taskfile `run`
**Depends on**: B3
**Requirement**: BH-07

**Done when**:

- [x] 27 rows published; ACL quarantine = 3 with the null, latitude and continent rules; no supplier-vocabulary column or `Y`/`N` value published; `task lint` passes
- [x] Gate check passes: full gate · Test count ≥4
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(catalog): publish ingredients behind an anti-corruption layer.`

---

### B5: Recipe book generator

**What**: `catalog/products/generate_sample.py` writing `recipe_book.cookies` (6) and `recipe_book.recipe_lines`.
**Where**: `catalog/products/generate_sample.py`, `catalog/tests/test_products_sample.py`, Taskfile `sample`
**Depends on**: B4
**Requirement**: BH-08

**Done when**:

- [x] Six cookies `ck-001`..`ck-006` with the Bakehouse names; Tokyo Tidbits' recipe includes matcha; every recipe ingredient exists in the feed; deterministic
- [x] Gate check passes: `uv run pytest catalog/tests -q -k sample` · Test count ≥3
**Tests**: integration · **Gate**: quick
**Status**: Done
**Commit**: `feat(catalog): generate the cookie recipe book.`

---

### B6: `catalog.products` v2

**What**: `products.v2.odcs.yaml` (declares the `ingredients` input), `transform/products.v2/{products,recipe_lines}.sql`, `run.py`.
**Where**: `catalog/products/…`, `catalog/tests/test_products.py`, Taskfile `run`
**Depends on**: B5
**Requirement**: BH-09 (v2)

**Done when**:

- [x] `products_v2.products` 6 rows with `unit_price_cents`; only Tokyo Tidbits `is_available = false` (derived in the test from published ingredients + recipe lines); `recipe_lines` matches the recipe book
- [x] Gate check passes: full gate · Test count ≥3
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(catalog): publish the cookie menu as products v2.`

---

### B7: `catalog.products` v1 (deprecated)

**What**: `products.v1.odcs.yaml` (`status: deprecated`, `superseded_by`), `transform/products.v1/{products,recipe_lines}.sql`.
**Where**: `catalog/products/…`, `catalog/tests/test_products.py` (extend)
**Depends on**: B6
**Requirement**: BH-09 (v1), AD-007

**Done when**:

- [x] v1 and v2 hold the same 6 ids; `unit_price × 100 = unit_price_cents`; both contracts published by one `run.py`
- [x] Gate check passes: full gate · Test count ≥2 new
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(catalog): keep products v1 published as deprecated beside v2.`

---

### B8: Franchises generator

**What**: `till.franchises`, 48 rows.
**Where**: `ordering/franchises/generate_sample.py`, `ordering/tests/test_franchises_sample.py`, Taskfile `sample`
**Depends on**: B7
**Requirement**: BH-01 (franchises)

**Done when**:

- [x] 48 rows, sizes in S/M/L/XL, deterministic
- [x] Gate check passes: `uv run pytest ordering/tests -q -k sample` · Test count ≥2
**Tests**: integration · **Gate**: quick
**Status**: Done
**Commit**: `feat(ordering): generate the franchise register for the tills.`

---

### B9: `ordering.franchises` product

**What**: `franchises.v1.odcs.yaml`, `transform/franchises.v1/franchises.sql`, `run.py`.
**Where**: `ordering/franchises/…`, `ordering/tests/test_franchises.py`, Taskfile `run`
**Depends on**: B8
**Requirement**: BH-02

**Done when**:

- [x] 48 rows published, no PII-flagged column
- [x] Gate check passes: full gate · Test count ≥2
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(ordering): publish franchises.`

---

### B10: Customers generator

**What**: `till.customers`, 300 rows, malformed emails at ids 17 and 211.
**Where**: `ordering/customers/generate_sample.py`, `ordering/tests/test_customers_sample.py`, Taskfile `sample`
**Depends on**: B9
**Requirement**: BH-01 (customers)

**Done when**:

- [x] 300 rows, the two planted emails, both opt-in values present, deterministic
- [x] Gate check passes: `uv run pytest ordering/tests -q -k sample` · Test count ≥3
**Tests**: integration · **Gate**: quick
**Status**: Done
**Commit**: `feat(ordering): generate till customers.`

---

### B11: `ordering.customers` product

**What**: `customers.v1.odcs.yaml` with PII declarations, transform, `run.py`.
**Where**: `ordering/customers/…`, `ordering/tests/test_customers.py`, Taskfile `run`
**Depends on**: B10
**Requirement**: BH-03

**Done when**:

- [x] 298 published; quarantine holds ids 17 and 211 on `email` pattern with the email hashed in the payload
- [x] Gate check passes: full gate · Test count ≥3
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(ordering): publish customers with their PII declared.`

---

### B12: Transactions generator

**What**: `till.transactions`, 3,000 rows, planted `quantity = 0` at ids 100, 1500, 2900; scenarios `duplicate-key`, `over-threshold`.
**Where**: `ordering/transactions/generate_sample.py`, `ordering/tests/test_transactions_sample.py`, Taskfile `sample`
**Depends on**: B11
**Requirement**: BH-01 (transactions), BH-19/BH-20 inputs

**Done when**:

- [x] 3,000 rows referencing existing customers/franchises, cookie names only, 16-digit card numbers, total rule holds on all rows; `duplicate-key` adds one copy of id 42; `over-threshold` gives 203 zero-quantity rows; deterministic
- [x] Gate check passes: `uv run pytest ordering/tests -q -k sample` · Test count ≥5
**Tests**: integration · **Gate**: quick
**Status**: Done
**Commit**: `feat(ordering): generate till transactions with demo scenarios.`

---

### B13: `ordering.transactions` product

**What**: `transactions.v1.odcs.yaml` with the `quality` SQL check, transform (card → last 4), `run.py`.
**Where**: `ordering/transactions/…`, `ordering/tests/test_transactions.py`, Taskfile `run`
**Depends on**: B12
**Requirement**: BH-04, BH-05

**Done when**:

- [x] 2,997 published; ids 100, 1500, 2900 quarantined on `quantity >=`; no `card_number` column; `card_last4` matches `^[0-9]{4}$`; the quality check appears as passed in a `datacontract test` of the published contract
- [x] Gate check passes: full gate · Test count ≥4
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(ordering): publish transactions without the card number.`

---

### B14: `recommendations.product_affinity`

**What**: Contract (inputs: products v1, transactions v1), transform, `run.py`, plus `recommendations/pyproject.toml` already from B1.
**Where**: `recommendations/product_affinity/…`, `recommendations/tests/test_product_affinity.py`, Taskfile `run`
**Depends on**: B13
**Requirement**: BH-10, BH-12 (warning for this product)

**Done when**:

- [x] no self-pairs; `shared_customers` and `confidence` recomputed in Python from published transactions + products equal the published values; run stderr contains the products v1 deprecation warning
- [x] Gate check passes: full gate · Test count ≥3
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(recommendations): publish cookie co-purchase affinity.`

---

### B15: `recommendations.next_cookie`

**What**: Contract (inputs: transactions, products v1, product_affinity), transform, `run.py`.
**Where**: `recommendations/next_cookie/…`, `recommendations/tests/test_next_cookie.py`, Taskfile `run`
**Depends on**: B14
**Requirement**: BH-11, BH-12

**Done when**:

- [x] never suggests a bought or unavailable product; basis = most-bought (tie → lowest id); suggestion = top-confidence candidate (tie → lowest id); a customer with no candidate has no row; deprecation warning printed
- [x] Gate check passes: full gate · Test count ≥5
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(recommendations): suggest each customer's next cookie.`

---

### B16: `marketing.campaign_audience`

**What**: Contract (inputs: customers, franchises, transactions, next_cookie, **products v2**), transform, `run.py`.
**Where**: `marketing/campaign_audience/…`, `marketing/tests/test_campaign_audience.py`, Taskfile `run`
**Depends on**: B15
**Requirement**: BH-13

**Done when**:

- [x] every row opted in; row count = opted-in ∩ next_cookie ∩ published customers; home franchise rule holds; offer price equals products v2 `unit_price_cents`; no deprecation warning in stderr
- [x] Gate check passes: full gate · Test count ≥4
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(marketing): publish the campaign audience.`

---

### B17: `marketing.franchise_campaign_summary`

**What**: Contract (inputs: campaign_audience, franchises), transform, `run.py`.
**Where**: `marketing/franchise_campaign_summary/…`, `marketing/tests/test_franchise_campaign_summary.py`, Taskfile `run`
**Depends on**: B16
**Requirement**: BH-14

**Done when**:

- [x] 48 rows; Σ `audience_size` = audience rows; top offer by count then alphabetical; null iff size 0; no PII-flagged column
- [x] Gate check passes: full gate · Test count ≥4
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(marketing): summarise the campaign per franchise.`

---

### B18: Mesh-level checks

**What**: `tests/test_mesh.py`: `task up` from clean exits 0 in BH-15 order; import scan for BH-17 (domain files outside `tests/` import only meshkit, stdlib, duckdb; none references `datacontract` or rule logic).
**Where**: `tests/test_mesh.py`
**Depends on**: B17
**Requirement**: BH-15, BH-17

**Done when**: both tests pass; the order in `Taskfile.yml` matches BH-15 verbatim (asserted) · Build gate passes · Test count ≥3
**Tests**: e2e · **Gate**: build
**Status**: Done
**Commit**: `test: check the mesh builds in order and domains hold no enforcement code.`

---

### B19: Demo harness

**What**: `demos/_harness.py`: `sh`, `expect_failure`, `count`, `restoring`, `rebuild`, `step`.
**Where**: `demos/_harness.py`, `demos/tests/test_harness.py`
**Depends on**: B18
**Requirement**: BH-18..BH-22 (shared), edge case "demo interrupted"

**Done when**: `restoring` restores files after a normal exit, an exception and a `KeyboardInterrupt`; `expect_failure` rejects exit 0 and missing needles · Quick gate passes · Test count ≥5
**Tests**: unit · **Gate**: quick
**Status**: Done
**Commit**: `feat(demos): add the harness that runs, asserts and restores each demo.`

---

### B20: Demo `supplier_rename`

**What**: `demos/supplier_rename.py`, Taskfile `demo:supplier-rename` + `demos` entry, its case in `demos/tests/test_demos.py`.
**Depends on**: B19 · **Requirement**: BH-18
**Done when**: demo exits 0; `git status --porcelain` empty afterwards; mesh row counts equal the `task up` state · Full gate passes
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(demos): show the ACL stopping a renamed supplier column.`

### B21: Demo `quarantine`

**What**: `demos/quarantine.py` + Taskfile entries + test case.
**Depends on**: B20 · **Requirement**: BH-19
**Done when**: baseline counts 3/2/3 asserted with rule labels; breaker run fails, published 2,997 unchanged, new quarantine 203; clean afterwards · Full gate passes
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(demos): show row quarantine and the circuit breaker.`

### B22: Demo `duplicate_key`

**What**: `demos/duplicate_key.py` + Taskfile entries + test case.
**Depends on**: B21 · **Requirement**: BH-20
**Done when**: fails naming `transaction_id` and `42`; published unchanged; clean afterwards · Full gate passes
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(demos): show a duplicate key blocking the publish.`

### B23: Demo `upstream_break`

**What**: `demos/upstream_break.py` (both halves) + Taskfile entries + test case.
**Depends on**: B22 · **Requirement**: BH-21
**Done when**: (a) product_affinity fails naming `catalog.products`, `1.0.0`, `product_name`; (b) versioning exits 1 naming `product_name`; contract file restored; clean afterwards · Full gate passes
**Tests**: e2e · **Gate**: full
**Status**: Done
**Commit**: `feat(demos): show a consumer failing fast on a broken upstream.`

### B24: Demo `contract_v2`

**What**: `demos/contract_v2.py` + Taskfile entries + test case.
**Depends on**: B23 · **Requirement**: BH-22
**Done when**: versioning exits 0 printing `unit_price` as `allowed`; v1/v2 id sets equal; warning only for Recommendations; clean afterwards · Build gate passes, then `task demos` exits 0
**Tests**: e2e · **Gate**: build
**Status**: Done
**Commit**: `feat(demos): show products v1 and v2 living side by side.`

---

### B25: README (commands only)

**What**: `README.md`: one-paragraph intro, prerequisites (uv, Task), `task up`, `task test`, `task demos`, `task breaking`, `task clean`, docs index.
**Depends on**: B24 · **Requirement**: BH-24
**Done when**: no reference material beyond commands and the docs index; every command listed exists in `task --list`
**Tests**: none · **Gate**: build
**Status**: Done
**Commit**: `docs: add the README with the mesh commands.`

### B26: `docs/architecture.md`

**What**: Domains, products, the flow diagram, where data lives (domain files, schemas, `ops`), the run pipeline.
**Depends on**: B25 · **Requirement**: BH-24
**Done when**: every product and every contract-to-contract edge from the design diagram is described
**Tests**: none · **Gate**: build
**Status**: Done
**Commit**: `docs: describe the mesh architecture.`

### B27: `docs/contracts.md`

**What**: Contract conventions: file naming, `customProperties` (AD-009), classification and PII rules, the rule → action table, versioning, the name-based PII limitation.
**Depends on**: B26 · **Requirement**: BH-24
**Done when**: each MK guarantee a contract author can trigger is listed with the contract field that triggers it
**Tests**: none · **Gate**: build
**Status**: Done
**Commit**: `docs: document the contract conventions meshkit enforces.`

### B28: `docs/demos.md`

**What**: What each demo breaks, what to look for in the output, the `task breaking` vs `main` note.
**Depends on**: B27 · **Requirement**: BH-24
**Done when**: one section per demo, matching BH-18..BH-22
**Tests**: none · **Gate**: build
**Status**: Done
**Commit**: `docs: explain the five failure demos.`

---

## Parallel Execution Map

```text
Phase 1: B1 → B2
Phase 2: B3 → B4 → B5 → B6 → B7
Phase 3: B8 → B9 → B10 → B11 → B12 → B13
Phase 4: B14 → B15
Phase 5: B16 → B17
Phase 6: B18 → B19 → B20 → B21 → B22 → B23 → B24
Phase 7: B25 → B26 → B27 → B28
```

No `[P]`: e2e tests share the warehouse (Parallelism Assessment).

---

## Task Granularity Check

| Task | Scope | Status |
| --- | --- | --- |
| B1, B2 | Config for one concern each | ✅ cohesive |
| B3, B5, B8, B10, B12 | One generator script + its test | ✅ Granular |
| B4, B6, B7, B9, B11, B13–B17 | One data product (contract + its SQL + 3-line `run.py`), the unit of deployment | ⚠️ OK: the files are one deliverable and are not testable apart |
| B18 | One test module | ✅ Granular |
| B19 | One helper module | ✅ Granular |
| B20–B24 | One demo script + its Taskfile line + its test case | ✅ cohesive |
| B25–B28 | One document each | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| B1 | meshkit T20 | before Phase 1 (cross-feature) | ✅ |
| B2 | B1 | B1 → B2 | ✅ |
| B3 | B2 | B2 → B3 | ✅ |
| B4 | B3 | B3 → B4 | ✅ |
| B5 | B4 | B4 → B5 | ✅ |
| B6 | B5 | B5 → B6 | ✅ |
| B7 | B6 | B6 → B7 | ✅ |
| B8 | B7 | B7 → B8 | ✅ |
| B9 | B8 | B8 → B9 | ✅ |
| B10 | B9 | B9 → B10 | ✅ |
| B11 | B10 | B10 → B11 | ✅ |
| B12 | B11 | B11 → B12 | ✅ |
| B13 | B12 | B12 → B13 | ✅ |
| B14 | B13 | B13 → B14 | ✅ |
| B15 | B14 | B14 → B15 | ✅ |
| B16 | B15 | B15 → B16 | ✅ |
| B17 | B16 | B16 → B17 | ✅ |
| B18 | B17 | B17 → B18 | ✅ |
| B19 | B18 | B18 → B19 | ✅ |
| B20 | B19 | B19 → B20 | ✅ |
| B21 | B20 | B20 → B21 | ✅ |
| B22 | B21 | B21 → B22 | ✅ |
| B23 | B22 | B22 → B23 | ✅ |
| B24 | B23 | B23 → B24 | ✅ |
| B25 | B24 | B24 → B25 | ✅ |
| B26 | B25 | B25 → B26 | ✅ |
| B27 | B26 | B26 → B27 | ✅ |
| B28 | B27 | B27 → B28 | ✅ |

## Test Co-location Validation

| Task | Code Layer | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| B1, B2 | Workspace config, Taskfile | none | none | ✅ OK |
| B3, B5, B8, B10, B12 | Sample generators | integration | integration | ✅ OK |
| B4, B6, B7, B9, B11, B13–B17 | Data products | e2e | e2e | ✅ OK |
| B18 | Mesh rules | e2e | e2e | ✅ OK |
| B19 | Demo harness | unit | unit | ✅ OK |
| B20–B24 | Demos | e2e | e2e | ✅ OK |
| B25–B28 | Docs | none | none | ✅ OK |

## Requirement Coverage

| Requirement | Task(s) |
| --- | --- |
| BH-01 | B8, B10, B12 |
| BH-02, BH-03, BH-04, BH-05 | B9, B11, B13, B13 |
| BH-06, BH-07, BH-08, BH-09 | B3, B4, B5, B6+B7 |
| BH-10, BH-11, BH-12 | B14, B15, B14+B15 |
| BH-13, BH-14 | B16, B17 |
| BH-15, BH-16, BH-17 | B18, B2 (+ every task's Taskfile line), B18 |
| BH-18..BH-22 | B20..B24 (harness B19) |
| BH-23 | every product task's domain test |
| BH-24 | B25–B28 |
| BH-25 | meshkit T1 |

**Coverage:** 25 total, 25 mapped to tasks, 0 unmapped.
