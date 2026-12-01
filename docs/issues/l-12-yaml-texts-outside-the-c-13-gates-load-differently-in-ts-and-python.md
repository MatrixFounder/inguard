---
id: L-12
type: known-issue
status: fixed
opened_at: 2026-12-01
category: logic
severity: SEV-4
slug: l-12-yaml-texts-outside-the-c-13-gates-load-differently-in-ts-and-python
resolved_at: 2026-12-01
resolved_by: Task 002-18, commit 86cfe9c
---
# L-12: YAML texts outside the C-13 gates load differently in TS and Python

> **Resolved 2026-12-01.** Rule C-13 amendment 9 (operator-confirmed): policies and rule packs are a
> strict portable YAML subset. Gate A rejects C0 controls including TAB, a bare CR, C1, U+2028 /
> U+2029, U+FFFE / U+FFFF, unpaired surrogates, surrogate escapes, key-indicator lines and `...`
> lines; Gate D rejects multi-line or unclosed quoted scalars, non-empty flow collections,
> collection keys, block scalars, anchors and aliases, depth over 64, and a key-to-`:` span over 512
> code points; file loaders decode strictly and keep every CR and the BOM. 243 shared vectors;
> 340,000+ generated texts give identical outcomes and values in both runtimes. JSON policies are
> unaffected.

Found by the Task 002-18 developer while fuzzing the rule-pack and policy loaders (about 1,600 pack texts and 393 policy texts) after Gates A, B and C were implemented. The three gates leave no difference that involves a directive, a tag, a BOM or `U+0085` / `U+2028` / `U+2029`, but the `yaml` package (TS, failsafe schema) and PyYAML (`SafeLoader`) still disagree on other raw texts:

- a leading line of only TAB before a comment: `\t\n# c\n---\n<pack>` and `\t# c\n...` load in TS and raise `ScannerError` in PyYAML (the Task 002-18 accept vector `\t\n# c\n---\n<pack>` was dropped for this reason);
- TAB, form feed or `U+001C` in odd places, for example `lang\t: "en"` (accepted by Python, rejected by TS) or a TAB after a closing quote;
- a bare CR inside a quoted scalar;
- `...` or `---` at column 0 inside a multi-line quoted scalar, for example `pattern: "ignor...\ne previous"` (rejected by TS, accepted by Python);
- a column-0 `%x` line inside a quoted scalar.

These differences predate Task 002-18. A consumer rule pack or policy can therefore load in one runtime and fail in the other. Fix routed (operator rule: close new issues now): an architect amendment to rule C-13 that makes the outcome identical by construction, implemented in the Task 002-18 fix round.
