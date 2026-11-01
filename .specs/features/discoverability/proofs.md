# discoverability proofs

**HEAD**: c2a16c0
**Tree**: clean
**Shell**: /bin/sh
**Result**: 141 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run meshkit / test_policies.py::test_mk37_refuses_an_output_contract_without_a_non_blank_purpose[no-descriptio` | pass |
| C1 | `run meshkit / test_policies.py::test_mk37_refuses_an_output_contract_without_a_non_blank_purpose[usage-only] P` | pass |
| C1 | `run meshkit / test_policies.py::test_mk37_refuses_an_output_contract_without_a_non_blank_purpose[blank-purpose` | pass |
| C1 | `run meshkit / test_policies.py::test_mk37_accepts_a_one_sentence_purpose PASSED` | pass |
| C2 | `run meshkit / test_policies.py::test_enforce_reports_mk37_with_an_earlier_policy_in_one_message PASSED` | pass |
| C3 | `run meshkit / test_policies.py::test_enforce_does_not_apply_mk37_or_mk38_to_acl_contracts PASSED` | pass |
| C4 | `run meshkit / test_policies.py::test_mk38_refuses_an_undescribed_property_naming_it[missing] PASSED` | pass |
| C4 | `run meshkit / test_policies.py::test_mk38_refuses_an_undescribed_property_naming_it[empty] PASSED` | pass |
| C4 | `run meshkit / test_policies.py::test_mk38_refuses_an_undescribed_property_naming_it[blank] PASSED` | pass |
| C4 | `run meshkit / test_policies.py::test_mk38_names_every_undescribed_property_in_one_message PASSED` | pass |
| C4 | `run meshkit / test_policies.py::test_mk38_accepts_a_contract_whose_properties_are_all_described PASSED` | pass |
| C5 | `run meshkit / test_run_product.py::test_a_contract_without_a_purpose_is_refused_before_any_data_is_read PASSED` | pass |
| C6 | `run mesh / test_mesh.py::test_every_output_contract_states_its_purpose_and_describes_every_column PASSED` | pass |
| C6 | `git diff --exit-code f2a4ae8 -- catalog/ingredients/contracts/supplier_feed.acl.odcs.yaml` | pass |
| C7 | `run mesh / test_mesh.py::test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_o` | pass |
| C8 | `task up && uv run pytest catalog/tests ordering/tests recommendations/tests marketing/tests procurement/tests ` | pass |
| C9 | `task breaking REF=f2a4ae8` | pass |
| C10 | `task lint` | pass |
| C11 | `run meshkit / test_contract.py::test_frequency_reads_the_sla_frequency_as_a_timedelta[1-day] PASSED` | pass |
| C11 | `run meshkit / test_contract.py::test_frequency_reads_the_sla_frequency_as_a_timedelta[2-h] PASSED` | pass |
| C11 | `run meshkit / test_contract.py::test_frequency_is_none_for_a_unit_mk33_does_not_know PASSED` | pass |
| C11 | `run meshkit / test_contract.py::test_frequency_is_none_without_an_sla_frequency PASSED` | pass |
| C11 | `run meshkit / test_contract.py::test_frequency_maps_every_mk33_unit_spelling_in_any_case PASSED` | pass |
| C12 | `run meshkit / test_inputs.py::test_a_stale_upstream_warns_once_naming_it_and_its_age_and_still_binds PASSED` | pass |
| C12 | `run meshkit / test_inputs.py::test_the_stale_threshold_is_exactly_the_promised_value PASSED` | pass |
| C12 | `run meshkit / test_inputs.py::test_an_upstream_without_a_frequency_never_warns PASSED` | pass |
| C12 | `run meshkit / test_inputs.py::test_each_frequency_unit_alias_means_its_unit_of_time PASSED` | pass |
| C12 | `git diff --exit-code f2a4ae8 -- meshkit/tests/integration/test_inputs.py && ! grep -q "_UNITS" meshkit/src/mes` | pass |
| C13 | `run portal / test_package.py::test_meshportal_is_a_workspace_member_with_the_door_6_shape PASSED` | pass |
| C13 | `uv sync --all-packages --locked` | pass |
| C13 | `uv run python -m meshportal --help` | pass |
| C14 | `run portal / test_package.py::test_meshportal_uses_only_public_meshkit_names PASSED` | pass |
| C14 | `run portal / test_package.py::test_scanner_catches_a_planted_private_meshkit_name[from-import] PASSED` | pass |
| C14 | `run portal / test_package.py::test_scanner_catches_a_planted_private_meshkit_name[attribute] PASSED` | pass |
| C14 | `run portal / test_package.py::test_no_domain_or_meshkit_module_imports_meshportal PASSED` | pass |
| C15 | `run portal / test_cli.py::test_search_prints_a_line_and_a_matched_line_per_match_and_exits_0 PASSED` | pass |
| C16 | `run portal / test_search.py::test_matches_are_ordered_by_bm25_best_first PASSED` | pass |
| C16 | `run portal / test_search.py::test_rank_ties_are_ordered_by_id_then_semver PASSED` | pass |
| C17 | `run portal / test_search.py::test_each_searched_field_finds_the_contract_and_is_named_in_matched PASSED` | pass |
| C17 | `run portal / test_search.py::test_a_word_outside_the_searched_fields_matches_nothing PASSED` | pass |
| C18 | `run portal / test_search.py::test_matching_ignores_case PASSED` | pass |
| C18 | `run portal / test_search.py::test_matching_is_porter_stemmed PASSED` | pass |
| C18 | `run portal / test_search.py::test_every_word_must_match PASSED` | pass |
| C19 | `run portal / test_mesh_examples.py::test_search_customer_lists_ordering_customers_first PASSED` | pass |
| C19 | `run portal / test_mesh_examples.py::test_search_customers_equals_customer PASSED` | pass |
| C19 | `run portal / test_mesh_examples.py::test_search_email_lists_the_two_products_with_an_email_column PASSED` | pass |
| C19 | `run portal / test_mesh_examples.py::test_search_pii_lists_the_three_products_with_a_pii_column PASSED` | pass |
| C19 | `run portal / test_mesh_examples.py::test_search_unit_price_cents_lists_products_v2_only PASSED` | pass |
| C19 | `run portal / test_mesh_examples.py::test_search_campaign_franchise_lists_only_contracts_with_both_words PASSED` | pass |
| C20 | `run portal / test_search.py::test_fts5_syntax_is_searched_as_plain_words PASSED` | pass |
| C20 | `run portal / test_cli.py::test_a_lone_quote_matches_nothing_and_exits_1 PASSED` | pass |
| C20 | `run portal / test_mesh_examples.py::test_search_ordering_dot_customers_lists_ordering_customers PASSED` | pass |
| C21 | `run portal / test_cli.py::test_no_match_prints_the_message_on_stderr_and_exits_1 PASSED` | pass |
| C22 | `run portal / test_cli.py::test_search_without_a_term_prints_usage_and_exits_2 PASSED` | pass |
| C22 | `run portal / test_cli.py::test_an_unknown_option_prints_usage_and_exits_2 PASSED` | pass |
| C23 | `run portal / test_index.py::test_acl_contracts_are_left_out_of_the_index PASSED` | pass |
| C23 | `run portal / test_mesh_examples.py::test_search_supplier_never_lists_the_acl_feed PASSED` | pass |
| C24 | `run portal / test_mesh_examples.py::test_search_menu_lists_both_product_versions_with_their_status PASSED` | pass |
| C25 | `run portal / test_cards.py::test_a_card_gives_every_contract_fact PASSED` | pass |
| C25 | `run portal / test_cards.py::test_the_owner_is_read_from_either_team_form PASSED` | pass |
| C25 | `run portal / test_cards.py::test_cards_are_ordered_oldest_version_first_in_semver_order PASSED` | pass |
| C25 | `run portal / test_mesh_examples.py::test_show_catalog_products_prints_v1_then_v2_with_their_schemas PASSED` | pass |
| C26 | `run portal / test_mesh_examples.py::test_show_campaign_audience_reads_with_each_access_suffix PASSED` | pass |
| C26 | `run portal / test_mesh_examples.py::test_show_franchise_campaign_summary_reads_its_own_domain_in_clear PASSED` | pass |
| C26 | `run portal / test_mesh_examples.py::test_show_ingredients_reads_the_supplier_feed_as_an_acl PASSED` | pass |
| C27 | `run portal / test_mesh_examples.py::test_show_catalog_products_read_by_per_version PASSED` | pass |
| C27 | `run portal / test_mesh_examples.py::test_show_supply_risk_is_read_by_none PASSED` | pass |
| C27 | `run portal / test_cards.py::test_read_by_comes_from_the_contracts_not_the_readme PASSED` | pass |
| C28 | `run portal / test_status.py::test_the_last_run_is_keyed_by_contract_id_version_and_port PASSED` | pass |
| C28 | `run portal / test_mesh_examples.py::test_show_ordering_customers_gives_its_last_run_after_task_up PASSED` | pass |
| C29 | `run portal / test_status.py::test_freshness_verdict PASSED` | pass |
| C30 | `run portal / test_status.py::test_a_domain_file_held_for_writing_reads_as_unknown_and_exits_0 PASSED` | pass |
| C30 | `run portal / test_status.py::test_a_domain_file_that_is_not_duckdb_reads_as_unknown_and_exits_0 PASSED` | pass |
| C31 | `run portal / test_cli.py::test_show_an_unknown_id_exits_1 PASSED` | pass |
| C31 | `run portal / test_cli.py::test_show_without_an_id_prints_usage_and_exits_2 PASSED` | pass |
| C32 | `run portal / test_build.py::test_find_show_and_build_leave_the_domain_files_byte_identical PASSED` | pass |
| C33 | `run portal / test_mesh_examples.py::test_show_ordering_customers_gives_its_inputs_entry_and_query PASSED` | pass |
| C33 | `run portal / test_mesh_examples.py::test_every_card_query_runs_against_the_built_warehouse PASSED` | pass |
| C34 | `run portal / test_mesh_examples.py::test_show_ordering_customers_has_the_access_section PASSED` | pass |
| C34 | `run portal / test_mesh_examples.py::test_show_ordering_franchises_has_no_access_section PASSED` | pass |
| C35 | `run portal / test_mesh_examples.py::test_show_catalog_products_v1_is_superseded_and_still_read PASSED` | pass |
| C36 | `run portal / test_status.py::test_a_card_lists_the_ten_newest_runs_newest_first PASSED` | pass |
| C36 | `run portal / test_cards.py::test_a_port_never_run_shows_no_runs_yet PASSED` | pass |
| C36 | `run portal / test_mesh_examples.py::test_show_supply_risk_counts_its_quality_rules_per_port PASSED` | pass |
| C37 | `run portal / test_cards.py::test_the_documentation_line_marks_each_optional_field PASSED` | pass |
| C37 | `run portal / test_cards.py::test_a_card_gives_the_readme_and_contract_paths PASSED` | pass |
| C38 | `run portal / test_build.py::test_build_writes_the_door_1_tables_and_the_page PASSED` | pass |
| C38 | `run portal / test_build.py::test_out_defaults_to_the_discovery_folder_of_the_root PASSED` | pass |
| C39 | `run portal / test_mesh_examples.py::test_build_on_the_mesh_prints_the_counts_and_writes_18_edges PASSED` | pass |
| C40 | `run portal / test_build.py::test_a_second_build_replaces_the_index_with_no_duplicates PASSED` | pass |
| C41 | `run portal / test_build.py::test_a_contract_that_cannot_be_loaded_keeps_the_previous_pair[invalid-yaml] PASSED` | pass |
| C41 | `run portal / test_build.py::test_a_contract_that_cannot_be_loaded_keeps_the_previous_pair[invalid-odcs] PASSED` | pass |
| C42 | `run mesh / test_mesh.py::test_taskfile_lists_the_products_in_bh15_order_then_discover PASSED` | pass |
| C42 | `run mesh / test_mesh.py::test_taskfile_discover_find_and_show_wrap_meshportal PASSED` | pass |
| C42 | `run mesh / test_mesh.py::test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_o` | pass |
| C43 | `run mesh / test_mesh.py::test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_o` | pass |
| C44 | `grep -qx '/discovery/' .gitignore && git check-ignore -q discovery/index.sqlite && git check-ignore -q discove` | pass |
| C44 | `run mesh / test_mesh.py::test_taskfile_test_builds_the_mesh_then_runs_the_meshkit_domain_portal_and_mesh_suite` | pass |
| C45 | `run portal / test_mesh_examples.py::test_the_index_and_page_hold_no_domain_table_values PASSED` | pass |
| C46 | `run mesh / test_mesh.py::test_taskfile_portal_builds_then_opens_the_page PASSED` | pass |
| C46 | `walk - run task portal and see the page open in the default browser` | pass (Walked) |
| C47 | `run portal / test_portal_page.py::test_the_page_has_one_card_per_version_grouped_by_domain_with_its_anchor PAS` | pass |
| C47 | `run portal / test_portal_page.py::test_each_card_holds_the_show_facts PASSED` | pass |
| C47 | `walk - open discovery/index.html#catalog.products@2.0.0 and see the products v2.0.0 card at the top` | pass (Walked) |
| C48 | `run portal / test_portal_script.py::test_the_page_ranks_each_fixed_search_as_search_does PASSED` | pass |
| C48 | `run portal / test_portal_script.py::test_the_page_stems_every_index_word_as_sqlite_does PASSED` | pass |
| C49 | `run portal / test_portal_script.py::test_an_empty_search_returns_every_card_grouped_by_domain PASSED` | pass |
| C49 | `walk - type customer in the search box and see the Customers card first with its matched fields` | pass (Walked) |
| C50 | `run portal / test_portal_script.py::test_domain_and_status_filters_keep_only_matching_cards_in_rank_order PASS` | pass |
| C50 | `walk - pick domain catalog and status deprecated and see only catalog.products v1.0.0` | pass (Walked) |
| C51 | `run portal / test_portal_script.py::test_the_pii_filter_keeps_the_three_products_with_a_pii_column PASSED` | pass |
| C51 | `walk - turn on Contains PII and see the three cards` | pass (Walked) |
| C52 | `run portal / test_portal_script.py::test_the_incomplete_documentation_filter_keeps_cards_missing_an_optional_f` | pass |
| C52 | `walk - turn on Incomplete documentation and see only the cards missing usage, limitations or tags` | pass (Walked) |
| C53 | `run portal / test_portal_script.py::test_the_address_round_trips_a_search_and_leaves_card_anchors_alone PASSED` | pass |
| C53 | `walk - open discovery/index.html#q=email and see the ranked email results; type menu and see #q=menu in the ad` | pass (Walked) |
| C54 | `walk - press / on the page, then type email, and see the search run; press / in the box and see / typed` | pass (Walked) |
| C55 | `run portal / test_portal_page.py::test_each_card_holds_the_card_sections_with_copy_controls PASSED` | pass |
| C55 | `run portal / test_portal_page.py::test_readme_and_contract_links_are_relative_and_resolve PASSED` | pass |
| C55 | `walk - press the copy control of the ordering.customers query and paste it` | pass (Walked) |
| C56 | `walk - type zzzz, see No product matches., press its clear control and see the 11 cards` | pass (Walked) |
| C57 | `run portal / test_portal_page.py::test_reads_and_read_by_entries_link_to_existing_cards PASSED` | pass |
| C57 | `walk - on marketing.campaign_audience, follow customers under Reads and land on the ordering.customers card` | pass (Walked) |
| C58 | `run portal / test_portal_page.py::test_the_page_states_its_build_time_count_and_freshness_at_build PASSED` | pass |
| C59 | `run portal / test_portal_page.py::test_the_lineage_graph_source_has_a_node_per_version_and_an_edge_per_lineage` | pass |
| C59 | `walk - open the page online and see the lineage graph drawn` | pass (Walked) |
| C60 | `walk - open the page with the Mermaid URL blocked, see the message, then search email and see the two cards` | pass (Walked) |
| C61 | `walk - at 390 px, check document.documentElement.scrollWidth ≤ 390 and see every control; switch the system to` | pass (Walked) |
| C62 | `run portal / test_portal_page.py::test_the_page_loads_only_the_pinned_mermaid_script PASSED` | pass |
| C62 | `walk - open discovery/index.html by its file:// URL with no server running and search email` | pass (Walked) |
| C63 | `! grep -q "There is no catalog or discovery service" docs/architecture.md && grep "^/ Discoverable" docs/archi` | pass |
| C64 | `for id in MK-37 MK-38; do grep -Eq "^\/ $id +\/.*\/ Discoverability +\/ output contracts +\/ refuse +\/ \gover` | pass |
| C65 | `for t in "task discover" "task find" "task show" "task portal" index.sqlite products ports columns lineage sta` | pass |
| C66 | `sed -n '/^### AD-012/,/^### AD-013/p' .specs/STATE.md / grep -q "discovery/" && sed -n '/^### AD-012/,/^### AD` | pass |
| C67 | `run portal / test_portal_script.py::test_the_page_tokenizes_every_code_point_as_unicode61_does PASSED` | pass |
| C67 | `run portal / test_portal_script.py::test_the_page_ranks_non_ascii_searches_as_search_does PASSED` | pass |
| C68 | `run meshkit / test_contract.py::test_frequency_is_none_for_a_value_that_is_not_a_number PASSED` | pass |
| C68 | `run portal / test_status.py::test_a_frequency_that_is_not_a_number_is_no_sla PASSED` | pass |
| C69 | `run portal / test_build.py::test_an_input_reading_a_missing_contract_names_the_consumer_and_keeps_the_pair PAS` | pass |
| Build | `uv sync --all-packages --locked` | pass |
| Build | `task lint` | pass |

## Output

`Run meshkit` - exit 0

```
  /Volumes/kellerFlash/repos/bakemesh/.venv/lib/python3.12/site-packages/ibis/backends/duckdb/__init__.py:332: DeprecationWarning: fetch_arrow_table() is deprecated, use to_arrow_table() instead.
    meta = result.fetch_arrow_table()

tests/e2e/test_run_product.py: 464 warnings
tests/integration/test_audit.py: 72 warnings
  /Volumes/kellerFlash/repos/bakemesh/.venv/lib/python3.12/site-packages/ibis/formats/pandas.py:60: Pandas4Warning: The 'future.infer_string' option is deprecated and will be removed in pandas 4.0. Inferring str dtype for string data has been the default since pandas 3.0, and it will no longer be possible to disable it.
    if pd.options.future.infer_string and dtype.is_string():

tests/e2e/test_run_product.py: 5 warnings
tests/integration/test_audit.py: 6 warnings
  /Volumes/kellerFlash/repos/bakemesh/.venv/lib/python3.12/site-packages/ibis/backends/duckdb/__init__.py:1718: DeprecationWarning: fetch_arrow_table() is deprecated, use to_arrow_table() instead.
    rows = cur.fetch_arrow_table()

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
====================== 348 passed, 592 warnings in 22.23s ======================
```

`Run mesh` - exit 0

```
tests/test_mesh.py::test_every_output_contract_states_its_purpose_and_describes_every_column PASSED [ 62%]
tests/test_mesh.py::test_taskfile_lists_the_products_in_bh15_order_then_discover PASSED [ 65%]
tests/test_mesh.py::test_taskfile_sample_runs_the_five_generators_in_the_bh01_order PASSED [ 68%]
tests/test_mesh.py::test_taskfile_formats_exactly_the_docs_it_lints PASSED [ 71%]
tests/test_mesh.py::test_taskfile_lint_runs_the_python_sql_docs_and_contract_linters PASSED [ 75%]
tests/test_mesh.py::test_taskfile_lint_sql_matches_every_transform PASSED [ 78%]
tests/test_mesh.py::test_taskfile_lint_docs_matches_every_readme PASSED  [ 81%]
tests/test_mesh.py::test_taskfile_lint_lints_every_contract_through_a_glob_that_matches_them_all PASSED [ 84%]
tests/test_mesh.py::test_taskfile_breaking_checks_against_main_unless_a_ref_is_given PASSED [ 87%]
tests/test_mesh.py::test_taskfile_test_builds_the_mesh_then_runs_the_meshkit_domain_portal_and_mesh_suites PASSED [ 90%]
tests/test_mesh.py::test_taskfile_discover_find_and_show_wrap_meshportal PASSED [ 93%]
tests/test_mesh.py::test_taskfile_portal_builds_then_opens_the_page PASSED [ 96%]
tests/test_mesh.py::test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_order PASSED [100%]

============================= 32 passed in 23.55s ==============================
```

`Run portal` - exit 0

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

`git diff --exit-code f2a4ae8 -- catalog/ingredients/contracts/supplier_feed.acl.odcs.yaml` - exit 0

```
(no output)
```

`task up && uv run pytest catalog/tests ordering/tests recommendations/tests marketing/tests procurement/tests ` - exit 0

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

`task breaking REF=f2a4ae8` - exit 0

```
task: [breaking] uv run python -m meshkit.versioning --ref f2a4ae8
```

`task lint` - exit 0

```
│ Result │ Check                                      │ Field │ Details │
├────────┼────────────────────────────────────────────┼───────┼─────────┤
│ passed │ Data contract is valid against ODCS v3.1.0 │       │         │
╰────────┴────────────────────────────────────────────┴───────┴─────────╯
🟢 Data contract is valid. Ran 1 checks. Took 0.080594 seconds.
task: [lint:python] uv run ruff format --check .
task: [lint:python] uv run ruff check .
task: [lint:sql] uv run sqlfluff lint */*/transform/*/*.sql
task: [lint:docs] uv run mdformat --check README.md */README.md */*/README.md docs meshkit/docs
task: [lint:docs] uv run pymarkdown --config .pymarkdown.json scan -r README.md */README.md */*/README.md docs meshkit/docs
task: [lint:docs] uv run python meshkit/tools/object_model.py --check
task: [lint:contracts] for f in */*/contracts/*.odcs.yaml; do
  [ -e "$f" ] || continue
  uv run datacontract lint "$f" || exit 1
done
```

`git diff --exit-code f2a4ae8 -- meshkit/tests/integration/test_inputs.py && ! grep -q "_UNITS" meshkit/src/mes` - exit 0

```
(no output)
```

`uv sync --all-packages --locked` - exit 0

```
Resolved 99 packages in 5ms
Checked 93 packages in 57ms
```

`uv run python -m meshportal --help` - exit 0

```
usage: python -m meshportal [-h] {build,search,show} ...

Find the mesh's data products.

positional arguments:
  {build,search,show}
    build              write <out>/index.sqlite and <out>/index.html
    search             list the output contracts matching every word, best
                       match first
    show               print the card of every version of an output contract

options:
  -h, --help           show this help message and exit
```

`grep -qx '/discovery/' .gitignore && git check-ignore -q discovery/index.sqlite && git check-ignore -q discove` - exit 0

```
(no output)
```

`! grep -q "There is no catalog or discovery service" docs/architecture.md && grep "^/ Discoverable" docs/archi` - exit 0

```
(no output)
```

`for id in MK-37 MK-38; do grep -Eq "^\/ $id +\/.*\/ Discoverability +\/ output contracts +\/ refuse +\/ \gover` - exit 0

```
(no output)
```

`for t in "task discover" "task find" "task show" "task portal" index.sqlite products ports columns lineage sta` - exit 0

```
(no output)
```

`sed -n '/^### AD-012/,/^### AD-013/p' .specs/STATE.md / grep -q "discovery/" && sed -n '/^### AD-012/,/^### AD` - exit 0

```
(no output)
```
