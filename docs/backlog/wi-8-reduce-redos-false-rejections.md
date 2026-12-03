---
id: WI-8
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-8-reduce-redos-false-rejections
effort: M
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-8: Reduce _redos false rejections

> **Resolved 2026-12-03 (TASK 002).** Requirement R-13 passed. Task 002-35 accepts delimiter-guarded
> repeats (AC-13.1 to AC-13.3) and Task 002-40 closes the SEC-19 gaps of its neighbour rule
> (AC-13.5); CI run 46981773960. See SEC-1 and SEC-19.

Allow repeated groups whose every iteration contains a required delimiter the inner repeat cannot match (`(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$`).
