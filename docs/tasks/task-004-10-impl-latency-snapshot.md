# Task 004-10: Latency Series, Share and Cost, Dated Name, Drift Probe

## Use Case Connection

- UC-2: Maintainer reproduces the composite numbers from stored scores.
- UC-3: Operator measures latency and cost per window on the local host (alternatives A1, A2).
- RTM: R-06, R-07.
- Acceptance criteria: AC-1.7 (K4 share and K5b at final thresholds), AC-6.3, AC-6.4, AC-6.5
  (record check), AC-7.1, AC-7.2, AC-7.5, AC-2.7 (AT-5).

<!-- contract:goal -->

## Task Goal

Implement AD-18 rules 8 and 9 inside `analyze.py`: the per-window latency series, the 212 rule,
the share and cost per 1,000 windows, the dated-name rule and the drift count.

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

- `read_timing(work_dir, stats) -> dict[str, float | None]`: rows of
  `timing/horizon-wi18-{a,b}-{ru,en}.jsonl`; an unparseable line is counted, as `_jsonl` does.
- `latency_series(window_ids, h_ms, d_ms, h_score, t_h_and) -> dict`:
  - AND: `h + d` when the stored Horizon score is at least `t_h_and`, else `h`;
  - OR in sequence: `h + d`; OR in parallel: `max(h, d)`;
  - a window unanswered by either call is `math.inf` in all three series.
- `latency_summary(series) -> dict`: median and p95 by `percentile` (nearest rank); an infinite
  value gives `null` and `measured: false`; `answered` (both calls); `per_30s` is
  `floor(30000 / p95)`; measured only when `answered >= MIN_ANSWERED` (212).
- K4 of an AND variant reads the AND series; of an OR variant, OR in sequence. OR in parallel is
  reported only.
- `share_and_cost(h_score, t_h_and, mode, costs)`: AND share = windows with a stored Horizon
  score of at least `t_h_and`, over 223; OR share = 1. Cost per 1,000 = mean `cost_usd` of the
  answered R-06 calls of the engine × share × 1,000.
- `horizon_shares(scores_by_source, t_h_and)`: the shares over (a), (b), (c), (e) and over the
  (d) windows, from stored Horizon scores (AC-6.4).
- `check_r06_datasets(t003_records, r06_records)` (AD-18 rule 7): per dataset, true when
  `dataset.items_sha256` of each R-06 record equals that of the TASK 003 record of the same
  dataset. A false entry leaves that dataset unmeasured.
- `is_dated(name) -> bool`: true when the name ends in `-` and eight digits that form a valid
  date `20YYMMDD` (`datetime.date` accepts it).
- `drift(t003, r06, t_d)` takes the engine scores by window id of the latest TASK 003 records
  and of the latest R-06 records of one engine.
  - It counts the windows answered in both whose side of `t_D` differs (`>=` on each side).
  - It returns `changed`, `answered_both`, `max_abs_diff` and `measured`. It is measured only
    when `answered_both >= 212`.
- `snapshot_names(records)`: the snapshot names per engine, from the answers of the records.
  When the answers of one engine name two snapshot names, K5a and K5b of its variants are not
  met and both names are listed (PLAN rule 16).

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The series, the 212 rule, the share and cost formulas, `is_dated`, the drift count.

### Component Integration

`bars` of Task 004-08 judges K4, K5a and K5b from these results; this task depends on it.
Task 004-11b writes them into the JSON.

## Execution Sequence

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2). On the stubs of
   Task 004-02 each fails and gets
   `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: stub of Task 004-02")`.
   Commit message: `test(task-004-10): AT-5, latency, cost and drift tests (red: strict xfail)`.
2. **Green commit.** The functions, the markers removed, both `.AGENTS.md` files. TC-STUB-03 of
   Task 004-02 drops the nine functions of this task (PLAN rule 3): `read_timing`,
   `latency_series`, `latency_summary`, `share_and_cost`, `horizon_shares`,
   `check_r06_datasets`, `snapshot_names`, `is_dated` and `drift`. Commit message:
   `feat(task-004-10): latency series, share and cost, dated names, drift probe`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### Unit Tests

1. **AT-5** — 223 paired windows with 11 and then 12 unanswered → p95 finite, then unmeasured;
   fails when the rank is not 212.
2. **TC-UNIT-02 (AND series):** a window with Horizon score below `t_h_and` → `h`; at or above →
   `h + d`; fails when AND always adds `d`.
3. **TC-UNIT-03 (OR series):** `h + d` in sequence, `max(h, d)` in parallel; K4 of OR reads the
   sequence.
4. **TC-UNIT-04 (unanswered):** a window flagged by Horizon and unanswered by the engine is
   `inf` in the AND series; so is a window Horizon does not flag (AD-18 rule 8 trace).
5. **TC-UNIT-05 (per 30 s):** p95 1,250 ms → 24 windows per 30 s run.
6. **TC-UNIT-06 (cost):** mean `cost_usd` 0.0004, share 0.776 → 0.3104 USD per 1,000; OR share 1
   → 0.4. `horizon_shares` over hand-built score lists gives the share of each source.
7. **TC-UNIT-07 (dated):** `typesafe/jev-1.14-20261014`, `liquid/d1.2-20261116` and
   `LiquidAI/d1-2B-MLX-8bit-20261105` are dated; `cloudflare/clef`, `cloudflare/clef-flash`,
   `x-20261340` and `x-2026101` are undated; fails when the date check is dropped.
8. **TC-UNIT-08 (drift):** a score equal to `t_D` counts on the flagged side.
   - 212 answered in both and 2 changes → `changed` 2 and `measured` true. `bars` (Task 004-08)
     then marks K5b met.
   - 3 changes → K5b missed.
   - 211 answered → `measured` false, and K5b unmeasured.
9. **TC-UNIT-09 (dataset check):** `check_r06_datasets` with an R-06 record whose
   `items_sha256` differs from the TASK 003 record → false for that dataset only.
10. **TC-UNIT-10 (two names):** `snapshot_names` over answers of one engine with two snapshot
    names → both names; `bars` then marks K5a and K5b of its variants not met.

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- rank 211 or 213 → AT-5;
- AND always `h + d` → TC-UNIT-02;
- unanswered as 0 ms → TC-UNIT-04, AT-5;
- `>=` becomes `>` in the drift side → TC-UNIT-08;
- date validity not checked → TC-UNIT-07;
- the `items_sha256` check removed → TC-UNIT-09.

### Regression Tests

- The steps of PLAN rule 5. `percentile` and `test_unit_06_percentile_nearest_rank` stay
  unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.3: median and p95 for AND, OR in sequence and OR in parallel over 223 windows;
  unanswered counts above every time; K4 unmeasured below 212 answered.
- [x] AC-6.4: cost per window and per 1,000 windows at each share.
- [x] AC-6.5: an R-06 record with another `items_sha256` leaves its dataset unmeasured.
- [x] AC-7.1, AC-7.2, AC-7.5: dated or undated from the answer name; drift count and largest
  difference; K5b unmeasured for `mlx-d1-2b`.
- [x] AC-2.7: AT-5 passes and fails under its mutant.
- [x] Each mutant fails at least one test; the review lists the test ids.
- [x] Full regression passes; both `.AGENTS.md` files describe the functions.

## Hand-back Evidence

- The red run (strict `xfail` count) and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, tests first.

- **Risk** — the answers of an engine in R-06 may name a snapshot other than its TASK 003
  name. The default of TC-UNIT-10 holds. X raises the case to the operator and routes the rule
  to the architect when it occurs.

### Carried from code reviews

Routed to this task by the code review of Task 004-08 round 1 (`docs/reviews/code-004-reviews.md`):

- **Cost and the 212 rule (D-15).** `share_and_cost` also returns `measured`, true only when
  the answered R-06 calls of the engine number at least `MIN_ANSWERED` (212). Below that the
  cost is unmeasured, as p95 is. Add a unit test at 211 and 212 answered calls.
- **Two snapshot names (TC-UNIT-10).** `bars` (Task 004-08) has no input for the names. The
  caller passes `dated=False` and `changes=None`: K5a reads missed and K5b unmeasured, both
  not met, and the verdict is `no-go`. TC-UNIT-10 asserts `met` False for both bars.
- **`drift["changed"]`** is a number even when `measured` is false. Task 004-11b maps it to
  `None` before it calls `bars`.
