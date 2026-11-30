---
id: SEC-11
type: known-issue
status: open
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-11-l1-rules-miss-attacks-with-non-ascii-word-gaps-or-diacritics
---
# SEC-11: L1 rules miss attacks with non-ASCII word gaps or diacritics

Security audit M-3 (`docs/audit/security-001.md`), CWE-176. In both runtimes `GAP_EXPANSION` is `(?:[ \t]*\n[ \t]*|[ \t]+)` and `matchView` does not fold Latin diacritics (NFKC composes them first). Replacing every separating space with U+2800, VT, FF, NEL or U+1680, putting a combining mark on each separator, gluing words with a stripped default-ignorable, or adding an acute accent to every Latin letter removes all en-core and ru-core hits, while an LLM still reads the text. L1 only escalates windows, so the effect is that, under `judge_coverage: flagged_windows`, such text reaches the judge only if the classifier flags it; `all_windows` removes the dependency. Broader than SEC-2 (individual phrase misses). Work: WI-15.
