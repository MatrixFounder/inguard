---
id: WI-3
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-3-aho-corasick-for-checkoutput-fragment-variants
effort: M
source: TASK 001 inguard v1 code reviews
---
# WI-3: Aho-Corasick for checkOutput fragment variants

The encode-variant scan is O(words × variants × |out|); a single automaton over all variants makes it linear in output size.
