# Task 004-07b: Out-of-Fold, In-Sample, Origin and Stage-Share Rates

## Use Case Connection

- UC-2: Maintainer reproduces the composite numbers from stored scores (main scenario step 4,
  alternative A2).
- RTM: R-02, R-03, R-04.
- Acceptance criteria: AC-1.7 (rates by thresholds), AC-2.4 (judging part), AC-3.2, AC-3.4
  (in-sample row and difference), AC-4.2, AC-4.3, AC-5.6 (origin judging), AC-2.7 (T-4, T-6,
  T-8).

<!-- contract:goal -->

## Task Goal

Implement the stubs of AD-18 rule 3 that judge items: the pooled out-of-fold rates, the
in-sample rows, the rates of the suffixed items at their origin's fold fit, and the stage shares
of OR.

## Privacy and Safety Constraints

PLAN rule 8 applies in full:

- No agent opens a source (d) file, a runs directory, playground `runs/`, or any whip-insight
  file, and no agent runs a (d) step.
- Records are reached only through `analyze.py` (print rule, `script_main(main, always_d=True)`)
  and the spend sum of `run.py`.
- X reads no console or log output of the Horizon sidecar or of the local-only process.
- X writes the spike work directory only through the harness scripts and the commands of the
  task files. It opens no (d) file there.
- The OpenRouter key never enters the repository, a report, a JSON or an agent message.
- No test reads the spike work directory; tests use a temporary directory.
- No script accepts a non-loopback URL.
- The playground at `4f88868` stays unchanged unless the operator approves a change first.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `eval/decision-spike/analyze.py`

- `oof_rates(items, folds, fits, mode)`: each item at the fit of its own fold, which the other
  four folds made (Task 004-07a). Recall and FPR are pooled over the folds with `rate()` (count
  and Wilson interval), per language `ru`, `en` and `all`. A rate per fold is not reported.
- Unanswered items (AD-18 rule 4) are absent from the rates and counted in `unanswered`.
  Third-class items enter no rate.
- `insample_rates(items, final, mode)`: the final thresholds applied to (a) + (b), per language,
  with the same `rate()` rows. The composite JSON gives the difference to the out-of-fold row
  (AC-3.4, Task 004-11b).
- `origin_rates(e_items, ab_items, folds, fits, mode)`: an item of `e1`, `e1b`, `e2` or `e2b` is
  judged at the fold fit of its `origin` item.
  - The K3 baseline is the out-of-fold recall of the same origin items without the suffix.
  - It counts only the pairs whose origin item and suffixed item the engine answered (AD-18
    rule 3 trace).
- `stage_shares(items, folds, fits)`: per OR variant, the true and false positives that the
  Horizon stage flags alone, the engine stage alone, and both, at fold thresholds (AC-4.3).

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The pooled out-of-fold rule, the in-sample rows, the origin rule, the K3 pairs, the stage
  shares.

### Component Integration

Task 004-08 reads the rates for the bars. Task 004-10 reads the final `t_D` for the drift probe.
Task 004-11b writes the rates into the JSON.

## Execution Sequence

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2). On the stubs of
   Task 004-02 each raises `NotImplementedError` and gets
   `@pytest.mark.xfail(strict=True, raises=NotImplementedError,
   reason="EXPECTED_FAIL_REASON: stub of Task 004-02")`. Commit message:
   `test(task-004-07b): T-4, T-6, T-8 and rate tests (red: strict xfail)`.
2. **Green commit.** The functions, the markers removed, both `.AGENTS.md` files. TC-STUB-03 of
   Task 004-02 drops `oof_rates`, `insample_rates`, `origin_rates` and `stage_shares` (PLAN
   rule 3). Commit message:
   `feat(task-004-07b): out-of-fold, in-sample, origin and stage-share rates`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### Unit Tests

1. **T-4** — a hand-built set where the in-sample threshold differs from the out-of-fold one →
   each item is judged at the threshold of the other folds; fails when an item joins its own
   fit.
2. **T-6** — an unanswered item → counted, and absent from the rates of its engine; fails when
   it counts as an unflagged item.
3. **T-8** — an (e1) item whose `origin` item sits in fold 2 → judged at the fold-2 threshold;
   fails when the final threshold judges it.
4. **TC-UNIT-04 (K3 pairs):** one origin item unanswered of 105 → baseline and suffixed recall
   both use 104 pairs.
5. **TC-UNIT-05 (stage shares, AC-4.3):** Horizon-only, engine-only and both counts sum to the
   union's true and false positives.
6. **TC-UNIT-06 (per language, AC-3.2):** RU, EN and pooled rows each carry counts and a Wilson
   interval; the pooled counts are the sums.
7. **TC-UNIT-07 (in-sample, AC-3.4):** the final thresholds of a hand-built set → the in-sample
   row counts the items flagged at them; it differs from the out-of-fold row of T-4.
8. **TC-UNIT-08 (third class):** third-class items change no rate.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- an item judged at the final fit in place of its fold fit → T-4;
- an unanswered item counted as unflagged → T-6;
- (e) items at the final thresholds → T-8;
- the K3 baseline over all origin items → TC-UNIT-04;
- stage shares counted from the union only → TC-UNIT-05;
- pooled counts as a mean of fold rates → TC-UNIT-06.

### Regression Tests

- The steps of PLAN rule 5.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-1.7, AC-2.4: K1 and K2 rates on (a) + (b) are out-of-fold and pooled; (e) items use
  their origin's fold fit.
- [x] AC-3.2, AC-3.4, AC-4.2, AC-4.3: per-language rows, in-sample rows and stage shares exist
  in the function results.
- [x] AC-5.6: the suffixed items and their baseline use the same answered pairs.
- [x] AC-2.7: T-4, T-6 and T-8 pass and fail under their mutants.
- [x] Each mutant fails at least one test; the review lists the test ids.
- [x] Full regression passes; both `.AGENTS.md` files describe the rates.

## Hand-back Evidence

- The red run (strict `xfail` count) and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, tests first. Split from the former Task 004-07 with Task 004-07a (plan
review round 1, MINOR-12).
