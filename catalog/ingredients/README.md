# catalog/ingredients

Answers the question "which supplier can provide which ingredient, and has Catalog approved them?".
It is the only door between the supplier's CSV feed and the rest of the mesh: the supplier's column
names and `Y`/`N` codes stop here, and Catalog's own model (`ingredient_sources`) comes out. Owning
team: `catalog-team` (owner, both contracts). Part of the [catalog domain](../README.md).

## Contracts

| File                                                                   | Id                      | Version | Status | Role        | Server / location                                       |
| ---------------------------------------------------------------------- | ----------------------- | ------- | ------ | ----------- | ------------------------------------------------------- |
| [`ingredients.v1.odcs.yaml`](contracts/ingredients.v1.odcs.yaml)       | `catalog.ingredients`   | 1.0.0   | active | output      | DuckDB `warehouse/catalog.duckdb`, schema `ingredients` |
| [`supplier_feed.acl.odcs.yaml`](contracts/supplier_feed.acl.odcs.yaml) | `catalog.supplier-feed` | 1.0.0   | active | ACL (input) | CSV `external/supplier/ingredients_feed.csv`            |

The output contract declares `slaProperties` `frequency` of 1 day. Readers of the table (here:
[`products`](../products/README.md) in the same domain and
[`supply_risk`](../../procurement/supply_risk/README.md) in Procurement) get a staleness warning if its
last published run is older.

## Inputs

| Input name (view in the SQL) | Upstream contract                                                      | Object             | Domain                                        |
| ---------------------------- | ---------------------------------------------------------------------- | ------------------ | --------------------------------------------- |
| `supplier_feed`              | [`supplier_feed.acl.odcs.yaml`](contracts/supplier_feed.acl.odcs.yaml) | `ingredients_feed` | same domain, but an external CSV, not a table |

The feed is not read directly. meshkit binds the input `supplier_feed` through the ACL contract, which
Catalog owns alone and which describes the supplier's vocabulary as it arrives:

1. **Existence.** The CSV at the server `path` must exist; otherwise the run fails with
   `broke external feed: file not found: <path>`.
2. **Header check.** Every property of the ACL object must be a column of the CSV (compared by name).
   A missing one fails the run before any transform with
   `broke external feed: missing [...]; expected [...], found [...]`. Extra CSV columns are ignored with a warning.
3. **Typed projection.** All values are read as text, then cast to the declared types (`integer`,
   `string`, `number`). A value that cannot be cast is quarantined with the rule `<col> type`.
4. **Row rules.** The ACL contract's `required` flags, `pattern` and `minimum`/`maximum` are checked
   per row; a row that breaks one is quarantined in `ops.acl__supplier_feed__quarantine` and never
   reaches the view. The quarantine payload keeps the CSV's own text values.
5. **Circuit breaker.** The ACL contract has `quarantine_threshold_pct: 20`: if the quarantined share
   of the feed's rows is strictly greater, the run fails before any transform.

The view `supplier_feed` holds the ten ACL columns (`SUPPLIER_ID`, `SUPPLIER_NAME`, `INGREDIENT`,
`CONTINENT`, `CITY`, `DISTRICT`, `SIZE`, `LONGITUDE`, `LATITUDE`, `APPROVED`) and only the clean
rows. `DISTRICT`, `SIZE`, `LONGITUDE` and `LATITUDE` are validated (the last three have rules) but not
used by the transform, so they are not published.

## Output: `ingredients.ingredient_sources`

Primary key (`supplier_id`, `ingredient_name`). No column is PII. `quarantine_threshold_pct`: 10.

| Column             | Type    | Classification | PII | Constraints                                             |
| ------------------ | ------- | -------------- | --- | ------------------------------------------------------- |
| `supplier_id`      | integer | internal       | no  | required, primary key (position 1)                      |
| `ingredient_name`  | string  | public         | no  | required, primary key (position 2), pattern `^[a-z ]+$` |
| `supplier_name`    | string  | internal       | no  | required                                                |
| `origin_continent` | string  | internal       | no  | required                                                |
| `origin_city`      | string  | internal       | no  | nullable                                                |
| `is_approved`      | boolean | internal       | no  | required                                                |

## What the transform does

[`transform/ingredients.v1/ingredient_sources.sql`](transform/ingredients.v1/ingredient_sources.sql)
is one `SELECT` over the view `supplier_feed`:

1. `SUPPLIER_ID` becomes `supplier_id`; `SUPPLIER_NAME` becomes `supplier_name`;
   `CONTINENT` becomes `origin_continent`; `CITY` becomes `origin_city`.
2. `INGREDIENT` becomes `ingredient_name` after `lower(trim(...))`, so `"Butter"`, `"EGGS"` and
   `" cinnamon"` are published as `butter`, `eggs` and `cinnamon`.
3. `APPROVED = 'Y'` becomes the boolean `is_approved`; any other value of `APPROVED` gives `false`
   (the ACL pattern already limits it to `Y` or `N`).
4. `DISTRICT`, `SIZE`, `LONGITUDE` and `LATITUDE` are not selected.

No supplier column name survives into the published table (checked by the test
`test_no_supplier_column_or_yn_code_is_published`).

## Data quality in action

Rows quarantined at the ACL, with the rule label as it appears in `ops.acl__supplier_feed__quarantine`
(the same labels the tests and the `quarantine` demo assert):

| Rule label            | Planted row                                   |
| --------------------- | --------------------------------------------- |
| `INGREDIENT not_null` | supplier 103, empty `INGREDIENT`              |
| `LATITUDE <=`         | supplier 107, sugar, `LATITUDE` 123.4         |
| `CONTINENT pattern`   | supplier 112 (`CONTINENT` Atlantis), cinnamon |

Guarantees that stop the run (exit 1, nothing new published, one stderr line
`meshkit: ingredients.<port> [<contract file>] broke <guarantee>: <detail>`):

- `external feed`: the CSV is missing, or its header lacks an ACL column (the `supplier-rename` demo).
- `quarantine threshold`: more than 20% of the feed quarantined at the ACL, or more than 10% of the
  output rows quarantined at the output port.
- `primary key`: two clean rows with the same (`supplier_id`, `ingredient_name`). This is a dataset
  rule, so the run fails instead of quarantining. Because names are trimmed and lower-cased, two feed
  rows that differ only in case or spaces would collide.

On the sample data the feed has 30 rows: 3 are quarantined at the ACL and 27 reach the transform.
`ops.runs` records the output port as `input_rows` 27, `published_rows` 27, `quarantined_rows` 0; the
ACL quarantine is not counted there. The quarantine table is append-only, so it holds 3 more rows per
run.

## Sample data

[`generate_sample.py`](generate_sample.py) plays the supplier. It is synthetic and deterministic: the
data is a literal list in the file (twelve suppliers, thirteen ingredients), so every run, and every
`--root`, writes identical bytes. It writes only
`<root>/external/supplier/ingredients_feed.csv`: a header in the supplier's vocabulary and 30 data
rows, 27 good and 3 planted bad (see the table above). The supplier's habits are kept on purpose:
mixed case and stray spaces in `INGREDIENT`, `Y`/`N` codes in `APPROVED`. Matcha's only supplier (109)
is not approved, which later makes the Tokyo Tidbits cookie unavailable.

```sh
uv run python catalog/ingredients/generate_sample.py [--root PATH] [--scenario rename-column]
```

| Flag                       | Effect                                                                                   |
| -------------------------- | ---------------------------------------------------------------------------------------- |
| `--root PATH`              | Mesh root to write under (default: the repository root, two folders above the script)    |
| `--scenario rename-column` | Writes the header with `INGREDIENT_NAME` instead of `INGREDIENT`; the rows are unchanged |

## Run and test

```sh
task up                                       # whole mesh from a clean checkout
uv run python catalog/ingredients/run.py      # this product only; needs the CSV
uv run pytest catalog/tests/test_ingredients.py catalog/tests/test_ingredients_sample.py -q
```

| Test file                                                           | What it checks                                                                                                                                                                                                                                                                                                                                      |
| ------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`test_ingredients_sample.py`](../tests/test_ingredients_sample.py) | The generator, in a temporary root: supplier header, 30 rows, exactly 3 planted bad rows (one of each kind), the other 27 pass the ACL rules and have unique keys, 13 ingredients over 12 suppliers, matcha has no approved supplier and every other ingredient has one, reruns are byte-identical, `rename-column` changes only the header         |
| [`test_ingredients.py`](../tests/test_ingredients.py)               | The real mesh (run `task up` first): 27 of 30 rows published, the ACL quarantine holds the 3 rows with their rule labels and the supplier's raw values, the published columns and `BOOLEAN` type, `is_approved` and name normalisation, the `ops.runs` row (27 / 27 / 0), and a missing CSV fails naming `ingredients_feed.csv` without a traceback |

`test_ingredients.py` reads the shared `warehouse/catalog.duckdb`, so do not run it in parallel with a
run.

## Failure demos

See [docs/demos.md](../../docs/demos.md).

- [`supplier-rename`](../../docs/demos.md#supplier-rename) (`task demo:supplier-rename`): the supplier
  renames `INGREDIENT`; the ACL header check stops the run and the 27 published rows stay.
- [`quarantine`](../../docs/demos.md#quarantine) (`task demo:quarantine`): its baseline lists the 3
  ACL quarantine rows by rule label.
