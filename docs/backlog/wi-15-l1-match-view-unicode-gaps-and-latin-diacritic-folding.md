---
id: WI-15
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-15-l1-match-view-unicode-gaps-and-latin-diacritic-folding
effort: M
value: 'closes the one-character L1 evasion found by the release audit'
source: security audit M-3 (SEC-11)
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-15: L1 match view: Unicode gaps and Latin diacritic folding

> **Resolved 2026-12-03 (TASK 002).** Requirement R-08 passed. Task 002-16 (gap fold, CI run
> 46629985833) and Task 002-17 (Latin diacritic fold, CI run 46647777184) change the L1 match view
> only, with 1:1 offsets. The three residuals are recorded in SEC-11.

In the L1 match view only, keeping 1:1 code-point offsets: treat every Unicode `White_Space` code point, U+2800 and a combining mark whose base is a separator as a word gap (`{{GAP}}` and literal spaces); for the EN packs fold Latin letters with diacritics to their base letter (per code point: NFD, keep the base when the rest are `Mn`). Both runtimes; corpus parity vectors for every evasion in the audit reproduction; keep the static ReDoS rule satisfied; check the Unicode-version divergence list for the folded set.
