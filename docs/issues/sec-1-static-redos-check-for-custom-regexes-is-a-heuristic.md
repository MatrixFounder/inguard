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

> **Note 2026-12-04 (TASK 003, Task 003-11), status `documented`.** AC-4.9. Rule C-2 of TASK 003
> (rules 1 to 10) rejects the shapes below with `polynomial_backtracking`, and no measurement
> shows cubic time for them. They are false rejections of the heuristic, not gaps of SEC-19 (TASK
> 003 D-17). CI run 47306304309 on `1a6518d`, all 17 jobs green. Evidence:
> `docs/reviews/evidence-003-05-sec19.md`.
>
> - **Shapes of the AC-4.6 over-rejected list.** In the seeded sample of 30,000 patterns
>   (seed 20261203), `0efbcf9` accepts 54 patterns that rule C-2 rejects. Both runtimes give the
>   same verdict on every pattern (`runtime_diff` 0). Timing of the 54 against the AC-4.4 bar: 26
>   meet it (true rejects), 14 miss it and 14 are not measured. The 28 that do not meet the bar
>   fall into four shapes, grouped by the first two overlapping open repeats:
>   - one repeat is a group or sits in a group: 14 (8 miss, 6 not measured), for example
>     `x*(?:(a|x)+x)`;
>   - a group repeat whose whole set the other repeat absorbs: 2 (1 miss, 1 not measured), for
>     example `x?a+(^)(?:x+-ax|(a)+x)`;
>   - two overlapping open repeats, neither in a group: 9 (4 miss, 5 not measured), for example
>     `\S*(?:b?a+b*a)|(ba|xb|-)+a+x+!`;
>   - fewer than two overlapping open repeats: 3 (1 miss, 2 not measured), for example
>     `b{32,}\S?(?:.|--+ba)?!`.
>
>   The grouping is a heuristic, and its counts are indicative.
> - **The quadratic `(?:xb+)?b+$` of rule 9 of rule C-2.** Rejected, and quadratic: only an `x`
>   starts the group. Vector `reject-t3-sec1-false-quadratic-optional`, growth 3.83 per doubling in
>   both runtimes.
> - **The rule 6 reading vector `(?:-a*){1,3}a{1,3}-(?:-*a)+!` of AD-14.** Rejected, and
>   quadratic. Vector `reject-t3-sec1-false-rule6-reading`, growth 4.04 (CPython) and 4.05 (V8).
> - **The four cap classes of rule 10.** No slow input is known for any of them.
>   - A chain of more than 32 entries is rejected, such as 33 optional elements in a row.
>   - More than 64 paths after a repeat are rejected, such as 65 branches that each hold a repeat.
>   - A pinning element after 32 distinct required elements that follow an open repeat is rejected.
>   - A pinning element that is the 17th or later in a group or a lookahead is rejected.
> - **AC-4.5 rejects that missed the bar.** None of the 26 new reject vectors of AC-4.3 missed it.
>   `reject-t3-sec19-walkstop-lookahead` meets it in CPython only (7.24); V8 reads 3.8. The six
>   false-rejection vectors grow by 3.69 to 4.07 per doubling or are not measured (`chain-33`,
>   `groups-17`).
> - **Unchanged.** The subprocess probe of `lintRulePack` is unchanged.
>
> The static check stays a heuristic, and the status stays `documented`.
