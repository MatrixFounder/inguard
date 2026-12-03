---
id: WI-11
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-11-closed-error-code-for-generic-detector-failures-v2
effort: S
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-11: Closed error code for generic detector failures (v2)

> **Resolved 2026-12-03 (TASK 002).** Requirement R-05 passed. Tasks 002-01 and 002-11 add the
> closed code `detector_error` with `inguard.decision/2` and `inguard.audit/2` (CI runs 46545245731
> and 46623240793). See L-4.

Replace the `sidecar_error` placeholder for non-judge, non-sidecar detectors with a dedicated closed `ErrorCode` (schema change, `inguard.decision/2`).
