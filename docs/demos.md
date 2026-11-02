# Demos

Six demos break the mesh on purpose, one guarantee each. Run them all with `task demos` or one at a
time with `task demo:<name>`. The commands are in the [README](../README.md); the guarantees they
exercise are in [contracts.md](contracts.md).

Every demo works the same way:

1. It starts from a built mesh (`task up`), makes one change, and runs the affected product.
2. It **exits 0 only if the expected failure happened**: a non-zero exit of the product, the expected
   words in its stderr, and the published table unchanged (`unknown-cookie` expects a publish, with the
   bad sales quarantined). Otherwise it prints
   `FAIL: expected <x>, got <y>` and exits 1.
3. Whatever the outcome, even on Ctrl-C, it restores every file it touched and **rebuilds the mesh**
   (`task sample run`) to the state `task up` leaves. The rebuild takes about 15 seconds, so each demo
   takes 15 to 30 seconds and `task demos` a couple of minutes.

The narration lines start with `==>`. The product's own error is the line after
`failed as expected (exit 1):`. File paths in the quoted errors are absolute on your machine; they are
shortened here.

Two practical notes:

- **Close other connections to `warehouse/*.duckdb`.** DuckDB allows one writer per file, so a SQL
  shell or UI holding a warehouse file blocks the demo. The harness then prints
  `close other connections to warehouse/*.duckdb and run the demo again`. The demos themselves read the
  warehouse read-only and close their connections straight after.
- **The demos do not depend on git state.** The two that compare contracts use `--before` and
  `--after` with a backup copy of the file, not a git ref.

## supplier-rename

`task demo:supplier-rename` (BH-18). The supplier renames the column `INGREDIENT` to
`INGREDIENT_NAME` in its CSV feed.

**What it breaks.** `catalog/ingredients/generate_sample.py --scenario rename-column` rewrites
`external/supplier/ingredients_feed.csv` with the renamed header, then the demo runs
`catalog/ingredients`.

**What to look for.**

```text
==> baseline: catalog.ingredients publishes 27 rows in ingredients.ingredient_sources
==> the supplier renames the column INGREDIENT to INGREDIENT_NAME in its feed
==> run catalog/ingredients: the ACL contract is the only reader of the feed
  failed as expected (exit 1): meshkit: ingredients.supplier_feed [.../supplier_feed.acl.odcs.yaml] broke external feed: missing ['INGREDIENT']; expected ['SUPPLIER_ID', ...], found ['SUPPLIER_ID', 'SUPPLIER_NAME', 'INGREDIENT_NAME', ...]
==> the published table is untouched: nothing downstream sees the supplier's change
  ingredients.ingredient_sources still holds 27 rows
```

The failure comes from the anti-corruption layer's header check, before any transform runs, and names
the missing column with the expected and found headers. The published table keeps its 27 rows, so
Catalog's consumers never see the supplier's change. Only the ACL contract
(`supplier_feed.acl.odcs.yaml`, owned by Catalog) knows the supplier's column names.

## quarantine

`task demo:quarantine` (BH-19). First the baseline quarantine, then the circuit breaker.

**What it breaks.** After a rebuild it reads what each product quarantined on its last run, then
`ordering/transactions/generate_sample.py --scenario over-threshold` makes the till write 200 more
rows with `quantity = 0` and runs `ordering/transactions`.

**What to look for.**

```text
==> start from a freshly built mesh
==> baseline: what each product quarantined on its last run, labelled with the rule that caught it
  ingredients: 3 quarantined {'LATITUDE <=': 1, 'INGREDIENT not_null': 1, 'CONTINENT pattern': 1}
  customers: 2 quarantined {'email pattern': 2}
  transactions: 3 quarantined {'quantity >=': 3}
==> the till writes 200 more quantity = 0 rows: 203 of 3,000 breach quantity >= 1
==> run ordering/transactions: 6.8% quarantined is over the contract's 5% threshold
  failed as expected (exit 1): meshkit: transactions.transactions.transactions [.../transactions.v1.odcs.yaml] broke quarantine threshold: 203 of 3000 rows quarantined (6.8% > 5%); quarantined rows kept, last good snapshot still serving
==> the breaker kept the last good snapshot and the bad rows are in quarantine
  transactions.transactions still holds 2997 rows; the failed run quarantined {'quantity >=': 203}
```

The baseline shows the planted bad rows, each labelled with the rule that caught it: three supplier
rows in `ops.acl__supplier_feed__quarantine`, two customers with a malformed email, three
transactions with `quantity = 0`. The published tables hold the rest, so the supplier feed publishes
27 of 30 rows, customers 298 of 300 and transactions 2,997 of 3,000. Then 203 of 3,000 rows (6.8%) is
strictly more than the 5% in `quarantine_threshold_pct`, so the run fails, the 2,997 published rows
stay, and the 203 bad rows are in `ops.transactions__transactions__quarantine` under the failed run's
`run_id`. Quarantine is in Ordering's own `ops` schema, so the customers' names and emails appear
there in clear.

## duplicate-key

`task demo:duplicate-key` (BH-20). The till writes transaction 42 twice.

**What it breaks.** `ordering/transactions/generate_sample.py --scenario duplicate-key` appends a copy
of transaction 42 to `till.transactions`, then the demo runs `ordering/transactions`.

**What to look for.**

```text
==> baseline: ordering.transactions publishes 2997 rows
==> the till writes transaction 42 twice
==> run ordering/transactions: a primary key must be unique, and quarantine cannot pick which copy is right
  failed as expected (exit 1): meshkit: transactions.transactions.transactions [.../transactions.v1.odcs.yaml] broke unique: (transaction_id) has duplicate value 42
==> the published table is untouched
  transactions.transactions still holds 2997 rows
```

A duplicate key is a fact about the whole table, so it fails the run instead of quarantining a row: no
rule can say which copy is the right one. The message names the column (`transaction_id`) and one
duplicated value (`42`). It reads `broke unique` because `transaction_id` is declared both
`primaryKey` and `unique: true` and the `unique` rule is checked first.

## upstream-break

`task demo:upstream-break` (BH-21). Catalog breaks the `products` v1 contract in two ways; both must
be caught.

**(a) A broken table.** The demo renames `product_name` to `name` in the published
`products.products` table, bypassing Catalog's own gate, and runs `recommendations/product_affinity`,
which reads it. **(b) A breaking contract edit.** It renames the property `product_name` in
`products.v1.odcs.yaml` without bumping the major version and runs the version check on the backup and
the edited file. The contract file is restored afterwards, and the mesh is rebuilt.

**What to look for.**

```text
==> (a) baseline: recommendations.product_affinity publishes 30 rows from catalog.products v1
==> (a) Catalog renames product_name to name in products.products, bypassing its own contract gate
==> (a) run recommendations/product_affinity: its input view is bound to the upstream contract
  failed as expected (exit 1): meshkit: product_affinity.products [.../products.v1.odcs.yaml] broke input conformance: upstream catalog.products v1.0.0 object products: column product_name is missing
  recommendations.product_affinity still holds 30 rows
==> (b) Catalog renames the property product_name in products.v1.odcs.yaml without bumping the major version
  .../products.v1.odcs.yaml: breaking property-added-or-removed at schema.products.properties.product_name -- NOT allowed (major stays 1)
```

In (a) the consumer fails before its transform, naming the upstream contract (`catalog.products`),
its version (`1.0.0`), the object and the column. Inputs are read through the upstream contract, so a
table that no longer honours it stops its consumers instead of feeding them wrong data, and
`product_affinity` keeps its 30 rows. In (b) the version check exits 1 listing the removed property
and why it is rejected: the major stays 1.

## contract-v2

`task demo:contract-v2` (BH-22). Nothing is broken: this is the shipped coexistence of `products` v1
(deprecated) and v2.

**What it shows.** v2 replaces `unit_price` (decimal dollars) with `unit_price_cents` (integer), which
breaks v1's consumers, so the major goes from 1 to 2 in a new file and a new schema. The demo
compares the two files, checks that both published tables describe the same cookies, then runs
`recommendations/product_affinity`, `recommendations/next_cookie` and `marketing/campaign_audience`.

**What to look for.**

```text
==> products v2 changes unit_price to unit_price_cents: breaking, so the major goes from 1 to 2
  .../products.v2.odcs.yaml: breaking property-added-or-removed at schema.products -- allowed (major 1 → 2)
  .../products.v2.odcs.yaml: breaking property-added-or-removed at schema.products.properties.unit_price -- allowed (major 1 → 2)
==> both majors stay published, and describe the same cookies
  products.products and products_v2.products both hold ['ck-001', 'ck-002', 'ck-003', 'ck-004', 'ck-005', 'ck-006']
==> Recommendations still reads v1: the deprecation warning is printed
  recommendations/product_affinity: meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
  recommendations/next_cookie: meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
==> Marketing has migrated to v2: no warning
  marketing/campaign_audience: no deprecation warning
```

The breaking change is reported but allowed, and the check exits 0, because the major was bumped. Both
majors are published, so each consumer migrates on its own schedule: Recommendations reads v1 and gets
the warning, naming the successor from `superseded_by`; Marketing reads v2 and gets none. This demo
runs three products and takes the longest.

## unknown-cookie

`task demo:unknown-cookie` (AD-016). The tills sell a cookie Catalog has not listed in
`products_v2.product_names`.

**What it shows.** `ordering/transactions` gives each sale Catalog's `product_id` once, in v2, by looking
the till's name up in Catalog's `product_names`. The demo rings 12 sales up as `Seoul Sesame`
(`generate_sample.py --scenario unknown-cookie`) and runs the product. v2 cannot give those sales an id,
so the contract's `required` rule quarantines them under `product_id not_null`, beside the 3 planted
`quantity = 0` sales; 15 of 3,000 (0.5%) is under the 5% threshold, so the run publishes. v1 carries only
the name and publishes them.

**What to look for.**

```text
==> the tills ring 12 sales up as Seoul Sesame, a cookie Catalog has not listed in product_names
==> run ordering/transactions: v2 looks each name up in Catalog's product_names, v1 keeps the name only
==> v2 quarantined the unknown name under product_id; v1 published it
  transactions v2.0.0: published 2985, quarantined 15 {'product_id not_null': 12, 'quantity >=': 3}
  transactions v1.0.0: published 2997, quarantined 3
==> PASS: a name Catalog has not listed is quarantined once, at the source, not dropped by each reader
```

Before v2, each reader of sales joined the till's name to the menu itself and silently dropped a sale it
could not match. Now the sale is caught once, by Ordering, counted in `ops.runs` and kept in quarantine
with its payload, and every reader of v2 sees the same 2,985 sales.

## `task breaking` and `main`

`task breaking` compares every contract with its copy at git ref `main` (`REF=<ref>` selects another
ref) and fails on a breaking change that keeps its major version. A contract that does not exist at the
ref counts as new and passes. When the working tree matches `main`, which is the case on a clean
checkout of `main`, every contract is identical to its copy and the check passes trivially: it only
guards a feature branch or uncommitted edits, by comparing them with `main`.

That is why the demos do not call `task breaking`. The `upstream-break` and `contract-v2` demos run
`python -m meshkit.versioning --before <backup> --after <file>`, which compares two files and needs no
git state.
