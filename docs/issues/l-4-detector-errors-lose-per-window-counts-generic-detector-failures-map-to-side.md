---
id: L-4
type: known-issue
status: documented
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-4-detector-errors-lose-per-window-counts-generic-detector-failures-map-to-side
---
# L-4: Detector errors lose per-window counts; generic detector failures map to sidecar_error

`llmJudge` deduplicates errors by code per source, so audit rows do not show how many windows failed. `detect` maps a throwing or malformed non-judge, non-sidecar detector to the placeholder `sidecar_error`; a dedicated closed code is a v2 question (see backlog).

> **Note 2026-12-03 (TASK 002).** AC-5.8. Generic detector failures now have their own closed code.
> `detect` maps a throwing or malformed detector whose id is neither `judge:*` nor `sidecar:*` to
> `detector_error`, and `runGuard` emits it for an unscored custom prefilter (AC-5.3, AC-5.4, Task
> 002-11). `inguard.decision/2` and `inguard.audit/2` add only that code (AC-5.1, Task 002-01);
> `decide` takes the action from `channel_error_overrides` or `on_detector_error`, and the shipped
> default sets `hold` (AC-5.5). CI runs 46545245731 (002-01) and 46623240793 (002-11). Per-window
> counts stay lost: `llmJudge` still deduplicates errors by code per source. The status stays
> `documented`. Work-item WI-11 is done.
