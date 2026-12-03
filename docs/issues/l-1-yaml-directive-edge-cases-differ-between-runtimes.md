---
id: L-1
type: known-issue
status: fixed
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-1-yaml-directive-edge-cases-differ-between-runtimes
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# L-1: YAML directive edge cases differ between runtimes

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-9.1 to AC-9.4 passed.
>
> - AC-9.1 and AC-9.2, Tasks 002-06 (vectors in `corpus/yaml_directives.json`) and 002-18 (rule
>   C-13, gates A to D): both runtimes reject text with any `%` directive line before the document
>   start. This covers `%FOO`, `%TAG`, a duplicate `%YAML 1.2` and a single `%YAML 1.2`. `key: "%x"`
>   and a block scalar line `  %x` stay accepted. CI runs 46573318855 and 46694551848.
> - AC-9.4: the rule-pack path is covered. `loadRulePack` / `load_rule_pack` fail with the pack
>   loader error (`RangeError` in TS, `ValueError` in Python), and policies fail as
>   `policy_invalid`.
> - AC-9.3: schema error wording and order stay runtime-specific and value-free (won't-fix); only
>   the error code is stable (README, Task 002-37).

A reserved `%FOO` directive is rejected by TS and accepted by Python; a duplicate `%YAML 1.2` directive is accepted by TS and rejected by Python. Both are invalid or unusual YAML; outcomes are fail-closed in at least one runtime. Schema error wording and order also differ (both value-free).
