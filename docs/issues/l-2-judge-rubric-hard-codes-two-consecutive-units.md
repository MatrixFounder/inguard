---
id: L-2
type: known-issue
status: fixed
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-2-judge-rubric-hard-codes-two-consecutive-units
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# L-2: Judge rubric hard-codes two consecutive units

> **Resolved 2026-12-03 (TASK 002).** Requirement R-07 passed. The library ships rubric `wi63-v2`
> (`assets/rubrics/wi63-v2.{en,ru}.txt`), whose quote-length line carries `{{MAX_UNITS}}`.
> `llmJudge` replaces it with `span.max_units` (default 2), and `runGuard` passes
> `policy.span.max_units` on the first call and on every retry (AC-7.1 to AC-7.4, Tasks 002-05 and
> 002-14; CI runs 46567387806 and 46708028521). Every shipped default, example and stub uses
> `wi63-v2` (AC-7.5, Tasks 002-15 and 002-37; CI run 46718425301).
>
> A consumer that keeps `wi63-v1` keeps the fixed limit "2". `runGuard` does not compare the judge's
> rubric with the policy (decision T2-OQ-7); the limit is documented.
>
> Approval check (AC-7.9, T2-OQ-4), Task 002-38: the operator approved the wording on 2026-12-02 in
> PR #1 (https://github.com/MatrixFounder/inguard/pull/1#issuecomment-7356071053). The sha256 of
> `wi63-v2.en.txt` (`729b4dd7c2541723572792a90489f3db310a42a9eba90bb453c029e3395c0e1e`) and of
> `wi63-v2.ru.txt` (`a0b349bef7cc09be9433809ad3e13b5e46712469e7b9f8971402842dd185530f`) at the
> branch head equal the approved digests. Both are pinned as literals in TC-UNIT-02 of
> `ts/test/stub-max-units.test.mjs` and `python/tests/test_stub_max_units.py`.

`assets/rubrics/wi63-v1.{ru,en}.txt` tell the judge a quote may span at most 2 consecutive units while `span.max_units` is configurable. A policy with `max_units: 1` or `3` gets a rubric that states a different limit. Fix needs a rubric revision with new sha256 pins.
