# Discoverability verification

**Verdict**: FAIL
**Proofs**: `proofs.md` at 13f8308
**Verifier**: independent sub-agent (author != verifier)

## Checks

| Check | Test | Holds |
| --- | --- | --- |
| C1 | `test_policies.py` `test_mk37_refuses_an_output_contract_without_a_non_blank_purpose[no-description,usage-only,blank-purpose]`, `test_mk37_accepts_a_one_sentence_purpose` | yes |
| C2 | `test_policies.py` `test_enforce_reports_mk37_with_an_earlier_policy_in_one_message` | yes |
| C3 | `test_policies.py` `test_enforce_does_not_apply_mk37_or_mk38_to_acl_contracts` | yes |
| C4 | `test_policies.py` `test_mk38_refuses_an_undescribed_property_naming_it[missing,empty,blank]`, `test_mk38_names_every_undescribed_property_in_one_message`, `test_mk38_accepts_a_contract_whose_properties_are_all_described` | yes |
| C5 | `test_run_product.py` `test_a_contract_without_a_purpose_is_refused_before_any_data_is_read` | yes |
| C6 | `test_mesh.py` `test_every_output_contract_states_its_purpose_and_describes_every_column`; `git diff --exit-code f2a4ae8 -- …supplier_feed.acl.odcs.yaml` | yes |
| C7 | `test_mesh.py` `test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_order` | yes |
| C8 | `task up && uv run pytest catalog/tests … demos/tests -q` | yes |
| C9 | `task breaking REF=f2a4ae8` | yes |
| C10 | `task lint` | yes |
| C11 | `test_contract.py` `test_frequency_reads_the_sla_frequency_as_a_timedelta[1-day,2-h]`, `test_frequency_is_none_for_a_unit_mk33_does_not_know`, `test_frequency_is_none_without_an_sla_frequency`, `test_frequency_maps_every_mk33_unit_spelling_in_any_case` | yes. A non-numeric or missing `value` is not tested and raises (finding 2) |
| C12 | `test_inputs.py` (4 tests, file unchanged since f2a4ae8); `! grep -q _UNITS meshkit/src/meshkit/inputs.py` | yes |
| C13 | `test_package.py` `test_meshportal_is_a_workspace_member_with_the_door_6_shape`; `uv sync --all-packages --locked`; `python -m meshportal --help` | yes |
| C14 | `test_package.py` `test_meshportal_uses_only_public_meshkit_names`, `test_scanner_catches_a_planted_private_meshkit_name[from-import,attribute]`, `test_no_domain_or_meshkit_module_imports_meshportal` | yes |
| C15 | `test_cli.py` `test_search_prints_a_line_and_a_matched_line_per_match_and_exits_0` | yes |
| C16 | `test_search.py` `test_matches_are_ordered_by_bm25_best_first`, `test_rank_ties_are_ordered_by_id_then_semver` | yes |
| C17 | `test_search.py` `test_each_searched_field_finds_the_contract_and_is_named_in_matched`, `test_a_word_outside_the_searched_fields_matches_nothing` | yes |
| C18 | `test_search.py` `test_matching_ignores_case`, `test_matching_is_porter_stemmed`, `test_every_word_must_match` | yes |
| C19 | `test_mesh_examples.py` `test_search_customer_lists_ordering_customers_first`, `…customers_equals_customer`, `…email_lists_the_two_products_with_an_email_column`, `…pii_lists_the_three_products_with_a_pii_column`, `…unit_price_cents_lists_products_v2_only`, `…campaign_franchise_lists_only_contracts_with_both_words` | yes |
| C20 | `test_search.py` `test_fts5_syntax_is_searched_as_plain_words`; `test_cli.py` `test_a_lone_quote_matches_nothing_and_exits_1`; `test_mesh_examples.py` `test_search_ordering_dot_customers_lists_ordering_customers` | yes |
| C21 | `test_cli.py` `test_no_match_prints_the_message_on_stderr_and_exits_1` | yes |
| C22 | `test_cli.py` `test_search_without_a_term_prints_usage_and_exits_2`, `test_an_unknown_option_prints_usage_and_exits_2` | yes |
| C23 | `test_index.py` `test_acl_contracts_are_left_out_of_the_index`; `test_mesh_examples.py` `test_search_supplier_never_lists_the_acl_feed` | yes |
| C24 | `test_mesh_examples.py` `test_search_menu_lists_both_product_versions_with_their_status` | yes |
| C25 | `test_cards.py` `test_a_card_gives_every_contract_fact`, `test_the_owner_is_read_from_either_team_form`, `test_cards_are_ordered_oldest_version_first_in_semver_order`; `test_mesh_examples.py` `test_show_catalog_products_prints_v1_then_v2_with_their_schemas` | yes |
| C26 | `test_mesh_examples.py` `test_show_campaign_audience_reads_with_each_access_suffix`, `test_show_franchise_campaign_summary_reads_its_own_domain_in_clear`, `test_show_ingredients_reads_the_supplier_feed_as_an_acl` | yes |
| C27 | `test_mesh_examples.py` `test_show_catalog_products_read_by_per_version`, `test_show_supply_risk_is_read_by_none`; `test_cards.py` `test_read_by_comes_from_the_contracts_not_the_readme` | yes. An input pointing at a missing contract breaks every command (finding 3) |
| C28 | `test_status.py` `test_the_last_run_is_keyed_by_contract_id_version_and_port`; `test_mesh_examples.py` `test_show_ordering_customers_gives_its_last_run_after_task_up` | yes |
| C29 | `test_status.py` `test_freshness_verdict` | yes, but looser than the rule: the boundary is tested on one side only (exactly 1 day gives `fresh`). Nothing just past it, so a comparison cut to whole days passes. The code is right: 1 day + 1 s gives `stale` (finding 5) |
| C30 | `test_status.py` `test_a_domain_file_held_for_writing_reads_as_unknown_and_exits_0`, `test_a_domain_file_that_is_not_duckdb_reads_as_unknown_and_exits_0` | yes |
| C31 | `test_cli.py` `test_show_an_unknown_id_exits_1`, `test_show_without_an_id_prints_usage_and_exits_2` | yes |
| C32 | `test_build.py` `test_find_show_and_build_leave_the_domain_files_byte_identical` | yes |
| C33 | `test_mesh_examples.py` `test_show_ordering_customers_gives_its_inputs_entry_and_query`, `test_every_card_query_runs_against_the_built_warehouse` | yes |
| C34 | `test_mesh_examples.py` `test_show_ordering_customers_has_the_access_section`, `test_show_ordering_franchises_has_no_access_section` | yes |
| C35 | `test_mesh_examples.py` `test_show_catalog_products_v1_is_superseded_and_still_read` | yes |
| C36 | `test_status.py` `test_a_card_lists_the_ten_newest_runs_newest_first`; `test_cards.py` `test_a_port_never_run_shows_no_runs_yet`; `test_mesh_examples.py` `test_show_supply_risk_counts_its_quality_rules_per_port` | partly: the runs part holds. The rule count only asserts `sum == 4`. The real split is 3 + 1, and a count of 4 + 0 would pass (finding 4) |
| C37 | `test_cards.py` `test_the_documentation_line_marks_each_optional_field`, `test_a_card_gives_the_readme_and_contract_paths` | yes |
| C38 | `test_build.py` `test_build_writes_the_door_1_tables_and_the_page`, `test_out_defaults_to_the_discovery_folder_of_the_root` | yes |
| C39 | `test_mesh_examples.py` `test_build_on_the_mesh_prints_the_counts_and_writes_18_edges` | yes |
| C40 | `test_build.py` `test_a_second_build_replaces_the_index_with_no_duplicates` | yes |
| C41 | `test_build.py` `test_a_contract_that_cannot_be_loaded_keeps_the_previous_pair[invalid-yaml,invalid-odcs]` | yes |
| C42 | `test_mesh.py` `test_taskfile_lists_the_products_in_bh15_order_then_discover`, `test_taskfile_discover_find_and_show_wrap_meshportal`, `test_task_up_from_clean_…` | yes |
| C43 | `test_mesh.py` `test_task_up_from_clean_…` (`not (ROOT / "discovery").exists()` after `task clean`) | yes |
| C44 | `grep -qx '/discovery/' .gitignore && git check-ignore -q …`; `test_mesh.py` `test_taskfile_test_builds_the_mesh_then_runs_the_meshkit_domain_portal_and_mesh_suites` | yes |
| C45 | `test_mesh_examples.py` `test_the_index_and_page_hold_no_domain_table_values` | yes |
| C46 | `test_mesh.py` `test_taskfile_portal_builds_then_opens_the_page`; walk | yes. The Taskfile literal is tested; the opening is the author's walk |
| C47 | `test_portal_page.py` `test_the_page_has_one_card_per_version_grouped_by_domain_with_its_anchor`, `test_each_card_holds_the_show_facts`; walk | yes |
| C48 | `test_portal_script.py` `test_the_page_ranks_each_fixed_search_as_search_does`, `test_the_page_stems_every_index_word_as_sqlite_does` | yes for the claim as written. Every word compared is ASCII (the dictionary test filters `isascii()`), and the page differs from `search` on non-ASCII words (finding 1) |
| C49 | `test_portal_script.py` `test_an_empty_search_returns_every_card_grouped_by_domain`; walk | yes |
| C50 | `test_portal_script.py` `test_domain_and_status_filters_keep_only_matching_cards_in_rank_order`; walk | yes |
| C51 | `test_portal_script.py` `test_the_pii_filter_keeps_the_three_products_with_a_pii_column`; walk | yes |
| C52 | `test_portal_script.py` `test_the_incomplete_documentation_filter_keeps_cards_missing_an_optional_field`; walk | yes |
| C53 | `test_portal_script.py` `test_the_address_round_trips_a_search_and_leaves_card_anchors_alone`; walk | yes |
| C54 | walk (`/` outside and inside the box) | yes. Repeated in headless Chrome: `/` focuses `#q`, and `/` in the box types `/` |
| C55 | `test_portal_page.py` `test_each_card_holds_the_card_sections_with_copy_controls`, `test_readme_and_contract_links_are_relative_and_resolve`; walk | yes. Its rule-count part has the same `sum == 4` weakness as C36 |
| C56 | walk (`zzzz`, clear) | yes. Repeated in headless Chrome: `No product matches.`, and clearing restores 11 cards with the filters reset |
| C57 | `test_portal_page.py` `test_reads_and_read_by_entries_link_to_existing_cards`; walk | yes |
| C58 | `test_portal_page.py` `test_the_page_states_its_build_time_count_and_freshness_at_build` | yes |
| C59 | `test_portal_page.py` `test_the_lineage_graph_source_has_a_node_per_version_and_an_edge_per_lineage_edge`; walk | yes |
| C60 | walk (Mermaid blocked) | yes. Repeated in headless Chrome with the CDN host mapped to a dead port: the message shows, and `email` still lists 2 cards |
| C61 | walk (390 px, theme, sticky bar) | yes. Repeated in headless Chrome at 390 px: `scrollWidth` 375, and the bar is still at top 0 after scrolling to the end. Dark mode was not repeated |
| C62 | `test_portal_page.py` `test_the_page_loads_only_the_pinned_mermaid_script`; walk | yes |
| C63 | `grep` chain on `docs/architecture.md` | yes |
| C64 | `grep`/`sed` loop on `docs/governance.md` | yes |
| C65 | `grep` loop on `meshportal/README.md`, `README.md`, `docs/contracts.md`, `meshkit/docs/user/README.md` | yes, but loosely: single words like `status`, `runs` and `products` match any prose. Read by hand, the README's table section holds |
| C66 | `sed`/`grep` chain on `.specs/STATE.md` | yes, but loosely: AD-012 is checked only for `discovery/` and `Trade-off`, not for AC 58's reasons. Read by hand, it holds them |
| C67 | `test_portal_script.py` `test_the_page_tokenizes_every_code_point_as_unicode61_does`, `test_the_page_ranks_non_ascii_searches_as_search_does` | appended by the builder to close finding 1, after this review; not judged here |
| C68 | `test_contract.py` `test_frequency_is_none_for_a_value_that_is_not_a_number`, `test_status.py` `test_a_frequency_that_is_not_a_number_is_no_sla` | appended by the builder to close finding 2, after this review; not judged here |
| C69 | `test_build.py` `test_an_input_reading_a_missing_contract_names_the_consumer_and_keeps_the_pair` | appended by the builder to close finding 3, after this review; not judged here |

## Findings

| Finding | Evidence | Fix | Closed |
| --- | --- | --- | --- |
| The page's search does not match what `task find` matches on non-ASCII words (AC 38, door 4). `fold` decomposes to NFD, strips every `\p{M}` and uses `toLowerCase`. SQLite's `unicode61` (remove_diacritics 1) keeps Greek tonos, Hangul syllables, kana voicing marks and stacked Latin diacritics, and folds `Σ`/`ς` to `σ` | Throwaway test over a 5-contract mesh: 8 of 28 queries differ. `Ελληνικά`, `ΟΔΟΣ`, `οδός`, `한국어`, `데이터`, `データ` and `ǖnicode` each give `search` its card and give the page an empty list. Example: SQLite stores `データ`, the page looks up `テータ` | Port SQLite's fold (`sqlite3Fts5UnicodeFold` with remove_diacritics 1) into `search.js` in place of NFD + strip, and add a parity test over non-ASCII words: Greek with tonos and a final sigma, Hangul, kana with dakuten, `ǖ`, `café` | `360f9a6` - C67 |
| `Contract.frequency` raises on a `frequency` whose `value` is not a number (`value: daily` gives `ValueError`) or is missing (`TypeError`). Every port that has a published run is judged against it, so one such contract makes `find`, `show` and `build` crash with a traceback and exit 1. For `search`, 1 is also the no-match code. AC 8 and AC 21 make a frequency that is no MK-33 promise `None` / `no sla` | `python -m meshportal search product` and `show catalog.products` on a mesh with `value: daily` and one published run: both exit 1 with `ValueError: could not convert string to float: 'daily'`. ODCS accepts a string `value` | In `Contract.frequency`, return `None` when `float(sla.value)` raises `TypeError` or `ValueError`. Test `value: daily` and a missing `value`: `frequency is None` and the verdict is `no sla` | `1daa1eb` - C68 |
| An `inputs` entry that points at a contract file that does not exist makes `find`, `show` and `build` all exit 1 with `meshkit: cannot load <missing upstream path>`. The message names the missing file, not the contract that declares the input, and one typo hides every product | Throwaway mesh where `sales.orders` reads `catalog/products/contracts/products.v9.odcs.yaml`: `search products`, `show catalog.products` and `build` each exit 1 with that line | Name the consumer contract and the input in the error (`<consumer path>: input '<name>' points at <path>, which cannot be loaded`). Better still, index the edge with the upstream unresolved and go on. Add a test either way | `a9f8082` - C69 |
| C36's (and C55's) rule-count assertion only checks that the counts add up to 4. It does not check the count on each port | `test_mesh_examples.py:216` and `test_portal_page.py:274` assert `sum(...) == 4`. The real split is `product_risk` 3, `ingredient_exposure` 1 | Assert `[3, 1]` in port order | `360f9a6`, `ce8ee68` - C36, C55 |
| C29 tests the freshness boundary on one side only | `test_status.py:57`: exactly 1 day gives `fresh`, and nothing just past it is tested. Cutting the age to whole days would still pass. HEAD is right: 1 day + 1 s gives `stale (last published 1 days ago, …)`, `0.5 day` at 13 h gives `stale`, and `unit: Days` works | Add 1 day + 1 s → `stale`, and a fractional promise (`0.5 day` at 11 h → `fresh`, at 13 h → `stale`) | `1daa1eb` - C29 |
