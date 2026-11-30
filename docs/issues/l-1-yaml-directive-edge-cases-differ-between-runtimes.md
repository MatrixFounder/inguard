---
id: L-1
type: known-issue
status: open
opened_at: 2026-11-30
category: logic
severity: SEV-4
slug: l-1-yaml-directive-edge-cases-differ-between-runtimes
---
# L-1: YAML directive edge cases differ between runtimes

A reserved `%FOO` directive is rejected by TS and accepted by Python; a duplicate `%YAML 1.2` directive is accepted by TS and rejected by Python. Both are invalid or unusual YAML; outcomes are fail-closed in at least one runtime. Schema error wording and order also differ (both value-free).
