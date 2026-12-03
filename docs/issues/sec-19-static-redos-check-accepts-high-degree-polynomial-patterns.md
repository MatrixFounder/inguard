---
id: SEC-19
type: known-issue
status: mitigated
opened_at: 2026-12-02
category: security
severity: SEV-3
slug: sec-19-static-redos-check-accepts-high-degree-polynomial-patterns
---
# SEC-19: Static ReDoS check accepts high-degree polynomial patterns

Found in the Task 002-35 code review (2026-12-02). The static check of `0.1.0` and of the task
branch before Task 002-35 (`checkRegexSafety`, `ts/src/_redos.ts` and `python/inguard/_redos.py`)
accepts patterns whose match time grows with a polynomial of degree 3 or more. Measured in V8
with each probe in its own child process:

| Pattern | Input | Time |
| --- | --- | --- |
| `[a-z]*[a-z]{2}[a-z]*!` | 2000 characters | 1.3 s |
| `a+a+$` | 2000 characters | 1.3 s |
| `[a-z-]*-(?:a-)+$` | 2000 characters | 2.7 s |
| `\S+[^a][0-9]+!` | 2000 characters | 1.0 s |
| `\S+[^a](?:1x)+!` | doubling the input | about 7 times slower |
| 36 × `[a-z]*[a-z]{2}` + `[a-z]*!` (511 characters) | 80 characters | 14 s |

Cause: three gaps in the neighbour rule of the static polynomial check.

1. The crossing test treats a separator absorbed by an open repeat as a pin when some absorbed
   character lies outside the next repeat's set, although the next repeat can match the others.
   For a repeated group it also looks only at the group's first characters (`\S+[^a][0-9]+!`,
   `\S+[^a](?:1x)+!`). Task 002-35 adds a guarded-group instance: `(?:[ab]{0,2}-)+[a-]-*!`
   (plain analog `[ab-]*[a-]-*!`, 8.3 s on 4,000 characters).
2. A required element wider than one character resets the overlap chain even when the open repeat
   can absorb it (`[a-z]*[a-z]{2}[a-z]*!`, the 36-group pattern).
3. An overlap at the top level followed only by zero-width elements is exempt, although `$`, `\b`
   or a lookaround after it can fail and force backtracking (`a+a+$`). `[a-z-]*-(?:a-)+$` needs 1
   and 3. Task 002-35 adds guarded-group instances: `(?:a*-)+-+$`, `(?:b*a)+a+$`.

A fourth gap stays open: a variable-width required element between two overlapping open repeats
also resets the chain (`[ab-]*[-b]{1,3}(?:a-b)+!`, 0.97 s on 3,000 characters, about 7.5 times
slower per doubling). Carrying the chain through such an element rejects the bundled rule
`ru-core.yaml:override` (and, without a subset condition, `en-core.yaml:persona-addressed`).
Guarded-group instances: `(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!`, `(?:-a*){2,}a{1,3}(?:--*a){2,}!`.
A plausible instance: `.*(?:password|secret).*$` (2.6 s on 4,800 characters in V8).

5. A lookahead body that overlaps the open repeat before it is tried at every split of that
   repeat (`.*(?=.*x)`, 9.3 s on 4,000 characters in V8; `a*(?=a*x)`). Found in the Task 002-40
   review.

6. A repeated group compared by its first characters misses a later group that is a rotation of
   it (`(?:ab)+a(?:ba)+!`, `(?:a-)+a*(?:-a)*$`, about 1.2 s on 4,000 characters in V8); also
   accepted by `0.1.0`.
7. A required fixed-width element at the start of a group body hides the repeat after it from rules
   1 and 2. Examples: `.*(secret.*)$` (2.7 s on 4,800 characters in V8); `.*(b.*)x`, `\S+(@\S+)$`,
   `[a-z]*([a-z]{2}[a-z]*)!` (1.0 to 1.25 s on 2,000 characters). Without the group, each is
   rejected. Also accepted by `0.1.0`. A fix would run the main chain through the group's `reach`
   paths with the rule 2 absorption, as rule 5 does for a lookahead.
8. An overlap with the leading repeat of a group counts as followed by nothing even when the group
   requires a character after that repeat. Examples: `a*(a*b)`, `.*(.*x)`, `\S+(\S+@)` (1.0 to 1.3 s
   on 2,000 characters in V8). Without the group, `a*a*b` is rejected. Also accepted by `0.1.0`. A
   fix would treat the violating element as required after the overlap when its body holds a
   required element after its head.
9. A variable-width element in a lookahead body ends the path of rule 5, also inside a group or a
   repeated group. This is the lookahead analog of gap 4. Examples: `.*(?=c{1,3}.*x)` (4.8 s on
   2,000 characters in V8), `.*(?:c{1,3}(?=.*x))` (3.6 s), `.*(?=(?:password|secret).*x)`. Also
   accepted by `0.1.0`.

The Task 002-40 review also found seven bypasses of the first implementations of the new rules.
Each is cubic:

- a group around the next repeat (`[a-z-]*-((?:a-)+)$`);
- an assertion inside a group or alternation (`a+a+(?:x|$)`);
- two overlapping pairs after `^` (`^a*a*b*b*$`);
- a lookahead with an unbounded body after `^` (`^.*.*(?=.*x)`);
- a lookahead reached through a group, alternation, nested lookaround, lookbehind or fixed prefix
  (`.*(?:(?=.*x))`, `.*(?=b.*x)`, `a*(?<=(?=a*x)a)`);
- a wide lookahead nested in a lookaround after `^` (`^a*a*(?=(?=.*x))`);
- a lookahead inside a repeated group (`(?:a(?=.*x))*!`).

Shipped rule packs are also gated by the subprocess probe of `lintRulePack`. Custom
`extraPatterns` / `excludePatterns`, `deny_if` `matches`, and placeholder matchers rely on the
static check only (rule C-7, C-8). The policy author, who is trusted, writes these patterns. The
impact is a CPU denial of service through a mistaken custom pattern on a long untrusted input.

Task 002-40 implements rules 1 to 5. They close gaps 1, 2, 3 and 5 and the seven bypasses above
for the shapes the rules describe. Gaps 4 and 6 and residuals 7 to 9 (found in the final Task
002-40 review, also accepted by `0.1.0`) stay open. Status after Task 002-38: `mitigated`.

> **Note 2026-12-03 (TASK 002), status `mitigated`.** AC-13.5. Task 002-40 closes gaps 1, 2, 3 and 5
> and the seven bypasses of the first implementations, for the shapes that rules 1 to 5 of rule C-2
> describe. Gaps 4 and 6 and residuals 7 to 9 stay open. The 109 rejected and 37 accepted
> `canonical-redos` fixtures, the 82 delimiter cases and the 23 bundled rules keep their verdicts,
> and 108 shared redos vectors pass in parity (1589 compared, 0 diffs). CI run 46981773960 on
> `80a61a5`, all 17 jobs green.
