---
id: L-9
type: known-issue
status: documented
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-9-integral-float-unit-i-is-rejected-in-python-only
---
# L-9: Integral-float Unit.i is rejected in Python only

`Unit.i` must be an integer in 0..2^53 − 1 (ARCHITECTURE §4, §5.1). A JSON document with `"i": 1.0` or `1e0` parses to the number `1` in TypeScript, which `runGuard` and `scanRules` accept; Python's `json` yields `float` `1.0`, which `run_guard` and `scan_rules` reject (`core:runguard/policy_invalid`, hold). The divergence is fail-closed on the Python side. Callers that build Python `Unit`s from JSON should convert integral floats with `int()` first. Values above 2^53 − 1 are rejected identically in both runtimes since the 001-24 review (`doc_shape_unsafe_integer_unit_i`).
