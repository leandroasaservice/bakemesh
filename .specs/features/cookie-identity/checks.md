# Cookie identity checks

Build: `uv sync --all-packages --locked`; `task lint`
Run mesh: `task up && uv run pytest catalog/tests ordering/tests recommendations/tests marketing/tests procurement/tests tests meshportal/tests -v`
Run demos: `task up && uv run pytest demos/tests -v`
Plan: `.specs/features/cookie-identity/plan.md`

34 checks in 5 slices · 4 one-way doors · 0 open, of which 0 block

Both runs build the mesh first, as `task test` does: the domain, mesh and portal tests read the shared
warehouse. Failure cases the sample data never produces (a name listed twice, a malformed id, an unknown
name, a missing upstream table) run on a mini-mesh in `tmp_path`, as `procurement/tests/test_supply_risk_isolated.py`
does: `catalog/tests/test_products_isolated.py` and `ordering/tests/test_transactions_isolated.py` (new).

Tests whose expected values are computed from the published sales join sales to the menu the way the claim
says: on `product_id` from `transactions` v2. Where a test of an earlier feature pins a value this change moves
(the `task discover` counts, the portal's graph, the till's cookie names, v1's `status`, the consumers'
declared inputs, `task demos`), the test changes in the commit that moves the value, and its claim is now
the check named here: C1, C8, C14, C17, C26, C27, C28.

## Checks

### S1 - Catalog publishes which names mean which cookie

**C1** - After `task up`, `products_v2.product_names` holds exactly 7 rows: (`Golden Gate Ginger`, `ck-001`, 2026-01-01, NULL), (`Outback Oatmeal`, `ck-002`, 2026-01-01, NULL), (`Austin Almond Biscotti`, `ck-003`, 2026-01-01, NULL), (`Tokyo Tidbits`, `ck-004`, 2026-01-01, NULL), (`Pecan Pies`, `ck-005`, 2026-01-01, 2026-09-15), (`Pearly Pies`, `ck-005`, 2026-09-15, NULL), (`Orchard Oasis`, `ck-006`, 2026-01-01, NULL); the recipe book's `cookie_names` holds the same 7 rows (AC 1)
Proof: run mesh | test_products.py::test_product_names_holds_the_six_menu_names_and_pecan_pies_retired_on_2026_09_15 PASSED
Proof: run mesh | test_products_sample.py::test_the_recipe_book_lists_seven_cookie_names_with_pecan_pies_retired_on_2026_09_15 PASSED

**C2** - The `catalog.products` v2 contract has `version: 2.1.0` and a third object `product_names` (`physicalName: product_names`) whose properties are exactly `product_name` (string, `primaryKey`, `required`, `unique`, `public`), `product_id` (string, `required`, pattern `^ck-[0-9]{3}$`, `public`), `valid_from` (date, `required`, `public`), `valid_to` (date, not required, `public`), each with a description (AC 2, door 1)
Proof: run mesh | test_products.py::test_the_v2_contract_is_2_1_0_and_declares_product_names_as_door_1 PASSED

**C3** - After `task up`, `products_v2.products` holds the six cookies priced in cents, `products_v2.recipe_lines` matches the recipe book, v1 equals v2 but for the price, and the one run publishes all three v2 ports and both v1 ports with nothing quarantined (AC 3)
Proof: run mesh | test_products.py::test_v2_products_holds_the_six_cookies_priced_in_integer_cents PASSED
Proof: run mesh | test_products.py::test_recipe_lines_match_the_recipe_book PASSED
Proof: run mesh | test_products.py::test_v1_objects_otherwise_equal_v2s PASSED
Proof: run mesh | test_products.py::test_the_run_published_the_three_v2_ports_with_nothing_quarantined PASSED

**C4** - On a mini-mesh whose `recipe_book.cookie_names` lists `Pecan Pies` twice (for `ck-005` and `ck-002`), the `catalog/products` run exits 1 with a message naming `product_name` and `Pecan Pies`, and `products_v2.product_names` keeps the rows of the run before (AC 4)
Proof: run mesh | test_products_isolated.py::test_a_name_listed_twice_fails_the_run_naming_it_and_keeps_product_names PASSED

**C5** - On a mini-mesh whose `recipe_book.cookie_names` has a row (`Pie`, `ck-5`), that row is in the quarantine of `products_v2.product_names` on the `product_id` pattern rule and absent from the published table; with `quarantine_threshold_pct: 0` the run exits 1 and `products_v2.product_names` keeps the rows of the run before; a row with `ck-005` is published (AC 5)
Proof: run mesh | test_products_isolated.py::test_a_malformed_product_id_is_quarantined_and_trips_the_zero_threshold PASSED

**C6** - `meshkit.versioning` against the commit before this feature (`84b53e6`) reports no breaking change for any contract, `products.v2` 2.0.0 -> 2.1.0 included, and exits 0 (AC 6)
Proof: `uv run python -m meshkit.versioning --ref 84b53e6`

### S2 - Ordering resolves each sale once

**C7** - After `task up`, `transactions_v2.transactions` holds 2,997 rows, every `product_id` matches `^ck-[0-9]{3}$`, ids 100, 1500 and 2900 are absent and in the latest run's quarantine on the quantity minimum, and `ops.runs` holds (`ordering.transactions`, `2.0.0`, 3000, 2997, 3) for that run (AC 7)
Proof: run mesh | test_transactions_v2.py::test_v2_publishes_2997_sales_each_with_a_product_id_and_quarantines_the_planted_three PASSED
Proof: run mesh | test_transactions_v2.py::test_the_run_log_counts_v2_3000_in_2997_published_and_3_quarantined PASSED

**C8** - The till generator names `ck-005` `Pecan Pies` for a sale before 2026-09-15 00:00 and `Pearly Pies` from then on (2026-09-14 23:59:59 -> `Pecan Pies`; 2026-09-15 00:00:00 -> `Pearly Pies`); on a fresh root its 3,000 sales hold both names, the other five cookies' names unchanged, and with `Pecan Pies` read as `Pearly Pies` the SHA-256 of the rows ordered by `transaction_id`, each written as its Python `repr` and joined by newlines, is `e52a9862fe4d97188f10b60d4fce6c26b351d00785ce99f9751ae521206f7519`, the digest of the generator's output at `84b53e6` (AC 8)
Proof: run mesh | test_transactions_sample.py::test_ck_005_is_rung_up_as_pecan_pies_before_2026_09_15_and_pearly_pies_from_then PASSED
Proof: run mesh | test_transactions_sample.py::test_the_sales_equal_the_seeded_output_before_the_rename_but_for_the_name PASSED
Proof: run mesh | test_transactions_sample.py::test_products_are_the_seven_till_names_and_each_is_sold PASSED

**C9** - After `task up`, every v2 row's `product_id` equals the `products_v2.product_names` id of its `product_name` (recomputed in Python over all 2,997 rows): `Pecan Pies` -> `ck-005`, `Pearly Pies` -> `ck-005`, `Tokyo Tidbits` -> `ck-004`, and both `Pecan Pies` and `Pearly Pies` occur (AC 9)
Proof: run mesh | test_transactions_v2.py::test_each_v2_product_id_is_the_product_names_id_of_the_sale_name PASSED

**C10** - After `task up`, every v2 sale of `ck-005` before 2026-09-15 publishes `product_name` `Pecan Pies`, and every one from then `Pearly Pies` (AC 10)
Proof: run mesh | test_transactions_v2.py::test_v2_keeps_the_till_name_pecan_pies_for_ck_005_sales_before_2026_09_15 PASSED

**C11** - After `task up`, the columns of `transactions_v2.transactions` are, in order, v1's ten followed by `product_id` after `product_name`, and for each of the 2,997 sales the ten shared values equal its v1 row (AC 11)
Proof: run mesh | test_transactions_v2.py::test_v2_columns_are_v1_plus_product_id_and_shared_values_equal_v1 PASSED

**C12** - On a mini-mesh whose till sells `Seoul Sesame` (not in `product_names`) and `Pecan Pies`, the run publishes; v2 quarantines the `Seoul Sesame` sale on the `product_id` not-null rule and publishes the `Pecan Pies` sale as `ck-005`; v1 publishes both (AC 12)
Proof: run mesh | test_transactions_isolated.py::test_an_unknown_name_is_quarantined_in_v2_on_product_id_and_published_in_v1 PASSED

**C13** - After `task up`, `transactions.transactions` (v1) publishes the 2,997 sales without ids 100, 1500, 2900, each ck-005 sale before 2026-09-15 named `Pecan Pies`, and `ops.runs` holds (`ordering.transactions`, `1.0.0`, 3000, 2997, 3) (AC 13)
Proof: run mesh | test_transactions.py::test_2997_of_the_3000_transactions_are_published_without_the_planted_three PASSED
Proof: run mesh | test_transactions.py::test_v1_publishes_the_till_name_pecan_pies_for_ck_005_sales_before_2026_09_15 PASSED
Proof: run mesh | test_transactions.py::test_the_run_log_counts_2997_published_and_3_quarantined PASSED

**C14** - The `ordering.transactions` v1 contract has `status: deprecated`, `version: 1.0.0` and `superseded_by` naming the v2 contract file (AC 14, door 3)
Proof: run mesh | test_transactions.py::test_v1_is_deprecated_at_1_0_0_and_names_v2_as_its_successor PASSED

**C15** - On a mini-mesh with no `products_v2.product_names` table, the `ordering/transactions` run exits 1 naming `product_names`, before any transform, and neither `transactions.transactions` nor `transactions_v2.transactions` changes (AC 15, door 4)
Proof: run mesh | test_transactions_isolated.py::test_a_missing_product_names_table_fails_the_run_before_any_transform_and_publishes_neither PASSED

**C16** - The `ordering.transactions` v2 contract has `version: 2.0.0`, `status: active`, server schema `transactions_v2`, object `transactions`, v1's ten properties unchanged plus `product_id` (string, `required`, pattern `^ck-[0-9]{3}$`, `internal`) right after `product_name`, `quarantine_threshold_pct: 5`, v1's `quality` check, and one input `product_names` bound to the `catalog.products` v2 contract, object `product_names` (door 2, door 4)
Proof: run mesh | test_transactions_v2.py::test_the_v2_contract_is_door_2_with_one_input_product_names PASSED

### S3 - Consumers join sales to the menu on the key

**C17** - The contracts of `product_affinity`, `next_cookie`, `campaign_audience` and `supply_risk` each declare their `transactions` input as `ordering/transactions/contracts/transactions.v2.odcs.yaml`, and no contract under the mesh names `transactions.v1.odcs.yaml` in `inputs` (AC 16)
Proof: run mesh | test_mesh.py::test_the_four_readers_of_sales_bind_transactions_v2_and_no_contract_binds_v1 PASSED

**C18** - No `.sql` transform in the mesh compares a `product_name` with a `product_name` (`<alias>.product_name = <alias>.product_name`), and the transforms of `product_affinity`, `next_cookie` and `supply_risk`'s `product_risk` each join `transactions` to `products` on `product_id` (AC 17)
Proof: run mesh | test_mesh.py::test_no_transform_joins_sales_to_the_menu_on_product_name PASSED

**C19** - Running `product_affinity`, `next_cookie`, `campaign_audience` and `supply_risk` on the built mesh prints no warning naming `ordering.transactions` (AC 18)
Proof: run mesh | test_product_affinity.py::test_the_run_prints_no_deprecation_warning_for_ordering_transactions PASSED
Proof: run mesh | test_next_cookie.py::test_the_run_prints_no_deprecation_warning_for_ordering_transactions PASSED
Proof: run mesh | test_campaign_audience.py::test_the_run_prints_no_deprecation_warning_and_succeeds PASSED
Proof: run mesh | test_supply_risk.py::test_run_publishes_both_tables_without_warnings PASSED

**C20** - After `task up`, the five downstream products publish what their tests recompute in Python from the published upstreams, with sales matched to cookies on `product_id`: `product_affinity` pairs and confidences, `next_cookie` suggestions, the campaign audience and its summary, `supply_risk` risk and exposure (AC 19)
Proof: run mesh | test_product_affinity.py::test_shared_customers_and_confidence_equal_the_values_recomputed_from_published_transactions_and_products PASSED
Proof: run mesh | test_next_cookie.py::test_suggestion_and_score_are_the_best_confidence_candidate_with_ties_to_the_lowest_id PASSED
Proof: run mesh | test_campaign_audience.py::test_home_franchise_is_the_one_with_most_of_the_customers_transactions_ties_to_the_lowest_id PASSED
Proof: run mesh | test_franchise_campaign_summary.py::test_audience_sizes_add_up_to_the_audience_rows_and_match_each_franchise PASSED
Proof: run mesh | test_supply_risk.py::test_product_risk_matches_recomputation PASSED

**C21** - After `task up`, the downstream results equal the ones a mesh with no rename would give: `supply_risk` counts all 2,997 published sales, its `sales_count` for `ck-005` equals the number of v2 sales of `ck-005` (`Pecan Pies` and `Pearly Pies` together, more than either alone), and `product_affinity`'s distinct buyers of `ck-005` equal the distinct customers of either name (AC 19, AC 20)
Proof: run mesh | test_supply_risk.py::test_sales_reconcile_with_the_published_ledger PASSED
Proof: run mesh | test_supply_risk.py::test_ck_005_sales_count_both_its_till_names PASSED
Proof: run mesh | test_product_affinity.py::test_ck_005_buyers_are_the_customers_of_either_till_name PASSED

**C22** - On the `supply_risk` mini-mesh, a sale of `ck-001` published under an old name counts for `ck-001` (sales, units, revenue), the sale the mini-mesh used to plant as `Ghost Cookie` no longer exists because v2 never publishes an unknown name, a sale of `ck-099`, an id Catalog could list in `product_names` but not on the menu, is ignored, and the rest of the expected tables are unchanged (AC 20)
Proof: run mesh | test_supply_risk_isolated.py::test_edge_cases_are_published_as_specified PASSED

### S4 - The unknown-cookie demo

**C23** - `generate_sample.py --scenario unknown-cookie` on a fresh root writes 3,000 sales of which exactly 12 are named `Seoul Sesame`, and with those 12 names put back every row equals the default scenario's (AC 21)
Proof: run mesh | test_transactions_sample.py::test_unknown_cookie_names_12_sales_seoul_sesame_and_changes_nothing_else PASSED

**C24** - `task demo:unknown-cookie` exits 0 and prints that v2 published 2985 and quarantined 15 (12 on `product_id`), that v1 published 2997, and that it rebuilt the mesh; afterwards v2 holds 2,997 rows again (AC 22)
Proof: run demos | test_demos.py::test_unknown_cookie_quarantines_the_unlisted_name_in_v2_keeps_it_in_v1_and_restores_the_mesh PASSED

**C25** - `task demos` runs six demos in order, `unknown-cookie` last, each with its own task; the five earlier demos still pass on the changed mesh (AC 23)
Proof: run demos | test_demos.py::test_every_demo_has_a_task_and_the_demos_task_runs_them_in_order PASSED
Proof: run demos | test_demos.py::test_supplier_rename_fails_the_acl_before_the_transform_and_restores_the_mesh PASSED
Proof: run demos | test_demos.py::test_upstream_break_fails_the_consumer_then_the_versioning_check_and_restores_the_contract PASSED
Proof: run demos | test_demos.py::test_contract_v2_allows_the_major_bump_and_warns_only_the_consumer_still_on_v1 PASSED
Proof: run demos | test_demos.py::test_quarantine_labels_each_baseline_rule_then_the_breaker_blocks_the_publish PASSED
Proof: run demos | test_demos.py::test_duplicate_key_blocks_the_publish_naming_the_key_and_the_value PASSED

**C26** - When the unknown-cookie run quarantines no `product_id` row, the demo exits 1 with `expected 12 sales quarantined on product_id, got 0` and still rebuilds the mesh (AC 24)
Proof: run demos | test_demos.py::test_unknown_cookie_fails_naming_the_counts_when_nothing_is_quarantined_and_still_rebuilds PASSED

### S5 - The docs say what the mesh now does

**C27** - `meshportal build` on the built mesh prints `discovery: 12 contracts, 16 ports, 98 columns, 19 lineage edges -> discovery/` and the index holds 19 lineage rows; the meshportal README shows the same line (AC 25)
Proof: run mesh | test_mesh_examples.py::test_build_on_the_mesh_prints_the_counts_and_writes_19_edges PASSED
Proof: `grep -qF "discovery: 12 contracts, 16 ports, 98 columns, 19 lineage edges -> discovery/" meshportal/README.md`

**C28** - On the built mesh the portal's graph holds 5 bubbles, 12 product nodes, 1 external-feed node and 19 edges; depths are `catalog.products v1.0.0` 0, `ordering.transactions v2.0.0` 3, `recommendations.product_affinity` 4, `procurement.supply_risk` 4, `marketing.franchise_campaign_summary` 7; with an empty search the rows are 1 `catalog.supplier-feed` then `ordering`, 2 `catalog`, 3 `procurement` then `recommendations`, 4 `marketing`; with Domain `procurement`, rows `catalog`, `ordering`, `procurement`; the PII sets hold `ordering.transactions@2.0.0` too; every other meshportal test over the real mesh passes, each value the new contract version, port and edge move re-derived by hand from the graph rules of lineage-graph and discoverability, never copied from a run (AC 25, plan Changes underneath: readers; amended mid-build, see Handoff)
Proof: run mesh | test_portal_page.py::test_the_graph_data_has_a_bubble_per_domain_a_node_per_version_and_an_edge_per_lineage_edge PASSED
Proof: run mesh | test_portal_graph.py::test_depth_is_the_longest_path_from_a_node_that_reads_nothing PASSED
Proof: run mesh | test_portal_graph.py::test_row_places_on_the_mesh_put_procurement_beside_recommendations_in_row_3 PASSED
Proof: run mesh | test_portal_graph.py::test_row_places_close_up_the_rows_the_procurement_filter_empties PASSED
Proof: run mesh | test_portal_graph.py::test_settled_bubbles_do_not_overlap_and_dots_keep_70_to_150_from_their_domain PASSED

**C33** - On the real mesh's graph data grown by a 5th `ordering` dot with no edge and a 3rd and 4th `recommendations` dot read from `transactions` v2, the settled layout keeps every dot of those two domains at least 70 and at most 150 units from the nearest other dot of its domain: inside a domain, two dots closer than 75 push apart, uncooled (appended mid-build: four dots cannot all rest 100 apart, see Handoff)
Proof: run mesh | test_portal_graph.py::test_a_domain_of_4_or_5_dots_still_keeps_them_70_to_150_apart PASSED

**C34** - On the `ordering/transactions` mini-mesh, when 3 of 21 sales carry a name Catalog has not listed (14%, over v2's 5%), the run exits 1 naming `quarantine threshold` and `3 of 21`, `ops.runs` records both `1.0.0` and `2.0.0` as `failed`, and neither published table changes: v1 is held back with v2, as meshkit publishes a product's contracts together; both contracts' `limitations` and the README say so (AC 12, appended from the Verifier's finding 1)
Proof: run mesh | test_transactions_isolated.py::test_unknown_names_over_v2s_threshold_fail_the_run_and_keep_both_versions PASSED

**C29** - `docs/architecture.md` names `product_names` and `transactions.v2` in its Interoperable and composable row, says `ten products`, `twelve output contracts` and `thirteen contract files`, and its lineage diagram draws four `transactions.v2` edges, no `transactions.v1` edge and a `product_names` edge into transactions (AC 26)
Proof: `grep -E '^\| Interoperable and composable' docs/architecture.md | grep -F product_names | grep -qF transactions.v2 && grep -qF 'ten products' docs/architecture.md && test "$(grep -cF -- '-- transactions.v2 -->' docs/architecture.md)" -eq 4 && grep -qF 'twelve output contracts' docs/architecture.md && grep -qF 'thirteen contract files' docs/architecture.md && ! grep -qF -- '-- transactions.v1 -->' docs/architecture.md && grep -qF -- '-- product_names -->' docs/architecture.md`

**C30** - The READMEs of the four readers of sales and of the recommendations, marketing, procurement and ordering domains name `transactions.v2` and draw or list no `transactions.v1` input; `ordering/transactions/README.md` names `transactions.v2.odcs.yaml`, `deprecated` and `product_names`; `catalog/products/README.md` names `product_names` and `2.1.0` (AC 27)
Proof: `for f in recommendations/product_affinity/README.md recommendations/next_cookie/README.md marketing/campaign_audience/README.md procurement/supply_risk/README.md recommendations/README.md marketing/README.md procurement/README.md ordering/README.md; do grep -qF transactions.v2 "$f" && ! grep -qF -- '-- transactions.v1 -->' "$f" && ! grep -qF 'contracts/transactions.v1.odcs.yaml)' "$f" || { echo "$f"; exit 1; }; done && grep -qF transactions.v2.odcs.yaml ordering/transactions/README.md && grep -qF deprecated ordering/transactions/README.md && grep -qF product_names ordering/transactions/README.md && grep -qF product_names catalog/products/README.md && grep -qF 2.1.0 catalog/products/README.md`

**C31** - `docs/demos.md` has a `## unknown-cookie` section naming `task demo:unknown-cookie` and `2985`, and `docs/governance.md` says `All twelve output contracts declare a frequency` (AC 28)
Proof: `grep -qx '## unknown-cookie' docs/demos.md && grep -qF 'task demo:unknown-cookie' docs/demos.md && grep -qF 2985 docs/demos.md && grep -qF 'All twelve output contracts declare a frequency' docs/governance.md`

**C32** - AD-016 in `.specs/STATE.md` has `**Status**: active` and says the lookup matches by name only (AC 29)
Proof: `awk '/^### AD-016/{f=1;next} /^### |^## /{f=0} f' .specs/STATE.md | grep -F '**Status**' | grep -qF active && awk '/^### AD-016/{f=1;next} /^### |^## /{f=0} f' .specs/STATE.md | grep -qF 'by name only'`

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| Landing doors (4) | 1 `product_names` C2 · 2 `transactions` v2 C16 · 3 v1 deprecated C14 · 4 cross-domain input C15, C16 | - |
| `product_names` rows, AC 1 (7) | C1, table-driven over all 7 | - |
| `product_names` properties, door 1 (4) | `product_name` C2 · `product_id` C2 · `valid_from` C2 · `valid_to` C2 | - |
| name -> id examples, AC 9 (3) | `Pecan Pies` C9 · `Pearly Pies` C9 · `Tokyo Tidbits` C9; all 2,997 rows C9 | - |
| rename boundary, AC 8 (2) | 2026-09-14 23:59:59 C8 · 2026-09-15 00:00:00 C8 | - |
| unknown name, AC 12 (3) | `Seoul Sesame` under the threshold C12, C24 · over it C34 · `Pecan Pies` C12 | - |
| `catalog/products` failures (2) | duplicate name C4 · malformed id C5 | - |
| readers of sales (4) | `product_affinity` C17 C19 C20 C21 · `next_cookie` C17 C19 C20 · `campaign_audience` C17 C19 C20 · `supply_risk` C17 C19 C20 C21 C22 | - |
| transforms that matched names (3) | `product_affinity.sql` C18 · `next_cookie.sql` C18 · `product_risk.sql` C18 | - |
| downstream products, AC 19 (5) | `product_affinity` C20 · `next_cookie` C20 · `campaign_audience` C20 · `franchise_campaign_summary` C20 · `supply_risk` C20 C21 | - |
| `ops.runs` rows of one transactions run (2) | `1.0.0` C13 · `2.0.0` C7 | - |
| readers in Changes underneath (5) | the four consumers C17-C22 · meshportal index and graph C27 C28 C33 · quarantine demo C25 · duplicate-key demo C25 · docs C29-C31 | - |
| demos (6) | supplier-rename C25 · quarantine C25 · duplicate-key C25 · upstream-break C25 · contract-v2 C25 · unknown-cookie C24 C26 | - |
| docs, AC 25-28 (14) | `architecture.md` C29 · `product_affinity` README C30 · `next_cookie` README C30 · `campaign_audience` README C30 · `supply_risk` README C30 · recommendations README C30 · marketing README C30 · procurement README C30 · ordering README C30 · `ordering/transactions` README C30 · `catalog/products` README C30 · `demos.md` C31 · `governance.md` C31 · meshportal README C27 | - |

## Swept

- validation: C5 (id pattern), C4 (one name, one cookie), C16 (`product_id` required)
- failure modes: C4, C5, C15 (the run fails and the published tables keep their rows: the atomic publish, MK-14)
- idempotency: existing - every product run replaces its tables whole; `test_a_rerun_over_an_existing_till_yields_identical_rows` and `test_a_rerun_over_an_existing_recipe_book_yields_identical_rows` cover the generators
- authorization: existing - `product_names` is `public`, so MK-24 masks nothing; C16 keeps `card_last4` `restricted` with v1's tags, and MK-28 still holds for consumers (`test_campaign_audience.py` contract test)
- concurrency: n/a - products run one after another from `task run`; no change to that order (`test_taskfile_lists_the_products_in_bh15_order_then_discover`)
- data lifecycle: C13 (v1 keeps the till's name), C10 (v2 keeps it too); full refresh, nothing to migrate
- dependency failure: C15 (Catalog's port missing)
- state transitions: C14 (v1 `active` -> `deprecated`), C19 (no reader left on the deprecated major)
- observability: C7, C13 (`ops.runs` per version), C12 (the quarantine names the rule), C24

## Handoff

- **Settled mid-build:** 2026-11-01, C28 was wrong (49 meshportal tests pin real-mesh values the new node, port and edge move). User chose "Re-pin them, derived (Recommended)": each moved value re-derived by hand from the graph rules, never copied from a run; a value that cannot be derived is a stop-and-ask. 2026-11-01, the settled layout broke lineage-graph AC 30 (ordering.customers 63 units from its nearest dot, floor 70: ordering's fourth dot, transactions v1, has no edges). User chose "Retune the forces (Recommended)": change graph.js's force constants until every layout test holds on the new mesh, or come back. Tuning held at one knife-edge point only (4 dots cannot all rest 100 apart); user chose "Add a spacing force (Recommended)": inside a domain, two dots closer than 75 units push apart hard; C33 appended for it
- **Dispatched:** Verifier at `3bf2806` (no screens sub-agent: no criterion cites a capture) - returned: FAIL, 4 findings, all closed by `7f524b6`; `check_proofs.py` 64 pass, 0 fail at `dde944e`; `validate_verification.py` exits 0
- **Boundary:** C1-C33 closed at `3bf2806`; `check_proofs.py` 63 pass, 0 fail
- **Abandoned:** retuning only the force constants (rest 105, cohesion 0.6 passed every test, but 103, 107, 0.55 and 0.65 each failed one); replaced by the spacing force (C33)
