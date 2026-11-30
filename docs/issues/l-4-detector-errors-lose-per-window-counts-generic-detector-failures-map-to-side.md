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
