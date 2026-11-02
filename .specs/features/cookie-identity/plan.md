# Cookie identity

**Approved**: 2026-11-01 - user: "go ahead"

## Problem

The mesh has no shared identity for its main entity, the cookie. Catalog names a cookie `ck-005`;
Ordering's tills record the name they ring up, `Pearly Pies`, and `ordering.transactions` publishes only
that name. So every product that needs to know which cookie a sale was for matches names by hand:
`product_affinity`, `next_cookie` and `supply_risk` each run
`INNER JOIN products AS p ON t.product_name = p.product_name`, and each one silently drops any sale
whose name is not on today's menu (`product_affinity.sql` says so: "transactions whose cookie name is
not on the menu join to nothing and are ignored"). Nobody is told: no quarantine, no warning, no
count. The cost lands on the consumers: three teams in two domains own the same translation, written
three times, and a renamed cookie would vanish from all three at once while every run reports success.

Evidence: the user, 2026-11-01, after the data product qualities in `docs/architecture.md` were
checked against Dehghani's *Data Mesh*: "Are we really interoperable?". The shared keys today:
`transactions` carries `customer_id` and `franchise_id` but no `product_id`; its contract's `usage`
says "The cookie is recorded by product_name, not by product id, so join it to the cookie menu on
name". AD-016 in `.specs/STATE.md` records the decision this plan builds.

When this ships, a product that reads sales joins them to the menu on `product_id`, as it does for
customers and franchises. Catalog owns which names mean which cookie, including names it has retired,
and Ordering resolves each sale once. A sale under a cookie's old name still counts for that cookie;
a sale under a name Catalog has never listed is quarantined and counted in `ops.runs`, instead of
disappearing downstream.

## Shape

This reuses meshkit as it is: the input ports and their binding, the contract gate's `required` and
`pattern` row rules that quarantine a bad row, the circuit breaker, majors side by side with
`superseded_by` (as `products` v1 and v2 already do), and the demo harness. No meshkit change. The
rules that change an outcome run in SQL transforms (`catalog/products/transform/products.v2/`,
`ordering/transactions/transform/transactions.v2/`, the four consumers' transforms) and in the
till generator, all reached by each domain's own `tests/` (run by `task test`) and by `demos/tests`.

1. `task sample` -> `catalog/products/generate_sample.py` (exists) - also writes
   `recipe_book.cookie_names` (new): one row per name a cookie has been sold under, with its dates
2. `task sample` -> `ordering/transactions/generate_sample.py` (exists) - the tills ring up `ck-005`
   as `Pecan Pies` before 2026-09-15 and as `Pearly Pies` from then on; every other value is
   unchanged
3. `task run` -> `catalog/products/run.py` -> `meshkit.run_product` (exists) - runs the new
   `transform/products.v2/product_names.sql` and publishes `products_v2.product_names`, contract
   `products.v2` 2.1.0 (door 1)
4. `task run` -> `ordering/transactions/run.py` -> `meshkit.run_product` (exists) - binds the input
   `product_names` (door 4), runs `transform/transactions.v2/transactions.sql`, which looks up each
   sale's name, then the gate quarantines a sale whose `product_id` is NULL and publishes
   `transactions_v2.transactions` (door 2). `transactions.v1` is published from the same run as
   before, `deprecated` (door 3)
5. `task run` -> `product_affinity`, `next_cookie`, `campaign_audience`, `supply_risk` (exist) - read
   `transactions` v2 and join sales to the menu on `product_id`
6. `task discover` -> `meshportal` (exists) - indexes the new contract version, the two new ports and
   the new lineage edge with no index change; the portal graph's layout (`graph.js`, exists) gains a spacing
   force inside a domain, because `ordering` now holds four dots and four cannot all rest 100 apart (user,
   2026-11-01, mid-build)
7. `task demo:unknown-cookie` -> `demos/unknown_cookie.py` (new) - the tills sell a cookie Catalog
   has not listed; v2 quarantines those sales, v1 still publishes them; the mesh is rebuilt

```mermaid
flowchart LR
    CG["1. catalog/products/generate_sample.py (exists)<br/>recipe_book.cookie_names (new)"] --> CR["3. meshkit.run_product (exists)<br/>catalog/products: products_v2.product_names (door 1)"]
    OG["2. ordering/transactions/generate_sample.py (exists)<br/>Pecan Pies before 2026-09-15"] --> OR["4. meshkit.run_product (exists)<br/>ordering/transactions: v2 (door 2), v1 deprecated (door 3)"]
    CR -- "input product_names (door 4)" --> OR
    OR -. "unmatched name" .-> Q[("quarantine + ops.runs (exists)")]
    OR -- "5. transactions.v2, join on product_id" --> C["product_affinity, next_cookie,<br/>campaign_audience, supply_risk (exists)"]
    CR & OR & C --> IDX["6. meshportal (exists)"]
    D["7. demos/unknown_cookie.py (new)"] -. "--scenario unknown-cookie" .-> OG
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `transactions.product_name` meant "the cookie's menu name" (the v1 `usage` tells readers to join on it); it now means "the name the till rang up, which may be a name the cookie no longer has". `product_id` in v2 is the cookie's identity. Who branches on the name today: the three transforms above; `campaign_audience` reads `transactions` but not the name |
| stored data | every published table is replaced whole by each run (AD-003 full refresh); nothing to migrate. `till.transactions` changes for the ck-005 sales before 2026-09-15 only (criterion 8) |
| readers | `transactions` v1: its four consumers move to v2 (criteria 15-17); nothing else reads v1, so no run prints the MK-25 warning for it (criterion 18). `products_v2.product_names`: read only by `transactions` v2. The meshportal index and its tests' counts (criterion 25), and the portal graph's layout, whose 70-unit floor (lineage-graph AC 30) a fourth `ordering` dot broke (checks C28, C33). The quarantine and duplicate-key demos, which count `transactions.transactions` rows (criterion 22). The docs and READMEs that name `transactions.v1` as an input (criteria 26-28) |

```mermaid
erDiagram
    RECIPE_BOOK_COOKIES ||--o{ RECIPE_BOOK_COOKIE_NAMES : "was sold as"
    PRODUCTS_V2_PRODUCTS ||--o{ PRODUCTS_V2_PRODUCT_NAMES : "is named by"
    PRODUCTS_V2_PRODUCT_NAMES ||--o{ TRANSACTIONS_V2 : "resolves the name of"
    TILL_TRANSACTIONS ||--|| TRANSACTIONS_V1 : "published as"
    TILL_TRANSACTIONS ||--o| TRANSACTIONS_V2 : "published as, unless quarantined"
```

New: `recipe_book.cookie_names`, `products_v2.product_names`, `transactions_v2.transactions`, and the
relation "a name resolves to one cookie". One-way constraints: `product_names.product_name` is the
primary key, so one name means one cookie for all time (door 1); `transactions_v2.product_id` is
required (door 2).

## Surface

None - no route; the consumed surfaces are contracts, listed as doors under Landing.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Catalog's name lookup, a port other domains bind to | In `catalog/products/contracts/products.v2.odcs.yaml`, `version: 2.1.0`, a third object `name: product_names`, `physicalName: product_names`, published at `products_v2.product_names`, with `product_name` (string, `primaryKey: true`, `required`, `unique`, `public`), `product_id` (string, `required`, pattern `^ck-[0-9]{3}$`, `public`), `valid_from` (date, `required`, `public`), `valid_to` (date, nullable, `public`; NULL while the name is in use, exclusive otherwise). One row per name, current names included | Match by name and sale date (user, 2026-11-01, chose name only): a name could mean two cookies at two times, but meshkit cannot check that date ranges do not overlap, so an overlap would duplicate a sale and fail the whole run. A separate Catalog product for names: one more product, contract and run for a table built from the same `recipe_book`; and products v3: nothing breaks, so `datacontract breaking` does not ask for a major |
| 2. `transactions` v2, a contract four products bind to | `ordering/transactions/contracts/transactions.v2.odcs.yaml`, `id: ordering.transactions`, `version: 2.0.0`, `status: active`, server schema `transactions_v2`, object `transactions`; the v1 properties unchanged plus `product_id` (string, `required`, pattern `^ck-[0-9]{3}$`, `internal`), placed after `product_name`; `quarantine_threshold_pct: 5`; the `quality` check of v1; transform `ordering/transactions/transform/transactions.v2/transactions.sql` | Add `product_id` to v1 as 1.1.0 (user, 2026-11-01, chose a new major): a sale with an unknown name would leave v1, so v1's rows would change under its readers, against AD-007 |
| 3. `transactions` v1 deprecated | `status: deprecated`, `customProperties` `superseded_by: ordering/transactions/contracts/transactions.v2.odcs.yaml`, `version: 1.0.0` kept, as `products` v1 did; still published from the same run | Retire v1 now: every consumer moves in this change, but the mesh keeps the old major published until the owner retires it, as with `products` v1 (AD-007) |
| 4. A source-aligned product with a cross-domain input | `transactions.v2` declares `inputs: [{name: product_names, contract: catalog/products/contracts/products.v2.odcs.yaml, object: product_names}]`; `ordering/transactions` now depends on `catalog/products` having run (`task run` already runs Catalog first) | The till recording Catalog's id (conformist; the user does not want the domains to share a model, AD-016). A separate aggregate that only repairs the join (AD-016: no value of its own) |

- Nothing else in this change is hard to reverse: `recipe_book.cookie_names` is Catalog's internal,
  uncontracted source, and the transforms, the demo and the docs are code

## Criteria

### S1: Catalog publishes which names mean which cookie (P1)

`products_v2.product_names` holds every name each cookie has been sold under.

**Acceptance Criteria**

1. WHEN `catalog/products` runs on the sample data THEN `products_v2.product_names` SHALL hold 7 rows: the six menu names with `valid_from` 2026-01-01 and `valid_to` NULL, except `Pearly Pies` with `valid_from` 2026-09-15; and (`Pecan Pies`, `ck-005`, 2026-01-01, 2026-09-15)
   - `Pecan Pies` → `ck-005`, `valid_to` 2026-09-15; `Golden Gate Ginger` → `ck-001`, `valid_to` NULL
2. The `catalog.products` v2 contract SHALL have `version: 2.1.0` and the `product_names` object of door 1, with exactly the four properties named there
3. WHEN `catalog/products` runs THEN the system SHALL publish the same rows as before this change in `products_v2.products`, `products_v2.recipe_lines` and both v1 tables (6 products, the same recipe lines)
4. IF `recipe_book.cookie_names` holds two rows with the same name THEN the `catalog/products` run SHALL fail naming `product_name` and the duplicated value, and `products_v2.product_names` SHALL keep its previous rows
   - `Pecan Pies` twice, for `ck-005` and `ck-002` → run fails, `broke unique` naming `Pecan Pies`
5. IF a `recipe_book.cookie_names` row has a `product_id` that does not match `^ck-[0-9]{3}$` THEN the system SHALL quarantine that row and not publish it
   - `ck-5` → quarantined; `ck-005` → published
6. WHEN `meshkit.versioning` compares the `catalog.products` v2 contract at `main` with this change THEN it SHALL report no breaking change (exit 0)

### S2: Ordering resolves each sale once (P1)

`transactions_v2.transactions` carries Catalog's `product_id` for every sale it publishes.

**Acceptance Criteria**

7. WHEN `ordering/transactions` runs on the sample data THEN `transactions_v2.transactions` SHALL publish 2,997 rows, each with a `product_id` matching `^ck-[0-9]{3}$`, quarantine 3 (ids 100, 1500, 2900), and `ops.runs` SHALL record (`ordering.transactions`, `2.0.0`, 3000, 2997, 3)
8. The till generator SHALL ring up `ck-005` as `Pecan Pies` for every sale with `transacted_at` before 2026-09-15 00:00 and as `Pearly Pies` from then on, with every other column of every sale equal to today's generator's output for the same seed
   - a ck-005 sale at 2026-09-14 23:59:59 → `Pecan Pies`; at 2026-09-15 00:00:00 → `Pearly Pies`
9. WHEN `ordering/transactions` runs THEN every published v2 row SHALL have the `product_id` of the `product_names` row whose `product_name` equals the sale's name
   - `Pecan Pies` → `ck-005`; `Pearly Pies` → `ck-005`; `Tokyo Tidbits` → `ck-004`
10. WHEN `ordering/transactions` runs THEN `transactions_v2.transactions` SHALL keep the till's name in `product_name`: the `Pecan Pies` sales publish `Pecan Pies`, not the menu's current name
11. WHEN `ordering/transactions` runs THEN `transactions_v2.transactions` SHALL have v1's ten columns plus `product_id`, and for every published sale the ten shared columns SHALL equal its v1 row
12. IF a sale's name is not in `products_v2.product_names` THEN `transactions` v2 SHALL quarantine that sale with the `product_id` not-null rule as its reason, and `transactions` v1 SHALL still publish it
    - `Seoul Sesame` (no row in `product_names`) → in v2's quarantine, in v1's published table; `Pecan Pies` → published in both
13. WHEN `ordering/transactions` runs on the sample data THEN `transactions.transactions` (v1) SHALL publish the same 2,997 sales as before this change, with `Pecan Pies` as the name of the ck-005 sales before 2026-09-15, and `ops.runs` SHALL record (`ordering.transactions`, `1.0.0`, 3000, 2997, 3)
14. The `ordering.transactions` v1 contract SHALL have `status: deprecated`, `version: 1.0.0` and the `superseded_by` of door 3
15. IF `products_v2.product_names` does not exist when `ordering/transactions` runs THEN the run SHALL fail before any transform, naming the input `product_names`, and publish neither version

### S3: Consumers join sales to the menu on the key (P1)

The four products that read sales read v2 and stop matching names.

**Acceptance Criteria**

16. The contracts of `product_affinity`, `next_cookie`, `campaign_audience` and `supply_risk` SHALL each declare their `transactions` input as the `transactions` v2 contract, and no product's contract SHALL name the v1 contract as an input
17. The transforms of `product_affinity`, `next_cookie` and `supply_risk` SHALL join `transactions` to `products` on `product_id`, and no transform in the mesh SHALL join them on `product_name`
18. WHEN `task run` runs on the sample data THEN no product run SHALL print a deprecation warning naming `ordering.transactions`
19. WHEN `task run` runs on the sample data THEN `product_affinity`, `next_cookie`, `campaign_audience`, `franchise_campaign_summary` and `supply_risk` SHALL publish the same rows as before this change
    - `supply_risk` still counts all 2,997 published sales as at risk, the `Pecan Pies` sales included in ck-005's; a name join would have left them out
20. WHEN `product_affinity`, `next_cookie` and `supply_risk` run on a mesh where some sales carry `Pecan Pies` THEN they SHALL count those sales for `ck-005`
    - with the ck-005 sales before 2026-09-15 named `Pecan Pies`, ck-005's buyer count in `product_affinity` equals its count when every sale is named `Pearly Pies`

### S4: The unknown-cookie demo (P2)

A demo shows what happens when the tills sell a cookie Catalog has not listed.

**Acceptance Criteria**

21. WHEN `ordering/transactions/generate_sample.py --scenario unknown-cookie` runs THEN the till SHALL hold 3,000 sales of which 12 are named `Seoul Sesame`, with every other value as in the sample data
22. WHEN `task demo:unknown-cookie` runs THEN it SHALL exit 0 after showing: v2 publishes 2,985 and quarantines 15, 12 of them for `product_id`; v1 publishes 2,997; and the mesh rebuilt to its `task up` state
23. WHEN `task demos` runs THEN it SHALL run six demos, `unknown-cookie` among them, and `task demo:quarantine` and `task demo:duplicate-key` SHALL still exit 0
24. IF the unknown-cookie run does not quarantine the 12 sales THEN the demo SHALL exit 1 naming the expected and the actual count, and still rebuild the mesh

### S5: The docs say what the mesh now does (P2)

The docs and READMEs describe the mesh as built.

**Acceptance Criteria**

25. WHEN `task discover` runs on the built mesh THEN it SHALL print `discovery: 12 contracts, 16 ports, 98 columns, 19 lineage edges -> discovery/`, and the meshportal README and tests SHALL say the same
26. The architecture doc (`docs/architecture.md`) SHALL say, in the Interoperable and composable row, that sales carry Catalog's `product_id` resolved through `product_names`, count ten products, twelve output contracts and thirteen contract files, and draw in its lineage diagram the four consumers reading `transactions.v2` and `transactions` reading `product_names`
27. Every README and doc outside `.specs/` that lists a product's inputs SHALL name `transactions.v2` where the product reads sales, and the READMEs of `ordering/transactions` and `catalog/products` SHALL describe v2, the deprecated v1 and `product_names`
28. The demos doc (`docs/demos.md`) SHALL describe the `unknown-cookie` demo with its expected output, and the governance doc (`docs/governance.md`) SHALL say twelve output contracts declare a frequency
29. The decision log (`.specs/STATE.md`) SHALL show AD-016 as `active`, with the name-only match recorded

## Out of scope

| Excluded | Why |
| --- | --- |
| Retiring `transactions` v1 | The owner retires a major when it chooses (AD-007); v1 stays published and deprecated, like `products` v1 |
| Moving `product_affinity` and `next_cookie` off `products` v1 | A separate migration; they join on `product_id`, which v1 and v2 share |
| Matching by name and sale date | User, 2026-11-01, chose name only; the dates are for readers |
| Checking that `product_names.product_id` exists in `products` | meshkit has no cross-object reference check; it belongs to the shared-key policy AD-016 leaves as a follow-up |
| A mesh-wide policy declaring shared keys (`product_id`, `customer_id`, `franchise_id`) | AD-016: a follow-up, not this change |
| Resolving names in `transactions` v1 | v1 is frozen for its readers; v2 is the resolved major |
| The portal layout of a domain with more than 5 dots | The 150-unit ceiling breaks past 5 dots with or without the spacing force (Verifier, 2026-11-01); the mesh's largest domain has 4 |
| Planting an unknown name in the base sample data | User, 2026-11-01, chose a demo scenario; the base data keeps 2,997 published sales |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| How a sale's name is matched | By name only; `product_name` is the lookup's primary key | User, 2026-11-01, chose "By name only (Recommended)" | y |
| The rename in the sample data | `ck-005` sold as `Pecan Pies` before 2026-09-15, `Pearly Pies` from then on | User, 2026-11-01, chose "Yes, plant one rename (Recommended)", whose example this is | y |
| How an unknown name is shown | A `--scenario unknown-cookie` and `task demo:unknown-cookie` | User, 2026-11-01, chose "A demo scenario (Recommended)" | y |
| Version of the change | `transactions` v2.0.0 in a new schema; v1 deprecated | User, 2026-11-01, chose "New major, v2 (Recommended)" | y |
| `valid_from` of the original names | 2026-01-01 | The sample has no menu history; any date before the first sale (2026-09-01) works | n |
| `valid_to` | Exclusive; NULL while the name is in use | The usual half-open range; NULL needs no sentinel date | n |
| Classification | `product_names` all `public` (the menu is); `transactions_v2.product_id` `internal`, like v1's other sale columns | Follows the classification of the table each column sits in | n |
| The unknown cookie | 12 sales named `Seoul Sesame`, spread over the day's sales; 15 of 3,000 quarantined (0.5%) stays under the 5% threshold, so the run publishes | A threshold failure is already the quarantine demo's subject | n |
| v1's version on deprecation | Stays `1.0.0` | `products` v1 kept `1.0.0` when it was deprecated; status is not a breaking change | n |

**Open questions:** none - all resolved or logged above.

## Differences from the source

None - the product matches the source

## Sources

- AD-016 in `.specs/STATE.md` - binding - the decision: Catalog's lookup as an open host service,
  Ordering's v2 resolving once, the rejected alternatives
- The conversation of 2026-11-01 ("Are we really interoperable?", "i don't want to build a shared
  kernel", the four answers above) - binding - scope and the four product decisions
