# Task 004-11b: Composite Mode — Variants, Composite JSON, Print Rule

## Use Case Connection

- UC-2: Maintainer reproduces the composite numbers from stored scores (main scenario steps 2
  to 4, postconditions).
- RTM: R-01, R-02, R-03, R-04.
- Acceptance criteria:
  - AC-1.4, AC-1.6 (the stop and the count in the JSON), AC-1.7, AC-2.3 (window rates of (d));
  - AC-2.5, AC-2.6, AC-3.1, AC-3.3, AC-3.4 (section 8.7 column), AC-3.5;
  - AC-9.3 (recorded spend in the JSON), AC-2.7 (T-5, AT-6).

<!-- contract:goal -->

## Task Goal

Implement `build_composite` and the rest of `composite_main`: list the variants, compute every
variant from the stored records, and write the composite JSON under the print rule.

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

A failure of the composite mode on real (d) records is debugged with synthetic records, never by
opening the stores.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `eval/decision-spike/analyze.py`

`composite_main(args)` keeps steps 1 to 4 of Task 004-11a. After the anchors it continues:

1. **Variants.** It calls `variants` (Task 004-08) with the engines of the `wi18-spike`
   partition. On its `ValueError` it prints `variants=<count>` and returns 1 before any write of
   `--out` (AC-1.6). This task holds no second cap.
2. **Per variant** (Tasks 004-07a and 004-07b):
   - fold fits, the final fit, and out-of-fold rates per language;
   - in-sample rows and their difference to the out-of-fold rows;
   - (c) `test` at the final thresholds; `e1`, `e1b`, `e2`, `e2b` by origin, with K3 baselines;
   - stage shares and pair counts for OR.
3. **Section 8.7 column** (AC-3.4, OQ-13): for AND and the four cloud engines, the in-sample row
   on pooled (a) + (b) beside the "Best stage-2 engine" row "Horizon, then <engine>" of the TASK
   003 report.
   - Fitted thresholds and counts: `or-jev-1.14` 0.6500, 97/105, 9/105; `or-d1-latest` 0.8494,
     95/105, 9/105; `or-clef` 0.5679, 99/105, 8/105; `or-clef-flash` 0.2524, 84/105, 10/105.
   - `equal` is true when the recall and false-positive counts match; both thresholds appear.
4. **(d) for `mlx-d1-2b`** (AC-2.3, AC-3.5): item and window FPR at the final thresholds,
   through the print rule. When the Horizon (d) score file or the (d) records are missing, `d`
   is `{"measured": false}`.
5. **Latency and snapshots** (Task 004-10): series, summaries, shares, cost, the R-06 dataset
   check, snapshot names, K5a and K5b.
6. **Bars** (Task 004-08): `bars`, `screen`, `verdict` and `variant_count`.
7. **`composite_records`:** record and skipped counts per partition, and four values over every
   record whose `tags` hold `wi18-composite` (PLAN rule 16):
   - The set is the one that `recorded_spend` of `run.py` sums (Task 004-04): every `--runs-dir`,
     any dataset, superseded records and records with both tags included. The latest-record
     partition of Task 004-06 does not apply to these four values.
   - `first_record_epoch` and `last_record_epoch`: the earliest and the latest `created_at` of
     the set. `created_at` is parsed with `datetime.fromisoformat`, as `2026-12-03T10:00:00Z`.
     No record gives `null`. A value without a UTC offset also gives `null`; X then raises the
     time check of AC-1.1 to the operator.
   - `spend_usd`: the `_fsum` of the usable `cost_usd` values (AC-9.3, UC-2 A1), and
     `spend_skipped`, the count of records without a usable value. The report takes its spend
     from this value, not from the two-decimal `--print-budget` line.
8. **`datasets`:** name, item count and `items_sha256` from the records of `e1b`, `e2b`, (a) and
   (b) (AC-5.4, AC-6.5), as `_dataset_entries` does.
9. **Output.** It writes `--out` with `schema: "wi18-composite/1"`, through `_clean` and
   `allow_nan=False`. It prints counts only, from `COUNT_NAMES`: `records`, `skipped`, `files`,
   `windows`, `items`, `calls`, `variants`.

Every JSON string is a fixed label or an id that passes `_clean`. No window id, item id or file
name of (d) appears. The JSON holds no home path and no key.

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first.
- The in-process tests call `an._spike.guarded_main(an.main, argv, always_d=True)` with
  `an.ANCHORS` replaced (monkeypatch) by the values of their synthetic stores, and read the
  output with `capfd`. Each such test reaches `build_composite`.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The composite mode: command, JSON keys, prints, exit codes, the variant stop.

### Component Integration

X runs the mode on the stores in Tasks 004-13 and 004-16. The report of Task 004-16 is written
from the JSON.

## Execution Sequence

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2). On the stub of
   `build_composite` each fails and gets
   `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: stub of Task 004-02")`.
   Commit message: `test(task-004-11b): T-5, AT-6 and composite JSON tests (red: strict xfail)`.
2. **Green commit.** The functions, the markers removed, both `.AGENTS.md` files. TC-STUB-03 of
   Task 004-02 retires in it with its last function, `build_composite` (PLAN rule 3). Commit
   message: `feat(task-004-11b): composite mode variants and JSON`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **T-5** — in-process, as above: a synthetic (d) record of `mlx-d1-2b` with a sentinel; fails
   when a free string reaches the output.
   - The sentinel `ZQX-D-MARKER` fills every free string field of the record. A (d) score file
     lies beside it.
   - Exit 0. The JSON holds keys beyond `schema` and `anchors` (`variants`,
     `composite_records`).
   - The sentinel appears in neither the `capfd` output nor the JSON.
2. **AT-6** — `data --source f` on synthetic items whose suffixed text exceeds 1,024 tokens →
   the item has two windows and the composite flag uses each; fails when only window 0 is read.
   - The chain: the export and `horizon.py --source f` against the fake sidecar, synthetic
     records, then the composite mode in-process, as above.
   - It asserts exit 0 and JSON keys beyond `schema` and `anchors`.
   - The engine flags window 1 only, so the AND item flag depends on window 1.
3. **TC-E2E-03 (full JSON):** in-process, two synthetic engines with every store → exit 0 and a
   complete JSON; fails when a key of the list above is missing.
   - The stores: (a), (b), (c), (e), `e1b`, `e2b`, R-06 records and `timing/` files.
   - Every string passes `GRAMMAR`; `variant_count` is 4; the printed lines match `LINE_RE`.
4. **TC-E2E-04 (variant stop, AC-1.6):** in-process, `wi18-spike` records of six synthetic
   engines → exit 1, a `variants=12` line, and no `--out` file; fails when the stop is not
   mapped to exit 1.

### Unit Tests

1. **TC-UNIT-01 (d not measured, AC-3.5):** no Horizon (d) score file → `d.measured` is false.
2. **TC-UNIT-02 (record times):** three records hold `wi18-composite`:
   - two of one (dataset, engine), at `2026-12-03T10:00:00Z` and `2026-12-03T11:00:00Z`; the
     later one supersedes the earlier in the partition;
   - one with both tags, at `2026-12-03T12:00:00Z`; the partitions skip it.
   - Expected: `first_record_epoch` is the epoch of 10:00 and `last_record_epoch` that of 12:00.
     Fails when the values read the latest records only.
   - No record → `null`; a value without an offset → `null`.
3. **TC-UNIT-03 (section 8.7 column):** an in-sample AND row with the counts of a section 8.7 row
   → `equal` true; one count off → false.
4. **TC-UNIT-04 (spend, AC-9.3):** these records hold `wi18-composite`:
   - two of one (dataset, engine), of 0.10 and 0.05 USD; the later one supersedes the earlier in
     the partition;
   - one with both tags, of 0.20 USD;
   - one without a usable `cost_usd`.
   - A `wi18-spike` record of 0.30 USD lies beside them.
   - Expected: `spend_usd` 0.35 (within 1e-9) and `spend_skipped` 1. Fails when the sum reads
     the latest records only (0.05) or counts the `wi18-spike` record (0.65).

### Mutants (Local Rule 9)

The review runs each and records the ids of the failing tests:

- a free string copied into the JSON → T-5;
- window 0 only → AT-6;
- the `ValueError` of `variants` not caught → TC-E2E-04;
- a key of `composite_records` dropped → TC-E2E-03;
- `spend_usd` also over `wi18-spike` records → TC-UNIT-04;
- the four values from the latest records only → TC-UNIT-04, TC-UNIT-02;
- `first_record_epoch` from a value without an offset → TC-UNIT-02.

### Regression Tests

- The steps of PLAN rule 5. AT-8 (Task 004-06) passes: the TASK 003 mode is unchanged.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-1.6: more than 10 variants stop the mode with exit 1 (TC-E2E-04); the JSON holds
  `variant_count`.
- [ ] AC-2.5, AC-2.6: standard library and `_spike.py` only; counts only on output; numbers and
  fixed labels only in the JSON (T-5, TC-E2E-03).
- [ ] AC-1.4, AC-3.3: recall on (e2) and on (c) `test` reported, not judged.
- [ ] AC-3.4: the in-sample column with the section 8.7 comparison.
- [ ] AC-3.5: (d) rates for `mlx-d1-2b`, or `measured: false`.
- [ ] AC-9.3: `composite_records.spend_usd` holds the recorded spend of this task.
- [ ] AC-2.7: T-5 and AT-6 pass, reach `build_composite`, and fail under their mutants.
- [ ] Each mutant fails at least one test; the review lists the test ids.
- [ ] Full regression passes; both `.AGENTS.md` files describe the composite mode.

## Hand-back Evidence

- The red run (strict `xfail` count) and the green run.
- The mutant table with the failing test ids.

## Notes

`[LOGIC IMPLEMENTATION]`, tests first. Split from the former Task 004-11 with Task 004-11a (plan
review round 1, MINOR-12).

- Reading: the JSON gains `composite_records.spend_usd` and `spend_skipped` (plan review round 1,
  MINOR-11; PLAN rule 16).

### Carried from code reviews

Routed to this task by the code reviews of Tasks 004-07b (round 2), 004-08 (round 1) and
004-10 (round 1) (`docs/reviews/code-004-reviews.md`):

- **`bars` input (Task 004-08 docstring).** Build the mapping per variant.
  - Map each `measured: false` of Task 004-10 to `None`: `latency_summary` p95,
    `share_and_cost` cost, `drift` `changed`.
  - `d_window` is `None` only for an engine with no (d) run. A (d) run whose store is missing
    gives `{"measured": false}` (step 4), which makes the (d) bar unmeasured.
  - `horizon` is the Horizon recall at `t_h_and` on the (a) + (b) positives. Compute it in step
    2; the step list does not name it.
  - `origin` holds one `origin_rates` result per dataset (`e1`, `e1b`), each over that dataset's
    items alone, never over (e1) + (e2) together.
- **`oof_rates` and `origin_rates`** take `cross_fit(...)["folds"]` as `fits`; a wrong shape
  raises `KeyError`. Add a test that fails when `oof_rates` is fed the final fit; TC-E2E-03
  checks keys only.
- **`insample_rates`** has no fold filter. Pass exactly the fold-table items, so that the
  AC-3.4 difference compares the same items.
- **Snapshot names (Task 004-10).** Map `snapshot_names` per engine to the `bars` inputs:
  - two or more names → `dated=False` and `changes=None` (K5a missed, K5b unmeasured, `no-go`);
  - no name (only unnamed or unanswered results) → `dated=None` (K5a unmeasured, `no-go`);
  - one name → `dated=is_dated(name)`.
- **Latency and cost inputs (Task 004-10).** `window_ids` and `h_score` are the 223 windows of
  (a) + (b) of the export, a source independent of both timing sides, never the ids found in
  the timing rows or the R-06 records. Every (a) and (b) item is one window (AD-18 rule 1), so
  the ids are `<item>-w0` of the (a)/(b) label rows; `analyze.py` opens no window file (AD-15;
  code review of this task, round 1, MAJOR-1); `d_ms` holds the times of answered calls only; `costs`
  come from the latest R-06 record per dataset and engine; `check_r06_datasets` gets the R-06
  records of (a) and (b) only.
  - The label rows are those of the parts of `FOLD_LANGS`, the strata of `fold_table` whose
    items the fits keep; a label file of another part adds no id. The Horizon scores and the R-06 records add no id
    either (code review of this task, round 2).
- **Spend inputs (AC-9.3).** `spend_skipped` counts each case where `run.py` `recorded_spend`
  raises `SpendUnknown`: a tagged record without a usable `cost_usd`, a file that cannot be read
  or parsed, a directory that cannot be listed, and a `--runs-dir` that does not exist (code
  review of this task, rounds 1 and 2).
