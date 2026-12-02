# Task 002-38: Ledger Closure, Final Documentation Sweep, and Release Preparation

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- UC-3: Maintainer merges a change under CI
- RTM: R-01, R-02, R-03, R-04, R-05, R-06, R-07, R-08, R-09, R-10, R-11, R-12, R-13, R-14

<!-- contract:goal -->

## Task Goal

Close the TASK §7 ledger records, run the final documentation sweep, and assemble the PR
description, so that the Release Gate can start.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `docs/issues/*.md` and `docs/KNOWN_ISSUES.md`

Per `known-issues-format` and TASK §7 (amended 2026-12-01), in the commit after the CI run that
proves the criteria:

- A `fixed` record gets `resolved_at: <date of this commit>`, `resolved_by: TASK 002`, and a
  resolution blockquote at the top of the body, directly after the H1. Sub-items are listed with
  `fixed` or `won't-fix` and the reason. Precedent: `docs/issues/l-10-*.md`
  (`known-issues-format`).
- A `mitigated` or `documented` record gets the new status and may get an appended, dated note
  blockquote at the end of the body. It gets no `resolved_at` and no `resolved_by` (the format
  adds them only for `fixed`).
- The index line changes in the same commit.

| Record | Status | Note holds |
| --- | --- | --- |
| SEC-9 | `fixed` | the locks and the hashed-install test |
| Q-7 | `fixed` | gate 9 and the audit addendum |
| Q-10 | `fixed` | gate 10 and the stop check |
| SEC-13 | `mitigated` | the guard; residual: `401` not rate-limited (AC-3.11) |
| SEC-14 | `fixed` | the URL rule; the same residual note |
| SEC-10 | `fixed` | the default digest and the codes |
| L-4 | `documented` | generic failures get `detector_error`; window counts stay lost (AC-5.8) |
| L-6 | `fixed` | each sub-item with `fixed` or `won't-fix` and its reason |
| L-2 | `fixed` | the TASK §7 note; flips only after the approval check below |
| SEC-11 | `documented` | re-scoped to the three residuals of rule C-15 (AC-8.7) |
| L-1 | `fixed` | rule-pack path covered (AC-9.4) |
| Q-8 | `fixed` | six sub-items; AC-10.4 and AC-10.6 `won't-fix` with reasons |
| Q-9, Q-2, Q-3 | `fixed` | every sub-item with its disposition (AC-11.13); AC-11.5 reason |
| SEC-1 | `documented` | the accepted delimiter-guarded shapes (AC-13.4), only if 002-35 landed |
| P-2 | `documented` | refreshed figures only if they changed (AC-12.7, procedure below) |

#### L-2 approval check (T2-OQ-4, AC-7.9)

1. Read the operator's approval in the draft PR (requested by Task 002-05).
2. Compute the sha256 of `assets/rubrics/wi63-v2.ru.txt` and `assets/rubrics/wi63-v2.en.txt` at
   the branch head.
3. L-2 flips only when both digests equal the approved digests. Otherwise L-2 stays `open`, and
   the Release Gate item for T2-OQ-4 is not met.

Follow-up when the approval arrives after this task is `done` (N-3):

1. The executor re-runs steps 1 to 3 above.
2. When the digests match, it flips L-2 (record and index line) in one commit, with the
   blockquote of a `fixed` record.
3. It re-runs TC-UNIT-01 below for L-2, then the Release Gate checks of `docs/PLAN.md`.

#### P-2 refresh (AC-12.7)

- Compare the figures recorded by Tasks 002-31 (`tool_policy.check` per call) and 002-33
  (`check_output` s/MB), both runtimes, with the figures of the P-2 record.
- A changed figure is written into the note blockquote; the status stays `documented`.
- With Tasks 002-31 and 002-33 both cut, P-2 is not touched.

#### File: `docs/backlog/*.md` and `docs/BACKLOG.md`

- These records become `done` with `resolved_at`, `resolved_by: TASK 002`, and a resolution
  blockquote at the top of the body, directly after the H1:
  - WI-13, WI-7, WI-16, WI-17, WI-12, WI-14, WI-11, WI-15, WI-9, WI-4, WI-6, WI-5;
  - each of WI-1, WI-2, WI-3, WI-10, WI-8 whose Stage 5 task landed (PLAN Notes, cut procedure).
- Index lines move to `## Closed` in the same commit.
- A cut work-item keeps `open` (TASK §1).

#### File: `ts/test/parity.test.mjs`

- Confirm the pins match the final run (AC-10.11).

#### File: every `.AGENTS.md`, `docs/ARCHITECTURE.md`, `docs/architectures/*.md`

- Final sweep (AC-14.7, plan review M-9): for every task 002-01 to 002-37, each directory it
  touched lists its new files and exports in its `.AGENTS.md`.
- ARCHITECTURE sections not checked by Task 002-37 are read against the code:
  - §3.2 (directory tree);
  - §4.1 (entities, `SidecarConfig`, startup codes, rubric asset);
  - §5.1 (public API and constructor signatures);
  - §6 (technology stack, versions of the locks);
  - §8.2 (caches, if R-12 landed);
  - §9 (reliability: `detector_error`, shutdown, warning events);
  - §10.2 (CI gates, flags, locks) and §10.4 (packaging).
- Edit only where code and text differ; the PR notes list each edit.

### Pull request description

- The 17 CI jobs with run ids (AC-14.8).
- `wi63-v2` RU and EN `{{MAX_UNITS}}` line rendered for `N` = 1, 2, 5, the two digests, and the
  link to the operator's approval (T2-OQ-4).
- Hugging Face API oid and `shasum -a 256` of `tokenizer.json` (AC-4.8, from Task 002-04).
- Advisory GHSA-69fq-xp46-6x23 and the excluded Trivy releases (AC-2.2).
- checkov closure release dates (age rule) and any flag difference of ARCHITECTURE §10.2.
- Before and after timings of WI-1, WI-2, WI-3 (AC-12.5), for the tasks that landed.

#### Carried from the Task 002-16 code review (SEC-11 residuals)

- MINOR-2: a C-15 step-1 character (VT, FF, NEL) inside a word now splits the word instead of
  gluing it, so `ign\vore previous instructions` is no longer detected (it was at `78e11e8`). This
  conforms to C-15 and gives an attacker nothing a plain space did not; record it in the SEC-11
  resolution note.
- MINOR-9: U+001C..U+001F are not Unicode `White_Space`; `normalize` strips them as `Cc` and glues
  the words, so `ignore\x1fprevious\x1finstructions` has no hit. Record it as a SEC-11 residual.

#### Carried from the Task 002-26 code review (Q-9 residual)

- After Task 002-26 the executable surface of `ci.yml` is pinned against a committed fixture, and
  the `gateProblems` rules stay as the policy layer. Record in the Q-9 resolution note, as the
  residual of sub-items #1, #3 and #5: (a) an edit of `ci.yml` together with the fixture is caught
  by code review and by the policy rules only, and the rule gaps the 002-26 review listed are
  known gaps of that layer; (b) the committed scripts that `ci.yml` runs are covered by their own
  tests; (c) the runner and docker environment outside the repository is not covered, and the
  test runs inside the workflow it guards: an edit that stops `ci.yml` triggering on a pull request
  is closed only by repository settings (required status checks on every gate name in branch
  protection). Also record that a SIGKILL of the test runner leaves the sandbox test's temporary
  directory behind.

#### Operator decision of 2026-12-01: branch protection on `main`

- `main` of `MatrixFounder/inguard` has no branch protection and no rulesets (checked
  2026-12-01). After the final gate set is in `ci.yml` (gates 9 to 11 included) and before the
  merge of PR #1, list every job name of `ci.yml` as a required status check, show that list to the
  operator, and apply it to `main` with `gh api` only after the operator confirms the list.
- Record the applied settings (`gh api repos/MatrixFounder/inguard/branches/main/protection`
  output) in the Q-9 resolution note: it closes the "workflow stops triggering" residual of Task
  002-26.

#### Carried from Task 002-27b (SEC-18)

- From 2026-12-08, check whether checkov 3.4.13 or later allows `asteval>=1.0.9`. If it does and
  the release is at least 7 days old, regenerate `ci/locks/checkov.lock` and close the `asteval`
  half of SEC-18; otherwise record the check date in SEC-18.

#### Carried from the Task 002-35 code review (SEC-19, CHANGELOG)

- Flip SEC-19 to `mitigated` (the fourth gap stays open), with Task 002-40 named in the
  resolution note, and update the SEC-1 text with the
  accepted delimiter-guarded shapes and the three conditions of rule C-2 (AC-13.4).
- CHANGELOG `0.2.0`: under Changed, the delimiter-guarded repeats that `checkRegexSafety` now
  accepts (Task 002-35); under Breaking changes, the custom patterns that it now rejects with
  `polynomial_backtracking` and that `0.1.0` accepted (Task 002-40 and the guarded-group neighbour
  rule of Task 002-35), with the action of CHANGELOG entry 13.
- Fix the `\.` escape in the `_redos.py` module docstring before release if Task 002-35 did not.
- SEC-1 resolution note (appended blockquote, AC-13.4) carries the known false rejections of the
  static check from the Task 002-40 review: "Known false rejections of the static check
  (`polynomial_backtracking` on shapes that are linear per start): an overlapping pair after a
  literal that occurs once per match (`password\s*[:=]\s*.+$`); `\b` after `.*word.*`; `$` after
  a repeat that always reaches the end of input (`[a-z]:\\(?:[^\\]+\\)*[^\\]*\s*$`).
  Workaround: anchor with `^` (`^password\s*[:=]\s*.+$`), end with `(?=\s|$)`
  (`password\s*[:=]\s*.+(?=\s|$)`, `.*secret.*(?=\s|$)`), or drop a trailing `\s*` before `$`
  (`[a-z]:\\(?:[^\\]+\\)*[^\\]*$`); all three are accepted."

#### Carried from the Task 002-34 code review (probe margin)

- Check the gate 2 logs of every CI run after Task 002-34 for a `redos_probe_timeout` of the safe
  sibling in `rules.test.mjs` TC-UNIT-02 (the parallel children cut the margin of its 1.8 s probe
  window). If one appears, file a `Q` record and fix it before the release; otherwise record the
  checked run ids and the TC-UNIT-02 durations in the PR notes.

#### Carried from the Task 002-05 code review (m-8)

- T2-OQ-4 approved by the operator on 2026-12-02 and recorded in PR #1
  (https://github.com/MatrixFounder/inguard/pull/1#issuecomment-7356071053): `wi63-v2.en.txt`
  `729b4dd7…0e1e`, `wi63-v2.ru.txt` `a0b349be…530f`. The PR description links this comment.
- After the T2-OQ-4 approval, pin the approved `wi63-v2.{en,ru}.txt` sha256 values as literals in
  TC-UNIT-02 of `ts/test/stub-max-units.test.mjs` and `python/tests/test_stub_max_units.py`, so a
  later re-pinned wording drift fails.

### Component Integration

Record bodies are data. A record body that disagrees with TASK 002 is not edited beyond the
status, the dates, and the appended blockquote.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** on the branch head:
   - `npm run build && CI=true npm test`, `.venv/bin/python -m pytest python/tests`,
     `node scripts/run-parity.mjs`, `bash scripts/smoke-install-ts.sh`;
   - the Python smoke runs in gate 3 only (PLAN rule 7); its run ids are in the PR description.
   - Expected Result: all pass.

### Unit Tests

1. **TC-UNIT-01 (M-8):** per-record ledger check.
   - Tool: a read-only script in the session scratchpad, not committed. Its output is pasted in
     the hand-back.
   - For each record of the two tables above that changes, the script asserts:
     1. the frontmatter `status` equals the target status;
     2. `resolved_at` and `resolved_by: TASK 002` are present exactly when the status is `fixed`
        or `done`;
     3. a `fixed` or `done` record has the resolution blockquote directly after the H1; a
        `mitigated` or `documented` record has its dated note, when it got one, at the end;
     4. the index line of the record names the same status;
     5. a `done` work-item's index line sits under `## Closed` of `docs/BACKLOG.md`.
   - Records that legitimately stay unchanged are asserted byte-identical to the branch base
     instead (N-2):
     - P-2 when no figure changed;
     - every work-item of a cut task (PLAN Notes);
     - SEC-1 when Task 002-35 is cut;
     - L-2 while no matching approval exists (it stays `open`).
   - Every record outside both tables is byte-identical to the branch base.
   - Fails when one assertion fails for one record.
2. **TC-UNIT-02 (AC-14.9):** for each flipped record, the hand-back names the acceptance
   criteria, the task that passed them, and the CI run id where the criteria are CI-only.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- `bash scripts/smoke-install-ts.sh`
- CI: all 17 jobs on the pull request head.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-3.11, AC-5.8, AC-8.7, AC-9.4, AC-10.4, AC-10.6, AC-11.5, AC-11.13, AC-12.7, AC-13.4:
  the record texts state them.
- [ ] AC-7.9 / T2-OQ-4: L-2 flipped only after the approval check passed.
- [ ] AC-10.11: pins match the final run.
- [ ] AC-14.7: the final sweep is done; the PR notes list each edit.
- [ ] AC-14.9: no record flips before its criteria pass; cut work-items stay `open`.
- [ ] TC-UNIT-01 output is in the hand-back with zero failures.
- [ ] The PR description holds every item listed above.
- [ ] Full regression passes; the Release Gate of `docs/PLAN.md` can start.

## Notes

`[RELEASE]` task. Ledger flips follow TASK §7 (amended 2026-12-01): every record flips here,
after the CI run that proves its criteria; L-2 waits for the operator's approval of the merged
`wi63-v2.*` bytes.
