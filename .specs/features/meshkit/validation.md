# meshkit Validation (iteration 3 of max 3)

**Date**: 2026-10-26
**Spec**: `.specs/features/meshkit/spec.md` (unchanged since iteration 2)
**Diff range**: `1cda2a4..HEAD` (HEAD = `4c97324`). Since iteration 2 (`3b1b166`): only `4c97324` (two tests: `test_gate.py::test_a_share_just_above_the_threshold_trips_the_breaker`, `test_acl.py::test_a_share_just_above_the_threshold_fails`); `git diff --stat 3b1b166..HEAD` = 2 test files, +19 lines, no source change.
**Verifier**: independent sub-agent (author != verifier). Real tree read-only; mutations ran only in a `git archive HEAD` copy with its own `.venv` (`meshkit.__file__` asserted to resolve inside the copy before every mutant).
**Verdict**: **FAIL (Minor, test-only)** - all 33 ACs and 5 edge cases still match the spec with citable assertions, N17/N18 are killed and all 13 re-run earlier mutants stay killed, but 5 of 32 NEW mutants (freshness unit/age/threshold handling in `inputs.py`, and PII propagation keyed on classification in `policies.py`) survive. This is the third and last fix-to-verify iteration: per the skill, remaining gaps escalate to the user.

**Resolution (orchestrator, after escalation)**: the user chose "fix the test gaps, then proceed" with no fourth full Verifier round. Commits `62950e3` (freshness thresholds, unit aliases, age text: N27, N23, N24, N26) and `5945d33` (PII names from the `pii` flag: N42) add 31 test-only cases; the fixing worker showed each of the five mutants is killed by them in a scratch copy, and the suite is 280 passed at HEAD `5945d33`. This re-confirmation covers those five survivors only; the 32 new mutants were not re-sampled again, and the six spec-precision gaps (G1, G2, G3, G8, G9, G10) remain open and non-blocking. Status: **accepted after fixes, not re-verified by a fresh Verifier**.

---

## Task Completion

| Task | Status | Notes |
| --- | --- | --- |
| T1-T20 | Done | One commit each; fix commits for iterations 1-2 (`cf97009`..`4c97324`) add tests, 2 code changes (spec-driven), design table edits. No `SPEC_DEVIATION` markers; no skipped/xfail tests. |

---

## Gate Check

- **Gate command**: `uv sync --all-packages && uv run pytest meshkit/tests -q`
- **Result**: **249 passed, 0 failed, 0 skipped** (11.7 s; the scratch copy also gives 249 passed before any mutation)
- **Test count**: iteration 1: 229; iteration 2: 247; now 249 (+2: the two just-above-threshold tests). No test deleted or weakened (`git diff 3b1b166..HEAD` only adds tests).
- Real tree `git status` before the run: only validation/lessons files untracked.

---

## Spec-Anchored Acceptance Criteria

Legend: U = `meshkit/tests/unit/`, I = `meshkit/tests/integration/`, E = `meshkit/tests/e2e/test_run_product.py`. Citations re-read in this iteration (line numbers current at `4c97324`; `test_gate.py` lines after 188 moved +9 and `test_acl.py` lines after 178 moved +10 by the two new tests). PASS = asserted value equals the spec outcome; GAP-P = spec-precision gap.

### P1: Run a product through the contract gate

| AC | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| MK-01 lint every contract; stop before reading data; name file + error | stop, `contract lint`, file + lint check named; no data read | I `test_lint.py:44-46` `guarantee == "contract lint"`, `exc.value.contract == bad`, `"products.v1.odcs.yaml: Check Data Contract:" in detail`; `:57` `"logicalType: 'bogus'" in str(exc)`; `:67` failing files named, valid not; E `:245` `assert_one_line_failure(run,"products","contract lint","products.v2.odcs.yaml")`, `:247` ACL quarantine count `== [(1,)]` with a feed whose A9 row the ACL would quarantine (feed unread). M70 killed | PASS |
| MK-02 missing transform file named, before data | refuse naming `transform/<stem>/<object>.sql` | U `test_policies.py:149` `"transform/products.v1/products.sql" in msg and "products.v1.odcs.yaml" in msg`; `:171` via `enforce`; E `:269` `"governance policy","products.v2.odcs.yaml","transform/products.v2/products.sql"`, `:271` quarantine count `== [(1,)]` (feed unread). M71 killed | PASS |
| MK-03 lacks/extra column | fail before staging naming port + columns | I `test_gate.py:118-120` `err.port == PORT`, `"missing ['stock']" in detail and "extra" not in detail`; `:126-128` `"extra ['surprise']"`, staging absent; E `:297` `"column set","extra ['extra']"` | PASS |
| MK-04 type outside family | fail naming port, column, family, type | I `test_gate.py:134-137` `"unit_price","number","DATE" in detail`; `:141-144` decimal/double/bigint accepted; U `test_types.py:26-28` pass+fail per family | PASS |
| MK-05 no `primaryKey` | refuse naming port | U `test_policies.py:142-143` `"products.v1.odcs.yaml" in msg and "'products'" in msg`; `:171` `"primaryKey"` via `enforce` | PASS |
| MK-06 one transaction | all old or all new | I `test_publish.py:57-58` both `== [("new",)]`; `:76-77` mid-swap failure both `== [("old",)]`; `:85` no schema after failed first publish | PASS |
| MK-07 row-rule violators quarantined, rest published; pattern = full match | each facet; `abc1234x` under `[0-9]{4}` violates | I `test_rules.py:41` label+reason; `:78-82` `[(1,None),(2,"sku pattern"),(3,..),(4,..)]` for `1234`/`abc1234x`/`x1234`/`1234x`, reason `"sku must match pattern '[0-9]{4}'"`; `:85-89` alternation `a` or `b`: `"ab"`, `"ca"` flagged; `:91-95` anchored; `:97-101` `^A` needs full match; `:109-116` lower bound edges; `:118-126` upper edges (`maximum` 5.0 passes, 5.5 -> `unit_price <=`; `exclusiveMaximum` 5.0 -> `unit_price <`, 4.5 passes); `test_gate.py:153-160` `staged == [("ABC",1.5,3)]`, `(3,1,2)` | PASS (M44/M49/M50 killed) |
| MK-08 envelope; first violated rule in property order | 5 columns; one `audit_ts` per run; label `unit_price >=`; reason `unit_price must be >= 0` | I `test_quarantine.py:55-61` columns; `:67-69` `("abc123", datetime(...), "unit_price >=", "unit_price must be >= 0")`; `:77-78` one DISTINCT audit_ts, 4 rows; `test_rules.py:47,53` first-violated; `test_gate.py:155-159` payload `{"sku":"DEF","unit_price":-1.0,"stock":4}`; E `:212` run_id | PASS |
| MK-09 null under bound/pattern quarantined | never dropped nor published | I `test_rules.py:60-65` four bounds, `:68-71` pattern; `test_gate.py:166-168` `staged == [("DEF",1.0,3)]`, `["sku not_null","unit_price >="]`, `(1,2)` | PASS |
| MK-10 duplicate `unique`/PK fails the run; NULLs are not duplicates | fail, publish nothing, name port, column(s), one value; NULL / NULL-containing tuple never a duplicate; quarantined rows excluded | I `test_gate.py:236-239` `guarantee == "primary key"`, `err.port == PORT`, `"(sku)" in d and "'ABC'" in d`, no staging; `:246-247` `unique`, `"(stock)"`, `"7"`; `:255-256` `"(sku, stock)"`, `"('ABC', 1)"`; `:264` same value in different tuples ok; NULLs: `:271-272` two NULLs in `unique` -> `published_rows == 3`, staged includes both; `:279-281` repeated 7 still fails, `"None" not in detail`; `:289` `('ABC', NULL)` twice -> 3 published; `:297` `(NULL,'ABC')` twice -> 3 published; `:305-306` non-null tuple `('DEF', 1)` fails beside NULL tuples; quarantined vs clean: `:312-313` `staged == [("ABC",1.0,1)]`, `(1,1)`; `:320-321` same for `unique`; E `:306` `"primary key","(sku)","'A1'"` + published unchanged `:307`. NULL in a `required` column quarantined, not failed: `:166-168` (required PK `sku` NULL -> quarantined) | PASS (M59, M42b, N01-N05 killed) |
| MK-11 share > `quarantine_threshold_pct` (default 100) | fail, publish nothing, rows stay appended | I `test_gate.py:185-188` `"quarantine threshold"`, `"1 of 4"`, `len(quarantine()) == 1`, staging absent (25% vs 20); `:195-197` just above (25% vs `24`): `err.guarantee == "quarantine threshold" and err.port == PORT`, `"1 of 4" in err.detail`, `len(mesh.quarantine()) == 1`; `:204` share == threshold (25 vs 25) passes; `:210-211` default 100 `(0,2)`; U `test_contract.py:87,93-94`; E `:317-322` rows appended under failed run id | PASS (N18 now killed) |
| MK-12 published + quarantined != input | fail naming three counts | I `test_gate.py:218-219` fewer: `"published 1","quarantined 0","input 2"`; `:226-227` more: `guarantee == "completeness"`, `"quarantined 2"`, `"input 2"`. M07 killed | PASS |
| MK-13 `datacontract test` on staged rows; name each failed check; fail closed | publish nothing; each check named | I `test_audit.py:63` clean passes; `:73-75` `"no negative prices"`, `"was 1, expected = 0"`, `(product,port,contract)==("products","products_v2.products",c.path)`; `:83` both checks named; `:113` cannot-run audit (no DB file): `guarantee == "datacontract test"`, `(product, contract)`. E `:331` `"datacontract test","no sku A5"`, published unchanged `:332` | PASS (M29 killed) |
| MK-14 any failure: unchanged, exit non-zero, one message naming product/port/contract/guarantee | exit 1, one stderr line | E `:184-191` helper `code == 1`, `len(lines)==1`, `startswith("meshkit: ")`, parts; used `:245,258,269,278,287,297,306,317,331,372,380,389,398,418,432,451`; `published == before` at `:246,259,270,279,288,298,307,318,332,373,419` | PASS / GAP-P (lint/policy messages have no port, G9) |

### P1: Consume another product through its contract

| AC | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| MK-19 view of exactly the contract columns, read-only | columns == contract props in order | I `test_inputs.py:100` `cols == ["sku","unit_price","stock"]` (table also has `secret`); `:101` rows; `:114-115` `SELECT secret` raises; `:123-124` `upstream is True` | PASS |
| MK-20 missing table/column/type outside family fails before transform, naming id, version, object, column | message names all; no upstream quarantine | I `:135-136`, `:147-148` `"catalog-products","2.0.0","products"`, `"stock","missing"`; `:157-158` `"stock","integer","VARCHAR"`; `:166-167` `"ops" not in schemas`; E `:372` `"orders.products","products.v2.odcs.yaml","input conformance","catalog-products-v2","2.0.0","unit_price"` + `:373` unchanged | PASS |
| MK-25 deprecated warns (id, `superseded_by`) and continues | stderr warning | I `:191-193` `startswith("meshkit: warning: ")`, id + `deprecated` + successor, `bound.rows == 2`; `:202` no successor text | PASS |
| MK-26 retired fails before transform | fail naming it | I `:210-212` `"catalog-products","retired"`, no view, not attached | PASS |
| MK-27 same-domain input without second attach | success | I `:226-228` `databases == ["catalog"]`, `rows == 1`, `[("ABC",1.5,3)]`; `:237-239` one attach per upstream | PASS (no e2e same-domain run) |

### P1: Anti-Corruption Layer

| AC | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| MK-15 view of ACL property names cast to declared types | typed view | I `test_acl.py:92-96` types `[("sku","VARCHAR"),("price","DECIMAL(10,2)"),("qty","BIGINT"),("email","VARCHAR")]`, rows, `(name,2,0)` | PASS |
| MK-16 header missing property fails (expected vs found); extra ignored + warning | fail before transform; warn | I `:113-116` `"missing ['price']"`, `"expected [...]"`, `"found [...]"`; `:124-126` warning names `provider_note`, view columns exclude it; E `:278` | PASS |
| MK-17 uncastable/row-rule violation to `ops.acl__<name>__quarantine`, excluded | row in ACL quarantine, absent from view | I `:136-140` `rule == "qty type"`, payload `qty == "many"`, view `[("ABC",1.5,3,"a@x.io")]`, `(1,1)`; `:146-150` `price >=`, `sku not_null`; `:156` cast first; E `:213` `[(run_id,"price type")]` | PASS / GAP-P (G2 raw vs typed payload) |
| MK-18 ACL share > threshold fails before transform; missing CSV names path | fail | I `:175-178` `"2 of 4"`, `len(quarantine())==2`, no views; `:185-188` just above (1 of 4 = 25% vs `24`): `guarantee == "quarantine threshold"`, `"1 of 4" in err.detail`, `len(quarantine()) == 1`, `views() == []`; `:194` equal passes; `:105-107` `CSV_REL in detail`, `views() == []` | PASS (N17 now killed) |

### P1: PII and ownership

| AC | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| MK-21 no owner / domain differs | refuse naming contract | U `test_policies.py:88` `"products.v1.odcs.yaml","owner"`; `:99` `"'ordering'","'catalog'"`; `:171` via `enforce` | PASS |
| MK-22 classification missing/outside set | refuse naming property | U `:118,:124` `"products.email"` (+ `secret-sauce`); E `:258` `"governance policy","products.v2.odcs.yaml","unit_price","classification"` | PASS |
| MK-23 `pii: true` and not `restricted` | refuse naming property | U `:130` `"products.email","restricted"`; `:133` non-pii may be internal; `:184` ACL covered | PASS |
| MK-24 quarantined PII column holds SHA-256 hex | 64-char digest = sha256(value) | I `test_quarantine.py:106-108` `len==64`, `== hashlib.sha256(b"ana@x.io").hexdigest()`, raw absent; `:114` null stays null; `test_acl.py:165` `email == expected and len(email) == 64`; `test_gate.py:175` | PASS |

### P2 / P3

| AC | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| MK-28 republished upstream PII without flag refused | names both contracts + property | U `test_policies.py:215-217` `products.v1.odcs.yaml`, `customers.v1.odcs.yaml`, `ordering-customers`, `email`; E `:389` `"pii propagation","supplier_email","orders.v1.odcs.yaml","products.v2.odcs.yaml"`, `:390` no sales table | PASS on the cited outcomes; test strength gap: upstream `restricted` non-pii column not covered (N42 survives) |
| MK-29 one `ops.runs` row per port, success or failure; failed rows: `published_rows` = 0, staged ports keep input/quarantined, unstaged ports 0 | 12 columns; status; error null on success | I `test_runlog.py:59` columns; `:67-69` `(...,10,8,2,"published",None)`; `:77-78` failed row + error. E `:209` `(3,2,1,"published",None)`; audit failed `:342` `== [("products_v2.products",4,0,1,err...)]`; over-threshold `:349` `(…,0,0,0,err)` while `:350` quarantine `== [(1,)]`; later contract failed `:358-361` `("products_v1.products",4,0,1)` + `("products_v2.products",0,0,0)`; feed failure `:280` `(…,0,0,0,err)`; mixed `:438-440` published/failed per port. M40, M48, M67, N09, N10 killed | PASS |
| MK-30 summary line per port | exact format | I `test_runlog.py:89-92` exact lines, `:96` `FAILED: boom`; E `:203` exact, `:436-437` `== "products.products_v1.products v1.0.0: published 3, quarantined 1"`, `startswith("...v2.0.0: FAILED: ")` | PASS / GAP-P (G3 reason text) |
| MK-31 breaking + same major fails; bump/none passes | exit 1/0 | I `test_versioning.py:66-72` exit 1, `PRICE in out`, `"NOT allowed (major stays 1)"`; `:77-81` exit 0 `"allowed (major 1 → 2)"`; `:86-88` additive; `:97` `python -m` rc 1 | PASS / GAP-P (G8 wording) |
| MK-32 compare with copy at `main` (overridable); absent passes | per-file report | I `:133-136` default `main` exit 1; `:142-145` absent passes; `:152-153` `--ref v1` 1 vs `main` 0; `:157-158` unknown ref exit 1 | PASS |
| MK-33 warn when latest published run older than `frequency` | warning naming upstream and age; continue | I `test_inputs.py:272-274` `"catalog-products","3 days"`, `bound.rows == 2`; `:282,290,297` no warn; `:305-307` failed runs ignored; `:316-317` same-domain | PASS on the cited outcomes / GAP-P (G1); test strength weak at the boundary, units and age text (N23, N24, N26, N27 survive) |

### Edge cases

| Edge case | `file:line` + assertion | Result |
| --- | --- | --- |
| Zero rows publishes an empty table | I `test_gate.py:330-331` `staged == []`, `(0,0,0)`; E `:232-233` `[(0,)]`, `(0,0,0,"published")` | PASS |
| Quarantine table created on first quarantine | I `test_quarantine.py:55-61`, `:122` `count == (0,)` even with 0 flagged | PASS |
| Transform SQL raises: MK-14, quote DuckDB error + file | I `test_gate.py:338-339` `str(sql_file) in d and "nope" in d`; E `:287` `"transform","no_such_column","products.sql"` | PASS |
| Two contracts: build+stage all, audit+publish in file-name order; earlier stays published | E `:428,433-434` v1 gains A5, v2 unchanged; `:436-440`; `:452-454` all built before any published, both logged failed | PASS |
| Same input name twice refused | U `test_policies.py:159`; E `:398` `"governance policy","input 'products'"` | PASS |

**Status**: 33/33 ACs and 5/5 edge cases have a `file:line` citation whose asserted value equals the spec outcome (MK-11 and MK-18 now also assert the just-above-threshold margin) (payload/conjunction rule satisfied: payload JSON, counts, error text, and published tables are asserted on value, not on call occurrence). The three user-settled decisions (MK-07 full match, MK-10 NULLs, MK-29 failed counts) each have value-asserting tests.

---

## Discrimination Sensor

**Sensor depth**: EXPANDED (critical-path library). Scratch copy `git archive HEAD` in the scratchpad with its own `.venv` (`uv sync --all-packages`); baseline in the copy 249 passed; every mutant ran `uv run --no-sync pytest meshkit/tests -q -x` after asserting `meshkit.__file__` resolves inside the copy; the file was restored after each mutant. Real tree never touched. Mutation script: scratchpad `mutate3.py` (each mutation applied only when its pattern matched exactly once).

### Part A: iteration-2 survivors and a sample of earlier killed mutants, re-run at HEAD

| # | File | Mutation | Now | First failing test |
| --- | --- | --- | --- | --- |
| N17 | acl.py:87 | ACL breaker `> threshold` -> `> threshold + 1` | **Killed** | `test_acl.py::test_a_share_just_above_the_threshold_fails` |
| N18 | gate.py:81 | output breaker `> threshold` -> `> threshold + 1` | **Killed** | `test_gate.py::test_a_share_just_above_the_threshold_trips_the_breaker` |
| M07 | gate.py:88 | completeness `!=` -> `<` | Killed | `test_gate.py::test_a_quarantine_that_writes_extra_rows_fails_the_completeness_check_too` |
| M50 | rules.py:103 | `regexp_full_match` -> `regexp_matches` | Killed | `test_rules.py::test_an_unanchored_pattern_must_match_the_whole_value` |
| M44 | rules.py:105 | `<=` compiled as `<` | Killed | `test_rules.py::test_upper_bounds_inclusive_and_exclusive_at_the_edge` |
| M59 | gate.py:99 | dataset rules count quarantined rows | Killed | `test_gate.py::test_duplicate_primary_key_fails_naming_column_and_one_value_and_stages_nothing` |
| M40 | product.py:128 | failed ports log staged `published_rows` | Killed | `e2e::test_a_failed_audit_logs_zero_published_rows_and_the_counts_it_reached` |
| N13 | acl.py:95 | ACL view includes quarantined rows | Killed | `e2e::test_a_clean_run_publishes_gates_and_logs_every_port` |
| M29 | audit.py:17 | `error` audit result not treated as failed | Killed | `test_audit.py::test_an_audit_that_cannot_run_fails_instead_of_passing_unaudited` |
| N06 | rules.py:67 | `primaryKeyPosition` ignored | Killed | `unit/test_rules.py::test_composite_primary_key_is_ordered_by_primary_key_position` |
| N16 | gate.py:100 | duplicate needs 3 occurrences | Killed | `e2e::test_a_duplicate_primary_key_publishes_nothing` |
| N11 | rules.py:52 | `required: true` not enforced | Killed | `test_acl.py::test_rule_violations_are_quarantined_with_the_first_violated_rule` |
| N12 | rules.py:94 | `literal` does not escape single quotes | Killed | `test_gate.py::test_clean_rows_are_staged_in_contract_column_order_and_counted` |

13 re-run, 13 killed (rules, gate, acl, audit, product); publish, versioning, inputs, runlog, quarantine and policies are covered by Part B.

### Part B: NEW mutations on behaviours not hit in iterations 1-2

| # | File:line | Mutation | Result | First failing test / note |
| --- | --- | --- | --- | --- |
| N19 | runlog.py:44 | summary drops the `v` before the version | Killed | `e2e::test_a_clean_run_publishes_gates_and_logs_every_port` |
| N20 | runlog.py:46 | summary `published N, quarantined M` loses the comma | Killed | same |
| N21 | runlog.py:48 | `FAILED:` -> `failed:` | Killed | `e2e::test_contracts_publish_in_file_name_order_...` |
| N22 | runlog.py:53 | warning prefix `meshkit: warning:` -> `meshkit:` | Killed | `test_acl.py::test_an_extra_header_column_warns_naming_it_and_is_ignored` |
| N23 | inputs.py:26 | freshness unit alias `h` mapped to days | **SURVIVED** | 249 passed |
| N24 | inputs.py:27 | freshness unit alias `days` mapped to hours | **SURVIVED** | 249 passed |
| N25 | inputs.py:113 | age printed as `days + 1` | Killed | `test_inputs.py::test_a_stale_upstream_warns_once_naming_it_and_its_age_and_still_binds` |
| N26 | inputs.py:115 | age in hours divided by minutes | **SURVIVED** | 249 passed |
| N27 | inputs.py:135 | stale threshold `value` -> `value + 1` units | **SURVIVED** | 249 passed |
| N28 | inputs.py:132 | freshness counts failed runs as publishes | Killed | `test_inputs.py::test_only_the_latest_published_run_counts` |
| N29 | inputs.py:64 | `retired` status no longer refused | Killed | `test_inputs.py::test_a_retired_upstream_fails_naming_it_before_creating_any_view` |
| N30 | inputs.py:67 | deprecated warning drops the successor | Killed | `test_inputs.py::test_a_deprecated_upstream_warns_naming_it_and_its_successor_then_binds` |
| N31 | inputs.py:66 | `deprecated` status no longer warns | Killed | same |
| N32 | quarantine.py:16 | PII column not hashed in the payload | Killed | `test_acl.py::test_a_quarantined_pii_value_is_stored_as_its_sha256_hex` |
| N33 | quarantine.py:16 | hash decided by `classification == restricted`, not `pii` | Killed | same |
| N34 | quarantine.py:16 | `md5` instead of `sha256` | Killed | same |
| N35 | acl.py:56 | extra-header warning dropped | Killed | `test_acl.py::test_an_extra_header_column_warns_naming_it_and_is_ignored` |
| N36 | acl.py:57 | extra-header warning drops the column names | Killed | same |
| N37 | versioning.py:106 | default `--ref` `main` -> `master` | Killed | `test_versioning.py::test_an_in_place_breaking_edit_fails_against_main_by_default` |
| N38 | versioning.py:48 | unchanged major counts as bumped (`>` -> `>=`) | Killed | `test_versioning.py::test_a_removed_property_with_the_same_major_fails_and_lists_it` |
| N39 | versioning.py:45 | breaking filter `== ERROR` -> `!= WARNING` | Killed | same |
| N40 | versioning.py:70 | a file absent at the ref reports a breaking change | Killed | `test_versioning.py::test_a_contract_absent_at_the_ref_passes_as_new` |
| N41 | policies.py:124 | propagation also flags a column already declared `pii` | Killed | `unit/test_policies.py::test_republishing_a_pii_column_declared_pii_passes` |
| N42 | policies.py:118 | upstream "pii names" taken from `classification == restricted` instead of `pii: true` | **SURVIVED** | 249 passed |
| N43 | policies.py:21 | owner check accepts any team member | Killed | `unit/test_policies.py::test_ownership_requires_a_team_member_with_role_owner[team1]` |
| N44 | policies.py:68 | `pii` + `internal` allowed (only `public` refused) | Killed | `unit/test_policies.py::test_pii_property_that_is_not_restricted_is_refused` |
| N45 | publish.py:27 | mid-swap failure not rolled back | Killed | `test_publish.py::test_failure_mid_swap_leaves_every_old_table_intact` |
| N46 | publish.py:18 | swap not inside a transaction | Killed | same |
| N47 | publish.py:24 | staging schema not dropped after swap | Killed | `e2e::test_a_clean_run_publishes_gates_and_logs_every_port` |
| N48 | product.py:136 | staging not discarded on failure | Killed | `e2e::test_a_failing_contract_check_in_the_audit_publishes_nothing` |
| N49 | contract.py:102 | default threshold 100 -> 99 | Killed | `test_acl.py::test_a_cast_failure_is_reported_before_the_contracts_row_rules` |
| N50 | gate.py:81 | breaker without the zero-input guard (divide by zero) | Killed | `e2e::test_an_empty_transform_result_publishes_an_empty_table` |

**Result**: **Part A 13/13 killed; Part B 32 injected (N19-N50), 27 killed, 5 survived.** Total 45 injected, 40 killed, 5 survived. None of the 5 is an equivalent mutant: each changes observable behaviour the spec describes.

### Survivors (all NEW; test-only fixes)

1. **N27 - freshness threshold has no near-limit test** (MK-33). Every stale case is at least 2 days old against a 1-day promise (`test_inputs.py:249-250` age `3d1h`, `:270` `2d1h`), the fresh case is 2 hours. A check that tolerates up to one extra promised period (promise 1 d, run 1.5 d old) passes everything. Same class as iteration 2's breaker margin (L-011). Fix: one case with age between the promise and twice the promise (e.g. 36 h against `1 d`) must warn.
2. **N23 / N24 - freshness unit aliases untested** (MK-33). Only `unit: "d"` is ever used (`test_inputs.py:244` `DAILY`); the `h`, `hour(s)`, `days`, `min*`, `w*` aliases of `_UNITS` (`inputs.py:24-29`) are never exercised, so mapping `h` to days or `days` to hours passes. Fix: a parametrized test over the supported units, each with an age just above one promised unit that warns and one just below that does not.
3. **N26 - age rendering for hours and minutes untested** (MK-33 "naming ... the age"). Only the `N days` branch is asserted (`test_inputs.py:273,297`); `_age` hours/minutes branches (`inputs.py:114-116`) are unasserted. Fix: stale cases of a `1 h` promise asserting the `"N hours"` and `"N minutes"` text.
4. **N42 - PII propagation keyed on classification not asserted against** (MK-28). The only upstream PII column in the fixture is also `restricted` (`test_policies.py:36`), and the "republished freely" case uses a `public` column (`:32`, `:218-220`), so deciding "pii" from `classification == restricted` passes. Fix: an upstream column that is `restricted` but not `pii: true` must be republishable without the flag.

## Spec-Precision Gaps

Resolved since iteration 1 (user decisions in spec.md): G4/G5 MK-10 NULLs and quarantined rows (spec + design + tests), G6 MK-07 pattern match mode (full match), G7 MK-29 failed-row counts. No new gap introduced by the decisions: the NULL-in-composite-PK and full-match semantics are stated outcomes, and the unchanged design table now matches `product.py` (lint/policy failures open the database to log; unloadable contracts get no row).

Still open (unchanged since iterations 1-2, not blocking):

| # | AC | Gap |
| --- | --- | --- |
| G1 | MK-33 | `frequency` unit vocabulary and age format (`"3 days"`) are meshkit's own; other units disable the check silently (`inputs.py:24-29,111-116`; `test_inputs.py:273`). N23/N24/N26 survive partly because of this gap, but a unit that meshkit does accept is still behaviour worth pinning |
| G2 | MK-17 | ACL quarantine payload typed vs raw CSV text unspecified (implementation: raw; `acl.py:80-85`, `test_acl.py:138`); reason text `"qty must be a integer"` ungrammatical but unspecified |
| G3 | MK-30 | `FAILED: <reason>` is the whole error text (repeats product/port/contract); `<port>` = `<schema>.<object>` is design-only (`runlog.py:48`, `test_run_product.py:437`) |
| G8 | MK-31 | "listing the breaking changes" has no format; tests assert meshkit's own phrases (`versioning.py:79-88`, `test_versioning.py:69,79`) |
| G9 | MK-14 | Spec says the message names the port; lint/policy/input-contract failures occur before any port exists (`test_run_product.py:245,258`) |
| G10 | MK-21/22/23 | Violations are aggregated in one `governance policy` error; spec silent on aggregate vs first-only (`policies.py:152-153`) |

Minor observation: the ACL path shares `row_rules`/`predicate_sql`, so full-match applies to ACL contracts too (MK-17 refers to the MK-07 set); there is no ACL-specific pattern test, covered only through the shared compiler.

---

## Code Quality

| Principle | Status |
| --- | --- |
| Minimum code / no scope creep | PASS - fix commits touch `gate.py` (+4 lines), `rules.py` (1 token), tests and docs only; `4c97324` is test-only |
| Surgical changes | PASS - `git diff dde431c..HEAD` = 2 src files, 4 test files, spec/design |
| Matches patterns | PASS |
| Spec-anchored outcome check | PASS; 6 spec-precision gaps remain (G1-G3, G8-G10) |
| Per-layer Coverage Expectation | PASS - pure modules unit, DuckDB modules integration, orchestration e2e with happy + each failure kind |
| Every test maps to a spec AC / edge case / done-when | PASS - new tests map to MK-07, MK-10, MK-11, MK-12, MK-13, MK-18, MK-29, MK-01/02 |
| Documented guidelines | none - strong defaults applied |

---

## Fix Plans

1. **Fix 1 (Minor, test-only, MK-33)** - In `test_inputs.py`: add a stale case between one and two promised periods (e.g. run 36 h old against `1 d`) that must warn (kills N27); parametrize freshness over the supported unit aliases (`h`, `hour`, `hours`, `d`, `day`, `days`, `min`, `w`...) with one age just over and one just under the promise (kills N23, N24); assert the `"N hours"` and `"N minutes"` age text (kills N26).
2. **Fix 2 (Minor, test-only, MK-28)** - In `test_policies.py`: an upstream `restricted` column without `pii: true` republished without the flag must pass `pii_propagation` (kills N42).

Iteration budget: this was iteration 3 of 3, so these are escalated to the user rather than re-verified automatically.

---

## Requirement Traceability Update (recommended; spec.md not modified by the Verifier)

| Requirement | Previous | New |
| --- | --- | --- |
| MK-01..MK-27, MK-29..MK-32 | Needs fix / Pending | Verified |
| MK-11, MK-18 | Needs fix (N17/N18) | Verified (killed at HEAD) |
| MK-28 | Verified | Verified, with a test-strength gap (N42) |
| MK-33 | Verified | Needs fix (N23, N24, N26, N27) |

---

## Summary

**Overall**: FAIL (Minor) - iteration 3 of 3; 2 test-only fix tasks escalated to the user.

**Spec-anchored check**: 33/33 ACs and 5/5 edge cases matched the spec with `file:line` evidence; 6 pre-existing spec-precision gaps remain (G1-G3, G8-G10), non-blocking.
**Sensor**: 45 injected (13 earlier-mutant re-runs + 32 new), 40 killed, 5 survived (N23, N24, N26, N27, N42). N17 and N18 killed.
**Gate**: 249 passed, 0 failed, 0 skipped.
**Lessons**: recorded for the new surviving mutants (see `.specs/LESSONS.md`).
