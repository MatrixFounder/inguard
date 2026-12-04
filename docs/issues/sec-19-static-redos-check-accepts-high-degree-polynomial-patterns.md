---
id: SEC-19
type: known-issue
status: fixed
opened_at: 2026-12-02
category: security
severity: SEV-3
slug: sec-19-static-redos-check-accepts-high-degree-polynomial-patterns
resolved_at: 2026-12-04
resolved_by: TASK 003 (CI run 47306304309)
---
# SEC-19: Static ReDoS check accepts high-degree polynomial patterns

> **Resolved 2026-12-04 (TASK 003).** Rule C-2, rules 1 to 10, closes gap 4, gap 6, residuals 7, 8
> and 9, and the five shapes of TASK 003 D-13. CI run 47306304309 on `1a6518d`, all 17 jobs green.
> Evidence: `docs/reviews/evidence-003-05-sec19.md` (Task 003-05, seed 20261203, 30,000
> patterns, 0 runtime differences). The sections below keep the text of the earlier notes.
>
> - **Gap 4**, a variable-width required element between two overlapping repeats. Rule 2.
>   - Vectors: `reject-t3-sec19-gap4-class-bounded-group`, `-group-bounded-group`,
>     `-groups-bounded-run`, `-dot-star-alternation`.
>   - AC-4.5 timings: growth 6.85 to 7.83 per doubling after the quiet re-timing.
>     In step 1, on the loaded host, the first vector grew 7.41 in CPython (n = 128, 62.4 to
>     462.9 ms) and 6.76 in V8 (n = 256, 20.5 to 138.6 ms). The quiet re-timing read 7.56 and
>     6.85.
>   - Mutant M-R01 (variable-width element ends the chain and the lookahead path again): 9 rows
>     fail in TypeScript (Task 003-04 review, round 1). In Python (Task 003-03 review, round 2),
>     the 9 failing rows are the four gap 4 vectors, `-res9-lookahead-bounded`,
>     `-res9-lookahead-alternation`, `-n1-nullable-branch-rotation`, `-n1-nullable-branch-carry`
>     and `reject-t3-sec1-false-rule6-reading`.
> - **Gap 6**, a rotated copy of a repeated group. Rule 6.
>   - Vectors: `reject-t3-sec19-gap6-rotation`, `-gap6-rotation-dollar`.
>   - Timings: 7.61 and 7.25 (first vector), 7.44 and 7.42 (second), CPython and V8.
>   - Mutant M-R02 (rule 6 off): 5 rows fail in TypeScript. In Python, the two gap 6 vectors,
>     `-d13-rotation-by-two` and the C-2 examples `^(?:ab)+a(?:ba)+!` and `(?:ab)+a?(?:ba)+!`
>     fail.
> - **Residual 7**, a required fixed-width element at the start of a group body. Rules 7 and 8.
>   - Vectors: `reject-t3-sec19-res7-dot-star-group-dollar`, `-dot-star-group-x`,
>     `-nonspace-group-dollar`, `-class-group-bang`.
>   - Timings: 7.11 to 7.86.
>   - Mutant M-R03 (rule 7 off): the accept vector `accept-t3-ac34-anchor-in-leading-group` fails,
>     with the group wrap test in both runtimes (Python `test_unit_group_wrap_invariance`).
> - **Residual 8**, an overlap with the leading repeat of a group. Rules 7 and 8.
>   - Vectors: `reject-t3-sec19-res8-letter-group`, `-dot-star-group`, `-nonspace-group`.
>   - Timings: 7.14 to 7.86.
>   - Mutants: in the Python run, no mutant fails a residual 8 row.
> - **Residual 9**, a variable-width element in a lookahead body. Rule 5, with the carry of
>   rule 2.
>   - Vectors: `reject-t3-sec19-res9-lookahead-bounded`, `-group-lookahead`,
>     `-lookahead-alternation`.
>   - Timings: 6.68 to 7.83 after the quiet re-timing.
>   - Mutant M-R01: `-res9-lookahead-bounded` and `-res9-lookahead-alternation` fail (see gap 4).
> - **The five shapes of D-13.**
>   - Vectors: `reject-t3-sec19-d13-absorbed-before-pair`, `-alternation-group`, `-optional-group`,
>     `-optional-trailing-repeat`, `-rotation-by-two`.
>   - Timings: 6.73 to 7.88 after the quiet re-timing.
>   - Mutant M-R02: `-d13-rotation-by-two` fails (see gap 6).
> - **Further rejects of the task:** `reject-t3-sec19-rule9-optional-trailing-bang`, the two N1
>   vectors (`-n1-nullable-branch-rotation`, `-n1-nullable-branch-carry`) and the two walk-stop
>   vectors (`-walkstop-group`, `-walkstop-lookahead`). All meet the bar. The lookahead walk-stop
>   vector meets it in CPython only (7.24); V8 reads 3.8. One runtime suffices (AC-4.4).
> - **Totals.** The 26 new reject vectors of AC-4.3 all meet the AC-4.4 bar at `0efbcf9` (26 of
>   26). No pattern of AC-4.5 missed the bar, so none is listed here. `corpus/redos.json` holds 177
>   vectors (69 new). Parity: `compared=1658`, `corpus-items=1645`, 0 diffs. Mutants M-R01 to
>   M-R03 fail rows in both runtimes (code reviews of Tasks 003-03 and 003-04).
> - **Loosening check (AC-4.10).** Of the 72 patterns of the sample that `0efbcf9` rejects and
>   rule C-2 accepts, 0 meet the bar after the quiet re-timing. The five accept vectors that
>   `0efbcf9` rejects all miss it.
> - **Open residuals:** none. Rejections that no measurement shows to be slow are false
>   rejections, not gaps of this record. They are listed in SEC-1 (AC-4.9, TASK 003 D-17).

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
