# meshkit internals: objects

Every class and record in meshkit, the third-party types underneath them, and how they reference each
other. Part of the [maintainer docs](README.md). How these objects move through a run is in
[pipeline.md](pipeline.md); the conventions they follow are in [protocols.md](protocols.md).

## Contents

- [The whole object model](#the-whole-object-model)
- [Third-party types meshkit depends on](#third-party-types-meshkit-depends-on)
- [`Product`](#product-layoutpy)
- [`Contract` and `load`](#contract-and-load-contractpy)
- [`InputDecl`](#inputdecl-contractpy)
- [`RunContext`](#runcontext-recordspy)
- [`PortResult`](#portresult-recordspy)
- [`Rule`](#rule-rulespy)
- [`GuaranteeBroken`](#guaranteebroken-errorspy)
- [`_Run`](#_run-productpy)
- [`BoundInput` and `AclResult`](#boundinput-inputspy-and-aclresult-aclpy)
- [`Report`](#report-versioningpy)
- [Module-level tables and constants](#module-level-tables-and-constants)
- [Who creates, reads and mutates what](#who-creates-reads-and-mutates-what)

## The whole object model

meshkit's own classes are in the middle; the ODCS model classes they wrap are on the left;
datacontract-cli's result classes are on the right. Solid arrows are fields (composition or reference);
dotted arrows are "derived from" or "resolves to" relations computed by a function.

```mermaid
classDiagram
    direction LR

    class OpenDataContractStandard {
        <<ODCS model>>
        id
        version
        status
        domain
        team
        servers: list~Server~
        schema_: list~SchemaObject~
        customProperties: list~CustomProperty~
        slaProperties
    }
    class Server {
        <<ODCS model>>
        type
        format
        path
        database
        schema_
    }
    class SchemaObject {
        <<ODCS model>>
        name
        physicalName
        properties: list~SchemaProperty~
        quality
    }
    class SchemaProperty {
        <<ODCS model>>
        name
        logicalType
        physicalType
        logicalTypeOptions
        required
        unique
        primaryKey
        primaryKeyPosition
        classification
        customProperties
    }

    class Product {
        <<frozen dataclass>>
        dir: Path
        root() Path
        domain() str
        name() str
        contracts() list~Path~
        transform_path(contract_path, object_name) Path
        resolve(rel) Path
    }
    class Contract {
        path: Path
        odcs: OpenDataContractStandard
        id() str
        version() str
        major() int
        status() str
        domain() str
        server() Server
        is_acl() bool
        superseded_by() str
        threshold_pct() float
        objects() list~SchemaObject~
        object(name) SchemaObject
        custom(name, default) Any
        inputs() list~InputDecl~
    }
    class InputDecl {
        <<dataclass>>
        name: str
        contract: str
        object: str
    }
    class Rule {
        <<dataclass>>
        column: str
        op: str
        value: Any
        columns() list~str~
    }
    class RunContext {
        <<dataclass>>
        run_id: str
        audit_ts: datetime
        started_at: datetime
    }
    class PortResult {
        <<dataclass>>
        port: str
        contract: Contract
        input_rows: int
        published_rows: int
        quarantined_rows: int
    }
    class ProductRun["_Run"] {
        product: Product
        ctx: RunContext
        con: DuckDBPyConnection
        staged: dict
        published: list~PortResult~
        connect() DuckDBPyConnection
        close()
        execute()
        fail(error) tuple
    }
    class GuaranteeBroken {
        <<exception>>
        guarantee: str
        detail: str
        product: str
        port: str
        contract: Path
    }
    class BoundInput {
        <<dataclass>>
        name: str
        contract: Contract
        object: str
        rows: int
    }
    class AclResult {
        <<dataclass>>
        name: str
        accepted: int
        quarantined: int
    }
    class Report {
        <<dataclass>>
        breaking: list~str~
        major_bumped: bool
        before_major: int
        after_major: int
        ok() bool
    }

    class DataContract {
        <<datacontract-cli>>
        lint() Run
        test() Run
        breaking(other) BreakingChangeResult
    }
    class DcRun["Run"] {
        <<datacontract-cli>>
        result: ResultEnum
        checks: list~Check~
    }
    class Check {
        <<datacontract-cli>>
        name
        model
        result: ResultEnum
        reason
    }
    class BreakingChangeResult {
        <<datacontract-cli>>
        summary: list~BreakingChangeEntry~
    }

    OpenDataContractStandard *-- Server
    OpenDataContractStandard *-- SchemaObject
    SchemaObject *-- SchemaProperty

    Contract o-- OpenDataContractStandard : odcs
    Contract ..> InputDecl : inputs() builds
    Contract ..> Server : server returns servers[0]
    InputDecl ..> Contract : contract path resolves to
    SchemaObject ..> Rule : row_rules / dataset_rules
    PortResult --> Contract
    BoundInput --> Contract : upstream
    ProductRun *-- Product
    ProductRun *-- RunContext
    ProductRun o-- PortResult : staged, published
    GuaranteeBroken ..> Contract : contract = its path

    DataContract ..> DcRun : lint / test
    DcRun *-- Check
    DataContract ..> BreakingChangeResult : breaking
    Report ..> BreakingChangeResult : built from summary
    DataContract ..> OpenDataContractStandard : audit passes a deep copy
```

Two things stand out:

- **`Contract` is the hub.** It is the only meshkit class that holds third-party state. `PortResult`
  and `BoundInput` hold a `Contract`, `InputDecl` points to one through a path, and every pipeline step
  takes one. ODCS objects (`SchemaObject`, `SchemaProperty`, `Server`) leave `Contract` through its
  accessors, and steps read their fields directly; meshkit does not wrap them.
- **No class has behaviour beyond derived properties**, except `_Run`. Behaviour lives in module
  functions that take these objects as arguments.

## Third-party types meshkit depends on

### ODCS model (`open_data_contract_standard.model`, shipped with datacontract-cli)

Only the fields in this table are read. A field missing here is ignored by meshkit (datacontract-cli
may still use it during `lint` or `test`).

| Type | Field | Read by | For |
| --- | --- | --- | --- |
| `OpenDataContractStandard` | `id`, `version`, `status`, `domain` | `Contract` accessors | identity, status checks, ownership |
| | `team` (a `Team` with `members`, or a bare `list[TeamMember]`) | `policies.ownership` directly | a member with `role == "owner"` |
| | `servers` | `Contract.server` | location of the data |
| | `schema_` | `Contract.objects` | the ports |
| | `customProperties` | `Contract.custom` | meshkit's extensions |
| | `slaProperties` (`property`, `value`, `unit`) | `inputs._warn_if_stale` directly | the `frequency` promise |
| `Server` | `type`, `format` | `Contract.is_acl`, `policies.placement` | output (`duckdb`) vs ACL (`local` + `csv`) |
| | `database`, `schema_` | `inputs`, `gate`, `publish`, `audit`, `policies` | domain file and published schema |
| | `path` | `acl.bind` | the CSV |
| `SchemaObject` | `name`, `physicalName` | `gate.table_name`, ports | table name, port name |
| | `properties` | everywhere | columns |
| | `quality` | not read by meshkit; run by `datacontract test` | |
| `SchemaProperty` | `name`, `logicalType` | `gate`, `inputs`, `types` | conformance |
| | `physicalType` | `types.cast_type` | ACL cast target |
| | `required`, `logicalTypeOptions` | `rules.row_rules` | row rules |
| | `unique`, `primaryKey`, `primaryKeyPosition` | `rules.dataset_rules`, `policies.primary_key` | dataset rules |
| | `classification` | `policies` | governance |
| | `customProperties` | `contract.prop_custom` | `pii` |
| `CustomProperty` | `property`, `value` | `contract._custom` | key-value lookup |

### datacontract-cli

| Type | Used by | What meshkit reads |
| --- | --- | --- |
| `DataContract(data_contract_file=str)` | `lint.lint_all`, `versioning.check` | constructed from a file path |
| `DataContract(data_contract=OpenDataContractStandard)` | `audit.staged` | constructed from an in-memory, patched copy |
| `Run` (from `.lint()` and `.test()`) | `lint`, `audit` | `result`, `checks` |
| `Check` | `lint`, `audit` | `name`, `reason`, `result`, `model` (audit only, to name the port) |
| `ResultEnum` | `lint`, `audit` | `failed` and `error` both count as failure (`_FAILED`) |
| `BreakingChangeResult` (from `.breaking(other)`) | `versioning.check` | `summary` |
| `BreakingChangeEntry` | `versioning.check` | `rule_id` (prefix `summary:` stripped), `path`, `level` |
| `BreakingChangeLevel` | `versioning.check` | only `ERROR` entries count as breaking |

## `Product` (`layout.py`)

A frozen dataclass holding one absolute path. Everything else is computed from where that path sits.

```text
dir     = /repo/ordering/transactions          (resolved in run_product)
root    = /repo                                dir.parents[1]
domain  = "ordering"                           dir.parent.name
name    = "transactions"                       dir.name
contracts = [/repo/ordering/transactions/contracts/transactions.v1.odcs.yaml]
                                               sorted glob of contracts/*.odcs.yaml

transform_path(contracts[0], "transactions")
        = /repo/ordering/transactions/transform/transactions.v1/transactions.sql
                                               <dir>/transform/<file name minus .odcs.yaml>/<object>.sql
resolve("warehouse/ordering.duckdb")
        = /repo/warehouse/ordering.duckdb      root / rel
```

| Member | Kind | Used by | Notes |
| --- | --- | --- | --- |
| `dir` | field | all | Absolute; `run_product` resolves it |
| `root` | property | `resolve`, `policies.transforms_exist` (relative path in messages) | No marker file: the layout is the contract |
| `domain` | property | `policies.ownership`, `policies.placement`, `_Run.connect` | Picks the database file |
| `name` | property | every `GuaranteeBroken`, `runlog` | The `<product>` in messages and `ops.runs.product` |
| `contracts` | property | `_Run.execute`, `product._output_contracts` | **Sorted by file name, which fixes the publish order.** Recomputed on each access (a glob) |
| `transform_path` | method | `gate`, `policies.transforms_exist` | The only place the transform layout is encoded |
| `resolve` | method | `inputs`, `acl`, `audit`, `_Run` | Turns every mesh-root-relative path written in a contract into an absolute one |

Being frozen makes `Product` hashable and safe to share; nothing mutates it.

## `Contract` and `load` (`contract.py`)

`Contract` wraps one parsed ODCS document and answers the questions meshkit asks of it. It is the
**only place that knows the names of meshkit's `customProperties`**.

```python
@cache
def load(path: Path) -> Contract:
    return Contract(path, OpenDataContractStandard.model_validate(yaml.safe_load(path.read_text())))
```

Accessor to source:

| Accessor | Computed from | Returns | Raises | Used by |
| --- | --- | --- | --- | --- |
| `path` | constructor | `Path` as given to `load` | | messages (`[<contract>]`), `_Run.staged` keys, `policies` messages |
| `odcs` | constructor | the model | | `policies.ownership` (`team`), `inputs._warn_if_stale` (`slaProperties`), `audit.staged` (deep copy) |
| `id` | `odcs.id` | `str \| None` | | `runlog.record`, `inputs` messages and the staleness query |
| `version` | `odcs.version` | `str \| None` | | `runlog`, `inputs` messages |
| `major` | first dot-part of `odcs.version` | `int` | `ValueError` on a non-numeric major | tests only; `versioning` parses the major from raw YAML instead |
| `status` | `odcs.status` | `str \| None` | | `inputs` (`deprecated`, `retired`) |
| `domain` | `odcs.domain` | `str \| None` | | `policies.ownership` |
| `server` | `odcs.servers`, must have length 1 | `Server` | `GuaranteeBroken("placement")` | every step |
| `is_acl` | `server.type == "local" and server.format == "csv"` | `bool` | as `server` | `_Run.execute`, `policies.enforce`, `_output_contracts` |
| `objects()` | `odcs.schema_ or []` | `list[SchemaObject]` | | `gate`, `publish`, `policies`, `_empty_ports` |
| `object(name)` | first object with that `name` | `SchemaObject` | `KeyError` | `inputs`, `acl`, `policies.pii_propagation` |
| `custom(name, default)` | top-level `customProperties` | the value | | the three below |
| `superseded_by` | `custom("superseded_by")` | `str \| None` | | `inputs` deprecation warning |
| `inputs()` | `custom("inputs", [])`, each a dict | `list[InputDecl]` | `KeyError` on a malformed entry | `_Run.execute`, `policies.unique_input_names` |
| `threshold_pct` | `float(custom("quarantine_threshold_pct", 100))` | `float` | | `gate`, `acl` |

Per-property helpers in the same module:

| Function | Returns |
| --- | --- |
| `prop_custom(prop, name, default)` | the value of a property's `customProperties` entry |
| `is_pii(prop)` | `prop_custom(prop, "pii", False) is True`: only a real boolean `true` counts |

**`load` is cached per path for the life of the process.** Every step that loads the same file gets
the same `Contract` instance, and the same `odcs` object. Consequences:

- Never mutate `c.odcs` or the objects it hands out. `audit.staged` deep-copies before patching the
  server; that copy is the pattern to follow.
- Tests that rewrite a contract file between two `run_product` calls must call `load.cache_clear()`.
  In production each run is a new process.
- `load` raises the parser's own errors (`yaml.YAMLError`, pydantic `ValidationError`, `OSError`)
  unwrapped. In a run, `lint_all` runs first, so an unparsable file is reported as `contract lint`
  before `load` sees it. `product._output_contracts` catches these to build the failure log.

## `InputDecl` (`contract.py`)

One entry of a contract's `customProperties` `inputs`:

```yaml
- name: transactions                       # InputDecl.name: the temp view the SQL reads
  contract: ordering/transactions/contracts/transactions.v1.odcs.yaml   # InputDecl.contract: str, mesh-root-relative
  object: transactions                     # InputDecl.object: a SchemaObject.name in that contract
```

`InputDecl` holds strings only. It becomes useful through two resolutions:

```mermaid
graph LR
    D["InputDecl(name, contract, object)"] -- "product.resolve(contract) + load" --> U[upstream Contract]
    U -- "is_acl?" --> K{kind}
    K -- "no: an output contract of another product" --> IB["inputs.bind<br/>temp view over the upstream table"]
    K -- "yes: an ACL contract over a CSV" --> AB["acl.bind<br/>temp view over the clean CSV rows"]
    U -- "object(object)" --> O[SchemaObject: the columns of the view]
```

Whether an input is an upstream product or an external feed is not written in the `InputDecl`; it is
a property of the contract it points to.

## `RunContext` (`records.py`)

| Field | Value | Read by |
| --- | --- | --- |
| `run_id` | `uuid.uuid4().hex`, one per `run_product` call | `quarantine.append`, `runlog.record`: links `ops.runs` rows to quarantine rows |
| `audit_ts` | `datetime.now()` at run start | `quarantine.append`: one value on every quarantine row of the run (MK-08) |
| `started_at` | the same `datetime.now()` value | `runlog.record` |

Created once in `_Run.__init__`, passed down read-only. `audit_ts` and `started_at` are equal today;
they are separate fields because they mean different things.

## `PortResult` (`records.py`)

The outcome of one **port**: one schema object of one output contract, named `"<schema>.<object>"`.

| Field | Meaning |
| --- | --- |
| `port` | `f"{c.server.schema_}.{obj.name}"` (uses the object's `name`, not its `physicalName`) |
| `contract` | the output `Contract`, for `id` and `version` in the log and summary |
| `input_rows` | rows the transform returned |
| `published_rows` | clean rows staged (and published if the run succeeds) |
| `quarantined_rows` | rows appended to the port's quarantine table in this run |

Three producers:

| Producer | When | Counts |
| --- | --- | --- |
| `gate._stage_object` | a port was staged | real counts; `input_rows == published_rows + quarantined_rows` |
| `_Run.fail` via `dataclasses.replace(r, published_rows=0)` | a staged port whose contract was not published | `input_rows` and `quarantined_rows` kept, `published_rows` 0 |
| `product._empty_ports(c)` | a contract that failed before staging | all 0 |

Consumers: `_Run.staged` (`dict[Path, list[PortResult]]`, keyed by contract path), `_Run.published`
(`list[PortResult]`), `runlog.record` (one `ops.runs` row each), `runlog.summary` (one line each).
The dataclass is mutable, but the code treats it as a value and uses `replace` to derive a new one.

## `Rule` (`rules.py`)

A constraint of a schema object, in meshkit's own form. `row_rules(obj)` and `dataset_rules(obj)` are
the only producers.

| `op` | Kind | Produced from | `column` | `value` | `predicate_sql` | `label` / `reason` |
| --- | --- | --- | --- | --- | --- | --- |
| `not_null` | row | `required: true` | the property | `None` | `"c" IS NOT NULL` | `c not_null` / `c must not be null` |
| `>=` | row | `logicalTypeOptions.minimum` | the property | the bound | `"c" >= v` | `c >=` / `c must be >= v` |
| `>` | row | `exclusiveMinimum` | | | `"c" > v` | `c >` / `c must be > v` |
| `<=` | row | `maximum` | | | `"c" <= v` | `c <=` / `c must be <= v` |
| `<` | row | `exclusiveMaximum` | | | `"c" < v` | `c <` / `c must be < v` |
| `pattern` | row | `pattern` | | the regex | `regexp_full_match("c", 'v')` | `c pattern` / `c must match pattern 'v'` |
| `unique` | dataset | `unique: true` | the property | `None` | `ValueError` | not used |
| `primary_key` | dataset | every `primaryKey: true` property | the key columns joined by `", "` | the key columns, ordered by `primaryKeyPosition` then property order | `ValueError` | not used |

`Rule.columns` gives a uniform view for dataset rules: `value` for `primary_key`, `[column]` otherwise.
Row rules are compiled to SQL (`flag_sql`, `reason_sql`); dataset rules are evaluated by `gate` with a
`GROUP BY ... HAVING count(*) > 1`. See [protocols.md](protocols.md#rules-to-sql) for the compilation.

Example: the `ordering.transactions` contract yields 15 row rules (10 `not_null`, 3 `>=`, 2 `pattern`)
and 2 dataset rules: `Rule('transaction_id', 'unique')` and
`Rule('transaction_id', 'primary_key', ['transaction_id'])`.

## `GuaranteeBroken` (`errors.py`)

The only exception meshkit raises on purpose.

| Field | Meaning | Who sets it |
| --- | --- | --- |
| `guarantee` | the name of the broken guarantee, e.g. `column set`; public API | every raise site |
| `detail` | free text; whitespace from third-party errors collapsed to one line | every raise site |
| `product` | `Product.name` | the raise site's `broken` closure, or `run_product` if missing |
| `port` | `<schema>.<object>` for gate failures, the input name for input/ACL failures | raise sites that know it |
| `contract` | the contract `Path` the failure is about | raise sites that know it |

`str(e)` renders `<product>.<port> [<contract>] broke <guarantee>: <detail>`, dropping each absent part:

```text
transactions.transactions.transactions [/repo/ordering/transactions/contracts/transactions.v1.odcs.yaml] broke unique: (transaction_id) has duplicate value 42
transactions broke governance policy: <violation>; <violation>
```

The fields are kept on the exception, so `run_product` can rebuild it with the product name and tests
can assert on `e.guarantee` rather than on text. The [error protocol](protocols.md#errors) lists every
guarantee name and its raising module.

## `_Run` (`product.py`)

The private object holding one run's mutable state. `run_product` creates it, calls `execute()`, and on
failure calls `fail(error)`.

| Member | Type | Role |
| --- | --- | --- |
| `product` | `Product` | the product being run |
| `ctx` | `RunContext` | the run's id and timestamps |
| `con` | `DuckDBPyConnection \| None` | the open read-write connection to `warehouse/<domain>.duckdb`, or `None` |
| `staged` | `dict[Path, list[PortResult]]` | contract path to its staged ports, filled by the build loop |
| `published` | `list[PortResult]` | ports of contracts already swapped, in publish order |
| `connect()` | | opens the domain file (creating `warehouse/`), wraps a DuckDB error as `GuaranteeBroken("storage")` |
| `close()` | | closes and sets `con = None`; safe to call twice |
| `execute()` | | the pipeline ([pipeline.md](pipeline.md#the-call-graph)) |
| `_upstream(decl)` | | resolves and loads an input's contract, `input conformance` if the file is missing |
| `fail(error)` | | discards staging, logs, returns `(published, failed)` ([pipeline.md](pipeline.md#the-failure-path)) |

How `con`, `staged` and `published` change during a successful run of a product with two output
contracts, A and B:

```mermaid
stateDiagram-v2
    [*] --> Checked: lint_all, enforce<br/>con = None
    Checked --> Bound: connect()<br/>inputs and ACL views created
    Bound --> Staged: build_and_stage A, B<br/>staged = {A: [...], B: [...]}
    Staged --> Closed1: close()<br/>con = None
    Closed1 --> PubA: audit A, connect, swap A, close<br/>published = A ports
    PubA --> PubB: audit B, connect, swap B, close<br/>published = A + B ports
    PubB --> Logged: connect, record, close
    Logged --> [*]
```

## `BoundInput` (`inputs.py`) and `AclResult` (`acl.py`)

Return values of the two binders, one per input:

| Type | Fields | Notes |
| --- | --- | --- |
| `BoundInput` | `name`, `contract` (the upstream `Contract`), `object`, `rows` (count through the view) | `inputs.bind` returns a list |
| `AclResult` | `name`, `accepted` (rows in the view), `quarantined` | `acl.bind` returns one |

`product` ignores both; the side effect (the temp view) is what the pipeline needs. They exist for tests
and as a seam for future reporting, such as counting ACL rows in the summary.

## `Report` (`versioning.py`)

| Member | Meaning |
| --- | --- |
| `breaking` | one `"<rule_id> at <path>"` per `ERROR`-level breaking change |
| `major_bumped` | the major part of `version` is greater after than before |
| `before_major`, `after_major` | parsed from raw YAML by `_major`, not through `Contract` |
| `ok` | `not breaking or major_bumped` |

`check(before, after)` builds one. `check_mesh(root, ref)` builds a `dict[Path, Report]`, one per
`**/contracts/*.odcs.yaml` (skipping dot-folders), with an empty `Report` for files absent at the ref.
`main` prints and turns `all(r.ok)` into the exit code.

## Module-level tables and constants

Data that drives behaviour, so a change to one of these is a behaviour change:

| Name | Module | Content | Drives |
| --- | --- | --- | --- |
| `FAMILIES` | `types` | `logicalType` to the set of normalised DuckDB type names | conformance in `gate` and `inputs`, error messages |
| `_DEFAULT_CAST` | `types` | `logicalType` to the cast target when there is no `physicalType` | `acl` casts |
| `_VALUE_FACETS` | `rules` | ordered `(facet, op)` pairs | which `logicalTypeOptions` become rules, and their order |
| `_REASONS` | `rules` | `op` to the reason sentence template | quarantine `reason` |
| `CLASSIFICATIONS` | `policies` | `public`, `internal`, `restricted` | MK-22 |
| `_UNITS` | `inputs` | SLA unit spellings to `timedelta` keywords | MK-33; an unknown unit disables the check |
| `_FAILED` | `lint`, `audit` | `(ResultEnum.failed, ResultEnum.error)` | what counts as a failed datacontract-cli run |
| `_CONTRACT_SUFFIX` | `layout` | `.odcs.yaml` | contract discovery and transform folder names |

## Who creates, reads and mutates what

| Object | Created in | Read in | Mutated | Lifetime |
| --- | --- | --- | --- | --- |
| `Product` | `run_product` | every step | never (frozen) | the run |
| `Contract` | `load` | every step | never (shared through the cache) | the process |
| `InputDecl` | `Contract.inputs()` | `_Run.execute`, `inputs`, `acl`, `policies` | never | the run |
| `RunContext` | `_Run.__init__` | `gate`, `acl`, `quarantine`, `runlog` | never | the run |
| `Rule` | `rules.row_rules`, `rules.dataset_rules` | `rules`, `gate`, `acl` | never | one call |
| `PortResult` | `gate`, `_empty_ports`, `replace` in `fail` | `_Run`, `runlog` | never (copied with `replace`) | the run |
| `GuaranteeBroken` | any step | `run_product`, `_Run.fail`, `policies.placement` (reads `detail`) | never (rebuilt to add `product`) | until reported |
| `_Run` | `run_product` | | `con`, `staged`, `published` | one `run_product` call |
| `BoundInput`, `AclResult` | binders | tests | never | one call |
| `Report` | `versioning.check` | `versioning.main` | never | one CLI call |
