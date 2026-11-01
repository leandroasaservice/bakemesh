# lineage-graph proofs

**HEAD**: a45544d
**Tree**: clean
**Shell**: /bin/sh
**Result**: 110 pass, 0 fail

| Check | Proof | Result |
| --- | --- | --- |
| C1 | `run portal / test_portal_page.py::test_the_graph_data_has_a_bubble_per_domain_a_node_per_version_and_an_edge_p` | pass |
| C1 | `run portal / test_graph_data.py::test_two_readers_of_one_acl_upstream_share_one_external_feed_node PASSED` | pass |
| C2 | `run portal / test_portal_page.py::test_each_product_node_is_in_its_domain_and_the_external_feed_in_none PASSED` | pass |
| C3 | `run portal / test_portal_page.py::test_each_node_carries_its_short_label_status_and_card_key PASSED` | pass |
| C4 | `run portal / test_portal_page.py::test_the_domain_colour_tokens_meet_wcag_contrast_in_both_schemes PASSED` | pass |
| C4 | `run portal / test_portal_graph.py::test_domains_take_colour_slots_in_name_order_and_a_sixth_wraps_to_slot_1 PA` | pass |
| C4 | `walk - open the page (dark), press Light, and see each bubble, dot and edge change to that scheme's hue and ti` | pass (Walked) |
| C5 | `run portal / test_portal_graph.py::test_each_dot_is_sized_by_its_edge_count PASSED` | pass |
| C5 | `run portal / test_portal_graph.py::test_deprecated_dots_are_hollow_and_dashed_and_the_external_feed_a_grey_dia` | pass |
| C5 | `run portal / test_portal_page.py::test_the_legend_names_each_domain_deprecated_external_feed_context_and_dot_s` | pass |
| C5 | `walk - open the page and see the deprecated products v1.0.0 hollow and dashed, the feed a grey diamond, campai` | pass (Walked) |
| C6 | `run portal / test_portal_graph.py::test_an_empty_search_shows_every_bubble_node_and_edge PASSED` | pass |
| C6 | `run portal / test_portal_graph.py::test_an_edge_is_labelled_only_while_lit PASSED` | pass |
| C6 | `walk - open the page with an empty search, count 5 bubbles, 12 dots and 18 edges with no edge label; select ca` | pass (Walked) |
| C7 | `run portal / test_portal_graph.py::test_depth_is_the_longest_path_from_a_node_that_reads_nothing PASSED` | pass |
| C7 | `run portal / test_portal_graph.py::test_row_places_on_the_mesh_put_marketing_in_row_3_beside_procurement PASSE` | pass |
| C7 | `run portal / test_portal_graph.py::test_row_places_close_up_the_rows_the_procurement_filter_empties PASSED` | pass |
| C8 | `run portal / test_portal_graph.py::test_settled_bubbles_do_not_overlap_and_dots_keep_70_to_150_from_their_doma` | pass |
| C8 | `run portal / test_portal_graph.py::test_settled_depth_0_nodes_sit_above_depth_3_and_more PASSED` | pass |
| C8 | `run portal / test_portal_graph.py::test_settling_from_the_row_places_is_deterministic PASSED` | pass |
| C9 | `run portal / test_portal_graph.py::test_the_field_is_the_sum_criterion_38_gives PASSED` | pass |
| C9 | `run portal / test_portal_graph.py::test_two_dots_150_apart_make_one_bubble_and_300_apart_two PASSED` | pass |
| C9 | `run portal / test_portal_graph.py::test_every_settled_dot_is_inside_its_own_bubble_and_no_other PASSED` | pass |
| C9 | `walk - see each bubble tinted, edged in its hue and named above; drag ordering.customers out and back and see ` | pass (Walked) |
| C10 | `run portal / test_portal_graph.py::test_a_held_node_pulls_its_neighbours_and_nothing_stays_pinned_after_releas` | pass |
| C10 | `run portal / test_portal_graph.py::test_moving_a_bubble_moves_its_products_as_one_and_the_others_give_way PASS` | pass |
| C10 | `walk - drag catalog.ingredients, see its neighbours follow and drift back on release; drag the procurement bub` | pass (Walked) |
| C11 | `run portal / test_portal_graph.py::test_a_node_that_stays_shown_keeps_its_place_and_a_new_one_starts_at_its_ro` | pass |
| C11 | `run portal / test_portal_graph.py::test_reset_layout_returns_every_shown_node_to_its_row_place PASSED` | pass |
| C11 | `walk - drag ordering.customers aside, type email, see it stay where it was; press Reset layout and see the nod` | pass (Walked) |
| C12 | `run portal / test_portal_graph.py::test_the_neighbourhood_of_ingredients_is_4_nodes_and_3_edges PASSED` | pass |
| C12 | `walk - rest the pointer on ingredients and see 4 dots and 3 edges stand out; move off and see all at full stre` | pass (Walked) |
| C13 | `run portal / test_portal_graph.py::test_email_shows_its_2_matches_and_5_context_nodes PASSED` | pass |
| C13 | `run portal / test_portal_graph.py::test_domain_procurement_shows_supply_risk_and_3_context_nodes PASSED` | pass |
| C13 | `run portal / test_portal_graph.py::test_domain_catalog_shows_the_external_feed_as_context PASSED` | pass |
| C13 | `run portal / test_portal_graph.py::test_every_filter_leaves_the_graph_the_matches_the_cards_keep PASSED` | pass |
| C13 | `walk - type email and see 7 dots; clear it, pick Domain procurement and see 4` | pass (Walked) |
| C14 | `run portal / test_portal_graph.py::test_email_shows_6_edges_and_hides_the_edge_between_two_context_nodes PASSE` | pass |
| C14 | `run portal / test_portal_graph.py::test_domain_procurement_shows_its_4_edges PASSED` | pass |
| C15 | `run portal / test_portal_graph.py::test_domain_procurement_shows_3_bubbles PASSED` | pass |
| C16 | `run portal / test_portal_graph.py::test_context_nodes_are_marked_apart_from_matches PASSED` | pass |
| C16 | `walk - type email and see the 5 context dots faded beside the 2 matches` | pass (Walked) |
| C17 | `walk - type email and see the 7 dots re-laid out to fill the view; with reduced motion emulated, pick Domain p` | pass (Walked) |
| C18 | `run portal / test_portal_graph.py::test_no_match_shows_no_node PASSED` | pass |
| C18 | `walk - type zzzz, see No product matches. in the graph area; clear and see the whole graph` | pass (Walked) |
| C19 | `run portal / test_portal_graph.py::test_the_chain_of_products_v2_is_6_nodes_and_6_edges PASSED` | pass |
| C19 | `run portal / test_portal_graph.py::test_the_chain_of_customers_is_3_nodes_and_2_edges PASSED` | pass |
| C19 | `run portal / test_portal_graph.py::test_every_chain_equals_the_closure_of_the_lineage_table PASSED` | pass |
| C19 | `walk - click products v2.0.0 and see 6 dots and 6 edges lit and the rest faded; tap customers with touch emula` | pass (Walked) |
| C20 | `run portal / test_portal_graph.py::test_a_selection_under_a_filter_lights_the_shown_part_of_the_whole_chain PA` | pass |
| C21 | `run portal / test_portal_graph.py::test_the_product_panel_gives_each_products_facts_and_open_card PASSED` | pass |
| C21 | `walk - click products v2.0.0, read the panel, press Open card and land on #catalog.products@2.0.0` | pass (Walked) |
| C22 | `run portal / test_portal_graph.py::test_panel_entries_select_shown_products_link_hidden_ones_and_leave_the_fee` | pass |
| C22 | `walk - with Domain procurement, select products v2.0.0, use supply_risk in Read by and see it selected; go bac` | pass (Walked) |
| C23 | `run portal / test_portal_graph.py::test_the_external_feed_panel_and_its_chain_of_6_nodes_and_7_edges PASSED` | pass |
| C23 | `walk - click the grey diamond and see its panel and 6 dots lit` | pass (Walked) |
| C24 | `walk - select products v2.0.0 and clear it by each of the three ways in turn, each time seeing the panel close` | pass (Walked) |
| C25 | `run portal / test_portal_graph.py::test_a_selection_the_filters_hide_is_cleared PASSED` | pass |
| C25 | `walk - select ordering.customers, pick Domain procurement, and see the panel close with nothing lit` | pass (Walked) |
| C26 | `run portal / test_index.py::test_the_domains_table_has_the_door_2_shape_and_a_row_per_domain_with_an_output_co` | pass |
| C26 | `run portal / test_index.py::test_a_wrapped_readme_paragraph_is_one_line_with_markdown_as_written PASSED` | pass |
| C26 | `run portal / test_mesh_examples.py::test_the_domains_table_on_the_mesh_has_5_rows_and_catalogs_first_paragraph` | pass |
| C27 | `run portal / test_build.py::test_a_domain_without_a_readme_or_a_paragraph_builds_with_nulls[no-readme] PASSED` | pass |
| C27 | `run portal / test_build.py::test_a_domain_without_a_readme_or_a_paragraph_builds_with_nulls[title-only] PASSED` | pass |
| C27 | `run portal / test_portal_graph.py::test_a_domain_without_a_description_says_no_readme PASSED` | pass |
| C28 | `run portal / test_build.py::test_a_second_build_replaces_the_domains_rows PASSED` | pass |
| C28 | `run portal / test_mesh_examples.py::test_build_on_the_mesh_prints_the_counts_and_writes_18_edges PASSED` | pass |
| C29 | `run portal / test_portal_graph.py::test_selecting_procurement_lights_its_product_4_edges_and_their_other_ends ` | pass |
| C29 | `walk - click inside the procurement bubble away from its dot and see the lit set` | pass (Walked) |
| C30 | `run portal / test_portal_graph.py::test_the_catalog_domain_panel PASSED` | pass |
| C30 | `run portal / test_portal_graph.py::test_the_marketing_domain_panel_is_read_by_nobody PASSED` | pass |
| C30 | `walk - select catalog, use marketing under Read by and see marketing selected; use campaign_audience in its pr` | pass (Walked) |
| C31 | `walk - drag the ordering bubble and see no panel open; press it without moving and see the ordering panel` | pass (Walked) |
| C32 | `run portal / test_portal_page.py::test_the_page_loads_nothing_from_the_network_and_inlines_the_vendored_cytosc` | pass |
| C32 | `curl -fsS https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.30.4/cytoscape.min.js / cmp - meshportal/src/mesh` | pass |
| C33 | `run portal / test_portal_page.py::test_the_page_says_the_graph_could_not_be_drawn_when_drawing_throws PASSED` | pass |
| C33 | `walk - with the network emulated offline, open discovery/index.html and do every S1 to S3 walk; open a copy wi` | pass (Walked) |
| C34 | `r=meshportal/README.md; for t in bubble Cytoscape.js domains panel; do grep -q "$t" $r // exit 1; done; ! grep` | pass |
| C35 | `walk - at 390 px select products v2.0.0, check scrollWidth ≤ 390, see the panel below the graph and press each` | pass (Walked) |
| C36 | `walk - wheel over the graph and see scrollY change and the zoom not; Ctrl+wheel and a synthesized pinch over c` | pass (Walked) |
| C37 | `run portal / test_portal_graph.py::test_the_panels_and_legend_escape_every_value_they_draw PASSED` | pass |
| C38 | `run portal / test_portal_page.py::test_the_bakery_look_uses_the_system_serif_and_adds_only_the_five_domain_col` | pass |
| C38 | `walk - in light and dark, see the awning and its scalloped edge, the serif headings, the recipe cards topped i` | pass (Walked) |
| C39 | `uv run python -c "import ast, subprocess; f = 'meshportal/tests/test_portal_page.py'; tests = lambda src: {n.n` | pass |
| C39 | `run portal / test_portal_page.py::test_the_page_has_one_card_per_version_grouped_by_domain_with_its_anchor PAS` | pass |
| C39 | `run portal / test_portal_page.py::test_each_card_holds_the_show_facts PASSED` | pass |
| C39 | `run portal / test_portal_page.py::test_the_documentation_line_marks_each_optional_field_in_the_page PASSED` | pass |
| C39 | `run portal / test_portal_page.py::test_each_card_holds_the_card_sections_with_copy_controls PASSED` | pass |
| C39 | `run portal / test_portal_page.py::test_a_port_without_runs_says_no_runs_yet_and_an_unreadable_one_says_unknown` | pass |
| C39 | `run portal / test_portal_page.py::test_the_page_escapes_every_value_it_draws PASSED` | pass |
| C39 | `run portal / test_portal_page.py::test_readme_and_contract_links_are_relative_and_resolve PASSED` | pass |
| C39 | `run portal / test_portal_page.py::test_reads_and_read_by_entries_link_to_existing_cards PASSED` | pass |
| C39 | `run portal / test_portal_page.py::test_the_page_states_its_build_time_count_and_freshness_at_build PASSED` | pass |
| C39 | `run portal / test_portal_script.py::test_the_page_ranks_each_fixed_search_as_search_does PASSED` | pass |
| C39 | `run portal / test_portal_script.py::test_an_empty_search_returns_every_card_grouped_by_domain PASSED` | pass |
| C39 | `run portal / test_portal_script.py::test_domain_and_status_filters_keep_only_matching_cards_in_rank_order PASS` | pass |
| C39 | `run portal / test_portal_script.py::test_the_address_round_trips_a_search_and_leaves_card_anchors_alone PASSED` | pass |
| C39 | `walk - repeat discoverability's walks C47, C49 to C57 on the new page` | pass (Walked) |
| C40 | `run portal / test_portal_graph.py::test_a_node_shown_again_after_a_filter_hid_it_starts_at_its_row_place PASSE` | pass |
| C41 | `walk - press the procurement bubble, move 3 px with the mouse and release, and see the procurement panel with ` | pass (Walked) |
| C42 | `run portal / test_index.py::test_the_first_paragraph_skips_what_comes_before_it[subheading] PASSED` | pass |
| C42 | `run portal / test_index.py::test_the_first_paragraph_skips_what_comes_before_it[list] PASSED` | pass |
| C42 | `run portal / test_index.py::test_the_first_paragraph_skips_what_comes_before_it[fence] PASSED` | pass |
| C42 | `run portal / test_index.py::test_the_first_paragraph_skips_what_comes_before_it[setext] PASSED` | pass |
| C42 | `run portal / test_index.py::test_the_first_paragraph_skips_what_comes_before_it[bom] PASSED` | pass |
| C43 | `run portal / test_portal_graph.py::test_moving_the_catalog_bubble_moves_its_3_products_by_one_offset PASSED` | pass |
| C44 | `run portal / test_portal_page.py::test_the_page_is_named_bakemesh_portal_and_opens_dark_with_a_light_switch PA` | pass |
| C44 | `walk - with the system set to light, open the page and see it dark; press Light and see the page, dots and bub` | pass (Walked) |
| Build | `uv sync --all-packages --locked` | pass |
| Build | `task lint` | pass |

## Output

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

`curl -fsS https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.30.4/cytoscape.min.js / cmp - meshportal/src/mesh` - exit 0

```
(no output)
```

`r=meshportal/README.md; for t in bubble Cytoscape.js domains panel; do grep -q "$t" $r // exit 1; done; ! grep` - exit 0

```
(no output)
```

`uv run python -c "import ast, subprocess; f = 'meshportal/tests/test_portal_page.py'; tests = lambda src: {n.n` - exit 0

```
(no output)
```
