---
id: Q-15
type: known-issue
status: fixed
opened_at: 2026-12-01
category: quality
severity: SEV-4
slug: q-15-runguard-b2-cpu-ratio-bound-too-tight-on-ci-runners
resolved_at: 2026-12-01
resolved_by: orchestrator test fix on the task branch (bound 6.5 -> 12)
---
# Q-15: runGuard B2 CPU-ratio bound too tight on CI runners

> **Resolved 2026-12-01.** The secondary CPU-time check of the TS B2 test now allows 12x for 4x the input
> (quadratic growth would be about 16x). The primary, load-independent checks of B2 (counted hits,
> windows, tokenizer characters and calls) and the deterministic overlap checks B2b / B2c are
> unchanged.
> Verified by CI run 46718425301 on `3c818ab`: all jobs green.

CI run 46717367186 on `1e174d1` failed `gate 2 - typescript (node 24)` on "B2 (esm): L1 window overlap scales linearly on a giant unit (32 KB vs 128 KB)" with `4x input took 7.0728087370484465x CPU` against the bound 6.5 (Q-11 set it from local measurements of about 3.5x to 4.8x). Every counted assertion in the same test passed, and the previous run on `74adf08` was green, so the failure is CPU-time noise on a 2-core runner (GC and JIT over the whole `runGuard` pipeline), not super-linear work.
