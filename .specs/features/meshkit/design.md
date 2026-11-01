# meshkit Design

**Spec**: `.specs/features/meshkit/spec.md`
**Status**: Draft — awaiting approval
**Constraints honoured**: AD-001..AD-008 (`.specs/STATE.md`)

---

## Approaches Considered

All three deliver the same spec; only the enforcement engine differs.

| | Approach | Trade-off | Verdict |
| --- | --- | --- | --- |
| **A** | **DuckDB-native gate**: contract rules compiled to SQL predicates run in the product's own DuckDB connection; `datacontract test` audits the staged tables before the swap | Small, readable SQL a blog reader can follow; DuckDB-only, which is all the mesh needs | **Recommended** |
| B | ibis-based gate, as in dataproduct-sdk | Portable to Databricks, but adds a dataframe layer the series doesn't need and readers must learn | Rejected — portability is out of scope |
| C | `datacontract test` only, no in-process gate | Least code, but its results are aggregate counts: it cannot say *which* rows to quarantine, so every bad row would fail the whole publish | Rejected — loses MK-07..MK-09 |

---

## Architecture Overview

One call, `meshkit.run_product(product_dir)`, walks a fixed pipeline. Each step either passes the
run on or raises a `GuaranteeBroken` naming product, port, contract and guarantee (MK-14).

```mermaid
graph TD
    R[run.py] --> P[product.run_product]
    P --> D[discover: contracts, transforms, root, domain]
    D --> L[lint: datacontract lint per contract — MK-01]
    L --> G[policies: owner, domain, placement, classification, PII, PK, transforms — MK-02/05/21-23/35/36]
    G --> O[open RW connection to warehouse/&lt;domain&gt;.duckdb]
    O --> I[inputs.bind: upstream views — MK-19/20/25-27/33<br/>acl.bind: CSV views + ACL quarantine — MK-15-18]
    I --> X[policies.pii_propagation — MK-28]
    X --> B[gate.build_and_stage per contract, per object<br/>conform → flag → quarantine → breaker → dataset rules → stage — MK-03/04/07-12]
    B --> C[close connection]
    C --> A[audit.staged: datacontract test on staging schema — MK-13]
    A --> U[publish.swap: one transaction per contract — MK-06]
    U --> W[runlog: ops.runs + summary lines — MK-29/30]
```

The connection is closed before the audit because, for `type: duckdb`, datacontract-cli opens
the database file itself, read-only, and DuckDB refuses a second open of a file with a different
configuration in the same process. This was checked against datacontract-cli 1.2.2 (see Risks).
So publishing reopens the file, and the run proceeds as:
**build+stage every contract → close → for each contract in file-name order: audit → reopen → swap → close.**

### Where things live inside a domain database (`warehouse/<domain>.duckdb`)

| Schema | Owner | Contents |
| --- | --- | --- |
| `<server.schema>` (e.g. `products_v2`) | meshkit (publish) | Published tables — the only consumer-visible schema |
| `<server.schema>__staging` | meshkit (gate) | Clean rows awaiting audit; dropped after swap or on failure |
| `ops` | meshkit | `runs`, `<schema>__<object>__quarantine`, `acl__<input>__quarantine` |
| `till`, `recipe_book`, … | the domain | Operational source data; never read by other domains |

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| Rule → action mapping | dataproduct-sdk `src/dataproduct/contract/rules.py` | Reference: same facet table, same earliest-rule labelling and null-safety (`fill_null(False)` → `coalesce(…, false)`), re-expressed as SQL strings instead of ibis |
| WAP accounting and breaker | dataproduct-sdk `src/dataproduct/quality/wap.py` | Reference: quarantine appended **before** breaker and dataset rules; completeness invariant; "last good snapshot still serving" message |
| Input conformance (no input quarantine) | dataproduct-sdk `src/dataproduct/contract/input_conformance.py` | Reference: column presence + type family, fail fast naming the upstream |
| Type families | dataproduct-sdk `src/dataproduct/contract/shape.py` | Reference for the logicalType → DuckDB family table |
| ODCS model | `open_data_contract_standard.model.OpenDataContractStandard` (bundled with datacontract-cli) | Import: the parsed contract type everywhere |
| Contract engine | `datacontract.data_contract.DataContract` | Import: `.lint()`, `.test()` (with `data_contract=` an in-memory copy pointing at staging), `.breaking(other)` |

Nothing is copied verbatim from the SDK: its code is ibis-shaped and multi-target. meshkit
re-expresses the same ideas in plain SQL. Both are AGPL-3.0 (AD-008).

### Integration Points

| System | Integration Method |
| --- | --- |
| Domain products | `run.py` calls `meshkit.run_product(Path(__file__).parent)` and exits with its return code |
| Domain SQL | Each `transform/<stem>/<object>.sql` is one `SELECT` reading only the input views (and the domain's own operational schemas) |
| datacontract-cli | Python API in-process; never shelled out |
| git | `git show <ref>:<path>` subprocess for MK-32 only |
| Taskfile (bakehouse-mesh) | `python -m meshkit.versioning` for the breaking check |

---

## Components

All under `bakemesh/meshkit/src/meshkit/`. Tests are under `bakemesh/meshkit/tests/`.

### `errors.py`

- **Purpose**: One exception type that renders the single failure message MK-14 requires.
- **Interfaces**:
  - `class GuaranteeBroken(Exception)`: fields `guarantee: str` (e.g. `"unique"`, `"input conformance"`), `detail: str`, `product: str | None`, `port: str | None`, `contract: Path | None`; `str()` → `"<product>.<port> [<contract>] broke <guarantee>: <detail>"`.
- **Dependencies**: none.

### `layout.py`

- **Purpose**: Locates everything for a product from its folder; the only place the mesh layout is encoded.
- **Interfaces**:
  - `@dataclass(frozen) Product`: `dir`, `root` (= `dir.parents[1]`), `domain` (= `dir.parent.name`), `name` (= `dir.name`), `contracts: list[Path]` (sorted `contracts/*.odcs.yaml`).
  - `Product.transform_path(contract_path, object_name) -> Path`: `dir/transform/<stem>/<object>.sql`.
  - `Product.resolve(rel: str) -> Path`: `root / rel` (every contract path is relative to the mesh root).
- **Dependencies**: stdlib.

### `contract.py`

- **Purpose**: Load ODCS contracts and answer the questions the rest of meshkit asks of one.
- **Interfaces**:
  - `load(path: Path) -> Contract`: cached per path; wraps `OpenDataContractStandard.model_validate(yaml)`.
  - `Contract`: `path`, `odcs`, `id`, `version`, `major: int`, `status`, `domain`;
    `is_acl` (true when its single server is `type: local`, `format: csv`);
    `server` (the one server; >1 server → `GuaranteeBroken("placement")`);
    `objects() -> list[SchemaObject]`; `object(name) -> SchemaObject`;
    `custom(name, default=None)` (top-level `customProperties` lookup);
    `inputs() -> list[InputDecl]`; `threshold_pct -> float` (`quarantine_threshold_pct`, default 100).
  - `prop_custom(prop, name, default=None)`; `is_pii(prop) -> bool`.
  - `@dataclass InputDecl(name, contract: str, object: str)`.
- **Dependencies**: `open_data_contract_standard`, `pyyaml`.

### `types.py`

- **Purpose**: logicalType ↔ DuckDB type families for conformance checks and ACL casts.
- **Interfaces**:
  - `FAMILIES: dict[str, set[str]]`: string→{VARCHAR}; integer→{TINYINT, SMALLINT, INTEGER, BIGINT, HUGEINT, UTINYINT, USMALLINT, UINTEGER, UBIGINT}; number→integer ∪ {FLOAT, DOUBLE, DECIMAL}; boolean→{BOOLEAN}; date→{DATE}; timestamp→{TIMESTAMP, TIMESTAMP WITH TIME ZONE}.
  - `family_of(duckdb_type: str) -> str` (strips `DECIMAL(p,s)` precision and similar suffixes).
  - `conforms(logical: str, duckdb_type: str) -> bool`.
  - `cast_type(prop) -> str`: `physicalType` if declared, else string→VARCHAR, integer→BIGINT, number→DOUBLE, boolean→BOOLEAN, date→DATE, timestamp→TIMESTAMP.

### `rules.py`

- **Purpose**: Project one schema object's ODCS constraints into row rules and dataset rules, and compile them to DuckDB SQL (the SDK's mapping, MK-07/09/10).
- **Interfaces**:
  - `@dataclass Rule(column, op, value=None)`; `op` ∈ `not_null, >=, >, <=, <, pattern, unique, primary_key`.
  - `row_rules(obj) -> list[Rule]` in property order: `required`→`not_null`; `logicalTypeOptions` `minimum`→`>=`, `exclusiveMinimum`→`>`, `maximum`→`<=`, `exclusiveMaximum`→`<`, `pattern`→`pattern`.
  - `dataset_rules(obj) -> list[Rule]`: one `unique` per `unique: true` property; one `primary_key` over all `primaryKey: true` columns (ordered by `primaryKeyPosition`, then property order).
  - `predicate_sql(rule) -> str`: TRUE when the row passes; `pattern` → `regexp_full_match(col, '<re>')` (the whole value must match, MK-07).
  - `flag_sql(rules) -> str`: `CASE WHEN NOT coalesce(p1, false) THEN '<label1>' … ELSE NULL END`, earliest rule first.
  - `reason_sql(rules) -> str`: same shape with reason sentences.
  - `label(rule)` → `"unit_price >="`; `reason(rule)` → `"unit_price must be >= 0"`.
- **Reuses**: dataproduct-sdk `contract/rules.py` table and templates.

### `policies.py`

- **Purpose**: Global-governance checks that need no data (MK-02, MK-05, MK-21..23, MK-28, MK-35, MK-36).
- **Interfaces** (each returns `list[str]` of violations; `enforce(product, contracts)` raises one `GuaranteeBroken` listing all of them):
  - `ownership(product, c)`: has a `team` member with `role: owner`; `c.domain == product.domain` (MK-21).
  - `placement(product, c)`: output server is `type: duckdb` and its `database` is `warehouse/<product.domain>.duckdb` (MK-35).
  - `classification(c)`: output properties' `classification` ∈ {public, internal, restricted} (MK-22).
  - `pii_restricted(c)`: `pii: true` ⇒ `restricted` (MK-23; output and ACL contracts).
  - `primary_key(c)`: every output object has ≥1 `primaryKey` (MK-05).
  - `transforms_exist(product, c)` (MK-02).
  - `unique_input_names(contracts)` (MK-36).
  - `pii_propagation(own: list[Contract], upstream: dict[str, tuple[Contract, str]]) -> list[str]` (MK-28, name-based).

### `lint.py`

- **Purpose**: MK-01: run `DataContract(data_contract_file=…).lint()` per contract; collect the failed checks' `name`/`reason`.
- **Interfaces**: `lint_all(paths) -> None` (raises `GuaranteeBroken("contract lint")`).

### `inputs.py`

- **Purpose**: Make every declared upstream input available to the product's SQL as a view named after the input, through the upstream contract only (MK-19, 20, 25–27, 33).
- **Interfaces**:
  - `bind(con, product, decls: list[InputDecl]) -> list[BoundInput]`.
  - `@dataclass BoundInput(name, contract: Contract, object: str, rows: int)`.
- **Behaviour**:
  1. Load the upstream contract. `retired` → fail (MK-26). `deprecated` → `warn("<id> v<version> is deprecated[; superseded by <x>]")` (MK-25).
  2. If the upstream `database` resolves to the product's own domain file → read `"<schema>"."<physicalName>"` directly (MK-27: no attach). Otherwise `ATTACH '<abs path>' AS "up_<domain>" (READ_ONLY)`, once per upstream file.
  3. `DESCRIBE` the upstream table. A missing table, missing property or type outside the family raises `GuaranteeBroken("input conformance")`, naming the upstream `id`, `version`, object and column (MK-20).
  4. `CREATE TEMP VIEW "<name>" AS SELECT <contract columns in order> FROM …` (MK-19).
  5. Freshness (MK-33): if the upstream declares `slaProperties` `frequency` and `ops.runs` exists there, warn when the latest `published` `finished_at` is older than value×unit.
- **Dependencies**: `contract`, `types`, `errors`, `layout`.

### `acl.py`

- **Purpose**: Read an external CSV through a consumer-owned ACL contract (MK-15..18, MK-24).
- **Interfaces**: `bind(con, product, decl, run_ctx) -> AclResult(name, accepted, quarantined)`.
- **Behaviour**:
  1. Missing file → `GuaranteeBroken("external feed")` naming the path.
  2. `CREATE TEMP TABLE _raw AS SELECT * FROM read_csv('<path>', header=true, all_varchar=true)`.
  3. Header vs. contract: missing → fail listing expected and found; extra → `warn`.
  4. Typed projection: `try_cast(col AS cast_type(prop))`. A cast failure (raw not null, cast null) is a row rule `"<col> type"` with reason `"<col> must be a <logicalType>"`, evaluated before the contract's row rules.
  5. Flag rows (`rules.flag_sql`). Append flagged rows to `ops.acl__<name>__quarantine` (`quarantine.append`). Breaker on `threshold_pct`. Then `CREATE TEMP VIEW "<name>"` over the clean typed rows.

### `quarantine.py`

- **Purpose**: The quarantine envelope (MK-08) with PII masking (MK-24).
- **Interfaces**: `append(con, table: str, flagged_relation: str, columns: list[SchemaProperty], run_ctx) -> int`.
  Creates `ops."<table>"(run_id VARCHAR, audit_ts TIMESTAMP, rule VARCHAR, reason VARCHAR, payload JSON)` if missing.
  `payload = to_json({col: <value | sha256(CAST(value AS VARCHAR)) if pii>, …})`.

### `gate.py`

- **Purpose**: Build, check and stage one contract's objects (MK-03/04/07–12).
- **Interfaces**: `build_and_stage(con, product, c: Contract, run_ctx) -> list[PortResult]`.
- **Per object**:
  1. `CREATE TEMP TABLE _built AS <transform SQL>`. A SQL error → `GuaranteeBroken("transform")`, quoting the DuckDB error and file.
  2. Conformance: the columns of `_built` vs. contract properties, exact set (MK-03), then type family (MK-04).
  3. `_flagged = SELECT *, <flag_sql> AS _rule, <reason_sql> AS _reason FROM _built`.
  4. Count input / bad. `quarantine.append` the bad rows **first**. Then the breaker (MK-11). Then completeness (MK-12).
  5. Dataset rules on clean rows: `SELECT <cols>, count(*) … GROUP BY … HAVING count(*) > 1 LIMIT 1` → `GuaranteeBroken("unique"/"primary key")` naming columns and value (MK-10).
  6. `CREATE OR REPLACE TABLE "<schema>__staging"."<physicalName>" AS SELECT <contract columns> FROM _flagged WHERE _rule IS NULL`.
- **Returns** `PortResult(port, contract, input_rows, published_rows, quarantined_rows)`.

### `audit.py`

- **Purpose**: MK-13. Run datacontract-cli's own checks against the staged rows.
- **Interfaces**: `staged(product, c: Contract) -> None` (raises `GuaranteeBroken("datacontract test")` listing failed check names and reasons).
- **How**: deep-copy `c.odcs`, set the server's `database` to the absolute path and its `schema` to `<schema>__staging`, then `DataContract(data_contract=copy).test()`. A result other than `passed` fails. Requires that no connection to the domain file is open (Architecture).

### `publish.py`

- **Purpose**: MK-06. Atomically replace a contract's published tables from staging.
- **Interfaces**: `swap(con, c: Contract) -> None`: `BEGIN; CREATE SCHEMA IF NOT EXISTS; CREATE OR REPLACE TABLE "<schema>"."<t>" AS SELECT * FROM "<schema>__staging"."<t>"` per object; `DROP SCHEMA "<schema>__staging" CASCADE; COMMIT`. `discard(con, c)` drops the staging schema on failure.

### `runlog.py`

- **Purpose**: MK-29/30.
- **Interfaces**: `record(con, product, results: list[PortResult], status, error) -> None` (creates `ops.runs` if missing); `summary(results, acl_results, error) -> list[str]`; `warn(msg)` writes `"meshkit: warning: <msg>"` to stderr.

### `product.py`

- **Purpose**: The public entry point. Orchestrates the pipeline above and turns any `GuaranteeBroken` into exit code 1 with one stderr line (MK-14).
- **Interfaces**: `run_product(product_dir: Path) -> int`; re-exported as `meshkit.run_product`.
- **Failure handling**: every exception path discards staging, records `failed` in `ops.runs` (opening the connection if needed) and keeps quarantine rows already committed. Published tables are only touched inside `publish.swap`'s transaction, so they stay unchanged.

### `versioning.py`

- **Purpose**: MK-31/32. The breaking-change check.
- **Interfaces**:
  - `@dataclass Report(breaking: list[str], major_bumped: bool)`; `ok = not breaking or major_bumped`.
  - `check(before: Path, after: Path) -> Report`: `DataContract(before).breaking(DataContract(after))`; `breaking` = every `summary` entry with `level == ERROR`, rendered `"<rule_id> at <path>"`; `major_bumped` compares the semver majors of `version`.
  - `check_mesh(root: Path, ref="main") -> dict[Path, Report]`: for each `**/contracts/*.odcs.yaml`, `git -C root show <ref>:<repo-relative path>` into a temp file; missing at the ref → an empty `Report`.
  - `main(argv)`: `python -m meshkit.versioning [--ref REF] | --before A --after B`. Prints every breaking entry, marked `allowed (major <a> → <b>)` when bumped, and exits 1 when any report is not `ok`.

---

## Data Models

### Contract extensions (ODCS `customProperties`, all optional unless stated)

```yaml
# top level of an output or ACL contract
customProperties:
  - property: quarantine_threshold_pct   # float, default 100
    value: 5
  - property: superseded_by              # path relative to the mesh root; shown in the MK-25 warning
    value: catalog/products/contracts/products.v2.odcs.yaml
  - property: inputs                     # list, unioned across the product's contracts
    value:
      - name: transactions               # the view name the product's SQL reads
        contract: ordering/transactions/contracts/transactions.v1.odcs.yaml
        object: transactions
# per property
classification: restricted                # required on output properties: public | internal | restricted
customProperties:
  - property: pii
    value: true
```

### Runtime records

```python
@dataclass
class RunContext:
    run_id: str            # uuid4 hex
    audit_ts: datetime     # one value per run (MK-08)
    started_at: datetime

@dataclass
class PortResult:
    port: str              # "<schema>.<object>"
    contract: Contract
    input_rows: int
    published_rows: int
    quarantined_rows: int
```

### Tables meshkit owns (in each domain database)

| Table | Columns |
| --- | --- |
| `ops.runs` | `run_id VARCHAR, product VARCHAR, port VARCHAR, contract_id VARCHAR, contract_version VARCHAR, started_at TIMESTAMP, finished_at TIMESTAMP, input_rows BIGINT, published_rows BIGINT, quarantined_rows BIGINT, status VARCHAR, error VARCHAR` |
| `ops."<schema>__<object>__quarantine"`, `ops."acl__<input>__quarantine"` | `run_id VARCHAR, audit_ts TIMESTAMP, rule VARCHAR, reason VARCHAR, payload JSON` |

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| Lint / policy violation | Raised before the domain database is opened or any data is read (no ACL, input or transform runs); the failure handler then opens the database and records one `failed` row per output port in `ops.runs` (MK-29) | `meshkit: <product> broke contract lint: …`, exit 1; published tables untouched, a `FAILED: …` summary line per port |
| Output contracts that cannot be loaded at all | `_output_contracts` skips a contract that fails to load, so no ports are known | No `ops.runs` row and no summary line for that product (MK-29/MK-30 do not apply without ports); the single stderr message still appears, exit 1 |
| Upstream missing/non-conforming, retired | Raised in `inputs.bind`, before transforms | Message names upstream id, version, object, column; exit 1 |
| External CSV missing / header broken | Raised in `acl.bind` | Message lists expected vs found columns; exit 1 |
| ACL or port over threshold | Quarantine committed, then raise | Bad rows inspectable in `ops`; published unchanged |
| Transform SQL error, column mismatch | Raised in `gate`, staging discarded | Message quotes DuckDB error / column lists |
| Duplicate key | Raised in `gate` with one duplicated value | Published unchanged |
| `datacontract test` fails on staging | Raised in `audit`, staging discarded on reopen | Each failed check's name and reason listed |
| DuckDB lock held by another process | DuckDB's IO error wrapped as `GuaranteeBroken("storage")` | "is another product running?" hint; exit 1 |
| Unexpected exception | Re-raised after recording `failed` in `ops.runs` | Traceback (a meshkit bug, not a contract breach) |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| datacontract-cli opens `type: duckdb` databases itself, read-only; DuckDB refuses a second same-process open with a different config | `datacontract/engines/ibis/connections/connect.py:548` (`_connect_duckdb_database`) | Audit fails with a connection error if meshkit's connection is open | Verified by probe; pipeline closes the connection before `audit.staged` and reopens to publish |
| DuckDB refuses to ATTACH a file already open in the process ("Unique file handle conflict") | DuckDB 1.5 behaviour (probe) | A same-domain input attached a second time would fail | MK-27 path reads same-file inputs directly; one attach per upstream file |
| `datacontract lint` does not validate `classification` values | datacontract-cli 1.2.2 (probe: `secret-sauce` passed) | A bad classification would slip through | `policies.classification` (MK-22) |
| `datacontract test` type checks on DECIMAL vs `logicalType: number` | datacontract-cli checks | A spurious audit failure on money columns | Declare `physicalType` on money columns; covered by an integration test in the gate task |
| Relative `database` paths resolve against the CWD in datacontract-cli | `connect.py:556` | `datacontract lint` passes, but `test` from another CWD finds no file | `audit.staged` always passes an absolute path; Taskfile runs from the mesh root |
| PII propagation is name-based | MK-28 | A renamed PII column escapes the check | Documented limitation in the spec and in `docs/contracts.md` |
| Floating-point equality in quality SQL | bakehouse `total_price = quantity × unit_price` | Spurious failure | Money as `DECIMAL(10,2)` (bakehouse design) |

---

## Tech Decisions

| Decision | Choice | Rationale |
| --- | --- | --- |
| Enforcement engine | SQL strings in DuckDB (approach A) | Readable in posts; DuckDB-only scope |
| Audit target | Staged tables via an in-memory contract copy (`DataContract(data_contract=…)`) | A true Write-Audit-Publish with datacontract-cli as the auditor (AD-002) |
| Order of contract work | Stage all, then audit+publish per contract in file-name order | Inputs bound once; the close/reopen is forced by the audit anyway |
| Mesh root | `product_dir.parents[1]` | Layout is fixed (`<root>/<domain>/<product>`); no marker file needed |
| Breaking-check entry | `python -m meshkit.versioning` | One module entry point, not a CLI framework |
| Python / pins | Python ≥3.12; `datacontract-cli[duckdb]>=1.2.2,<1.3`, `pyyaml>=6`; build backend hatchling | Versions verified by probe; DuckDB comes from datacontract-cli (`>=1.5,<1.6`) |
