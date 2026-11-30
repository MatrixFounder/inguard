---
id: L-2
type: known-issue
status: open
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-2-judge-rubric-hard-codes-two-consecutive-units
---
# L-2: Judge rubric hard-codes two consecutive units

`assets/rubrics/wi63-v1.{ru,en}.txt` tell the judge a quote may span at most 2 consecutive units while `span.max_units` is configurable. A policy with `max_units: 1` or `3` gets a rubric that states a different limit. Fix needs a rubric revision with new sha256 pins.
