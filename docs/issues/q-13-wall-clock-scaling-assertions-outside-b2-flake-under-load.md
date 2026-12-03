---
id: Q-13
type: known-issue
status: fixed
opened_at: 2026-12-01
category: quality
severity: SEV-4
slug: q-13-wall-clock-scaling-assertions-outside-b2-flake-under-load
resolved_at: 2026-12-01
resolved_by: commit 3ea482e (stream s2), with the run-guard part in Task 002-12 (72e57ff)
---
# Q-13: Wall-clock scaling assertions outside B2 flake under load

> **Resolved 2026-12-01.** Every scaling or budget assertion in both test suites is load-robust:
> process CPU time (minimum of up to 4 runs, early stop, a 3x cumulative cap; interleaved minima for
> ratios) with separate wall-clock hang guards; product timeouts are pinned without wall-clock bounds
> (recorded timer delays, reference timers created around the product timer, a recorded `wait_for`
> timeout in Python, a finite slow drip for the HTTP total timeout); the healthz stall test compares
> against an independent control app. TC-UNIT-03 times cold analyses and counts subprocess spawns.
> The run-guard assertions were converted in Task 002-12. Stress: 24 of 24 runs with CPU burners;
> regression green at load average 78.

`python/tests/test_output.py::test_unit_adversarial_families_scale_linearly` (TC-UNIT-06: 2x input takes < 3x the time, best of 2, 100 ms floor) failed in the main-checkout regression after Task 002-19 integration, with the load average near 48 (three worktree streams plus reviewer mutant runs). It passed when re-run alone (12.4 s). In the same run the TS B2 test failed (Q-11, fix in review with Task 002-12). Earlier TS failures under load in the main checkout (after Task 002-24) and in the 002-19 developer's first run were not captured by name. Other wall-clock assertions in the suites: `python/tests/test_output.py:345`, `python/tests/test_assets.py:263@c0e2084`, `test_normalize.py:189`, `test_sidecar_core.py:721-738`, `test_detectors_http.py:1247`, `python/tests/test_core_policy_audit.py:930@c0e2084`, and their TS twins. Fix routed to stream s2 (operator rule: close new issues now): make every scaling or budget assertion load-robust (counted work as the primary check; CPU time, interleaved minima and headroom for a secondary time check), excluding the B2 test (Q-11, stream s1) and the rules tests (Q-14, stream s3).
