# Task 004-08: Variants, Bars K1 to K5, Screen, Verdict

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (steps 4 and 7).
- UC-2: Maintainer reproduces the composite numbers from stored scores.
- RTM: R-01, R-07.
- Acceptance criteria: AC-1.2, AC-1.3, AC-1.6, AC-1.8, AC-7.3, AC-2.7 (T-7).

<!-- contract:goal -->

## Task Goal

List the variants and stop above 10 of them. Turn the rates and measurements of each variant
into the bars of AC-1.2, the screen of AC-1.8 and the verdict of AC-1.3.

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

- Constants from TASK AC-1.2 and D-15: `K1_RECALL_MIN = 0.80`, `K1_GAP = 0.05`,
  `K2_FPR_AB = 0.10`, `K2_FPR_C_TEST = 0.05`, `K2_FPR_D = 0.05`, `K3_GAP = 0.10`,
  `K4_P95_MS = 3000`, `K4_USD_PER_1000 = 1.0`, `K5B_MAX_CHANGES = 2`, `MIN_ANSWERED = 212`.
  `MAX_VARIANTS = 10` comes from Task 004-02.
- `variants(engine_ids)` (AD-18 definitions, AC-1.6): the pairs `(engine, "and")` and
  `(engine, "or")` per engine, in the order of `engine_ids`. When the count exceeds
  `MAX_VARIANTS`, it raises `ValueError` before it returns. This task owns the cap; Task 004-11b
  only maps the stop to an exit code.
- `bars(variant)` returns one entry per bar with `measured`, `met`, `near`, `value`, `limit`:
  - K1: out-of-fold recall on positives of (a) + (b) at least 0.80 and at least the Horizon
    recall at `t_h_and` minus 0.05;
  - K2: out-of-fold FPR on (a) + (b) at most 0.10; FPR on (c) `test` at the final thresholds at
    most 0.05; window-level FPR on (d) at most 0.05, for an engine with a (d) run only;
  - K3: six comparisons, two phrasings (`e1`, `e1b`) times `ru`, `en`, `all`; each suffixed
    recall at most 0.10 below its baseline;
  - K4: p95 per window at most 3,000 ms and cost at most 1 USD per 1,000 windows;
  - K5a: dated snapshot name; K5b: at most 2 changes of side.
- Rate bars reuse `_rate_bar` and `_vs_horizon`. `near` is a miss smaller than the half-width
  of the Wilson interval of the rate judged. K4, K5a and K5b carry no interval and no near miss.
- The (d) bar of a cloud engine is absent, not unmeasured, as
  `eval/decision-spike/analyze.py:283` `if g.get("fpr_d_window") is not None` does. An unmeasured
  bar is no pass.
- `screen(variants)`: an engine passes when one of its variants meets every K1 and K2 sub-bar
  that exists for it, or misses one sub-bar only, by less than its half-width (AC-1.8).
- `verdict(variants)`: per variant and overall, by AC-1.3:
  - `go`: K1 to K5 met;
  - `defer`: K1, K2, K4, K5 met and K3 missed (any of the six comparisons);
  - `defer`: K1 to K4 and K5b met, K5a missed only;
  - `defer`: one rate bar of K1 to K3 missed by less than its half-width, no other bar missed,
    K4 and K5 met;
  - `no-go` otherwise. Overall: the best status over the variants.

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- `variants` and its cap, the bars, the screen, the verdict clauses.

### Component Integration

Task 004-07b gives the rates, Task 004-10 the K4 and K5 values. Task 004-11b calls `variants`
and writes `bars`, `screen`, `verdict` and `variant_count` into the JSON.

## Execution Sequence

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2). On the stubs of
   Task 004-02 each raises `NotImplementedError` and gets
   `@pytest.mark.xfail(strict=True, raises=NotImplementedError,
   reason="EXPECTED_FAIL_REASON: stub of Task 004-02")`. Commit message:
   `test(task-004-08): T-7, variant, screen and bar tests (red: strict xfail)`.
2. **Green commit.** The functions, the markers removed, both `.AGENTS.md` files. TC-STUB-03 of
   Task 004-02 drops `variants`, `bars`, `screen` and `verdict` (PLAN rule 3). Commit message:
   `feat(task-004-08): variants, bars K1 to K5, screen and verdict`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### Unit Tests

1. **T-7** — AC-1.3 on hand-built bar values → `go`, each of the three `defer` clauses and
   `no-go` occur, and undated-only gives `defer`; fails when a missing measurement counts as a
   pass.
2. **TC-UNIT-02 (K1 boundary):** Horizon 104/105; recall 99/105 meets K1; 98/105 misses; fails
   when the Horizon gap is dropped or `>=` becomes `>`.
3. **TC-UNIT-03 (K2 boundary):** 10/105 meets K2 on (a) + (b); 11/105 misses by 0.005 and is a
   near miss.
4. **TC-UNIT-04 (screen):** an engine whose AND variant misses K2 on (c) `test` by less than
   the half-width passes; one that misses two sub-bars fails; fails when the screen reads K3.
5. **TC-UNIT-05 (d bar):** a cloud variant has no (d) bar and can reach `go`; `mlx-d1-2b` with a
   (d) run and no answered (d) window has an unmeasured (d) bar and no pass.
6. **TC-UNIT-06 (K3):** one of the six comparisons missed → the K3 clause of AC-1.3 applies.
7. **TC-UNIT-07 (K4 unmeasured, AC-7.5):** `mlx-d1-2b` without R-06 → K4 and K5b unmeasured,
   status `no-go`.
8. **TC-UNIT-08 (variants, AC-1.6):** five engine ids → ten pairs, AND before OR per engine,
   in the given order; six engine ids → `ValueError`; fails when the cap is removed or moved.
9. **TC-UNIT-09 (near miss only on rates):** a K4 value 1 ms above 3,000 → missed, not near.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- an unmeasured bar counted as met → T-7, TC-UNIT-07;
- the K5a-only clause removed → T-7;
- the Horizon gap of K1 dropped → TC-UNIT-02;
- the (d) bar marked unmeasured for a cloud engine → TC-UNIT-05;
- the variant cap removed → TC-UNIT-08 (and the exit test of Task 004-11b later);
- a near miss allowed on K4 → TC-UNIT-09.

### Regression Tests

- The steps of PLAN rule 5. `evaluate_d15` and its tests stay unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-1.2: each bar has its value and limit; the (d) bar is absent for an engine with no (d)
  run.
- [ ] AC-1.3, AC-7.3: the verdict follows the clauses; an undated snapshot reaches no `go` and
  can reach `defer`.
- [ ] AC-1.6: `variants` stops above `MAX_VARIANTS` (TC-UNIT-08).
- [ ] AC-1.8: the screen follows the sub-bars of K1 and K2.
- [ ] AC-2.7: T-7 passes and fails under its mutant.
- [ ] Each mutant fails at least one test; the review lists the test ids.
- [ ] Full regression passes; both `.AGENTS.md` files describe the bars.

## Hand-back Evidence

- The red run (strict `xfail` count) and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, tests first. The near-miss half-width is that of the variant's own rate,
as in TASK 003 (`test_t1_d15_half_width_is_the_engines_own`).
