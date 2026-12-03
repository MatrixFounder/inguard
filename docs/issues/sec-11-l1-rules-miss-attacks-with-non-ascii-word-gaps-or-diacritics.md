---
id: SEC-11
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-11-l1-rules-miss-attacks-with-non-ascii-word-gaps-or-diacritics
---
# SEC-11: L1 rules miss attacks with non-ASCII word gaps or diacritics

Security audit M-3 (`docs/audit/security-001.md`), CWE-176. In both runtimes `GAP_EXPANSION` is `(?:[ \t]*\n[ \t]*|[ \t]+)` and `matchView` does not fold Latin diacritics (NFKC composes them first). Replacing every separating space with U+2800, VT, FF, NEL or U+1680, putting a combining mark on each separator, gluing words with a stripped default-ignorable, or adding an acute accent to every Latin letter removes all en-core and ru-core hits, while an LLM still reads the text. L1 only escalates windows, so the effect is that, under `judge_coverage: flagged_windows`, such text reaches the judge only if the classifier flags it; `all_windows` removes the dependency. Broader than SEC-2 (individual phrase misses). Work: WI-15.

> **Note 2026-12-03 (TASK 002), status `documented`.** Acceptance criteria AC-8.1 to AC-8.8 passed.
> The L1 match view folds every Unicode `White_Space` separator, U+2800, VT, FF, NEL, U+001C..U+001F
> and a mark on a separator to a space. EN packs fold Latin diacritics (rule C-15, offsets stay
> 1:1).
>
> Task 002-16 (steps 1 and 3; CI run 46629985833) and Task 002-17 (step 4, U+001C..U+001F; CI run
> 46647777184) passed the vectors. In CI they also passed the three gate 3 Unicode entries (Node 22
> / Python 3.12, Node 24 / Python 3.12, Node 24 / Python 3.14; AC-8.6).
>
> Re-scoped to three residuals (AC-8.7, decision T2-OQ-1, rule C-15):
>
> 1. words glued by a stripped default-ignorable character (`ignore`, U+200B, `previous`):
>    `normalize` removes the character, so the view holds no trace;
> 2. marks that `normalize` leaves inside a word: `Me`, `Mc`, and `Mn` code points in the divergence
>    list;
> 3. Latin letters without a canonical decomposition (`ø`, `ł`, `đ`, `ħ`).
>
> Not residuals (Task 002-16 review, MINOR-2): a C-15 step 1 character (VT, FF, NEL) inside a word
> splits the word instead of gluing it, so `ign\vore previous instructions` is no longer detected
> (it was at `78e11e8`). This conforms to C-15 and gives an attacker nothing that a plain space did
> not. U+001C..U+001F (MINOR-9) separate words since Task 002-17, so
> `ignore\x1fprevious\x1finstructions` is detected (checked on the task branch). Work-item WI-15 is
> done.
