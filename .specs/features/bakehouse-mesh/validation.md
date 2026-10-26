# Bakehouse Mesh Validation (round 3 of max 3, final)

**Date**: 2026-10-26
**Spec**: `.specs/features/bakehouse-mesh/spec.md` (BH-01..BH-25 + 4 edge cases)
**Diff range**: `8dfa401..a8704e2` (HEAD, branch main). Round 2 validated `9686d2b`; this round re-verifies the three test-only fix commits `ae43f94` (transactions `quarantine_threshold_pct == 5`), `815d865` (quantity, unit_price, total_price minimums), `a8704e2` (Ctrl-C test interrupts after the till-modifying step and asserts the restored state). `git diff 9686d2b..HEAD --stat`: 2 files (`demos/tests/test_demos.py` +28/-3, `ordering/tests/test_transactions.py` +13), no production file (no contract, SQL, generator, demo, harness or meshkit file) changed.
**Verifier**: independent sub-agent (author != verifier). Expectations re-derived from spec.md; no code or test was changed. Mutations ran only in a scratch copy (`git archive HEAD` + `git init` + own `.venv` via `uv sync --all-packages`, then `task sample run` there; `uv run python -c "import meshkit"` printed `.../scratchpad/r3/copy/meshkit/src/meshkit/__init__.py`, so code, contracts and `warehouse/` all resolve inside the copy; the real tree was only used for the gate runs and its `git status` shows nothing but this report and the lessons files).

## Verdict: PASS

All 25 ACs and 4 edge cases match the spec-defined outcome. The three round-2 spec-anchored survivors (N23 BH-19 threshold 5, N24 Ctrl-C restore rebuild, S1 BH-04 minimums) are killed by the new tests, with the intended assertion. The expanded sensor ran 45 mutants against HEAD: 34 killed, 11 survived, and **none of the 11 survivors is spec-anchored** (1 spec-ambiguous, 5 design-only/by-design, 4 redundant self-checks, 1 equivalent). Gate: 433 passed; `task lint` and `task demos` green; working tree clean apart from the report and lessons.

---

## Task Completion

| Tasks | Status | Notes |
| --- | --- | --- |
| B1-B28 | Done (28/28) | Unchanged since round 1. The three fix commits are test-only. No `SPEC_DEVIATION` markers. |

---

## Gate Check

- **Commands** (real tree, one at a time): `task clean && task sample run` (exit 0); `bash -c 'suites=$(for d in meshkit/tests */tests tests; do [ -d "$d" ] && echo "$d"; done | sort -u); uv run pytest $suites -q'`; `task lint`; `task demos`.
- **Result**: **433 passed, 0 failed, 0 skipped**, 279.9 s. Round 2: 431; delta +2 (`test_the_contract_declares_the_quarantine_threshold_of_5_percent`, `test_the_contract_declares_the_price_and_quantity_minimums`). No test deleted; no assertion weakened (the Ctrl-C test was strengthened).
- `task lint`: exit 0, 22 "Data contract is valid" banners (11 contracts).
- `task demos`: exit 0, five `PASS` and five `restore` lines.
- `git status --short` after all runs: ` M .specs/LESSONS.md`, ` M .specs/lessons.json`, `?? .specs/features/bakehouse-mesh/validation.md` only.
- **Ctrl-C test determinism** (`demos/tests/test_demos.py:136`): run 3 times (1 passed each, 60.7 s, 63.6 s, 62.3 s) and once with the runner ignoring SIGINT (`bash -c` with `trap` set to ignore INT, as a background job): 1 passed. 4 of 4 green. The test waits on the demo's stdout line (`:154` `line.startswith(INTERRUPT_AFTER)`), not on time; `preexec_fn` resets SIGINT to default for the demo; a 600 s watchdog (`:148`) fails a stuck demo instead of hanging it; `grep sleep` finds none.

---

## Spec-Anchored Acceptance Criteria

Rows marked **(changed)** are the ACs touched by the three fix commits, re-derived this round. Other rows are carried from round 2 (their tests are unchanged, the full gate is green, and the mutants listed in the sensor section were re-run against HEAD); line numbers are those at HEAD.

### P1: Ordering

| Criterion | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| BH-01 generators | 48 / 300 / 3,000 rows, existing refs, six cookie names, 16-digit card, deterministic; planted ids 100/1500/2900 and emails 17/211 | `ordering/tests/test_franchises_sample.py:34,40,50-52`; `test_customers_sample.py:36,42,47,60-62`; `test_transactions_sample.py:42,52,58,63,67-70,76,86` (M12, A17 killed) | PASS |
| BH-02 franchises | `size` in {S,M,L,XL}, longitude in [-180,180], latitude in [-90,90], no PII | `ordering/tests/test_franchises.py:54-61,42,73` (unchanged) | PASS |
| BH-03 customers | pii+restricted on five fields, `marketing_opt_in` boolean required, quarantine ids 17 and 211 | `ordering/tests/test_customers.py:59,68-69,96-97,100,123`; A15 (`marketing_opt_in` required dropped) killed by the contract facet test | PASS |
| BH-04 transactions **(changed)** | `quantity >= 1`, `unit_price >= 0`, `total_price >= 0`; 2,997 published; ids 100/1500/2900 quarantined; no card number; `card_last4` pii | `ordering/tests/test_transactions.py:128` `assert minimums == {"quantity": 1, "unit_price": 0, "total_price": 0}` (each value read from the contract's `logicalTypeOptions.minimum`, `:124-127`); `:60,68-69,74,79,110,114-115,130` unchanged. S1 (0 -> -1) killed at `:128`; S1q (quantity 1 -> 0) killed by the 2,997 test; A12 (`left(card_number,4)`) killed | PASS (F6 closed) |
| BH-05 quality check | `total_price = quantity x unit_price`, run by `datacontract test` | `test_transactions.py:111-112,121,123` (unchanged) | PASS |

### P1: Catalog

| Criterion | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| BH-06 feed | 30 rows, supplier columns, 3 planted bad rows | `catalog/tests/test_ingredients_sample.py:38-39,47-50,78,93-94`; A16 (latitude 123.4 -> 93.4) killed | PASS |
| BH-07 ACL + ingredients | 27 published, 3 in ACL quarantine, no supplier vocabulary | `catalog/tests/test_ingredients.py:62,69,71,73-75,80,81,84-86,109`; A01 (matcha supplier approved) killed | PASS (G1, G2) |
| BH-08 recipe book | six cookies, code, name, USD price, recipe lines | `catalog/tests/test_products_sample.py:44,48-53,58,61-66` | PASS (G3) |
| BH-09 products v2 | PK pattern, `unit_price_cents` >= 1, `is_available` iff every ingredient has an approved supplier, recipe_lines | `catalog/tests/test_products.py:125-128` facets; `:49` only Tokyo Tidbits unavailable (A01, A02 killed); `:60` recipe_lines match the book (A03 killed) | PASS |
| BH-09 products v1 | `deprecated`, `superseded_by` -> v2, `unit_price` USD, same objects and availability | `test_products.py:94,96,100,112-117,131-137` (A02b, A03b killed by `test_v1_objects_otherwise_equal_v2s`) | PASS |

### P1: Recommendations

| Criterion | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| BH-10 product_affinity | `shared_customers` >= 1, `confidence` in [0,1], values recomputed, self-pairs absent, unknown product names ignored | `recommendations/tests/test_product_affinity.py:88-92,68,75-78,83,85` (M01 killed). The "unknown names ignored" clause is modelled at `:46` but the sample data holds only the six names; A13 shows the join type cannot change the result even for unknown names (equivalent, see sensor) | PASS |
| BH-11 next_cookie | basis, suggestion, score recomputed with ties; never a bought or unavailable product; no row without candidate | `recommendations/tests/test_next_cookie.py:112-116,83,84,92,98-100,106`; A07 (anti-join only for qty > 1), A08 (availability dropped), A09 (score 1.0), A20 (tie-break DESC) killed | PASS (G6) |
| BH-12 deprecation warning | printed by both products | `test_product_affinity.py:97`, `test_next_cookie.py:120` `DEPRECATION in run_result.stderr.splitlines()` | PASS |

### P1: Marketing

| Criterion | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| BH-13 campaign_audience | only opted-in customers with a next_cookie row, home franchise ties, v2 offer, pii on `first_name`, `email` | `marketing/tests/test_campaign_audience.py:61,68,84,94,106,126`; M06 (opt-in filter dropped), A14 (filter widened with `OR customer_id % 7 = 0`), A04 (pii flag on `first_name` removed, killed by the build) killed | PASS (G7) |
| BH-14 franchise_campaign_summary | one row per franchise, `audience_size` integer >= 0, top offer ties alphabetical, null iff size 0, no PII | `marketing/tests/test_franchise_campaign_summary.py:107-111,64,73,80,91,103`; M09, A05 (null top offer -> `'none'`), A06 (count distinct offers), A06b (tie-break DESC) killed | PASS |

### P1: One command / Taskfile

| Criterion | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| BH-15 `task up` | install, generators, nine products in the BH-15 order, exit 0 | `tests/test_mesh.py:186,187,241,248-249,262`; A19 (`setup` -> `uv sync`, which uninstalls the workspace members) killed by `test_task_up_from_clean_exits_0...` | PASS |
| BH-16 `sample`, `lint`, `breaking`, `test`, `demos`, `demo:<name>`, `clean` | each present with the pinned command | `tests/test_mesh.py:196-206,208-217,219-221,224-232,238`; `demos/tests/test_demos.py:65` | PASS |
| BH-17 import scan | only meshkit, stdlib, duckdb; no contract check | `tests/test_mesh.py:121` `scan(ROOT) == {}` | PASS (G8) |

### P1: Demos

| Criterion | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| BH-18 supplier-rename | fails before the transform naming `INGREDIENT`; published count unchanged; restores every file touched | `demos/tests/test_demos.py:92` `"missing ['INGREDIENT']" in proc.stdout`; `:93` `"...ingredient_sources still holds 27 rows"`; `:84-87` `porcelain() == tree`, `mesh_state() == built_mesh`, `external_state() == built_external` | PASS |
| BH-19 quarantine **(changed)** | baseline 3/2/3 with labels; the till writes enough `quantity = 0` rows to exceed `quarantine_threshold_pct` (5): run fails, published unchanged, new rows quarantined | `ordering/tests/test_transactions.py:121` `properties["quarantine_threshold_pct"] == 5` (reads the contract's customProperties, BH-19 value hard-coded); `test_demos.py:99-102` five labels, `"quarantine threshold"`, `"203 of 3000"`, `"still holds 2997 rows"`. N23 (5 -> 6) and N23b (5 -> 4) killed at `test_transactions.py:121`; M11 (5 -> 10) killed by the demo e2e | PASS (F5 closed) |
| BH-20 duplicate-key | names `transaction_id` and the duplicated value | `test_demos.py:108-109` | PASS |
| BH-21 upstream-break | (a) consumer fails naming v1.0.0 / products / product_name; (b) `breaking` fails listing the removed property | `test_demos.py:117` `"catalog.products v1.0.0 object products: column product_name is missing" in proc.stdout`; `:118` `"property-added-or-removed at schema.products.properties.product_name" in proc.stdout`; `:120` contract restored. The (b) exit code is asserted at meshkit level (`meshkit/tests/integration/test_versioning.py:66,91-97` `returncode == 1 and PRICE in run.stdout`); A10, A10b survive as redundant demo self-checks | PASS (G9) |
| BH-22 contract-v2 | breaking reported and allowed by the major, same six ids in both tables, warning only for Recommendations | `test_demos.py:174-178` `"unit_price -- allowed (major 1 → 2)"`, `"...both hold ['ck-001', ..., 'ck-006']"`, the two deprecation lines, `"marketing/campaign_audience: no deprecation warning"`. Data-level id equality is asserted at `catalog/tests/test_products.py:82` (A11b, v2 missing ck-006, killed); A11 and A11c survive as redundant demo self-checks | PASS |
| Demo contract: exit 0 only on the expected failure; restore on exit | | harness `demos/tests/test_harness.py:40,45,114,122,132`; M39, M40 killed | PASS |

### P2

| Criterion | Evidence | Result |
| --- | --- | --- |
| BH-23 domain tests | 9 product e2e files, 5 generator files, facet tests, mesh and demos suites; `task test` pinned (`test_mesh.py:224`) | PASS |
| BH-24 README commands, docs in `docs/*.md` | mechanical (no test layer, by the tasks.md Test Coverage Matrix: "Workspace config, Taskfile, docs: none"): README is one intro paragraph, prerequisites, six commands (`task up/test/demos/breaking/clean`, `task --list`), a docs index and the license; every named task (`up`, `test`, `demos`, `breaking`, `clean`, `lint`, `demo:<name>`) is in `task --list`; `docs/architecture.md` (177 lines), `contracts.md` (211), `demos.md` (176) exist | PASS |
| BH-25 AGPL-3.0 | `LICENSE:15-16` "GNU AFFERO GENERAL PUBLIC LICENSE / Version 3, 19 November 2007"; `meshkit/pyproject.toml:6` `license = "AGPL-3.0-only"` | PASS |

### Edge cases

| Edge case | Evidence | Result |
| --- | --- | --- |
| `run` before `sample` names the missing CSV or table | `catalog/tests/test_ingredients.py:117-119`; `ordering/tests/test_transactions_sample.py:113-115` (unchanged) | PASS |
| Demo interrupted (Ctrl-C) still restores **(changed)** | `demos/tests/test_demos.py:136-169`. Before: `:138` `till_zero_quantity_rows() == 3`. It runs `demos/quarantine.py` in its own process group, blocks until the demo prints `==> run ordering/transactions` (`:154`, the step after the till wrote 200 extra `quantity = 0` rows, so the till holds 203 zero rows), sends SIGINT to the group (`:161`), then asserts `returncode != 0` (`:163`), `"PASS" not in out` (`:164`), `"restore: rebuild the mesh" in out` (`:165`), **`till_zero_quantity_rows() == 3` (`:166`, "the restore rebuild did not run")**, `porcelain() == tree` (`:167`), `mesh_state() == built_mesh` (`:168`), `external_state() == built_external` (`:169`). Spec outcome "restore step SHALL still run" is therefore proved by state that the interrupted step changed. N24 (final `rebuild()` removed, the `restore:` line still printed) now fails with `AssertionError: ... did not run / assert 203 == 3`. `test_harness.py:132` covers `restoring` on `KeyboardInterrupt` | PASS (F4 closed) |
| Customer who bought every available cookie absent from `next_cookie` and `campaign_audience` | `test_next_cookie.py:106`; `test_campaign_audience.py:68` | PASS |
| Franchise with no audience present with size 0 | `test_franchise_campaign_summary.py:62-67,91` | PASS |

**Status**: 25/25 ACs and 4/4 edge cases match the spec outcome. No spec-anchored gap. Spec-precision gaps G1-G12 remain flagged (non-blocking, below).

---

## Discrimination Sensor

**Sensor depth**: expanded (45 distinct mutants against HEAD in the scratch copy). Method: mutate by exact-string replace (occurrence count recorded, needle must exist), `task clean && task sample run` when data, SQL or contracts changed (a failing build counts as killed by the build gate), run only the relevant tests with `pytest -x`, `git checkout -- .`, rebuild. Harness: `scratchpad/r3/drive.py`, results in `scratchpad/r3/mut_results.jsonl`. One invalid run (A20 right after A19 uninstalled the workspace from the scratch venv) was repaired with `uv sync --all-packages` and re-run; A06b's first needle was wrong and was re-run.

### (a) Round-2 survivors that were fixed, re-run against HEAD: 3/3 killed (5 mutants with their variants)

| # | Mutation | Killed by | Result |
| --- | --- | --- | --- |
| N23 | `transactions.v1.odcs.yaml` `quarantine_threshold_pct` 5 -> 6 | `test_transactions.py:121` | Killed (also N23b 5 -> 4) |
| N24 | `demos/quarantine.py`: remove the final `rebuild()` of the restore step | `test_demos.py:166` `assert 203 == 3` ("the restore rebuild did not run") | Killed (checked the assertion message, not only the exit) |
| S1 | `transactions.v1.odcs.yaml`: `minimum: 0` -> `-1` (unit_price, total_price) | `test_transactions.py:128` | Killed (also S1q `quantity` minimum 1 -> 0, killed by the 2,997 test) |

### (b) Earlier killed mutants re-run (10): 9 killed, 1 survives

| # | Mutation | Result |
| --- | --- | --- |
| M01 | `product_affinity.sql`: confidence over buyers of the paired cookie | Killed |
| M06 | `campaign_audience.sql`: opt-in filter dropped | Killed |
| M09 | `franchise_campaign_summary.sql`: `LEFT JOIN sizes` -> `JOIN` | Killed |
| M11 | `transactions.v1.odcs.yaml` threshold 5 -> 10 (demo e2e) | Killed |
| M12 | `transactions/generate_sample.py` planted 1500 -> 1501 | Killed |
| M17 | `products.v2/products.sql` `* 100` -> `* 10` | Killed |
| M24 | `ingredient_sources.sql` `'Y'` -> `'N'` | Killed |
| M39 | `_harness.expect_failure` accepts exit 0 | Killed |
| M40 | `_harness.restoring` skips the copy-back | Killed |
| M41 | `demos/quarantine.py`: drop the opening `rebuild()` | **Survived**: spec-ambiguous (G11: "runs from a freshly built mesh" is a precondition or the demo's first step); the interrupt test now deliberately starts from the fixture-built mesh |

The other round-2 mutants (M16, M20, M34, M35, M37, M38, M44-M48, ...) target tests that this range did not touch; they were not re-run.

### (c) Earlier design-only survivors re-run (4): all still survive

| # | Mutation | Result |
| --- | --- | --- |
| N11 | `customers.v1.odcs.yaml` threshold 5 -> 10 (`ordering/tests`, 43 passed) | Survived: design.md value, not stated by the spec (G12) |
| N20 | `supplier_feed.acl.odcs.yaml` threshold 20 -> 30 | Survived: design.md value (G12) |
| N21 | `ingredients.v1.odcs.yaml` threshold 10 -> 20 | Survived: design.md value (G12) |
| N22 | `franchises.v1.odcs.yaml` threshold 10 -> 20 | Survived: design.md value (G12) |

### (d) New mutants (26): 20 killed, 6 survived

| # | File | Mutation (spec text it targets) | Result |
| --- | --- | --- | --- |
| A01 | `catalog/ingredients/generate_sample.py` | matcha's only supplier `APPROVED` N -> Y (BH-06/09, Tokyo Tidbits unavailable) | Killed |
| A02 | `products.v2/products.sql` | `is_available` ignores supplier approval (BH-09) | Killed |
| A02b | `products.v1/products.sql` | same on v1 | Killed |
| A03 | `products.v2/recipe_lines.sql` | drop the matcha recipe line (BH-09 recipe_lines) | Killed |
| A03b | `products.v1/recipe_lines.sql` | drop cookie `ck-001` recipe lines | Killed |
| A04 | `campaign_audience.v1.odcs.yaml` | `first_name` loses `pii: true` (BH-13) | Killed (build gate: MK-28 refuses the propagation) |
| A05 | `franchise_campaign_summary.sql` | null top offer -> `'none'` (BH-14 null iff size 0) | Killed |
| A06 | same | `audience_size` counts distinct offers (BH-14) | Killed |
| A06b | same | top-offer tie-break `offer_product_name DESC` (BH-14 alphabetical) | Killed |
| A07 | `next_cookie.sql` | anti-join only against products bought with qty > 1 (BH-11 never suggest a bought product) | Killed |
| A08 | `next_cookie.sql` | candidates no longer filtered by `is_available` (BH-11) | Killed |
| A09 | `next_cookie.sql` | `score` = 1.0 instead of the confidence (BH-11) | Killed |
| A20 | `next_cookie.sql` | suggestion tie-break `product_id DESC` (BH-11) | Killed |
| A10 | `demos/upstream_break.py` | (b) half no longer asserts exit code 1 (BH-21b) | **Survived**, redundant self-check |
| A10b | `demos/upstream_break.py` | (b) half no longer asserts `NOT allowed` in stdout | **Survived**, redundant self-check |
| A11 | `demos/contract_v2.py` | id-set comparison reads `products` twice instead of `products` and `products_v2` (BH-22) | **Survived**, redundant self-check |
| A11b | `products.v2/products.sql` | v2 drops `ck-006` (BH-22 same ids) | Killed (`test_products.py`) |
| A11c | `demos/contract_v2.py` | Marketing "no deprecation warning" check removed (BH-22) | **Survived**, redundant self-check |
| A12 | `transactions.sql` | `left(card_number, 4)` for `card_last4` (BH-04) | Killed |
| A13 | `product_affinity.sql` | `JOIN products` -> `LEFT JOIN products` (BH-10 unknown product names ignored) | **Survived**, equivalent |
| A14 | `campaign_audience.sql` | opt-in filter widened with `OR customer_id % 7 = 0` (BH-13) | Killed |
| A15 | `customers.v1.odcs.yaml` | `marketing_opt_in` no longer `required` (BH-03) | Killed |
| A16 | `ingredients/generate_sample.py` | planted `LATITUDE` 123.4 -> 93.4 (BH-06) | Killed |
| A17 | `customers/generate_sample.py` | planted malformed email at 211 -> 212 (BH-01/03) | Killed |
| A18 | `README.md` | `task breaking` -> `task brekaing` (BH-24 command list) | **Survived**, by design |
| A19 | `Taskfile.yml` | `setup`: `uv sync --all-packages` -> `uv sync` (BH-15 "install the workspace") | Killed (`test_task_up_from_clean...`: the plain `uv sync` uninstalls meshkit) |

### Survivors, classified (11)

| # | Class | Reason |
| --- | --- | --- |
| M41 | spec-ambiguous | G11. Whether the opening rebuild is a precondition or the demo's first step is not defined; the guarantee that matters (restore at exit) is pinned by N24/M16/M39/M40. Accepted. |
| N11, N20, N21, N22 | design-only threshold | These values exist only in design.md and `docs/contracts.md`; spec.md states only the transactions threshold (5, BH-19), now pinned (N23). G12. Accepted. |
| A18 | design-only (no test layer by the confirmed Test Coverage Matrix: docs "none, build gate only") | BH-24 is verified mechanically above (every README command is in `task --list`, reference material is in `docs/`). Accepted. |
| A10 | redundant self-check | The versioning CLI's exit 1 on a breaking change that keeps its major is asserted in meshkit (`meshkit/tests/integration/test_versioning.py:66,91-97`); the demo e2e additionally asserts the removed property in stdout (`test_demos.py:118`). A regression in the product is caught; only the demo's own redundant assertion is unproven (same class as round-2 N13, N14). |
| A10b | redundant self-check | `NOT allowed` is a meshkit output string, not a spec outcome; the spec outcome (the removed property listed) is asserted at `test_demos.py:118`. |
| A11 | redundant self-check | The spec outcome (v1 and v2 hold the same product_ids) is asserted on the published tables at `test_products.py:82` (A11b killed); the demo's comparison would fail with it. |
| A11c | redundant self-check | Marketing's missing warning is asserted at `test_campaign_audience.py:106` (`"deprecated" not in run_result.stderr`) and in the demo output at `test_demos.py:178`. |
| A13 | equivalent | Verified with DuckDB on a table holding unknown product names ("Mystery") for three customers: identical output with and without `LEFT JOIN` (rows with a NULL product_id never satisfy `a.product_id <> b.product_id` nor `buyer_counts.product_id = pairs.product_id`). |
| N05, N05b, N13, N14, S6 | equivalent / redundant (round 2) | Unchanged in this range (no production or test change touches them); not re-run. |

**Totals**: 45 distinct mutants (15 in (a)+(b), 4 in (c), 26 in (d)); **34 killed (14 + 0 + 20), 11 survived (1 + 4 + 6)**. Survivor classes: 1 spec-ambiguous, 5 design-only/by-design, 4 redundant self-checks, 1 equivalent, **0 spec-anchored**. Round-2 spec-anchored survivors N23, N24, S1: 0 of 3 survive.

---

## Code Quality

| Principle | Status |
| --- | --- |
| Minimum code / surgical changes | PASS (fix commits touch two test files; no production file) |
| No scope creep | PASS |
| Matches patterns | PASS (the two new facet tests follow the `yaml.safe_load` + hard-coded spec value style of the existing contract tests) |
| Spec-anchored outcome check | PASS (BH-04 minimums, BH-19 threshold and the Ctrl-C restore compare against the spec's own values) |
| Per-layer Coverage Expectation | PASS |
| Every test maps to a spec AC or edge case | PASS (`till_zero_quantity_rows` serves BH-04/the Ctrl-C edge case) |
| Test independence | PASS (e2e tests share `warehouse/` and `external/`; documented as not parallel-safe) |
| Documented guidelines | none in `bakemesh/`, strong defaults applied |

---

## Spec-Precision Gaps (flagged, not silently passed; non-blocking)

| # | Spec item | Gap | How the implementation/tests resolve it |
| --- | --- | --- | --- |
| G1 | BH-07 | Supplier column names vs the spec's own `supplier_id`/`supplier_name` published names (case-insensitive overlap) | Tests compare the published column set to the upstream vocabulary case-sensitively |
| G2 | BH-07, BH-19 | Quarantine rule label format not specified | Labels `INGREDIENT not_null`, `LATITUDE <=`, `CONTINENT pattern`, `email pattern`, `quantity >=` come from meshkit |
| G3 | BH-08 | `recipe_book.cookies` / `recipe_lines` column names not specified | Tests read `code, name, price_usd` / `cookie_code, ingredient_name` |
| G4 | BH-01 | `till.*` column vocabulary not specified | Tests read the generators' column names |
| G5 | BH-01/03 | Opt-in ratio ("~60%") has no tolerance | Test accepts a band |
| G6 | BH-11 | Customer scope (published vs source customers) and quantity measure (sum vs count) not defined | Published transactions, sum of `quantity` |
| G7 | BH-13 | Home-franchise transaction scope (published vs all) not defined | Published transactions |
| G8 | BH-17 | "rule logic" undefined | Scanner heuristics in `tests/test_mesh.py:40-76` |
| G9 | BH-21(b), BH-22 | Which tool runs `breaking` not named | `python -m meshkit.versioning --before --after` |
| G10 | Success criteria | "git status is clean" absolute or before/after; whether ignored files count | Before/after on `git status --porcelain`, plus content hashes of `external/` and row counts of `warehouse/` |
| G11 | BH-18..22 preamble | "runs from a freshly built mesh" precondition or first step | Each demo rebuilds first (M41 survives, accepted) |
| G12 | BH-03, BH-07, BH-02, BH-09 | Only the transactions threshold (5) is stated in the spec; other thresholds exist only in design.md | Transactions pinned (N23 killed); the others accepted as design-level values (N11, N20-N22) |

---

## Requirement Traceability Update

| Requirement | Previous | New |
| --- | --- | --- |
| BH-01..BH-25 | Verified on outcome; BH-04, BH-19 and the Ctrl-C edge case pending F4-F6 | Verified; F4, F5, F6 closed |

## Summary

**Overall**: PASS (round 3 of 3; no fix tasks)

**Spec-anchored check**: 25/25 ACs and 4/4 edge cases match the spec-defined outcome; 12 spec-precision gaps (G1-G12) flagged, non-blocking
**Sensor**: 45 mutants, 34 killed, 11 survived (0 spec-anchored; 1 spec-ambiguous, 5 design-only/by-design, 4 redundant self-checks, 1 equivalent); N23, N24, S1 killed
**Gate**: 433 passed, 0 failed; `task lint` (22 banners), `task demos` (5 PASS) green; Ctrl-C test 4/4 green including a SIGINT-ignoring runner; `git status` clean apart from this report and lessons

**What works**: the three round-2 gaps are closed with spec-valued, state-based assertions; the interrupt test proves the restore rebuild ran; 26 fresh mutants aimed at explicit spec outcomes (planted-defect rules, matcha-only-supplier, recipe_lines, opt-in filter, top-offer tie-break and null rule, never-suggest-bought, availability, score, card_last4, id-set equality, setup) were killed except for demo-internal redundancies and one provably equivalent mutant.

**Issues found**: none blocking. Accepted: demo self-checks A10, A10b, A11, A11c are pinned at product or meshkit level but not independently by the demo e2e; design-only thresholds (G12); README has no test by design.

**Next steps**: none required. Optional hardening outside the verdict: state the non-transactions thresholds in spec.md (G12) and settle G11.
