# catalog/products

The cookie menu: one row per cookie with its name, its price and whether it can be baked today, plus
the recipe lines (which ingredients go into which cookie), and `product_names`: every name a cookie has
been sold under, which other domains look a sold cookie up in (AD-016). `is_available` is the business
answer; it is derived from the approved suppliers published by [`ingredients`](../ingredients/README.md).
Owning team: `catalog-team` (owner, both contracts). Part of the [catalog domain](../README.md).

The product publishes two major versions of the same contract from one run: v1 (price in decimal US
dollars, deprecated) and v2 (price in integer cents, active). Only v2 publishes `product_names`.

## Contracts

| File                                                       | Id                 | Version | Status     | Role   | Server / location                                       |
| ---------------------------------------------------------- | ------------------ | ------- | ---------- | ------ | ------------------------------------------------------- |
| [`products.v2.odcs.yaml`](contracts/products.v2.odcs.yaml) | `catalog.products` | 2.1.0   | active     | output | DuckDB `warehouse/catalog.duckdb`, schema `products_v2` |
| [`products.v1.odcs.yaml`](contracts/products.v1.odcs.yaml) | `catalog.products` | 1.0.0   | deprecated | output | DuckDB `warehouse/catalog.duckdb`, schema `products`    |

Both declare `slaProperties` `frequency` of 1 day and `quarantine_threshold_pct: 0`. v1 has
`superseded_by: catalog/products/contracts/products.v2.odcs.yaml`, which is what a reader of v1 sees in
the deprecation warning. Both files share the id and differ in version, file and schema. The breaking
change is `unit_price` (decimal) replaced by `unit_price_cents` (integer), hence a new major. v2 went
from 2.0.0 to 2.1.0 when it added the `product_names` object: a new object breaks no reader, so
`task breaking` asks for no new major.

## Inputs

| Input name (view in the SQL) | Upstream contract                                                               | Object               | Domain      |
| ---------------------------- | ------------------------------------------------------------------------------- | -------------------- | ----------- |
| `ingredients`                | [`ingredients.v1.odcs.yaml`](../ingredients/contracts/ingredients.v1.odcs.yaml) | `ingredient_sources` | same domain |

The input is declared once, in `products.v2.odcs.yaml`; v1 declares none, and meshkit unions the
inputs of all of a product's contracts, so the same view feeds both versions. Because the upstream is
in the same domain database, it is read in place (no second attach). meshkit builds the view from the
upstream contract: only the columns that contract declares are visible, and before any transform it
checks that the table exists and that each column has the declared type family. If the upstream breaks
its contract, this product fails with `input conformance` instead of reading bad data.

The second source is `recipe_book.cookies`, `recipe_book.recipe_lines` and `recipe_book.cookie_names`, a schema of Catalog's own
database written by [`generate_sample.py`](generate_sample.py). It is internal and uncontracted: only
this product reads it, and the SQL names it directly.

## Output

Two tables per contract, in schema `products_v2` (v2) and `products` (v1), and a third in v2,
`product_names`. Primary keys: `product_id` for `products`; (`product_id`, `ingredient_name`) for
`recipe_lines`; `product_name` for `product_names`. No column is PII, all are `public`. `quarantine_threshold_pct`: 0 (any quarantined row fails the run).

`products` (v2 / v1):

| Column                  | Type                    | Classification | PII | Constraints                                            |
| ----------------------- | ----------------------- | -------------- | --- | ------------------------------------------------------ |
| `product_id`            | string                  | public         | no  | required, unique, primary key, pattern `^ck-[0-9]{3}$` |
| `product_name`          | string                  | public         | no  | required                                               |
| `unit_price_cents` (v2) | integer                 | public         | no  | required, minimum 1                                    |
| `unit_price` (v1)       | number, `DECIMAL(10,2)` | public         | no  | required, minimum 0.01                                 |
| `is_available`          | boolean                 | public         | no  | required                                               |

`recipe_lines` (same in v1 and v2):

| Column            | Type   | Classification | PII | Constraints                        |
| ----------------- | ------ | -------------- | --- | ---------------------------------- |
| `product_id`      | string | public         | no  | required, primary key (position 1) |
| `ingredient_name` | string | public         | no  | required, primary key (position 2) |

`product_names` (v2 only): one row per name, current and retired, so one name always means one cookie.
[`ordering/transactions`](../../ordering/transactions/README.md) v2 reads it to give each sale its
`product_id`.

| Column         | Type   | Classification | PII | Constraints                                                   |
| -------------- | ------ | -------------- | --- | ------------------------------------------------------------- |
| `product_name` | string | public         | no  | required, unique, primary key                                 |
| `product_id`   | string | public         | no  | required, pattern `^ck-[0-9]{3}$`                             |
| `valid_from`   | date   | public         | no  | required: the first day the cookie was sold under this name   |
| `valid_to`     | date   | public         | no  | the day the name stopped, exclusive; empty while it is in use |

## What the transform does

Each contract has its own folder of SQL, one `SELECT` per object:
[`transform/products.v2/`](transform/products.v2/) and [`transform/products.v1/`](transform/products.v1/).

1. **`products.sql`** reads `recipe_book.cookies` (`code`, `name`, `price_usd`) and renames
   `code` to `product_id` and `name` to `product_name`.
2. **Price.** v1 publishes `price_usd` as `unit_price`. v2 publishes
   `CAST(price_usd * 100 AS BIGINT)` as `unit_price_cents` (`3.50` becomes `350`).
3. **`is_available`** is `NOT EXISTS` a recipe line of the cookie for which `NOT EXISTS` an
   `ingredients` row with the same `ingredient_name` and `is_approved` true. In words: a cookie is
   available when every ingredient in its recipe has at least one approved supplier. Two consequences
   of how it is coded: an ingredient that has no row at all in `ingredients` counts as unapproved, and
   a cookie with no recipe lines would be available.
4. **`recipe_lines.sql`** is
   `SELECT cookie_code AS product_id, ingredient_name FROM recipe_book.recipe_lines`, unchanged apart from the rename.
5. **`product_names.sql`** (v2 only) reads `recipe_book.cookie_names` and renames `name` to
   `product_name` and `cookie_code` to `product_id`. A name listed twice fails the run with
   `broke unique`, so a name can never mean two cookies.

v1 and v2 differ only in the price column (see the diff of the two `products.sql` files).

## Data quality in action

- **Quarantine.** The contracts' row rules apply to every published table: `required`, the
  `product_id` pattern and the price minimum. A row that breaks one is quarantined under a label such
  as `product_id pattern` (format `<col> pattern`, `<col> >=`, `<col> not_null`, see
  [contracts.md](../../docs/contracts.md#rules-and-their-actions)). The tests do not plant such a
  row.
- **Circuit breaker.** The threshold is 0, so one quarantined row fails the run with
  `broke quarantine threshold`, and the previous snapshot stays published.
- **Dataset rules.** A duplicate `product_id` fails the run with `broke unique` (the `unique` rule is
  checked before the primary key); a duplicate (`product_id`, `ingredient_name`) fails it with
  `broke primary key`.
- **Upstream.** A broken `ingredients` table fails the run with `broke input conformance`.
- **Contract order.** Both contracts are built and staged first, so a transform, quarantine or dataset
  failure in either one stops the run before anything is published. Then they are audited and published
  one at a time in file-name order, v1 then v2; if v2 fails there, v1, already published in the same
  run, stays published.

On the sample data every row passes: `ops.runs` records 6 / 6 / 0 (input, published, quarantined) for
both `products` ports, 33 / 33 / 0 for both `recipe_lines` ports and 7 / 7 / 0 for `product_names`. Only Tokyo Tidbits (`ck-004`) has
`is_available` false: its recipe needs matcha, and matcha's only supplier is not approved. The other
five are available.

| product_id | product_name           | v1 `unit_price` | v2 `unit_price_cents` | `is_available` |
| ---------- | ---------------------- | --------------: | --------------------: | -------------- |
| `ck-001`   | Golden Gate Ginger     |            3.50 |                   350 | true           |
| `ck-002`   | Outback Oatmeal        |            3.25 |                   325 | true           |
| `ck-003`   | Austin Almond Biscotti |            4.00 |                   400 | true           |
| `ck-004`   | Tokyo Tidbits          |            4.50 |                   450 | false          |
| `ck-005`   | Pearly Pies            |            3.75 |                   375 | true           |
| `ck-006`   | Orchard Oasis          |            3.95 |                   395 | true           |

`product_names` holds the six menu names, in use since 2026-01-01, and one retired name: `ck-005` was
sold as `Pecan Pies` until it was renamed `Pearly Pies` on 2026-09-15, so `Pecan Pies` has `valid_to`
2026-09-15 and `Pearly Pies` `valid_from` 2026-09-15.

## Sample data

[`generate_sample.py`](generate_sample.py) is Catalog's recipe book, the system of record behind the
product. It is synthetic and deterministic: six cookies and their recipes are literal lists in the
file (33 recipe lines), and every ingredient used is one the supplier feed offers. It
writes the tables `recipe_book.cookies` (`code`, `name`, `price_usd` as `DECIMAL(10,2)`),
`recipe_book.recipe_lines` (`cookie_code`, `ingredient_name`) and `recipe_book.cookie_names` (`name`,
`cookie_code`, `valid_from`, `valid_to`: the seven names above) into `<root>/warehouse/catalog.duckdb`,
creating the schema if needed, replacing the three tables (so a rerun yields identical rows) and
leaving other schemas of the file alone.

```sh
uv run python catalog/products/generate_sample.py [--root PATH]
```

| Flag          | Effect                                                                                |
| ------------- | ------------------------------------------------------------------------------------- |
| `--root PATH` | Mesh root to write under (default: the repository root, two folders above the script) |

There is no `--scenario` flag.

## Run and test

```sh
task up                                    # whole mesh from a clean checkout
uv run python catalog/ingredients/run.py   # products reads the published ingredients, so run this first
uv run python catalog/products/run.py      # this product only
uv run pytest catalog/tests/test_products.py catalog/tests/test_products_sample.py catalog/tests/test_products_isolated.py -q
```

| Test file                                                         | What it checks                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                              |
| ----------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`test_products_sample.py`](../tests/test_products_sample.py)     | The generator, in a temporary root: the six cookies, positive two-decimal prices and a recipe each, Tokyo Tidbits includes matcha, every recipe ingredient exists in the supplier feed, the seven cookie names with `Pecan Pies` retired on 2026-09-15, reruns give identical rows, other schemas of the file are left alone                                                                                                                                                                                                                                                                                                                                                                                                |
| [`test_products.py`](../tests/test_products.py)                   | The real mesh (run `task up` first): v2 holds the six cookies in integer cents, only Tokyo Tidbits is unavailable (recomputed in Python from the recipe book and the published ingredients), recipe lines match the recipe book, the run log shows the three v2 ports published in full with nothing quarantined, `product_names` holds the six menu names and `Pecan Pies`, v1 and v2 hold the same ids and v1 price times 100 equals v2 cents, v1 otherwise equals v2 (names, availability, recipe lines), one run published all five ports, the v2 contract declares the id pattern and the minimum, v2 is 2.1.0 and declares `product_names` with its four columns, v1 is `deprecated` and `superseded_by` points to v2 |
| [`test_products_isolated.py`](../tests/test_products_isolated.py) | A mini-mesh in a temporary root: a name listed twice fails the run with `broke unique` naming it, and a malformed `product_id` is quarantined and trips the zero threshold; either way `product_names` keeps its rows                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                       |

`test_products.py` reads the shared `warehouse/catalog.duckdb`, so do not run it in parallel with a
run.

## Failure demos

See [docs/demos.md](../../docs/demos.md).

- [`contract-v2`](../../docs/demos.md#contract-v2) (`task demo:contract-v2`): nothing is broken; it
  shows v1 and v2 published side by side, the breaking change allowed because the major was bumped, the
  deprecation warning for the readers of v1 and none for the reader of v2.
- [`upstream-break`](../../docs/demos.md#upstream-break) (`task demo:upstream-break`): the published
  `products.products` loses `product_name`, and its consumer `recommendations/product_affinity` stops;
  a rename of that property in `products.v1.odcs.yaml` without a major bump is rejected by the version
  check.
