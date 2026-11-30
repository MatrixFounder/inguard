---
id: WI-10
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-10-speed-up-the-ts-rules-probe-test
effort: S
source: TASK 001 inguard v1 code reviews
---
# WI-10: Speed up the TS rules probe test

`rules.test.mjs` TC-UNIT-02 takes ~15 s because each catastrophic fixture waits for the 2 s probe timeout; run fixtures in parallel or lower the budget in tests.
