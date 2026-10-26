# LESSONS — auto-maintained by scripts/lessons.py

> Machine-owned. Do NOT hand-edit. Changes are overwritten on the next `lessons.py` write.
> Canonical state lives in `.specs/lessons.json`. Edit lessons only via the script.
> promote_threshold=2 distinct features · window_days=45 · quarantine_threshold=2

## Confirmed (load these at Specify/Design)

Corroborated across multiple features. Safe to apply as guidance.

_none_

## Candidates (under observation — do NOT load as guidance yet)

Seen once or not yet corroborated. Tracked, not trusted.

### L-001 — Assert the exact-edge value for every inclusive and exclusive bound, upper as well as lower, not just one side
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `rules` · harmful: 0
- features: meshkit
- evidence: M44/M49 meshkit/src/meshkit/rules.py:105 (validation.md) (rules)
- last seen: 2026-10-25T23:35:25Z

### L-002 — Test the fail-closed path when an external engine returns an error result instead of a failed one
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `audit` · harmful: 0
- features: meshkit
- evidence: M29 meshkit/src/meshkit/audit.py:17 (validation.md) (audit)
- last seen: 2026-10-25T23:35:25Z

### L-003 — Prove a stage runs before data is read by feeding input that would leave a visible trace if the stage ran late
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `orchestration` · harmful: 0
- features: meshkit
- evidence: M70/M71 meshkit/src/meshkit/product.py:81-83 (validation.md) (orchestration)
- last seen: 2026-10-25T23:35:25Z

### L-004 — Cover dataset-level checks with a case where an already-excluded row duplicates a retained row
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `gate` · harmful: 0
- features: meshkit
- evidence: M59 meshkit/src/meshkit/gate.py:98 (validation.md) (gate)
- last seen: 2026-10-25T23:35:25Z

### L-005 — Test both directions of every not-equal guard, fewer and more
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `gate` · harmful: 0
- features: meshkit
- evidence: M07 meshkit/src/meshkit/gate.py:88 (validation.md) (gate)
- last seen: 2026-10-25T23:35:25Z

### L-006 — Spec the accepted unit vocabulary and the output format wherever code parses or prints a duration
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-33 inputs.py:24-29 (validation.md G1) (spec)
- last seen: 2026-10-25T23:35:25Z

### L-007 — Spec how NULLs and already-quarantined rows count in uniqueness checks
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-10 gate.py:97-99 (validation.md G4) (spec)
- last seen: 2026-10-25T23:35:25Z

### L-008 — Spec the match mode of pattern constraints, full match or partial
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-07 rules.py:103 (validation.md G6) (spec)
- last seen: 2026-10-25T23:35:26Z

### L-009 — Spec whether a quarantine payload holds raw input values or typed values
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-17 acl.py:80-85 (validation.md G2) (spec)
- last seen: 2026-10-25T23:35:26Z

### L-010 — Spec the counts a failed run-log row records
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `spec` · harmful: 0
- features: meshkit
- evidence: MK-29 product.py:128 (validation.md G7) (spec)
- last seen: 2026-10-25T23:35:26Z

### L-011 — Test a percentage breaker with a share just above the limit, not only equal to it and far above
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `gate` · harmful: 0
- features: meshkit
- evidence: N17/N18 meshkit/src/meshkit/gate.py:79 acl.py:90 (validation.md iteration 2) (gate)
- last seen: 2026-10-26T11:30:09Z

### L-012 — Test an age or staleness threshold with a value between one and two limits, not only far beyond it
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `inputs` · harmful: 0
- features: meshkit
- evidence: N27 inputs.py:135 (validation.md iteration 3) (inputs)
- last seen: 2026-10-26T11:43:16Z

### L-013 — Exercise every accepted unit alias and every rendering branch of a parsed duration, not just the one used in the fixture
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `inputs` · harmful: 0
- features: meshkit
- evidence: N23/N24/N26 inputs.py:24-29,111-116 (validation.md iteration 3) (inputs)
- last seen: 2026-10-26T11:43:16Z

### L-014 — When a rule keys on a declared flag, include a case where a correlated attribute is set without the flag
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `policies` · harmful: 0
- features: meshkit
- evidence: N42 policies.py:118 (validation.md iteration 3) (policies)
- last seen: 2026-10-26T11:43:16Z

## Quarantined (failed when applied — ignore)

A confirmed lesson that recurred alongside failure. Kept for the maintainer to review.

_none_
