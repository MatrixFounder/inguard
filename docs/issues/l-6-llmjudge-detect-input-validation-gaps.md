---
id: L-6
type: known-issue
status: fixed
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-6-llmjudge-detect-input-validation-gaps
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# L-6: llmJudge/detect input validation gaps

> **Resolved 2026-12-03 (TASK 002).** Requirement R-06 passed. Sub-items:
>
> - `detect` does not validate `errors[].source`: fixed (AC-6.1, Task 002-12; CI run 46659745990).
> - TS accepts any plain-object finding: fixed (AC-6.2, Task 002-12); each finding is validated
>   against `inguard.finding/1`.
> - Python accepts any `Finding` without field checks: fixed (AC-6.3, Task 002-12); one shared
>   vector (`addressee: "bogus"`, `score: 2`) gives the same result in both runtimes.
> - Python requires `Finding` instances: won't-fix. This is the typed dataclass API; a dict finding
>   is a malformed result, and the README says so (AC-6.4, Tasks 002-12 and 002-37).
> - Python maps only `json.JSONDecodeError` to `judge_invalid`: fixed (AC-6.5, Task 002-13); any
>   `ValueError` raised by a transport maps to `judge_invalid`, listed in the CHANGELOG (CI run
>   46694551848).
> - A lowercase single-word literal rubric is a construction error: won't-fix. The error message
>   names the id rule and the README documents the workaround: add whitespace or punctuation
>   (AC-6.6, Tasks 002-13 and 002-37).
> - `revision` and `maxTokens` are not validated: fixed (AC-6.7, Task 002-13); both are checked at
>   construction in both runtimes.

`detect` does not validate `errors[].source`; TS accepts any plain-object finding while Python requires `Finding` instances. Python maps only `json.JSONDecodeError` to `judge_invalid`, so transports using other JSON libraries get `judge_error` (A6-overridable). A lowercase single-word literal rubric is a construction error (it looks like a rubric id). `revision`/`maxTokens` are not validated.
