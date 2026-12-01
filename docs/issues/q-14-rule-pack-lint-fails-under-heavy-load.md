---
id: Q-14
type: known-issue
status: open
opened_at: 2026-12-01
category: quality
severity: SEV-4
slug: q-14-rule-pack-lint-fails-under-heavy-load
---
# Q-14: Rule-pack lint fails under heavy load

During the Task 002-17 review, `python/tests/test_rules.py::test_lint_rejects_gap_literal` failed on 3 parametrizations while four mutant runs were in parallel; the mutant touched only the sweep script, so the failure is load-related. Each parametrization runs `lint_rule_pack` over the bundled `en-core` and `ru-core` packs, which can reach the isolated subprocess ReDoS probe (`REDOS_PROBE_MS = 50`, `START_ALLOWANCE_MS = 2000`; AC-6.5). Unloaded, each runs in 0.08 s. Open question: whether the default probe budget can reject a clean bundled rule on a loaded host (CI gate 4 runs the lint), or only the test is exposed. Fix routed to stream s3 with the Task 002-17 follow-up (operator rule: close new issues now).
