---
id: WI-9
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-9-full-set-parity-tests-for-unicode-derived-sets
effort: S
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-9: Full-set parity tests for Unicode-derived sets

> **Resolved 2026-12-03 (TASK 002).** Acceptance criterion AC-10.7 passed in Task 002-21: both
> runtimes sweep all code points for the `White_Space` and `Cf` trim set and the JS `\s` class; CI
> run 46715044706, including the three gate 3 Unicode entries.

Add full code-point sweeps comparing TS and Python for the White_Space ∪ Cf trim set and the JS `\s` class used by the portable regex dialect.
