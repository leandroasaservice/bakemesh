# Lineage graph checks

Build: `uv sync --all-packages --locked`; `task lint`
Run portal: `task up && uv run pytest meshportal/tests -v`
Plan: `.specs/features/lineage-graph/plan.md`

44 checks in 7 slices · 2 one-way doors · 0 open, of which 0 block

`Run portal` builds the mesh first, as `task test` does: the tests that read the real mesh's page
(`test_portal_page.py`, `test_portal_graph.py`, `test_mesh_examples.py`) need its warehouse. The tests of the
`domains` table and of the graph data's edge cases build a small mesh in `tmp_path`.

`test_portal_graph.py` (new) runs `graph.js` under Node, as embedded in the built page, through the `page` fixture
of `conftest.py`, the way `test_portal_script.py` runs `search.js`: `portal-graph` joins the fixture's scripts. The
panel's markup is built by a DOM-free function of the page's scripts, as `PortalFilters.renderCard` builds a card,
so its tests parse what it returns. What only a browser shows - Cytoscape drawing, pointer gestures, the wheel,
the canvas bubbles, widths, reduced motion, the network off - is a `walk`, done in headless Chrome over CDP as
discoverability's walk was, with the page opened by its `file://` URL and the network emulated offline.

This feature supersedes discoverability's C59 (the Mermaid source), C60 (the Mermaid-unavailable message) and C62
(the one pinned Mermaid script): their tests leave with the Mermaid code in the commit that removes it, and their
claims are now C1, C33 and C32 here. Discoverability's other card tests stay as they are (C39).

## Checks

### S1 - Products drawn inside their domain

**C1** - On the mesh after `task up`, `data.graph` holds 5 domain bubbles (`catalog`, `marketing`, `ordering`, `procurement`, `recommendations`), 11 product nodes (one per card key), 1 external-feed node (`catalog.supplier-feed v1.0.0`) and 18 edges, each with the source, target and input name of one `lineage` row; `catalog.products v2.0.0` -> `procurement.supply_risk v1.0.0` is 2 edges, `products` and `recipe_lines`. On a small mesh where two products read the same ACL contract, the graph holds 1 external-feed node with 2 edges out of it (AC 1, plan Changes underneath: readers)
Proof: run portal | test_portal_page.py::test_the_graph_data_has_a_bubble_per_domain_a_node_per_version_and_an_edge_per_lineage_edge PASSED
Proof: run portal | test_graph_data.py::test_two_readers_of_one_acl_upstream_share_one_external_feed_node PASSED

**C2** - Each of the 11 product nodes in `data.graph` belongs to its card's domain (`catalog.products v1.0.0` and `v2.0.0` to `catalog`), and the external-feed node to no domain, though its id starts with `catalog.` (AC 2)
Proof: run portal | test_portal_page.py::test_each_product_node_is_in_its_domain_and_the_external_feed_in_none PASSED

**C3** - Each of the 12 nodes carries its label, status and card key: a product reads its id without the domain prefix and `v<version>` (`catalog.products v2.0.0` reads `products v2.0.0`, key `catalog.products@2.0.0`, status `active`); the external feed reads `catalog.supplier-feed v1.0.0` and has no card key (AC 3)
Proof: run portal | test_portal_page.py::test_each_node_carries_its_short_label_status_and_card_key PASSED

**C4** - The page's colour tokens hold the 20 values of criterion 4 (hue and tint, light and dark, for slots 1 to 5); the domains take the slots in name order (`catalog` 1 ... `recommendations` 5) and on a mesh of six domains `a` to `f`, `f` takes slot 1; in both schemes the page's text colour on each tint is at least 4.5:1 (lowest 10.7:1) and each hue against the page surface (`--surface`: `#ffffff`, `#211d16`) at least 3:1 (lowest 3.6:1); switching between dark and light redraws the bubbles, dots and edges in that scheme's values (AC 4; switched by the page's Dark | Light switch since AD-015, by the system before)
Proof: run portal | test_portal_page.py::test_the_domain_colour_tokens_meet_wcag_contrast_in_both_schemes PASSED
Proof: run portal | test_portal_graph.py::test_domains_take_colour_slots_in_name_order_and_a_sixth_wraps_to_slot_1 PASSED
Proof: walk - open the page (dark), press Light, and see each bubble, dot and edge change to that scheme's hue and tint

**C5** - Each product dot is `16 + 6·√(its edges)` px in its domain's hue, over all 12 nodes: `marketing.campaign_audience` (6 edges) 30.7 px, the biggest; `ordering.customers` (1 edge) 22 px; `catalog.products v1.0.0` (deprecated) is hollow with a dashed rim; `catalog.supplier-feed v1.0.0` is a grey diamond; the legend names each of the 5 domains with its colour, `deprecated`, `external feed`, `context` and what a dot's size means (AC 5)
Proof: run portal | test_portal_graph.py::test_each_dot_is_sized_by_its_edge_count PASSED
Proof: run portal | test_portal_graph.py::test_deprecated_dots_are_hollow_and_dashed_and_the_external_feed_a_grey_diamond PASSED
Proof: run portal | test_portal_page.py::test_the_legend_names_each_domain_deprecated_external_feed_context_and_dot_size PASSED
Proof: walk - open the page and see the deprecated `products v1.0.0` hollow and dashed, the feed a grey diamond, `campaign_audience` the biggest dot, and the legend

**C6** - With an empty search the graph shows all 5 bubbles, 12 nodes and 18 edges, and no edge carries a label; an edge shows its input name only while it is lit (AC 6)
Proof: run portal | test_portal_graph.py::test_an_empty_search_shows_every_bubble_node_and_edge PASSED
Proof: run portal | test_portal_graph.py::test_an_edge_is_labelled_only_while_lit PASSED
Proof: walk - open the page with an empty search, count 5 bubbles, 12 dots and 18 edges with no edge label; select `catalog.products v2.0.0` and see `products` and `recipe_lines` on its lit edges

**C7** - A node's depth is the longest path to it from a node that reads nothing (`marketing.franchise_campaign_summary` 4, `procurement.supply_risk` 3, `catalog.products v1.0.0` 0); each bubble and the external feed sit in the row of the floor of their nodes' mean depth, groups in a row side by side in name order, products in a bubble by depth then label, empty rows closed up: after `task up` with an empty search, row 1 `catalog.supplier-feed` then `ordering`, row 2 `catalog` then `recommendations`, row 3 `marketing` (depths 3 and 4, mean 3.5) then `procurement`; with Domain `procurement`, rows `ordering`, `catalog`, `procurement` (AC 27)
Proof: run portal | test_portal_graph.py::test_depth_is_the_longest_path_from_a_node_that_reads_nothing PASSED
Proof: run portal | test_portal_graph.py::test_row_places_on_the_mesh_put_marketing_in_row_3_beside_procurement PASSED
Proof: run portal | test_portal_graph.py::test_row_places_close_up_the_rows_the_procurement_filter_empties PASSED

**C8** - After the forces settle from the row places with no jitter, on the mesh with an empty search: 0 points of a 7-unit grid lie inside two domains' bubbles; every dot sits at least 70 and at most 150 units from the nearest dot of its domain; the mean height of the depth-0 nodes is above that of the depth-3-and-more nodes; settling twice gives the same positions (AC 30, door 1)
Proof: run portal | test_portal_graph.py::test_settled_bubbles_do_not_overlap_and_dots_keep_70_to_150_from_their_domain PASSED
Proof: run portal | test_portal_graph.py::test_settled_depth_0_nodes_sit_above_depth_3_and_more PASSED
Proof: run portal | test_portal_graph.py::test_settling_from_the_row_places_is_deterministic PASSED

**C9** - A domain's bubble is where `Σ own (1 - d²/R²)²` with `R = 120 + radius`, minus 1.4 times the same over other domains' shown dots with `R = 70 + radius`, passes 0.75: the field at a fixed set of points equals that sum; two dots of one domain 150 units apart make one bubble (their midpoint is inside), 300 apart two (it is outside); on the settled mesh every shown dot lies inside its own bubble and inside no other; the page fills each bubble with its tint, edges it in its hue, names the domain above it, and the bubble follows its dots as they move (AC 38, AC 2, door 1)
Proof: run portal | test_portal_graph.py::test_the_field_is_the_sum_criterion_38_gives PASSED
Proof: run portal | test_portal_graph.py::test_two_dots_150_apart_make_one_bubble_and_300_apart_two PASSED
Proof: run portal | test_portal_graph.py::test_every_settled_dot_is_inside_its_own_bubble_and_no_other PASSED
Proof: walk - see each bubble tinted, edged in its hue and named above; drag `ordering.customers` out and back and see the `ordering` bubble stretch after it

**C10** - Holding `catalog.ingredients` 200 units to the right of its place while the forces run moves its neighbours to the right and nothing else stays fixed after release; moving the `procurement` bubble moves each of its products by the same offset and leaves no point inside two bubbles after settling; in the page, dragging a product or the feed follows the pointer and pulls its neighbours, dragging a bubble moves its products as one, nothing stays pinned on release, and a press on a product with no movement selects it (AC 28)
Proof: run portal | test_portal_graph.py::test_a_held_node_pulls_its_neighbours_and_nothing_stays_pinned_after_release PASSED
Proof: run portal | test_portal_graph.py::test_moving_a_bubble_moves_its_products_as_one_and_the_others_give_way PASSED
Proof: walk - drag `catalog.ingredients`, see its neighbours follow and drift back on release; drag the `procurement` bubble and see its products move as one and `catalog` give way; press `ordering.customers` without moving and see it selected

**C11** - When the shown nodes change, a node that stays shown keeps its current position and a newly shown node starts at its row place; `Reset layout` puts every shown node back at its row place before the forces run again; changing the search while the forces still move keeps the shown nodes where they are (AC 29)
Proof: run portal | test_portal_graph.py::test_a_node_that_stays_shown_keeps_its_place_and_a_new_one_starts_at_its_row_place PASSED
Proof: run portal | test_portal_graph.py::test_reset_layout_returns_every_shown_node_to_its_row_place PASSED
Proof: walk - drag `ordering.customers` aside, type `email`, see it stay where it was; press `Reset layout` and see the nodes return to rows and settle

**C12** - The neighbourhood of `catalog.ingredients v1.0.0` is it, `catalog.supplier-feed`, `catalog.products v2.0.0`, `procurement.supply_risk` and 3 edges; resting the pointer on it while nothing is selected brings those out in their colours and fades the rest, moving off brings the rest back, and while a node is selected hovering changes nothing (AC 31)
Proof: run portal | test_portal_graph.py::test_the_neighbourhood_of_ingredients_is_4_nodes_and_3_edges PASSED
Proof: walk - rest the pointer on `ingredients` and see 4 dots and 3 edges stand out; move off and see all at full strength; select `ordering.customers`, hover `ingredients`, see nothing change

### S2 - The graph follows the search and the filters

**C13** - The graph's matches are exactly the keys the page's search and filters keep, and its context is each node a match reads directly or that reads a match directly: `email` shows `marketing.campaign_audience` and `ordering.customers` with context `ordering.franchises`, `ordering.transactions`, `recommendations.next_cookie`, `catalog.products v2.0.0`, `marketing.franchise_campaign_summary` (7 nodes); Domain `procurement` shows `procurement.supply_risk` with context `catalog.ingredients`, `catalog.products v2.0.0`, `ordering.transactions` (4 nodes); Domain `catalog` shows the external feed as context; table-driven over each Domain (5), Status `active` and `deprecated`, `Contains PII` and `Incomplete documentation`, the matches equal `PortalFilters.apply`'s keys; in the page, typing `email` re-draws the graph to those 7 (AC 7)
Proof: run portal | test_portal_graph.py::test_email_shows_its_2_matches_and_5_context_nodes PASSED
Proof: run portal | test_portal_graph.py::test_domain_procurement_shows_supply_risk_and_3_context_nodes PASSED
Proof: run portal | test_portal_graph.py::test_domain_catalog_shows_the_external_feed_as_context PASSED
Proof: run portal | test_portal_graph.py::test_every_filter_leaves_the_graph_the_matches_the_cards_keep PASSED
Proof: walk - type `email` and see 7 dots; clear it, pick Domain `procurement` and see 4

**C14** - An edge shows only when one of its ends is a match: `email` shows 6 edges (the 5 into `marketing.campaign_audience` and the 1 out of it) and hides `ordering.transactions` -> `recommendations.next_cookie`; Domain `procurement` shows 4 (`ingredients`, `products`, `recipe_lines`, `transactions`) (AC 8)
Proof: run portal | test_portal_graph.py::test_email_shows_6_edges_and_hides_the_edge_between_two_context_nodes PASSED
Proof: run portal | test_portal_graph.py::test_domain_procurement_shows_its_4_edges PASSED

**C15** - A bubble shows only while it holds a shown node: Domain `procurement` shows `procurement`, `catalog`, `ordering`, not `marketing` or `recommendations` (AC 9)
Proof: run portal | test_portal_graph.py::test_domain_procurement_shows_3_bubbles PASSED

**C16** - Context nodes are marked context in what `graph.js` returns, and the page draws them faded beside the matches (AC 10)
Proof: run portal | test_portal_graph.py::test_context_nodes_are_marked_apart_from_matches PASSED
Proof: walk - type `email` and see the 5 context dots faded beside the 2 matches

**C17** - When the shown nodes change the graph lays out again and fits them in view, animated; with `prefers-reduced-motion: reduce` it moves them without animation (AC 11)
Proof: walk - type `email` and see the 7 dots re-laid out to fill the view; with reduced motion emulated, pick Domain `procurement` and see the nodes jump to place with no frames between

**C18** - With no product matching (`zzzz`) the graph shows no node, the graph area says `No product matches.`, and clearing the search and filters brings back 12 nodes and 18 edges (AC 12)
Proof: run portal | test_portal_graph.py::test_no_match_shows_no_node PASSED
Proof: walk - type `zzzz`, see `No product matches.` in the graph area; clear and see the whole graph

### S3 - Select a product to learn about it

**C19** - Selecting a node lights its full chain, both ways, and the edges into a node of its upstream side or out of a node of its downstream side: `catalog.products v2.0.0` lights 6 nodes (itself, `catalog.ingredients`, `catalog.supplier-feed`, `marketing.campaign_audience`, `marketing.franchise_campaign_summary`, `procurement.supply_risk`) and 6 edges, leaving `catalog.ingredients` -> `procurement.supply_risk` and `ordering.franchises` -> `marketing.franchise_campaign_summary` faded; `ordering.customers v1.0.0` lights 3 nodes and 2 edges; for each of the 12 nodes the chain equals the transitive closure computed from the `lineage` table; in the page a click and a touch tap each select (AC 13)
Proof: run portal | test_portal_graph.py::test_the_chain_of_products_v2_is_6_nodes_and_6_edges PASSED
Proof: run portal | test_portal_graph.py::test_the_chain_of_customers_is_3_nodes_and_2_edges PASSED
Proof: run portal | test_portal_graph.py::test_every_chain_equals_the_closure_of_the_lineage_table PASSED
Proof: walk - click `products v2.0.0` and see 6 dots and 6 edges lit and the rest faded; tap `customers` with touch emulated and see its 3 dots lit

**C20** - With part of the graph hidden, a selection lights the shown members of its chain worked out on the whole lineage: with Domain `procurement`, selecting `catalog.products v2.0.0` lights it, `catalog.ingredients` (whose edge into it is hidden) and `procurement.supply_risk` with the 2 edges `products` and `recipe_lines`; `ordering.transactions` and `catalog.ingredients` -> `procurement.supply_risk` fade (AC 14)
Proof: run portal | test_portal_graph.py::test_a_selection_under_a_filter_lights_the_shown_part_of_the_whole_chain PASSED

**C21** - The product panel, for each of the 11 products, shows its name, id, version, status, domain, owners, purpose, each port's freshness as its card shows it, its Reads, its Read by, and `Open card` linking `#<id>@<version>`; in the page, clicking `products v2.0.0` opens it and `Open card` goes to the card (AC 15)
Proof: run portal | test_portal_graph.py::test_the_product_panel_gives_each_products_facts_and_open_card PASSED
Proof: walk - click `products v2.0.0`, read the panel, press `Open card` and land on `#catalog.products@2.0.0`

**C22** - A Reads or Read by entry selects its product when the graph shows it and links to `#<id>@<version>` when it does not; the external feed's entry is plain text `catalog.supplier-feed v1.0.0 (external feed)`: with Domain `procurement`, `catalog.products v2.0.0`'s Read by `procurement.supply_risk` selects and `marketing.campaign_audience` links to `#marketing.campaign_audience@1.0.0`; `catalog.ingredients`'s Reads entry for the feed has no link and no select (AC 16)
Proof: run portal | test_portal_graph.py::test_panel_entries_select_shown_products_link_hidden_ones_and_leave_the_feed_as_text PASSED
Proof: walk - with Domain `procurement`, select `products v2.0.0`, use `supply_risk` in Read by and see it selected; go back, use `campaign_audience` and land on its card

**C23** - Selecting the external feed shows a panel with `catalog.supplier-feed`, `1.0.0`, `external feed` and Read by `catalog.ingredients v1.0.0`, and lights 6 nodes (it, `catalog.ingredients`, `catalog.products v2.0.0`, `procurement.supply_risk`, `marketing.campaign_audience`, `marketing.franchise_campaign_summary`) and 7 edges (AC 17)
Proof: run portal | test_portal_graph.py::test_the_external_feed_panel_and_its_chain_of_6_nodes_and_7_edges PASSED
Proof: walk - click the grey diamond and see its panel and 6 dots lit

**C24** - Clicking the empty graph, pressing Escape and pressing the panel's `Close` each clear the selection, close the panel and bring every shown node and edge back to full strength (AC 18)
Proof: walk - select `products v2.0.0` and clear it by each of the three ways in turn, each time seeing the panel close and nothing faded

**C25** - When a search or filter hides the selected node the selection clears and the panel closes (AC 19)
Proof: run portal | test_portal_graph.py::test_a_selection_the_filters_hide_is_cleared PASSED
Proof: walk - select `ordering.customers`, pick Domain `procurement`, and see the panel close with nothing lit

### S3b - Select a domain to learn about it

**C26** - `build` writes `domains` as `CREATE TABLE domains (domain TEXT NOT NULL PRIMARY KEY, readme TEXT, description TEXT)` with one row per domain that holds an output contract (none for a folder with a README and only an ACL contract, or none), every `products.domain` having a row; `description` is the README's first paragraph after its title with lines joined by single spaces and Markdown as written, `readme` the path from the mesh root; on the mesh: 5 rows, `catalog`'s `readme` `catalog/README.md` and its description starting `Catalog owns two things: what Bakehouse can buy and what it sells.` and ending before `This page covers the domain.`; a paragraph wrapped mid-sentence reads as one line with no newline (AC 33, door 2)
Proof: run portal | test_index.py::test_the_domains_table_has_the_door_2_shape_and_a_row_per_domain_with_an_output_contract PASSED
Proof: run portal | test_index.py::test_a_wrapped_readme_paragraph_is_one_line_with_markdown_as_written PASSED
Proof: run portal | test_mesh_examples.py::test_the_domains_table_on_the_mesh_has_5_rows_and_catalogs_first_paragraph PASSED

**C27** - A domain with no `README.md`, and one whose README has a title and no paragraph after it, gets NULL `readme`/`description` as missing, `build` exits 0, and the domain panel says `No README for this domain.` (AC 34)
Proof: run portal | test_build.py::test_a_domain_without_a_readme_or_a_paragraph_builds_with_nulls[no-readme] PASSED
Proof: run portal | test_build.py::test_a_domain_without_a_readme_or_a_paragraph_builds_with_nulls[title-only] PASSED
Proof: run portal | test_portal_graph.py::test_a_domain_without_a_description_says_no_readme PASSED

**C28** - A second `build` replaces `domains` whole: 5 rows after two builds, a README edited between builds shows its new paragraph, and a domain whose output contracts were deleted between builds has no row; `task discover` still prints `discovery: 11 contracts, 14 ports, 83 columns, 18 lineage edges -> discovery/` (AC 33, plan Changes underneath: stored data)
Proof: run portal | test_build.py::test_a_second_build_replaces_the_domains_rows PASSED
Proof: run portal | test_mesh_examples.py::test_build_on_the_mesh_prints_the_counts_and_writes_18_edges PASSED

**C29** - Selecting the `procurement` domain lights its bubble, `procurement.supply_risk`, its 4 edges and `catalog.ingredients`, `catalog.products v2.0.0`, `ordering.transactions`, and fades the rest; in the page a click on the bubble away from its products selects it (AC 35)
Proof: run portal | test_portal_graph.py::test_selecting_procurement_lights_its_product_4_edges_and_their_other_ends PASSED
Proof: walk - click inside the `procurement` bubble away from its dot and see the lit set

**C30** - The domain panel shows the domain's name, description, a link to its README, its owner teams, its products, the domains and external feeds it reads from, the domains that read it, and how many of its ports are fresh at build: `catalog` has products `ingredients`, `products v1.0.0`, `products v2.0.0`, reads from `catalog.supplier-feed (external feed)`, read by `marketing`, `procurement`, `recommendations`, owners `catalog-team`; `marketing` reads from `catalog`, `ordering`, `recommendations` and is read by nobody; the README link is relative and resolves to `catalog/README.md`; using a product or domain entry selects it (AC 36)
Proof: run portal | test_portal_graph.py::test_the_catalog_domain_panel PASSED
Proof: run portal | test_portal_graph.py::test_the_marketing_domain_panel_is_read_by_nobody PASSED
Proof: walk - select `catalog`, use `marketing` under Read by and see `marketing` selected; use `campaign_audience` in its products and see that product selected

**C31** - Dragging a bubble does not select it; pressing a bubble away from its products with no movement selects the domain (AC 37)
Proof: walk - drag the `ordering` bubble and see no panel open; press it without moving and see the `ordering` panel

### S4 - The page around it

**C32** - The page has no `src` or `href` starting `http:`, `https:` or `//`, no `mermaid` in any case, and no `fetch`, `XMLHttpRequest`, `WebSocket` or `import(` in its own scripts; its `<script id="portal-cytoscape">` holds exactly the bytes of `meshportal/src/meshportal/portal/cytoscape.min.js` (373,734 bytes), which are the bytes cdnjs serves for Cytoscape.js 3.30.4; the graph's elements have no `parent` and the page embeds no script but `portal-data`, `portal-unicode61`, `portal-search`, `portal-filters`, `portal-graph`, `portal-ui` and `portal-cytoscape` (AC 20, door 1)
Proof: run portal | test_portal_page.py::test_the_page_loads_nothing_from_the_network_and_inlines_the_vendored_cytoscape PASSED
Proof: `curl -fsS https://cdnjs.cloudflare.com/ajax/libs/cytoscape/3.30.4/cytoscape.min.js | cmp - meshportal/src/meshportal/portal/cytoscape.min.js`

**C33** - Opened by its `file://` URL with the network off, the page draws the graph and S1 to S3 hold as walked; when drawing throws (the page with `portal-cytoscape` emptied), the graph area shows `The lineage graph could not be drawn; each card's Reads and Read by list the same links.` and searching `email` still lists the 2 cards (AC 21)
Proof: run portal | test_portal_page.py::test_the_page_says_the_graph_could_not_be_drawn_when_drawing_throws PASSED
Proof: walk - with the network emulated offline, open `discovery/index.html` and do every S1 to S3 walk; open a copy with `portal-cytoscape` emptied, see the message and search `email`

**C34** - `meshportal/README.md` describes the domain bubbles, the graph shrinking to the search and filters, selecting a product or a domain and its panel, the `domains` table in its index table list, and Cytoscape.js inlined so the graph needs no network, and no longer says the graph needs internet access or names Mermaid; `.specs/STATE.md` holds AD-014 superseding AD-012 in part, and AD-012's status says so (AC 22)
Proof: `r=meshportal/README.md; for t in bubble Cytoscape.js domains panel; do grep -q "$t" $r || exit 1; done; ! grep -qi "mermaid" $r && ! grep -qi "internet access" $r && sed -n '/^### AD-014/,/^## /p' .specs/STATE.md | grep -q "supersedes AD-012 in part" && sed -n '/^### AD-012/,/^### AD-013/p' .specs/STATE.md | grep -q "superseded in part by AD-014"`

**C35** - At 390 px wide `document.documentElement.scrollWidth` ≤ 390, the panel sits below the graph and `−`, `+`, `Fit`, `Reset layout` and `Close` are on screen and usable; at 1280 px the panel sits beside the graph (AC 23)
Proof: walk - at 390 px select `products v2.0.0`, check `scrollWidth` ≤ 390, see the panel below the graph and press each control; at 1280 px see the panel beside it

**C36** - Over the graph the mouse wheel scrolls the page and leaves the zoom as it was; Ctrl or Cmd with the wheel, and a pinch, zoom keeping the point under the pointer still; `−` and `+` zoom, `Fit` fits the shown nodes, dragging the background pans (AC 24)
Proof: walk - wheel over the graph and see `scrollY` change and the zoom not; Ctrl+wheel and a synthesized pinch over `customers` and see it stay under the pointer; press `−`, `+`, `Fit`; drag the background and see the graph pan

**C37** - The product panel, the domain panel and the legend draw `<img src=x onerror="alert(1)"> & "q"` given as a name, purpose, owner, domain name and domain description as that text, with no `img` element (AC 25)
Proof: run portal | test_portal_graph.py::test_the_panels_and_legend_escape_every_value_they_draw PASSED

**C38** - The page's headings use `"Iowan Old Style", "Palatino Linotype", Palatino, "Book Antiqua", Georgia, serif` with no `@font-face` or `url(`; it keeps the background `#fbf8f3` / `#17140f` and accent `#8a4b12` / `#e8b074`; every colour literal in its style and own scripts is one of the 20 in `style.css` at `bcc97d2` or the 20 of criterion 4; the page shows a striped crust-and-cream awning with a scalloped edge across the top, each card a recipe card topped with its domain's hue, status and owners as price-tag labels, and the graph on a baking-paper dot grid, in light and dark (AC 26)
Proof: run portal | test_portal_page.py::test_the_bakery_look_uses_the_system_serif_and_adds_only_the_five_domain_colours PASSED
Proof: walk - in light and dark, see the awning and its scalloped edge, the serif headings, the recipe cards topped in their domain's hue, the price-tag status and owners, and the dot grid behind the graph

**C39** - Every card test of discoverability (C47 to C58) is unchanged from `bcc97d2` and passes: the 9 card tests of `test_portal_page.py` and all of `test_portal_script.py` (AC 32)
Proof: `uv run python -c "import ast, subprocess; f = 'meshportal/tests/test_portal_page.py'; tests = lambda src: {n.name: ast.unparse(n) for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_')}; old = tests(subprocess.run(['git', 'show', 'bcc97d2:' + f], capture_output=True, text=True, check=True).stdout); new = tests(open(f).read()); gone = {'test_the_lineage_graph_source_has_a_node_per_version_and_an_edge_per_lineage_edge', 'test_the_page_loads_only_the_pinned_mermaid_script'}; changed = [n for n in old if n not in gone and old[n] != new.get(n)]; assert not changed, changed" && git diff --exit-code bcc97d2 -- meshportal/tests/test_portal_script.py`
Proof: run portal | test_portal_page.py::test_the_page_has_one_card_per_version_grouped_by_domain_with_its_anchor PASSED
Proof: run portal | test_portal_page.py::test_each_card_holds_the_show_facts PASSED
Proof: run portal | test_portal_page.py::test_the_documentation_line_marks_each_optional_field_in_the_page PASSED
Proof: run portal | test_portal_page.py::test_each_card_holds_the_card_sections_with_copy_controls PASSED
Proof: run portal | test_portal_page.py::test_a_port_without_runs_says_no_runs_yet_and_an_unreadable_one_says_unknown PASSED
Proof: run portal | test_portal_page.py::test_the_page_escapes_every_value_it_draws PASSED
Proof: run portal | test_portal_page.py::test_readme_and_contract_links_are_relative_and_resolve PASSED
Proof: run portal | test_portal_page.py::test_reads_and_read_by_entries_link_to_existing_cards PASSED
Proof: run portal | test_portal_page.py::test_the_page_states_its_build_time_count_and_freshness_at_build PASSED
Proof: run portal | test_portal_script.py::test_the_page_ranks_each_fixed_search_as_search_does PASSED
Proof: run portal | test_portal_script.py::test_an_empty_search_returns_every_card_grouped_by_domain PASSED
Proof: run portal | test_portal_script.py::test_domain_and_status_filters_keep_only_matching_cards_in_rank_order PASSED
Proof: run portal | test_portal_script.py::test_the_address_round_trips_a_search_and_leaves_card_anchors_alone PASSED
Proof: walk - repeat discoverability's walks C47, C49 to C57 on the new page

### S5 - Found by the Verifier

**C40** - A node a filter hid and shows again starts at its row place: empty search, settled, then Domain `procurement`, then an empty search again puts `ordering.customers` at its row place (-40, 0), not its old settled place, and every node hidden in between back at its row place, while `procurement.supply_risk` and its 3 context nodes keep theirs (AC 29)
Proof: run portal | test_portal_graph.py::test_a_node_shown_again_after_a_filter_hid_it_starts_at_its_row_place PASSED

**C41** - A press on a domain bubble that wanders 3 px with a mouse, or 6 px with a touch, before release selects the domain and leaves its products where they were; a press moves the bubble only past 4 px with a mouse, 8 px with a touch, as Cytoscape allows a press on a node (AC 35, AC 37)
Proof: walk - press the `procurement` bubble, move 3 px with the mouse and release, and see the `procurement` panel with `supply_risk` unmoved; do the same with a touch that moves 6 px

**C42** - The README's first paragraph after the title skips what comes before it: a subheading, a list with a wrapped item, fenced code, a title underlined with `=`, and a UTF-8 BOM each give `Catalog sells cookies.` (AC 33, door 2)
Proof: run portal | test_index.py::test_the_first_paragraph_skips_what_comes_before_it[subheading] PASSED
Proof: run portal | test_index.py::test_the_first_paragraph_skips_what_comes_before_it[list] PASSED
Proof: run portal | test_index.py::test_the_first_paragraph_skips_what_comes_before_it[fence] PASSED
Proof: run portal | test_index.py::test_the_first_paragraph_skips_what_comes_before_it[setext] PASSED
Proof: run portal | test_index.py::test_the_first_paragraph_skips_what_comes_before_it[bom] PASSED

**C43** - Moving the `catalog` bubble by (90, -60) moves each of its 3 products by exactly that offset and nothing else, and after the forces settle no point lies inside two bubbles (AC 28)
Proof: run portal | test_portal_graph.py::test_moving_the_catalog_bubble_moves_its_3_products_by_one_offset PASSED

### S6 - The name and the colour scheme (AD-015)

**C44** - The page's title and heading read `bakemesh portal`; it opens dark (`data-theme="dark"`, `Dark` pressed, `--bg` `#17140f`) whatever the system's setting; pressing `Light` switches the page, dots and bubbles to the light values and stores `light` under `bakemesh-portal-theme`, so the page reopens light; with storage blocked it opens dark and still switches (AD-015)
Proof: run portal | test_portal_page.py::test_the_page_is_named_bakemesh_portal_and_opens_dark_with_a_light_switch PASSED
Proof: walk - with the system set to light, open the page and see it dark; press Light and see the page, dots and bubbles light; reopen and see it light

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| one-way doors (2) | door 1 C32, C8, C9 · door 2 C26 | - |
| stored shape: `domains`, 3 columns and 1 relation (4) | `domain` PK C26 · `readme` C26, C27 · `description` C26, C27 · `products.domain` -> `domains` C26 | - |
| `data.graph` members, AC 1 (4 kinds) | bubble C1 · product node C1 · external-feed node C1 (shared by two readers C1) · edge C1 | - |
| node fields, AC 3 (3) | label C3 · status C3 · card key C3 | - |
| colour slots, AC 4 (6) | `catalog` C4 · `marketing` C4 · `ordering` C4 · `procurement` C4 · `recommendations` C4 · sixth wraps C4 | - |
| colour schemes (2) | light C4, C38 · dark C4, C38 | - |
| dot kinds, AC 5 (3) | product C5 · deprecated C5 · external feed C5 | - |
| legend entries, AC 5 (5 kinds) | each domain C5 · `deprecated` C5 · `external feed` C5 · `context` C5 · dot size C5 | - |
| row place rule, AC 27 (3 examples) | mesh rows C7 · strong case `marketing` C7 · Domain `procurement` C7 | - |
| re-showing, AC 29 (3 cases) | stays shown C11, C40 · never shown C11 · hidden then shown C40 | - |
| README forms, AC 33-34 (8) | paragraph C26 · wrapped C26 · no README C27 · title only C27 · subheading C42 · list C42 · fence C42 · setext and BOM C42 | - |
| settled layout, AC 30 (4 bounds) | no overlap C8 · ≥ 70 C8 · ≤ 150 C8 · depth 0 above depth 3+ C8 | - |
| field outline, AC 38 (4) | the sum C9 · 150 apart one C9 · 300 apart two C9 · own and no other C9 | - |
| graph inputs, AC 7 (6) | search box C13 · Domain ×5 C13 · Status ×2 C13 · `Contains PII` C13 · `Incomplete documentation` C13 · empty C6 | - |
| shown-set examples, AC 7-9, 12 (5) | `email` C13, C14 · Domain `procurement` C13, C14, C15 · Domain `catalog` C13 · `zzzz` C18 · empty C6 | - |
| selection kinds (3) | product C19, C21 · external feed C23 · domain C29, C30 | - |
| chain examples, AC 13-14 (5) | `products v2.0.0` C19 · strong case C19 · `customers` C19 · all 12 by closure C19 · under a filter C20 | - |
| panel entry kinds, AC 16 and 36 (5) | shown product selects C22 · hidden product links C22 · external feed text C22 · domain panel product C30 · domain panel domain C30 | - |
| clearing a selection, AC 18-19 (4) | empty graph C24 · Escape C24 · `Close` C24 · hidden by a filter C25 | - |
| graph gestures (17) | click C19 · tap C19 · hover C12 · drag product C10 · drag bubble C10, C31 · press product C10 · press bubble C31, C41 · click bubble C29 · click empty C24 · Escape C24 · `Close` C24 · panel entry C22, C30 · `Open card` C21 · `Reset layout` C11 · wheel, Ctrl/Cmd+wheel, pinch C36 · `−`, `+`, `Fit` C36 · background pan C36 | - |
| page conditions (6) | offline `file://` C33 · drawing throws C33 · 390 px C35 · 1280 px C35 · reduced motion C17 · light and dark C4, C38 | - |
| plan Changes underneath: readers (4) | `data.graph` object C1 · discoverability checks 59, 60, 62 superseded by C1, C33, C32 · card tests C39 · README and AD-012 C34 | - |
| docs, AC 22 (2) | meshportal README C34 · AD-014 C34 | - |

- C13 to C20, C23, C29 run `graph.js` as embedded in the built page under Node, on the real mesh's `data`; the walk shows `ui.js` draws what it returns
- C1 to C3 read the built page's `data.graph`; C26 and C27 build a small mesh
- No other check claims more than the cases its proof exercises

## Swept

- validation: C26, C27, C37
- failure modes: C33, C27
- idempotency: C28, C8 (settling is deterministic), C11 (`Reset layout`)
- authorization: n/a - a local page with no users; existing - discoverability check 45 (`test_the_index_and_page_hold_no_domain_table_values`) still holds with READMEs in the index
- concurrency: C11 - the search changing while the forces still move
- data lifecycle: C28
- dependency failure: C33 (Cytoscape throws, or the network is off); C32 (no network dependency left)
- state transitions: C24, C25 (selection cleared), C12 (hover only while nothing is selected), C10, C31 (drag versus press)
- observability: n/a - the page logs nothing and has no metrics; `task discover`'s summary line is unchanged (C28)

## Handoff

- **Settled mid-build:** checks phase, 2026-11-01: criterion 37 was cut off in the approved plan ("a press with no movement SHALL"); it ends "still select the domain (criterion 35)" - user: "…still select the domain (Recommended)". Written into plan.md criterion 37; after the gate, 2026-11-01: the portal renamed `bakemesh portal`, opening dark with a Dark | Light switch (AD-015, C44; C4 reworded) - user: "can we change \"mesh portal\" to \"bakemesh portal\", and also giving an option to a light mode, but defaults to dark mode?"; build, 2026-11-01: C4 named the page background (`#fbf8f3`, `#17140f`, lowest 3.44:1) as "the page surface", against the plan's 3.6:1, which is the hues against `--surface` (`#ffffff`, `#211d16`), the graph's background; C4 corrected - user: "Correct C4 to --surface (Recommended)"
- **Dispatched:** Verifier (fresh Opus sub-agent) - at the commit that records this line, the child of `017b7d3`; `proofs.md` 100 pass 0 fail at `017b7d3`. No screens sub-agent: no criterion cites a capture; returned FAIL with 5 findings (`verification.md`), all closed by `e5056eb` with C40 to C43 appended (`ed63652`) and C33's test rewritten
- **Boundary:** C1-C39 built and green at `e664b05`: `Run portal` 158 passed, `task lint` 0, C32's cdnjs `cmp` and C39's freeze proof exit 0, `tests/test_mesh.py` 32 passed
- **Abandoned:** none. The build changed one thing the sample did: two groups kept apart took the push once per dot, so the graph drifted on every reheat (`e664b05`)
- **Walked:** after AD-015, 63 of 63 steps: with the system set to light the page opened dark, `bakemesh portal` in the title and heading, `Dark` pressed; `Light` switched the page, dots and bubbles to the light values and the page reopened light (C44, C4); the rest of the walk ran in light. Repeated after the Verifier's fixes at `e5056eb`: 62 of 62 steps, C41's jittery bubble presses among them. First walk: 2026-11-01 at `e664b05`, headless Chrome over CDP (scratch script, 60 of 60 steps passed), `discovery/index.html` opened by its `file://` URL with the network emulated offline and no request leaving the page (C33). C6: empty search, 12 dots, 18 edges, no edge label; selecting `products v2.0.0` showed `products`, `recipe_lines` and its other input names on its 6 lit edges. C5: `products v1.0.0` hollow and dashed, the feed a grey diamond, `campaign_audience` the biggest dot, the legend. C9: each of the 5 bubbles painted in its tint, named above; dragging `ordering` stretched its bubble after it. C4, C38: light and dark (emulated `prefers-color-scheme`) redrew dots and bubbles in each scheme's values; awning with scallops, serif headings, recipe cards topped in the domain hue, price-tag status and owner line, dot grid. C12: hovering `ingredients` brought out 4 dots and 3 edges; off, all back; while `customers` was selected, hovering changed nothing. C19: click `products v2.0.0`, 6 dots and 6 edges lit; a touch tap on `customers` lit 3. C21: the panel, then `Open card` landed on `#catalog.products@2.0.0` under the bar. C24: background, Escape and Close each cleared it. C23: the feed's panel, 6 dots lit. C13, C16, C17: `email` re-laid out to 7 dots, 5 faded, all in view; Domain `procurement`, 4. C22: with Domain `procurement`, `supply_risk` in Read by selected it; `campaign_audience` went to its card. C25: `customers` selected, Domain `procurement` closed the panel. C18: `zzzz`, `No product matches.` in the graph area; clear brought back 12 and 18. C29: a press in the `procurement` bubble away from its dot selected the domain, 4 dots lit. C30: the `catalog` panel; `marketing` under Read by and then `campaign_audience` in its products each selected. C31: dragging `ordering` opened no panel; a still press opened it. C10: dragging `ingredients` 150 px, its neighbours followed within 2 s and it drifted back on release; dragging `procurement` moved `supply_risk` with it and `catalog` gave way; a still press on `customers` selected it. C11: typing `email` left a dragged `customers` exactly where it was; `Reset layout` put the nodes back on their rows. C36: plain wheel scrolled the page, zoom unchanged; Ctrl+wheel and a synthesized pinch zoomed with `customers` under the pointer; Cmd+wheel zoomed; −, +, Fit; a background drag panned 60, 30. C17: with reduced motion, Domain `procurement` placed the nodes with no frame between. C35: at 390 px `scrollWidth` 375, panel below the graph, −, +, Fit, Reset layout and Close each pressed; at 1280 px the panel beside it. C33: a copy with `portal-cytoscape` emptied showed the could-not-be-drawn message and `email` listed 2 cards. C39: discoverability's C47, C49 to C57 repeated: anchor, `customer` first with matched fields and `#q=customer`, `#q=menu`, catalog + deprecated, PII 3, incomplete none, `#q=email` 2, `/`, Copy put the query on the clipboard, `zzzz` and clear, Reads `customers` to its card. A user reaches every state from `task portal` or by opening `discovery/index.html`
