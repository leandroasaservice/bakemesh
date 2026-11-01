# meshkit internals: maintaining

What a change to meshkit must preserve, what it relies on in datacontract-cli, how to make the common
changes, and how the tests are organised. Part of the [maintainer docs](README.md).

## Contents

- [Invariants](#invariants)
- [What meshkit relies on in datacontract-cli and DuckDB](#what-meshkit-relies-on-in-datacontract-cli-and-duckdb)
- [Public surface](#public-surface)
- [Making common changes](#making-common-changes)
- [Tests](#tests)
- [Known limitations](#known-limitations)

## Invariants

A change must keep all of these. The last column names where a test would catch a regression.

|   # | Invariant                                                                                                                              | Kept by                                                                                                                                          | Tested in                                                                                                                               |
| --: | -------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------- |
|   1 | Published tables change only inside `publish.swap`'s transaction; a failed run leaves them unchanged                                   | `publish.swap`; no other code writes `<schema>`                                                                                                  | `integration/test_publish.py`, `e2e/test_run_product.py`                                                                                |
|   2 | No data is read before lint and policies pass                                                                                          | `_Run.execute` order: `lint_all`, `enforce`, then `connect`                                                                                      | `e2e/test_run_product.py` (`test_a_lint_failure_stops_before_any_data_is_read` and its siblings)                                        |
|   3 | No meshkit connection is open while `audit.staged` runs                                                                                | `_Run.execute` closes before the audit loop                                                                                                      | `integration/test_audit.py`, e2e                                                                                                        |
|   4 | Contracts are published in file-name order                                                                                             | `Product.contracts` is sorted                                                                                                                    | `unit/test_layout.py`, e2e                                                                                                              |
|   5 | Every input row is published or quarantined: `clean + quarantined == input`                                                            | `gate` completeness check                                                                                                                        | `integration/test_gate.py`                                                                                                              |
|   6 | Dataset rules see only clean, non-null rows                                                                                            | `gate` step 5 filters `_rule IS NULL` and `IS NOT NULL`                                                                                          | `integration/test_gate.py`                                                                                                              |
|   7 | Quarantined rows are kept even when the run fails                                                                                      | `quarantine.append` commits before the breaker is checked                                                                                        | `integration/test_gate.py`, `integration/test_acl.py`                                                                                   |
|   8 | A `restricted` column reaches another domain's input view only as its SHA-256 digest, unless the upstream's `roles` grant the consumer | `inputs._bind_one`                                                                                                                               | `integration/test_inputs.py`, `e2e/test_run_product.py`                                                                                 |
|   9 | Every expected failure is a `GuaranteeBroken`; every run with an openable database writes `ops.runs`                                   | raise conventions, `_Run.fail`                                                                                                                   | e2e (each failure kind)                                                                                                                 |
|  10 | Loaded `Contract`s are never mutated                                                                                                   | `audit.staged` deep-copies                                                                                                                       | `integration/test_audit.py`                                                                                                             |
|  11 | An input view exposes only the upstream contract's declared columns                                                                    | `inputs._bind_one` selects declared properties                                                                                                   | `integration/test_inputs.py`                                                                                                            |
|  12 | A row is labelled with its first violated rule, in contract order                                                                      | `rules.row_rules` order, single `CASE`                                                                                                           | `unit/test_rules.py`, `integration/test_rules.py`                                                                                       |
|  13 | A transform reads only its declared inputs and its domain's operational schemas, and no file                                           | `sandbox` (the temporary file and its connection with external access off) and `gate` step 1, which runs every transform through `Sandbox.build` | `integration/test_sandbox.py`, `e2e/test_run_product.py` (`test_a_transform_that_bypasses_its_input_ports_fails_and_publishes_nothing`) |

## What meshkit relies on in datacontract-cli and DuckDB

`pyproject.toml` pins `datacontract-cli[duckdb]>=1.2.2,<1.3`, and DuckDB comes with it (`>=1.5,<1.6`).
These behaviours were checked against those versions, and the code depends on them. Check each one
again before raising a pin.

| Behaviour                                                                                                                                                                                               | Where meshkit depends on it                                                                     | Check by                                                                          |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `test` on a `type: duckdb` server opens the database file itself, read-only                                                                                                                             | `_Run.execute` closes its connection before `audit.staged`                                      | `integration/test_audit.py`                                                       |
| DuckDB refuses a second same-process open of a file with a different configuration                                                                                                                      | same                                                                                            | same                                                                              |
| DuckDB refuses to `ATTACH` a file already open in the process                                                                                                                                           | `inputs._catalog` reuses an existing catalog                                                    | `integration/test_inputs.py` (`test_a_same_domain_input_reads_without_attaching`) |
| `test` resolves a relative `database` against the current directory                                                                                                                                     | `audit.staged` writes an absolute path into the copy                                            | run the audit from another directory                                              |
| `test` and `lint` report engine problems as `error`, not `failed`                                                                                                                                       | `_FAILED` includes both                                                                         | `integration/test_audit.py` (no database file)                                    |
| `test` names a SQL quality check by its `description`                                                                                                                                                   | failure messages; demos                                                                         | `integration/test_audit.py`                                                       |
| `lint` accepts any `classification` string                                                                                                                                                              | `policies.classification` exists                                                                | `unit/test_policies.py`                                                           |
| `breaking` summary entries carry `rule_id` prefixed `summary:`, `path`, `level`                                                                                                                         | `versioning.check`                                                                              | `integration/test_versioning.py`                                                  |
| The ODCS model's field names (`schema_`, `customProperties`, `logicalTypeOptions`, ...)                                                                                                                 | `contract.py` and every reader in [objects.md](objects.md#third-party-types-meshkit-depends-on) | the whole suite                                                                   |
| A connection opened with `enable_external_access` off cannot `ATTACH`, read a file (`read_csv`, a quoted path), `COPY`, `glob` or install or load an extension, and SQL cannot turn the setting back on | `Sandbox.build` is the whole of MK-34's file and attach isolation                               | `integration/test_sandbox.py` (`test_files_and_other_databases_are_out_of_reach`) |
| `DESCRIBE` returns `column_name`, `column_type`; `duckdb_databases()` has `path`; `duckdb_tables()` has `database_name`, `schema_name`, `table_name`                                                    | `gate`, `inputs`, `acl`                                                                         | integration suite                                                                 |
| `regexp_full_match`, `try_cast`, `read_csv(all_varchar=true)`, `json_object`, `sha256`                                                                                                                  | `rules`, `acl`, `quarantine`, `inputs`                                                          | integration suite                                                                 |

## Public surface

Changing any of these affects users or other products, so treat the change as breaking and update the
docs listed:

| Surface                                                                                                                                                                                                      | Documented in                                                                 |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| `meshkit.run_product(product_dir) -> int` and its exit codes                                                                                                                                                 | [user guide](../user/README.md)                                               |
| `python -m meshkit.versioning` options, output and exit codes                                                                                                                                                | user guide, [docs/contracts.md](../../../docs/contracts.md)                   |
| The folder layout and file naming (`contracts/`, `transform/<stem>/<object>.sql`, `warehouse/<domain>.duckdb`)                                                                                               | user guide, docs/contracts.md                                                 |
| `customProperties` names: `inputs`, `quarantine_threshold_pct`, `superseded_by`; the standard fields meshkit gives a meaning: the `pii` tag, `classification: restricted`, `roles` with `access: restricted` | docs/contracts.md                                                             |
| Guarantee names and the message format `<product>.<port> [<contract>] broke <guarantee>: <detail>`                                                                                                           | docs/contracts.md, user guide, [protocols.md](protocols.md#errors)            |
| Quarantine `rule` labels and `reason` sentences                                                                                                                                                              | docs/contracts.md                                                             |
| Database names: published schemas, `ops.runs` and its columns, quarantine table names and columns                                                                                                            | user guide, docs/architecture.md, [pipeline.md](pipeline.md#database-objects) |
| Summary and warning line formats                                                                                                                                                                             | user guide                                                                    |

`ops.runs` is also read by other products (`inputs._warn_if_stale` reads the upstream's log), so its
columns are an interface between products, not just a log.

## Making common changes

### A new row-rule facet

A new `logicalTypeOptions` key that quarantines rows:

1. `rules._VALUE_FACETS`: add `(facet, op)`. Its position sets the evaluation order within a property.
2. `rules._REASONS`: add the reason sentence for `op`.
3. `rules.predicate_sql`: return SQL that is TRUE when the row passes. A null result counts as a
   violation automatically.
4. Tests: `unit/test_rules.py` (extraction, order) and `integration/test_rules.py` (SQL), with values
   exactly at, just inside and just outside the bound.
5. Docs: the rules table in [docs/contracts.md](../../../docs/contracts.md), the row-quarantine table
   in the [user guide](../user/README.md), and the `Rule` table in [objects.md](objects.md#rule-rulespy).

Both `gate` and `acl` pick the new rule up through `row_rules`, with no change of their own.

### A new dataset rule

1. Produce it in `rules.dataset_rules`, with a new `op` and `columns`.
2. Evaluate it in step 5 of `gate._stage_object`, on `_flagged WHERE _rule IS NULL`, never on `_built`.
3. Raise with a new guarantee name, and document it.

### A new governance policy

1. Write `def my_policy(product, c) -> list[str]` (or `(c)`) in `policies.py`, returning one sentence
   per violation and naming the contract file and the port or property.
2. Call it from `enforce`, inside or outside the `if not acl:` branch.
3. Never raise from it; `enforce` raises once for all violations.
4. Add it to `unit/test_policies.py`, including the "all violations in one message" case.

### A new contract extension

1. Prefer a standard ODCS field when one fits, as `is_pii` (`tags`), `is_restricted` (`classification`)
   and `Contract.grants_restricted` (`roles`) do. Otherwise add a property or method to `Contract`
   (top-level `customProperties`). No other module reads `customProperties`.
2. Document the key and its default in docs/contracts.md and in [objects.md](objects.md#contract-and-load-contractpy).

### A new or changed class

Run `task docs:diagrams` and commit the rewritten [objects.md](objects.md#the-whole-object-model).
The diagrams there are generated from the code by `meshkit/tools/object_model.py`; `task lint:docs`, the
`object-model` pre-commit hook and `unit/test_object_model.py` fail until they match. The tool fails
rather than guessing when it meets something it cannot draw, such as a base class other than
`Exception`. Extend the tool in that case.

When meshkit starts reading a new member of an ODCS or datacontract-cli class, add it to `THIRD_PARTY`
in the tool. When it imports or annotates a new third-party class, add the class to `THIRD_PARTY`, or
to `NOT_DRAWN` with the reason. The check names what is missing. It cannot see a member read only
through `getattr` with a string, and it accepts any `.name` access in meshkit's source as a read of a
listed `name`, whatever the object. The tables in objects.md are still kept by hand.

### A new `logicalType`

Add its family to `types.FAMILIES` and its default ACL cast to `types._DEFAULT_CAST`, and extend
`unit/test_types.py`.

### A new source of quarantined rows

Produce a relation that follows [the flagged-relation protocol](protocols.md#the-flagged-relation) and
call `quarantine.append`. Count what it returns for any breaker.

### A new pipeline step

1. Write it as a module-level function that takes `con` (if it needs data), `product`, and the
   `Contract` or `InputDecl` it works on. It raises `GuaranteeBroken` through a local `broken` closure.
2. Call it from `_Run.execute` at a point that keeps the invariants. In particular, nothing that reads
   data goes before `connect()`, nothing holds the connection across `audit.staged`, and nothing runs
   a product's SQL except through `Sandbox.build`.
3. If it writes to the database, decide what `_Run.fail` must undo, and add it there.
4. Add its guarantee names to the [error table](protocols.md#errors) and to docs/contracts.md.
5. Add an e2e case that makes it fail and asserts on exit code, stderr line and unchanged published
   tables.

### Renaming a database object

Change the one function that computes the name (see [Naming](protocols.md#naming)). Existing domain
files keep the old objects until `task clean`, and other products read published schemas and
`ops.runs`, so a rename of either is breaking.

## Tests

```sh
uv run pytest meshkit/tests -q          # from the mesh root; 316 tests
task test                               # the whole mesh: build, then every suite
```

```mermaid
graph TB
    E2E["e2e/test_run_product.py<br/>run_product on a two-domain mini-mesh"] --> INT
    INT["integration/<br/>one module against real DuckDB files<br/>and real datacontract-cli"] --> UNIT
    UNIT["unit/<br/>pure logic, contract files in tmp_path,<br/>no database"]
```

| File                             | Module under test              | Requirements                                                                                                                                                                                                                                                      |
| -------------------------------- | ------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `unit/test_contract.py`          | `contract`                     | threshold (MK-11), `is_acl` (MK-15), inputs, the `pii` tag, `restricted`, grants, placement                                                                                                                                                                       |
| `unit/test_errors.py`            | `errors`                       | MK-14 message rendering                                                                                                                                                                                                                                           |
| `unit/test_object_model.py`      | `tools/object_model.py`        | the class diagrams in objects.md match the code; the tool's own checks                                                                                                                                                                                            |
| `unit/test_layout.py`            | `layout`                       | root, domain, contract order, transform paths                                                                                                                                                                                                                     |
| `unit/test_policies.py`          | `policies`                     | MK-02, MK-05, MK-21–23, MK-28, duplicate input names                                                                                                                                                                                                              |
| `unit/test_rules.py`             | `rules` (extraction, labels)   | MK-07, MK-08, MK-10                                                                                                                                                                                                                                               |
| `unit/test_types.py`             | `types`                        | MK-04, MK-15, MK-20                                                                                                                                                                                                                                               |
| `integration/test_acl.py`        | `acl`                          | MK-15–18                                                                                                                                                                                                                                                          |
| `integration/test_audit.py`      | `audit`                        | MK-13, including the `error` result                                                                                                                                                                                                                               |
| `integration/test_gate.py`       | `gate`                         | MK-03, MK-04, MK-07, MK-09–12, empty input, SQL errors                                                                                                                                                                                                            |
| `integration/test_inputs.py`     | `inputs`                       | MK-19, MK-20, MK-24–27, MK-33                                                                                                                                                                                                                                     |
| `integration/test_lint.py`       | `lint`                         | MK-01                                                                                                                                                                                                                                                             |
| `integration/test_publish.py`    | `publish`                      | MK-06, MK-14                                                                                                                                                                                                                                                      |
| `integration/test_sandbox.py`    | `sandbox`                      | MK-34: the allowed reads, every kind of out-of-reach read, files, another domain's attached database, an input shadowing an operational table, types surviving the copy, the folder deleted on exit and on failure, an unreadable sibling contract failing closed |
| `integration/test_quarantine.py` | `quarantine`                   | MK-08                                                                                                                                                                                                                                                             |
| `integration/test_rules.py`      | `rules` (compiled SQL)         | MK-07–09                                                                                                                                                                                                                                                          |
| `integration/test_runlog.py`     | `runlog`                       | MK-29, MK-30                                                                                                                                                                                                                                                      |
| `integration/test_versioning.py` | `versioning`                   | MK-31, MK-32                                                                                                                                                                                                                                                      |
| `e2e/test_run_product.py`        | `product` and everything below | MK-01..30 and MK-34 through the entry point; MK-14 per failure kind                                                                                                                                                                                               |

How the fixtures are built:

- Each integration file has a small helper that builds a one-product mesh in `tmp_path` with a real
  DuckDB file. For example, `Mesh` in `test_gate.py` writes a contract and its transforms from a
  `{object: (properties, sql)}` map. Its `Mesh.run` builds through `sandbox.prepared`, as `_Run` does.
- The e2e mini-mesh has domain `catalog` (product `products`: an ACL contract over
  `external/supplier_feed.csv` and an output contract `products.v2`, optionally `products.v1`) and
  domain `sales` (product `orders`, reading catalog's published `products`). Contracts are built as
  Python dicts and dumped to YAML.

Things to know:

- The repository-root `conftest.py` imports `meshkit` first, because pytest's importlib mode would
  otherwise let the `meshkit/` folder shadow the installed package.
- Tests that rewrite a contract at the same path between runs must call `contract.load.cache_clear()`.
  The e2e helper does this before every `run_product` call.
- Mutation testing of this package found the weak spots listed in [.specs/LESSONS.md](../../../.specs/LESSONS.md).
  When adding tests:
  - test every bound, and the breaker, at the exact edge value and just past it;
  - test both directions of every `!=` guard (fewer and more);
  - test datacontract-cli returning `error` as well as `failed`;
  - prove a step runs before data is read with input that would leave a trace if it ran late;
  - test a dataset rule where an already-quarantined row duplicates a clean one.

## Known limitations

These are deliberate scope limits, not bugs. Change them only together with the spec.

| Limitation                                                                                                                           | Why it is so                                                                                                                                         |
| ------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------- |
| DuckDB only, one file per domain, one writer at a time                                                                               | the mesh runs on a laptop; portability was rejected in the design                                                                                    |
| No run ordering between products                                                                                                     | the Taskfile lists products in dependency order; meshkit runs one product                                                                            |
| Restricted propagation matches by column name                                                                                        | meshkit checks declarations, not lineage                                                                                                             |
| Upstream rows are not quarantined, only checked for shape                                                                            | the upstream's own run already enforced its contract                                                                                                 |
| ACL quarantine is not in the summary or `ops.runs` counts                                                                            | an ACL contract has no port; its rows sit in `ops.acl__<n>__quarantine`                                                                              |
| `Contract.major` is unused outside tests                                                                                             | `versioning` parses the major from raw YAML itself (`versioning._major`)                                                                             |
| The sandbox copies the inputs and the domain's operational schemas on every run, and leaves them in a temp folder until the run ends | transforms must read only what they declare; the copy is cheap at laptop scale, and the folder is deleted on exit but not when the process is killed |
| `restricted` columns are masked by meshkit, not by DuckDB, and with an unsalted SHA-256                                              | the project is not production-grade; DuckDB has no column permissions, and a digest keeps the column joinable                                        |
| `BoundInput` and `AclResult` are not read by `product`                                                                               | kept for tests and future reporting                                                                                                                  |
