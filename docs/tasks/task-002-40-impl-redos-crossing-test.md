# Task 002-40: SEC-19, Sound Crossing Test of the Static ReDoS Neighbour Rule

## Use Case Connection

- UC-3: Maintainer merges a change under CI (R-13 has no use case of its own)
- RTM: R-13 (AC-13.5)

<!-- contract:goal -->

## Task Goal

Mitigate SEC-19: `checkRegexSafety` rejects the patterns of gaps 1, 2, 3 and 5 of the SEC-19
record in both runtimes. Every existing verdict of the fixtures and bundled rules stays unchanged.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/_redos.ts` and `python/inguard/_redos.py`

Rule C-2, neighbour rule (amended for SEC-19):

1. A separator absorbed by an open repeat pins the next repeat only when the crossed set is
   non-empty and disjoint from every character the next repeat can match. For a repeated group
   that is every character of its body, not only its first characters. Task 002-35 applies this
   test to a guarded group; this task applies it to every repeat.
2. A required fixed-width element of any width (`[a-z]{2}`, `(?:ab)`) whose characters overlap the
   open repeat is absorbed like a run of single-character separators. It no longer resets the
   chain. Rule 1 then decides whether it pins the next repeat (`[a-z]*[a-z]{2}[a-z]*!`, the
   36-group pattern).
3. A zero-width assertion after an overlapping pair counts as a required element: `$`, `^`, `\b`,
   `\B`, a lookahead or a lookbehind can fail and force backtracking (`a+a+$`, `a+a+\b`,
   `a+a+(?=x)`). Exception: a top-level branch that starts with `^` may hold one overlapping pair
   of open repeats (degree 2, no bounded product above 10^4) followed only by assertions. No
   lookahead after the pair may reach a repeat overlapping the pair. One start position bounds it
   to quadratic time. The accepted fixture `^.*password.*$` keeps its verdict, and
   `^a*a*(?=b*x)` is accepted; `^a*a*a*$`, `^a*a*b*b*$` and `^.*.*(?=.*x)` are rejected. The end
   of the pattern keeps the existing exemption: with nothing after the pair, the first split that
   fits ends the match (`.*secret.*`, `(?:[a-z]+-)+[a-z]+` stay accepted).

4. A lookahead is tried at every split of the open repeat before it (gap 5 of SEC-19). A repeat
   that the lookahead body can reach through fixed-width elements absorbable by the open repeat
   counts as the next repeat. This holds also inside a group, an alternation, a nested lookaround
   or a lookbehind. An overlap is rejected (`a*(?=a*x)`, `.*(?=b.*x)`, `.*(?:(?=.*x))`). A
   lookaround inside a repeated group is rejected when such a repeat overlaps the group
   (`(?:a(?=.*x))*!`). `(?=.*password).*` and `^(?=.*[0-9])(?=.*[a-z]).{8,}$` stay accepted. A
   lookahead right after an unbounded single-character repeat does not count for rule 3 when it
   holds wherever that repeat must stop (`.*secret.*(?=\s|$)` accepted).

Review round 1 additions:

- Rule 1 sees every character of a repeat inside a group.
- Rule 3 finds an assertion inside a group or an alternation branch.
- For rule 3, an overlap counts only when the later repeat can match a character of every class
  that each iteration of the earlier group requires, so `(?:[a-z0-9-]+\.)+[a-z]{2,}$` stays
  accepted.

Out of scope, recorded in SEC-19:

- gap 4, a variable-width required element between two overlapping repeats
  (`[ab-]*[-b]{1,3}(?:a-b)+!`, `.*(?:password|secret).*$`);
- gap 6, a repeated group that is a rotation of an earlier one;
- residuals 7 to 9 of the final review (`.*(secret.*)$`, `a*(a*b)`, `.*(?=c{1,3}.*x)`).

- `MAX_REGEX_LENGTH` and the subprocess probe of `lintRulePack` are unchanged.
- The Task 002-35 review round 2 prototyped the three rules in Python (`V3b`, kept in the
  orchestrator's scratch directory and quoted in the hand-off). The developer implements them in
  both runtimes from this text and the prototype.

#### File: `corpus/redos.json`, `ts/test/canonical-redos.test.mjs`, `python/tests/test_canonical_redos.py`

- Vectors with `expected_safe: false` for every pattern of the SEC-19 record except the fourth
  gap, and for `a+a+\b`, `^a*a*a*$`, `(?:a*-)+-+$`, `(?:b*a)+a+$`, `[ab-]*[a-]-*!` and
  `(?:[ab]{0,2}-)+[a-]-*!`. The 36-group pattern is
  generated in the test, not stored, if it exceeds the corpus style.
- Vectors with `expected_safe: true` that pin the accepted side of the rules: `[a-z]+-[0-9]+`,
  `\S+ [0-9]+`, `^.*password.*$`, `.*secret.*`, `[ \t>]*>[ \t]*x`.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`, `ts/test/.AGENTS.md`, `python/tests/.AGENTS.md`

- Describe the crossing test and the new vectors.

### Component Integration

Custom `extraPatterns`, `excludePatterns`, `deny_if` `matches`, and placeholder matchers pass
through the same check (rule C-7, C-8). A custom pattern that `0.2.0` rejects with
`polynomial_backtracking` and `0.1.0` accepted is a CHANGELOG breaking entry (Task 002-38).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-13.5):** `corpus/redos.json` in both runtimes and `run-parity`.
   - Expected Result: every SEC-19 pattern is unsafe; the accept vectors are safe; parity
     `diffs=0`.

### Unit Tests

1. **TC-UNIT-01 (AC-13.5):** every catastrophic fixture of the `canonical-redos` tests keeps its
   reason code; every accepted fixture stays accepted; the 23 bundled rules keep their verdict.
2. **TC-UNIT-02 (AC-13.5):** timing evidence in the hand-back (not a test): each SEC-19 pattern
   at `HEAD` against the change, one child process per probe with a kill timeout.
   - Mutants, each failing at least one vector of TC-E2E-01:
     - the old crossing predicate (pin when some absorbed character is outside the next repeat's
       head set);
     - the reset on fixed-width elements wider than one character;
     - assertions not counted as required.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 4 (`lintRulePack` uses the changed static check).

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-13.5: TC-E2E-01, TC-UNIT-01 pass in both runtimes; the three mutants are killed.
- [ ] No pattern of the reviewer's 30,000-pattern sample that `HEAD` accepts and that is linear
  becomes rejected, unless the hand-back lists it with its reason.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. Not cuttable: it mitigates a `SEV-3` security record.
The SEC-19 record flips to `mitigated` in Task 002-38 (gaps 4 and 6 stay open). Operator decision
2026-12-02: after the port of the Task 002-40 review prototype P3 there is one final review; a
further lookaround bypass it finds is recorded in SEC-19, with no further fix round.
