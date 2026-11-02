# Contracts

Every product describes what it publishes in an [ODCS](https://bitol-io.github.io/open-data-contract-standard/)
data contract (`apiVersion: v3.1.0`), and `meshkit` enforces the contract on every run. This page lists
the conventions the mesh adds to ODCS and the guarantee each contract field triggers. The commands are
in the [README](../README.md); where contracts sit in the mesh is in [architecture.md](architecture.md).

meshkit parses contracts with datacontract-cli's ODCS model and uses datacontract-cli for `lint`,
`test` and `breaking`. Where ODCS has a field, meshkit reads it: `classification`, `tags` and `roles`.
It adds what ODCS has no field for through `customProperties` with fixed names, so every contract stays
valid ODCS; other ODCS tools ignore those properties.

In data mesh terms, each schema object of an output contract is an **output port** of the product (one
published table), and each `inputs` entry is an **input port** (one table the product reads). The
other terms are mapped in [architecture.md](architecture.md#data-mesh-vocabulary).

## File naming and layout

| What                         | Convention                                                                 | Example                                                     |
| ---------------------------- | -------------------------------------------------------------------------- | ----------------------------------------------------------- |
| Output contract              | `<product folder>/contracts/<name>.v<major>.odcs.yaml`                     | `catalog/products/contracts/products.v2.odcs.yaml`          |
| ACL contract (external feed) | `<name>.acl.odcs.yaml`                                                     | `catalog/ingredients/contracts/supplier_feed.acl.odcs.yaml` |
| Contract `id`                | `<domain>.<name>`; v1 and v2 of a product share it and differ in `version` | `catalog.products`                                          |
| Transform of one object      | `<product folder>/transform/<file name without .odcs.yaml>/<object>.sql`   | `catalog/products/transform/products.v2/products.sql`       |

- The major version is part of the file name, so a consumer's `inputs` entry pins a major.
- Every path written inside a contract (`inputs`, `superseded_by`) is relative to the mesh root, the
  folder above the domain folders.
- An output contract has exactly one server: `type: duckdb`, `database: warehouse/<domain>.duckdb`
  (the domain folder the product lives in) and `schema` (the schema the contract publishes into; v1
  and v2 of `catalog.products` use `products` and `products_v2`). Each schema object becomes a table
  named by its `physicalName` (or its `name`).
- An ACL contract has exactly one server: `type: local`, `format: csv`, `path: <csv path>`. That is
  how meshkit tells it apart from an output contract.
- `task lint` runs `datacontract lint` on every contract. Within a product, meshkit publishes contracts in file-name order.

## Description and tags

The contract says what the product is for in the standard ODCS `description`, and what it is about in
`tags`. `meshportal` indexes these fields, so a person can find the product by a word
([meshportal/README.md](../meshportal/README.md)).

| Field                     | Required                           | Meaning                                                                                                                   |
| ------------------------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `description.purpose`     | yes, on an output contract (MK-37) | What the product is for, in a sentence or two                                                                             |
| `description.usage`       | no                                 | How to use it: which keys to join on, what to check before using it                                                       |
| `description.limitations` | no                                 | What it does not hold or promise                                                                                          |
| `tags` (contract level)   | no                                 | Lower-case words for search: the kind (`source-aligned` or `aggregate`), then subject words (`menu`, `sales`, `campaign`) |

Every property of an output contract needs a `description` too (MK-38): what the column holds. A
contract without a `purpose`, or with a property without a `description`, is refused before any data is
read. Neither rule applies to an ACL contract. Neither one judges the text, only that it is there.

From `ordering/franchises/contracts/franchises.v1.odcs.yaml`:

```yaml
description:
  purpose: "One row per franchise that runs a till: its name, where it is (city, district, country, longitude and latitude) and its size. It is the reference list of where the tills are, and holds no personal data."
  usage: Join franchise_id to the franchise_id of transactions, or to the home franchise of the campaign audience.
  limitations: Size is a category (S, M, L or XL), not a headcount or a sales figure.
tags: [source-aligned, franchise, location]
```

## `customProperties`

Top level of a contract:

| Property                   | Value                              | Default | Meaning                                                                                                                                                                                                                                                                                       |
| -------------------------- | ---------------------------------- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `inputs`                   | list of `{name, contract, object}` | none    | The product's input ports: the upstream tables it reads. `name` is the view the SQL reads, `contract` the upstream contract file, `object` the schema object. Declared once per product: meshkit unions the lists of all the product's contracts, and an input name declared twice is refused |
| `quarantine_threshold_pct` | number                             | `100`   | The circuit breaker: see [below](#quarantine-and-the-circuit-breaker)                                                                                                                                                                                                                         |
| `superseded_by`            | path of the successor contract     | none    | Shown in the deprecation warning of a `deprecated` contract                                                                                                                                                                                                                                   |

meshkit reads no `customProperties` on a property. A PII column is marked with the standard `tags`
field; see [Classification and PII](#classification-and-pii).

```yaml
customProperties:
  - property: quarantine_threshold_pct
    value: 5
  - property: inputs
    value:
      - name: transactions
        contract: ordering/transactions/contracts/transactions.v2.odcs.yaml
        object: transactions
```

## Classification and PII

- **Ownership (MK-21).** Every contract needs a `team` member with `role: owner`, and its `domain` must
  equal the name of the domain folder the product lives in. Applies to ACL contracts too.
- **Classification (MK-22).** Every property of an output contract declares `classification` as
  `public`, `internal` or `restricted`. `datacontract lint` accepts any string there, so meshkit checks
  the value itself. ACL contracts need no classification.
- **PII is a tag, and needs `restricted` (MK-23).** A property that identifies a person or a card
  carries `tags: [pii]` and must have `classification: restricted`. The tag is matched without regard
  to case, so `PII` counts too. Applies to ACL contracts too. The tag says what the column is;
  `classification` says how it is protected, and the two rules below act on `restricted` alone, PII
  or not.
- **Restricted values reach other domains hashed (MK-24).** When a product reads an input from another
  domain, each `restricted` column of the input view holds the SHA-256 hex digest of its value (a null
  stays null), unless the upstream contract grants that product in `roles`. Products of the upstream's
  own domain read the values in clear. Quarantine keeps the values in clear too: it is in the producer's
  own `ops` schema.
- **Restricted travels with the data (MK-28).** If a product reads an input whose contract classifies
  property `P` as `restricted`, and publishes a property also named `P` that is not `restricted`, the
  run is refused, naming both contracts and the property. Only `restricted` sets a floor: the same name
  can mean different things in two contracts (a customer's `city` is `internal`, a franchise's is
  `public`).

```yaml
- name: email
  description: The customer's email address; campaigns are sent to it.
  logicalType: string
  classification: restricted
  tags: [pii]
```

Give each PII column a `description` that says what it holds and why it is personal; meshkit does not
check it.

### Granting clear access

A producer lets a product of another domain read its `restricted` columns in clear with an ODCS
`roles` entry. `role` is the consumer product as `<domain>.<product folder>`, the folders it lives in
(not its contract `id`, which can differ), and `access` is `restricted`:

```yaml
roles:
  - role: marketing.campaign_audience
    access: restricted
    description: Sends the campaign, so it needs the customers' real names and emails.
```

A grant covers every `restricted` column of the contract. meshkit ignores any other `access` value.
Only the producer can grant: the role lives in the upstream contract, not in the consumer's.

### Limitations

- **MK-28 matches by name.** A column renamed in the transform (`email` to `contact_address`) is not
  tracked, and republishing it as `internal` is not caught. meshkit checks the declaration, not where
  the data came from. Classify every column that carries restricted data `restricted`, whatever its
  name.
- **MK-24 is a convention, not access control.** meshkit masks the values when it builds a consumer's
  input view, and the transform sandbox (MK-34) keeps the transform on that view. DuckDB has no column
  permissions, though: anyone who opens the producer's `warehouse/<domain>.duckdb` reads the clear
  values.
- **The digest is unsalted.** A value with few possible values is reversed by hashing them all:
  `card_last4` has 10,000. The digest stops a consumer from reading the value at a glance, and keeps it
  joinable; it does not keep it secret.

## Rules and their actions

A schema object's constraints become row rules or dataset rules. A row rule judges one row: the row is
**quarantined** and the rest are published. A dataset rule is a fact about the whole table: the run
**fails** and nothing of that contract is published.

| Contract field                                              | Quarantine `rule` label | Quarantine `reason`                  | Action                            |
| ----------------------------------------------------------- | ----------------------- | ------------------------------------ | --------------------------------- |
| `required: true`                                            | `<col> not_null`        | `<col> must not be null`             | quarantine the row                |
| `logicalTypeOptions.minimum`                                | `<col> >=`              | `<col> must be >= <value>`           | quarantine the row                |
| `logicalTypeOptions.exclusiveMinimum`                       | `<col> >`               | `<col> must be > <value>`            | quarantine the row                |
| `logicalTypeOptions.maximum`                                | `<col> <=`              | `<col> must be <= <value>`           | quarantine the row                |
| `logicalTypeOptions.exclusiveMaximum`                       | `<col> <`               | `<col> must be < <value>`            | quarantine the row                |
| `logicalTypeOptions.pattern`                                | `<col> pattern`         | `<col> must match pattern '<regex>'` | quarantine the row                |
| ACL only: a CSV value cannot be cast to the property's type | `<col> type`            | `<col> must be a <logicalType>`      | quarantine the row                |
| `unique: true`                                              | none                    | none                                 | fail the run, `broke unique`      |
| `primaryKey: true` (all key properties together)            | none                    | none                                 | fail the run, `broke primary key` |

Details that are easy to get wrong:

- **A `pattern` is a full match**, as if written `^(?:...)$`. The value `abc1234x` violates
  `[0-9]{4}`. The regular expression is DuckDB's (RE2). The reason sentence shows the pattern as a
  Python string literal, so a backslash appears doubled.
- **A null in a compared column is a violation.** For `minimum`, `maximum`, `exclusive*` and `pattern`,
  a null value quarantines the row; it is never silently dropped and never published. So a property
  that is not `required` but has one of those facets cannot hold nulls in the published table.
- **Which rule is reported.** A row is labelled with the first rule it violates, in contract property
  order; within one property the order is `required`, `minimum`, `exclusiveMinimum`, `maximum`,
  `exclusiveMaximum`, `pattern`. In an ACL contract a failed cast is checked before any of those.
- **NULLs are not duplicate keys.** Only repeated non-null values of a `unique: true` column count,
  and a `primaryKey` tuple that contains a null is never a duplicate. A null in a `required` column is
  quarantined instead.
- **Dataset rules run on the clean rows**, after the quarantine, in this order: each `unique: true`
  property, then the primary key. The first duplicate found is named in the message, e.g.
  `broke unique: (transaction_id) has duplicate value 42`. A single-column key that is also
  `unique: true` is therefore reported as `unique`.
- **Key order.** The primary key tuple is ordered by `primaryKeyPosition`, then by property order.
- **Every output port needs a primary key** (MK-05): at least one property with `primaryKey: true`.
  Declare `required: true` and, for a single-column key, `unique: true` as well, as the mesh's contracts do.

### Quarantine and the circuit breaker

Quarantined rows are appended to `ops.<schema>__<object>__quarantine` (for an ACL input,
`ops.acl__<input name>__quarantine`) with `run_id`, `audit_ts` (one value per run), `rule`, `reason`
and `payload`; see [architecture.md](architecture.md#where-data-lives).

`quarantine_threshold_pct` bounds the share of a port's input rows that may be quarantined:

- The run fails when `quarantined * 100 / input rows` is **strictly greater** than the threshold. A
  share equal to the threshold passes.
- The default is `100`, which never trips. `0` fails the run on the first quarantined row.
- The quarantined rows stay in the quarantine table even though the run fails, and nothing of the
  contract is published; the message ends `quarantined rows kept, last good snapshot still serving`
  (`quarantined rows kept` for an ACL input). The tables published earlier are unchanged.
- A port with no input rows publishes an empty table; the breaker does not trip on 0 of 0.
- For an ACL input the same threshold, read from the ACL contract, fails the run before any
  transform runs.

The mesh's thresholds: `ordering.transactions` 5, `ordering.customers` 5, `ordering.franchises` 10,
`catalog.ingredients` 10, the ACL `catalog.supplier-feed` 20, every other contract 0 (`catalog.products`
and the aggregate products tolerate no quarantined row).

## Versioning and deprecation

- A change that breaks consumers ships as a **new major version in a new contract file and a new
  schema**; the old major stays published with `status: deprecated` until its consumers migrate.
  `catalog.products` v1 (`schema: products`, `status: deprecated`,
  `superseded_by: catalog/products/contracts/products.v2.odcs.yaml`) and v2 (`schema: products_v2`, `status: active`)
  are the example, and so are `ordering.transactions` v1 and v2 (`schema: transactions_v2`), where v2 adds
  Catalog's `product_id` and quarantines a sale whose name Catalog has not listed, so v1's rows would
  otherwise change under its readers (AD-016). The producer runs two transforms per object while both
  majors live.
- `status` is read when another product reads the contract. `deprecated` prints
  `meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by <superseded_by>` and the run
  continues (MK-25). `retired` fails the reading run before any transform (MK-26).
- **The breaking-change check (MK-31, MK-32).** `task breaking` compares every contract file with its
  copy at git ref `main` (set `REF=<ref>` to compare with another) using `datacontract breaking`. A
  breaking change fails the check when the major part of `version` is unchanged; when the major was
  bumped, or nothing breaks, it passes. A file absent at the ref counts as new and passes. The output
  names the contract file and the breaking change, marked `allowed (major 1 → 2)` or
  `NOT allowed (major stays 1)`. The same comparison of two files is
  `uv run python -m meshkit.versioning --before <old> --after <new>`.

## What a contract author can trigger

Each row is a guarantee meshkit enforces on every run, the contract field that triggers it, and the
`broke <guarantee>` name in the failure message
(`meshkit: <product>.<port> [<contract file>] broke <guarantee>: <detail>`). Quarantine is not a failure unless the breaker trips.

| MK           | What happens                                                                                                                                                                                             | Triggered by                                                                                                                                            | Guarantee name                          |
| ------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------- |
| MK-01        | The run stops before reading data if a contract does not lint                                                                                                                                            | any field that is invalid ODCS                                                                                                                          | `contract lint`                         |
| MK-02        | The run stops if a port has no transform file                                                                                                                                                            | each `schema` object needs `transform/<stem>/<object>.sql`                                                                                              | `governance policy`                     |
| MK-03        | The run fails if the transform's columns are not exactly the declared properties                                                                                                                         | `schema[].properties[].name`                                                                                                                            | `column set`                            |
| MK-04        | The run fails if a column is outside its type family                                                                                                                                                     | `logicalType` (string is VARCHAR; integer the integer types; number integer, decimal or floating; boolean; date; timestamp is TIMESTAMP or TIMESTAMPTZ) | `column type`                           |
| MK-05        | The run is refused if a port has no primary key                                                                                                                                                          | `primaryKey: true`                                                                                                                                      | `governance policy`                     |
| MK-06        | All tables of a contract are replaced in one transaction, or none                                                                                                                                        | the contract's `schema` objects                                                                                                                         | `publish`                               |
| MK-07, MK-09 | A violating row, or a null in a compared column, is quarantined                                                                                                                                          | `required`, `minimum`, `exclusiveMinimum`, `maximum`, `exclusiveMaximum`, `pattern`                                                                     | none (quarantine)                       |
| MK-08        | The quarantine row carries `run_id`, `audit_ts`, `rule`, `reason`, `payload` (the values in clear)                                                                                                       | the rule that failed                                                                                                                                    | none                                    |
| MK-10        | The run fails on a duplicate non-null key                                                                                                                                                                | `unique: true`, `primaryKey: true`                                                                                                                      | `unique`, `primary key`                 |
| MK-11        | The run fails when the quarantined share is strictly above the threshold                                                                                                                                 | `customProperties` `quarantine_threshold_pct`                                                                                                           | `quarantine threshold`                  |
| MK-13        | Before publishing, `datacontract test` runs the contract's own checks on the staged rows; each failed check is named                                                                                     | `quality` checks on an object, e.g. the SQL check in `ordering.transactions`                                                                            | `datacontract test`                     |
| MK-15        | An external CSV is read through the contract, values cast to the declared types                                                                                                                          | server `type: local`, `format: csv`, `path`; an `inputs` entry pointing at the ACL contract                                                             | none                                    |
| MK-16        | The run fails if the CSV header lacks a property; extra columns are ignored with a warning                                                                                                               | the ACL object's `properties[].name`                                                                                                                    | `external feed`                         |
| MK-17        | A row that cannot be cast, or breaks a row rule, goes to `ops.acl__<input>__quarantine`                                                                                                                  | `logicalType`, plus the row rules above                                                                                                                 | none (quarantine)                       |
| MK-18        | The run fails before any transform if the ACL quarantine share is above the threshold, or the CSV is missing                                                                                             | `quarantine_threshold_pct` on the ACL contract; server `path`                                                                                           | `quarantine threshold`, `external feed` |
| MK-19        | The product's SQL sees a view named after the input, with exactly the upstream contract's columns                                                                                                        | `inputs` `name`, `contract`, `object`                                                                                                                   | none                                    |
| MK-20        | The run fails before any transform if the upstream table, a property, or a type family is wrong                                                                                                          | the upstream contract's `properties` and `logicalType`                                                                                                  | `input conformance`                     |
| MK-21        | The run is refused without an owner or with a foreign domain                                                                                                                                             | `team[].role: owner`, `domain`                                                                                                                          | `governance policy`                     |
| MK-22        | The run is refused if an output property lacks a valid classification                                                                                                                                    | `classification`                                                                                                                                        | `governance policy`                     |
| MK-23        | The run is refused if a property tagged `pii` is not `restricted`                                                                                                                                        | `tags: [pii]`, `classification: restricted`                                                                                                             | `governance policy`                     |
| MK-24        | A product of another domain reads a `restricted` column as its SHA-256 digest, unless the upstream grants it                                                                                             | `classification: restricted`; `roles` `role: <domain>.<product>`, `access: restricted`                                                                  | none                                    |
| MK-25        | A reader gets a warning naming the contract and its successor                                                                                                                                            | `status: deprecated`, `customProperties` `superseded_by`                                                                                                | none (warning)                          |
| MK-26        | A reader fails before any transform                                                                                                                                                                      | `status: retired`                                                                                                                                       | `input status`                          |
| MK-27        | An input from the same domain is read in place                                                                                                                                                           | an `inputs` entry whose contract has the product's own `database`                                                                                       | none                                    |
| MK-28        | The run is refused if an upstream `restricted` property is republished as anything else                                                                                                                  | `classification: restricted` on the property of the same name; name-based                                                                               | `restricted propagation`                |
| MK-31, MK-32 | `task breaking` fails on a breaking change that keeps its major version                                                                                                                                  | `version` (its major part)                                                                                                                              | `task breaking` output, not a run       |
| MK-33        | A reader gets a warning when the upstream's last published run is older than its promise                                                                                                                 | `slaProperties` `frequency` (`value` and `unit`: `min`, `h`, `d`, `w` or their long forms)                                                              | none (warning)                          |
| MK-34        | The run fails if a transform reads anything but its declared inputs and its domain's operational schemas. It also fails if a contract of the domain cannot be read, so the published schemas are unknown | `inputs` `name`; the server `schema` of every output contract in the domain, which a transform cannot read                                              | `transform`, `transform isolation`      |
| MK-35        | The run is refused unless an output contract has one server, the domain's own DuckDB file; an upstream with no or several servers fails the run                                                          | `servers`: one entry, `type: duckdb`, `database: warehouse/<domain>.duckdb`                                                                             | `governance policy`, `placement`        |
| MK-36        | The run is refused if an input name is declared in more than one of the product's contracts                                                                                                              | `customProperties` `inputs` `name`                                                                                                                      | `governance policy`                     |
| MK-37        | The run is refused unless an output contract has a non-blank `description.purpose`                                                                                                                       | `description.purpose`                                                                                                                                   | `governance policy`                     |
| MK-38        | The run is refused if a property of an output contract has no non-blank `description`                                                                                                                    | `properties[].description`                                                                                                                              | `governance policy`                     |

Not triggered from a contract: MK-12 (published plus quarantined must equal the input rows; an
internal invariant), MK-14 (every failure ends the run with one stderr line, exit 1, and leaves the
published tables unchanged), MK-29 and MK-30 (the `ops.runs` log and the per-port summary line
`<product>.<schema>.<object> v<version>: published N, quarantined M`).

`transform` also covers a transform that reads outside its sandbox (MK-34): the failure quotes the
SQL file and the DuckDB error. [The user guide](../meshkit/docs/user/README.md#transform-isolation)
says what the sandbox allows.

A violation of the governance policies (MK-02, MK-05, MK-21..23, MK-35 to MK-38) is reported
in one message listing every violation, not just the first.
