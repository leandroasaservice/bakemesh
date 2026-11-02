# ordering/transactions

What the tills sold: one row per sale, with the customer, the franchise, the time, the cookie sold by name
and, in v2, by Catalog's product id, quantity, unit and total price, the payment method and the last four
digits of the card. It is the sales ledger of the mesh and the input of the recommendation, campaign and
supply-risk products. Owner (contract `team`):
`ordering-team`. Part of the [ordering domain](../README.md).

## Contracts

The product publishes two major versions of the same contract from one run (AD-016): v2 adds Catalog's
`product_id` to each sale, and v1, without it, stays published, deprecated, until its owner retires it.

| File                                                               | Id                      | Version | Status     | Role               | Server                                                                 |
| ------------------------------------------------------------------ | ----------------------- | ------- | ---------- | ------------------ | ---------------------------------------------------------------------- |
| [`transactions.v2.odcs.yaml`](contracts/transactions.v2.odcs.yaml) | `ordering.transactions` | 2.0.0   | active     | output (published) | `local`, duckdb, `warehouse/ordering.duckdb`, schema `transactions_v2` |
| [`transactions.v1.odcs.yaml`](contracts/transactions.v1.odcs.yaml) | `ordering.transactions` | 1.0.0   | deprecated | output (published) | `local`, duckdb, `warehouse/ordering.duckdb`, schema `transactions`    |

Both promise a daily refresh (`slaProperties`: `frequency` 1 `day`). v1 has
`superseded_by: ordering/transactions/contracts/transactions.v2.odcs.yaml`, which is what a reader of v1 sees
in the deprecation warning; no product reads v1 any more. A new major because a sale whose name Catalog has
not listed leaves v2, quarantined, while v1 still publishes it: v1's rows must not change under its readers
(AD-007).

## Inputs

| Input name (view in the SQL) | Upstream contract                                                                         | Object          | Domain                 |
| ---------------------------- | ----------------------------------------------------------------------------------------- | --------------- | ---------------------- |
| `product_names`              | [`products.v2.odcs.yaml`](../../catalog/products/contracts/products.v2.odcs.yaml) (2.1.0) | `product_names` | cross-domain (Catalog) |

The input is declared once, in `transactions.v2.odcs.yaml`; v1 declares none. `product_names` is every name a
cookie has been sold under, current and retired, with Catalog's `product_id`: Catalog owns which name means
which cookie, and Ordering looks each sale up once, so no reader of sales matches names itself (AD-016). All
its columns are `public`, so nothing is masked. Ordering's run therefore needs Catalog's: `task run` runs
`catalog/products` first. If the table is missing or breaks its contract, the run fails with
`broke input conformance` before any transform and publishes neither version.

The product's own source is `till.transactions`, a table in the domain's own operational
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
product id, so both versions publish that name as `product_name`, unchanged: a `ck-005` sale before
2026-09-15 reads `Pecan Pies`, the name the till used then. v2 adds `product_id` from `product_names`.

## Output

Tables `transactions_v2.transactions` (v2) and `transactions.transactions` (v1). `quarantine_threshold_pct`:
**5** in both. v2 has v1's columns plus `product_id` after `product_name`:

| Column            | Type                     | Classification | PII | Constraints                                    |
| ----------------- | ------------------------ | -------------- | --- | ---------------------------------------------- |
| `transaction_id`  | integer                  | internal       | no  | primary key, required, unique                  |
| `customer_id`     | integer                  | internal       | no  | required                                       |
| `franchise_id`    | integer                  | internal       | no  | required                                       |
| `transacted_at`   | timestamp                | internal       | no  | required                                       |
| `product_name`    | string                   | internal       | no  | required                                       |
| `product_id` (v2) | string                   | internal       | no  | required, pattern `^ck-[0-9]{3}$`              |
| `quantity`        | integer                  | internal       | no  | required, minimum 1                            |
| `unit_price`      | number (`DECIMAL(10,2)`) | internal       | no  | required, minimum 0                            |
| `total_price`     | number (`DECIMAL(10,2)`) | internal       | no  | required, minimum 0                            |
| `payment_method`  | string                   | internal       | no  | required, pattern `^(visa\|mastercard\|amex)$` |
| `card_last4`      | string                   | restricted     | yes | required, pattern `^[0-9]{4}$`                 |

The schema object also carries a `quality` check, run by `datacontract test` (see below):
`total_price = quantity × unit_price`. The contract declares no foreign key: that `customer_id` and
`franchise_id` exist in the other Ordering tables is a property of the generator, not something meshkit checks.

**PII.** Only `card_last4` is tagged `pii` (and `restricted`). `card_number` is dropped: the transform never
selects it whole, so the full number is neither published nor quarantined. It stays in `till.transactions`
only. A quarantined row keeps `card_last4` in clear, since quarantine is in Ordering's own `ops` schema.
The contract grants no one in `roles`, so every product of another domain reads `card_last4` as its
SHA-256 digest; none of them reads it today.

## What the transform does

Each contract has its own SQL: [`transform/transactions.v1/transactions.sql`](transform/transactions.v1/transactions.sql)
and [`transform/transactions.v2/transactions.sql`](transform/transactions.v2/transactions.sql), one `SELECT`
each from `till.transactions`:

1. Renames `date_time` to `transacted_at` and `product` to `product_name`.
2. Derives `card_last4` as `right(card_number, 4)`, the last four characters of the card number, and does not
   select `card_number` itself.
3. Passes every other column through unchanged, including `total_price` (it is not recomputed).
4. v2 only: `LEFT JOIN product_names ON product = product_name` adds `product_id`. A name Catalog has not
   listed leaves `product_id` NULL; `product_name` is unique in `product_names`, so the join never repeats a
   sale.

Neither filters rows. Rows with `quantity = 0`, a name Catalog has not listed (v2) or a duplicated id are
caught by the contract's rules after the transform.

## Data quality in action

- **Row rules (quarantine).** On the sample data three sales (ids 100, 1500, 2900) have `quantity = 0`. They are
  quarantined in both versions with the rule label `quantity >=` (reason: `quantity must be >= 1`). Their
  `total_price` is 0, so the quality check below is unaffected. In v2, a sale whose name Catalog has not listed
  is quarantined under `product_id not_null` and v1 still publishes it; the sample data has none, and the
  unknown-cookie demo plants twelve. meshkit publishes a product's contracts together or not at all, so
  when such sales push v2 over its 5 % threshold the run fails and v1 keeps its last snapshot too.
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
- **Expected counts on the sample data:** 3,000 input, **2,997 published, 3 quarantined**, in each version
  (`ops.runs`: `ordering.transactions`, `1.0.0` and `2.0.0`, 3000, 2997, 3). The quarantine table is append-only; filter by
  the latest `run_id`.

## Sample data

[`generate_sample.py`](generate_sample.py) writes `till.transactions` with `CREATE OR REPLACE TABLE`, so it
replaces only that table.

- Synthetic and deterministic: 3,000 sales, ids 1 to 3000, from a generator seeded with `20261025`. Each sale
  picks one of the six cookies, rings it up under its name at the time (`Pearly Pies` was `Pecan Pies` before
  2026-09-15, so the till holds seven names), sells it at the till's own price list (a fixed USD price per cookie),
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
  - `unknown-cookie`: rings 12 sales up as `Seoul Sesame`, a cookie Catalog has not listed, and changes nothing
    else.

```sh
uv run python ordering/transactions/generate_sample.py [--root PATH] [--scenario duplicate-key|over-threshold|unknown-cookie]
```

## Run and test

```sh
uv run python ordering/transactions/run.py   # publish transactions_v2.transactions and transactions.transactions
task up                                      # setup, generate every sample, publish every product
uv run pytest ordering/tests/test_transactions.py ordering/tests/test_transactions_v2.py ordering/tests/test_transactions_isolated.py ordering/tests/test_transactions_sample.py -q
```

`run.py` prints `transactions.transactions.transactions v1.0.0: published 2997, quarantined 3` and
`transactions.transactions_v2.transactions v2.0.0: published 2997, quarantined 3` on the sample data.

| Test file                                                                 | What it checks                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| ------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`test_transactions.py`](../tests/test_transactions.py)                   | Needs the built mesh. 2,997 of 3,000 published, without ids 100, 1500, 2900; quarantine holds those three under `quantity >=`; published columns are exactly the contract's, no `card_number`, `card_last4` equals the last four digits of the till card, no full card number in any published column; the quarantined payload holds `card_last4` in clear and never the card number; `total_price = quantity * unit_price` on every published row; the contract declares only `card_last4` as PII/`restricted` and carries the quality check, the 5 % threshold, the minimums and the patterns; `datacontract test` passes with the quality check passed; the run log shows 3000 / 2997 / 3; v1 publishes the till's `Pecan Pies`; v1 is `deprecated` at 1.0.0 and `superseded_by` names v2 |
| [`test_transactions_v2.py`](../tests/test_transactions_v2.py)             | Needs the built mesh. v2 publishes the same 2,997 sales, each with a `product_id`, and quarantines the planted three; the run log shows 3000 / 2997 / 3 for 2.0.0; each `product_id` is Catalog's id for the sale's name (`Pecan Pies` and `Pearly Pies` both `ck-005`); `Pecan Pies` is kept as the name before 2026-09-15; v2's columns are v1's plus `product_id`, with the same values; the contract is v1 plus `product_id`, with the one input `product_names`                                                                                                                                                                                                                                                                                                                         |
| [`test_transactions_isolated.py`](../tests/test_transactions_isolated.py) | A mini-mesh in a temporary root: a sale of a name Catalog has not listed is quarantined in v2 under `product_id not_null` and published in v1; with Catalog's `product_names` missing, the run fails with `broke input conformance` and publishes neither version                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| [`test_transactions_sample.py`](../tests/test_transactions_sample.py)     | Runs the generators against a temporary root. 3,000 ids from 1 to 3000; every sale references an existing customer and franchise; the seven till names, `Pecan Pies` exactly before 2026-09-15; with `Pecan Pies` read as `Pearly Pies` the sales equal the generator's output before the rename (a pinned SHA-256); 16-digit cards and the three payment methods; the total rule on every row; exactly ids 100, 1500, 2900 have quantity 0; reruns are identical for every scenario; `duplicate-key` adds only a copy of 42; `over-threshold` gives 203 zero-quantity rows; `unknown-cookie` renames 12 sales `Seoul Sesame` and nothing else; a missing customers/franchises table gives a message, not a traceback                                                                        |

## Failure demos

Both demos act on this product; each restores the generated data and rebuilds the mesh when it ends (see
[demos.md](../../docs/demos.md)).

| Demo                                                         | Command                   | What happens here                                                                                                                                        |
| ------------------------------------------------------------ | ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`quarantine`](../../docs/demos.md#quarantine) (BH-19)       | `task demo:quarantine`    | `--scenario over-threshold`: 203 of 3,000 rows quarantined (6.8 % > 5 %), the run fails with `broke quarantine threshold`, the 2,997 published rows stay |
| [`duplicate-key`](../../docs/demos.md#duplicate-key) (BH-20) | `task demo:duplicate-key` | `--scenario duplicate-key`: the run fails with `broke unique: (transaction_id) has duplicate value 42`, the 2,997 published rows stay                    |
