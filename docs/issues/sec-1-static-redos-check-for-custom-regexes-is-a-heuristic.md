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

> **Note 2026-12-03 (TASK 002).** AC-13.4. Task 002-35 (CI run 46981773960 on `80a61a5`) lets
> `checkRegexSafety` accept delimiter-guarded repeats: `(?:[0-9]{1,3}\.){3}[0-9]{1,3}` and
> `^[a-z]+(?:-[a-z]+)*$` pass in both runtimes, and so does `(a?b)+`. Rule C-2 accepts a quantified
> group (upper bound above 1) under three conditions:
>
> 1. its body starts or ends with a required single-character atom `D` that is unquantified and sits
>    outside every optional quantifier and every alternation branch of the body; a body with a
>    lookaround has no `D`;
> 2. the character set of `D` is disjoint from the union of the sets of every other element of the
>    body;
> 3. one iteration has exactly one parse: the variable-length elements have pairwise disjoint sets,
>    a fixed-length element between two variable-length elements overlaps none of them, and no
>    optional quantifier applies to a nullable atom.
>
> A guarded group still takes part in the neighbour rule with its own quantifier. `(?:[0-9]+\.?)+`,
> `(?:[a-z.]+\.)+`, `(?:\w+\s?)*` and every catastrophic `canonical-redos` fixture stay rejected
> (AC-13.2, AC-13.3). The rule-pack subprocess probe is unchanged. Task 002-40 (SEC-19) made the
> crossing test stricter, so a custom pattern that `0.1.0` accepted can now fail with
> `polynomial_backtracking`.
>
> Known false rejections of the static check (`polynomial_backtracking` on shapes that are linear
> per start):
>
> - an overlapping pair after a literal that occurs once per match (`password\s*[:=]\s*.+$`);
> - `\b` after `.*word.*`;
> - `$` after a repeat that always reaches the end of input (`[a-z]:\\(?:[^\\]+\\)*[^\\]*\s*$`).
>
> Workaround: anchor with `^` (`^password\s*[:=]\s*.+$`), end with `(?=\s|$)`
> (`password\s*[:=]\s*.+(?=\s|$)`, `.*secret.*(?=\s|$)`), or drop a trailing `\s*` before `$`
> (`[a-z]:\\(?:[^\\]+\\)*[^\\]*$`). All three are accepted.
>
> The static check stays a heuristic and the status stays `documented`. Work-item WI-8 is done.
