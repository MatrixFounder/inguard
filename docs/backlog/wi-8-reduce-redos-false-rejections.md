---
id: WI-8
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-8-reduce-redos-false-rejections
effort: M
source: TASK 001 inguard v1 code reviews
---
# WI-8: Reduce _redos false rejections

Allow repeated groups whose every iteration contains a required delimiter the inner repeat cannot match (`(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$`).
