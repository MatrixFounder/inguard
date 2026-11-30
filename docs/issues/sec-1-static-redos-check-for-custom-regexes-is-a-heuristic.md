---
id: SEC-1
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-1-static-redos-check-for-custom-regexes-is-a-heuristic
---
# SEC-1: Static ReDoS check for custom regexes is a heuristic

`checkRegexSafety` (`_redos`) statically rejects nested quantifiers, overlapping alternations, unbounded overlapping repeat chains and bounded chains whose range product exceeds 10^4. It is a heuristic: about 17% of realistic custom patterns are falsely rejected (repeated delimiter groups such as `(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$`, `(a?b)+`), and exotic shapes may still pass. Shipped rule packs are additionally gated by the subprocess ReDoS probe in `lintRulePack`; custom `extraPatterns`/`excludePatterns` and tool_policy `matches`/`pattern` rely on the static check only. Accepted after the final bounded review round (TASK 001, decision 2026-11-30). Workaround: keep custom patterns simple; prefer explicit bounded classes.
