# LESSONS - auto-maintained by scripts/lessons.py

> Machine-owned. Do NOT hand-edit. Changes are overwritten on the next `lessons.py` write.
> Canonical state lives in `.specs/lessons.json`. Edit lessons only via the script.
> promote_threshold=2 distinct features · window_days=45 · quarantine_threshold=2

## Confirmed (load these at Plan/Checks)

Corroborated across multiple features. Safe to apply as guidance.

_none_

## Candidates (under observation - do NOT load as guidance yet)

Seen once or not yet corroborated. Tracked, not trusted.

### L-001 - Assert the exact-edge value for every inclusive and exclusive bound, upper as well as lower, not just one side
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `rules` · harmful: 0
- features: meshkit
- evidence: M44/M49 meshkit/src/meshkit/rules.py:105 (validation.md) (rules)
- last seen: 2026-10-25T23:35:25Z

### L-002 - Test the fail-closed path when an external engine returns an error result instead of a failed one
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `audit` · harmful: 0
- features: meshkit
- evidence: M29 meshkit/src/meshkit/audit.py:17 (validation.md) (audit)
- last seen: 2026-10-25T23:35:25Z

### L-003 - Prove a stage runs before data is read by feeding input that would leave a visible trace if the stage ran late
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `orchestration` · harmful: 0
- features: meshkit
- evidence: M70/M71 meshkit/src/meshkit/product.py:81-83 (validation.md) (orchestration)
- last seen: 2026-10-25T23:35:25Z

### L-004 - Cover dataset-level checks with a case where an already-excluded row duplicates a retained row
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `gate` · harmful: 0
- features: meshkit
- evidence: M59 meshkit/src/meshkit/gate.py:98 (validation.md) (gate)
- last seen: 2026-10-25T23:35:25Z

### L-005 - Test both directions of every not-equal guard, fewer and more
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `gate` · harmful: 0
- features: meshkit
- evidence: M07 meshkit/src/meshkit/gate.py:88 (validation.md) (gate)
- last seen: 2026-10-25T23:35:25Z

### L-006 - Spec the accepted unit vocabulary and the output format wherever code parses or prints a duration
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-33 inputs.py:24-29 (validation.md G1) (spec)
- last seen: 2026-10-25T23:35:25Z

### L-007 - Spec how NULLs and already-quarantined rows count in uniqueness checks
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-10 gate.py:97-99 (validation.md G4) (spec)
- last seen: 2026-10-25T23:35:25Z

### L-008 - Spec the match mode of pattern constraints, full match or partial
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-07 rules.py:103 (validation.md G6) (spec)
- last seen: 2026-10-25T23:35:26Z

### L-009 - Spec whether a quarantine payload holds raw input values or typed values
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-17 acl.py:80-85 (validation.md G2) (spec)
- last seen: 2026-10-25T23:35:26Z

### L-010 - Spec the counts a failed run-log row records
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-29 product.py:128 (validation.md G7) (spec)
- last seen: 2026-10-25T23:35:26Z

### L-011 - Test a percentage breaker with a share just above the limit, not only equal to it and far above
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `gate` · harmful: 0
- features: meshkit
- evidence: N17/N18 meshkit/src/meshkit/gate.py:79 acl.py:90 (validation.md iteration 2) (gate)
- last seen: 2026-10-26T11:30:09Z

### L-012 - Test an age or staleness threshold with a value between one and two limits, not only far beyond it
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `inputs` · harmful: 0
- features: meshkit
- evidence: N27 inputs.py:135 (validation.md iteration 3) (inputs)
- last seen: 2026-10-26T11:43:16Z

### L-013 - Exercise every accepted unit alias and every rendering branch of a parsed duration, not just the one used in the fixture
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `inputs` · harmful: 0
- features: meshkit
- evidence: N23/N24/N26 inputs.py:24-29,111-116 (validation.md iteration 3) (inputs)
- last seen: 2026-10-26T11:43:16Z

### L-014 - When a rule keys on a declared flag, include a case where a correlated attribute is set without the flag
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `policies` · harmful: 0
- features: meshkit
- evidence: N42 policies.py:118 (validation.md iteration 3) (policies)
- last seen: 2026-10-26T11:43:16Z

### L-015 - Assert every contract-declared pattern and numeric bound by reading the contract or planting a violating row, not only property names, PII flags and classification on clean data
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `contracts` · harmful: 0
- features: bakehouse-mesh
- evidence: M20/M44-M48 ordering/franchises/contracts/franchises.v1.odcs.yaml products.v2.odcs.yaml (validation.md F2) (contracts) (+1 more)
- last seen: 2026-10-26T16:53:01Z

### L-016 - Compare every file a demo restores, including git-ignored generated inputs, not only database row counts and git status
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `demos` · harmful: 0
- features: bakehouse-mesh
- evidence: M16 demos/supplier_rename.py (validation.md F1) (demos)
- last seen: 2026-10-26T14:45:43Z

### L-017 - Pin every task a spec requires, with the command text that carries its behaviour, not only the tasks other tests execute
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `taskfile` · harmful: 0
- features: bakehouse-mesh
- evidence: M34/M35/M37/M38 Taskfile.yml (validation.md F3) (taskfile)
- last seen: 2026-10-26T14:45:43Z

### L-018 - Spec how a no-source-vocabulary rule treats published names that equal the source names in another case
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: BH-07 test_ingredients.py:80-83 (validation.md G1) (spec)
- last seen: 2026-10-26T14:45:43Z

### L-019 - Spec the column names of internal operational tables that tests and generators both read
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: BH-08/BH-01 recipe_book and till column names (validation.md G3, G4) (spec)
- last seen: 2026-10-26T14:45:43Z

### L-020 - Define what counts as rule logic when a spec forbids it, so a scanner is not built on heuristics
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: BH-17 tests/test_mesh.py:40-76 (validation.md G8) (spec)
- last seen: 2026-10-26T14:45:43Z

### L-021 - Name the exact command or tool a demo or check must run when the spec says a check fails
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: BH-21(b)/BH-22 demos/upstream_break.py:60-70 (validation.md G9) (spec)
- last seen: 2026-10-26T14:45:43Z

### L-022 - Spec whether a clean-tree check is absolute or before-and-after and whether ignored files count
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: Success criteria git status clean, demos restore (validation.md G10) (spec)
- last seen: 2026-10-26T14:45:43Z

### L-023 - Spec the input scope and the measure (published or source rows, sum or count) of a derived metric
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: BH-11/BH-13 customer scope and quantity measure (validation.md G6, G7) (spec)
- last seen: 2026-10-26T14:45:43Z

### L-024 - Spec a tolerance range for any sampled proportion a test asserts
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: BH-01/BH-03 opt-in ratio test_customers_sample.py:49 (validation.md G5) (spec)
- last seen: 2026-10-26T14:45:43Z

### L-025 - Assert the exact threshold value the spec states by reading the contract, since a demo that breaches it far above only proves the breaker trips
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `contracts` · harmful: 0
- features: bakehouse-mesh
- evidence: N23 ordering/transactions/contracts/transactions.v1.odcs.yaml (validation.md F5) (contracts)
- last seen: 2026-10-26T16:53:01Z

### L-026 - Make an interrupt test change state before the signal and compare that state after, so a skipped restore step cannot pass on an untouched mesh
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `demos` · harmful: 0
- features: bakehouse-mesh
- evidence: N24 demos/quarantine.py (validation.md F4) (demos)
- last seen: 2026-10-26T16:53:01Z

### L-027 - Spec every contract quarantine threshold, not only the one a demo exercises
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: bakehouse-mesh
- evidence: BH-03/BH-07 thresholds (validation.md G12) (spec)
- last seen: 2026-10-26T16:53:01Z

### L-028 - When a second implementation must match SQLite's tokenizer, derive its tables from SQLite itself and prove parity over every code point, not over the ASCII words in the data.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `meshportal` · harmful: 0
- features: discoverability
- evidence: verification.md finding 1, C67 (meshportal)
- last seen: 2026-11-01T18:31:51Z

### L-029 - A contract field read as a number must yield a no-promise result on a non-numeric or missing value, never raise.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `meshkit/contract` · harmful: 0
- features: discoverability
- evidence: verification.md finding 2, C68 (meshkit/contract)
- last seen: 2026-11-01T18:31:51Z

### L-030 - An error about a reference that does not resolve names the file and field that declare it, not only the missing target.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `meshportal` · harmful: 0
- features: discoverability
- evidence: verification.md finding 3, C69 (meshportal)
- last seen: 2026-11-01T18:31:51Z

### L-031 - Assert per-item counts in order, not only their sum.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `tests` · harmful: 0
- features: discoverability
- evidence: verification.md finding 4, C36 (tests)
- last seen: 2026-11-01T18:31:51Z

### L-032 - Test a time threshold on both sides: at the promise and one unit past it.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `tests` · harmful: 0
- features: discoverability
- evidence: verification.md finding 5, C29 (tests)
- last seen: 2026-11-01T18:31:51Z

### L-033 - Test a re-show through the path the app takes: a node hidden by a filter and shown again, not only one that was never shown.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `tests` · harmful: 0
- features: lineage-graph
- evidence: verification.md finding 1, C11, C40 (tests)
- last seen: 2026-11-01T23:03:25Z

### L-034 - Walk a press with a few pixels of jitter, mouse and touch: a synthesized press that never moves hides a tap threshold that is too tight.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `ui` · harmful: 0
- features: lineage-graph
- evidence: verification.md finding 2, C41 (ui)
- last seen: 2026-11-01T23:03:25Z

### L-035 - Test a text reader on the forms real files take: a subheading before the paragraph, a list, a fence, an underlined title, a BOM.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `parsing` · harmful: 0
- features: lineage-graph
- evidence: verification.md finding 3, C42 (parsing)
- last seen: 2026-11-01T23:03:25Z

### L-036 - Prove a group rule on a group of more than one member.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `tests` · harmful: 0
- features: lineage-graph
- evidence: verification.md finding 4, C43 (tests)
- last seen: 2026-11-01T23:03:25Z

### L-037 - Run the failure path under a stub instead of reading the source for its message.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `tests` · harmful: 0
- features: lineage-graph
- evidence: verification.md finding 5, C33 (tests)
- last seen: 2026-11-01T23:03:26Z

### L-038 - A product publishes all its contracts or none, so a criterion that one major still publishes while another quarantines must name the circuit-breaker case.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `meshkit` · harmful: 0
- features: cookie-identity
- evidence: AC 12, C34 (meshkit)
- last seen: 2026-11-02T00:59:24Z

### L-039 - A layout guarantee tested on N items must say N, not 'however many'; test the next size up before claiming more.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `meshportal` · harmful: 0
- features: cookie-identity
- evidence: C33, graph.js (meshportal)
- last seen: 2026-11-02T00:59:24Z

### L-040 - When a test fixture's edge case is replaced, keep a fixture row for every rule the transform still enforces.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `tests` · harmful: 0
- features: cookie-identity
- evidence: C22, test_supply_risk_isolated.py (tests)
- last seen: 2026-11-02T00:59:24Z

### L-041 - A grep proof of a doc criterion must check every fact the criterion lists, counts included.
- signal: `weak_test` · recurrence: 1 feature(s) · scope: `docs` · harmful: 0
- features: cookie-identity
- evidence: C29 (docs)
- last seen: 2026-11-02T00:59:24Z

### L-042 - Adding a node, port or edge to the mesh moves every portal test pinned to real-mesh values; plan the re-pinning as a reader, never as 'passes unchanged'.
- signal: `spec_deviation` · recurrence: 1 feature(s) · scope: `meshportal` · harmful: 0
- features: cookie-identity
- evidence: C28 (meshportal)
- last seen: 2026-11-02T00:59:24Z

## Quarantined (failed when applied - ignore)

A confirmed lesson that recurred alongside failure. Kept for the maintainer to review.

_none_
