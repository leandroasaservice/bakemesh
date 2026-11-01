# meshkit internals: overview

This is the entry point of meshkit's maintainer documentation. It explains how the package is cut into
modules and how those modules depend on each other. The other pages go deeper:

| Page                             | Read it to understand                                                                                                                                                                         |
| -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [objects.md](objects.md)         | Every class and record: fields, derived properties, the ODCS and datacontract-cli types underneath, who creates, reads and mutates each one                                                   |
| [protocols.md](protocols.md)     | The agreements modules rely on without a type to enforce them: the connection, relations passed by name, rules compiled to SQL, the error format, naming, paths, results, warnings, the cache |
| [pipeline.md](pipeline.md)       | A run function by function: call graph, each step's internal relation chain, lifecycles of a contract and a port, the failure path, the database objects                                      |
| [maintaining.md](maintaining.md) | Invariants, the datacontract-cli behaviours the code relies on, recipes for common changes, the test suites                                                                                   |

For how meshkit is used, see the [user guide](../user/README.md). The requirements (`MK-xx` in
docstrings and comments) are in [spec.md](../../../.specs/features/meshkit/spec.md), and the design
record, with the approaches that were rejected, is in [design.md](../../../.specs/features/meshkit/design.md).

## Design in one paragraph

meshkit is a **DuckDB-native gate**. Contract constraints become SQL strings that run inside the
product's own DuckDB connection, which is what lets meshkit say *which* rows break a rule and quarantine
only those. datacontract-cli is used as a library for what it already does well: parsing ODCS
(`open_data_contract_standard`), `lint`, `test` (as the auditor of staged rows) and `breaking`. A run
follows **Write-Audit-Publish**: write clean rows to `<schema>__staging`, audit them with
`datacontract test`, publish by swapping staging into `<schema>` in one transaction. The two
alternatives considered were an ibis-based gate, rejected because portability was out of scope, and
`datacontract test` alone, rejected because its aggregate results cannot quarantine single rows.

## Shape of the code

- About 1,500 lines in `src/meshkit/`: 18 modules plus `__init__.py`, no subpackages.
- One public function, `meshkit.run_product(product_dir) -> int`, and one command-line module,
  `python -m meshkit.versioning`.
- **No inheritance and no `typing.Protocol`/ABC anywhere.** Modules are sets of functions over a few
  dataclasses plus one wrapper class (`Contract`) and one exception (`GuaranteeBroken`). The contracts
  between modules are conventions, documented in [protocols.md](protocols.md).
- **One orchestrator.** `product._Run.execute` is the only code that knows the order of the steps.
  Steps never call each other. They hand work on through the DuckDB connection (views, temp tables,
  schemas, all addressed by name), through the `Sandbox` that `product` passes to `gate`, and through
  the records in `records.py`.
- **One failure type.** Every expected failure is a `GuaranteeBroken`. Anything else is a bug.

## Module map

Bottom to top: each layer imports only from the layers below it (and from `errors`).

| Layer         | Module          | Owns                                                                                                      | Public names                                                                                                                                               | MK                        |
| ------------- | --------------- | --------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------- |
| Foundation    | `errors.py`     | The single failure type and its message format                                                            | `GuaranteeBroken`                                                                                                                                          | 14                        |
|               | `layout.py`     | Where a product's files are, derived from its folder                                                      | `Product`                                                                                                                                                  |                           |
|               | `types.py`      | `logicalType` to DuckDB type families; ACL cast types                                                     | `FAMILIES`, `family_of`, `family_names`, `conforms`, `cast_type`                                                                                           | 04                        |
|               | `rules.py`      | ODCS constraints to `Rule`s, `Rule`s to SQL, SQL quoting                                                  | `Rule`, `row_rules`, `dataset_rules`, `label`, `reason`, `predicate_sql`, `flag_sql`, `reason_sql`, `ident`, `literal`                                     | 07, 09, 10                |
|               | `contract.py`   | Loading an ODCS file and answering meshkit's questions of it                                              | `Contract`, `load`, `InputDecl`, `is_pii`, `is_restricted`                                                                                                 |                           |
|               | `records.py`    | Records shared by pipeline steps                                                                          | `RunContext`, `PortResult`                                                                                                                                 |                           |
| Services      | `lint.py`       | `datacontract lint` over a set of contract files                                                          | `lint_all`                                                                                                                                                 | 01                        |
|               | `policies.py`   | Governance checks that need no data                                                                       | `ownership`, `placement`, `classification`, `pii_restricted`, `primary_key`, `transforms_exist`, `unique_input_names`, `restricted_propagation`, `enforce` | 02, 05, 21–23, 28, 35, 36 |
|               | `quarantine.py` | The quarantine envelope, values in clear                                                                  | `append`                                                                                                                                                   | 08                        |
|               | `runlog.py`     | `ops.runs`, summary lines, warnings                                                                       | `record`, `summary`, `warn`                                                                                                                                | 29, 30                    |
|               | `sandbox.py`    | The temporary DuckDB file a transform runs in: declared inputs and operational schemas only               | `Sandbox`, `prepared`                                                                                                                                      | 34                        |
| Steps         | `inputs.py`     | Temp views over upstream products, through their contracts; `restricted` columns hashed for other domains | `bind`, `BoundInput`                                                                                                                                       | 19, 20, 24–27, 33         |
|               | `acl.py`        | A temp view over an external CSV, through a consumer-owned contract                                       | `bind`, `AclResult`                                                                                                                                        | 15–18                     |
|               | `gate.py`       | Build, conform, quarantine, breaker, dataset rules, stage                                                 | `build_and_stage`, `staging_schema`, `table_name`                                                                                                          | 03, 04, 07–12             |
|               | `audit.py`      | `datacontract test` against the staging schema                                                            | `staged`                                                                                                                                                   | 13                        |
|               | `publish.py`    | Transactional swap from staging; discarding staging                                                       | `swap`, `discard`                                                                                                                                          | 06                        |
| Orchestration | `product.py`    | Pipeline order, connection lifecycle, failure handling                                                    | `run_product` (plus private `_Run`)                                                                                                                        | all                       |
| API           | `__init__.py`   | Re-exports `run_product`                                                                                  | `run_product`                                                                                                                                              |                           |
| Standalone    | `versioning.py` | Breaking-change check, not called by a run                                                                | `Report`, `check`, `check_mesh`, `main`                                                                                                                    | 31, 32                    |

## Module dependencies

Every intra-package import, as an arrow from importer to imported, labelled with the names it imports.
`errors` (imported by every module except `layout`, `types`, `rules`, `records`, `quarantine` and
`runlog`) is left out to keep the graph readable.

```mermaid
graph BT
    subgraph Foundation
        layout
        types
        rules
        contract
        records
    end
    subgraph Services
        lint
        policies
        quarantine
        runlog
        sandbox
    end
    subgraph Steps
        inputs
        acl
        gate
        audit
        publish
    end
    subgraph Orchestration
        product
    end
    init["__init__"]
    versioning

    records -- Contract --> contract

    policies -- "Contract, is_pii, is_restricted" --> contract
    policies -- Product --> layout
    quarantine -- RunContext --> records
    quarantine -- "ident, literal" --> rules
    runlog -- Product --> layout
    runlog -- "PortResult, RunContext" --> records

    sandbox -- "load" --> contract
    sandbox -- Product --> layout
    sandbox -- "ident, literal" --> rules

    inputs -- "Contract, InputDecl, is_restricted, load" --> contract
    inputs -- table_name --> gate
    inputs -- Product --> layout
    inputs -- "ident, literal" --> rules
    inputs -- warn --> runlog
    inputs -- "conforms, family_names, family_of" --> types

    acl -- append --> quarantine
    acl -- "InputDecl, load" --> contract
    acl -- Product --> layout
    acl -- RunContext --> records
    acl -- "flag_sql, reason_sql, row_rules, ident, literal" --> rules
    acl -- warn --> runlog
    acl -- cast_type --> types

    gate -- append --> quarantine
    gate -- Sandbox --> sandbox
    gate -- Contract --> contract
    gate -- Product --> layout
    gate -- "PortResult, RunContext" --> records
    gate -- "row_rules, dataset_rules, flag_sql, reason_sql, ident" --> rules
    gate -- "conforms, family_names, family_of" --> types

    audit -- staging_schema --> gate
    audit -- Contract --> contract
    audit -- Product --> layout
    publish -- "staging_schema, table_name" --> gate
    publish -- Contract --> contract
    publish -- ident --> rules

    product -- "lint_all" --> lint
    product -- "enforce, restricted_propagation" --> policies
    product -- bind --> inputs
    product -- bind --> acl
    product -- build_and_stage --> gate
    product -- staged --> audit
    product -- "swap, discard" --> publish
    product -- "record, summary, warn" --> runlog
    product -- prepared --> sandbox
    product -- "Contract, InputDecl, load" --> contract
    product -- Product --> layout
    product -- "PortResult, RunContext" --> records

    init -- run_product --> product
```

What the graph shows:

- **The steps are siblings.** No step imports another step except for `gate`'s two naming functions.
  `product` alone sequences them.
- **`gate` owns table naming.** `staging_schema(c)` and `table_name(obj)` live in `gate` and are
  imported by `audit`, `publish` and `inputs`, so the name of every staged, published and upstream
  table is computed in one place ([protocols.md](protocols.md#naming)).
- **`sandbox` is the only code that decides what a transform can read.** `product` opens it around the
  build loop and `gate` runs each transform through it ([protocols.md](protocols.md#the-connection)).
- **`rules` doubles as the SQL quoting module.** Every module that composes SQL imports `ident` and
  `literal` from it ([protocols.md](protocols.md#sql-composition)).
- **`quarantine` has two producers**, `gate` and `acl`, which both hand it a relation of the same
  shape ([protocols.md](protocols.md#the-flagged-relation)).
- **`contract` is the only reader of ODCS.** Other modules use the ODCS model's objects
  (`SchemaObject`, `SchemaProperty`, `Server`) that `Contract` hands out, but only `contract.py` parses
  YAML into them and only `contract.py` reads `customProperties`.
- **`versioning` is an island.** It shares only `GuaranteeBroken` with the rest and can change without
  touching a run.

## External dependencies by module

| Module                            | DuckDB                                                                  | ODCS model                                         | datacontract-cli               | Filesystem                                    | Other                        |
| --------------------------------- | ----------------------------------------------------------------------- | -------------------------------------------------- | ------------------------------ | --------------------------------------------- | ---------------------------- |
| `contract`                        |                                                                         | parses (`OpenDataContractStandard.model_validate`) |                                | reads YAML                                    | `pyyaml`, `functools.cache`  |
| `types`, `rules`, `gate`          | `gate` executes                                                         | `SchemaProperty`, `SchemaObject`                   |                                | `gate` reads transform SQL                    | `re` (`types`)               |
| `lint`                            |                                                                         |                                                    | `DataContract(...).lint()`     |                                               |                              |
| `policies`                        |                                                                         | via `Contract`                                     |                                | checks transform files exist                  |                              |
| `inputs`                          | `ATTACH`, `DESCRIBE`, views                                             | via `Contract`                                     |                                | resolves database paths                       |                              |
| `acl`                             | `read_csv`, temp tables, view                                           | via `Contract`                                     |                                | checks the CSV exists                         |                              |
| `quarantine`, `runlog`, `publish` | executes                                                                | `SchemaProperty` (`quarantine`)                    |                                |                                               | `sys.stderr` (`runlog.warn`) |
| `sandbox`                         | second connection with `enable_external_access` off; `ATTACH`, `DETACH` | via `Contract`                                     |                                | temp folder and file; reads sibling contracts | `tempfile`                   |
| `audit`                           | (datacontract-cli opens the file)                                       | deep-copies the model                              | `DataContract(...).test()`     |                                               |                              |
| `product`                         | `duckdb.connect`                                                        |                                                    |                                | creates `warehouse/`                          | `uuid`, `sys`                |
| `versioning`                      |                                                                         |                                                    | `DataContract(...).breaking()` | temp files                                    | `git` subprocess, `argparse` |

## Reading order for the code

1. `errors.py`, `layout.py`, `records.py`: the vocabulary (about 100 lines together).
2. `contract.py`: what meshkit asks of a contract.
3. `product.py`: the whole pipeline in `_Run.execute` and the failure path in `_Run.fail`.
4. `rules.py` and `gate.py`: the core of the gate.
5. `inputs.py`, `acl.py`, `sandbox.py`, `quarantine.py`: how data enters, what a transform can read and
   where bad rows go.
6. `audit.py`, `publish.py`, `runlog.py`: Write-Audit-Publish's last two steps and the log.
7. `policies.py`, `lint.py`, `types.py`, `versioning.py`: as needed.
