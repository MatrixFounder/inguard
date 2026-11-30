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
