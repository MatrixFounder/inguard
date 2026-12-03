---
id: WI-3
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-3-aho-corasick-for-checkoutput-fragment-variants
effort: M
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-3: Aho-Corasick for checkOutput fragment variants

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-12.3 and AC-12.4 passed in Task 002-33:
> a hybrid with a hard cap (operator decision 2026-12-02) over an encode-variant automaton, with the
> linear scan retained as the differential reference. For a 1 MB output TS goes from 1055 to 552 ms
> and Python from 2847 to 2702 ms; smaller shapes are within noise. CI run 46869815114.

The encode-variant scan is O(words × variants × |out|); a single automaton over all variants makes it linear in output size.
