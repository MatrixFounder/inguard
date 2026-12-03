---
id: Q-8
type: known-issue
status: fixed
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-8-parity-runner-residuals
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# Q-8: Parity runner residuals

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-10.1 to AC-10.6 passed. Sub-items, all
> in Task 002-20 (CI run 46736856427 on `da3b894`, including gate 2 TC-UNIT-04 on Node 22 and 24 and
> gate 5):
>
> - the leak scan skips `generated:*` run_guard entries: fixed (AC-10.1); the fixed `0xab` probe
>   nonces are among the needles;
> - `doc_shape_negative_unit_i` does not isolate its branch: fixed (AC-10.2); a unit test per
>   runtime calls the `Unit.i < 0` check directly;
> - no Node or Python version check: fixed (AC-10.3); `run-parity` exits `2` with a message below
>   Node 22 or Python 3.12;
> - parity compares the ESM build only: won't-fix (AC-10.4); the CJS build has per-module suites and
>   the isolated install smoke in gate 2;
> - a hung grandchild keeps running after its runner ends: fixed (AC-10.5); on timeout, SIGTERM,
>   SIGINT or SIGHUP `run-parity` kills the whole process group;
> - a gate 5 synthetic-sidecar start failure turns the job red: won't-fix (AC-10.6); that is the
>   intended behaviour, because the step is a presence check of `latencies_ms`, not a latency gate
>   (precedent: D-10 of TASK 001).

Residuals from the Task 001-24 final review of `scripts/run-parity.mjs` and the runners:
- The AC-1.6 leak scan inside `run-parity` skips the `generated:*` run_guard entries, so the fixed `0xab…` probe nonces are not among its needles.
- `doc_shape_negative_unit_i` does not isolate the `Unit.i < 0` branch: a later stage rejects the same input identically when that branch is removed (defence in depth).
- `run-parity` does not check for Node ≥ 22 / Python ≥ 3.12 before running.
- Parity compares the ESM build only; the CJS build is covered by the per-module test suites.
- A hung grandchild process can outlive its runner (no process-group kill on timeout).
- In CI gate 5 a synthetic-sidecar start failure turns the job red (presence check of `latencies_ms`, not a latency gate).
