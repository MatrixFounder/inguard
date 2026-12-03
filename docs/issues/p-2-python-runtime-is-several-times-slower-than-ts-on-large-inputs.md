---
id: P-2
type: known-issue
status: documented
opened_at: 2026-11-30
category: performance
severity: SEV-4
slug: p-2-python-runtime-is-several-times-slower-than-ts-on-large-inputs
---
# P-2: Python runtime is several times slower than TS on large inputs

Measured: `check_output` 2.5–6.6 s/MB with protected fragments and secrets (TS 0.4–1.7 s/MB); 100,000-node YAML policy 2.8 s (TS 0.4 s); `tool_policy.check` recompiles the policy per call (~460 µs vs ~36 µs); worst case inside bounds (1000 rules × 253-token globs × 256-char tool) 1.7 s vs 154 ms. Linear in all measured cases.

> **Note 2026-12-03 (TASK 002).** AC-12.7. Refreshed from Tasks 002-31 and 002-33, which landed.
> Changed figures:
>
> - Python `tool_policy.check` per call: about 460 µs becomes about 150 µs. Task 002-31 caches the
>   compiled policy by content digest in Python only (operator decision 2026-12-02). Before to
>   after, one rule goes 51 to 22 µs, `q10_admin` 282 to 103 µs, `precedence_and_schema` 480 to 148
>   µs, and `large50_schema` 7896 to 2183 µs (CI run 46895529979). TS still compiles on every call
>   as in `0.1.0` (about 36 µs, unchanged within noise).
> - Python `check_output` on a 1 MB output with protected fragments: 2847 to 2702 ms, so about 2.7
>   s/MB, inside the recorded 2.5 to 6.6 s/MB. TS: 1055 to 552 ms, so about 0.55 s/MB, inside the
>   recorded 0.4 to 1.7 s/MB. Task 002-33 uses a capped hybrid automaton and keeps the linear scan
>   (CI run 46869815114).
>
> Not re-measured: the 100,000-node YAML policy and the worst case inside bounds (1000 rules by
> 253-token globs by a 256-char tool). Python stays several times slower than TS on large inputs and
> linear in all measured cases; the status stays `documented`.
