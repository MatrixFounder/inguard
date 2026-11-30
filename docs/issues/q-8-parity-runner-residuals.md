---
id: Q-8
type: known-issue
status: open
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-8-parity-runner-residuals
---
# Q-8: Parity runner residuals

Residuals from the Task 001-24 final review of `scripts/run-parity.mjs` and the runners:
- The AC-1.6 leak scan inside `run-parity` skips the `generated:*` run_guard entries, so the fixed `0xab…` probe nonces are not among its needles.
- `doc_shape_negative_unit_i` does not isolate the `Unit.i < 0` branch: a later stage rejects the same input identically when that branch is removed (defence in depth).
- `run-parity` does not check for Node ≥ 22 / Python ≥ 3.12 before running.
- Parity compares the ESM build only; the CJS build is covered by the per-module test suites.
- A hung grandchild process can outlive its runner (no process-group kill on timeout).
- In CI gate 5 a synthetic-sidecar start failure turns the job red (presence check of `latencies_ms`, not a latency gate).
