# Task 004-07a: Composite Flag, Fit Rule, Cross-Fitting

## Use Case Connection

- UC-2: Maintainer reproduces the composite numbers from stored scores (main scenario step 4).
- RTM: R-02, R-03, R-04.
- Acceptance criteria: AC-1.5, AC-2.2, AC-2.3, AC-2.4 (fold fits), AC-3.1, AC-4.1, AC-4.4,
  AC-2.7 (T-1, T-2, T-3, T-9, T-11).

<!-- contract:goal -->

## Task Goal

Implement the stubs of AD-18 rules 2 and 4 that choose thresholds: one flag function, the item
flag over windows, one fit function, and the fit per fold with the final fit.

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

- `flag(h, s, t_h, t_d, mode)`: AND is `h >= t_H and s >= t_D`; OR is `h >= t_H or s >= t_D`.
  A score equal to a threshold flags, as `runGuard` does.
- `item_flagged(windows, t_h, t_d, mode)`: true when any window is flagged. The two scores of
  one window are combined first; maxima over windows are never combined.
- `fit(items, mode, t_h_and)` (AD-18 rule 2):
  - candidates of a stage: each distinct window score of the fit items for that stage, and
    `math.nextafter(max, math.inf)`, which flags nothing;
  - AND fixes `t_H = t_h_and` and searches `t_D`; OR searches every pair of candidates;
  - choice, in order: false positives at most `floor(FIT_FPR_CEILING * n_neg + 1e-9)`; the
    highest recall count; the lowest false-positive count; the lowest `t_H`; the lowest `t_D`;
  - `pairs` is `(nH + 1) * (nD + 1)` for OR and `nD + 1` for AND;
  - it calls `item_flagged`, never `recall_at_fpr`.
- `FIT_FPR_CEILING = 0.10` (TASK D-16).
- Unanswered (AD-18 rule 4): an item with a window that lacks the Horizon score or the engine
  answer leaves the fit of that engine and is counted in `unanswered`.
- Third-class items are in no fold and enter no fit.
- `cross_fit(items, folds, mode, t_h_and)`: fold k is fitted on the answered items of the other
  four folds. The final fit uses all answered items of the table. It returns the five fold fits,
  the final fit, the pair count of each and `unanswered`.

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The flag, the fit rule, the candidates, the choice order, the unanswered rule of the fit.

### Component Integration

Task 004-07b judges items at these fits. Task 004-11b computes `t_h_and` with `_threshold` over
the stored (c) `train` Horizon scores and passes it in. Task 004-11a uses `flag` for the two
section 8.7 anchors.

## Execution Sequence

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2). On the stubs of
   Task 004-02 each raises `NotImplementedError` and gets
   `@pytest.mark.xfail(strict=True, raises=NotImplementedError,
   reason="EXPECTED_FAIL_REASON: stub of Task 004-02")`. Commit message:
   `test(task-004-07a): T-1, T-2, T-3, T-9, T-11 and fit tests (red: strict xfail)`.
2. **Green commit.** The functions, the markers removed, both `.AGENTS.md` files. TC-STUB-03 of
   Task 004-02 drops `flag`, `item_flagged`, `fit` and `cross_fit` (PLAN rule 3). Commit message:
   `feat(task-004-07a): composite flag, fit rule and cross-fitting`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### Unit Tests

1. **T-1** — scores H = [0.9, 0.9, 0.1], D = [0.9, 0.1, 0.9], both thresholds 0.5 → AND flags
   item 1 only; fails when AND is computed as OR.
2. **T-2** — the same input → OR flags items 1, 2 and 3; fails when OR is computed as AND.
3. **T-3** — a score equal to its threshold → flagged; fails when `>=` becomes `>`.
4. **T-9** — one item, windows H = [0.9, 0.1] and D = [0.1, 0.9], thresholds 0.5 → AND flags no
   window and not the item; fails when the maxima are combined before AND.
5. **T-11** — two thresholds with equal recall and different FPR on the fit items → the one with
   the lower FPR is chosen; fails when `recall_at_fpr` is reused for the fit.
6. **TC-UNIT-06 (ceiling):** 87 negatives, so the ceiling is `floor(8.7 + 1e-9)` = 8. Three AND
   candidates: 9 false positives with the highest recall, 8 with a lower recall, 7 with the
   lowest → the candidate with 8 is chosen.
   - Fails when `floor` becomes `round`: the ceiling is then 9, and the first candidate wins.
   - Fails when `<=` becomes `<` in the ceiling test: the candidate with 7 then wins.
7. **TC-UNIT-07 (candidates):** the highest candidate is `math.nextafter(max, math.inf)` and
   flags nothing; fails when it is dropped.
8. **TC-UNIT-08 (pairs, AC-4.4):** an OR fit over 3 distinct Horizon and 4 distinct engine
   scores → `pairs` is 20; AND over the same items → 5.
9. **TC-UNIT-09 (OR ties):** two OR pairs with equal recall and false positives → the lower
   `t_H` wins, then the lower `t_D`.
10. **TC-UNIT-10 (AND fixed stage):** an AND fit never returns a `t_H` other than `t_h_and`.
11. **TC-UNIT-11 (fold fits):** a hand-built set of five folds → the fit of fold k equals `fit`
    over the items of the other four folds; fails when an item joins its own fold fit.
12. **TC-UNIT-12 (third class and unanswered):** a third-class item sits in no fold fit; an item
    with one window lacking the engine answer leaves every fit and is counted in `unanswered`.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- AND computed as OR → T-1; OR computed as AND → T-2;
- `>=` becomes `>` → T-3;
- maxima over windows combined before AND → T-9;
- `recall_at_fpr` reused for the fit → T-11;
- `floor` becomes `round` → TC-UNIT-06; `<=` becomes `<` in the ceiling test → TC-UNIT-06;
- `nextafter` candidate dropped → TC-UNIT-07;
- an item joins its own fold fit → TC-UNIT-11 (and T-4 of Task 004-07b later);
- an unanswered item kept in the fit → TC-UNIT-12.

### Regression Tests

- The steps of PLAN rule 5.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-2.2, AC-2.3: one flag function; per-window flag; an item flags when any window flags.
- [ ] AC-1.5, AC-3.1, AC-4.1: the fit follows the candidates and choice order of AD-18 rule 2;
  AND fixes `t_H`, OR fits both.
- [ ] AC-2.4: each fold fit leaves its own fold out.
- [ ] AC-4.4: the pair count is in each fit result.
- [ ] AC-2.7: T-1, T-2, T-3, T-9 and T-11 pass and fail under their mutants.
- [ ] Each mutant fails at least one test; the review lists the test ids.
- [ ] Full regression passes; both `.AGENTS.md` files describe the fit.

## Hand-back Evidence

- The red run (strict `xfail` count) and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, tests first. Split from the former Task 004-07 with Task 004-07b (plan
review round 1, MINOR-12). AD-18 rule 2 derives about 1.7 × 10^8 item checks per run. A plain
search is enough; a faster search returns the pair of the plain search.
