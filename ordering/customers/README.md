# ordering/customers

The customers of the tills: one row per customer who has bought at a till, with their name, contact details,
city, country and whether they accept marketing (`marketing_opt_in`). It is the people register of the mesh,
and the only Ordering product that is mostly PII. Owner (contract `team`): `ordering-team`.
Part of the [ordering domain](../README.md).

## Contract

| File                                                         | Id                   | Version | Status | Role               | Server                                                           |
| ------------------------------------------------------------ | -------------------- | ------- | ------ | ------------------ | ---------------------------------------------------------------- |
| [`customers.v1.odcs.yaml`](contracts/customers.v1.odcs.yaml) | `ordering.customers` | 1.0.0   | active | output (published) | `local`, duckdb, `warehouse/ordering.duckdb`, schema `customers` |

The contract also promises a daily refresh (`slaProperties`: `frequency` 1 `day`).

## Inputs

There is no `inputs` entry. The product reads `till.customers`, a table in the domain's own operational `till`
schema in `warehouse/ordering.duckdb`, written by [`generate_sample.py`](generate_sample.py). meshkit opens that
file for writing and the transform refers to the table by its schema name; no view is bound. The `till`
schema is internal to Ordering and uncontracted.

The till keeps its own column names; the transform renames three of them into the published vocabulary:

| Till column (`till.customers`) | Published column |
| ------------------------------ | ---------------- |
| `email_address`                | `email`          |
| `phone_number`                 | `phone`          |
| `postal_zip_code`              | `postal_code`    |

The other columns (`customer_id`, `first_name`, `last_name`, `city`, `country`, `marketing_opt_in`) keep their names.

## Output

Table `customers.customers`. `quarantine_threshold_pct`: **5**.

| Column             | Type    | Classification | PII | Constraints                                      |
| ------------------ | ------- | -------------- | --- | ------------------------------------------------ |
| `customer_id`      | integer | internal       | no  | primary key, required, unique                    |
| `first_name`       | string  | restricted     | yes | required                                         |
| `last_name`        | string  | restricted     | yes | required                                         |
| `email`            | string  | restricted     | yes | required, pattern `^[^@\s]+@[^@\s]+\.[a-z]{2,}$` |
| `phone`            | string  | restricted     | yes | optional                                         |
| `postal_code`      | string  | restricted     | yes | optional                                         |
| `city`             | string  | internal       | no  | required                                         |
| `country`          | string  | internal       | no  | required                                         |
| `marketing_opt_in` | boolean | internal       | no  | required                                         |

**PII.** Five columns carry `tags: [pii]`, `classification: restricted` and a `description`: `first_name`,
`last_name`, `email`, `phone`, `postal_code`. meshkit refuses a contract where the `pii` tag is not paired with
`restricted`. The published table holds these values as they are (they are the product's content), and so
do Ordering's own products and quarantine. A product of another domain reads them as SHA-256 digests,
except `marketing.campaign_audience`, which the contract grants clear access under `roles` because it
sends the campaign. A product that reads this table and republishes a column of the same name must
classify it `restricted` too (name-based check, see
[contracts.md](../../docs/contracts.md#classification-and-pii)).

## What the transform does

[`transform/customers.v1/customers.sql`](transform/customers.v1/customers.sql) is one `SELECT` from
`till.customers`: it selects the nine columns and applies the three renames above. It does not filter, clean
or derive anything. In particular a malformed email passes through untouched: the contract's `email` pattern
quarantines it, the transform does not repair it.

## Data quality in action

- **Row rules (quarantine).** On the sample data two customers break the `email` pattern and are quarantined
  with the rule label `email pattern`:
  - id 17, email `dana.whitfield.example.com` (no `@`)
  - id 211, email `omar@@mail.example.org` (two `@`)
- **PII in quarantine.** The `payload` of a quarantined row is the row as JSON, with the published column
  names and every value in clear, the five PII columns included. Quarantine is in Ordering's own `ops`
  schema, so the team can see what was wrong with the row.
- **Dataset rules (fail the run).** A repeated `customer_id` fails with `broke unique`. If more than 5 % of the
  input rows are quarantined (more than 15 of 300), the run fails with `broke quarantine threshold`, nothing
  is published, the quarantined rows are kept and the previous snapshot keeps serving.
- **Expected counts on the sample data:** 300 input, **298 published, 2 quarantined**
  (`ops.runs`: `ordering.customers`, `1.0.0`, 300, 298, 2). The quarantine table
  `ops.customers__customers__quarantine` is append-only; filter by the latest `run_id`.

## Sample data

[`generate_sample.py`](generate_sample.py) writes `till.customers` with `CREATE OR REPLACE TABLE`, so it
replaces only that table.

- Synthetic and deterministic: 300 customers, ids 1 to 300, names and cities drawn from fixed lists by a
  generator seeded with `20261025`. About 60 % have opted in to marketing; phone is missing for some customers
  and postal code for others (the contract makes both optional). Emails are `first.last<id>@<domain>` in lower
  case, except the two planted ones above. Rewriting gives identical rows.
- `--root PATH`: the mesh root whose `warehouse/ordering.duckdb` is written (default: this repository).
- No `--scenario` flag.
- It has no dependency on the other generators, but `ordering/transactions` needs `till.customers` to exist,
  so run it before the transactions generator.

```sh
uv run python ordering/customers/generate_sample.py [--root PATH]
```

## Run and test

```sh
uv run python ordering/customers/run.py      # publish customers.customers
task up                                      # setup, generate every sample, publish every product
uv run pytest ordering/tests/test_customers.py ordering/tests/test_customers_sample.py -q
```

`run.py` prints `customers.customers.customers v1.0.0: published 298, quarantined 2` on the sample data.

| Test file                                                       | What it checks                                                                                                                                                                                                                                                                                                                                                                                                               |
| --------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`test_customers.py`](../tests/test_customers.py)               | Needs the built mesh. 298 of the 300 customers published, all with a well-formed email; quarantine holds ids 17 and 211 under `email pattern`; the quarantined payload holds every PII column in clear; the contract tags exactly the five PII columns, each `restricted` and described, and grants only `marketing.campaign_audience`; published rows equal the till rows with the renames; the run log shows 300 / 298 / 2 |
| [`test_customers_sample.py`](../tests/test_customers_sample.py) | Runs the generator against a temporary root. 300 ids from 1 to 300; exactly customers 17 and 211 have a malformed email; both opt-in values present and never null (roughly 40 to 80 % opted in); names, city and country never null, while phone and postal code are each present for some customers and missing for others; a rerun gives identical rows                                                                   |

## Failure demos

No demo breaks this product. The [`quarantine`](../../docs/demos.md#quarantine) demo reads its baseline
quarantine (`customers: 2 quarantined {'email pattern': 2}`) before it breaks `ordering/transactions`. It only
counts the rows per rule label; the quarantined values are checked by `test_customers.py`, not by the demo.
