# Task 003-11: Ledger Closure, SEC-18 Recheck Record, Final Sweep, PR Description

## Use Case Connection

- UC-2: Maintainer merges a change under CI
- UC-3: Maintainer rechecks the checkov closure
- UC-4: Operator decides on a decision-model prefilter
- RTM: R-01 to R-07, R-09
- Acceptance criteria: AC-4.9 (the SEC-1 text), AC-5.1 to AC-5.6, AC-7.3 (the WI-18 record),
  AC-9.2 (the SEC-18 line), AC-9.3, AC-9.4, AC-9.7, and the ledger table of TASK §7.

<!-- contract:goal -->

## Task Goal

Close the ledger records of TASK §7 after the CI run that proves their criteria. Record the SEC-18
recheck with its two triggers and finish the documents, so that the pull request meets the release
gate.

<!-- contract:changes -->

## Changes Description

### Date of the SEC-18 Recheck

- The old "Revisit" paragraph of SEC-18 asks for a recheck from 2026-12-08.
- TASK D-3 and §2.2 replace it: the recheck was read on 2026-12-03, and every checkov release up
  to 3.4.14 requires `asteval==1.0.6`. A recheck on 2026-12-08 cannot change that.
- This task writes the note dated 2026-12-03 from TASK §2.2 (AC-5.1). It replaces the old
  paragraph with the two triggers of AC-5.3.
- The release read of AC-5.6 runs on the day of this task, whatever the date. No step waits for
  2026-12-08.

### Changes in Existing Files

#### File: `docs/issues/sec-18-ci-only-checkov-closure-carries-asteval-and-ecdsa-advisories.md`

- AC-5.1: a note dated 2026-12-03 with checkov 3.4.12, 3.4.13 and 3.4.14, their `asteval` and
  `ecdsa` requirements and upload dates, and the source (PyPI JSON API), as TASK §2.2 states them.
- AC-5.3: the "Revisit" paragraph names two triggers, whichever comes first:
  - a checkov release newer than 3.4.14 that allows `asteval>=1.0.9` and is at least 7 days old;
  - a dated recheck by the maintainer on 2027-01-04.
- AC-5.6: the release read, appended with its date and result. Source:
  `https://pypi.org/pypi/checkov/json` for the release list and upload times, and
  `https://pypi.org/pypi/checkov/<version>/json` for `requires_dist` of each release newer than
  3.4.14.
  - When no such release allows `asteval>=1.0.9` at 7 days of age, the note says so.
  - When one does, the note names it, and the executor files the work-item of UC-3 A1 (TASK D-7)
    in `docs/backlog/` with its four steps and its `docs/BACKLOG.md` index line. The lock stays.
- AC-5.5: the status stays `documented`.

#### File: `ci/locks/.AGENTS.md`

- AC-5.4: the checkov paragraph states that checkov 3.4.8 to 3.4.14 require `asteval==1.0.6`,
  the read of 2026-12-03, the release read, and the two triggers.
- `ci/locks/checkov.lock` does not change (AC-5.2).

#### File: `docs/issues/sec-19-static-redos-check-accepts-high-degree-polynomial-patterns.md`

- `fixed` when no gap or review residual remains; else `mitigated`, with each residual listed
  (TASK §7). `resolved_by: TASK 003` where the status needs it.
- A resolution blockquote with each sub-item and its outcome: gap 4, gap 6, residuals 7, 8 and 9,
  the five shapes of TASK D-13. Each names its vectors, the AC-4.5 timings of Task 003-05, the
  mutants of Tasks 003-03 and 003-04, and the CI run id.
- A pattern of AC-4.5 that missed the bar is listed with its timings (Task 003-05, step 1).
- The evidence of Task 003-05 is `docs/reviews/evidence-003-05-sec19.md`.

#### File: `docs/issues/sec-1-static-redos-check-for-custom-regexes-is-a-heuristic.md`

- AC-4.9: the status stays `documented`. The text lists:
  - the shapes of the AC-4.6 over-rejected list (Task 003-05, step 2);
  - the quadratic `(?:xb+)?b+$` of rule C-2 rule 9;
  - the rule 6 reading vector `(?:-a*){1,3}a{1,3}-(?:-*a)+!` of AD-14;
  - the four cap classes of rule 10, one sentence each, with no slow input;
  - each AC-4.5 reject that missed the bar (Task 003-05, step 1);
  - that the subprocess probe of `lintRulePack` is unchanged.

#### File: `docs/backlog/wi-18-decision-model-detector-as-a-cheap-l2-prefilter.md`

- The outcome drafted in Task 003-09, by TASK §7. Each links the report.
  - go → `open`; the next step is the follow-up task of TASK D-18, and step 3 is whip-insight
    WI-63;
  - no-go → `dropped`, with a resolution blockquote;
  - defer → `open`.

#### File: `docs/KNOWN_ISSUES.md`, `docs/BACKLOG.md`

- The index lines of SEC-19, SEC-1, SEC-18 and WI-18 match their records. A dropped WI-18 moves
  to `## Closed`.

#### File: `CHANGELOG.md`

- AC-9.2: the SEC-18 line under `### Security` of `0.3.0`: the read dates, the result, the
  triggers.

#### File: `docs/architectures/system-architecture.md`

- The plan-level additions of PLAN rule 11. Each was in the PR notes of its task:
  - `_spike.py` in the Decision-Model Spike Harness component;
  - the option `--dist` of `scripts/redos-verdicts.mjs` in the ReDoS Sweep Tool component;
  - in the same component, the base extract by `git archive <base> python/inguard` in place of
    `git show <base>:python/inguard/...`.
- The options inside one script (`run.py --estimate-only`, the ZDR checks) stay in the PR notes
  only (PLAN rule 11). AD-15 and TASK AC-6.11 name `--unrecorded-usd`.

#### File: `docs/architectures/architecture-decisions.md`, `docs/architectures/functional-architecture.md`

- On no-go only, as AD-16 states: remove AD-16 and the `decisionDetector` item of the
  functional architecture. The executor lists the other mentions of the adapter
  (`docs/ARCHITECTURE.md` §1, `docs/architectures/security.md`, and any other hit of
  `git grep -n "decisionDetector\|DecisionDetector\|AD-16"`) for the orchestrator, which routes
  them to the architect.
- On defer (TASK D-21, 2026-12-04): one `Status` bullet at the top of AD-16. It names D-21, the
  AND and OR modes beside Horizon, and the judge form. It states that the follow-up task chooses
  the form after its measurements, and that whip-insight runs the Horizon sidecar when needed.
  AD-16 keeps its other text.

#### File: `.AGENTS.md` sweep (AC-9.4)

- Every directory that the branch edits has its `.AGENTS.md` updated. The command
  `git diff --name-only 0efbcf9...HEAD` lists the directories.

### Checks without an Edit

- AC-9.3: rule C-2 in `docs/architectures/interfaces-and-contract-rules.md` states rules 1 to 10.
  No clause marks gap 4, gap 6 or residuals 7 to 9 as open, unless SEC-19 stays `mitigated`. An
  edit that drops such a marker is allowed. A rule change stops the task (PLAN rule 11).
- AC-9.4: `docs/ARCHITECTURE.md` §1 names TASK 003.

## Execution Sequence

1. **Precondition.** Tasks 003-01 to 003-10 are `done`. After the operator's push and PR
   authorization (PLAN rule 6), the orchestrator pushes the branch and opens the draft pull
   request right after. The CI run of the head has all 17 jobs green; it covers gates 2 to 5 of every earlier
   task. Record its run id. A failing job is a finding of PLAN rule 10. AC-9.7: no record edit
   happens before this run.
2. **SEC-18.** The release read, then the SEC-18 note, the "Revisit" paragraph, the
   `ci/locks/.AGENTS.md` paragraph, the CHANGELOG line. Run
   `git diff --exit-code 0efbcf9 -- ci/locks/checkov.lock`.
3. **SEC-19, SEC-1, WI-18** and the index lines. Each edit names the run id of step 1.
4. **Architecture text:** the plan-level additions; on no-go, the AD-16 removal and the list;
   on defer, the AD-16 status bullet.
5. **Checks** of AC-9.3 and AC-9.4, and the `.AGENTS.md` sweep.
6. **Ledger check**, a command that is not committed: for each edited record, the frontmatter
   `status` equals the status of its index line, and a closed record has its index line under
   `## Closed`.
7. **PR description:**
   - the CI run id of step 1;
   - the evidence counts of Task 003-05: the sample size, `runtime_diff`, the over-rejected and
     loosened counts with their timed outcomes, the speed table;
   - the mutants of Tasks 003-03 and 003-04 and their failing ids;
   - the vector totals and, after a PLAN rule 10 fix, the new totals beside the AC-4.3 totals;
   - the report link, the decision D-21 and the WI-18 outcome;
   - the plan-level additions of PLAN rule 11 and the options inside one script;
   - for the architect: TC-E2E-01 of Task 003-07 runs the export on synthetic data inside the
     pytest job, read as "no CI job runs the export or the runs on real data" (AD-15);
   - the SEC-18 read result.
8. Push, under the operator's push and PR authorization of step 1. Wait for the CI run of the new
   head; the Release Gate of the plan follows.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-5.2):** `git diff --exit-code 0efbcf9 -- ci/locks/checkov.lock` exits 0.
2. **TC-E2E-02 (AC-9.7):** each record edit names a CI run whose jobs are green, and the run
   precedes the edit commit.
3. **TC-E2E-03:** the ledger check of step 6 reports no mismatch.

### Unit Tests

None. The task edits records and documents.

### Regression Tests

- `npm run build && CI=true npm test` (source hygiene covers `docs/`)
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: all 17 jobs on the new head (Release Gate)

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-4.9: SEC-1 stays `documented` and lists the six items above.
- [x] AC-5.1 to AC-5.6: the SEC-18 note, the two triggers, the `ci/locks/.AGENTS.md` paragraph,
  the unchanged lock, the status, the release read; a UC-3 A1 work-item when a trigger fired.
- [x] AC-7.3, WI-18 part: WI-18 holds the outcome of TASK §7 and links the report.
- [x] AC-9.2: the SEC-18 line is in CHANGELOG `0.3.0`.
- [x] AC-9.3, AC-9.4: the checks pass; every touched `.AGENTS.md` is updated.
- [x] AC-9.7: TC-E2E-02 holds.
- [x] SEC-19 is `fixed` or `mitigated` by TASK §7, with its resolution blockquote.

## Hand-back Evidence

- The release read: the releases newer than 3.4.14, their upload dates and `asteval`
  requirements, and the result.
- The status line and index line of each edited record.
- The ledger check output.
- The PR description.
- On no-go, the list of adapter mentions for the orchestrator.

## Notes

`[RELEASE]`. TASK D-22 replaces the first plan: the tag `v0.3.0` sits on the last commit of the
branch, the CHANGELOG release line is in this PR, and the orchestrator merges the PR and creates
the GitHub release.
