# meshkit Specification

**Scope:** Large · **Status:** Confirmed · **Date:** 2026-10-25

## Problem Statement

Domain teams in the mesh publish data products whose promises (schema, quality, ownership, PII,
versioning) are written down as ODCS data contracts. A contract nobody enforces is documentation,
and domain teams should not have to write the enforcement themselves. meshkit is the self-serve
platform's **library product**: a Python package every domain installs as a versioned dependency,
which reads a product's ODCS contracts and enforces them on DuckDB — at the product's output port
(Open Host Service + Published Language), at its input ports (consuming another domain through that
domain's contract), and at its Anti-Corruption Layer (an external CSV checked against a contract the
consumer owns alone).

## Goals

- [ ] A domain team turns SQL transforms + ODCS contracts into a gated, published data product by
      writing only a thin Python entry point that calls meshkit — zero enforcement code in domains.
- [ ] Every guarantee a contract declares in the supported set (MK-07..MK-10, MK-21..MK-24) is
      enforced on every run; a run that cannot honour the contract publishes nothing.
- [ ] datacontract-cli is the contract engine wherever it covers the need: parsing (its ODCS model),
      `lint`, `test` (the audit before publish) and `breaking`.

## Out of Scope

| Feature | Reason |
| --- | --- |
| CLI, scaffolding, templates, codegen (the SDK's `init`/`explain`/`docs`/…) | Explicitly excluded by the user; domains call meshkit's Python API |
| Sample-data generation | Belongs to the domains' product folders, never to the platform |
| Databricks / ibis / any target other than DuckDB | Domains run on DuckDB; external data is CSV |
| Incremental / merge publish, view and API port shapes | Full-refresh table ports are enough for the series |
| Access control, authentication, row-level security | Local files; PII is declared and enforced in data, not by grants |
| Emitting OpenLineage or any events | No lineage backend in the mesh |
| Publishing meshkit to PyPI | Consumed from the uv workspace by version constraint |
| CI workflows | Decided: no CI |
| Deriving the run order of the mesh from contracts | Orchestration is the bakehouse-mesh Taskfile (see that spec) |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Where meshkit lives | `bakemesh/meshkit/` (src layout, package `meshkit`) | A folder beside the domain folders, as the platform sits beside domains in the figure | y |
| How domains get meshkit | uv workspace rooted at `bakemesh/`; each domain is a member whose `pyproject.toml` depends on `meshkit` by version range (`>=0.1,<0.2`) | Treats meshkit as a released library product, not shared source | y (user) |
| Contract engine | `datacontract-cli[duckdb]` `>=1.2.2,<1.3`; contracts parsed with its bundled `open-data-contract-standard` model | User: "datacontract-cli is the major library"; 1.2.2 verified to lint/test/breaking against `type: duckdb` | y |
| ODCS version written in contracts | `apiVersion: v3.1.0` | Verified with `datacontract lint` 1.2.2; matches the SDK | y |
| Publish mode | Full refresh: each run replaces every published table of the product atomically | Sample data is regenerated deterministically; no history to merge | y |
| Where a product reads/writes | Output: the contract's `servers` entry of `type: duckdb` (`database` = `warehouse/<domain>.duckdb`, `schema` = product schema), table = schema object's `physicalName`. All paths are relative to `bakemesh/` | Contract is the placement source (no config file), mirroring the SDK | y (user, layout) |
| Where a product declares its inputs | Top-level `customProperties` → `property: inputs` in any of the product's contracts; unioned across them | Inputs are part of the product's published lineage, as in the SDK's `openlineage` property, but simpler | y |
| Rule → action mapping | Same as the SDK's `dp_semantics: 1` table (see MK-07, MK-09) plus composite primary key as a dataset rule | Proven mapping; the series' readers can compare | y |
| PII interpretation of "Declare PII" | PII is declared per property (`classification` + `customProperties: pii: true`) and meshkit enforces the declaration itself: MK-21..MK-24 | Declaring without checking would be documentation; these checks are cheap and visible | y |
| Contract lint strictness | meshkit checks `classification` values itself (MK-22) | Verified: `datacontract lint` 1.2.2 accepts any `classification` string | y |
| `datacontract test` on a CSV ACL | Not run; the ACL check is in-process (MK-15..MK-18) | `test` fails the whole feed on any bad row, but the ACL must quarantine row-level problems | y |
| Concurrency | Products run sequentially; meshkit does not coordinate concurrent writers | DuckDB allows one writer per file; the Taskfile runs products in order | y |
| Freshness | Warn-only (P3), never fails a run | ODCS `slaProperties` is advisory for the series' purposes | y |

**Open questions:** none — all rows confirmed 2026-10-25.

---

## Glossary

- **Product** — a folder `<domain>/<product>/` with `contracts/`, `transform/*.sql`, `run.py`.
- **Output port** — a schema object of one of the product's own contracts (excluding ACL contracts).
- **Input** — an entry of the `inputs` custom property: `{name, contract, object}` where `contract`
  is the path (relative to `bakemesh/`) of another product's contract file.
- **ACL contract** — a contract in the product's `contracts/` whose server is `type: local`,
  `format: csv`; it describes an external feed in the provider's vocabulary and is owned by the
  consumer alone.
- **Run** — one call of meshkit's product entry point, identified by a `run_id` (UUID4).

---

## User Stories

### P1: Run a product through the contract gate ⭐ MVP

**User Story**: As a domain data engineer, I want to call one meshkit function with my product
folder so that every output port is built from my SQL, audited against my contract and published
only if it honours it.

**Why P1**: This is the platform's core promise; every other story plugs into it.

**Acceptance Criteria**:

1. **MK-01** WHEN a run starts THEN meshkit SHALL run `datacontract lint` on every contract in the
   product's `contracts/` folder and, if any fails, SHALL stop before reading any data, naming the
   contract file and the lint error.
2. **MK-02** WHEN a contract output port has no transform file
   `transform/<contract file stem>/<object name>.sql` (stem = file name without `.odcs.yaml`, e.g.
   `transform/products.v2/products.sql`) THEN meshkit SHALL stop before reading data, naming the
   missing file.
3. **MK-03** WHEN a transform's result lacks a column the contract object declares, or has a column
   it does not declare, THEN meshkit SHALL fail the run before staging, naming the port and the
   missing/extra columns.
4. **MK-04** WHEN a transform column's DuckDB type is not in the type family of the property's
   `logicalType` (string→VARCHAR; integer→integer types; number→integer, decimal or floating types;
   boolean→BOOLEAN; date→DATE; timestamp→TIMESTAMP/TIMESTAMPTZ) THEN meshkit SHALL fail the run
   before staging, naming the port, column, expected family and actual type.
5. **MK-05** WHEN a table port declares no property with `primaryKey: true` THEN meshkit SHALL
   refuse the run naming the port.
6. **MK-06** WHEN every port of a contract passes the gate THEN meshkit SHALL replace all of that
   contract's published tables in one DuckDB transaction, so a reader sees either every old table or
   every new one.
7. **MK-07** WHEN a row violates a row rule — `required: true` (null), `logicalTypeOptions.minimum`,
   `exclusiveMinimum`, `maximum`, `exclusiveMaximum` or `pattern` — THEN meshkit SHALL keep that row
   out of the published table, append it to the quarantine table (MK-08) and publish the remaining
   rows. A `pattern` SHALL match the whole value (full match, as if anchored `^(?:…)$`): a value that
   only contains a match, e.g. `abc1234x` under `[0-9]{4}`, violates the rule.
8. **MK-08** WHEN a row is quarantined THEN meshkit SHALL append one row to
   `ops.<schema>__<object>__quarantine` in the product's domain database with columns `run_id`,
   `audit_ts` (one value per run), `rule` (machine label, e.g. `unit_price >=`), `reason` (sentence,
   e.g. `unit_price must be >= 0`) and `payload` (the row as JSON); the rule reported SHALL be the
   first violated rule in contract property order.
9. **MK-09** WHEN a value compared by `minimum`/`maximum`/`exclusive*`/`pattern` is null THEN the row
   SHALL be quarantined (never silently dropped and never published).
10. **MK-10** WHEN a column with `unique: true` has a duplicate value, OR the tuple of `primaryKey`
    columns has a duplicate, THEN meshkit SHALL fail the run and publish nothing for that contract,
    naming the port, the key column(s) and one duplicated key value. NULLs are not duplicates: only
    repeated non-null values of a `unique: true` column count, and a `primaryKey` tuple containing
    any NULL is never counted as a duplicate. (A NULL in a `required` column is quarantined by MK-07,
    not failed here.)
11. **MK-11** WHEN quarantined rows / input rows × 100 for a port exceeds the contract's
    `customProperties` → `quarantine_threshold_pct` (default 100 when absent) THEN meshkit SHALL fail
    the run and publish nothing for that contract; the quarantined rows SHALL remain appended.
12. **MK-12** WHEN published + quarantined rows ≠ input rows for a port THEN meshkit SHALL fail the
    run naming the three counts.
13. **MK-13** WHEN a port's clean rows are staged THEN meshkit SHALL run `datacontract test` against
    the staged rows (the contract's own checks, not meshkit's) before publishing; WHEN it reports any
    failed check THEN meshkit SHALL publish nothing for that contract and SHALL name each failed
    check.
14. **MK-14** WHEN a run fails at any step THEN the tables previously published by that product
    SHALL be unchanged and the run SHALL exit non-zero with one message naming product, port,
    contract file and the failed guarantee.

**Independent Test**: A fixture product with one contract and one SQL transform producing a null,
an out-of-range value and a duplicate key: each case lands in quarantine or fails the run exactly as
above, and a clean fixture publishes.

---

### P1: Consume another product through its contract ⭐ MVP

**User Story**: As a domain data engineer, I want to name the upstream contract I depend on, not
its storage, so that I read exactly what the producer promises and fail fast when it breaks that
promise.

**Why P1**: The mesh's interfaces are the contracts; without this, consumers couple to storage.

**Acceptance Criteria**:

1. **MK-19** WHEN a product declares an input `{name, contract, object}` THEN meshkit SHALL resolve
   the upstream table from that contract's `type: duckdb` server (`database`, `schema`) and the
   object's `physicalName`, attach the upstream database read-only, and expose to the product's SQL a
   view named `<name>` whose columns are exactly the upstream object's contract properties, in
   contract order — no undeclared upstream column is reachable.
2. **MK-20** WHEN the upstream table is missing, or lacks a contract property, or a column's type is
   outside the property's type family (MK-04 table) THEN meshkit SHALL fail before running any
   transform, naming the upstream contract `id`, `version`, object and column; meshkit SHALL NOT
   quarantine upstream rows.
3. **MK-25** WHEN the upstream contract's `status` is `deprecated` THEN meshkit SHALL print a warning
   naming the upstream contract and, if present, its `customProperties` → `superseded_by` value, and
   continue.
4. **MK-26** WHEN the upstream contract's `status` is `retired` THEN meshkit SHALL fail before running
   any transform, naming it.
5. **MK-27** WHEN the input lives in the same domain database the product writes to THEN reading it
   SHALL succeed under the same guarantees (no second attach of an already open file).

**Independent Test**: Two fixture products, A publishes, B declares A's contract as input: B's SQL
sees exactly A's contract columns; renaming a column in A's published table directly makes B fail
before its transform with a message naming A's contract.

---

### P1: Anti-Corruption Layer for an external CSV ⭐ MVP

**User Story**: As a domain data engineer consuming a feed I cannot negotiate, I want to describe it
in a contract I own so that a provider change stops at my boundary and bad rows never enter my
model.

**Why P1**: The figure's only external relationship; the Catalog domain depends on it.

**Acceptance Criteria**:

1. **MK-15** WHEN a product declares an input whose `contract` is an ACL contract THEN meshkit SHALL
   read the CSV at the server's `path` and expose a view `<name>` with the ACL contract's property
   names cast to their declared types — the product's SQL performs the translation into its own model.
2. **MK-16** WHEN the CSV header lacks a property of the ACL contract THEN meshkit SHALL fail before
   any transform, listing expected vs. found columns; WHEN the header has extra columns THEN meshkit
   SHALL ignore them and print a warning naming them.
3. **MK-17** WHEN a CSV value cannot be cast to its declared type, or a row violates a row rule
   (MK-07 set) of the ACL contract THEN that row SHALL be appended to
   `ops.acl__<input name>__quarantine` (MK-08 envelope) and excluded from the view.
4. **MK-18** WHEN the ACL quarantine share exceeds the ACL contract's `quarantine_threshold_pct`
   THEN the run SHALL fail before any transform; WHEN the CSV file is missing THEN the run SHALL fail
   naming the path.

**Independent Test**: A fixture CSV with one renamed column fails fast; with one non-numeric value
and one null required value, both rows land in ACL quarantine and the view has the rest.

---

### P1: PII and ownership policies ⭐ MVP

**User Story**: As global governance, I want every published column to say how sensitive it is and
every contract to name its owner so that PII cannot be published or copied without being declared.

**Why P1**: User decision: contracts declare PII.

**Acceptance Criteria**:

1. **MK-21** WHEN a contract has no `team` member with `role: owner`, or its `domain` differs from
   the product's domain folder name THEN meshkit SHALL refuse the run naming the contract.
2. **MK-22** WHEN an output-port property has no `classification`, or one outside
   {`public`, `internal`, `restricted`} THEN meshkit SHALL refuse the run naming the property.
3. **MK-23** WHEN a property declares `customProperties` → `pii: true` and its `classification` is
   not `restricted` THEN meshkit SHALL refuse the run naming the property.
4. **MK-24** WHEN a row containing a `pii: true` column is quarantined (output or ACL) THEN the
   `payload` SHALL hold the SHA-256 hex digest of that column's value instead of the value.
5. **MK-35** WHEN a contract does not have exactly one server, or an output contract's server is not
   `type: duckdb` with `database: warehouse/<domain>.duckdb` (the product's domain folder) THEN
   meshkit SHALL refuse the run naming the contract and the server found; WHEN an upstream contract
   does not have exactly one server THEN the run SHALL fail with the `placement` guarantee.
6. **MK-36** WHEN an input name is declared more than once across a product's contracts THEN meshkit
   SHALL refuse the run naming the input and every contract that declares it.

**Independent Test**: Fixture contracts missing an owner, a classification, or pairing `pii: true`
with `internal` are each refused; a quarantined row with an email shows a 64-char hex digest.

---

### P2: PII cannot be laundered downstream

**User Story**: As global governance, I want a consumer that republishes an upstream PII column to
declare it as PII too, so that the flag travels with the data.

**Why P2**: Strengthens MK-21..24 across boundaries; not needed for a first publish.

**Acceptance Criteria**:

1. **MK-28** WHEN a product reads an input whose contract property `P` is `pii: true`, and the
   product publishes a property with the same name `P` not declared `pii: true` THEN meshkit SHALL
   refuse the run naming both contracts and the property. (Name-based: a renamed column is not
   tracked — documented limitation.)

---

### P2: Run log

**User Story**: As a domain data engineer, I want every run recorded in my domain database so that I
and my consumers can see what was published, when and how.

**Acceptance Criteria**:

1. **MK-29** WHEN a run ends (success or failure) THEN meshkit SHALL append one row per output port to
   `ops.runs` with `run_id`, `product`, `port`, `contract_id`, `contract_version`, `started_at`,
   `finished_at`, `input_rows`, `published_rows`, `quarantined_rows`, `status`
   (`published`|`failed`) and `error` (null on success). WHEN a row has status `failed` THEN its
   `published_rows` SHALL be 0 (nothing of that port was published by this run), while `input_rows`
   and `quarantined_rows` SHALL keep the counts of a port whose rows were staged before the failure
   (e.g. the audit failed, or a later contract failed) and SHALL be 0 for a port that had not
   finished staging (e.g. a feed, transform or gate failure, including an over-threshold port, whose
   quarantined rows nevertheless stay appended per MK-11).
2. **MK-30** WHEN a run ends THEN meshkit SHALL print one summary line per port:
   `<product>.<port> v<version>: published N, quarantined M` or `… FAILED: <reason>`.

---

### P2: Breaking-change check

**User Story**: As a producer, I want a breaking contract change that keeps its major version to be
caught so that consumers pinned to that major never break silently.

**Acceptance Criteria**:

1. **MK-31** WHEN meshkit compares two versions of a contract (before, after) and
   `datacontract breaking` reports a breaking change, AND the major part of `version` is unchanged,
   THEN the check SHALL fail listing the breaking changes; WHEN the major was bumped, or there are no
   breaking changes, THEN it SHALL pass.
2. **MK-32** WHEN the check is run for the mesh THEN each contract file SHALL be compared with its
   copy at git ref `main` (default; overridable); a file absent at that ref SHALL pass as new.

---

### P3: Freshness warning

**Acceptance Criteria**:

1. **MK-33** WHEN an input's upstream contract declares `slaProperties` `frequency` (value + unit) and
   the upstream's latest `published` run in `ops.runs` is older than that THEN meshkit SHALL print a
   warning naming the upstream and the age, and continue.

---

### P2: Transform isolation

**User Story**: As a consumer's governance, I want a transform to read another product only through
its input ports so that a producer's contract is the only coupling between them.

**Why P2**: MK-19 exposes only the contract's columns, but without this a transform's SQL could still
reach around the view.

**Acceptance Criteria**:

1. **MK-34** WHEN a transform runs THEN meshkit SHALL let its SQL read only the product's declared
   inputs, by their names, and the tables and views of the domain database's operational schemas
   (every schema except `ops`, the staging schemas and the schemas the domain's products publish),
   and SHALL NOT let it attach a database, read a file or load an extension. WHEN the SQL reads
   anything else (another domain's database, a column an input's contract does not declare, a
   published or staging schema, `ops`, a file) THEN the run SHALL fail with the `transform` guarantee
   per MK-14, quoting the transform file and the DuckDB error, before anything is staged. WHEN
   meshkit cannot load a contract of a product in the domain, so cannot tell which schemas the domain
   publishes, THEN it SHALL fail the run with the `transform isolation` guarantee naming the file.

**Independent Test**: A fixture transform that selects from `up_<domain>.<schema>.<table>` of its
upstream, from a sibling product's published table or from `read_csv(...)` fails with
`broke transform` and the published tables are unchanged; one that reads only its inputs and
`till`-style operational tables publishes.

---

## Edge Cases

- WHEN a transform result has zero rows THEN meshkit SHALL publish an empty table (MK-11 does not
  trip: 0 of 0 quarantined).
- WHEN the quarantine table does not exist yet THEN meshkit SHALL create it on first quarantine.
- WHEN a transform's SQL raises THEN the run SHALL fail per MK-14, quoting the DuckDB error and the
  transform file.
- WHEN a product writes two contracts (e.g. v1 and v2 of the same data) THEN every contract SHALL be
  built and staged first, then audited and published one contract at a time in file-name order; a
  failure SHALL stop the run without unpublishing a contract already published in that run.

---

## Implicit-Requirement Dimensions

| Dimension | Resolution |
| --- | --- |
| Input validation & bounds | MK-01..05, MK-15..18, MK-19..20 |
| Failure / partial failure | MK-06, MK-11..14; edge case for multi-contract products |
| Idempotency / retry | Full refresh: re-running with the same inputs publishes identical tables; quarantine is an append-only ledger keyed by `run_id` |
| Auth boundaries & rate limits | N/A because everything is local files; access control is out of scope; what a transform may read is MK-34 |
| Concurrency / ordering | Assumption: sequential runs; DuckDB enforces one writer and its error is surfaced per MK-14 |
| Data lifecycle / expiry | N/A because quarantine and run log are retained until the warehouse is wiped (bakehouse-mesh `clean` task) |
| Observability | MK-29, MK-30 |
| External-dependency failure | MK-18 (missing CSV), MK-20 (missing upstream table) |
| State transitions | MK-25, MK-26 (contract `status`), MK-31 (version bump) |

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| MK-01..MK-14 | P1: Contract gate | Design | Pending |
| MK-15..MK-18 | P1: ACL | Design | Pending |
| MK-19, MK-20, MK-25..MK-27 | P1: Consume through contract | Design | Pending |
| MK-21..MK-24, MK-35, MK-36 | P1: PII & ownership | Design | Pending |
| MK-28 | P2: PII propagation | Design | Pending |
| MK-29, MK-30 | P2: Run log | Design | Pending |
| MK-31, MK-32 | P2: Breaking-change check | Design | Pending |
| MK-33 | P3: Freshness | Design | Pending |
| MK-34 | P2: Transform isolation | Design | Pending |

**Coverage:** 34 total, 0 mapped to tasks, 34 unmapped ⚠️ (tasks not yet written)

---

## Success Criteria

- [ ] Every ID above has at least one meshkit test asserting its spec-defined outcome.
- [ ] The bakehouse mesh runs end to end with domains containing no enforcement code (only SQL,
      contracts, sample generators and a `run.py` of a few lines).
