---
id: L-11
type: known-issue
status: open
opened_at: 2026-12-01
category: logic
severity: SEV-4
slug: l-11-explicit-yaml-tags-on-rule-pack-scalars-diverge-between-runtimes
---
# L-11: Explicit YAML tags on rule-pack scalars diverge between runtimes

The TS loader parses rule packs with the YAML failsafe schema, so an explicit tag such as `!!null`, `!!int` or `!!bool` on a scalar still yields a string. The Python loader uses `SafeLoader`, which constructs the tagged type. A rule `description: !!null ""` therefore loads as `""` in TS and `None` in Python, and `!!int` / `!!bool` descriptions load as different types. Both runtimes load such packs; only the value differs. Found in the TASK 002 code review of Task 002-02 (MINOR-1), where the new `inguard.rules/1` gate briefly made Python reject a `!!null` description; that regression was reverted in the same task. A fix is to reject explicit `!!` tags on rule-pack and policy scalars in both runtimes, beside the TASK 002 YAML directive gate (rule C-13), with shared vectors.
