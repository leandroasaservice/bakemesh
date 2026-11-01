# Discoverability checks

Build: `uv sync --all-packages --locked`; `task lint`
Run meshkit: `uv run pytest meshkit/tests -v`
Run portal: `task up && uv run pytest meshportal/tests -v`
Run mesh: `uv run pytest tests/test_mesh.py -v`
Plan: `.specs/features/discoverability/plan.md`

69 checks in 7 slices · 6 one-way doors · 0 open, of which 0 block

`Run portal` builds the mesh first, as `task test` does: the tests under `meshportal/tests` that read
the real mesh (`test_mesh_examples.py`, `test_portal_page.py`, `test_portal_script.py`) need its
warehouse. Every other `meshportal` test builds its own small mesh in `tmp_path`. The CLI tests run
`python -m meshportal` as a subprocess, so they go through the same entry point as the `task`
wrappers. The exit codes 0, 1 and 2 are `python -m meshportal`'s. The `task` wrappers exit 201 on
any failure (plan, Assumptions).

## Checks

### S1 - Every product says what it is for

**C1** - `policies.enforce` refuses an output contract with no `description`, with `description: {usage: "…"}` only, or with `purpose: "   "`, raising `broke governance policy` whose detail names the contract file and `description.purpose`; `purpose: "One row per sale."` is accepted (AC 1, door 2)
Proof: run meshkit | test_policies.py::test_mk37_refuses_an_output_contract_without_a_non_blank_purpose[no-description] PASSED
Proof: run meshkit | test_policies.py::test_mk37_refuses_an_output_contract_without_a_non_blank_purpose[usage-only] PASSED
Proof: run meshkit | test_policies.py::test_mk37_refuses_an_output_contract_without_a_non_blank_purpose[blank-purpose] PASSED
Proof: run meshkit | test_policies.py::test_mk37_accepts_a_one_sentence_purpose PASSED

**C2** - A contract that breaks MK-37 and MK-22 at once raises one `GuaranteeBroken` whose detail names both violations (AC 2)
Proof: run meshkit | test_policies.py::test_enforce_reports_mk37_with_an_earlier_policy_in_one_message PASSED

**C3** - An ACL contract (`type: local`, `format: csv`) with no `description` and properties with no `description` passes `policies.enforce` (AC 3)
Proof: run meshkit | test_policies.py::test_enforce_does_not_apply_mk37_or_mk38_to_acl_contracts PASSED

**C4** - `policies.enforce` refuses an output property whose `description` is missing, `""` or `"  "`, naming the contract file and `<object>.<property>` (`customers.customer_id` for the missing case); three undescribed properties are all named in one message; a contract whose properties are all described is accepted (AC 4, door 2)
Proof: run meshkit | test_policies.py::test_mk38_refuses_an_undescribed_property_naming_it[missing] PASSED
Proof: run meshkit | test_policies.py::test_mk38_refuses_an_undescribed_property_naming_it[empty] PASSED
Proof: run meshkit | test_policies.py::test_mk38_refuses_an_undescribed_property_naming_it[blank] PASSED
Proof: run meshkit | test_policies.py::test_mk38_names_every_undescribed_property_in_one_message PASSED
Proof: run meshkit | test_policies.py::test_mk38_accepts_a_contract_whose_properties_are_all_described PASSED

**C5** - A product whose output contract has no `description.purpose` is refused by `run_product` with one `broke governance policy` line naming the contract file and `description.purpose`, before any data is read: its published table is unchanged, its ACL feed is unread, and the run is logged as `failed`, as the MK-02 and MK-22 refusals are (AC 1, plan Shape step 1)
Proof: run meshkit | test_run_product.py::test_a_contract_without_a_purpose_is_refused_before_any_data_is_read PASSED

**C6** - In the mesh, each of the 11 output contracts has a non-blank `description.purpose` and each of the 83 published columns a non-blank `description`; the ACL contract is unchanged from `f2a4ae8` (AC 5)
Proof: run mesh | test_mesh.py::test_every_output_contract_states_its_purpose_and_describes_every_column PASSED
Proof: `git diff --exit-code f2a4ae8 -- catalog/ingredients/contracts/supplier_feed.acl.odcs.yaml`

**C7** - `task up` from clean exits 0 and every one of the ten products leaves a `published` row in `ops.runs` (AC 5)
Proof: run mesh | test_mesh.py::test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_order PASSED

**C8** - Every domain and demo suite still passes against the described contracts, a demo that adds a column describing it (AC 5, plan Changes underneath: readers)
Proof: `task up && uv run pytest catalog/tests ordering/tests recommendations/tests marketing/tests procurement/tests demos/tests -q`

**C9** - `task breaking REF=f2a4ae8` exits 0 (AC 6)
Proof: `task breaking REF=f2a4ae8`

**C10** - `task lint` exits 0 (AC 7)
Proof: `task lint`

**C11** - `Contract.frequency` returns `timedelta(days=1)` for `1 day`, `timedelta(hours=2)` for `2 h`, `None` for `unit: fortnight`, and `None` with no `slaProperties` or no `frequency` entry; each of the 12 MK-33 unit spellings, in any letter case, maps to its unit (AC 8)
Proof: run meshkit | test_contract.py::test_frequency_reads_the_sla_frequency_as_a_timedelta[1-day] PASSED
Proof: run meshkit | test_contract.py::test_frequency_reads_the_sla_frequency_as_a_timedelta[2-h] PASSED
Proof: run meshkit | test_contract.py::test_frequency_is_none_for_a_unit_mk33_does_not_know PASSED
Proof: run meshkit | test_contract.py::test_frequency_is_none_without_an_sla_frequency PASSED
Proof: run meshkit | test_contract.py::test_frequency_maps_every_mk33_unit_spelling_in_any_case PASSED

**C12** - MK-33 warns exactly as before: these existing tests pass unchanged, and `_UNITS` no longer exists in `meshkit.inputs` (AC 8)
Proof: run meshkit | test_inputs.py::test_a_stale_upstream_warns_once_naming_it_and_its_age_and_still_binds PASSED
Proof: run meshkit | test_inputs.py::test_the_stale_threshold_is_exactly_the_promised_value PASSED
Proof: run meshkit | test_inputs.py::test_an_upstream_without_a_frequency_never_warns PASSED
Proof: run meshkit | test_inputs.py::test_each_frequency_unit_alias_means_its_unit_of_time PASSED
Proof: `git diff --exit-code f2a4ae8 -- meshkit/tests/integration/test_inputs.py && ! grep -q "_UNITS" meshkit/src/meshkit/inputs.py`

**C13** - `meshportal/pyproject.toml` has door 6's literal shape (`name = "meshportal"`, `requires-python = ">=3.12"`, dependencies exactly `meshkit>=0.1,<0.2` and `duckdb`, license `AGPL-3.0-only`, build backend hatchling, package at `src/meshportal`); `meshportal` is in the root `[tool.uv.workspace] members` and in `uv.lock`; `meshportal/README.md` and `src/meshportal/__main__.py` exist (AC 9, door 6)
Proof: run portal | test_package.py::test_meshportal_is_a_workspace_member_with_the_door_6_shape PASSED
Proof: `uv sync --all-packages --locked`
Proof: `uv run python -m meshportal --help`

**C14** - No module under `meshportal/src` imports or reads an attribute of meshkit whose name starts with `_`; a planted `from meshkit.inputs import _UNITS` and a planted `meshkit.inputs._UNITS` are caught by the scanner; no file under `meshkit/src` or a domain folder imports `meshportal` (AC 9)
Proof: run portal | test_package.py::test_meshportal_uses_only_public_meshkit_names PASSED
Proof: run portal | test_package.py::test_scanner_catches_a_planted_private_meshkit_name[from-import] PASSED
Proof: run portal | test_package.py::test_scanner_catches_a_planted_private_meshkit_name[attribute] PASSED
Proof: run portal | test_package.py::test_no_domain_or_meshkit_module_imports_meshportal PASSED

### S2 - Find a product by a word

**C15** - `search TERM` prints, per matching output contract version, the line `<id> v<version> (<status>) <name>` then an indented `matched: <fields>` line, and exits 0 (AC 10)
Proof: run portal | test_cli.py::test_search_prints_a_line_and_a_matched_line_per_match_and_exits_0 PASSED

**C16** - Matches are ordered by FTS5 `bm25` best first; equal ranks are ordered by id, then by version in semver order (`2.0.0` before `10.0.0`) (AC 10)
Proof: run portal | test_search.py::test_matches_are_ordered_by_bm25_best_first PASSED
Proof: run portal | test_search.py::test_rank_ties_are_ordered_by_id_then_semver PASSED

**C17** - A word placed in only one field finds the contract, with that field in `matched`, for each of the 11 searched fields: contract id, name, purpose, usage, limitations, contract tags, port name, port description, column name, column description, column tags; a word only in a header comment, the owner, a `logicalType` or the server's schema matches nothing (AC 11)
Proof: run portal | test_search.py::test_each_searched_field_finds_the_contract_and_is_named_in_matched PASSED
Proof: run portal | test_search.py::test_a_word_outside_the_searched_fields_matches_nothing PASSED

**C18** - Matching is case-insensitive (`Customer` = `customer`), porter-stemmed (`customers` returns the same list as `customer`), and every word must match (`campaign franchise` returns only contracts matching both) (AC 11)
Proof: run portal | test_search.py::test_matching_ignores_case PASSED
Proof: run portal | test_search.py::test_matching_is_porter_stemmed PASSED
Proof: run portal | test_search.py::test_every_word_must_match PASSED

**C19** - On the mesh: `customer` lists `ordering.customers` first; `customers` lists the same contracts in the same order as `customer`; `email` lists `ordering.customers` and `marketing.campaign_audience`, each with `column email` in `matched`; `pii` lists exactly `ordering.customers`, `ordering.transactions` and `marketing.campaign_audience`; `unit_price_cents` lists `catalog.products v2.0.0` and not v1.0.0; `campaign franchise` lists only contracts whose text holds both words (AC 11)
Proof: run portal | test_mesh_examples.py::test_search_customer_lists_ordering_customers_first PASSED
Proof: run portal | test_mesh_examples.py::test_search_customers_equals_customer PASSED
Proof: run portal | test_mesh_examples.py::test_search_email_lists_the_two_products_with_an_email_column PASSED
Proof: run portal | test_mesh_examples.py::test_search_pii_lists_the_three_products_with_a_pii_column PASSED
Proof: run portal | test_mesh_examples.py::test_search_unit_price_cents_lists_products_v2_only PASSED
Proof: run portal | test_mesh_examples.py::test_search_campaign_franchise_lists_only_contracts_with_both_words PASSED

**C20** - A term holding FTS5 syntax or punctuation is searched as plain words and never raises: `ordering.customers` lists `ordering.customers`; `"` matches nothing and exits 1; `NOT`, `AND`, `OR` and `NEAR` are searched as words; `email*` returns the same list as `email`; `(`, `:`, `^`, `-` and `+` inside a term raise no error (AC 12)
Proof: run portal | test_search.py::test_fts5_syntax_is_searched_as_plain_words PASSED
Proof: run portal | test_cli.py::test_a_lone_quote_matches_nothing_and_exits_1 PASSED
Proof: run portal | test_mesh_examples.py::test_search_ordering_dot_customers_lists_ordering_customers PASSED

**C21** - A search that matches nothing prints `no output contract matches '<TERM>'` on stderr, nothing on stdout, and exits 1 (AC 13)
Proof: run portal | test_cli.py::test_no_match_prints_the_message_on_stderr_and_exits_1 PASSED

**C22** - `search` with no term, and any subcommand with an unknown option, prints the usage on stderr and exits 2 (AC 14, Surface)
Proof: run portal | test_cli.py::test_search_without_a_term_prints_usage_and_exits_2 PASSED
Proof: run portal | test_cli.py::test_an_unknown_option_prints_usage_and_exits_2 PASSED

**C23** - ACL contracts are not in the index: `products` holds no row for an ACL contract, and on the mesh `supplier` can list `catalog.ingredients` but never `catalog.supplier-feed` (AC 15)
Proof: run portal | test_index.py::test_acl_contracts_are_left_out_of_the_index PASSED
Proof: run portal | test_mesh_examples.py::test_search_supplier_never_lists_the_acl_feed PASSED

**C24** - Deprecated contracts are indexed with their status: on the mesh `menu` lists `catalog.products v1.0.0 (deprecated)` and `catalog.products v2.0.0 (active)` (AC 16)
Proof: run portal | test_mesh_examples.py::test_search_menu_lists_both_product_versions_with_their_status PASSED

### S3 - A product card with lineage and run state

**C25** - `show ID` prints one card per version of ID, oldest first in semver order; each card gives id, version, name, status, domain, owner (the `team` members with role `owner`, read from the list form and the object form), purpose, usage, limitations and tags, and per port its address `warehouse/<domain>.duckdb` `<schema>.<table>` and its columns (name, logical type, classification, `pii` when tagged) (AC 17)
Proof: run portal | test_cards.py::test_a_card_gives_every_contract_fact PASSED
Proof: run portal | test_cards.py::test_the_owner_is_read_from_either_team_form PASSED
Proof: run portal | test_cards.py::test_cards_are_ordered_oldest_version_first_in_semver_order PASSED
Proof: run portal | test_mesh_examples.py::test_show_catalog_products_prints_v1_then_v2_with_their_schemas PASSED

**C26** - `Reads` lists each input as `<input name>: <upstream id> v<upstream version> <upstream port>`, ending `(restricted columns hashed)` when the upstream has `restricted` columns, is in another domain and does not grant this product; `(restricted columns in clear)` when it grants it or is in the same domain; `(external feed, ACL)` when it is an ACL contract; and no suffix when the upstream has no `restricted` columns. On the mesh: `marketing.campaign_audience` reads `customers` in clear, `transactions` hashed, `franchises` with no suffix; `marketing.franchise_campaign_summary` reads `campaign_audience` in clear; `catalog.ingredients` reads `supplier_feed: catalog.supplier-feed v1.0.0` ending `(external feed, ACL)` (AC 18)
Proof: run portal | test_mesh_examples.py::test_show_campaign_audience_reads_with_each_access_suffix PASSED
Proof: run portal | test_mesh_examples.py::test_show_franchise_campaign_summary_reads_its_own_domain_in_clear PASSED
Proof: run portal | test_mesh_examples.py::test_show_ingredients_reads_the_supplier_feed_as_an_acl PASSED

**C27** - `Read by` lists every output contract whose `inputs` resolves to this version, as `<consumer id> v<consumer version> as <input name>`, from the contracts alone: on the mesh `catalog.products` v1.0.0 lists `recommendations.product_affinity` and `recommendations.next_cookie`; v2.0.0 lists `marketing.campaign_audience v1.0.0 as products`, `procurement.supply_risk v1.0.0 as products` and `procurement.supply_risk v1.0.0 as recipe_lines`; `procurement.supply_risk` shows `Read by: none`; a consumer added only in a contract shows up with no README change (AC 19)
Proof: run portal | test_mesh_examples.py::test_show_catalog_products_read_by_per_version PASSED
Proof: run portal | test_mesh_examples.py::test_show_supply_risk_is_read_by_none PASSED
Proof: run portal | test_cards.py::test_read_by_comes_from_the_contracts_not_the_readme PASSED

**C28** - Each port gives its latest `ops.runs` row for the same `contract_id`, `contract_version` and `port` (`status`, `finished_at`, `published_rows`, `quarantined_rows`) and the `finished_at` of its latest `published` row; another version's runs are not counted. After `task up`, `ordering.customers` shows last run `published`, 298 published, 2 quarantined (AC 20)
Proof: run portal | test_status.py::test_the_last_run_is_keyed_by_contract_id_version_and_port PASSED
Proof: run portal | test_mesh_examples.py::test_show_ordering_customers_gives_its_last_run_after_task_up PASSED

**C29** - Each port gets exactly one verdict: `fresh` when the latest published run is no older than `frequency` (1 hour old with `1 day`, and exactly 1 day old with `1 day`); `stale (last published 2 days ago, promised every 1 day)` when older; `no sla` with no `frequency` or `unit: fortnight`; `never published` when the domain file is absent or holds only non-published runs for that version; v1 published 1 hour ago and v2 published 3 days ago give v1 `fresh` and v2 `stale` (AC 21)
Proof: run portal | test_status.py::test_freshness_verdict PASSED

**C30** - A domain file that exists but cannot be opened (held open for writing by another process, or not a DuckDB file) prints `meshkit: warning: cannot read warehouse/<domain>.duckdb: <reason>` on stderr, shows run and freshness as `unknown` for that domain's ports, still gives every contract fact, and `show` and `build` exit 0 (AC 22)
Proof: run portal | test_status.py::test_a_domain_file_held_for_writing_reads_as_unknown_and_exits_0 PASSED
Proof: run portal | test_status.py::test_a_domain_file_that_is_not_duckdb_reads_as_unknown_and_exits_0 PASSED

**C31** - `show` with an id no output contract has prints `meshkit: no output contract with id '<ID>'` on stderr and exits 1; `show` with no id exits 2 (AC 23, Surface)
Proof: run portal | test_cli.py::test_show_an_unknown_id_exits_1 PASSED
Proof: run portal | test_cli.py::test_show_without_an_id_prints_usage_and_exits_2 PASSED

**C32** - After `search`, `show` and `build`, every `warehouse/<domain>.duckdb` has the same SHA-256 as before, and `warehouse/` holds the same file names (no `.wal` or other file added) (AC 24, AC 35)
Proof: run portal | test_build.py::test_find_show_and_build_leave_the_domain_files_byte_identical PASSED

**C33** - A card gives each port a copyable `inputs` entry and query: `show ordering.customers` prints `- name: customers`, `contract: ordering/customers/contracts/customers.v1.odcs.yaml`, `object: customers` and `ATTACH 'warehouse/ordering.duckdb' AS ordering (READ_ONLY); SELECT * FROM ordering.customers.customers LIMIT 10;`, and that query, run in DuckDB from the mesh root after `task up`, returns rows (AC 25)
Proof: run portal | test_mesh_examples.py::test_show_ordering_customers_gives_its_inputs_entry_and_query PASSED
Proof: run portal | test_mesh_examples.py::test_every_card_query_runs_against_the_built_warehouse PASSED

**C34** - A contract with `restricted` columns gets an access section listing them, the products its `roles` grant, and `Other domains read these columns as SHA-256 digests; ask <owner> for a roles grant.`: `show ordering.customers` lists five columns, grants `marketing.campaign_audience`, owner `ordering-team`; `show ordering.franchises` has no access section (AC 26)
Proof: run portal | test_mesh_examples.py::test_show_ordering_customers_has_the_access_section PASSED
Proof: run portal | test_mesh_examples.py::test_show_ordering_franchises_has_no_access_section PASSED

**C35** - A `deprecated` version with `superseded_by` shows `Superseded by <id> v<version>` and `Still read by: <its consumers>`: `catalog.products` v1.0.0 shows `Superseded by catalog.products v2.0.0` and `Still read by: recommendations.next_cookie, recommendations.product_affinity`; v2.0.0 has no such section; `Read by` and `Still read by` are sorted by consumer id, then version, then input name (AC 27)
Proof: run portal | test_mesh_examples.py::test_show_catalog_products_v1_is_superseded_and_still_read PASSED

**C36** - Per port a card gives its last runs, newest first, at most 10 (12 runs → the 10 newest), and `no runs yet` for a port never run; the contract's `quarantine_threshold_pct`; and per port the number of quality rules it declares (`procurement.supply_risk`: 4 in all across its two ports) (AC 28)
Proof: run portal | test_status.py::test_a_card_lists_the_ten_newest_runs_newest_first PASSED
Proof: run portal | test_cards.py::test_a_port_never_run_shows_no_runs_yet PASSED
Proof: run portal | test_mesh_examples.py::test_show_supply_risk_counts_its_quality_rules_per_port PASSED

**C37** - A card gives `usage ✓|✗  limitations ✓|✗  tags ✓|✗` (a contract with `usage` and `tags` and no `limitations` → `usage ✓  limitations ✗  tags ✓`) and the paths of the product's `README.md` and of the contract file (AC 29)
Proof: run portal | test_cards.py::test_the_documentation_line_marks_each_optional_field PASSED
Proof: run portal | test_cards.py::test_a_card_gives_the_readme_and_contract_paths PASSED

### S4 - The index on disk

**C38** - `build` writes `<out>/index.sqlite` with tables `products` (key `contract_id`, `version`; `tags` a JSON array), `ports` (+ `port` = `<schema>.<object>`), `columns` (+ `column`), `lineage` (exactly `consumer_id`, `consumer_version`, `input_name`, `upstream_id`, `upstream_version`, `upstream_port`, `access`), `status` (one row per port), `runs` (at most 10 rows per port) and the FTS5 table `search` with `tokenize='porter unicode61'`, plus `<out>/index.html`; `--out` defaults to `<root>/discovery` (AC 30, door 1)
Proof: run portal | test_build.py::test_build_writes_the_door_1_tables_and_the_page PASSED
Proof: run portal | test_build.py::test_out_defaults_to_the_discovery_folder_of_the_root PASSED

**C39** - On the mesh, `build` prints `discovery: 11 contracts, 14 ports, 83 columns, 18 lineage edges -> discovery/`, exits 0, and `lineage` holds 18 rows, one per `inputs` entry (AC 30)
Proof: run portal | test_mesh_examples.py::test_build_on_the_mesh_prints_the_counts_and_writes_18_edges PASSED

**C40** - A second `build` replaces the whole index and page: row counts are unchanged after two builds, and a contract deleted between builds is gone from every table (AC 31)
Proof: run portal | test_build.py::test_a_second_build_replaces_the_index_with_no_duplicates PASSED

**C41** - A contract with invalid YAML, or valid YAML that is not valid ODCS, makes `build` print `meshkit: cannot load <contract path>: <reason>` on stderr and exit 1, leaving the previous `index.sqlite` and `index.html` byte-identical and no temporary file in `<out>` (AC 32)
Proof: run portal | test_build.py::test_a_contract_that_cannot_be_loaded_keeps_the_previous_pair[invalid-yaml] PASSED
Proof: run portal | test_build.py::test_a_contract_that_cannot_be_loaded_keeps_the_previous_pair[invalid-odcs] PASSED

**C42** - `task run` ends with `{task: discover}` after the ten products in BH-15 order; `task discover`, `task find`, `task show` wrap `uv run python -m meshportal build`, `search {{.CLI_ARGS}}` and `show {{.CLI_ARGS}}`; and after `task up` from clean `discovery/index.sqlite` and `discovery/index.html` exist (AC 33, Surface)
Proof: run mesh | test_mesh.py::test_taskfile_lists_the_products_in_bh15_order_then_discover PASSED
Proof: run mesh | test_mesh.py::test_taskfile_discover_find_and_show_wrap_meshportal PASSED
Proof: run mesh | test_mesh.py::test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_order PASSED

**C43** - `task clean` deletes `discovery/` along with `warehouse/` and `external/` (AC 34)
Proof: run mesh | test_mesh.py::test_task_up_from_clean_exits_0_and_runs_setup_generators_then_the_products_in_bh15_order PASSED

**C44** - `/discovery/` is a line of `.gitignore` and git ignores the built pair; `task test`'s suite list includes `meshportal/tests` (AC 35, plan Changes underneath: workspace)
Proof: `grep -qx '/discovery/' .gitignore && git check-ignore -q discovery/index.sqlite && git check-ignore -q discovery/index.html`
Proof: run mesh | test_mesh.py::test_taskfile_test_builds_the_mesh_then_runs_the_meshkit_domain_portal_and_mesh_suites PASSED

**C45** - Neither `index.sqlite` nor `index.html` holds a value from any domain table other than `ops.runs`: after `task up`, none of the `email` values in `ordering.customers` and none of the `customer_id` values in `ordering.transactions` appears in either file (plan Out of scope: sample rows; Swept: authorization)
Proof: run portal | test_mesh_examples.py::test_the_index_and_page_hold_no_domain_table_values PASSED

### S5 - The portal

**C46** - `task portal` runs `{task: discover}`, then `uv run python -m webbrowser` on the `file://` URL of `discovery/index.html`; running it opens the page in the default browser (AC 36)
Proof: run mesh | test_mesh.py::test_taskfile_portal_builds_then_opens_the_page PASSED
Proof: walk - run `task portal` and see the page open in the default browser

**C47** - The built page holds one card per output contract version (11 on the mesh), in one section per domain, each card element with id `<contract_id>@<version>` and the facts of C25 to C29; opening `index.html#catalog.products@2.0.0` shows that card at the top of the view (AC 37, door 4)
Proof: run portal | test_portal_page.py::test_the_page_has_one_card_per_version_grouped_by_domain_with_its_anchor PASSED
Proof: run portal | test_portal_page.py::test_each_card_holds_the_show_facts PASSED
Proof: walk - open `discovery/index.html#catalog.products@2.0.0` and see the products v2.0.0 card at the top

**C48** - The page's script, run as embedded in the built page under Node, returns the same ids in the same order with the same matched fields as `search` for each of these terms: `customer`, `customers`, `email`, `pii`, `unit_price_cents`, `campaign franchise`, `menu`, `supplier`, `ordering.customers`, `NOT`, `email*`, `"`, `zzzz`; its Porter stemmer gives the same stem as SQLite's `porter` tokenizer for every distinct word in the index text; it ranks with BM25 `k1` 1.2, `b` 0.75, every column weight 1 (AC 38, door 4, door 5)
Proof: run portal | test_portal_script.py::test_the_page_ranks_each_fixed_search_as_search_does PASSED
Proof: run portal | test_portal_script.py::test_the_page_stems_every_index_word_as_sqlite_does PASSED

**C49** - With an empty search box the page's script returns all 11 cards, grouped by domain; typing `customer` in the box puts the Customers card first and shows the fields it matched (AC 38)
Proof: run portal | test_portal_script.py::test_an_empty_search_returns_every_card_grouped_by_domain PASSED
Proof: walk - type `customer` in the search box and see the Customers card first with its matched fields

**C50** - The domain and status (active, deprecated) filters keep only matching cards, and keep `search`'s rank order while a search is typed; picking them in the page applies them (AC 39)
Proof: run portal | test_portal_script.py::test_domain_and_status_filters_keep_only_matching_cards_in_rank_order PASSED
Proof: walk - pick domain `catalog` and status `deprecated` and see only `catalog.products` v1.0.0

**C51** - The `Contains PII` filter keeps exactly `ordering.customers`, `ordering.transactions` and `marketing.campaign_audience`; turning it on in the page shows those three cards (AC 40)
Proof: run portal | test_portal_script.py::test_the_pii_filter_keeps_the_three_products_with_a_pii_column PASSED
Proof: walk - turn on `Contains PII` and see the three cards

**C52** - The `Incomplete documentation` filter keeps exactly the cards whose `usage`, `limitations` or `tags` is empty in `products`; turning it on in the page shows them (AC 41)
Proof: run portal | test_portal_script.py::test_the_incomplete_documentation_filter_keeps_cards_missing_an_optional_field PASSED
Proof: walk - turn on `Incomplete documentation` and see only the cards missing `usage`, `limitations` or `tags`

**C53** - Typing a search writes `#q=<words>` to the address; a page opened at `#q=email` runs that search; a page opened at `#catalog.products@2.0.0` is not read as a search (AC 42)
Proof: run portal | test_portal_script.py::test_the_address_round_trips_a_search_and_leaves_card_anchors_alone PASSED
Proof: walk - open `discovery/index.html#q=email` and see the ranked `email` results; type `menu` and see `#q=menu` in the address

**C54** - Pressing `/` with focus outside a text field puts the cursor in the search box; pressing `/` inside the box types `/` (AC 43)
Proof: walk - press `/` on the page, then type `email`, and see the search run; press `/` in the box and see `/` typed

**C55** - Each card in the page holds the `inputs` entry and query of C33, each with a copy control, the access section of C34, the migration section of C35, the runs, threshold and rule counts of C36, the documentation line of C37, and its README and contract paths as `href`s relative to the page that resolve to existing files; pressing a copy control puts that snippet on the clipboard (AC 44)
Proof: run portal | test_portal_page.py::test_each_card_holds_the_card_sections_with_copy_controls PASSED
Proof: run portal | test_portal_page.py::test_readme_and_contract_links_are_relative_and_resolve PASSED
Proof: walk - press the copy control of the `ordering.customers` query and paste it

**C56** - With no card matching, the page shows `No product matches.` and a control that clears the search and filters, after which all 11 cards show (AC 45)
Proof: walk - type `zzzz`, see `No product matches.`, press its clear control and see the 11 cards

**C57** - Every `Reads` and `Read by` entry whose other end is an output contract links to `#<id>@<version>` of a card in the page; the ACL entry is text, not a link; following one goes to that card (AC 46)
Proof: run portal | test_portal_page.py::test_reads_and_read_by_entries_link_to_existing_cards PASSED
Proof: walk - on `marketing.campaign_audience`, follow `customers` under `Reads` and land on the `ordering.customers` card

**C58** - The page shows `Built <timestamp>` with the build's time and the number of products (11), and labels freshness as of the build (`fresh at build`) (AC 47)
Proof: run portal | test_portal_page.py::test_the_page_states_its_build_time_count_and_freshness_at_build PASSED

**C59** - The page's Mermaid source has one node per output contract version (11), one external-feed node for `catalog.supplier-feed`, and one edge per lineage edge (18); with internet access the graph draws (AC 48, plan Assumptions: the ACL edge)
Proof: run portal | test_portal_page.py::test_the_lineage_graph_source_has_a_node_per_version_and_an_edge_per_lineage_edge PASSED
Proof: walk - open the page online and see the lineage graph drawn

**C60** - When the Mermaid URL cannot load, the graph area shows `The lineage graph needs internet access; each card's Reads and Read by list the same links.` and search, filters and links still work (AC 49)
Proof: walk - open the page with the Mermaid URL blocked, see the message, then search `email` and see the two cards

**C61** - At 390 px wide the page has no horizontal page scroll (`scrollWidth` ≤ 390) with every card and control visible; it follows the system's light and dark mode; scrolling the list keeps the search box and filters in view (AC 50, AC 51)
Proof: walk - at 390 px, check `document.documentElement.scrollWidth` ≤ 390 and see every control; switch the system to dark and light and see the page follow; scroll to the last card and see the search box and filters still on screen

**C62** - The page loads no script but `https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js`, has no other `http`/`https` URL in a `src` or stylesheet `href`, makes no `fetch` or `XMLHttpRequest`; opened by its `file://` URL with no server, searching `email` lists the `ordering.customers` and `marketing.campaign_audience` cards (AC 52, door 4)
Proof: run portal | test_portal_page.py::test_the_page_loads_only_the_pinned_mermaid_script PASSED
Proof: walk - open `discovery/index.html` by its `file://` URL with no server running and search `email`

### S6 - The docs and the decision

**C63** - `docs/architecture.md` no longer says "There is no catalog or discovery service"; its Discoverable row names the index, the portal and `task discover`, `task find`, `task show`, `task portal`; "Where data lives" lists `discovery/`; its vocabulary names meshkit as the data product experience plane and meshportal as the mesh experience plane (AC 53, AC 55)
Proof: `! grep -q "There is no catalog or discovery service" docs/architecture.md && grep "^| Discoverable" docs/architecture.md | grep "task discover" | grep "task find" | grep "task show" | grep -q "task portal" && sed -n '/^## Where data lives/,/^## /p' docs/architecture.md | grep -q 'discovery/' && grep -q "data product experience plane" docs/architecture.md && grep -q "mesh experience plane" docs/architecture.md`

**C64** - `docs/governance.md` has catalog rows for MK-37 and MK-38 (area Discoverability, applies to output contracts, outcome refuse, guarantee `governance policy`), lists both in "How the policies run", and has a `### MK-37` and a `### MK-38` entry (AC 54)
Proof: `for id in MK-37 MK-38; do grep -Eq "^\| $id +\|.*\| Discoverability +\| output contracts +\| refuse +\| \`governance policy\`" docs/governance.md && sed -n '/^## How the policies run/,/^## /p' docs/governance.md | grep -q "$id" && grep -q "^### $id" docs/governance.md || exit 1; done`

**C65** - `meshportal/README.md` describes the four `task` commands, the portal, the index tables and the exit codes of `python -m meshportal`; `README.md` lists Node.js in Prerequisites as needed only by `task test`, the four `task` commands, and links `meshportal/README.md`; `docs/contracts.md` describes `description.purpose` (required), `usage`, `limitations`, contract `tags`, and that every output property needs a `description`; `meshkit/docs/user/README.md` names MK-37 and MK-38 (AC 55, AC 56, plan Assumptions: exit codes)
Proof: `for t in "task discover" "task find" "task show" "task portal" index.sqlite products ports columns lineage status runs "python -m meshportal"; do grep -q "$t" meshportal/README.md || exit 1; done; sed -n '/^## Prerequisites/,/^## /p' README.md | grep "Node.js" | grep -q "task test" && for t in "task discover" "task find" "task show" "task portal" "meshportal/README.md"; do grep -q "$t" README.md || exit 1; done && grep -q "description.purpose" docs/contracts.md && grep -q "limitations" docs/contracts.md && grep -q "MK-38" docs/contracts.md && grep -q "MK-37" meshkit/docs/user/README.md && grep -q "MK-38" meshkit/docs/user/README.md`

**C66** - `.specs/STATE.md` holds AD-012 (a pull-built SQLite index and portal in `discovery/`, with reason and trade-off) and AD-013 (`meshportal`, the mesh experience plane, superseding AD-001 in part, with reason and trade-off) (AC 57, AC 58)
Proof: `sed -n '/^### AD-012/,/^### AD-013/p' .specs/STATE.md | grep -q "discovery/" && sed -n '/^### AD-012/,/^### AD-013/p' .specs/STATE.md | grep -q "Trade-off" && sed -n '/^### AD-013/,/^## /p' .specs/STATE.md | grep -q "meshportal" && sed -n '/^### AD-013/,/^## /p' .specs/STATE.md | grep -q "AD-001" && sed -n '/^### AD-013/,/^## /p' .specs/STATE.md | grep -q "Trade-off"`

### S7 - Found by the Verifier

**C67** - The page splits and folds text exactly as SQLite's `unicode61` does for every Unicode code point (its embedded table equals the one probed from the running SQLite, and its tokens equal SQLite's on text holding every code point), and on a mesh with Greek, Korean, Japanese and accented words the page lists what `search` lists, in the same order, for `Ελληνικά`, `ΟΔΟΣ`, `οδος`, `한국어`, `データ`, `ǖnicode`, `CAFÉ`, `straße` and `ﬁle` (AC 38, door 4)
Proof: run portal | test_portal_script.py::test_the_page_tokenizes_every_code_point_as_unicode61_does PASSED
Proof: run portal | test_portal_script.py::test_the_page_ranks_non_ascii_searches_as_search_does PASSED

**C68** - `Contract.frequency` returns `None` when the `frequency` `value` is not a number (`daily`) or is missing, and such a port's freshness is `no sla`, with `show` and `build` exiting 0 (AC 8, AC 21)
Proof: run meshkit | test_contract.py::test_frequency_is_none_for_a_value_that_is_not_a_number PASSED
Proof: run portal | test_status.py::test_a_frequency_that_is_not_a_number_is_no_sla PASSED

**C69** - An `inputs` entry whose contract file does not exist makes `build`, `search` and `show` print `meshkit: cannot load <consumer contract path>: input '<name>' reads <path>, which does not exist` and exit 1, and `build` keeps the previous `index.sqlite` and `index.html` (AC 32)
Proof: run portal | test_build.py::test_an_input_reading_a_missing_contract_names_the_consumer_and_keeps_the_pair PASSED

## Coverage

| Set (size) | Member -> proof | Unproven |
| --- | --- | --- |
| MK-37 examples, AC 1 (4) | no `description` C1 · `usage` only C1 · `purpose: "   "` C1 · one sentence accepted C1 | - |
| MK-38 examples, AC 4 (5) | missing C4 · `""` C4 · `"  "` C4 · three in one message C4 · all described C4 | - |
| contracts under MK-37/MK-38 (2 kinds) | output contract C1, C4, C6 · ACL contract C3, C6 | - |
| `Contract.frequency` examples, AC 8 (5) | `1 day` C11 · `2 h` C11 · `fortnight` C11 · no `slaProperties` C11 · stale warning unchanged C12 | - |
| MK-33 unit spellings (12) | C11, table-driven over all 12 in two letter cases · C12 existing alias test | - |
| searched fields, AC 11 (11) | C17, table-driven over all 11 | - |
| text that is not searched (4) | header comment C17 · owner C17 · `logicalType` C17 · server schema C17 | - |
| AC 11 mesh examples (6) | `customer` C19 · `customers` C19 · `email` C19 · `pii` C19 · `unit_price_cents` C19 · `campaign franchise` C19 | - |
| AC 12 examples (4) | `ordering.customers` C20 · `"` C20 · `NOT` C20 · `email*` C20 | - |
| `python -m meshportal search` exits (3) | 0 C15 · 1 C21 · 2 C22 | - |
| `python -m meshportal show` exits (3) | 0 C25 · 1 C31 · 2 C31 | - |
| `python -m meshportal build` exits (3) | 0 C39 · 1 C41 · 2 C22 | - |
| `task` wrappers (4) | `discover` C42 · `find` C42 · `show` C42 · `portal` C46 | - |
| `Reads` suffixes, AC 18 (5) | hashed C26 · in clear by grant C26 · in clear same domain C26 · external feed C26 · none C26 | - |
| freshness verdicts and keys, AC 21-22 (7) | `fresh` C29 · `stale` C29 · `no sla` C29 · `never published` C29 · boundary at exactly 1 day C29 · keyed by version C29 · `unknown` C30 | - |
| unreadable domain file, AC 22 (2 causes) | held for writing C30 · not DuckDB C30 | - |
| card sections, AC 17-29 (9) | contract facts C25 · Reads C26 · Read by C27 · last run C28 · freshness C29 · snippets C33 · access C34 · migration C35 · runs, threshold, rules C36 · documentation line and paths C37 | - |
| door 1 tables (7) | `products` C38 · `ports` C38 · `columns` C38 · `lineage` C38, C39 · `status` C38 · `runs` C38 · `search` C38 | - |
| `build` load failures, AC 32 (2) | invalid YAML C41 · invalid ODCS C41 | - |
| commands that must leave domain files unchanged, AC 24 (3) | `search` C32 · `show` C32 · `build` C32 | - |
| page filters, AC 39-41 (4) | domain C50 · status C50 · `Contains PII` C51 · `Incomplete documentation` C52 | - |
| page search examples, AC 38 (5) | `customer` C48, C49 · `customers` C48 · `email` C48 · `ordering.customers` C48 · empty box C49 | - |
| page addresses, door 4 and AC 42 (2) | `#<id>@<version>` C47, C53 · `#q=<words>` C53 | - |
| page gestures (10) | type C49 · domain and status filters C50 · `Contains PII` C51 · `Incomplete documentation` C52 · `/` C54 · copy C55 · clear C56 · follow a link C57 · open with an anchor C47 · open with `#q=` C53 | - |
| page conditions (4) | online graph C59 · Mermaid blocked C60 · 390 px, light and dark, scroll C61 · `file://` C62 | - |
| one-way doors (6) | door 1 C38 · door 2 C1, C4 · door 3 C66 · door 4 C47, C48, C62 · door 5 C48 · door 6 C13, C14 | - |
| startup config: `meshportal` entry (3 assemblies) | `python -m meshportal` C13 · the `task` wrappers C42, C46 · the test harness (subprocess `python -m meshportal`) C15 | - |
| docs, AC 53-58 (6) | architecture C63 · governance C64 · meshportal README C65 · README C65 · contracts doc and user guide C65 · decision log C66 | - |

- Claims naming an exit code: C15, C21, C22, C30, C31, C39, C41 - each proof runs `python -m meshportal` as a subprocess and reads its exit code
- C48's Node proof runs the script as it is embedded in the built page, not a copy of it; C47, C55, C57-C59, C62 read the built page
- No other check claims more than the cases its proof exercises

## Swept

- validation: C20, C22
- failure modes: C41, C30
- idempotency: C40
- authorization: C45
- concurrency: C30 - a product holding its domain file open for writing while `build` runs
- data lifecycle: C40, C43, C44
- dependency failure: C60, C30; Node missing - n/a, the parity tests call `node` without a skip marker, so a missing Node errors the run and `check_proofs.py` reads `no test ran`
- state transitions: C29, C35
- observability: C39, C30, C41

## Handoff

- **Settled mid-build:** checks phase, 2026-11-01: the lineage graph draws an external-feed node for the ACL edge - user: "External feed node (Recommended)"; the 0/1/2 exit codes are promised by `python -m meshportal`, and the `task` wrappers exit 201 on any failure - user: "On python -m (Recommended)". Both are in plan.md Assumptions and Surface; build, 2026-11-01: C5 corrected to log the refused run as `failed` like the other policy refusals (it said no `ops.runs` row) - user: "Correct C5 (Recommended)"; build, 2026-11-01: `Read by` and `Still read by` are sorted by consumer id, version, input name, so C35's example reads `recommendations.next_cookie, recommendations.product_affinity` (it quoted the Taskfile's run order, which no contract gives) - user: "Alphabetical (Recommended)"; build, 2026-11-01: the card query is `ATTACH '<file>' AS <domain> (READ_ONLY); SELECT * FROM <domain>.<schema>.<table> LIMIT 10;` because the plan's two-part form fails in DuckDB (schema not found) - user: "Alias + 3-part name (Recommended)"
- **Dispatched:** build helper `contracts-content` (Sonnet, worktree): the 11 purposes, tags and the 75 column descriptions - at `7feec6b`, returned, committed as `0593476`; build helper `portal-page` (Sonnet, worktree): page HTML, CSS, filters, UI and the page tests of C47, C49-C53, C55, C57-C59, C62 - at `a979714`; build helper `docs` (Sonnet, worktree): the S6 docs and AD-012, AD-013 (C63-C66) - at `6d3b725` (stopped by the account's usage limit before editing anything, worktree removed; restarted at `6d3b725`, returned); Verifier (fresh Opus sub-agent) - at `13f8308`, `proofs.md` 136 pass 0 fail, returned FAIL with 5 findings, all closed; `check_proofs.py` 141 pass 0 fail at `c2a16c0`; `portal-page` stopped by the same limit and resumed, returned
- **Verifier round:** FAIL with 5 findings at `13f8308`; closed by `360f9a6` (C67), `1daa1eb` (C68, C29), `a9f8082` (C69), `ce8ee68` (C36, C55). `1daa1eb`'s subject starts with a capital (`Contract.frequency`), against the skill's lowercase rule; rewording it needs a history rewrite, which was not allowed, so it stays
- **Boundary:** C1-C5, C6 (test), C11, C12 green in `uv run pytest meshkit/tests` (347 passed) and `tests/test_mesh.py -k purpose`; C7 and C8 not yet run: `task up` failed at `task sample` because a VS Code helper process (PID 29833) holds a lock on `warehouse/catalog.duckdb` - waiting for the user to release it. Next: meshportal core (index, search, freshness, CLI), then the JS stemmer and BM25 with the Node parity test
- **Abandoned:** none. Proof fix: C44's lone proof passed two paths to `git check-ignore -q`, which takes one (`fatal: --quiet is only valid with a single pathname`, exit 128 at `f4ef551`); it now checks each path in its own call, the claim unchanged
- **Walked:** 2026-11-01 at `c82fa48`, headless Chrome driven over CDP (scratch script, 28 of 28 steps passed), page `discovery/index.html` opened by its `file://` URL with no server. C47: opened at `#catalog.products@2.0.0`, the products v2 card sat just under the sticky bar, 11 cards in 5 domain sections. C49: typed `customer`, Customers first with `Matched: id, name, purpose, ...`. C50: picked domain `catalog` and status `deprecated`, only `catalog.products@1.0.0` left. C51: turned on `Contains PII`, the three cards. C52: turned on `Incomplete documentation`, no card (every contract has usage, limitations and tags) and `No product matches.`. C53: typing wrote `#q=customer`, then `#q=menu`; opening `#q=email` ran the email search (2 cards). C54: `/` on the page focused the box and `email` searched; `/` in the box typed `/`. C55: pressed Copy on the `ordering.customers` query, the clipboard held the `ATTACH ... LIMIT 10;` text and the button said `Copied`. C56: typed `zzzz`, `No product matches.` with `Clear search and filters`; pressing it restored 11 cards and cleared the address. C57: on `marketing.campaign_audience` followed `customers` under Reads, landed on the Customers card at `#ordering.customers@1.0.0`. C59: online, the graph drew 12 nodes and 18 edges. C60: with `cdn.jsdelivr.net` blocked, the graph area showed the exact offline message and searching `email` still listed 2 cards. C61: at 390 px in light and in dark (emulated `prefers-color-scheme`), `scrollWidth` 375, every control and card inside the width, backgrounds differ; scrolled to the last card, the search bar stayed at the top. C62: no console errors from `file://`. C46: ran `task portal` in the terminal: it rebuilt the index and handed `file:///Volumes/kellerFlash/repos/bakemesh/discovery/index.html` to the default browser (exit 0); the user's screen was not observed. A user reaches every state from `task portal` or by opening `discovery/index.html`. Repeated after the Verifier's fixes changed the page's search, at `c2a16c0`: 28 of 28 steps passed.
