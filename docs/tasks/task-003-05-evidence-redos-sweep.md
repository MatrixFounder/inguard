# Task 003-05: SEC-19 Evidence — Timing, Sample Sweep, Loosening Check, Check Speed

## Use Case Connection

- UC-2: Maintainer merges a change under CI
- RTM: R-04
- Acceptance criteria: AC-4.5, AC-4.6, AC-4.8, AC-4.10, and the lists of AC-4.9. All are
  hand-back evidence, not CI tests.

<!-- contract:goal -->

## Task Goal

Run the ReDoS sweep tool against the rule C-2 change so that the hand-back holds the counts and
lists of AC-4.5, AC-4.6, AC-4.8 and AC-4.10.

<!-- contract:changes -->

## Changes Description

### Inputs

- `scripts/redos_sweep.py` and `scripts/redos-verdicts.mjs` (Task 003-01).
- The branch after Task 003-04: both runtimes carry rules 1 to 10, and `corpus/redos.json` holds
  177 vectors.
- A `0efbcf9` build in a git worktree outside the repository, for the base TS times of AC-4.8.

### Files

No file changes when every check passes. The raw JSON lines stay outside the repository; the
hand-back quotes the summaries and lists.

A defect found here is fixed in this task (TASK §2.4, PLAN rule 10):

- `python/inguard/_redos.py`, `ts/src/_redos.ts`;
- `corpus/redos.json`, both `REDOS_EXPECTED` maps, both `T3_CASES` lists, the parity pins;
- `.AGENTS.md` of every edited directory.

A defect whose fix leaves the C-2 text stops the task. The orchestrator routes it to the
architect (PLAN rule 11).

## Execution Sequence

Run each step with `.venv/bin/python scripts/redos_sweep.py`. Probes run one at a time.

1. **AC-4.5, new rejects.** Build a pattern file of the 26 `reject-t3-sec19-*` and the 6
   `reject-t3-sec1-false-*` vectors from `corpus/redos.json`. Run `time --runtime both`.
   - Each of the 26 meets the AC-4.4 bar. The probe regex does not depend on the checker, so the
     result holds at `0efbcf9`.
   - The two walk-stop vectors meet it on the witness `(-x` + `a`×16`)^k` + `#` (C-2 rule 10).
   - A pattern that misses leaves AC-1.1 to AC-3.2. The hand-back lists it with its timings for
     the SEC-19 note. Its vector and the AC-4.3 counts stay. A reject verdict then goes into the
     SEC-1 false-rejection list (Task 003-11).
   - For the 6 false-rejection rejects, the hand-back gives the growth per doubling.
2. **AC-4.6, sample.** `sample --count 30000 --base 0efbcf9` with the default seed.
   - `runtime_diff` is 0. A diff is a defect.
   - The hand-back lists every pattern of `base_accept_work_reject`, with the count.
   - `time --subset 200` times a seeded subset of that list. The hand-back states the counts that
     meet, miss and are not measured.
   - The misses, grouped by shape as AD-14 groups them, form the SEC-1 list of AC-4.9.
   - No operator decision is needed whatever the share of misses (TASK D-17).
3. **AC-4.10, loosening.** `sample ... --list loose` gives `base_reject_work_accept`.
   - The hand-back lists every pattern and the count.
   - Every listed pattern is timed. Above 500 patterns, `time --subset 500` times a seeded subset.
   - The five accept vectors that `0efbcf9` rejects are timed the same way:
     - `accept-t3-near-inlined-separator`;
     - `accept-t3-path-lookahead`;
     - `accept-t3-n4-req-class-b`;
     - `accept-t3-n4-req-class-x`;
     - `accept-t3-cap-absorbed-32nd-pin`.
   - A pattern that meets the bar is a defect, fixed before merge.
4. **AC-4.8, check speed.** `speed --sample <step 2 output> --base 0efbcf9 --base-dist <dir>`.
   - Per runtime, the whole sample takes at most twice its time at `0efbcf9`.
   - Per runtime, the 511-code-point SEC-19 pattern takes under 50 ms.
   - Per runtime, each crafted pattern of the AD-14 check-speed table takes under 100 ms. The
     table includes W1, W3, W6, W8, W10 and S1 of the Task 003-03 code review (M1, round 2
     MAJOR-2, round 3).
   - The cap vectors of AC-4.3 give the rule 10 verdicts on both sides of each cap. The parity run
     of Task 003-04 shows it; the hand-back quotes the ids.
5. **Defects.** For each defect of steps 2 to 4, `tdd-strict`:
   - commit 1 adds the pattern as a vector of `corpus/redos.json` and moves the pins;
   - the next commits fix both runtimes;
   - steps 1 to 4 run again.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-4.5):** step 1 → 26 of 26 meet; the walk-stop pair meets on the witness.
2. **TC-E2E-02 (AC-4.6):** step 2 → at least 30,000 patterns, `runtime_diff = 0`, the
   over-rejected list and its timed counts.
3. **TC-E2E-03 (AC-4.10):** step 3 → 0 timed patterns meet the bar.
4. **TC-E2E-04 (AC-4.8):** step 4 → ratio at most 2 per runtime; 511-code-point pattern under
   50 ms; each crafted pattern under 100 ms.

### Unit Tests

None. A defect fix of step 5 adds its vector, which the corpus tests and the parity runner check.

### Regression Tests

Only when step 5 changes a file:

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: covered by the 003-11 run (gate 4)

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-4.5: the timings of the 26 new rejects and the growth of the 6 false-rejection rejects
  are in the hand-back.
- [x] AC-4.6: the sample, the runtime diff, the over-rejected list and its timed counts are in the
  hand-back.
- [x] AC-4.8: the four speed checks pass in both runtimes.
- [x] AC-4.10: the loosened list, its timed counts and the five accept vectors are in the
  hand-back; no timed pattern meets the bar.
- [x] AC-4.9 input: the SEC-1 shape list is in the hand-back.
- [x] Every defect of step 5 is fixed, with its vector and the PR note of PLAN rule 10.

## Hand-back Evidence

- The seed, the sample size and the run times.
- Step 1: per pattern, the outcome, runtime, `n`, the two times and the ratio.
- Step 2: the summary line; the over-rejected list; the timed counts; the shapes for SEC-1.
- Step 3: the loosened list; the timed counts; the five accept vectors.
- Step 4: the speed table per runtime.
- For CHANGELOG `0.3.0` (Task 003-10): the loosened shapes, grouped as in step 2.
- Each defect with its vector id, its fix commits and the new totals.

## Notes

`[EVIDENCE]`, single task (PLAN rule 1). It can take hours of wall time: each probe has a 10 s
kill, and probes run one at a time. The orchestrator may run it in the background.

The hand-back is `docs/reviews/evidence-003-05-sec19.md`.
