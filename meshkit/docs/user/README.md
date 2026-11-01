# meshkit user guide

meshkit runs one data product: it reads the product's ODCS data contracts, builds the tables the
contracts describe with the product's own SQL, checks every row and table against the contracts, and
publishes only what passes. It does this on DuckDB, one database file per domain. A domain team writes
contracts and SQL; meshkit does all the checking.

This guide covers how to set up a product, run it, and read what meshkit reports. The full reference
of contract fields and the guarantee each one triggers is in [docs/contracts.md](../../../docs/contracts.md).
How the Bakehouse mesh's products are wired together is in [docs/architecture.md](../../../docs/architecture.md).

## Contents

- [Set up a product](#set-up-a-product)
- [Run a product](#run-a-product)
- [Features](#features)
- [Reading the output](#reading-the-output)
- [Inspecting runs and quarantined rows](#inspecting-runs-and-quarantined-rows)
- [Checking a contract change for breaking changes](#checking-a-contract-change-for-breaking-changes)
- [When a run fails](#when-a-run-fails)
- [Limitations](#limitations)

## Set up a product

### Add meshkit to your domain package

meshkit is not published to PyPI or any other package index. You install it from a clone of this
repository, where it is a member of the repository's [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/):
one environment shared by meshkit and every domain, with each domain using meshkit straight from the
clone. So your domain lives in the clone too. The steps below add a new domain, `delivery`.

1. Clone the repository and create the domain's folder at the mesh root, the clone's top folder:

   ```sh
   git clone <repository URL> bakemesh
   cd bakemesh
   mkdir delivery
   ```

   ```text
   bakemesh/                    the mesh root
   ├── pyproject.toml           the workspace: lists meshkit and every domain (step 2)
   ├── meshkit/
   ├── catalog/
   ├── ...
   └── delivery/                your new domain
       ├── pyproject.toml       the domain package (step 3)
       └── README.md            what the domain does (step 5)
   ```

2. Open the root `pyproject.toml`, the one in `bakemesh/` itself, not in a domain folder. Find
   `[tool.uv.workspace]` and add your folder's name to the end of `members`:

   ```toml
   [tool.uv.workspace]
   members = ["meshkit", "catalog", "ordering", "recommendations", "marketing", "procurement", "delivery"]
   ```

   Each entry is a folder path relative to the mesh root. uv ignores a domain folder missing from
   `members`: its dependencies are not installed, and any `uv` command run inside it fails with
   `` meshkit references a workspace in `tool.uv.sources` [...], but is not a workspace member ``.

3. Create `delivery/pyproject.toml`:

   ```toml
   [project]
   name = "delivery"                       # unique within the workspace
   version = "0.1.0"
   requires-python = ">=3.12"
   dependencies = ["meshkit>=0.1,<0.2"]    # the meshkit versions this domain works with

   [tool.uv.sources]
   meshkit = { workspace = true }          # take meshkit from this clone
   ```

   Without the `[tool.uv.sources]` entry, uv looks for `meshkit` on PyPI, where this library is not
   published, and the install fails.

4. From the mesh root, install the workspace, then check from inside the domain folder that it is a
   member and can import meshkit:

   ```sh
   uv sync --all-packages                      # or: task setup
   cd delivery
   uv run python -c "import meshkit; print(meshkit.__file__)"
   ```

   The path printed is inside the clone's `meshkit/src/`. If uv instead reports that `meshkit` is not
   a workspace member, go back to step 2.

5. Write `delivery/README.md`: a `# Delivery` title, then a paragraph saying what the domain does and
   who owns its products. meshkit does not read it. [meshportal](../../../meshportal/README.md) shows
   that first paragraph in the domain's panel when you select its bubble in the lineage graph; without
   a README the panel says `No README for this domain.`

meshkit needs Python 3.12 or newer and brings datacontract-cli and DuckDB with it.

### Lay out the product folder

meshkit works out everything from where the product folder sits, so the layout is fixed:

```text
<mesh root>/
├── <domain>/                              e.g. ordering
│   └── <product>/                         e.g. transactions
│       ├── run.py                         hands the folder to meshkit
│       ├── contracts/
│       │   ├── <name>.v<major>.odcs.yaml  one output contract per published major version
│       │   └── <name>.acl.odcs.yaml       optional: an external CSV feed (see "Read an external CSV")
│       └── transform/
│           └── <name>.v<major>/           the contract's file name without .odcs.yaml
│               └── <object>.sql           one SELECT per schema object of that contract
└── warehouse/                             created by meshkit
    └── <domain>.duckdb                    one database per domain
```

In this repository, `catalog/products` publishes two major versions, each with two schema objects
(shown with only the files meshkit reads):

```text
catalog/products/
├── run.py
├── contracts/
│   ├── products.v1.odcs.yaml     major version 1 (deprecated)
│   └── products.v2.odcs.yaml     major version 2
└── transform/
    ├── products.v1/              the SQL of products.v1.odcs.yaml
    │   ├── products.sql          builds its schema object products
    │   └── recipe_lines.sql      builds its schema object recipe_lines
    └── products.v2/              the SQL of products.v2.odcs.yaml
        ├── products.sql
        └── recipe_lines.sql
```

- The **mesh root** is the folder two levels above the product folder. Every path written inside a
  contract (`servers[].database`, an ACL `path`, `inputs[].contract`, `superseded_by`) is relative to it.
- The **domain** is the name of the product's parent folder. Each contract's `domain` must match it.
- The product publishes into `warehouse/<domain>.duckdb`. meshkit creates the folder and the file on
  the first run.

### Write `run.py`

```python
from pathlib import Path

import meshkit

if __name__ == "__main__":
    raise SystemExit(meshkit.run_product(Path(__file__).parent))
```

`meshkit.run_product(product_dir)` is meshkit's only public function. It returns `0` when every
contract was published and `1` when a guarantee was broken, so passing the result to `SystemExit` gives
the process the right exit code.

### Write a contract

An output contract needs, besides valid ODCS:

- a `team` member with `role: owner`, and `domain` set to the domain folder's name;
- exactly one server: `type: duckdb`, `database: warehouse/<domain>.duckdb`, and the `schema` to
  publish into;
- on every property, a `classification` of `public`, `internal` or `restricted`;
- on every schema object, at least one property with `primaryKey: true`;
- a `description.purpose` saying what the product is for (MK-37), and a `description` on every
  property (MK-38). `usage`, `limitations` and the contract's `tags` are optional; they help people
  find the product in [meshportal](../../../meshportal/README.md).

A minimal example (`ordering/franchises/contracts/franchises.v1.odcs.yaml`, shortened):

```yaml
apiVersion: v3.1.0
kind: DataContract
id: ordering.franchises
name: Franchises
version: 1.0.0
status: active
domain: ordering
description:
  purpose: "One row per franchise that runs a till: its name, where it is and its size."
tags: [source-aligned, franchise, location]
team:
  - username: ordering-team
    role: owner
servers:
  - server: local
    type: duckdb
    database: warehouse/ordering.duckdb
    schema: franchises
schema:
  - name: franchises
    properties:
      - name: franchise_id
        description: Unique identifier of the franchise.
        logicalType: integer
        classification: public
        primaryKey: true
        required: true
        unique: true
      - name: city
        description: The city the franchise is in.
        logicalType: string
        classification: public
        required: true
```

Each schema object becomes one table, named by its `physicalName` or, without one, by its `name`.
That table is an **output port** of the product. meshkit names a port `<schema>.<object>` in its
messages, its summary lines and `ops.runs`, using the object's `name`.

### Write the transform

For each schema object, write one `SELECT` in `transform/<contract file stem>/<object>.sql`. It must
return exactly the object's properties, no more and no fewer, in any column order. Each column must be
in the type family of its `logicalType`:

| `logicalType` | DuckDB types accepted                                                                                 |
| ------------- | ----------------------------------------------------------------------------------------------------- |
| `string`      | `VARCHAR`                                                                                             |
| `integer`     | `TINYINT`, `SMALLINT`, `INTEGER`, `BIGINT`, `HUGEINT`, `UTINYINT`, `USMALLINT`, `UINTEGER`, `UBIGINT` |
| `number`      | the integer types, `FLOAT`, `DOUBLE`, `DECIMAL`                                                       |
| `boolean`     | `BOOLEAN`                                                                                             |
| `date`        | `DATE`                                                                                                |
| `timestamp`   | `TIMESTAMP`, `TIMESTAMP WITH TIME ZONE`                                                               |

The SQL runs in a [sandbox](#transform-isolation), so it can read only:

- every declared input, by its name, with exactly the columns its contract declares;
- the tables and views of the domain's own operational schemas, by schema and table name (Ordering's
  transforms read `till.*`).

Anything else fails the run with `transform`: another domain's database, a column an input's contract
does not declare, a schema a product of the domain publishes (yours or a sibling's), staging, `ops`,
and any file. A trailing `;` is fine.

```sql
-- shortened from ordering/transactions/transform/transactions.v1/transactions.sql
SELECT
    transaction_id,
    date_time AS transacted_at,
    right(card_number, 4) AS card_last4
FROM till.transactions
```

## Run a product

From the mesh root:

```sh
uv run python ordering/transactions/run.py
```

In the Bakehouse mesh, `task run` runs every product in dependency order and `task up` installs,
generates the sample data and runs them all. meshkit does not work out an order between products
itself: run a product after the products it reads.

Only one process can write a domain's database at a time. Two products of the same domain cannot run
at the same time, and a DuckDB client holding the file open blocks a run (see
[`storage`](#when-a-run-fails)).

### What a run does

1. Lints every contract and checks the governance policies. No data is read if either fails.
2. Opens the domain database and makes every declared input available as a view.
3. Copies the inputs and the domain's operational schemas into a private temporary database, the
   [sandbox](#transform-isolation).
4. For each output contract and each of its objects: runs the transform in the sandbox, checks the
   result, moves the rows that break a row rule into quarantine, and stages the clean rows. Then
   deletes the sandbox.
5. For each output contract in file-name order: runs datacontract-cli's own checks on the staged rows,
   then replaces the published tables in one transaction.
6. Logs the run in `ops.runs` and prints one summary line per published table.

Published tables change only in step 5, and only all at once per contract. A run that fails leaves
them as they were.

```mermaid
flowchart TD
    S1["1 · Lint contracts and<br/>check governance policies"] --> S2["2 · Make each declared input<br/>available as a view"]
    S2 --> S3["3 · Copy inputs and operational<br/>schemas into the sandbox"]
    S3 --> S4["4 · For each output object: run the transform<br/>in the sandbox, check it, quarantine bad rows,<br/>stage clean rows"]
    S4 --> S5["5 · For each contract: datacontract test,<br/>then replace its published tables<br/>in one transaction"]
    S5 --> S6["6 · Log the run in ops.runs<br/>and print the summary"]

    S1 -- fails --> F0(["Run fails · no data read"])
    S2 -- fails --> F1(["Run fails · published tables unchanged"])
    S4 -- fails --> F1
    S5 -- fails --> F2(["Run fails · contracts published earlier<br/>in this run stay published"])
    F0 & F1 & F2 --> L["Logged in ops.runs"]
```

## Features

Each feature is switched on by something you write in a contract. The exact field names, defaults and
edge cases are in [docs/contracts.md](../../../docs/contracts.md).

### Contract conformance

The transform's result must have exactly the contract's columns, each in its type family. Anything
else fails the run before a row is published.

### Row quarantine

A row that breaks a **row rule** is kept out of the published table and appended to a quarantine table
with the rule it broke and why. The rest of the rows are published.

| Contract field                                    | A row is quarantined when the value is...           |
| ------------------------------------------------- | --------------------------------------------------- |
| `required: true`                                  | null                                                |
| `logicalTypeOptions.minimum` / `exclusiveMinimum` | below the bound (or equal, for exclusive), or null  |
| `logicalTypeOptions.maximum` / `exclusiveMaximum` | above the bound (or equal, for exclusive), or null  |
| `logicalTypeOptions.pattern`                      | not a full match of the regular expression, or null |

When a row breaks several rules, it is reported under the first one, in property order. The
quarantine table is in your own domain's `ops` schema and holds the values in clear, `restricted`
ones included, so you can see what was wrong.

### Circuit breaker

`customProperties` `quarantine_threshold_pct` caps the share of a table's rows that may be
quarantined. Above it, the run fails and nothing of that contract is published; the quarantined rows
stay in quarantine for inspection. The default, `100`, never trips; `0` trips on the first
quarantined row.

```yaml
customProperties:
  - property: quarantine_threshold_pct
    value: 5
```

### Key and uniqueness checks

`unique: true` and `primaryKey: true` are checked on the clean rows. A duplicate fails the run and
names one duplicated value. Nulls never count as duplicates.

### datacontract-cli quality checks

Before publishing, meshkit runs `datacontract test` on the staged rows, so the contract's `quality`
checks run too. Any failed check fails the run and is named in the message.

```yaml
quality:
  - type: sql
    description: total_price = quantity × unit_price
    query: SELECT COUNT(*) FROM {model} WHERE total_price <> quantity * unit_price
    mustBe: 0
```

### Atomic publish

All the tables of one contract are replaced in a single transaction. Consumers never see a half-updated
contract. Within one run, a contract published earlier stays published if a later contract fails.

### Read another product

Declare the product's **input ports** in `customProperties` `inputs`. Each entry reads one output port
of another product, through that product's contract, and becomes a view the SQL reads by `name`:

```yaml
customProperties:
  - property: inputs
    value:
      - name: transactions                                              # the view your SQL reads
        contract: ordering/transactions/contracts/transactions.v1.odcs.yaml
        object: transactions                                            # the upstream schema object
```

- meshkit finds the table through the upstream contract, never through a path you write.
- The view exposes only the columns the upstream contract declares.
- If the upstream table is missing, lacks a declared column, or has a column outside its type family,
  the run fails before any transform runs.
- An input in the same domain is read in place; one in another domain is attached read-only. Either
  way the SQL reads the view, never the database behind it ([Transform isolation](#transform-isolation)).
- An input from another domain shows each `restricted` column as the SHA-256 digest of its value,
  unless the upstream grants your product clear access ([PII and restricted columns](#pii-and-restricted-columns)).
- Inputs are declared once per product: meshkit combines the `inputs` of all the product's contracts,
  so a product with v1 and v2 contracts declares each input in one of them only.

### Read an external CSV (anti-corruption layer)

To read a file owned by someone outside the mesh, write an ACL contract,
`contracts/<name>.acl.odcs.yaml`, with one server `type: local`, `format: csv`, `path: <csv path>`,
and point an input port (an `inputs` entry) at it. The contract describes the file as it arrives, in
its own column names; your transform translates it into your model.

- The CSV header must contain every property of the contract. Extra columns are ignored with a warning.
- Values are cast to each property's `physicalType`, or to the default type of its `logicalType`. A
  property with neither keeps the file's text (`VARCHAR`); a `logicalType` meshkit does not know needs a
  `physicalType`, or the run fails with `column type` before any value is cast.
- A value that cannot be cast, or a row that breaks a row rule, is quarantined in
  `ops.acl__<input name>__quarantine` with the file's own text values, and kept out of the view.
- The ACL contract's own `quarantine_threshold_pct` applies, before any transform runs.
- A missing file fails the run.

An ACL contract is not published, so it needs an owner and the PII tag rule below, but no
classification, primary key or transform.

### Transform isolation

A transform reads another product only through its input ports. Before the transforms run, meshkit
copies two things into a private temporary DuckDB file, the sandbox:

- one table per declared input, named after the input and holding exactly the contract's columns (for
  an ACL input, only the clean rows);
- the tables and views of the domain's **operational schemas**: every schema of the domain's database
  except `ops`, the `<schema>__staging` schemas and the schemas the domain's products publish, under
  the same names. A view becomes a table. An input shadows an operational table of the same name.

Each transform then runs on its own connection to that file, with external access disabled: it cannot
attach a database, read a file (`read_csv`, a quoted path), `COPY`, or load an extension, and it cannot
turn that back on. Anything outside the file fails with DuckDB's error, e.g.
`Catalog "up_catalog" does not exist!` or `Permission Error: Cannot access file ...`. The run breaks `transform`, quoting the SQL
file and the error, before anything is staged; published tables are unchanged. The result is copied
back with its types, and the sandbox is deleted when the build ends, whether it succeeded or not.

```mermaid
flowchart LR
    subgraph DB["Domain database"]
        IN["Input views<br/>(contract columns only)"]
        OP["Operational schemas"]
        EX["ops · *__staging ·<br/>published schemas"]
    end
    subgraph SB["Sandbox (temporary DuckDB file)"]
        T["Your transform SQL"]
    end
    IN -- copied --> SB
    OP -- copied --> SB
    EX -. not copied .-x SB
    OUT["Other domains · files ·<br/>ATTACH · COPY · extensions"] -. blocked .-x T
    T -- result, with types --> ST["Checks, then staging"]
```

If meshkit cannot load a contract of a product in the domain, it cannot tell which schemas the domain
publishes, so the run breaks `transform isolation`, naming the file. The fix is in that contract.

### Governance policies

Checked before any data is read, and reported together in one message: owner and domain, the server
placement, classification, primary keys, a transform file per object, a `pii` tag paired with `restricted`,
each input name declared once, a `description.purpose` on every output contract (MK-37) and a
`description` on every output property (MK-38). The last two make a product findable; they check that
the text is there, not that it is good.

### PII and restricted columns

Tag a column that identifies a person with `tags: [pii]`; it must then be
`classification: restricted`. Say what it holds in its `description`:

```yaml
- name: email
  description: The customer's email address; campaigns are sent to it.
  logicalType: string
  classification: restricted
  tags: [pii]
```

What meshkit does with a `restricted` column, PII or not:

- Your own domain's products, and your quarantine tables, see its values in clear.
- A product of another domain reads it as the SHA-256 digest of its value (a null stays null). The
  digest still joins and counts, but it is not the value.
- If you read an input whose contract classifies a column `restricted` and you publish a column of the
  same name, yours must be `restricted` too.

To let a product of another domain read your `restricted` columns in clear, grant it in your contract's
`roles`, naming it as `<domain>.<product folder>`:

```yaml
roles:
  - role: marketing.campaign_audience
    access: restricted
    description: Sends the campaign, so it needs the customers' real names and emails.
```

The grant covers every `restricted` column of the contract.

### Versions, deprecation and retirement

Ship a breaking change as a new major version: a new contract file (`<name>.v2.odcs.yaml`) publishing
into a new `schema`, next to the old one. Then:

- `status: deprecated` (with an optional `customProperties` `superseded_by`) makes every reader print a
  warning; their runs continue.
- `status: retired` makes every reader's run fail before any transform.

See [Checking a contract change](#checking-a-contract-change-for-breaking-changes) for the check that
catches a breaking change shipped without a major bump.

### Freshness warning

If an upstream contract declares a `frequency` in `slaProperties` and its last published run is older
than that, readers get a warning. Units: `min`, `h`, `d`, `w`, or `minute(s)`, `hour(s)`, `day(s)`,
`week(s)`. Any other unit turns the check off.

```yaml
slaProperties:
  - property: frequency
    value: 1
    unit: day
```

### Run log

Every run, published or failed, appends one row per output table to `ops.runs` in the domain database.

## Reading the output

**On success** (exit code 0), stdout has one line per published table:

```text
transactions.transactions.transactions v1.0.0: published 2997, quarantined 3
```

The format is `<product>.<schema>.<object> v<version>: published N, quarantined M`. Rows quarantined by
an ACL are not counted here; they are in their own `ops.acl__...` table.

**On failure** (exit code 1), stdout has a line per table: `published ...` for contracts published
before the failure, `FAILED: <reason>` for the rest. stderr has one line:

```text
meshkit: <product>.<port> [<contract file>] broke <guarantee>: <detail>
```

The port or contract part is left out when the failure is not about one. The `<guarantee>` name tells
you what to fix; see [When a run fails](#when-a-run-fails).

**Warnings** go to stderr as `meshkit: warning: <message>` and do not change the exit code:

- an upstream is deprecated (`... is deprecated; superseded by ...`);
- an upstream is stale (`... is stale: last published 3 days ago, promised every 1 day`);
- an external CSV has extra columns (`... ignoring extra column(s) ...`);
- the failed run could not be logged (`could not record the failed run: ...`).

Any other error, with a Python traceback, is a meshkit bug rather than a contract problem. The run is
still logged as failed.

## Inspecting runs and quarantined rows

Everything meshkit records sits in the `ops` schema of the domain database. Open the file read-only
with any DuckDB client while no product of that domain is running:

```python
import duckdb

con = duckdb.connect("warehouse/ordering.duckdb", read_only=True)
```

The latest runs:

```sql
SELECT run_id, port, status, input_rows, published_rows, quarantined_rows, error
FROM ops.runs
ORDER BY finished_at DESC
LIMIT 10;
```

The quarantined rows of a table's latest run (`ops.<schema>__<object>__quarantine`):

```sql
SELECT rule, reason, payload
FROM ops.transactions__transactions__quarantine
WHERE run_id = (SELECT run_id FROM ops.runs ORDER BY finished_at DESC LIMIT 1);
```

| Table                                | One row per                        | Columns                                                                                                                                                                                      |
| ------------------------------------ | ---------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ops.runs`                           | output table per run               | `run_id`, `product`, `port`, `contract_id`, `contract_version`, `started_at`, `finished_at`, `input_rows`, `published_rows`, `quarantined_rows`, `status` (`published` or `failed`), `error` |
| `ops.<schema>__<object>__quarantine` | quarantined row of an output table | `run_id`, `audit_ts`, `rule` (e.g. `quantity >=`), `reason` (e.g. `quantity must be >= 1`), `payload` (the row as JSON)                                                                      |
| `ops.acl__<input>__quarantine`       | quarantined row of an external CSV | same as above; `payload` holds the file's text values                                                                                                                                        |

Quarantine tables are append-only: each run adds rows under its own `run_id`. Nothing is deleted
until the warehouse is (`task clean`).

## Checking a contract change for breaking changes

A change that breaks consumers (a removed column, a narrowed type, ...) must bump the major part of
`version`. meshkit checks this with datacontract-cli's `breaking` comparison:

```sh
# every contract under the mesh root against its copy at a git ref (default: main)
uv run python -m meshkit.versioning --ref main        # or: task breaking REF=main

# two files
uv run python -m meshkit.versioning --before old.odcs.yaml --after new.odcs.yaml
```

Each breaking change is printed with its verdict, `allowed (major 1 → 2)` or
`NOT allowed (major stays 1)`. The exit code is 1 when any breaking change keeps its major version, or when the git ref does
not exist. A contract file that does not exist at the ref is new and passes. `--root DIR` sets the
mesh root for the git comparison (default: the current folder).

This check is not part of a run; run it before merging a contract change.

## When a run fails

Find the `broke <guarantee>` name in the stderr line:

| Guarantee                | What went wrong                                                                                                                                                                                                                   | What to do                                                                              |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| `contract lint`          | A contract is not valid ODCS, or the product has no `contracts/*.odcs.yaml`                                                                                                                                                       | Fix the fields named in the message; `task lint` runs the same check                    |
| `governance policy`      | A policy is broken: owner, domain, placement, classification, primary key, transform file, `pii` tag without `restricted`, a duplicate input name, no `description.purpose` (MK-37) or a property without a `description` (MK-38) | The message lists every violation with its file and property                            |
| `placement`              | An upstream contract has zero or several servers (your own contracts report this as `governance policy`)                                                                                                                          | The upstream must keep exactly one                                                      |
| `storage`                | The domain database cannot be opened                                                                                                                                                                                              | Another product of the domain is running, or a client has the file open                 |
| `input conformance`      | An upstream contract file, table or column is missing, or a column is outside its type family                                                                                                                                     | Run the upstream product first, or align your `inputs` entry with the upstream contract |
| `input status`           | An upstream contract is `retired`                                                                                                                                                                                                 | Move to its successor                                                                   |
| `external feed`          | The CSV is missing or its header lacks a contract property                                                                                                                                                                        | Check the file; the message lists the expected and found columns                        |
| `restricted propagation` | You republish an upstream `restricted` column with a lower classification                                                                                                                                                         | Classify your column `restricted`                                                       |
| `transform`              | The SQL failed, or read outside its [sandbox](#transform-isolation)                                                                                                                                                               | The message quotes DuckDB's error and the file                                          |
| `transform isolation`    | A contract of a product in the domain cannot be read, so the domain's published schemas are unknown                                                                                                                               | Fix the contract named in the message                                                   |
| `column set`             | The SQL returned missing or extra columns                                                                                                                                                                                         | Match the contract's properties exactly                                                 |
| `column type`            | A column is outside its `logicalType` family                                                                                                                                                                                      | Cast it in the SQL, or fix the `logicalType`                                            |
| `quarantine threshold`   | Too many rows were quarantined                                                                                                                                                                                                    | Inspect the quarantine table; fix the source or the rules                               |
| `completeness`           | Published plus quarantined rows differ from the input rows                                                                                                                                                                        | A meshkit bug; report it                                                                |
| `unique`, `primary key`  | A duplicate key in the clean rows                                                                                                                                                                                                 | The message names one duplicated value                                                  |
| `datacontract test`      | A datacontract-cli check failed on the staged rows                                                                                                                                                                                | The message names each failed check                                                     |
| `publish`                | The transaction replacing the tables failed                                                                                                                                                                                       | The published tables were rolled back; rerun                                            |

## Limitations

- **DuckDB only**, one file per domain, and one writer per file at a time.
- **The folder layout is fixed**: `<mesh root>/<domain>/<product>`.
- **No run order**: meshkit runs one product; you run upstream products first.
- **Restricted propagation matches by column name**: a `restricted` column renamed in the transform is
  not tracked. Classify every column carrying restricted data `restricted`, whatever its name.
- **Masking is not access control**: meshkit hashes `restricted` columns when it builds another
  domain's input views, but DuckDB has no column permissions, so anyone who opens your domain's file
  reads them in clear. The digest is unsalted, so a column with few possible values (four card digits)
  can be reversed by hashing every value.
- **The sandbox is a copy**: each run copies the inputs and the domain's operational schemas into a
  temporary file, which is fine at laptop scale but grows with that data. While the build runs, that
  data sits in a private folder under the system temp directory, with your operational schemas in clear
  and other domains' `restricted` columns hashed
  (`meshkit-sandbox-...`). meshkit deletes it on exit, but not if the process is killed.
- **Upstream rows are trusted**: rows read through another product's contract are checked for shape
  (columns and types), not quarantined. Only external CSVs and your own output are checked row by row.
