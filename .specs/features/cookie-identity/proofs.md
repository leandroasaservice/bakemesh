# cookie-identity proofs

**HEAD**: 3c6f7ff
**Tree**: clean
**Shell**: /bin/sh
**Result**: 64 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run mesh / test_products.py::test_product_names_holds_the_six_menu_names_and_pecan_pies_retired_on_2026_09_15 ` | pass |
| C1 | `run mesh / test_products_sample.py::test_the_recipe_book_lists_seven_cookie_names_with_pecan_pies_retired_on_2` | pass |
| C2 | `run mesh / test_products.py::test_the_v2_contract_is_2_1_0_and_declares_product_names_as_door_1 PASSED` | pass |
| C3 | `run mesh / test_products.py::test_v2_products_holds_the_six_cookies_priced_in_integer_cents PASSED` | pass |
| C3 | `run mesh / test_products.py::test_recipe_lines_match_the_recipe_book PASSED` | pass |
| C3 | `run mesh / test_products.py::test_v1_objects_otherwise_equal_v2s PASSED` | pass |
| C3 | `run mesh / test_products.py::test_the_run_published_the_three_v2_ports_with_nothing_quarantined PASSED` | pass |
| C4 | `run mesh / test_products_isolated.py::test_a_name_listed_twice_fails_the_run_naming_it_and_keeps_product_names` | pass |
| C5 | `run mesh / test_products_isolated.py::test_a_malformed_product_id_is_quarantined_and_trips_the_zero_threshold ` | pass |
| C6 | `uv run python -m meshkit.versioning --ref 84b53e6` | pass |
| C7 | `run mesh / test_transactions_v2.py::test_v2_publishes_2997_sales_each_with_a_product_id_and_quarantines_the_pl` | pass |
| C7 | `run mesh / test_transactions_v2.py::test_the_run_log_counts_v2_3000_in_2997_published_and_3_quarantined PASSED` | pass |
| C8 | `run mesh / test_transactions_sample.py::test_ck_005_is_rung_up_as_pecan_pies_before_2026_09_15_and_pearly_pies` | pass |
| C8 | `run mesh / test_transactions_sample.py::test_the_sales_equal_the_seeded_output_before_the_rename_but_for_the_n` | pass |
| C8 | `run mesh / test_transactions_sample.py::test_products_are_the_seven_till_names_and_each_is_sold PASSED` | pass |
| C9 | `run mesh / test_transactions_v2.py::test_each_v2_product_id_is_the_product_names_id_of_the_sale_name PASSED` | pass |
| C10 | `run mesh / test_transactions_v2.py::test_v2_keeps_the_till_name_pecan_pies_for_ck_005_sales_before_2026_09_15 ` | pass |
| C11 | `run mesh / test_transactions_v2.py::test_v2_columns_are_v1_plus_product_id_and_shared_values_equal_v1 PASSED` | pass |
| C12 | `run mesh / test_transactions_isolated.py::test_an_unknown_name_is_quarantined_in_v2_on_product_id_and_publishe` | pass |
| C13 | `run mesh / test_transactions.py::test_2997_of_the_3000_transactions_are_published_without_the_planted_three PA` | pass |
| C13 | `run mesh / test_transactions.py::test_v1_publishes_the_till_name_pecan_pies_for_ck_005_sales_before_2026_09_15` | pass |
| C13 | `run mesh / test_transactions.py::test_the_run_log_counts_2997_published_and_3_quarantined PASSED` | pass |
| C14 | `run mesh / test_transactions.py::test_v1_is_deprecated_at_1_0_0_and_names_v2_as_its_successor PASSED` | pass |
| C15 | `run mesh / test_transactions_isolated.py::test_a_missing_product_names_table_fails_the_run_before_any_transfor` | pass |
| C16 | `run mesh / test_transactions_v2.py::test_the_v2_contract_is_door_2_with_one_input_product_names PASSED` | pass |
| C17 | `run mesh / test_mesh.py::test_the_four_readers_of_sales_bind_transactions_v2_and_no_contract_binds_v1 PASSED` | pass |
| C18 | `run mesh / test_mesh.py::test_no_transform_joins_sales_to_the_menu_on_product_name PASSED` | pass |
| C19 | `run mesh / test_product_affinity.py::test_the_run_prints_no_deprecation_warning_for_ordering_transactions PASS` | pass |
| C19 | `run mesh / test_next_cookie.py::test_the_run_prints_no_deprecation_warning_for_ordering_transactions PASSED` | pass |
| C19 | `run mesh / test_campaign_audience.py::test_the_run_prints_no_deprecation_warning_and_succeeds PASSED` | pass |
| C19 | `run mesh / test_supply_risk.py::test_run_publishes_both_tables_without_warnings PASSED` | pass |
| C20 | `run mesh / test_product_affinity.py::test_shared_customers_and_confidence_equal_the_values_recomputed_from_pub` | pass |
| C20 | `run mesh / test_next_cookie.py::test_suggestion_and_score_are_the_best_confidence_candidate_with_ties_to_the_l` | pass |
| C20 | `run mesh / test_campaign_audience.py::test_home_franchise_is_the_one_with_most_of_the_customers_transactions_t` | pass |
| C20 | `run mesh / test_franchise_campaign_summary.py::test_audience_sizes_add_up_to_the_audience_rows_and_match_each_` | pass |
| C20 | `run mesh / test_supply_risk.py::test_product_risk_matches_recomputation PASSED` | pass |
| C21 | `run mesh / test_supply_risk.py::test_sales_reconcile_with_the_published_ledger PASSED` | pass |
| C21 | `run mesh / test_supply_risk.py::test_ck_005_sales_count_both_its_till_names PASSED` | pass |
| C21 | `run mesh / test_product_affinity.py::test_ck_005_buyers_are_the_customers_of_either_till_name PASSED` | pass |
| C22 | `run mesh / test_supply_risk_isolated.py::test_edge_cases_are_published_as_specified PASSED` | pass |
| C23 | `run mesh / test_transactions_sample.py::test_unknown_cookie_names_12_sales_seoul_sesame_and_changes_nothing_el` | pass |
| C24 | `run demos / test_demos.py::test_unknown_cookie_quarantines_the_unlisted_name_in_v2_keeps_it_in_v1_and_restores` | pass |
| C25 | `run demos / test_demos.py::test_every_demo_has_a_task_and_the_demos_task_runs_them_in_order PASSED` | pass |
| C25 | `run demos / test_demos.py::test_supplier_rename_fails_the_acl_before_the_transform_and_restores_the_mesh PASSE` | pass |
| C25 | `run demos / test_demos.py::test_upstream_break_fails_the_consumer_then_the_versioning_check_and_restores_the_c` | pass |
| C25 | `run demos / test_demos.py::test_contract_v2_allows_the_major_bump_and_warns_only_the_consumer_still_on_v1 PASS` | pass |
| C25 | `run demos / test_demos.py::test_quarantine_labels_each_baseline_rule_then_the_breaker_blocks_the_publish PASSE` | pass |
| C25 | `run demos / test_demos.py::test_duplicate_key_blocks_the_publish_naming_the_key_and_the_value PASSED` | pass |
| C26 | `run demos / test_demos.py::test_unknown_cookie_fails_naming_the_counts_when_nothing_is_quarantined_and_still_r` | pass |
| C27 | `run mesh / test_mesh_examples.py::test_build_on_the_mesh_prints_the_counts_and_writes_19_edges PASSED` | pass |
| C27 | `grep -qF "discovery: 12 contracts, 16 ports, 98 columns, 19 lineage edges -> discovery/" meshportal/README.md` | pass |
| C28 | `run mesh / test_portal_page.py::test_the_graph_data_has_a_bubble_per_domain_a_node_per_version_and_an_edge_per` | pass |
| C28 | `run mesh / test_portal_graph.py::test_depth_is_the_longest_path_from_a_node_that_reads_nothing PASSED` | pass |
| C28 | `run mesh / test_portal_graph.py::test_row_places_on_the_mesh_put_procurement_beside_recommendations_in_row_3 P` | pass |
| C28 | `run mesh / test_portal_graph.py::test_row_places_close_up_the_rows_the_procurement_filter_empties PASSED` | pass |
| C28 | `run mesh / test_portal_graph.py::test_settled_bubbles_do_not_overlap_and_dots_keep_70_to_150_from_their_domain` | pass |
| C33 | `run mesh / test_portal_graph.py::test_a_domain_of_4_or_5_dots_still_keeps_them_70_to_150_apart PASSED` | pass |
| C34 | `run mesh / test_transactions_isolated.py::test_unknown_names_over_v2s_threshold_fail_the_run_and_keep_both_ver` | pass |
| C29 | `grep -E '^\/ Interoperable and composable' docs/architecture.md / grep -F product_names / grep -qF transaction` | pass |
| C30 | `for f in recommendations/product_affinity/README.md recommendations/next_cookie/README.md marketing/campaign_a` | pass |
| C31 | `grep -qx '## unknown-cookie' docs/demos.md && grep -qF 'task demo:unknown-cookie' docs/demos.md && grep -qF 29` | pass |
| C32 | `awk '/^### AD-016/{f=1;next} /^### /^## /{f=0} f' .specs/STATE.md / grep -F '**Status**' / grep -qF active && ` | pass |
| Build | `uv sync --all-packages --locked` | pass |
| Build | `task lint` | pass |

## Output

`Run mesh` - exit 0

```
task: [sample] uv run python ordering/customers/generate_sample.py
task: [sample] uv run python ordering/transactions/generate_sample.py
task: [run] uv run python catalog/ingredients/run.py
task: [run] uv run python catalog/products/run.py
task: [run] uv run python ordering/franchises/run.py
task: [run] uv run python ordering/customers/run.py
task: [run] uv run python ordering/transactions/run.py
task: [run] uv run python recommendations/product_affinity/run.py
meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
task: [run] uv run python recommendations/next_cookie/run.py
meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
task: [run] uv run python marketing/campaign_audience/run.py
task: [run] uv run python marketing/franchise_campaign_summary/run.py
task: [run] uv run python procurement/supply_risk/run.py
task: [discover] uv run python -m meshportal build
```

`Run demos` - exit 0

```
task: [sample] uv run python ordering/customers/generate_sample.py
task: [sample] uv run python ordering/transactions/generate_sample.py
task: [run] uv run python catalog/ingredients/run.py
task: [run] uv run python catalog/products/run.py
task: [run] uv run python ordering/franchises/run.py
task: [run] uv run python ordering/customers/run.py
task: [run] uv run python ordering/transactions/run.py
task: [run] uv run python recommendations/product_affinity/run.py
meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
task: [run] uv run python recommendations/next_cookie/run.py
meshkit: warning: catalog.products v1.0.0 is deprecated; superseded by catalog/products/contracts/products.v2.odcs.yaml
task: [run] uv run python marketing/campaign_audience/run.py
task: [run] uv run python marketing/franchise_campaign_summary/run.py
task: [run] uv run python procurement/supply_risk/run.py
task: [discover] uv run python -m meshportal build
```

`uv run python -m meshkit.versioning --ref 84b53e6` - exit 0

```
(no output)
```

`grep -qF "discovery: 12 contracts, 16 ports, 98 columns, 19 lineage edges -> discovery/" meshportal/README.md` - exit 0

```
(no output)
```

`grep -E '^\/ Interoperable and composable' docs/architecture.md / grep -F product_names / grep -qF transaction` - exit 0

```
(no output)
```

`for f in recommendations/product_affinity/README.md recommendations/next_cookie/README.md marketing/campaign_a` - exit 0

```
(no output)
```

`grep -qx '## unknown-cookie' docs/demos.md && grep -qF 'task demo:unknown-cookie' docs/demos.md && grep -qF 29` - exit 0

```
(no output)
```

`awk '/^### AD-016/{f=1;next} /^### /^## /{f=0} f' .specs/STATE.md / grep -F '**Status**' / grep -qF active && ` - exit 0

```
(no output)
```
