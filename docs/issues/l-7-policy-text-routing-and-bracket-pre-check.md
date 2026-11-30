---
id: L-7
type: known-issue
status: documented
opened_at: 2026-11-30
category: logic
severity: LOW
slug: l-7-policy-text-routing-and-bracket-pre-check
---
# L-7: Policy text routing and bracket pre-check

Policy text whose first non-whitespace character is `{` is always parsed as strict JSON, so a YAML flow mapping at the root is rejected. Escaped literal openers `\{`/`\[` in regexes count toward the 65 unmatched-bracket pre-check; write `\x7b`/`\x5b` or use the JSON form.
