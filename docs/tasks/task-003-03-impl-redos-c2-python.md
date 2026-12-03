# Task 003-03: Rule C-2, Rules 1 to 10, in Python

## Use Case Connection

- UC-1: Policy author adds a custom pattern
- UC-2: Maintainer merges a change under CI
- RTM: R-01, R-02, R-03, R-04
- Acceptance criteria, Python side: AC-1.1 to AC-1.4, AC-2.1 to AC-2.3, AC-3.1 to AC-3.5, AC-4.1,
  AC-4.2, AC-4.3 (the red run at `0efbcf9`), AC-4.7. Task 003-04 covers the TS side and the
  shared corpus.

<!-- contract:goal -->

## Task Goal

Implement rules 1 to 10 of rule C-2 in `python/inguard/_redos.py` so that `check_regex_safety`
gives the verdict that the C-2 text states for every vector and example of this file.

<!-- contract:changes -->

## Changes Description

Normative source: rule C-2 of `docs/architectures/interfaces-and-contract-rules.md`, section
"Crossing, absorption, assertions and groups", Terms and rules 1 to 10. Where code and text
differ, the text governs. Background: AD-14.

The AD-14 prototype is a design aid outside the repository. The orchestrator may hand it to the
developer. The implementation follows the C-2 text; the prototype only shows one reading of it.

### Changes in Existing Files

#### File: `python/inguard/_redos.py`

1. **Rule 7, inline groups.** Add `_inline_groups(pattern: str) -> str`.
   - It replaces every single-branch group that has no quantifier and is no lookaround by its
     body. Escapes and character classes stay as they are.
   - `_check_regex_safety_cached` runs the first pass on the original text, as today. The second
     pass (`_PortableRegexParser(..., True)`) reads `_inline_groups(pattern)`.
   - The reason codes of the dialect checks and of the nested-quantifier check do not change.
2. **Terms.** Model the chain entry of C-2 with the fields `set`, `whole`, `req`, `o`, `p`, `oo`,
   `grp` and `blk`. Extend or replace `_RepeatEntry`. Compute the structure tree, structure
   equality, `fits`, "crosses", "absorb", "path" and "required-after" as C-2 defines them.
3. **Rules 1 to 6, 8 and 9** as written in C-2:
   - rule 1, pin by an absorbed element that the later repeat cannot cross;
   - rule 2, carry through required elements, the own-open limit and the group-number clause;
   - rules 3 and 4, assertions after a pair and the `^` exception;
   - rule 5, lookahead paths with a prefix that crosses variable-width elements;
   - rule 6, rotated copies and option B2;
   - rule 8, paths of alternation and optional groups;
   - rule 9, trailing repeats of optional groups.
   Within one element, the order of rule 2 holds: paths first, then the carry, then the trailing
   entries.
4. **Rule 10, cost.**
   - Constants: `_CHAIN_CAP = 32`, `_PATH_CAP = 64`, `_ABSORBED_CAP = 32`, `_WALK_CAP = 16`.
   - A chain longer than 32 entries rejects. More than 64 paths after a non-empty chain reject.
   - An entry stops absorbing after 32 distinct elements and stays in the chain.
   - A prefix walk stops after 16 elements. Every group entry still in the chain then becomes its
     rotated copy.
   - Three tables per check: `fits(element, set)`, the first set of a structure, and the id of a
     structure. They change no verdict.
5. Every reject of rules 1 to 10 returns `RegexSafetyResult(ok=False,
   reason="polynomial_backtracking")`. `MAX_REGEX_LENGTH` and the subprocess probe of
   `lintRulePack` stay unchanged.
6. The module docstring names rules 1 to 10 and the four caps.

#### File: `python/tests/test_canonical_redos.py`

1. `T3_CASES: list[tuple[str, str, str | None]]` — `(vector id, pattern, reason)` for the 69
   vectors of AC-4.3 listed below. `reason` is `"polynomial_backtracking"` for a reject and `None`
   for an accept. Task 003-04 copies the ids and patterns into `corpus/redos.json`.
2. `C2_EXAMPLES: list[tuple[str, str | None]]` — every pattern that the Rejected and Accepted
   lists and the traces of C-2 rules 1 to 10 name, with the verdict that the text gives. A
   pattern already in `T3_CASES` is left out.
3. `WRAP_ELEMENTS: dict[str, list[str]]` — the top-level elements of the 26 literal patterns of
   AC-1.1, AC-1.2, AC-1.4, AC-2.1, AC-2.2, AC-3.1, AC-3.2 and AC-3.3.
4. Tests:
   - `test_unit_t3_cases` (parametrized over `T3_CASES`): `ok` and `reason`.
   - `test_unit_t3_class_counts`: 26 ids start with `reject-t3-sec19-`, 6 with
     `reject-t3-sec1-false-`, 6 with `reject-t3-guard-`, 31 with `accept-t3-`.
   - `test_unit_c2_examples` (parametrized over `C2_EXAMPLES`).
   - `test_unit_group_wrap_invariance` (AC-3.4): for every split `X`, `Y` of the elements, with
     `X` and `Y` non-empty and neither a lone assertion, the forms `X(Y)`, `X(?:Y)`, `(X)Y`,
     `(?:X)Y` and `(X)(Y)` give the `ok` and `reason` of `XY`. The test asserts the number of
     splits. AD-14 reports 215; the hand-back explains a different count.
   - `test_unit_delimiter_cases_distinct` (AC-4.1): `DELIMITER_CASES` holds 81 entries and 81
     distinct patterns.

#### Vectors of AC-4.3

Literal patterns. `safe` is the target verdict. `base` is the `ok` value at `0efbcf9`; a row where
`base` differs from `safe` fails in the red run.

```text
id                                             safe   base   pattern
reject-t3-sec19-gap4-class-bounded-group       false  true   [ab-]*[-b]{1,3}(?:a-b)+!
reject-t3-sec19-gap4-group-bounded-group       false  true   (?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!
reject-t3-sec19-gap4-groups-bounded-run        false  true   (?:-a*){2,}a{1,3}(?:--*a){2,}!
reject-t3-sec19-gap4-dot-star-alternation      false  true   .*(?:password|secret).*$
reject-t3-sec19-gap6-rotation                  false  true   (?:ab)+a(?:ba)+!
reject-t3-sec19-gap6-rotation-dollar           false  true   (?:a-)+a*(?:-a)*$
reject-t3-sec19-res7-dot-star-group-dollar     false  true   .*(secret.*)$
reject-t3-sec19-res7-dot-star-group-x          false  true   .*(b.*)x
reject-t3-sec19-res7-nonspace-group-dollar     false  true   \S+(@\S+)$
reject-t3-sec19-res7-class-group-bang          false  true   [a-z]*([a-z]{2}[a-z]*)!
reject-t3-sec19-res8-letter-group              false  true   a*(a*b)
reject-t3-sec19-res8-dot-star-group            false  true   .*(.*x)
reject-t3-sec19-res8-nonspace-group            false  true   \S+(\S+@)
reject-t3-sec19-res9-lookahead-bounded         false  true   .*(?=c{1,3}.*x)
reject-t3-sec19-res9-group-lookahead           false  true   .*(?:c{1,3}(?=.*x))
reject-t3-sec19-res9-lookahead-alternation     false  true   .*(?=(?:password|secret).*x)
reject-t3-sec19-d13-absorbed-before-pair       false  true   .*x[a]*[a]*!
reject-t3-sec19-d13-alternation-group          false  true   a*(?:a*b|c)
reject-t3-sec19-d13-optional-group             false  true   .*(?:secret.*)?$
reject-t3-sec19-d13-optional-trailing-repeat   false  true   (?:[ab]b+)?b+$
reject-t3-sec19-d13-rotation-by-two            false  true   (?:abc)+ab(?:cab)+!
reject-t3-sec19-rule9-optional-trailing-bang   false  true   (?:[ab-]b+)?b+!
reject-t3-sec19-n1-nullable-branch-rotation    false  true   (?:ba)+(?:b?a|z)(?:ba)+!
reject-t3-sec19-n1-nullable-branch-carry       false  true   a*(?:ab?|z)a*!
reject-t3-sec1-false-rule6-reading             false  true   (?:-a*){1,3}a{1,3}-(?:-*a)+!
reject-t3-sec1-false-quadratic-optional        false  true   (?:xb+)?b+$
reject-t3-guard-group-wrapped-head             false  false  (.*secret).*$
reject-t3-guard-noncapture-wrapped-head        false  false  (?:.*secret).*$
reject-t3-guard-whole-set-pin                  false  false  [ab]*b(?:ab)+!
reject-t3-guard-trailing-count                 false  false  a*(?:a?b{0,5}|z)b+!
reject-t3-guard-b1-inner-group-trailing        false  false  (?:-(?:a+a)b+)+b+!
accept-t3-ac14-disjoint-bounded-separator      true   true   [a-z]+[0-9]{1,3}[a-z]+!
accept-t3-ac14-end-guard-lookahead             true   true   .*(?:password|secret).*(?=\s|$)
accept-t3-ac14-anchored-pair                   true   true   ^.*(?:password|secret).*$
accept-t3-ac34-anchor-in-leading-group        true   true   (^.*)(?:password|secret).*$
accept-t3-b1-guard-inner-group                true   true   (?:-(?:a+a)b+)+
accept-t3-b1-guard-inner-groups-dollar        true   true   (?:(?:[ab]*a)c+(?:c)-)+$
accept-t3-ac14-lookahead-no-open-repeat        true   true   .*(?=c{1,3}x)
accept-t3-ac22-separator-outside-group         true   true   (?:ab)+c(?:ba)+!
accept-t3-ac22-separator-not-iteration-start   true   true   (?:ab)+b(?:ba)+!
accept-t3-ac33-pinned-group                    true   true   [a-z]+(-[0-9]+)
accept-t3-ac33-literal-group                   true   true   .*(secret)
accept-t3-ac33-open-end-group                  true   true   .*(.*)
accept-t3-ac33-group-then-x                    true   true   (.*b)x
accept-t3-near-inlined-separator               true   false  a+(?:-a)[ab]*x!
accept-t3-near-pinned-bounded-dot              true   true   [^\n]{0,60}?five[ \t]+of[ \t]+six
accept-t3-near-chain-emptied                   true   true   [ab-]*[-b]{1,3}x(?:a-b)+!
accept-t3-near-bounded-word-run                true   true   [ \t]*[^\n]{0,30}(?:word|words)[^\n]*!
accept-t3-path-branch-group                    true   true   (?:ab)+(?:b(?:ab)+|q)!
accept-t3-path-flat                            true   true   (?:ab)+b(?:ab)+!
accept-t3-path-lookahead                       true   false  (?:ab)+(?=b(?:ab)+!)
accept-t3-optb-bounded-group                   true   true   (?:ab){1,40}[a-][-b]*!
accept-t3-optb-quadratic-guard                 true   true   (?:a-)*a?-{0,40}!
accept-t3-n4-req-class-b                       true   false  (?:[ab]b)+a*!
accept-t3-n4-req-class-x                       true   false  (?:.x)+y*!
```

The text block holds plain regex text. `\S`, `\s` and `\n` are regex escapes; a `|` is a plain
alternation bar.

Constructed patterns (C-2 rule 10), written as Python expressions. `L32` and `L33` stand for 32
and 33 distinct literal characters that the developer fixes once and reuses.

```text
id                                         safe   base   construction
reject-t3-sec19-walkstop-group             false  true   "(?:-xa*){2,}(?:" + "a"*16 + "-(?:xa*-)+y|z)!"
reject-t3-sec19-walkstop-lookahead         false  true   "(?:-xa*){2,}(?=" + "a"*16 + "-(?:xa*-)+y)!"
reject-t3-sec1-false-chain-33              false  true   "".join(c + "?" for c in L33)
reject-t3-sec1-false-groups-17             false  true   17 groups of the form (?:ab*)? with distinct letters
reject-t3-sec1-false-paths-65              false  true   "a*(?:" + "|".join(["b*c"]*65) + ")"
reject-t3-sec1-false-walk-17th             false  true   ".*(?:" + "a"*16 + "-a*x|z)!"
reject-t3-guard-absorbed-cap-33rd          false  false  ".*" + "0123456789ABCDEFGHIJKLMNOPQRSTUV" + "Z[0-9A-V]*!"
accept-t3-cap-chain-32                     true   true   "".join(c + "?" for c in L32)
accept-t3-cap-groups-16                    true   true   16 groups of the form (?:ab*)? with distinct letters
accept-t3-cap-paths-64                     true   true   "a*(?:" + "|".join(["b*c"]*64) + ")"
accept-t3-cap-absorbed-32-literals         true   true   ".*" + L32
accept-t3-cap-absorbed-33-literals         true   true   ".*" + L33
accept-t3-cap-absorbed-32nd-pin            true   false  ".*" + "0123456789ABCDEFGHIJKLMNOPQRSTU" + "Z[0-9A-U]*!"
accept-t3-cap-walk-15                      true   true   ".*(?:" + "a"*15 + "-a*x|z)!"
```

Counts: 26 `reject-t3-sec19-`, 6 `reject-t3-sec1-false-`, 6 `reject-t3-guard-`, 31 `accept-t3-`;
69 in total. Red rows: 32 rejects with `base` true and 5 accepts with `base` false (AC-4.3).

A construction above that differs from the C-2 rule 10 text is a defect of this file. The C-2 text
governs, and the hand-back names the difference.

#### File: `python/inguard/.AGENTS.md`, `python/tests/.AGENTS.md`

- Describe rules 1 to 10, the four caps, `T3_CASES`, `C2_EXAMPLES` and the invariance test.

### Component Integration

`check_regex_safety` serves custom `extraPatterns`, `excludePatterns`, `deny_if` `matches` and
placeholder matchers (rules C-7, C-8), and `lint_rule_pack`. The 23 bundled rules stay accepted
(AC-1.3). `corpus/redos.json` does not change here (PLAN rule 2).

## Execution Sequence

`tdd-strict`:

1. **Commit 1, tests only.** Add `T3_CASES`, `C2_EXAMPLES`, `WRAP_ELEMENTS` and the five tests.
   Mark each new test with `EXPECTED_FAIL_REASON`.
2. **Red run** at `0efbcf9` library code: `.venv/bin/python -m pytest
   python/tests/test_canonical_redos.py`. Expected failures:
   - the 37 red rows of the two blocks: `ok` is `True` for the 32 rejects and `False` for the 5
     accepts;
   - the `C2_EXAMPLES` and invariance cases whose verdict changes.
   - A row that passes in the red run, against its `base` column, stops the task for analysis.
3. **Commits 2 to n, implementation:** rule 7, then the Terms, rules 1 to 6, 8 and 9, then rule
   10. Each commit keeps the existing tests passing.
4. **Green run:** the full regression of this file passes.
5. **Mutants (AC-4.7)**, each applied as a local patch, run, recorded and reverted. None is
   committed:
   - M-R01: a variable-width required element ends the chain (rule 2) and ends a lookahead path
     prefix (rule 5), as at `0efbcf9`;
   - M-R02: rule 6 off: a crossed group entry keeps its first set, and no rotated copy joins at a
     nullable element;
   - M-R03: rule 7 off: `_inline_groups` returns its input.
6. Update both `.AGENTS.md` files.

**Stop conditions.** The task stops and reports to the orchestrator when:
- a bundled rule is rejected (AC-1.3);
- a `canonical-redos` fixture, a delimiter case or one of the 108 vectors changes its verdict or
  reason (AC-4.1, AC-4.2);
- a vector or example of this file cannot get its C-2 verdict without leaving the C-2 text.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-1.1 to AC-3.3, AC-3.5, AC-4.3):** `test_unit_t3_cases` → 69 of 69 pass;
   fails when one rule of 1 to 10 is removed (step 5).
2. **TC-E2E-02 (AC-1.3):** `node scripts/run-parity.mjs` → the dual `lintRulePack` accepts the 23
   bundled rules; fails when a rule is rejected.

### Unit Tests

1. **TC-UNIT-01:** `test_unit_c2_examples` → every C-2 example gets the verdict of the text.
2. **TC-UNIT-02 (AC-3.4):** `test_unit_group_wrap_invariance` → every split equals `XY`; fails when
   rule 7 is off.
3. **TC-UNIT-03 (AC-4.1):** `test_unit_delimiter_cases_distinct` → 81 entries, 81 distinct.
4. **TC-UNIT-04 (AC-4.1, AC-4.2):** the existing `canonical-redos` tests → 109 rejected and 37
   accepted fixtures keep verdict and reason; 81 delimiter cases and 108 vectors keep their
   verdicts.
5. **TC-UNIT-05 (AC-4.7):** M-R01, M-R02 and M-R03 each fail at least one `T3_CASES` row.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs` → 1589 compared, 0 diffs (the corpus is unchanged)
- CI: covered by the 003-11 run (gate 4: Python `lint_rule_pack` uses the changed static check)

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.1, AC-1.2, AC-2.1, AC-3.1, AC-3.2: the rejects of `T3_CASES` reject in Python with
  `polynomial_backtracking`.
- [x] AC-1.4, AC-2.2, AC-2.3, AC-3.3: the accepts are accepted in Python.
- [x] AC-1.3: the 23 bundled rules stay accepted; the dual `lintRulePack` of `run-parity`
  accepts the 23 rules; gate 4 is confirmed by the 003-11 run.
- [x] AC-3.4, AC-3.5: TC-UNIT-02 passes; the two guards stay rejected.
- [x] AC-4.1, AC-4.2: TC-UNIT-03 and TC-UNIT-04 pass.
- [x] AC-4.3, Python part: the red run shows the 37 red rows at `0efbcf9`.
- [x] AC-4.7, Python part: each mutant fails at least one `T3_CASES` row.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Hand-back Evidence

- The red run output with the ids of the failing rows, and the commit id of commit 1.
- The green run output.
- Per mutant: the patch summary and the ids of the failing rows.
- The split count of TC-UNIT-02.
- The constructions of `L32` and `L33` and the two group strings (16 and 17 groups).
- CI: covered by the 003-11 run.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. Not cuttable: SEC-19 is a `SEV-3` record. The timing
evidence (AC-4.5) and the sweep (AC-4.6, AC-4.8, AC-4.10) are Task 003-05.
