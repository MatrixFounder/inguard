---
id: Q-16
type: known-issue
status: fixed
opened_at: 2026-12-02
category: quality
severity: SEV-4
slug: q-16-p-4-orphan-tests-read-zero-cpu-from-an-ended-child
resolved_at: 2026-12-02
resolved_by: orchestrator test fix on the task branch (maximum of the CPU readings)
---
# Q-16: P-4 orphan tests read zero CPU from an ended child

> **Resolved 2026-12-02.** Both orphan tests (`ts/test/rules-probe-orphan.test.mjs`,
> `python/tests/test_rules_probe_orphan.py`) keep the maximum of the child's CPU readings instead of
> the last one. CPU time only grows, so the maximum is the true last value; a reading of an
> already-ended child no longer replaces it. The limit checks (`>= N - 1`, `<= N + 2`) are unchanged.

The TS orphan test failed once in the Task 002-23 integration regression on the developer host: `orphan ended at 0 CPU-s, before N - 1 = 8: limit too low or worker died early`. The test kills the parent only after the child has reached 0.3 CPU-s, so a last reading of 0 cannot be the child's real CPU time.

Cause: the verdict loop checks `alive(child)` and then reads `ps -o time=`. When the child reaches its `RLIMIT_CPU` limit between the two calls, it is a zombie at the read, and macOS `ps` reports `0:00.00` for it. The loop assigned that reading to `last` (`last = c`), the next `alive()` returned false, and the final assertion saw 0. The Python test had the same `last = c` assignment.
