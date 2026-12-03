---
id: WI-10
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-10-speed-up-the-ts-rules-probe-test
effort: S
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-10: Speed up the TS rules probe test

> **Resolved 2026-12-03 (TASK 002).** Acceptance criterion AC-12.6 passed in Task 002-34:
> `rules.test.mjs` TC-UNIT-02 runs the probe fixtures in parallel children. It took 28 s before and
> about 5 s after on the development host. In CI run 46908970488 it took 7.8 s (Node 22) and 14.0 s
> (Node 24) on the 2-vCPU runner. The 6 s target is not asserted.

`rules.test.mjs` TC-UNIT-02 takes ~15 s because each catastrophic fixture waits for the 2 s probe timeout; run fixtures in parallel or lower the budget in tests.
