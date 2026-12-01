---
id: Q-12
type: known-issue
status: fixed
opened_at: 2026-12-01
category: quality
severity: SEV-4
slug: q-12-rules-redos-probe-test-flakes-under-heavy-load
resolved_at: 2026-12-01
resolved_by: Task 002-16, commit ccd80c6
---
# Q-12: Rules ReDoS probe test flakes under heavy load

> **Resolved 2026-12-01.** Cause: only the probe-only `chains-*` rules reach the subprocess probe, and
> their pack also holds a clean sibling rule. The sibling ran under a 0.4 s kill window and a 50 ms
> child-clock budget, so a starved child was reported as `redos_probe_timeout` or
> `redos_probe_exceeded`, and `errors.length === 1` failed. Both runtimes now use `probeMs: 300` and
> `startAllowanceMs: 1500` (a window of about 2 s); the 4000 ms elapsed check became a 60000 ms hang
> guard; a deterministic kill-path case (`probeMs: 1`, `startAllowanceMs: 0`) pins
> `redos_probe_timeout` at any load. Planted mutants that disable the probe turn TC-UNIT-02 red in
> both runtimes. Stress: 5 rounds of 4 parallel TS and 4 parallel Python copies, 40 of 40 passed.

`ts/test/rules.test.mjs` "TC-UNIT-02: subprocess ReDoS probe …" failed once during a Task 002-16 review mutant run. The load average was about 14: three worktree streams plus reviewer runs on one machine. The test passed when re-run alone and in two full unmutated runs. TASK 001 already widened its kill window (`startAllowanceMs: 20000`); the remaining sensitivity is to host load. Being fixed in the Task 002-16 follow-up (operator rule: close new issues now).
