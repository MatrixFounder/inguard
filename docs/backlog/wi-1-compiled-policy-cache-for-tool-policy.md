---
id: WI-1
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-1-compiled-policy-cache-for-tool-policy
effort: M
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-1: Compiled-policy cache for tool_policy

> **Resolved 2026-12-03 (TASK 002).** Acceptance criterion AC-12.1 passed in Task 002-31. The cache
> is Python only (operator decision 2026-12-02); TS compiles on every call as in `0.1.0`, because
> the per-call digest cost exceeded the compile cost it saved. Python per call, before to after: one
> rule 51 to 22 µs, `precedence_and_schema` 480 to 148 µs, `large50_schema` 7896 to 2183 µs. CI run
> 46895529979.

Cache compiled policies (keyed by the trusted handle or canonical digest) so `check()` does not re-validate and recompile per call. Python ~460 µs/call vs TS ~36 µs today.
