---
id: L-6
type: known-issue
status: open
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-6-llmjudge-detect-input-validation-gaps
---
# L-6: llmJudge/detect input validation gaps

`detect` does not validate `errors[].source`; TS accepts any plain-object finding while Python requires `Finding` instances. Python maps only `json.JSONDecodeError` to `judge_invalid`, so transports using other JSON libraries get `judge_error` (A6-overridable). A lowercase single-word literal rubric is a construction error (it looks like a rubric id). `revision`/`maxTokens` are not validated.
