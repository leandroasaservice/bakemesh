# meshkit Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Spec**: `.specs/features/meshkit/spec.md`
**Design**: `.specs/features/meshkit/design.md`
**Status**: Approved — not started (Execute runs in the standalone `bakemesh` repository)

All paths below are relative to the `bakemesh/` root. Code under `meshkit/src/meshkit/`, tests under `meshkit/tests/{unit,integration,e2e}/`.

---

## Test Coverage Matrix

> Generated from project guidelines and spec — confirm before Execute. Guidelines found: none in `bakemesh/` (new project) — strong defaults applied. Framework fixed by the specs: pytest (`meshkit/spec.md` Success Criteria, `bakehouse-mesh/spec.md` BH-23).

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| --- | --- | --- | --- | --- |
| Pure modules (`errors`, `layout`, `types`, `contract`, `rules` labels, `policies`) | unit | All branches; 1:1 to spec ACs; every listed edge case | `meshkit/tests/unit/test_<module>.py` | `uv run pytest meshkit/tests/unit -q` |
| DuckDB / datacontract-cli modules (`rules` SQL, `lint`, `quarantine`, `gate`, `audit`, `publish`, `runlog`, `inputs`, `acl`, `versioning`) | integration | Every AC the module owns: happy + each failure path, against a real DuckDB file in `tmp_path` and real datacontract-cli | `meshkit/tests/integration/test_<module>.py` | `uv run pytest meshkit/tests/integration -q` |
| Orchestration (`product.run_product`) | e2e | Fixture mini-mesh (producer, consumer, ACL) in `tmp_path`: happy path + every spec edge case + MK-14 on each failure kind | `meshkit/tests/e2e/test_run_product.py` | `uv run pytest meshkit/tests/e2e -q` |
| Packaging (`pyproject.toml`, `__init__` re-exports) | none | build gate only | — | `uv sync --all-packages` |

## Parallelism Assessment

> Generated from design — confirm before Execute.

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --- | --- | --- | --- |
| unit | Yes | Pure functions; YAML fixtures built in `tmp_path` | design: pure modules take paths/objects |
| integration | Yes | One DuckDB file per test in `tmp_path`; no shared warehouse | design: every module takes a connection or path |
| e2e | Yes | Fixture mesh root copied into `tmp_path` per test; git repos created per test | design: mesh root = `product_dir.parents[1]` |

No `[P]` flags are used anyway: every task edits code another task in the same phase imports, and Execute runs sequentially.

## Gate Check Commands

> Generated from design — confirm before Execute.

| Gate Level | When to Use | Command |
| --- | --- | --- |
| Quick | Tasks with unit tests only | `uv run pytest meshkit/tests/unit -q` |
| Full | Tasks with integration or e2e tests | `uv run pytest meshkit/tests -q` |
| Build | Packaging tasks and end of each phase | `uv sync --all-packages && uv run pytest meshkit/tests -q` |

---

## Execution Plan

```text
Phase 1 Foundation:      T1 → T2 → T3 → T4 → T5
Phase 2 Rules & policy:  T5 → T6 → T7 → T8 → T9
Phase 3 Data plane:      T9 → T10 → T11 → T12 → T13 → T14
Phase 4 Inputs:          T14 → T15 → T16 → T17
Phase 5 Orchestration:   T17 → T18 → T19 → T20
```

Five phases → at Execute, offer one sub-agent worker per phase (skill rule: >3 phases).

---

## Task Breakdown

### T1: Workspace and package skeleton

**What**: Virtual uv workspace root, `meshkit` package skeleton, AGPL license, gitignore.
**Where**: `pyproject.toml`, `meshkit/pyproject.toml`, `meshkit/src/meshkit/__init__.py`, `LICENSE`, `.gitignore`
**Depends on**: None
**Reuses**: dataproduct-sdk `pyproject.toml` (license field, pins); probe workspace layout in design
**Requirement**: BH-25 (license); infrastructure for all MK-xx

**Done when**:

- [x] Root `pyproject.toml`: `[tool.uv] package = false`, `[tool.uv.workspace] members = ["meshkit"]`, dev group `pytest>=8`
- [x] `meshkit/pyproject.toml`: name `meshkit`, version `0.1.0`, `requires-python = ">=3.12"`, `license = "AGPL-3.0-only"`, deps `datacontract-cli[duckdb]>=1.2.2,<1.3`, `pyyaml>=6`, hatchling backend
- [x] `LICENSE` = full AGPL-3.0 text with a bakemesh header; `.gitignore` lists `warehouse/ external/ .venv/ __pycache__/ .pytest_cache/`
- [x] Gate check passes: `uv sync --all-packages && uv run python -c "import meshkit"`

**Tests**: none
**Gate**: build
**Status**: Done
**Commit**: `build(meshkit): add the uv workspace and the meshkit package skeleton.`

---

### T2: `errors.GuaranteeBroken`

**What**: The single failure type and its one-line rendering.
**Where**: `meshkit/src/meshkit/errors.py`
**Depends on**: T1
**Requirement**: MK-14

**Done when**:

- [x] `str(GuaranteeBroken(...))` = `"<product>.<port> [<contract>] broke <guarantee>: <detail>"`, omitting absent parts cleanly
- [x] Gate check passes: `uv run pytest meshkit/tests/unit -q`
- [x] Test count: ≥3 tests pass

**Tests**: unit
**Gate**: quick
**Status**: Done
**Commit**: `feat(meshkit): add GuaranteeBroken, the one failure every guarantee raises.`

---

### T3: `layout.Product`

**What**: Product discovery from its folder (root, domain, name, sorted contracts, transform paths, root-relative resolve).
**Where**: `meshkit/src/meshkit/layout.py`
**Depends on**: T2
**Requirement**: MK-02 (path rule), MK-19 (root-relative paths)

**Done when**:

- [x] `transform_path(contracts/products.v2.odcs.yaml, "products")` → `transform/products.v2/products.sql`
- [x] Contracts sorted by file name; `root = dir.parents[1]`; `domain = dir.parent.name`
- [x] Gate check passes: `uv run pytest meshkit/tests/unit -q`
- [x] Test count: ≥4 tests pass

**Tests**: unit
**Gate**: quick
**Status**: Done
**Commit**: `feat(meshkit): locate a product's contracts and transforms from its folder.`

---

### T4: `types` families and casts

**What**: logicalType → DuckDB family table, `family_of`, `conforms`, `cast_type`.
**Where**: `meshkit/src/meshkit/types.py`
**Depends on**: T3
**Requirement**: MK-04, MK-15, MK-20

**Done when**:

- [x] Every row of the MK-04 table has a passing and a failing case; `DECIMAL(10,2)` → number family; `physicalType` wins in `cast_type`
- [x] Gate check passes: `uv run pytest meshkit/tests/unit -q`
- [x] Test count: ≥8 tests pass

**Tests**: unit
**Gate**: quick
**Status**: Done
**Commit**: `feat(meshkit): map ODCS logical types to DuckDB type families.`

---

### T5: `contract.Contract`

**What**: Load ODCS via datacontract-cli's model and expose id, version, major, status, domain, is_acl, server, objects, custom properties, inputs, threshold, pii.
**Where**: `meshkit/src/meshkit/contract.py`
**Depends on**: T4
**Requirement**: MK-11 (threshold default 100), MK-15 (is_acl), MK-19 (inputs), MK-23 (pii), MK-25 (superseded_by)

**Done when**:

- [x] Fixture contracts cover: duckdb vs CSV server, absent threshold → 100, inputs list parsed, `pii` read per property, two servers → `GuaranteeBroken("placement")`
- [x] Gate check passes: `uv run pytest meshkit/tests/unit -q`
- [x] Test count: ≥8 tests pass

**Tests**: unit
**Gate**: quick
**Status**: Done
**Commit**: `feat(meshkit): load ODCS contracts with datacontract-cli's model.`

---

### T6: `rules` — mapping and SQL

**What**: Row and dataset rules from a schema object, labels and reasons, `predicate_sql`, `flag_sql`, `reason_sql`.
**Where**: `meshkit/src/meshkit/rules.py`
**Depends on**: T5
**Reuses**: dataproduct-sdk `contract/rules.py` table and templates
**Requirement**: MK-07, MK-08 (earliest-rule label), MK-09, MK-10 (rule extraction)

**Done when**:

- [x] Unit: each facet maps to the right op and bucket; composite PK ordered by `primaryKeyPosition`; labels/reasons match the spec examples
- [x] Integration: `flag_sql` evaluated in DuckDB returns the first violated rule in property order; null under min/max/pattern is flagged (MK-09); a clean row is NULL
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥12 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): compile contract constraints to DuckDB row and dataset rules.`

---

### T7: `policies` — governance checks

**What**: `ownership`, `placement`, `classification`, `pii_restricted`, `primary_key`, `transforms_exist`, `unique_input_names`, `enforce`.
**Where**: `meshkit/src/meshkit/policies.py`
**Depends on**: T6
**Requirement**: MK-02, MK-05, MK-21, MK-22, MK-23; edge case "same input name twice"

**Done when**:

- [x] One failing fixture per policy, each message naming contract and property; `enforce` reports all violations in one `GuaranteeBroken`
- [x] Gate check passes: `uv run pytest meshkit/tests/unit -q`
- [x] Test count: ≥10 tests pass

**Tests**: unit
**Gate**: quick
**Status**: Done
**Commit**: `feat(meshkit): enforce ownership, placement, classification and PII declarations.`

---

### T8: `policies.pii_propagation`

**What**: Name-based PII propagation check across input and output contracts.
**Where**: `meshkit/src/meshkit/policies.py` (modify)
**Depends on**: T7
**Requirement**: MK-28

**Done when**:

- [x] Republished PII column without `pii: true` → violation naming both contracts and the column; declared → passes; renamed column → passes (documented limitation)
- [x] Gate check passes: `uv run pytest meshkit/tests/unit -q`
- [x] Test count: ≥3 new tests pass

**Tests**: unit
**Gate**: quick
**Status**: Done
**Commit**: `feat(meshkit): refuse a republished PII column that drops its pii flag.`

---

### T9: `lint.lint_all`

**What**: `datacontract lint` on every contract; collect failures into one `GuaranteeBroken`.
**Where**: `meshkit/src/meshkit/lint.py`
**Depends on**: T8
**Requirement**: MK-01

**Done when**:

- [x] Valid contract passes; invalid ODCS (e.g. missing `apiVersion`) fails naming file and lint check
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥2 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): lint every contract with datacontract-cli before a run.`

---

### T10: `quarantine.append`

**What**: The quarantine envelope table with PII hashing.
**Where**: `meshkit/src/meshkit/quarantine.py`
**Depends on**: T9
**Requirement**: MK-08, MK-24

**Done when**:

- [x] Table created on first use with the five envelope columns; one `audit_ts` per run; payload JSON holds every contract column; a `pii` value is its SHA-256 hex (64 chars), a null pii stays null
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥4 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): write quarantined rows to an envelope that hashes PII.`

---

### T11: `gate.build_and_stage`

**What**: Run the transform SQL, check conformance, flag, quarantine, breaker, completeness, dataset rules, stage clean rows.
**Where**: `meshkit/src/meshkit/gate.py`
**Depends on**: T10
**Reuses**: dataproduct-sdk `quality/wap.py` ordering (quarantine before breaker and dataset audit)
**Requirement**: MK-03, MK-04, MK-07, MK-09, MK-10, MK-11, MK-12; edge cases: empty result, SQL error

**Done when**:

- [x] Missing/extra column and wrong family each fail before staging with the spec's message parts
- [x] Bad rows quarantined, clean rows staged in `<schema>__staging`; over threshold → fails with quarantine rows kept; duplicate unique / composite PK → fails naming columns and one value; empty result stages an empty table; SQL error quotes the file
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥11 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): build, gate and stage each output port of a contract.`

---

### T12: `audit.staged`

**What**: `datacontract test` against the staging schema through an in-memory contract copy.
**Where**: `meshkit/src/meshkit/audit.py`
**Depends on**: T11
**Requirement**: MK-13

**Done when**:

- [x] Clean staged rows pass; a failing ODCS `quality` SQL check fails naming the check and reason; the test proves the audit reads staging, not the published schema
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥3 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): audit staged rows with datacontract test before publishing.`

---

### T13: `publish.swap` and `publish.discard`

**What**: Atomic replacement of a contract's published tables; staging cleanup.
**Where**: `meshkit/src/meshkit/publish.py`
**Depends on**: T12
**Requirement**: MK-06, MK-14 (published unchanged on failure)

**Done when**:

- [x] All objects of a contract swap together; an injected failure mid-swap leaves every old table intact; staging dropped after swap and by `discard`
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥3 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): publish a contract's tables in one transaction.`

---

### T14: `runlog`

**What**: `ops.runs` records, per-port summary lines, `warn`.
**Where**: `meshkit/src/meshkit/runlog.py`
**Depends on**: T13
**Requirement**: MK-29, MK-30

**Done when**:

- [x] One row per port with all twelve columns for success and failure; summary lines match the spec's two formats; warnings go to stderr with the `meshkit: warning:` prefix
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥4 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): record every run in ops.runs and print a summary.`

---

### T15: `inputs.bind`

**What**: Contract-bound upstream views: attach read-only or same-file read, conformance, status handling.
**Where**: `meshkit/src/meshkit/inputs.py`
**Depends on**: T14
**Reuses**: dataproduct-sdk `contract/input_conformance.py` (no input quarantine)
**Requirement**: MK-19, MK-20, MK-25, MK-26, MK-27

**Done when**:

- [x] View exposes exactly the contract columns in order (an extra upstream column is unreachable); missing table/column/wrong family fails naming upstream id, version, object, column; `deprecated` warns with `superseded_by`; `retired` fails; same-domain input works without attach; two inputs from one upstream file attach once
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥8 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): read upstream products only through their contracts.`

---

### T16: Freshness warning

**What**: Warn when an upstream's last published run is older than its declared `frequency`.
**Where**: `meshkit/src/meshkit/inputs.py` (modify)
**Depends on**: T15
**Requirement**: MK-33

**Done when**:

- [x] Stale upstream → one warning naming upstream and age; fresh, no SLA, or no `ops.runs` → silent; never fails the run
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥3 new tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): warn when an upstream is staler than its contract promises.`

---

### T17: `acl.bind`

**What**: External CSV through an ACL contract: header check, typed projection, cast-failure and rule quarantine, breaker, clean view.
**Where**: `meshkit/src/meshkit/acl.py`
**Depends on**: T16
**Requirement**: MK-15, MK-16, MK-17, MK-18, MK-24 (ACL path)

**Done when**:

- [x] Missing file and missing header column fail before any transform (expected vs found listed); extra column warns; non-castable value and rule violation land in `ops.acl__<name>__quarantine`; over threshold fails; the view holds typed clean rows only
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥7 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): guard external CSV feeds with an anti-corruption layer.`

---

### T18: `product.run_product`

**What**: The orchestrated pipeline and exit code; `meshkit.run_product` re-export.
**Where**: `meshkit/src/meshkit/product.py`, `meshkit/src/meshkit/__init__.py`
**Depends on**: T17
**Requirement**: MK-01..MK-30 end to end; MK-14; edge cases: two contracts staged-then-published in order, earlier contract stays published when a later one fails; DuckDB lock held → `storage` message

**Done when**:

- [x] Fixture mini-mesh in `tmp_path` (ACL producer → contract consumer, plus a two-contract product): happy run exits 0 and publishes; one e2e test per failure kind asserts exit 1, the one-line message, unchanged published tables and a `failed` row in `ops.runs`
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥10 tests pass

**Tests**: e2e
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): run a product end to end through every contract guarantee.`

---

### T19: `versioning.check` and `main --before/--after`

**What**: Breaking-change report between two contract files and the module entry point.
**Where**: `meshkit/src/meshkit/versioning.py` (run as `python -m meshkit.versioning`)
**Depends on**: T18
**Requirement**: MK-31

**Done when**:

- [x] Removed property + same major → exit 1 listing it; same change + major bump → exit 0 printing entries marked `allowed (major 1 → 2)`; additive change → exit 0
- [x] Gate check passes: `uv run pytest meshkit/tests -q`
- [x] Test count: ≥3 tests pass

**Tests**: integration
**Gate**: full
**Status**: Done
**Commit**: `feat(meshkit): fail a breaking contract change that keeps its major version.`

---

### T20: `versioning.check_mesh --ref`

**What**: Compare every contract with its copy at a git ref.
**Where**: `meshkit/src/meshkit/versioning.py` (modify)
**Depends on**: T19
**Requirement**: MK-32

**Done when**:

- [ ] In a temp git repo: an in-place breaking edit fails; a file absent at the ref passes as new; `--ref` overrides `main`
- [ ] Gate check passes: `uv sync --all-packages && uv run pytest meshkit/tests -q`
- [ ] Test count: ≥3 tests pass

**Tests**: integration
**Gate**: build
**Commit**: `feat(meshkit): check every mesh contract against a git ref.`

---

## Parallel Execution Map

```text
Phase 1: T1 ──→ T2 ──→ T3 ──→ T4 ──→ T5
Phase 2: T6 ──→ T7 ──→ T8 ──→ T9
Phase 3: T10 ──→ T11 ──→ T12 ──→ T13 ──→ T14
Phase 4: T15 ──→ T16 ──→ T17
Phase 5: T18 ──→ T19 ──→ T20
```

All sequential: each task builds on the module before it, so there are no `[P]` tasks.

---

## Task Granularity Check

| Task | Scope | Status |
| --- | --- | --- |
| T1 | Workspace config files (one concern: packaging) | ✅ cohesive |
| T2–T5, T9–T14, T17, T19 | One module each | ✅ Granular |
| T6 | One module (mapping + its SQL compilation) | ✅ cohesive |
| T7 | One module, seven small sibling checks | ⚠️ OK, cohesive |
| T8, T16, T20 | One function added to an existing module | ✅ Granular |
| T15 | One function (`bind`) | ✅ Granular |
| T18 | One function + one re-export line | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | start | ✅ |
| T2 | T1 | T1 → T2 | ✅ |
| T3 | T2 | T2 → T3 | ✅ |
| T4 | T3 | T3 → T4 | ✅ |
| T5 | T4 | T4 → T5 | ✅ |
| T6 | T5 | T5 → T6 (phase boundary) | ✅ |
| T7 | T6 | T6 → T7 | ✅ |
| T8 | T7 | T7 → T8 | ✅ |
| T9 | T8 | T8 → T9 | ✅ |
| T10 | T9 | T9 → T10 (phase boundary) | ✅ |
| T11 | T10 | T10 → T11 | ✅ |
| T12 | T11 | T11 → T12 | ✅ |
| T13 | T12 | T12 → T13 | ✅ |
| T14 | T13 | T13 → T14 | ✅ |
| T15 | T14 | T14 → T15 (phase boundary) | ✅ |
| T16 | T15 | T15 → T16 | ✅ |
| T17 | T16 | T16 → T17 | ✅ |
| T18 | T17 | T17 → T18 (phase boundary) | ✅ |
| T19 | T18 | T18 → T19 | ✅ |
| T20 | T19 | T19 → T20 | ✅ |

## Test Co-location Validation

| Task | Code Layer | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1 | Packaging | none | none | ✅ OK |
| T2, T3, T4, T5, T7, T8 | Pure modules | unit | unit | ✅ OK |
| T6 | `rules` SQL (DuckDB) + pure labels | integration (highest) | integration | ✅ OK |
| T9–T17, T19, T20 | DuckDB / datacontract-cli modules | integration | integration | ✅ OK |
| T18 | Orchestration | e2e | e2e | ✅ OK |

## Requirement Coverage

| Requirement | Task(s) |
| --- | --- |
| MK-01 | T9, T18 |
| MK-02 | T3, T7 |
| MK-03, MK-04 | T4, T11 |
| MK-05 | T7 |
| MK-06 | T13 |
| MK-07, MK-08, MK-09 | T6, T10, T11 |
| MK-10, MK-11, MK-12 | T11 |
| MK-13 | T12 |
| MK-14 | T2, T13, T18 |
| MK-15..MK-18 | T5, T17 |
| MK-19, MK-20 | T15 |
| MK-21..MK-23 | T7 |
| MK-24 | T10, T17 |
| MK-25..MK-27 | T15 |
| MK-28 | T8 |
| MK-29, MK-30 | T14 |
| MK-31 | T19 |
| MK-32 | T20 |
| MK-33 | T16 |

**Coverage:** 33 total, 33 mapped to tasks, 0 unmapped.
