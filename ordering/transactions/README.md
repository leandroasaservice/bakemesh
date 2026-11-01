# ordering/transactions

What the tills sold: one row per sale, with the customer, the franchise, the time, the cookie sold by name,
quantity, unit and total price, the payment method and the last four digits of the card. It is the sales
ledger of the mesh and the input of the recommendation and campaign products. Owner (contract `team`):
`ordering-team`. Part of the [ordering domain](../README.md).

## Contract

| File                                                               | Id                      | Version | Status | Role               | Server                                                              |
| ------------------------------------------------------------------ | ----------------------- | ------- | ------ | ------------------ | ------------------------------------------------------------------- |
| [`transactions.v1.odcs.yaml`](contracts/transactions.v1.odcs.yaml) | `ordering.transactions` | 1.0.0   | active | output (published) | `local`, duckdb, `warehouse/ordering.duckdb`, schema `transactions` |

The contract also promises a daily refresh (`slaProperties`: `frequency` 1 `day`).

## Inputs

There is no `inputs` entry. The product reads `till.transactions`, a table in the domain's own operational
`till` schema in `warehouse/ordering.duckdb`, written by [`generate_sample.py`](generate_sample.py). meshkit
opens that file for writing and the transform refers to the table by its schema name; no view is bound. The
`till` schema is internal to Ordering and uncontracted. The till is the system of record and keeps the full
16-digit `card_number`; the published product does not.

The transform renames the till's vocabulary into the published one:

| Till column (`till.transactions`) | Published column                  |
| --------------------------------- | --------------------------------- |
| `date_time`                       | `transacted_at`                   |
| `product`                         | `product_name`                    |
| `card_number`                     | `card_last4` (derived, see below) |

`transaction_id`, `customer_id`, `franchise_id`, `quantity`, `unit_price`, `total_price` and `payment_method`
keep their names. The till identifies a cookie by its name (for example `Tokyo Tidbits`), not by Catalog's
product id; the published column is therefore `product_name`.

## Output

Table `transactions.transactions`. `quarantine_threshold_pct`: **5**.

| Column           | Type                     | Classification | PII | Constraints                                    |
| ---------------- | ------------------------ | -------------- | --- | ---------------------------------------------- |
| `transaction_id` | integer                  | internal       | no  | primary key, required, unique                  |
| `customer_id`    | integer                  | internal       | no  | required                                       |
| `franchise_id`   | integer                  | internal       | no  | required                                       |
| `transacted_at`  | timestamp                | internal       | no  | required                                       |
| `product_name`   | string                   | internal       | no  | required                                       |
| `quantity`       | integer                  | internal       | no  | required, minimum 1                            |
| `unit_price`     | number (`DECIMAL(10,2)`) | internal       | no  | required, minimum 0                            |
| `total_price`    | number (`DECIMAL(10,2)`) | internal       | no  | required, minimum 0                            |
| `payment_method` | string                   | internal       | no  | required, pattern `^(visa\|mastercard\|amex)$` |
| `card_last4`     | string                   | restricted     | yes | required, pattern `^[0-9]{4}$`                 |

The schema object also carries a `quality` check, run by `datacontract test` (see below):
`total_price = quantity × unit_price`. The contract declares no foreign key: that `customer_id` and
`franchise_id` exist in the other Ordering tables is a property of the generator, not something meshkit checks.

**PII.** Only `card_last4` is tagged `pii` (and `restricted`). `card_number` is dropped: the transform never
selects it whole, so the full number is neither published nor quarantined. It stays in `till.transactions`
only. A quarantined row keeps `card_last4` in clear, since quarantine is in Ordering's own `ops` schema.
The contract grants no one in `roles`, so every product of another domain reads `card_last4` as its
SHA-256 digest; none of them reads it today.

## What the transform does

[`transform/transactions.v1/transactions.sql`](transform/transactions.v1/transactions.sql) is one `SELECT` from
`till.transactions`:

1. Renames `date_time` to `transacted_at` and `product` to `product_name`.
2. Derives `card_last4` as `right(card_number, 4)`, the last four characters of the card number, and does not
   select `card_number` itself.
3. Passes every other column through unchanged, including `total_price` (it is not recomputed).

It filters no rows. Rows with `quantity = 0` or a duplicated id are caught by the contract's rules after the
transform.

## Data quality in action

- **Row rules (quarantine).** On the sample data three sales (ids 100, 1500, 2900) have `quantity = 0`. They are
  quarantined with the rule label `quantity >=` (reason: `quantity must be >= 1`). Their `total_price` is 0,
  so the quality check below is unaffected.
- **Dataset rules (fail the run).**
  - A repeated `transaction_id` fails with `broke unique: (transaction_id) has duplicate value 42` (the
    duplicate-key demo). Quarantine cannot pick which copy is right, so this is not a row rule.
  - More than 5 % of the input rows quarantined fails with `broke quarantine threshold`; the quarantined rows
    stay in `ops.transactions__transactions__quarantine`, nothing is published and the last good snapshot
    keeps serving. 5 % of 3,000 is 150, so 150 quarantined rows still pass.
  - The quality check `SELECT COUNT(*) FROM {model} WHERE total_price <> quantity * unit_price` must be 0.
    meshkit runs it through `datacontract test` against the staged rows just before publishing; a failed
    check ends the run with `broke datacontract test` and publishes nothing. The sample data never trips it
    (the generator sets `total_price = quantity * unit_price` on every row) and no demo does.
- **Expected counts on the sample data:** 3,000 input, **2,997 published, 3 quarantined**
  (`ops.runs`: `ordering.transactions`, `1.0.0`, 3000, 2997, 3). The quarantine table is append-only; filter by
  the latest `run_id`.

## Sample data

[`generate_sample.py`](generate_sample.py) writes `till.transactions` with `CREATE OR REPLACE TABLE`, so it
replaces only that table.

- Synthetic and deterministic: 3,000 sales, ids 1 to 3000, from a generator seeded with `20261025`. Each sale
  picks one of the six cookie names, sells it at the till's own price list (a fixed USD price per cookie),
  with a quantity from 1 to 12, a random existing customer and franchise, a timestamp within 30 days from
  2026-09-01 08:00, `visa`, `mastercard` or `amex`, and a random 16-digit card number. `total_price` is
  `quantity * unit_price`. Ids 100, 1500 and 2900 are planted with `quantity = 0`. Rewriting gives identical rows.
- **Order dependency.** It reads the ids in `till.customers` and `till.franchises`, so run the franchises and
  customers generators first. Without them it exits with a message ("till.customers and till.franchises must
  exist first"), not a stack trace.
- `--root PATH`: the mesh root whose `warehouse/ordering.duckdb` is written (default: this repository).
- `--scenario NAME`, for the demos (each is deterministic and replaces the table the same way):
  - `duplicate-key`: writes one more copy of transaction 42, giving 3,001 rows.
  - `over-threshold`: sets `quantity = 0` (and `total_price` 0.00) on 200 more sales, so 203 of 3,000 rows
    (6.8 %) violate `quantity >=`, above the 5 % threshold.

```sh
uv run python ordering/transactions/generate_sample.py [--root PATH] [--scenario duplicate-key|over-threshold]
```

## Run and test

```sh
uv run python ordering/transactions/run.py   # publish transactions.transactions
task up                                      # setup, generate every sample, publish every product
uv run pytest ordering/tests/test_transactions.py ordering/tests/test_transactions_sample.py -q
```

`run.py` prints `transactions.transactions.transactions v1.0.0: published 2997, quarantined 3` on the sample data.

| Test file                                                             | What it checks                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| --------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`test_transactions.py`](../tests/test_transactions.py)               | Needs the built mesh. 2,997 of 3,000 published, without ids 100, 1500, 2900; quarantine holds those three under `quantity >=`; published columns are exactly the contract's, no `card_number`, `card_last4` equals the last four digits of the till card, no full card number in any published column; the quarantined payload holds `card_last4` in clear and never the card number; `total_price = quantity * unit_price` on every published row; the contract declares only `card_last4` as PII/`restricted` and carries the quality check, the 5 % threshold, the minimums and the patterns; `datacontract test` passes with the quality check passed; the run log shows 3000 / 2997 / 3 |
| [`test_transactions_sample.py`](../tests/test_transactions_sample.py) | Runs the generators against a temporary root. 3,000 ids from 1 to 3000; every sale references an existing customer and franchise; only the six cookie names; 16-digit cards and the three payment methods; the total rule on every row; exactly ids 100, 1500, 2900 have quantity 0; reruns are identical for every scenario; `duplicate-key` adds only a copy of 42; `over-threshold` gives 203 zero-quantity rows; a missing customers/franchises table gives a message, not a traceback                                                                                                                                                                                                   |

## Failure demos

Both demos act on this product; each restores the generated data and rebuilds the mesh when it ends (see
[demos.md](../../docs/demos.md)).

| Demo                                                         | Command                   | What happens here                                                                                                                                        |
| ------------------------------------------------------------ | ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`quarantine`](../../docs/demos.md#quarantine) (BH-19)       | `task demo:quarantine`    | `--scenario over-threshold`: 203 of 3,000 rows quarantined (6.8 % > 5 %), the run fails with `broke quarantine threshold`, the 2,997 published rows stay |
| [`duplicate-key`](../../docs/demos.md#duplicate-key) (BH-20) | `task demo:duplicate-key` | `--scenario duplicate-key`: the run fails with `broke unique: (transaction_id) has duplicate value 42`, the 2,997 published rows stay                    |
