# ordering/franchises

The register of franchises that run a till: one row per franchise with its name, location (city, district,
country, longitude, latitude) and size (`S`, `M`, `L` or `XL`). It answers "where are the tills and how big
is each franchise?" and is the reference list that Marketing uses for a customer's home franchise and for the
per-franchise campaign summary. Nothing in it is personal data. Owner (contract `team`): `ordering-team`.
Part of the [ordering domain](../README.md).

## Contract

| File                                                           | Id                    | Version | Status | Role               | Server                                                            |
| -------------------------------------------------------------- | --------------------- | ------- | ------ | ------------------ | ----------------------------------------------------------------- |
| [`franchises.v1.odcs.yaml`](contracts/franchises.v1.odcs.yaml) | `ordering.franchises` | 1.0.0   | active | output (published) | `local`, duckdb, `warehouse/ordering.duckdb`, schema `franchises` |

The contract also promises a daily refresh (`slaProperties`: `frequency` 1 `day`).

## Inputs

There is no `inputs` entry. The product reads `till.franchises`, a table in the domain's own operational
`till` schema in `warehouse/ordering.duckdb`, written by [`generate_sample.py`](generate_sample.py). meshkit
opens that file for writing and the transform refers to the table by its schema name; no view is bound.
The `till` schema is internal to Ordering and uncontracted.

The till names the franchise's name column `name`; the transform publishes it as `franchise_name`. Every
other column keeps its name (`franchise_id`, `city`, `district`, `country`, `size`, `longitude`, `latitude`).

## Output

Table `franchises.franchises`. `quarantine_threshold_pct`: **10**. No column is PII, none is `restricted`.

| Column           | Type              | Classification | PII | Constraints                              |
| ---------------- | ----------------- | -------------- | --- | ---------------------------------------- |
| `franchise_id`   | integer           | public         | no  | primary key, required, unique, minimum 1 |
| `franchise_name` | string            | public         | no  | required                                 |
| `city`           | string            | public         | no  | required                                 |
| `district`       | string            | public         | no  | optional                                 |
| `country`        | string            | public         | no  | required                                 |
| `size`           | string            | internal       | no  | required, pattern `^(S\|M\|L\|XL)$`      |
| `longitude`      | number (`DOUBLE`) | public         | no  | required, minimum -180, maximum 180      |
| `latitude`       | number (`DOUBLE`) | public         | no  | required, minimum -90, maximum 90        |

## What the transform does

[`transform/franchises.v1/franchises.sql`](transform/franchises.v1/franchises.sql) is one `SELECT` from
`till.franchises`. It selects the eight columns and renames `name` to `franchise_name`. It filters nothing,
repairs nothing and derives no column; every check is the contract's, applied by meshkit afterwards.

## Data quality in action

- **Row rules (quarantine).** A row that breaks `required`, `minimum`, `maximum` or the `size` pattern is
  quarantined under a label of the form `<column> not_null`, `<column> >=`, `<column> <=`, `<column> pattern`
  (see [contracts.md](../../docs/contracts.md#rules-and-their-actions)). A null in a column with a
  `minimum`, `maximum` or `pattern` also quarantines the row.
- **Dataset rules (fail the run).** A repeated `franchise_id` fails with `broke unique`. If more than 10 %
  of the input rows are quarantined, the run fails with `broke quarantine threshold` and nothing is published.
- **On the sample data nothing breaks:** 48 input rows, 48 published, 0 quarantined. The tests assert exactly
  this in `ops.runs`, so `ops.franchises__franchises__quarantine` has no rows for the latest run. No
  demo plants a bad franchise.

## Sample data

[`generate_sample.py`](generate_sample.py) writes `till.franchises` (48 rows) with
`CREATE OR REPLACE TABLE`, so it replaces only that table and leaves the other `till` tables alone.

- Synthetic and deterministic: a fixed list of 48 cities (one franchise each, ids 1 to 48 in list order,
  name `Bakehouse <city>`, fixed district, country and coordinates) and a size drawn from a generator seeded
  with `20261025` (weights S 3, M 4, L 3, XL 1). Rewriting gives identical rows.
- `--root PATH`: the mesh root whose `warehouse/ordering.duckdb` is written (default: this repository).
- No `--scenario` flag.
- It has no dependency on the other generators.

```sh
uv run python ordering/franchises/generate_sample.py [--root PATH]
```

## Run and test

```sh
uv run python ordering/franchises/run.py      # publish franchises.franchises
task up                                       # setup, generate every sample, publish every product
uv run pytest ordering/tests/test_franchises.py ordering/tests/test_franchises_sample.py -q
```

`run.py` prints one line per port: `franchises.franchises.franchises v1.0.0: published 48, quarantined 0`.

| Test file                                                         | What it checks                                                                                                                                                                                                                                                                                                                                                           |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [`test_franchises.py`](../tests/test_franchises.py)               | Needs the built mesh. 48 rows published equal to `till.franchises` except the `name` rename; published columns are exactly the contract's and none is `pii` or `restricted`; sizes are in S/M/L/XL and coordinates on the globe; the contract's `size` pattern and coordinate ranges; primary key unique and the latest run logged as 48 in, 48 published, 0 quarantined |
| [`test_franchises_sample.py`](../tests/test_franchises_sample.py) | Runs the generator against a temporary root. 48 distinct ids and names; all four sizes used; coordinates in range; a rerun gives identical rows; other `till` tables are left alone                                                                                                                                                                                      |

## Failure demos

None of the five [demos](../../docs/demos.md) breaks this product. It is read by the `campaign_audience` and
`franchise_campaign_summary` products of Marketing, which a demo only touches through the full rebuild it
performs when it ends.
