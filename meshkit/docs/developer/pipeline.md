# meshkit internals: the pipeline

What happens during one `run_product` call, function by function: who calls whom, what each step does
inside, how a contract and a port move through their lifecycles, and what the failure path undoes.
Part of the [maintainer docs](README.md). The objects named here are described in
[objects.md](objects.md), and the agreements between steps in [protocols.md](protocols.md).

## Contents

- [The call graph](#the-call-graph)
- [The run over time](#the-run-over-time)
- [Step internals](#step-internals)
  - [1. Lint](#1-lint)
  - [2. Policies](#2-policies)
  - [3. Bind upstream inputs](#3-bind-upstream-inputs)
  - [4. Bind ACL inputs](#4-bind-acl-inputs)
  - [5. Restricted propagation](#5-restricted-propagation)
  - [6. Prepare the sandbox](#6-prepare-the-sandbox)
  - [7. Build and stage](#7-build-and-stage)
  - [8. Audit](#8-audit)
  - [9. Publish](#9-publish)
  - [10. Record and summarise](#10-record-and-summarise)
- [Lifecycles](#lifecycles)
- [The failure path](#the-failure-path)
- [Database objects](#database-objects)
- [A worked example: catalog/products](#a-worked-example-catalogproducts)

## The call graph

Every function a run reaches, grouped by module. Arrows are calls. Calls to `GuaranteeBroken`,
`ident` and `literal` are left out.

```mermaid
graph LR
    subgraph product.py
        RP[run_product]
        EX["_Run.execute"]
        UPS["_Run._upstream"]
        CN["_Run.connect / close"]
        FL["_Run.fail"]
        OC[_output_contracts]
        EP[_empty_ports]
    end
    subgraph lint.py
        LA[lint_all]
    end
    subgraph policies.py
        EN[enforce]
        PCK["unique_input_names, ownership,<br/>placement, classification,<br/>primary_key, transforms_exist,<br/>pii_restricted"]
        PP[restricted_propagation]
    end
    subgraph inputs.py
        IB[bind]
        B1[_bind_one]
        CAT[_catalog]
        ST[_warn_if_stale]
    end
    subgraph acl.py
        AB[bind]
    end
    subgraph sandbox.py
        PR[prepared]
        PS[_published_schemas]
        OT[_operational_tables]
        SBB["Sandbox.build"]
    end
    subgraph gate.py
        BS[build_and_stage]
        SO[_stage_object]
    end
    subgraph rules.py
        RR["row_rules, dataset_rules"]
        FS["flag_sql, reason_sql"]
    end
    subgraph types.py
        TY["conforms, family_of, cast_type"]
    end
    subgraph quarantine.py
        QA[append]
    end
    subgraph audit.py
        AS[staged]
    end
    subgraph publish.py
        SW[swap]
        DI[discard]
    end
    subgraph runlog.py
        RC[record]
        SU[summary]
        WA[warn]
    end
    subgraph contract.py
        LD[load]
    end

    RP --> EX & FL & SU
    EX --> LA & LD & EN & CN & UPS & IB & AB & PP & PR & BS & AS & SW & RC
    PR --> PS & OT
    PS --> LD
    UPS --> LD
    EN --> PCK
    IB --> B1
    B1 --> LD & CAT & TY & ST & WA
    AB --> LD & RR & FS & TY & QA & WA
    BS --> SO
    SO --> SBB & RR & FS & TY & QA
    FL --> OC & EP & CN & DI & RC & WA
    OC --> LD
```

## The run over time

```mermaid
sequenceDiagram
    autonumber
    participant RP as run_product
    participant X as _Run
    participant LP as lint, policies
    participant DB as domain DuckDB file
    participant IN as inputs, acl
    participant SB as sandbox
    participant G as gate
    participant Q as quarantine
    participant A as audit
    participant DC as datacontract-cli
    participant P as publish
    participant RL as runlog

    RP->>X: _Run(Product(dir.resolve()))
    RP->>X: execute()
    X->>LP: lint_all(product.contracts)
    LP->>DC: lint() per file
    X->>LP: enforce(product, contracts)
    X->>DB: connect() read-write
    X->>IN: inputs.bind(con, product, upstream decls)
    IN->>DB: ATTACH READ_ONLY, DESCRIBE, CREATE TEMP VIEW
    X->>IN: acl.bind(con, product, decl, ctx) per ACL decl
    IN->>DB: read_csv, temp tables, TEMP VIEW
    IN->>Q: append rejected CSV rows
    X->>LP: restricted_propagation(outputs, upstream)
    X->>SB: prepared(con, product, input names)
    SB->>DB: ATTACH _sandbox, copy operational tables and each input, DETACH
    loop each output contract, each object
        X->>G: build_and_stage(con, product, c, ctx, box)
        G->>SB: box.build(con, sql)
        SB->>DB: build in the sandbox file, ATTACH READ_ONLY, copy to temp _built, DETACH
        G->>DB: _flagged
        G->>Q: append flagged rows
        G->>DB: CREATE TABLE schema__staging.table
    end
    X->>SB: leave the with block: delete the folder
    X->>DB: close()
    loop each output contract in file-name order
        X->>A: staged(product, c)
        A->>DC: test() on staging
        X->>DB: connect()
        X->>P: swap(con, c)
        P->>DB: BEGIN, replace, DROP staging, COMMIT
        X->>DB: close()
    end
    X->>DB: connect()
    X->>RL: record(con, product, ctx, published, "published")
    X->>DB: close()
    RP->>RL: summary(product, published)
    RP-->>RP: return 0
```

## Step internals

### 1. Lint

`lint.lint_all(product.contracts)` runs `datacontract lint` on every contract file, output and ACL
alike, and raises one `contract lint` listing every failed check of every file. Before it,
`_Run.execute` raises `contract lint` if the product has no `contracts/*.odcs.yaml` at all. No
contract is parsed by meshkit before this step passes.

### 2. Policies

`policies.enforce(product, contracts)` runs every policy function and raises one `governance policy`
with all violations. Which checks apply depends on the contract's kind:

```mermaid
graph TD
    E[enforce] --> U["unique_input_names(all contracts)"]
    E --> L{for each contract}
    L --> O["ownership: an owner, domain == folder"]
    L --> K{"is_acl?<br/>(placement error counts as no)"}
    K -- "no: output contract" --> PL["placement: one duckdb server on warehouse/domain.duckdb"]
    PL --> CL["classification: public / internal / restricted"]
    CL --> PK["primary_key: one per object"]
    PK --> TE["transforms_exist: transform/stem/object.sql"]
    K -- "yes: ACL contract" --> PR
    TE --> PR["pii_restricted: a pii tag implies restricted"]
    U & PR --> R{"any violation?"}
    R -- yes --> X["raise governance policy: v1; v2; ..."]
    R -- no --> OK[continue]
```

Each policy function returns `list[str]` and never raises, so one run reports every problem at once.
`placement` catches the `placement` error from `Contract.server` and turns it into a sentence.

### 3. Bind upstream inputs

`_Run.execute` collects every `InputDecl` of every contract, resolves each to its contract with
`_upstream` (raising `input conformance` if the file is missing), and splits them by `is_acl`. The
non-ACL ones go to `inputs.bind`, which calls `_bind_one` per declaration and stops at the first failure:

```mermaid
graph TD
    S["_bind_one(con, product, decl)"] --> LD["up = load(product.resolve(decl.contract))"]
    LD --> ST{up.status}
    ST -- retired --> F1["raise input status"]
    ST -- deprecated --> W1["warn: deprecated; superseded by ..."] --> OB
    ST -- other --> OB{"up.object(decl.object)"}
    OB -- KeyError --> F2["raise input conformance: declares no object"]
    OB -- found --> CA["_catalog(con, db_file)"]
    CA -- "file already open in con" --> RE[reuse that catalog]
    CA -- otherwise --> AT["ATTACH file AS up_stem (READ_ONLY)"]
    AT -- "duckdb.Error" --> F3["raise input conformance: database cannot be read"]
    RE & AT --> DS["DESCRIBE catalog.schema.table"]
    DS -- "duckdb.Error" --> F4["raise input conformance: table is missing"]
    DS --> PC{"each contract property:<br/>present? in its family?"}
    PC -- no --> F5["raise input conformance: column missing / wrong family"]
    PC -- yes --> MK{"another domain, and up.roles<br/>does not grant domain.product?"}
    MK -- yes --> VM["CREATE TEMP VIEW name AS SELECT declared columns,<br/>restricted ones as sha256(CAST(col AS VARCHAR))"]
    MK -- no --> V["CREATE TEMP VIEW name AS SELECT declared columns"]
    VM --> CNT
    V --> CNT[count rows]
    CNT --> SL["_warn_if_stale: upstream ops.runs vs slaProperties frequency"]
    SL --> R["BoundInput"]
```

Notes:

- **Same-domain inputs (MK-27).** DuckDB will not attach a file already open in the process, so
  `_catalog` first looks in `duckdb_databases()` for a catalog whose file is the upstream's. For a
  same-domain input that is the connection's own catalog, so the table is read in place.
- **Extra upstream columns** are allowed and hidden: the view selects only declared properties.
- **Masking (MK-24).** The consumer is `<product.domain>.<product.name>`. When `up.domain` differs and
  `up.grants_restricted(consumer)` is false, each `restricted` property is selected as its SHA-256 hex
  digest under its own name, so the view's column is `VARCHAR` and a null stays null. Conformance is
  checked on the upstream table before masking. The sandbox copies the masked view, so a transform
  never sees the clear value.
- **Staleness** is skipped if the upstream declares no `frequency`, uses an unknown unit, or has no
  `ops.runs` table yet.

### 4. Bind ACL inputs

`acl.bind(con, product, decl, run_ctx)` runs for each ACL declaration, after all upstream inputs are
bound. It moves the CSV through a chain of temp relations:

```mermaid
graph TD
    CSV[("CSV at servers[0].path")] -- "file missing" --> F1["raise external feed"]
    CSV -- "read_csv(header=true, all_varchar=true)" --> RAW["_acl_raw__n<br/>every column VARCHAR, as in the file"]
    RAW -- "header lacks a property" --> F2["raise external feed:<br/>missing, expected, found"]
    RAW -. "extra columns" .-> W["warn, then ignore them"]
    RAW -- "per property: try_cast(col AS cast_type) AS col,<br/>col AS _raw_col" --> FLG["_acl__n<br/>typed columns + _raw_ columns + _rule + _reason"]
    FLG -- "_rule IS NOT NULL;<br/>_raw_ values renamed back to property names" --> REJ["_acl_rejected__n<br/>raw text + _rule + _reason"]
    REJ -- "quarantine.append" --> Q[("ops.acl__n__quarantine")]
    Q -- "share over threshold_pct" --> F3["raise quarantine threshold<br/>(rows stay quarantined)"]
    FLG -- "_rule IS NULL, property columns only" --> V["TEMP VIEW n<br/>clean, typed rows"]
    V --> R["AclResult(name, accepted, quarantined)"]
```

- A **failed cast** is detected as "raw value not null, cast value null", and is labelled
  `<col> type` with reason `<col> must be a <logicalType>`. It takes precedence over row rules.
- The quarantine payload holds the file's own text (`"LATITUDE":"123.4"`), so a value that failed to
  cast is visible as it arrived.
- An ACL contract is never published: it produces no `PortResult` and no `ops.runs` row. Its quarantine
  count is not in the summary.

### 5. Restricted propagation

`policies.restricted_propagation(outputs, {name: (upstream contract, object)})` collects the names of
every `restricted` property of every input object (upstream and ACL), then flags each output property
with one of those names that is not itself `restricted`. `_Run.execute` raises `restricted propagation` with all
findings. The check is by name only.

### 6. Prepare the sandbox

`_Run.execute` enters `sandbox.prepared(con, product, [names of all declared inputs])`, upstream and
ACL alike (MK-34). The `with` block wraps the build loop, and its exit deletes the sandbox on success
and on failure, before `self.close()`. In order:

```mermaid
graph TD
    P["prepared(con, product, inputs)"] --> PS["_published_schemas:<br/>load every contract of every product folder<br/>in the domain folder; schema_ of each non-ACL one"]
    PS -- "a contract cannot be loaded" --> F1["raise transform isolation:<br/>cannot tell which schemas the domain publishes"]
    PS --> TD["tempfile.TemporaryDirectory(prefix meshkit-sandbox-)<br/>sandbox.duckdb"]
    TD --> AT["ATTACH it AS _sandbox"]
    AT --> OT["_operational_tables: tables and views of the current database,<br/>not internal, not temporary, schema not ops,<br/>not __staging, not published"]
    OT --> CP["per table: CREATE SCHEMA IF NOT EXISTS; CREATE TABLE _sandbox.schema.table<br/>AS SELECT * (a view becomes a table)"]
    CP --> IN["per input name: CREATE OR REPLACE TABLE _sandbox.main.name<br/>AS SELECT * FROM name (the temp view)"]
    IN --> DT["DETACH _sandbox, in a finally"]
    DT --> Y["yield Sandbox(path)"]
```

- **The inputs are copied from the temp views**, so each sandbox table holds exactly the contract's
  columns, and for an ACL input only the clean rows.
- **An input shadows an operational table** of the same name in `main`, as its temp view does on the
  connection.
- **The domain's published schemas are never copied**, the product's own and its siblings'. They are
  found from the contracts, not from the database, so a schema that does not exist yet is still excluded.
- The copy is per run, not per transform: every `Sandbox.build` reuses the same file.

### 7. Build and stage

`gate.build_and_stage(con, product, c, run_ctx, sandbox)` calls `_stage_object` for each schema object and
returns the list of `PortResult`s, which `_Run` stores in `staged[c.path]`. All output contracts are
built before any is audited. Inside `_stage_object`:

```mermaid
graph TD
    S["_stage_object(con, product, c, obj, ctx, sandbox)"] --> B["1. sandbox.build: CREATE TABLE _built AS transform SQL<br/>on the sandbox's own connection, then copied to TEMP TABLE _built"]
    B -- "duckdb.Error, including a read outside the sandbox" --> F1[raise transform]
    B --> C1{"2a. column set ==<br/>declared properties?"}
    C1 -- no --> F2["raise column set: missing [...]; extra [...]"]
    C1 -- yes --> C2{"2b. each column in<br/>its logicalType family?"}
    C2 -- no --> F3[raise column type]
    C2 -- yes --> FL["3. CREATE TEMP TABLE _flagged AS<br/>SELECT *, flag_sql AS _rule, reason_sql AS _reason FROM _built"]
    FL --> CNT["count input_rows, clean_rows"]
    CNT --> QA["quarantine.append(ops.schema__object__quarantine)"]
    QA --> BR{"4a. quarantined * 100 / input_rows<br/>> threshold_pct?"}
    BR -- yes --> F4["raise quarantine threshold<br/>(quarantined rows already committed)"]
    BR -- no --> CP{"4b. clean + quarantined<br/>== input?"}
    CP -- no --> F5[raise completeness]
    CP -- yes --> DR{"5. each unique, then primary key:<br/>duplicate among clean, non-null rows?"}
    DR -- yes --> F6["raise unique / primary key"]
    DR -- no --> SG["6. CREATE TABLE schema__staging.table AS<br/>SELECT declared columns FROM _flagged WHERE _rule IS NULL"]
    SG --> R["PortResult(port, c, input_rows, clean_rows, quarantined)"]
```

`Sandbox.build(con, sql)` is what step 1 calls. It opens a separate connection to the sandbox file with
`enable_external_access` disabled, which DuckDB enforces and SQL cannot turn back on: no `ATTACH`, no
`read_csv` or quoted file path, no `COPY`, no `glob`, no extension. It runs
`CREATE OR REPLACE TABLE _built AS <sql>` and closes. Then `con` attaches the file `READ_ONLY` as
`_sandbox`, copies `_built` into its own `TEMP TABLE _built` (the types are preserved) and detaches in
a `finally`. Sub-steps 2 to 6 below run on `con` as before and never see the sandbox.

Ordering matters:

- Conformance runs before flagging, because the rule SQL names the declared columns.
- Quarantine is appended **before** the breaker is checked, so a run stopped by the breaker still
  leaves its bad rows to inspect.
- The breaker does not trip on an empty input (`input_rows` is 0).
- Dataset rules see only clean rows, so a duplicate that was already quarantined does not fail the run.
- Staging selects columns in contract order, whatever order the transform used.

### 8. Audit

`audit.staged(product, c)` deep-copies `c.odcs`, points `servers[0].database` at the absolute domain
file and `servers[0].schema_` at `<schema>__staging`, and runs `DataContract(data_contract=copy).test()`.
datacontract-cli checks the staged tables against the full contract, including the `quality` SQL
checks meshkit itself never evaluates. If the result is `failed` or `error`, it raises one
`datacontract test` naming each failed check. `port` is set when all failed checks are on one model.

### 9. Publish

`publish.swap(con, c)`, on a freshly opened connection:

```sql
BEGIN;
CREATE SCHEMA IF NOT EXISTS "<schema>";
CREATE OR REPLACE TABLE "<schema>"."<table>" AS SELECT * FROM "<schema>__staging"."<table>";  -- per object
DROP SCHEMA "<schema>__staging" CASCADE;
COMMIT;                     -- on any duckdb.Error: ROLLBACK, raise publish
```

This transaction is the only code that writes a published table. Audit and publish alternate per
contract, in file-name order. A contract published before a later contract fails stays published,
and `_Run.published` records it.

### 10. Record and summarise

`runlog.record(con, product, ctx, published, "published")` appends one `ops.runs` row per port. Then
`run_product` prints `runlog.summary(product, published)`, one line per port, and returns 0.

## Lifecycles

### An output contract within a run

```mermaid
stateDiagram-v2
    [*] --> Discovered: Product.contracts
    Discovered --> Linted: lint_all
    Linted --> Loaded: load
    Loaded --> Governed: enforce
    Governed --> Staged: build_and_stage<br/>(every object staged)
    Staged --> Audited: audit.staged
    Audited --> Published: publish.swap
    Published --> [*]

    Linted --> Failed: contract lint
    Governed --> Failed: governance policy
    Loaded --> Failed: input or propagation failure<br/>(before any staging)
    Staged --> Failed: gate failure on a later object<br/>or contract
    Staged --> Failed: audit or publish failure
    Failed --> Discarded: _Run.fail<br/>publish.discard drops staging
    Discarded --> [*]
```

### A port

| State                | Where it lives                                                                | `PortResult`                                                   |
| -------------------- | ----------------------------------------------------------------------------- | -------------------------------------------------------------- |
| not built            |                                                                               | none, or `_empty_ports` zeros if the run fails                 |
| staged               | `<schema>__staging.<table>`; bad rows in `ops.<schema>__<object>__quarantine` | real counts in `_Run.staged`                                   |
| published            | `<schema>.<table>`                                                            | the same object, moved to `_Run.published`; logged `published` |
| failed after staging | staging dropped; quarantine rows kept                                         | copy with `published_rows=0`; logged `failed`                  |

### The staging schema

Created by the first `_stage_object` of a contract, filled table by table, read by `audit.staged`,
then dropped either by `publish.swap` (inside its transaction) or by `publish.discard` (from
`_Run.fail`). A staging schema left behind by a crash is replaced by the next run's
`CREATE OR REPLACE TABLE`.

## The failure path

```mermaid
graph TD
    E["exception in _Run.execute"] --> K{GuaranteeBroken?}
    K -- no --> F0["_Run.fail(e)"] --> RR["re-raise: a meshkit bug"]
    K -- yes --> EN{"has product?"}
    EN -- no --> RB[rebuild it with product.name]
    EN -- yes --> F
    RB --> F["_Run.fail(err)"]
    F --> PD["pending = output contracts that load, minus published"]
    PD --> FP["failed ports: staged ones with published_rows=0,<br/>else _empty_ports zeros"]
    FP --> SG{"guarantee == storage?"}
    SG -- yes --> RET["return (published, failed): nowhere to log"]
    SG -- no --> CO["con = self.con or connect()"]
    CO --> DS["publish.discard each pending contract"]
    DS --> RP["runlog.record published ports as published (if any)"]
    RP --> RF["runlog.record failed ports as failed, with the error"]
    RF --> CL[close]
    CO & DS & RP & RF -- "GuaranteeBroken or duckdb.Error" --> W["warn: could not record the failed run"] --> CL
    CL --> RET2["return (published, failed)"]
    RET & RET2 --> OUT["stdout: summary of published, then FAILED lines<br/>stderr: meshkit: error<br/>return 1"]
```

The sandbox is already gone when `_Run.fail` runs: the `with` block in `execute` deleted its folder
as the exception left it. Only a killed process leaves it behind.

What a failure leaves in the domain file:

| Kept                                                               | Removed                                             |
| ------------------------------------------------------------------ | --------------------------------------------------- |
| published tables of contracts not yet published, unchanged         | staging schemas of pending contracts                |
| published tables of contracts published earlier in this run, new   | the run's temp views and tables (connection closed) |
| quarantine rows appended before the failure                        |                                                     |
| `ops.runs` rows: `published` for done ports, `failed` for the rest |                                                     |

`_output_contracts` skips contracts that cannot be loaded at all, so a product whose contracts do not
parse has no ports to log: it gets no `ops.runs` row and no summary line, only the stderr message.

## Database objects

Persistent objects in a domain file, and how they relate:

```mermaid
erDiagram
    OPS_RUNS {
        varchar run_id
        varchar product
        varchar port "schema.object"
        varchar contract_id
        varchar contract_version
        timestamp started_at
        timestamp finished_at
        bigint input_rows
        bigint published_rows
        bigint quarantined_rows
        varchar status "published or failed"
        varchar error
    }
    OUTPUT_QUARANTINE {
        varchar run_id
        timestamp audit_ts
        varchar rule
        varchar reason
        json payload
    }
    ACL_QUARANTINE {
        varchar run_id
        timestamp audit_ts
        varchar rule
        varchar reason
        json payload "raw CSV text"
    }
    PUBLISHED_TABLE {
        any contract_columns "in contract order"
    }
    STAGING_TABLE {
        any contract_columns "same shape as published"
    }
    OPS_RUNS ||--o{ OUTPUT_QUARANTINE : "run_id, port maps to schema__object"
    OPS_RUNS ||--o{ ACL_QUARANTINE : "run_id"
    STAGING_TABLE ||--|| PUBLISHED_TABLE : "swap replaces"
    OPS_RUNS }o--|| PUBLISHED_TABLE : "port"
```

| Object                                             | Kind                        | Created in                          | Lifetime                                    |
| -------------------------------------------------- | --------------------------- | ----------------------------------- | ------------------------------------------- |
| `<schema>.<table>`                                 | table                       | `publish.swap`                      | until the next successful swap              |
| `<schema>__staging.<table>`                        | table                       | `gate._stage_object`                | until `publish.swap` or `publish.discard`   |
| `ops.runs`                                         | table, append-only          | `runlog.record`                     | permanent                                   |
| `ops.<schema>__<object>__quarantine`               | table, append-only          | `quarantine.append` from `gate`     | permanent                                   |
| `ops.acl__<n>__quarantine`                         | table, append-only          | `quarantine.append` from `acl`      | permanent                                   |
| `<input name>`                                     | temp view                   | `inputs`, `acl`                     | the connection                              |
| `up_<file stem>`                                   | attached catalog, read-only | `inputs._catalog`                   | the connection; SQL cannot reach it (MK-34) |
| `sandbox.duckdb` and its tables                    | file in a temp folder       | `sandbox.prepared`                  | the `with` block in `execute`               |
| `_sandbox`                                         | attached catalog            | `sandbox.prepared`, `Sandbox.build` | detached after each copy                    |
| `_built`                                           | temp table                  | `Sandbox.build`                     | replaced per object; the connection         |
| `_flagged`                                         | temp table                  | `gate`                              | replaced per object; the connection         |
| `_acl_raw__<n>`, `_acl__<n>`, `_acl_rejected__<n>` | temp tables                 | `acl`                               | the connection                              |

There are no foreign keys: the relations above are by value (`run_id`, and the port name, which maps
to the quarantine table's name).

## A worked example: catalog/products

`catalog/products` has two output contracts, `products.v1.odcs.yaml` (schema `products`, deprecated)
and `products.v2.odcs.yaml` (schema `products_v2`), each with objects `products` and `recipe_lines`.
`products.v2` declares one input, `ingredients`, the `ingredient_sources` object of
`catalog/ingredients/contracts/ingredients.v1.odcs.yaml`, which lives in the same domain file.

|   # | Step                   | What happens                                                                                                                                                                                                                                                                                                             |
| --: | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
|   1 | `Product`              | `dir=/repo/catalog/products`, `root=/repo`, `domain=catalog`, `contracts=[products.v1, products.v2]`                                                                                                                                                                                                                     |
|   2 | lint                   | both files pass `datacontract lint`                                                                                                                                                                                                                                                                                      |
|   3 | policies               | both are output contracts: owner, domain `catalog`, server `warehouse/catalog.duckdb`, classifications, keys, four transform files                                                                                                                                                                                       |
|   4 | connect                | `warehouse/catalog.duckdb` opened read-write; its catalog name is `catalog`                                                                                                                                                                                                                                              |
|   5 | inputs                 | one decl, `ingredients` (declared in v2, shared by v1). Upstream status `active`. `_catalog` finds `/repo/warehouse/catalog.duckdb` already open as `catalog`, so no attach. Temp view `ingredients` over `"catalog"."ingredients"."ingredient_sources"`                                                                 |
|   6 | ACL                    | none                                                                                                                                                                                                                                                                                                                     |
|   7 | restricted propagation | no upstream `restricted` name is republished with a lower classification                                                                                                                                                                                                                                                 |
|   8 | sandbox                | the domain's published schemas are `ingredients`, `products` and `products_v2`, so the sandbox gets `recipe_book.*` (operational) and the table `main.ingredients` (the input)                                                                                                                                           |
|   9 | build and stage        | four ports: `products.products`, `products.recipe_lines`, `products_v2.products`, `products_v2.recipe_lines`. The transforms run in the sandbox and read the `ingredients` table and `recipe_book.*`. Threshold 0, so one quarantined row would fail the run. Staged into `products__staging` and `products_v2__staging` |
|  10 | close                  | the sandbox folder is deleted; temp view `ingredients` disappears                                                                                                                                                                                                                                                        |
|  11 | v1                     | audit `products__staging`, connect, swap into `products`, close                                                                                                                                                                                                                                                          |
|  12 | v2                     | audit `products_v2__staging`, connect, swap into `products_v2`, close                                                                                                                                                                                                                                                    |
|  13 | record                 | four `ops.runs` rows under one `run_id`, all `published`                                                                                                                                                                                                                                                                 |
|  14 | summary                | `products.products.products v1.0.0: published 6, quarantined 0`, and three more                                                                                                                                                                                                                                          |

The deprecation of `products.v1` plays no part here: `status` is read only when another product reads
the contract, as `recommendations/product_affinity` does, and gets a warning.

If v2's audit failed at step 12, v1 would stay published with its new rows. `_Run.fail` would drop
`products_v2__staging` and log the two v1 ports as `published` and the two v2 ports as `failed`. The
old `products_v2` tables would keep serving.
