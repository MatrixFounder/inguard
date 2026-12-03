---
id: Q-14
type: known-issue
status: fixed
opened_at: 2026-12-01
category: quality
severity: SEV-4
slug: q-14-rule-pack-lint-fails-under-heavy-load
resolved_at: 2026-12-01
resolved_by: Task 002-17, commit c0baddb
---
# Q-14: Rule-pack lint fails under heavy load

> **Resolved 2026-12-01.** A product defect, not only test exposure: the probe worker timed each rule
> on a wall clock (`process.hrtime` / `time.perf_counter`), so on a loaded host a clean bundled rule
> passed the 50 ms budget and was rejected with `redos_probe_exceeded` (reviewer, 112 CPU burners:
> 5 of 60 TS and 39 of 60 Python lints). The per-rule time is now child CPU time (Node
> `process.cpuUsage`, Python `time.process_time`); `REDOS_PROBE_MS = 50` and
> `START_ALLOWANCE_MS = 2000` are unchanged; the outer kill stays wall-clock and still rejects a
> non-CPU hang as `redos_probe_timeout` (2 to 5.4 s). After the change: 0 of 60 in both runtimes;
> all 35 lint fixtures rejected identically. Python lints the bundled packs once per test module.
> Architecture amendment 8 records the clock. Residual: the wall-clock outer kill, about 4x margin
> at load average 205.

During the Task 002-17 review, `python/tests/test_rules.py::test_lint_rejects_gap_literal` failed on 3 parametrizations while four mutant runs were in parallel; the mutant touched only the sweep script, so the failure is load-related. Each parametrization runs `lint_rule_pack` over the bundled `en-core` and `ru-core` packs, which can reach the isolated subprocess ReDoS probe (`REDOS_PROBE_MS = 50`, `START_ALLOWANCE_MS = 2000`; AC-6.5). Unloaded, each runs in 0.08 s. Open question: whether the default probe budget can reject a clean bundled rule on a loaded host (CI gate 4 runs the lint), or only the test is exposed. Fix routed to stream s3 with the Task 002-17 follow-up (operator rule: close new issues now).
