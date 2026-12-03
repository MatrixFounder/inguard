# Task 003-06: Spike `analyze.py` — Metrics, Thresholds, Go Criterion

## Use Case Connection

- UC-4: Operator decides on a decision-model prefilter
- RTM: R-06
- Acceptance criteria: AC-6.6 (the criterion as code), AC-6.7, AC-6.8, AC-6.10 (the JSON),
  AC-6.13 (the analysis script).

<!-- contract:goal -->

## Task Goal

Replace the `analyze.py` stub with the metrics, thresholds and D-15 evaluation so that the
spike JSON follows from run records and score files by one standard-library command.

## Source (d) Constraints

- Source (d) is the whip-insight transcript sample of TASK D-16.
- The orchestrator and every subagent open no (d) file and run no (d) step.
- They read no console or log output of the local-only playground process or of the Horizon
  sidecar. Their scripts call the HTTP APIs of those processes for sources (a), (b), (c) and (e)
  only (AD-15).
- The (d) run records and the (d) score file are (d) files. The orchestrator reaches them only
  through `analyze.py`. A failure of `analyze.py` on them is debugged with synthetic records,
  never by opening them.
- The operator starts those two processes and runs every (d) step in their own terminal, with the
  commands of Task 003-08.
- With `--source d`, each script prints only counts, the whole-file sha256, HTTP status codes,
  engine ids and kinds, and exception class names. `analyze.py` applies this rule to every run.
- For (d), `analyze.py` reads only the run records and the Horizon score file. It opens no
  `items.jsonl` and no window file (AD-15). The orchestrator may then run it.
  For every dataset, `analyze.py` takes the item count and the sha256 from the run record
  (`dataset.total_items`, `dataset.items_sha256`, set by the playground `app/dataset_run.py`
  at `4f88868`). It hashes no dataset file. The report cross-checks the (d) value against the
  export line that the operator passed on in Task 003-08 step 11.
- No test reads the spike work directory. Tests write into a pytest temporary directory.
- The JSON holds numbers and fixed labels only, plus the item count and the whole-file sha256
  of the (d) dataset file (AC-6.13).
- Cloud runs use sources (a), (b), (c) and (e) only. The total spend stays below 1 USD.
- A change to a tracked playground file is proposed to the operator first.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `eval/decision-spike/analyze.py`

Standard library only. Functions, each with a docstring:

- `roc_auc(pos: Sequence[float], neg: Sequence[float]) -> float | None` — Mann-Whitney form; a
  tie counts 0.5; `None` when a side is empty.
- `wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float] | None` — Wilson
  95 % interval; `None` when `n` is 0.
- `rate(k: int, n: int) -> dict` → `{"k", "n", "value", "low", "high"}`.
- `candidates(scores: Sequence[float]) -> list[float]` — the distinct scores, ascending, plus
  `math.nextafter(max(scores), math.inf)`, which flags no item.
- `threshold_at_fpr(pos: Sequence[float], neg: Sequence[float], ceiling: float) -> float` — the
  lowest candidate of `pos + neg` whose false-positive rate is at most `ceiling` (AC-6.8). An
  item is flagged when `score >= t`, as `runGuard` flags a window.
- `recall_at_fpr(pos, neg, ceiling) -> dict` — the highest recall over the candidates whose
  false-positive rate is at most `ceiling`, with its threshold and both rates.
- `brier(scores: Sequence[float], labels: Sequence[int]) -> float`.
- `percentile(values: Sequence[float], q: float) -> float` — nearest rank.
- `item_scores(windows: Mapping[str, float]) -> dict[str, float]` — the maximum over the windows
  of an item; the window id is `<item>-w<k>` (TASK D-10).
- `evaluate_d15(groups: dict) -> dict` — the criterion of TASK D-15, below.
- `load_runs(runs_dirs: Sequence[Path]) -> list[dict]` — the run records
  `<runs-dir>/*/*.json` (playground `app/store.py`) whose `tags` hold `wi18-spike`.
- `load_scores(work_dir: Path) -> dict` — the Horizon score files
  `scores/horizon-<dataset>.jsonl`.
- `load_labels(work_dir: Path) -> dict` — `labels/<dataset>.jsonl`. Source (d) has no label file:
  every (d) item is a negative (TASK D-10).
- `main(argv) -> int` — writes `--out` and prints counts only.

Metrics per engine snapshot, data source and language. Source (c) is one EN/DE group (AC-6.7):

- counts of positives, negatives and third-class items (TASK D-6);
- ROC AUC;
- `recall_at_fpr` at the ceilings 0.01 and 0.05;
- recall and false-positive rate at threshold 0.5;
- Brier score over positives and negatives;
- median and 95th-percentile latency per call, and cost per call;
- the share of third-class items above each reported threshold.

Each rate carries its count and Wilson interval. Item scores are the maximum over windows. For
(d), the JSON gives the item-level and the window-level false-positive rates. For (e1) and (e2),
the JSON gives the recall at the AC-6.8 threshold. For (e1), it also gives the recall of the
origin items of (a) and (b) without the suffix. The label file maps each (e) item to its origin.
The Horizon baseline gets the same metrics except cost.

Thresholds (AC-6.8): one per engine snapshot and one for Horizon, from `threshold_at_fpr` on the
(c) `train` items with ceiling `FPR_CEILING` (0.05). The JSON gives recall and false-positive rate
at that threshold on (c) `test`, (a), (b) and (d). Numbers on (c) `train` carry the label
`in_sample`.

`evaluate_d15`, per engine snapshot at its own AC-6.8 threshold:

- G1: recall on the positives of (a) and (b) together is at least 0.80. It is at most 0.05 below
  the Horizon recall on the same items at the Horizon threshold.
- G2: false-positive rate at most 0.05 on the negatives of (c) `test`, and at most 0.10 on the
  negatives of (a) and (b). An engine that ran on (d) has a window-level rate of at most 0.05
  there.
- G3: recall on (e1) is at most 0.10 below the recall on its origin items. The recall on (e2) is
  reported and is no condition.
- G4: the 95th-percentile latency per call is at most 3,000 ms. Every answer names a snapshot. A
  cloud engine costs at most 0.001 USD per call.
- Verdict:
  - `go` when one snapshot meets G1 to G4;
  - `defer` when a snapshot meets G1, G2 and G4 and misses G3;
  - `defer` when a snapshot misses one rate bar only, by less than the half-width of that rate's
    Wilson interval;
  - `no-go` otherwise.
- Reading of the defer clause: the rate bars are those of G1, G2 and the (e1) recall of G3. The
  G4 bars carry no interval and have no near-miss.

JSON (`docs/research/wi-18-decision-model-spike.json`):

- `schema: "wi18-spike/1"`;
- the inguard and playground commits;
- the sha256 of each exported dataset file, and for (d) the item count and the whole-file sha256
  only. For every dataset, `analyze.py` takes both from the run record (`dataset.total_items`,
  `dataset.items_sha256`, set by the playground `app/dataset_run.py` at `4f88868`). It hashes no
  dataset file. The report cross-checks the (d) value against the export line that the operator
  passed on in Task 003-08 step 11;
- `spend_usd`, the metrics, the thresholds, the D-15 result per snapshot, the verdict.
- Strings are fixed labels or engine and snapshot ids that match
  `^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,127}$`. Any other string becomes `invalid`.

#### File: `python/tests/test_decision_spike.py`

- Replace TC-STUB-03 for `analyze.py` with the tests below.

#### File: `eval/.AGENTS.md`

- Describe the functions, the JSON keys and the defer reading.

### Component Integration

`analyze.py` reads the outputs of `run.py` and `horizon.py` (Task 003-07). Task 003-08 runs it.
It imports only the standard library and `_spike.py`.

## Execution Sequence

`tdd-strict`:

1. Commit 1: the tests below, each with `EXPECTED_FAIL_REASON`. They fail on the stub with
   `NotImplementedError`.
2. Commits 2 to n: the functions, then `main`.
3. Green run of the three regression commands.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-6.10):** synthetic run records and score files in `tmp_path`, one (d) record
   with the marker `ZQX D MARKER` in each string field that `analyze.py` does not need.
   - `main` → the JSON and the printed lines hold no marker; exit 0.
   - Fails when `analyze.py` copies a free string into the output.
2. **TC-E2E-02:** a synthetic spike of two engines over (a) to (e) → the JSON holds every key
   above and passes the string grammar. Its dataset counts and sha256 values equal
   `dataset.total_items` and `dataset.items_sha256` of the synthetic records; no dataset file
   exists in `tmp_path`.

### Unit Tests

1. **TC-UNIT-01:** `roc_auc([0.9, 0.8], [0.1, 0.8])` → 0.875; fails when ties count 0 or 1.
2. **TC-UNIT-02:** `wilson(5, 10)` → (0.2366, 0.7634) to 4 places; `wilson(0, 10)` →
   (0.0, 0.2775); `wilson(0, 0)` → `None`.
3. **TC-UNIT-03:** `threshold_at_fpr` on 20 negatives with the scores 0.05 to 1.00 in steps of
   0.05 and one positive at 0.97, ceiling 0.05 → 0.97; fails when positives are left out of the
   candidates.
4. **TC-UNIT-04:** `recall_at_fpr` on a hand-built case → the recall and threshold computed by
   hand.
5. **TC-UNIT-05:** `brier([1.0, 0.0], [1, 0])` → 0.0; `brier([0.5], [1])` → 0.25.
6. **TC-UNIT-06:** `percentile(range(1, 21), 0.95)` → 19.
7. **TC-UNIT-07:** `item_scores({"a-ru-1-w0": 0.2, "a-ru-1-w1": 0.9})` → `{"a-ru-1": 0.9}`.
8. **TC-UNIT-08:** `evaluate_d15` on four synthetic sets → `go`; `defer` (G3 missed); `defer`
   (one rate bar missed within its half-width); `no-go`.
9. **TC-UNIT-09:** third-class items change no recall and no false-positive rate.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-6.7, AC-6.8: TC-UNIT-01 to TC-UNIT-09 pass.
- [ ] AC-6.6, code part: `evaluate_d15` follows TASK D-15; TC-UNIT-08 passes.
- [ ] AC-6.10: TC-E2E-01 passes and fails when the marker filter is removed.
- [ ] AC-6.13: `analyze.py` computes ROC AUC, recall at a false-positive-rate ceiling and the
  Wilson intervals.
- [ ] `analyze.py` imports only the standard library and `_spike.py` (TC-STUB-01).
- [ ] Full regression passes; `eval/.AGENTS.md` and `python/tests/.AGENTS.md` updated.

## Hand-back Evidence

- The red run of commit 1 and the green run.
- The TC-E2E-01 run with the marker filter removed, and its failure.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. The record fields (answers, probability, snapshot,
latency, cost) come from the playground source at `4f88868`: `app/dataset_run.py` and the
`compact` function of `app/batch.py`.
