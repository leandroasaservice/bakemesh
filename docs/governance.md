# Governance

bakemesh governs its data products computationally: every rule the mesh imposes on a product is code
in `meshkit`, and it runs on every run of every product, before the product's data is published (most
before any data is read). No reviewer approves a product, and no domain can skip a rule: domains hold
no rule logic of their own and depend on meshkit alone. This page catalogs those policies: what each one
requires, why, where meshkit enforces it, and what it does not cover. The contract fields behind
them are in [contracts.md](contracts.md); the run pipeline is in
[architecture.md](architecture.md#the-run-pipeline).

## Contents

- [How the policies run](#how-the-policies-run)
- [The catalog](#the-catalog)
- [Ownership and placement](#ownership-and-placement)
- [Interoperability](#interoperability)
- [Discoverability](#discoverability)
- [Security and privacy](#security-and-privacy)
- [Boundaries between products](#boundaries-between-products)
- [Lifecycle](#lifecycle)
- [Trust in what is published](#trust-in-what-is-published)
- [What the mesh does not govern](#what-the-mesh-does-not-govern)
- [Adding or changing a policy](#adding-or-changing-a-policy)

## How the policies run

A policy acts at one of five points. The earlier it acts, the less a violation costs:

| When                                 | Where in meshkit                                      | Policies                                                             |
| ------------------------------------ | ----------------------------------------------------- | -------------------------------------------------------------------- |
| Before any data is read              | `lint.lint_all`, `policies.enforce`                   | MK-01, MK-02, MK-05, MK-21, MK-22, MK-23, MK-35, MK-36, MK-37, MK-38 |
| While binding the inputs             | `inputs.bind`, then `policies.restricted_propagation` | MK-19, MK-20, MK-24, MK-25, MK-26, MK-28, MK-33                      |
| While the transforms run             | `sandbox.prepared`                                    | MK-34                                                                |
| While building and publishing        | `gate`, `audit`, `publish`                            | MK-03, MK-04, MK-06 to MK-14 (the contract gate)                     |
| Outside a run, when a contract edits | `versioning` (`task breaking`)                        | MK-31, MK-32                                                         |

A policy has one of four outcomes:

- **Refuse**: the run stops before reading data. The checks in `policies.enforce` are reported
  together, every violation in one `broke governance policy` message, so a contract author fixes them
  in one pass.
- **Fail**: the run stops with exit code 1 and one stderr line,
  `meshkit: <product>.<port> [<contract file>] broke <guarantee>: <detail>`. Tables published earlier
  stay as they were (MK-14).
- **Mask**: the run goes on, with what the product reads changed (MK-24).
- **Warn**: the run goes on, with a `meshkit: warning:` line (MK-25, MK-33).

The policies bind domains because domains cannot reach around them. `tests/test_mesh.py` (BH-17)
fails if a domain file imports anything but meshkit, the standard library and DuckDB, or holds
anything that looks like a rule: a `check_` or `validate_` function, an `assert`, a SQL `CHECK` or
`UNIQUE`, a quarantine. Every domain's `pyproject.toml` depends on `meshkit>=0.1,<0.2` and nothing
else, so all ten products run the same policies.

## The catalog

| ID             | Policy                                                                                                | Area             | Applies to                 | Outcome          | Guarantee name                     |
| -------------- | ----------------------------------------------------------------------------------------------------- | ---------------- | -------------------------- | ---------------- | ---------------------------------- |
| MK-01          | [Valid ODCS](#mk-01-valid-odcs)                                                                       | Interoperability | every contract             | refuse           | `contract lint`                    |
| MK-02          | [A transform per port](#mk-02-a-transform-per-port)                                                   | Ownership        | output contracts           | refuse           | `governance policy`                |
| MK-03, MK-04   | [The contract gate](#trust-in-what-is-published)                                                      | Trust            | output contracts           | fail, quarantine | several                            |
| MK-05          | [A primary key per port](#mk-05-a-primary-key-per-port)                                               | Interoperability | output contracts           | refuse           | `governance policy`                |
| MK-06 to MK-14 | [The contract gate](#trust-in-what-is-published)                                                      | Trust            | output contracts           | fail, quarantine | several                            |
| MK-19, MK-20   | [Read through the contract](#mk-19-mk-20-read-through-the-contract)                                   | Boundaries       | inputs from products       | fail             | `input conformance`                |
| MK-21          | [An owner, and the right domain](#mk-21-an-owner-and-the-right-domain)                                | Ownership        | every contract             | refuse           | `governance policy`                |
| MK-22          | [Every column classified](#mk-22-every-column-classified)                                             | Security         | output contracts           | refuse           | `governance policy`                |
| MK-23          | [PII is restricted](#mk-23-pii-is-restricted)                                                         | Security         | every contract             | refuse           | `governance policy`                |
| MK-24          | [Restricted columns reach other domains hashed](#mk-24-restricted-columns-reach-other-domains-hashed) | Security         | inputs from another domain | mask             | none                               |
| MK-25, MK-26   | [Deprecated and retired](#mk-25-mk-26-deprecated-and-retired)                                         | Lifecycle        | inputs from products       | warn, fail       | `input status`                     |
| MK-28          | [Restricted travels with the data](#mk-28-restricted-travels-with-the-data)                           | Security         | output contracts           | fail             | `restricted propagation`           |
| MK-31, MK-32   | [A breaking change needs a new major](#mk-31-mk-32-a-breaking-change-needs-a-new-major)               | Lifecycle        | every contract file        | fail             | `task breaking` output, not a run  |
| MK-33          | [Freshness](#mk-33-freshness)                                                                         | Lifecycle        | inputs from products       | warn             | none                               |
| MK-34          | [The transform sandbox](#mk-34-the-transform-sandbox)                                                 | Boundaries       | every transform            | fail             | `transform`, `transform isolation` |
| MK-35          | [The domain's own file](#mk-35-the-domains-own-file)                                                  | Ownership        | output contracts           | refuse           | `governance policy`                |
| MK-36          | [Input names declared once](#mk-36-input-names-declared-once)                                         | Ownership        | every product              | refuse           | `governance policy`                |
| MK-37          | [A purpose per contract](#mk-37-a-purpose-per-contract)                                               | Discoverability  | output contracts           | refuse           | `governance policy`                |
| MK-38          | [Every column described](#mk-38-every-column-described)                                               | Discoverability  | output contracts           | refuse           | `governance policy`                |

The MK numbers are meshkit's requirement IDs, used in the spec, the code, the tests and
[contracts.md](contracts.md#what-a-contract-author-can-trigger). Each entry below gives the rule, why
the mesh has it, where meshkit enforces it and tests it, and its limits.

## Ownership and placement

Every product, contract and table belongs to exactly one domain, and that domain answers for it.

### MK-02: a transform per port

- **Rule.** Each schema object of an output contract has its transform,
  `transform/<contract file stem>/<object>.sql`.
- **Why.** A port the contract promises and no SQL builds fails before any data is read, not halfway
  through the run.
- **Enforced.** `policies.transforms_exist`. Tested in `test_policies.py`.

### MK-21: an owner, and the right domain

- **Rule.** A contract has a `team` member with `role: owner`, and its `domain` is the name of the
  folder the product lives in. ACL contracts too.
- **Why.** Someone in the producing domain answers for each contract, and a domain cannot publish a
  contract in another domain's name.
- **Enforced.** `policies.ownership`. Tested in `meshkit/tests/unit/test_policies.py`.
- **Limits.** The owner is a name; meshkit does not check that the person exists or still works there.

### MK-35: the domain's own file

- **Rule.** An output contract has one server, `type: duckdb`, `database: warehouse/<domain>.duckdb`.
  An upstream contract with no server or several fails its readers' runs with `broke placement`.
- **Why.** A domain writes only to its own database. With the ownership rule, a product's output port
  address is fixed by where its folder sits.
- **Enforced.** `policies.placement`, and `Contract.server` for the one-server rule. Tested in
  `test_policies.py` and `test_contract.py`.

### MK-36: input names declared once

- **Rule.** An input name is declared once across all of a product's contracts.
- **Why.** Each input becomes a view named after it; two declarations of one name would make the view
  ambiguous.
- **Enforced.** `policies.unique_input_names`. Tested in `test_policies.py`.

## Interoperability

Every product describes itself the same way, so any product can read any other.

### MK-01: valid ODCS

- **Rule.** Every `contracts/*.odcs.yaml` passes `datacontract lint` (ODCS v3.1.0).
- **Why.** The contracts are the mesh's published language. A standard schema means datacontract-cli
  and other ODCS tools read them too, and meshkit's own extensions stay inside `customProperties`.
- **Enforced.** `lint.lint_all`, first step of every run; `task lint:contracts` for the whole mesh.
- **Limits.** `lint` accepts any `classification` string, which is why MK-22 exists.

### MK-05: a primary key per port

- **Rule.** Every output port declares at least one property with `primaryKey: true`.
- **Why.** A consumer can join on a port and count on one row per key; the gate checks the key on
  every publish (MK-10).
- **Enforced.** `policies.primary_key`. Tested in `test_policies.py`; the duplicate check is shown by
  [the duplicate-key demo](demos.md#duplicate-key).

## Discoverability

A team that wants to build on a product has to find it by what it is for. These two policies make every
output contract say what the product is for and what each column holds. `meshportal` indexes those
words ([meshportal/README.md](../meshportal/README.md)).

### MK-37: a purpose per contract

- **Rule.** An output contract has a non-blank ODCS `description.purpose`. ACL contracts are exempt.
- **Why.** The purpose is what a searcher reads first and what `task find` matches. Before MK-37, what a
  product was for lived in a YAML comment that no tool reads. A product with no purpose would be in the
  index and impossible to recognize.
- **Enforced.** `policies.purpose`, called from `policies.enforce`: the run is refused with
  `broke governance policy` before any data is read, with the violations of the other policies in
  the same message. Tested in `meshkit/tests/unit/test_policies.py` and, end to end, in
  `meshkit/tests/e2e/test_run_product.py`.
- **Limits.** It checks that the text is there, not that it is good: a filler purpose such as `Data.`
  passes. `usage`, `limitations` and `tags` stay optional, because requiring them invites filler. An
  ACL contract is consumer-owned and never published, so nobody else would find it.
- **In the mesh.** All 11 output contracts have one.

### MK-38: every column described

- **Rule.** Every property of an output contract has a non-blank `description`. ACL contracts are
  exempt.
- **Why.** A consumer knows what a column holds without asking its owner, and a search for a word like
  `email` lands on the column that has it. Before MK-38, only the PII columns had a description, because
  MK-23 asked for one.
- **Enforced.** `policies.described`, called from `policies.enforce`, in the same refusal as MK-37,
  naming each undescribed property as `<object>.<property>`. Tested in
  `meshkit/tests/unit/test_policies.py`.
- **Limits.** Like MK-37, it checks the text is there, not its quality; a copy of the column name
  passes. It does not check that the description still matches the data.
- **In the mesh.** All 83 published columns have one.

## Security and privacy

Every published column says how sensitive it is, and the sensitive ones stay protected as they flow
downstream. The four policies work on standard ODCS fields (`classification`, `tags`, `roles`), as
decided in AD-011 (`.specs/STATE.md`). The fields are described in
[contracts.md](contracts.md#classification-and-pii).

### MK-22: every column classified

- **Rule.** Every property of an output contract has `classification` set to `public`, `internal` or
  `restricted`.
- **Why.** A consumer knows how to treat every column it reads; a column nobody thought about is
  refused instead of defaulting to open.
- **Enforced.** `policies.classification`. Tested in `test_policies.py`.

### MK-23: PII is restricted

- **Rule.** A property tagged `pii` (any case) has `classification: restricted`. ACL contracts too.
- **Why.** The tag says what the column is; the classification says how it is protected. Pairing them
  means a column that identifies a person is always protected by the two rules below.
- **Enforced.** `policies.pii_restricted`. Tested in `test_policies.py`.
- **In the mesh.** `ordering.customers` (`first_name`, `last_name`, `email`, `phone`, `postal_code`),
  `ordering.transactions` (`card_last4`) and `marketing.campaign_audience` (`first_name`, `email`).

### MK-24: restricted columns reach other domains hashed

- **Rule.** A product reading an input from another domain sees each `restricted` column as the
  SHA-256 hex digest of its value (a null stays null), unless the upstream contract grants it with a
  `roles` entry `role: <domain>.<product folder>`, `access: restricted`. Products of the upstream's own
  domain read the values in clear, and so does quarantine, which sits in the producer's own `ops`
  schema.
- **Why.** A producer needs its own data in clear; other domains should not see it by default. The
  digest still joins, so a consumer can count or match customers without reading who they are. Only
  the producer grants, because the grant lives in the producer's contract.
- **Enforced.** `inputs._bind_one`, when it builds the input view. Tested in
  `meshkit/tests/integration/test_inputs.py`.
- **In the mesh.** One grant: `ordering.customers` grants `marketing.campaign_audience`, which sends
  the campaign and needs real names and emails.
- **Limits.** It is a convention, not access control: DuckDB has no column permissions, so anyone who
  opens the producer's `warehouse/<domain>.duckdb` reads the clear values. The digest is unsalted, so
  a column with few possible values is reversed by hashing them all (`card_last4` has 10,000).

### MK-28: restricted travels with the data

- **Rule.** A product that publishes a property with the same name as a `restricted` property of one
  of its inputs classifies it `restricted` too.
- **Why.** Reading a restricted column and republishing it as `internal` would launder it past MK-24.
- **Enforced.** `policies.restricted_propagation`, after the inputs are bound. Tested in
  `test_policies.py`.
- **Limits.** It matches by name: a column renamed in the transform (`email` to `contact_address`) is
  not tracked. Only `restricted` sets a floor, because the same name can mean different things (a
  customer's `city` is `internal`, a franchise's is `public`).

## Boundaries between products

A product reads another only through that product's contract, which makes the contract the only
coupling between them.

### MK-19, MK-20: read through the contract

- **Rule.** An input is located through the upstream contract's server, exposed as a view with exactly
  the contract's columns, and checked before any transform: the table exists, every declared column is
  there, and each is in its type family.
- **Why.** A consumer depends on what the producer promises, not on its storage. A producer that
  breaks its promise stops its consumers instead of feeding them wrong data.
- **Enforced.** `inputs._bind_one`. Tested in `test_inputs.py`; shown by
  [the upstream-break demo](demos.md#upstream-break), part (a).

### MK-34: the transform sandbox

- **Rule.** A transform reads only its declared inputs and its own domain's operational schemas. It
  runs on a private copy of them with external access disabled: no other domain's database, no
  undeclared column, no published or staging schema, no `ops`, no file, no extension.
- **Why.** Without it, a transform's SQL could reach around its input views to the upstream's tables
  and couple to them directly.
- **Enforced.** `sandbox.prepared`. If a contract of the domain cannot be read, the sandbox cannot tell
  which schemas the domain publishes, and the run fails closed (`transform isolation`). Tested in
  `meshkit/tests/integration/test_sandbox.py`.

## Lifecycle

Contracts change; these policies keep a change from breaking consumers without warning.

### MK-25, MK-26: deprecated and retired

- **Rule.** Reading a `deprecated` contract prints a warning naming it and its `superseded_by`
  successor. Reading a `retired` contract fails the run before any transform.
- **Why.** Consumers learn of a migration on every run, at their own pace, and a producer can switch a
  major off without its consumers reading data nobody maintains.
- **Enforced.** `inputs._bind_one`. Tested in `test_inputs.py`; shown by
  [the contract-v2 demo](demos.md#contract-v2).

### MK-31, MK-32: a breaking change needs a new major

- **Rule.** A change `datacontract breaking` reports as breaking must bump the major part of
  `version`. A new major goes in a new contract file and a new schema, and the old major stays
  published, `status: deprecated`, until its consumers migrate (AD-007).
- **Why.** A consumer pins a major through the contract file it names in `inputs`, so that major must
  never change under it.
- **Enforced.** `versioning.check_mesh`, run by `task breaking` against git ref `main` (`REF=<ref>`
  for another). It is the only policy that does not run inside a product run. Tested in
  `meshkit/tests/integration/test_versioning.py`; shown by
  [the upstream-break demo](demos.md#upstream-break), part (b), and
  [the contract-v2 demo](demos.md#contract-v2).
- **Limits.** The repository has no CI (AD-008), so nothing runs `task breaking` on its own: run it
  before committing a contract change.

### MK-33: freshness

- **Rule.** When an upstream contract promises a `slaProperties` `frequency` and its latest published
  run in `ops.runs` is older than that, the reader gets a warning naming the upstream and its age.
- **Why.** A consumer learns it is reading stale data. All twelve output contracts declare a frequency.
- **Enforced.** `inputs._warn_if_stale`. Tested in `test_inputs.py`.
- **Limits.** It only warns; nothing fails on stale data.

## Trust in what is published

The rules above are the same for every product. The contract gate (MK-03, MK-04 and MK-06 to MK-14)
enforces what each product promises in its own contract: the exact column set and types, row rules
that quarantine bad rows, unique and primary keys, the circuit breaker, `datacontract test` on the
staged rows, and an atomic publish that leaves the old tables in place on any failure. The policy is that nothing reaches
a published table without passing its own contract; the rules themselves differ by contract. They are
listed in [contracts.md](contracts.md#rules-and-their-actions) and shown by
[the quarantine demo](demos.md#quarantine) and [the duplicate-key demo](demos.md#duplicate-key).

## What the mesh does not govern

- **The federated half.** In Dehghani's federated computational governance, domain representatives
  decide the policies together. Here they are fixed in meshkit's code: a domain cannot propose,
  vote on or waive one. A policy change is a meshkit release, and each domain takes it by widening its
  `meshkit` version range.
- **Discovery beyond the index.** `meshportal` finds products by what the contracts and run logs say.
  It does not record who queries a product, and its index is stale until `task discover` rebuilds it.
- **Access control.** Masking (MK-24) and the sandbox (MK-34) bind what a product's run reads, not
  what a person with the DuckDB files reads.
- **Lineage.** MK-28 follows column names, not data; a renamed column loses its classification floor.
- **Service levels.** Freshness is a warning, and no other SLA is checked.
- **Timing.** A policy is checked when a product runs, or when someone runs `task breaking`. A
  contract nobody runs is never checked.

## Adding or changing a policy

A policy that needs no data goes in `meshkit/src/meshkit/policies.py`, called from `enforce` so it is
reported with the others; the steps are in
[meshkit's maintainer guide](../meshkit/docs/developer/maintaining.md#a-new-governance-policy). Then
add it to this catalog, to the table in [contracts.md](contracts.md#what-a-contract-author-can-trigger)
and to [the user guide](../meshkit/docs/user/README.md#governance-policies).
