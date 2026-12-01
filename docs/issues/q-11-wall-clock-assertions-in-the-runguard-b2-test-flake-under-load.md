---
id: Q-11
type: known-issue
status: fixed
opened_at: 2026-12-01
category: quality
severity: SEV-4
slug: q-11-wall-clock-assertions-in-the-runguard-b2-test-flake-under-load
resolved_at: 2026-12-01
resolved_by: Task 002-12, commit 72e57ff
---
# Q-11: Wall-clock assertions in the runGuard B2 test flake under load

> **Resolved 2026-12-01.** B2 now asserts counted work (hits, windows sent, tokenizer characters and
> calls) as the primary check, plus a secondary CPU-time ratio over interleaved runs (small, big,
> small, big, small, big; minima; TS bound 6.5, Python 8.5). B2b counts the overlap step's
> comparisons and `toSrc` reads against a brute-force oracle; B2c checks the isolated overlap step at
> 32x sizes (a quadratic step gives about 1000x, the bounds are 120 / 110), with a 60 s test timeout
> in TS and a CPU alarm in Python. Every other run-guard wall-clock assertion was converted: fake
> budget clocks, recorded timer delays (`[100, 350]` in TS, `wait_for` `[0.1]` in Python), CPU time
> with separate hang guards. Reviewer load runs (load average up to 270): 0 failures.

`ts/test/run-guard.test.mjs` test "B2 (esm): L1 window overlap scales linearly on a giant unit (32 KB vs 128 KB)" asserts `big.ms < 3000` and `big.ms < max(small.ms, 20) * 6`. On 2026-12-01 it failed once in a full `npm test` run while three TASK 002 worktree streams ran full suites on the same machine, and passed three of three runs alone. The test guards a real property (linear overlap work), but wall-clock ratios depend on host load. A fix counts work instead of time (for example the number of windows or tokenizer calls for 4x the input) or measures the ratio over the best of several runs.
