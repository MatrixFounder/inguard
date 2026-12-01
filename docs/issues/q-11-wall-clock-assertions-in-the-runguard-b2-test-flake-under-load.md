---
id: Q-11
type: known-issue
status: open
opened_at: 2026-12-01
category: quality
severity: SEV-4
slug: q-11-wall-clock-assertions-in-the-runguard-b2-test-flake-under-load
---
# Q-11: Wall-clock assertions in the runGuard B2 test flake under load

`ts/test/run-guard.test.mjs` test "B2 (esm): L1 window overlap scales linearly on a giant unit (32 KB vs 128 KB)" asserts `big.ms < 3000` and `big.ms < max(small.ms, 20) * 6`. On 2026-12-01 it failed once in a full `npm test` run while three TASK 002 worktree streams ran full suites on the same machine, and passed three of three runs alone. The test guards a real property (linear overlap work), but wall-clock ratios depend on host load. A fix counts work instead of time (for example the number of windows or tokenizer calls for 4x the input) or measures the ratio over the best of several runs.
