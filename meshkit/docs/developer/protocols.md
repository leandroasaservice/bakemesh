# meshkit internals: protocols

meshkit defines no `typing.Protocol`, ABC or interface class. Its modules still depend on each other
through firm agreements: a connection in a given state, a relation with given columns under a given
name, an exception with given fields. This page states each agreement: who produces, who consumes,
what both sides assume, and what breaks if one side changes. Part of the [maintainer docs](README.md).

## Contents

- [The connection](#the-connection)
- [Relations passed by name](#relations-passed-by-name)
  - [The input view](#the-input-view)
  - [The sandbox tables](#the-sandbox-tables)
  - [The built relation](#the-built-relation)
  - [The flagged relation](#the-flagged-relation)
  - [The staging table](#the-staging-table)
- [Rules to SQL](#rules-to-sql)
- [Type families](#type-families)
- [SQL composition](#sql-composition)
- [Errors](#errors)
- [Naming](#naming)
- [Paths](#paths)
- [Results and the run log](#results-and-the-run-log)
- [Warnings](#warnings)
- [The datacontract-cli adapters](#the-datacontract-cli-adapters)
- [The contract cache](#the-contract-cache)

## The connection

**Parties:** `_Run` owns the one `DuckDBPyConnection`. Steps borrow it as their first argument and
never open, close, commit or roll back it, except `publish.swap`, which owns one transaction.

**Agreement:** the connection is read-write on `warehouse/<product.domain>.duckdb`, in autocommit mode
on entry. A step may create temp objects, attach databases and write tables; everything it leaves in
the connection is visible to the steps after it.

| Function                                                  | Needs on entry                                            | Leaves                                                                          |
| --------------------------------------------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------- |
| `inputs.bind(con, product, decls)`                        | read-write connection on the product's domain file        | attached upstream catalogs, one temp view per decl                              |
| `acl.bind(con, product, decl, run_ctx)`                   | same                                                      | temp tables, one temp view, committed quarantine rows                           |
| `sandbox.prepared(con, product, inputs)`                  | the input views bound; `_sandbox` not attached            | a temp folder with `sandbox.duckdb`; `_sandbox` detached; nothing else on `con` |
| `gate.build_and_stage(con, product, c, run_ctx, sandbox)` | the sandbox prepared                                      | `_built`, `_flagged`, committed quarantine rows, `<schema>__staging` tables     |
| `Sandbox.build(con, sql)`                                 | `_sandbox` not attached                                   | temp table `_built`; `_sandbox` detached again, even when the SQL fails         |
| `quarantine.append(con, table, rel, columns, run_ctx)`    | `rel` exists in `con`                                     | committed rows in `ops.<table>`                                                 |
| `publish.swap(con, c)`                                    | no open transaction; `<schema>__staging` exists           | published tables replaced and staging dropped, or nothing changed               |
| `publish.discard(con, c)`                                 |                                                           | no `<schema>__staging`                                                          |
| `runlog.record(con, ...)`                                 |                                                           | committed rows in `ops.runs`                                                    |
| `audit.staged(product, c)`                                | **no connection to the domain file open in this process** | nothing                                                                         |

`Sandbox.build` is the one place a second connection exists besides datacontract-cli's. It opens the
sandbox file with `enable_external_access` off, which DuckDB enforces and SQL cannot re-enable, runs the
transform there, and closes before `con` attaches the file read-only to copy `_built` out. So `con` must
not have `_sandbox` attached when `build` starts, and `prepared` and `build` both detach in a `finally`.
The attaches `inputs.bind` made (`up_<domain>`) stay on `con`, but a transform runs on the other
connection and cannot reach them (MK-34).

The `audit.staged` row is why the connection is closed and reopened mid-run. datacontract-cli opens the domain
file itself, read-only, and DuckDB refuses a second open of the same file with a different
configuration in one process:

```mermaid
sequenceDiagram
    participant Run as _Run
    participant Con as DuckDB connection
    participant DC as datacontract-cli

    Run->>Con: connect (read-write)
    Note over Con: inputs.bind, acl.bind, sandbox.prepared, gate.build_and_stage<br/>temp views and tables live here
    Run->>Con: close (temp objects and attaches vanish)
    loop per output contract
        Run->>DC: audit.staged opens the file read-only
        DC-->>Run: Run result
        Run->>Con: connect (read-write)
        Note over Con: publish.swap: BEGIN ... COMMIT
        Run->>Con: close
    end
    Run->>Con: connect, runlog.record, close
```

**Breaks if:** a step closes the connection (later steps lose the temp views), or a connection is left
open across `audit.staged` (the audit fails with a connection error), or a step opens a transaction
and leaves it open (`publish.swap`'s `begin()` fails).

## Relations passed by name

Steps hand data to each other as DuckDB relations, addressed by name. These names and shapes are the
real interfaces between `inputs`/`acl`, the product's transform SQL, `gate`, `quarantine`, `audit` and
`publish`.

```mermaid
graph LR
    subgraph sources[Sources]
        UP[("upstream table<br/>catalog.schema.table")]
        CSV[(external CSV)]
        OWN[("own schemas<br/>e.g. till.*")]
    end
    subgraph sbx["temp folder"]
        SBX[("sandbox.duckdb<br/>input tables, operational copies")]
    end
    subgraph conn["the run's connection"]
        IV["input view<br/>(temp view, named after the input)"]
        B["_built<br/>(temp table)"]
        F["_flagged<br/>(temp table)"]
    end
    subgraph file["domain file"]
        Q[("ops.*__quarantine")]
        S[("schema__staging.table")]
        P[("schema.table")]
    end

    UP -- inputs.bind --> IV
    CSV -- acl.bind --> IV
    CSV -. "rejected rows" .-> Q
    IV -- "sandbox.prepared copies" --> SBX
    OWN -- "sandbox.prepared copies" --> SBX
    SBX -- "Sandbox.build: transform SQL" --> B
    B -- "gate: + _rule, _reason" --> F
    F -- "quarantine.append (_rule not null)" --> Q
    F -- "gate stage (_rule null)" --> S
    S -- "audit.staged reads" --> S
    S -- publish.swap --> P
```

### The input view

|           |                                                                                                                                          |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------- |
| Producers | `inputs._bind_one` (upstream product), `acl.bind` (external CSV)                                                                         |
| Consumers | `sandbox.prepared`, which copies it into the sandbox table of the same name; the product's transform SQL reads that copy, never the view |
| Name      | `InputDecl.name`, quoted with `ident`                                                                                                    |
| Columns   | exactly the properties of the input's schema object, in contract order                                                                   |
| Types     | upstream: as stored, guaranteed to be in each property's family. ACL: `cast_type(prop)`                                                  |
| Rows      | upstream: all rows, never filtered. ACL: only rows with no failed cast and no broken row rule                                            |
| Lifetime  | the connection (`TEMP VIEW`); gone after the first close                                                                                 |

Because the view exposes only declared columns, and the sandbox copy is made from the view, a transform
cannot read an upstream column that is not in the upstream contract. Because all views are created
before the sandbox is prepared, every transform of the product can read every input, whichever
contract declared it.

### The sandbox tables

|                    |                                                                                                                                                                                             |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Producer           | `sandbox.prepared`, into `<temp folder>/sandbox.duckdb`, through the `_sandbox` attach                                                                                                      |
| Consumer           | the product's transform SQL (user code), through `Sandbox.build`                                                                                                                            |
| Operational tables | `<schema>.<table>` for every table and view of the domain database whose schema is not `ops`, not `<schema>__staging` and not published by a product of the domain; views become tables     |
| Input tables       | `main.<input name>`: the temp view's columns and rows, for every declared input; created after the operational tables, so one shadows an operational table of the same name                 |
| Published schemas  | read from the `server.schema_` of every non-ACL contract of every product folder in the domain folder, not from the database; a contract that cannot be loaded raises `transform isolation` |
| Lifetime           | the `with` block in `_Run.execute`; the folder is deleted on success and on failure                                                                                                         |

A transform can name only these tables. A name outside them raises `duckdb.Error`, which `gate` turns
into `transform`; `Sandbox.build` adds no check of its own.

### The built relation

|                              |                                                                                                                                                                                                                |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Producer                     | `Sandbox.build`, called by `gate._stage_object`: `CREATE OR REPLACE TABLE _built AS <transform SQL>` in the sandbox, then `CREATE OR REPLACE TEMP TABLE _built AS SELECT * FROM _sandbox.main._built` on `con` |
| Consumer                     | `gate` (conformance checks, flagging, counts)                                                                                                                                                                  |
| Agreement with the transform | a single `SELECT` (a trailing `;` is stripped) returning exactly the object's properties, any order, each in its type family                                                                                   |

`_built` is replaced for each object; nothing outside `gate` reads it.

### The flagged relation

The protocol between the two producers of bad rows (`gate`, `acl`) and `quarantine`.

```mermaid
erDiagram
    FLAGGED_RELATION {
        any contract_column_1 "every contract property, by name"
        any contract_column_n "..."
        varchar _rule "label of the first violated rule; NULL = clean row"
        varchar _reason "reason sentence for _rule; NULL = clean row"
    }
    QUARANTINE_TABLE {
        varchar run_id "RunContext.run_id"
        timestamp audit_ts "RunContext.audit_ts"
        varchar rule "copied from _rule"
        varchar reason "copied from _reason"
        json payload "json_object of the contract columns, in clear"
    }
    FLAGGED_RELATION ||--o{ QUARANTINE_TABLE : "rows where _rule IS NOT NULL"
```

`quarantine.append(con, table, flagged_relation, columns, run_ctx)`:

- reads `flagged_relation` by name and keeps rows where `_rule IS NOT NULL`;
- builds `payload` from `columns` (a `list[SchemaProperty]`), so every name in `columns` must be a
  column of the relation. Every value is kept in clear, `restricted` ones included: the table is in the
  producer's own `ops` schema, and masking for other domains happens when they read an input
  (`inputs._bind_one`);
- creates `ops` and `ops.<table>` if missing, inserts, and returns the number of rows appended. The
  caller uses that count for the breaker and the completeness check.

The two producers:

| Producer             | Relation                                 | Contract columns hold                                                            | `_rule` set by                                             |
| -------------------- | ---------------------------------------- | -------------------------------------------------------------------------------- | ---------------------------------------------------------- |
| `gate._stage_object` | `_flagged`: every row of `_built`        | the transform's typed values                                                     | `rules.flag_sql(row_rules(obj))`                           |
| `acl.bind`           | `_acl_rejected__<n>`: only rejected rows | the CSV's **raw text**, copied back from the `_raw_<col>` columns of `_acl__<n>` | cast failures first, then `rules.flag_sql(row_rules(obj))` |

The payload SQL for two columns of `ordering.transactions`:

```sql
json_object('transaction_id', "transaction_id", 'card_last4', "card_last4")
```

Real rows, one from each producer:

```text
ops.transactions__transactions__quarantine (gate)
  rule    quantity >=
  reason  quantity must be >= 1
  payload {"transaction_id":100, ..., "quantity":0, ..., "card_last4":"6723"}

ops.acl__supplier_feed__quarantine (acl: raw text values, so numbers are strings)
  rule    LATITUDE <=
  reason  LATITUDE must be <= 90
  payload {"SUPPLIER_ID":"107", ..., "LATITUDE":"123.4", "APPROVED":"Y"}
```

**To add a third source of quarantined rows**, produce a relation with the contract columns plus
`_rule` and `_reason`, and call `quarantine.append`. Nothing else is needed.

### The staging table

|           |                                                                                                                                                                                                |
| --------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Producer  | `gate._stage_object`: `CREATE OR REPLACE TABLE "<schema>__staging"."<table>" AS SELECT <declared columns in contract order> FROM _flagged WHERE _rule IS NULL`                                 |
| Consumers | `audit.staged` (through datacontract-cli, by pointing a contract copy's `server.schema_` at staging); `publish.swap` (`CREATE OR REPLACE TABLE "<schema>"."<table>" AS SELECT * FROM staging`) |
| Agreement | staging holds only clean rows, with exactly the published shape, so `swap` can copy with `SELECT *` and the audit sees what consumers will see                                                 |
| Cleanup   | `publish.swap` drops the schema inside its transaction; `publish.discard` drops it on failure                                                                                                  |

## Rules to SQL

How a contract property becomes the `_rule` and `_reason` columns:

```mermaid
graph LR
    Y["YAML property<br/>required: true<br/>logicalTypeOptions:<br/>  minimum: 1"] --> SP[SchemaProperty]
    SP -- "row_rules(obj)" --> R1["Rule(quantity, not_null)"]
    SP -- "row_rules(obj)" --> R2["Rule(quantity, '>=', 1)"]
    R1 -- predicate_sql --> P1["quantity IS NOT NULL"]
    R2 -- predicate_sql --> P2["quantity >= 1"]
    R1 -- "label / reason" --> L1["'quantity not_null'<br/>'quantity must not be null'"]
    R2 -- "label / reason" --> L2["'quantity >='<br/>'quantity must be >= 1'"]
    P1 & P2 & L1 & L2 -- "flag_sql / reason_sql" --> C["CASE WHEN NOT coalesce(pred, false)<br/>THEN label ... ELSE NULL END"]
```

The agreement between `rules` and its callers:

1. **Order.** `row_rules` emits rules in property order; within a property: `required`, then
   `_VALUE_FACETS` order (`minimum`, `exclusiveMinimum`, `maximum`, `exclusiveMaximum`, `pattern`).
   `flag_sql` and `reason_sql` turn the list into one `CASE` with the `WHEN`s in that order, so the
   **first violated rule wins** and the two columns always describe the same rule.
2. **Nulls.** Each predicate is wrapped in `coalesce(pred, false)`, so a comparison or pattern on null
   counts as a violation (MK-09). `not_null` is an explicit check.
3. **Patterns** compile to `regexp_full_match`, a full-string match.
4. **Empty list.** With no row rules, both functions return `CAST(NULL AS VARCHAR)`, so every row is
   clean and the column still has a type.
5. **Dataset rules are not compiled.** `predicate_sql` raises `ValueError` for `unique` and
   `primary_key`; `gate` evaluates them itself.

The real `flag_sql` for the `quantity` and `payment_method` rules of `ordering.transactions`:

```sql
CASE
  WHEN NOT coalesce("quantity" IS NOT NULL, false) THEN 'quantity not_null'
  WHEN NOT coalesce("quantity" >= 1, false) THEN 'quantity >='
  WHEN NOT coalesce("payment_method" IS NOT NULL, false) THEN 'payment_method not_null'
  WHEN NOT coalesce(regexp_full_match("payment_method", '^(visa|mastercard|amex)$'), false) THEN 'payment_method pattern'
  ELSE NULL
END
```

`acl` wraps this in an outer `CASE`, so a failed cast is reported before any rule:

```sql
CASE WHEN "_raw_LATITUDE" IS NOT NULL AND "LATITUDE" IS NULL THEN 'LATITUDE type'
     ...                                                   -- one WHEN per property
     ELSE <flag_sql(row_rules(obj))> END AS _rule
```

Dataset rules in `gate`, run on the clean rows only, with nulls excluded:

```sql
SELECT "transaction_id" FROM _flagged
WHERE _rule IS NULL AND "transaction_id" IS NOT NULL
GROUP BY "transaction_id" HAVING count(*) > 1 LIMIT 1
```

## Type families

**Parties:** `types` defines; `gate` (transform output) and `inputs` (upstream tables) check; `acl`
casts.

- `family_of(duckdb_type)` normalises a DuckDB type name: drops any `(...)` precision, upper-cases and
  collapses spaces (`DECIMAL(10,2)` becomes `DECIMAL`).
- `conforms(logical, duckdb_type)` is `family_of(duckdb_type) in FAMILIES[logical]`. An unknown
  `logicalType` conforms to nothing, so it fails the check (`column type`, `input conformance`) rather
  than crashing. A property without `logicalType` is not checked.
- `family_names(logical)` lists the family's DuckDB types for a message, or says `unknown to meshkit`.
- `cast_type(prop)` is the ACL cast target: `physicalType` if declared, else `_DEFAULT_CAST[logicalType]`;
  `VARCHAR` (the CSV text, uncast) without either. An unknown `logicalType` without `physicalType` has
  no target, and `acl.bind` fails with `column type` before casting anything.

Both checks build their error message from the same data, `family_names(logical)` and `family_of(...)`,
so messages from `gate` and from `inputs` read alike.

## SQL composition

Every statement is an f-string. The safety agreement is:

| Goes into SQL                                                 | Through                                                                                                         |
| ------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| an identifier (schema, table, column, view, catalog alias)    | `rules.ident(name)`: double-quoted, `"` doubled                                                                 |
| a value from a contract (bound, regex, file path, label text) | `rules.literal(value)`: `TRUE`/`FALSE`, `repr` for numbers, single-quoted text with `'` doubled                 |
| a runtime value (run id, timestamps, counts, contract id)     | `?` parameters                                                                                                  |
| the product's transform SQL                                   | inserted as is, into `Sandbox.build`: it is the product's own code, and runs where it can read only the sandbox |

Contract content is semi-trusted: a contract is reviewed code, but quoting keeps an odd column name
from breaking a statement.

## Errors

**Parties:** every step raises; `run_product` catches and reports; `_Run.fail` logs.

**The raising convention.** A function that can fail defines a local closure that fills in the
context it knows, so raise sites only say what broke:

```python
def broken(guarantee: str, detail: str) -> GuaranteeBroken:
    return GuaranteeBroken(guarantee, detail, product=product.name, port=port, contract=c.path)
...
raise broken("column set", "; ".join(found))
```

Third-party error text is flattened with `" ".join(str(e).split())`, and the original is chained with
`from e`.

**Aggregation.** Three places collect every problem before raising once:

| Where              | Collects                                                        | Raises                                                                    |
| ------------------ | --------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `policies.enforce` | each policy function returns `list[str]` of violation sentences | one `governance policy`, sentences joined by `"; "`                       |
| `lint.lint_all`    | every failed check of every file                                | one `contract lint`; `contract` set only if exactly one file failed       |
| `audit.staged`     | every failed check                                              | one `datacontract test`; `port` set only if all failures are on one model |

**Enrichment.** `run_product` rebuilds an error that has no `product` with the product's name, so the
stderr line always names the product. `publish.swap`, `lint_all` and `Contract.server` raise without
a product.

**Every guarantee name**, where it is raised, and what is filled in:

| `guarantee`                                                                       | Raised in                                           | `port`                           | `contract`                                 | Before data is read?                                                                                                                     |
| --------------------------------------------------------------------------------- | --------------------------------------------------- | -------------------------------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
| `contract lint`                                                                   | `lint.lint_all`; `_Run.execute` (no contract files) |                                  | one failing file                           | yes                                                                                                                                      |
| `governance policy`                                                               | `policies.enforce`                                  |                                  |                                            | yes                                                                                                                                      |
| `placement`                                                                       | `Contract.server`                                   |                                  | the contract                               | yes (reported to users only for upstream contracts; for own contracts `policies.placement` turns it into a `governance policy` sentence) |
| `storage`                                                                         | `_Run.connect`                                      |                                  |                                            | yes                                                                                                                                      |
| `input conformance`                                                               | `_Run._upstream`, `inputs._bind_one`                | input name                       | upstream contract                          | yes                                                                                                                                      |
| `input status`                                                                    | `inputs._bind_one`                                  | input name                       | upstream contract                          | yes                                                                                                                                      |
| `external feed`                                                                   | `acl.bind`                                          | input name                       | ACL contract                               | reads the CSV header                                                                                                                     |
| `quarantine threshold`                                                            | `acl.bind`; `gate._stage_object`                    | input name; `<schema>.<object>`  | ACL contract; output contract              | no                                                                                                                                       |
| `restricted propagation`                                                          | `_Run.execute`                                      |                                  |                                            | after binding, before transforms                                                                                                         |
| `transform isolation`                                                             | `sandbox._published_schemas`                        |                                  | the sibling contract that cannot be loaded | after binding, before transforms                                                                                                         |
| `transform`, `column set`, `column type`, `completeness`, `unique`, `primary key` | `gate._stage_object`                                | `<schema>.<object>`              | output contract                            | no                                                                                                                                       |
| `datacontract test`                                                               | `audit.staged`                                      | `<schema>.<object>` if one model | output contract                            | no                                                                                                                                       |
| `publish`                                                                         | `publish.swap`                                      |                                  | output contract                            | no                                                                                                                                       |
| `breaking change check`                                                           | `versioning.check_mesh` (CLI only)                  |                                  |                                            |                                                                                                                                          |

Guarantee names are public API: they are documented in [docs/contracts.md](../../../docs/contracts.md)
and the [user guide](../user/README.md), and tests and demos assert on them.

**Reporting.** On `GuaranteeBroken`, `run_product` prints the summary lines to stdout (published ports
first, then `FAILED: <error>` per failed port), prints `meshkit: <error>` to stderr, and returns 1.
Any other exception is logged by `_Run.fail` and re-raised.

## Naming

Every database object name is computed by one function. Change the function and every producer and
consumer follows.

| Object                    | Computed by                                                   | Pattern                                                              | Example                                   |
| ------------------------- | ------------------------------------------------------------- | -------------------------------------------------------------------- | ----------------------------------------- |
| domain database           | `_Run.connect`, `policies.placement` (expected value)         | `warehouse/<domain>.duckdb`                                          | `warehouse/ordering.duckdb`               |
| published schema          | `c.server.schema_`                                            | as declared                                                          | `products_v2`                             |
| published or staged table | `gate.table_name(obj)`                                        | `obj.physicalName or obj.name`                                       | `products`                                |
| staging schema            | `gate.staging_schema(c)`                                      | `<schema>__staging`                                                  | `products_v2__staging`                    |
| port                      | `gate._stage_object`, `product._empty_ports`                  | `<schema>.<object name>`                                             | `products_v2.products`                    |
| output quarantine         | `gate._stage_object`                                          | `ops.<schema>__<object name>__quarantine`                            | `ops.products_v2__products__quarantine`   |
| ACL quarantine            | `acl.bind`                                                    | `ops.acl__<input name>__quarantine`                                  | `ops.acl__supplier_feed__quarantine`      |
| input view                | `inputs`, `acl`                                               | `<input name>`                                                       | `supplier_feed`                           |
| upstream catalog          | `inputs._catalog`                                             | `up_<file stem>`, or the existing catalog holding the file           | `up_ordering`                             |
| sandbox file              | `sandbox.prepared`                                            | `<temp folder>/sandbox.duckdb`, the folder named `meshkit-sandbox-*` |                                           |
| sandbox catalog           | `sandbox`                                                     | `_sandbox`, attached to `con` only while copying                     |                                           |
| sandbox tables            | `sandbox.prepared`                                            | `<schema>.<table>` as in the domain file; `main.<input name>`        | `recipe_book.cookies`, `main.ingredients` |
| ACL temp tables           | `acl.bind`                                                    | `_acl_raw__<n>`, `_acl__<n>`, `_acl_rejected__<n>`                   | `_acl__supplier_feed`                     |
| ACL raw column            | `acl.bind`                                                    | `_raw_<property>`                                                    | `_raw_LATITUDE`                           |
| build temp tables         | `Sandbox.build` (`_built`), `gate._stage_object` (`_flagged`) | `_built`, `_flagged`                                                 |                                           |
| transform file            | `Product.transform_path`                                      | `<dir>/transform/<contract file minus .odcs.yaml>/<object name>.sql` | `transform/products.v2/products.sql`      |

Note that ports and quarantine tables use the object's `name`; tables use `physicalName` when set.

## Paths

| Path                                                                                                         | Form                                                        | Resolved by                                                                                                                 |
| ------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| `product_dir` passed to `run_product`                                                                        | any                                                         | `Path(...).resolve()` once, so everything below is absolute                                                                 |
| `Contract.path` of own contracts                                                                             | absolute (from `Product.contracts`)                         |                                                                                                                             |
| paths written in contracts: `servers[].database`, ACL `servers[].path`, `inputs[].contract`, `superseded_by` | mesh-root-relative strings                                  | `Product.resolve(rel)` = `root / rel`                                                                                       |
| `Contract.path` of upstream contracts                                                                        | `product.resolve(decl.contract)`                            | the `load` cache key                                                                                                        |
| database path handed to datacontract-cli                                                                     | absolute                                                    | `audit.staged` sets it on the contract copy, because datacontract-cli resolves relative paths against the current directory |
| sandbox file                                                                                                 | `tempfile.TemporaryDirectory(prefix="meshkit-sandbox-")`    | `sandbox.prepared`; absolute, in the system temp directory, and a different one per run                                     |
| sibling contracts, for the published schemas                                                                 | every `*.odcs.yaml` of every folder in `product.dir.parent` | `Product(folder).contracts`; named in an error relative to the mesh root                                                    |
| attached database comparison                                                                                 | `Path(path).resolve() == db_file`                           | `inputs._catalog`, to detect the connection's own file                                                                      |

`superseded_by` is only displayed, never resolved.

## Results and the run log

**Parties:** `gate` and `_Run` produce `PortResult`s; `runlog` consumes them.

- `runlog.record(con, product, run_ctx, results, status, error=None)` appends one `ops.runs` row per
  `PortResult`. `status` is `"published"` or `"failed"`; `error` is `str(error)` or null. All rows of
  one call share `finished_at`.
- On success, `_Run.execute` records every port once, as `published`. On failure, `_Run.fail` records
  the already-published ports as `published` and the rest as `failed`, both under the same `run_id`.
- `runlog.summary(product, results, error=None)` returns one line per port, `published N, quarantined M`
  without an error and `FAILED: <error>` with one.

```text
ops.runs row (real):
  run_id f32359e2...  product transactions  port transactions.transactions
  contract_id ordering.transactions  contract_version 1.0.0
  input_rows 3000  published_rows 2997  quarantined_rows 3  status published  error NULL
```

`inputs._warn_if_stale` reads this log across products: it queries the **upstream** domain's
`ops.runs` for the latest `published` row of the upstream `contract_id`. The run log is therefore
also an interface between products, and its columns `contract_id`, `status` and `finished_at` must
keep their meaning.

## Warnings

`runlog.warn(msg)` prints `meshkit: warning: <msg>` to stderr and never affects the exit code.

| Caller                  | When                                                                |
| ----------------------- | ------------------------------------------------------------------- |
| `inputs._bind_one`      | the upstream contract is `deprecated` (with `superseded_by` if set) |
| `inputs._warn_if_stale` | the upstream's last published run is older than its `frequency`     |
| `acl.bind`              | the CSV has columns the contract does not declare                   |
| `_Run.fail`             | the failed run could not be logged (for example, a locked database) |

## The datacontract-cli adapters

Three modules wrap datacontract-cli. Each converts its result into meshkit's terms and keeps the
library's types from leaking out.

| Adapter                           | Calls                                                        | Input                                                                                          | Success        | Failure                                                                                                       |
| --------------------------------- | ------------------------------------------------------------ | ---------------------------------------------------------------------------------------------- | -------------- | ------------------------------------------------------------------------------------------------------------- |
| `lint.lint_all(paths)`            | `DataContract(data_contract_file=str(path)).lint()` per file | contract files                                                                                 | returns `None` | `Run.result` in `_FAILED` for any file: one `contract lint` with `<file>: <check>: <reason>` per failed check |
| `audit.staged(product, c)`        | `DataContract(data_contract=copy).test()`                    | a deep copy of `c.odcs` with `servers[0].database` absolute and `servers[0].schema_` = staging | returns `None` | `Run.result` in `_FAILED`: one `datacontract test` with `<check>: <reason>` per failed check                  |
| `versioning.check(before, after)` | `DataContract(file).breaking(DataContract(file))`            | two contract files                                                                             | `Report`       | `Report` (the caller decides)                                                                                 |

`failed` and `error` are treated alike, so an engine error (for example, a missing database) fails
closed instead of passing.

## The contract cache

`contract.load` is `functools.cache`d by path, so all modules share one `Contract` per file. The
agreement: **nobody mutates a loaded contract**. A module that needs a variant (today, only
`audit.staged`) makes a `copy.deepcopy(c.odcs)` and changes the copy. Details are in
[objects.md](objects.md#contract-and-load-contractpy).
