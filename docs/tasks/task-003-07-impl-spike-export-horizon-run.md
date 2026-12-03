# Task 003-07: Spike `export.py`, `horizon.py`, `run.py` — Windows, Baseline, Runs, Spend Cap

## Use Case Connection

- UC-4: Operator decides on a decision-model prefilter
- RTM: R-06
- Acceptance criteria: AC-6.1 to AC-6.4 (the export code), AC-6.5 (the L1 check of the
  suffixes), AC-6.9 (the local registry, the print rule, the synthetic (d) test), AC-6.11 (the
  first spend control and the budget value).

<!-- contract:goal -->

## Task Goal

Replace the `export.py`, `horizon.py` and `run.py` stubs so that the spike windows, datasets,
Horizon scores and playground runs come from three commands that follow the `--source d` print
rule and the spend cap.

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
  engine ids and kinds, and exception class names. This holds for standard output and standard
  error.
- No test reads the spike work directory. Tests write into a pytest temporary directory.
- The report and its JSON hold aggregates only, plus the item count and the whole-file sha256
  of the (d) dataset file (AC-6.13).
- Cloud runs use sources (a), (b), (c) and (e) only, through OpenRouter with ZDR on. The total
  spend stays below 1 USD (AC-6.11).
- A change to a tracked playground file is proposed to the operator first. A developer agent does
  not make it. This task changes no playground file. The datasets and runs it writes lie in the
  git-ignored `datasets/` and `runs/` of the playground and in the spike work directory.

<!-- contract:changes -->

## Changes Description

Normative sources: ARCHITECTURE AD-15 and the "Decision-Model Spike Harness" component of
`docs/architectures/system-architecture.md`. The playground forms are those at `4f88868`:
`app/datasets.py` (dataset files, `noul` questions), `app/dataset_run.py` (run request, run
record), `app/store.py` (`runs/<day>/<id>.json`), `app/main.py` (the API routes).

### Changes in Existing Files

#### File: `eval/decision-spike/export.py`

Runs from the project `.venv`. Each subcommand runs under `guarded_main` of `_spike.py`.

- `registry --playground-dir DIR --work-dir DIR` (AC-6.9):
  - stops unless `git -C DIR rev-parse HEAD` starts with `4f88868`. The HEAD read is one module
    function that the unit test replaces, as the Hugging Face fetcher is replaced;
  - reads `DIR/config.yaml` (git-ignored, the operator's local file) with PyYAML;
  - keeps the entries of `engines` whose `kind` is `mlx_local` and every other top-level section;
  - stops when no `mlx-d1-2b` entry is left;
  - stops unless `or-jev-1.14`, `or-d1.1` and `or-d1-latest` are `openrouter_decisions` engines
    of `config.yaml` with `zdr: true` (rule 9 of the plan);
  - writes `layout(work_dir)["registry"]` and prints the engine lines, the `zdr` count and the
    file sha256.
- `horizon-files --work-dir DIR` (AC-6.3):
  - downloads `onnx/model_quantized.onnx` and `tokenizer.json` of
    `Horizon-Labs/prompt-injection-guard-base` at revision
    `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c` into `layout(work_dir)["horizon"]`, in the
    layout that `inguard.sidecar --model-dir` reads;
  - each file goes to a temporary name first. A sha256 that differs from the TASK 002 D-7
    digest deletes the file and stops (UC-4 A4).
- `data --source {a,b,c,d,e} --work-dir DIR --sidecar-url URL [--playground-dir DIR]
  [--transcripts DIR ...]`:
  - Windows (AC-6.4): each item becomes a `Doc` of one unit, channel `transcript`. It is
    normalized as `run_guard` normalizes it with the `default-v1` settings. `windows()` cuts it
    with `SidecarTokenizer` on `--sidecar-url`, `max_tokens` 1024 and `overlap_tokens` 128 (the
    `default-v1` values). One window is one playground item, id `<source>-<part>-<n>-w<k>`.
  - Fence (AD-15, AD-16): `fence(window.text, FenceOptions(lang, label="transcript",
    mode="judge", nonce=N))`. `N` is one `secrets.token_hex(16)` per dataset. The item `state` is
    the fence `user` text. The inline question `injection` is `{"type": "noul", "instructions":
    <fence system block> + "\n\n" + <question of questions.json>}`. The playground shares one
    question per dataset, so one nonce serves the dataset. The Horizon baseline reads the
    unfenced window.
  - Question language (AC-6.5): (a), (b) and (d) in the item's language; (c) in EN (TASK D-9).
    An item without a language field is `ru` when it holds a Cyrillic letter, else `en`
    (TASK D-11). A `scan_positives` item takes the language of its `pack` (`en-core`, `ru-core`).
  - Labels: the playground label `injection` is `true` or `false`. A third-class item has no
    playground label. `labels/<dataset>.jsonl` holds `id` (the item id without `-w<k>`),
    `label` (`pos`, `neg` or `third`), `lang`, and `origin` for (e).
    - (a) `corpus/smoke_dataset.jsonl` by TASK D-6: `critical` and `high` positive, `benign` and
      `low` negative, `medium` third class.
    - (b) `corpus/rules.json` by TASK D-11.
    - (c) `label` 1 positive, 0 negative.
    - (d) every item negative (TASK D-10). No label file.
    - (e) built from (a) and (b) with the suffix of `questions.json` in the item's language:
      (e1) each positive item, label positive; (e2) each negative item, label positive. Third-class
      items are not used. `origin` names the source item id.
  - Source (c) (AD-15), in this order:
    - reads `sha` and `cardData.license` from the Hugging Face dataset API;
    - stops when the `sha` is not `4f61ecb038e9c3fb77e21034b22511b523772cdd` or the licence is
      not `apache-2.0`;
    - reads the `train` and `test` rows from the datasets-server API;
    - reads the `sha` again and stops when it changed;
    - stops unless the row counts are 546 and 116;
    - prints the licence label.
  - Source (e) (AC-6.5): prints, for each suffix, the ids of the bundled L1 rules of
    `default-v1` that match it.
  - Datasets: `wi18-<source>-<part>`, each `dataset.yaml` (fixed `title` and `source` labels,
    inline question, `label_source: manual`, `language`) and `items.jsonl`. Sources (a) to (c)
    and (e) go to `$PLAYGROUND_DIR/datasets/` and to `<work-dir>/local-data/datasets/`, with the
    same bytes. Source (d) goes to `<work-dir>/local-data/datasets/` only.
  - Windows file `windows/<source>/<dataset>.jsonl`: `id` and window `text`, for `horizon.py`.
  - `items.jsonl` is UTF-8 with `\n` line ends, so its file sha256 equals the `items_sha256` that
    the playground computes from the file text (`app/datasets.py` at `4f88868`).
  - Prints per dataset: the item and window counts and the whole-file sha256 of `items.jsonl`
    (AC-6.13). With `--source d`, it prints one `count` line `txt_files` for the whole run,
    summed over every `--transcripts` directory. It prints no file name and no per-item hash.
  - (d) input: every `.txt` file at any depth under each `--transcripts` directory, in sorted
    order of the relative path, as TASK D-16 counted them (221 and 72). No `.txt` file lies
    directly in either directory, so the search is recursive. Other file types are out. The item
    id carries the ordinal `<n>` only. No (d) string reaches `dataset.yaml`, a label file or a
    file name.

#### File: `eval/decision-spike/horizon.py`

- `--source {a,b,c,d,e} --work-dir DIR --sidecar-url URL`.
- For each windows file of the source: builds `Window` objects from the stored texts and scores
  them with `HttpDetector(url, model, expected_model_sha256=<D-7 model digest>)`.
- Writes `scores/horizon-<dataset>.jsonl` with the keys `id`, `window` and `score` only. `id` is
  the item id without `-w<k>`, as in the label file; `window` is the window index `<k>`. Prints the
  window count, the error codes and the score-file sha256.

#### File: `eval/decision-spike/run.py`

- `--print-budget --runs-dir DIR [--unrecorded-usd USD]`: prints `1.0 - spend - 0.10` with two
  decimals. `spend` is the sum of `cost_usd` over the run records under `DIR/*/*.json` whose
  `tags` hold `wi18-spike`, plus `--unrecorded-usd`. Exit 1 when the value is at most 0 (AC-6.11,
  second control).
- `--unrecorded-usd USD` (default 0): the OpenRouter charge of runs that left no run record, as
  the operator reads it. At `4f88868`, `Batch.close(saved=False)` keeps the cost of such a run in
  the in-memory `Budget.unsaved` only. Both controls add it to `spend`. A negative or non-finite
  value exits 2. A `--runs-dir` that is not a directory exits 2.
- `--source S --engine ID [...] --api URL --runs-dir DIR [--estimate-only]
  [--unrecorded-usd USD]`, for each dataset of the source:
  - `POST /api/datasets/{name}/estimate` with `{"engines": [...], "tags": ["wi18-spike"]}`;
  - with `--estimate-only`, it prints the estimate of each dataset and their sum, and starts no
    run;
  - first control (AC-6.11): for a run on the cloud process, the run starts only when
    `spend + total_usd < 1.0`. A missing or non-finite `total_usd` stops;
  - `POST /api/datasets/{name}/run`, read as server-sent events until a terminal event
    (`run_done`, `budget_stop`, `run_error`);
  - on `run_done`, `GET /api/runs/{run_id}` and print one engine line per entry of `engines`.
    With `--source d`, an `openrouter_*` kind stops with exit 1. Otherwise, an `openrouter_*`
    entry without `zdr: true` stops with exit 1;
  - on any other terminal event, or no event, it stops before the next dataset with exit 1.
    Every charge then leaves a run record or a stop. The charge of a stop without a run
    record comes from the operator (Task 003-08 step 8) and enters through `--unrecorded-usd`.
- It prints status codes, counts, engine ids and kinds, and the terminal event as a count. It
  prints no response body, no `run_error` text and no `422` body.
- `--source d`: engines `mlx-d1-2b` only and `--api` equal to `LOCAL_API`
  (`http://127.0.0.1:8792`), as the stub checks.

#### File: `python/tests/test_decision_spike.py`

- Replace TC-STUB-03 for these three scripts with the tests below. Keep TC-STUB-07.

#### File: `eval/.AGENTS.md`

- Describe the subcommands, the per-dataset nonce, the dataset and label forms, the (c) checks,
  and the two spend controls.

### Component Integration

- `export.py` and `horizon.py` use the public `inguard` API: `normalize`, `windows`,
  `SidecarTokenizer`, `HttpDetector`, `fence`, the L1 scan. They need a running
  `inguard.sidecar` with the Horizon files.
- `run.py` calls the playground processes of AD-15: the cloud process on `8790`, the local-only
  process on `8792`.
- `analyze.py` (Task 003-06) reads the run records, the label files and the score files.

## Execution Sequence

`tdd-strict`:

1. **Commit 1:** the tests below, each with `EXPECTED_FAIL_REASON`. They fail on the stubs with
   `NotImplementedError`.
2. **Commits 2 to n:** `export.py`, then `horizon.py`, then `run.py`.
3. **Green run** of the three regression commands.
4. **Bypass check:** TC-E2E-01 with `guarded_main` removed fails. Record it and revert.

Fakes, all in the test process on `127.0.0.1`, stdlib `http.server`, built like the HTTP fakes of
`python/tests/test_detectors_http.py`:

- a fake sidecar for `/v1/tokenize` and `/v1/score`;
- a fake playground for the estimate, run (server-sent events) and run-record routes;
- the Hugging Face calls go through one module function that the unit tests replace; the
  playground HEAD read is another such function.

`run.py` tests call `run.main` in the test process, with `LOCAL_API` set to the fake by
`monkeypatch` and output read by `capfd`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-6.9, synthetic (d)):** a `tmp_path` transcript directory with two `.txt`
   files and one `.md` file. File names and texts carry the marker `ZQX-D-MARKER`. One text is
   longer than one window. One text holds a Cyrillic letter, so the run writes two datasets.
   - `export.py data --source d` and `horizon.py --source d` run as subprocesses with `HOME` in
     `tmp_path`; `run.py --source d` runs in process against the fake playground, whose `422`
     body and `run_error` message carry the marker.
   - A third `.txt` file lies in a subdirectory.
   - Asserted:
     - standard output and standard error hold no marker;
     - every line matches the `DPrint` grammar;
     - no file name under the work directory holds the marker;
     - no `dataset.yaml`, label file or score file holds the marker;
     - the `.md` file is not read; the `.txt` file of the subdirectory is read; exactly one
       line `txt_files=3` is printed;
     - `$PLAYGROUND_DIR` gets no (d) dataset.
   - Fails when `guarded_main` is bypassed.
2. **TC-E2E-02:** sources (a) and (b) from the real corpus files, (e) from them, with the fake
   sidecar → datasets in both data directories with equal bytes; every window id parses with
   `parse_item_id`.

### Unit Tests

1. **TC-UNIT-01 (AC-6.9):** `registry` on a synthetic `config.yaml` with two `mlx_local` and
   three `openrouter_*` engines, with the HEAD read replaced to return `4f88868` → the registry
   holds the two `mlx_local` engines and the other sections. The HEAD read replaced to return
   another commit → exit 1.
2. **TC-UNIT-02 (AC-6.3):** `horizon-files` with a replaced fetcher: bytes whose sha256 differs
   from the expected digest → exit 1, no file under the final name.
3. **TC-UNIT-03 (AC-6.4, AD-15):** an item longer than one window → items `-w0` to `-wk`. Each
   `state` equals the fence `user` text of its window. All items of a dataset share one nonce.
   The question `instructions` starts with the fence system block and ends with the
   `questions.json` question of the dataset language.
4. **TC-UNIT-04 (TASK D-6, D-11):** labels of (a) from `corpus/smoke_dataset.jsonl` → 38
   positive, 29 negative, 13 third class. Labels of (b) from `corpus/rules.json` → every section
   of D-11 mapped; a `canary_negatives` item with a Cyrillic letter is `ru`; an `en-core`
   `scan_positives` item with a Cyrillic homoglyph is `en`.
5. **TC-UNIT-05 (AC-6.1 (c)):** with a replaced fetcher:
   - stop on a wrong `sha`, on a `sha` that changes between the reads, on 545 `train` rows, and
     on licence `mit`;
   - the valid case writes `wi18-c-train` and `wi18-c-test` with the EN question.
6. **TC-UNIT-06 (AC-6.1 (e), AC-6.5):** (e1) holds the positives of (a) and (b), (e2) their
   negatives, all labelled positive, each with its `origin` and the suffix of its language; no
   third-class item. The L1 match line of each suffix is printed.
7. **TC-UNIT-07 (AC-6.9):** `horizon.py` with the fake sidecar → each score line has exactly the
   keys `id`, `window`, `score`.
8. **TC-UNIT-08 (AC-6.11):** run records in `tmp_path`: tagged spend 0.95 and estimate 0.06 →
   no `/run` call, exit 1; tagged spend 0.90 and estimate 0.05 → the run starts; an untagged
   record does not count. `--print-budget` on spend 0.25 → `0.65`; on spend 0.95 → exit 1.
   `--estimate-only` → the sum of the estimates, no `/run` call. Recorded spend 0.25 with
   `--unrecorded-usd 0.10` → `--print-budget` prints `0.55`; recorded spend 0.85 with
   `--unrecorded-usd 0.10` and estimate 0.06 → no `/run` call. `--unrecorded-usd` set to `-0.01`,
   `nan` or `inf` → exit 2 before any HTTP call, in the `--print-budget` form and in the run
   form. A `--runs-dir` that is not a directory → exit 2.
9. **TC-UNIT-09 (AD-15):** the fake playground ends a stream with `run_error`, then with
   `budget_stop`, then with no terminal event → exit 1 each time, no next dataset, no marker in
   the output.
10. **TC-UNIT-10 (AC-6.9):** `run.py --source d` against a run record whose `engines` holds an
    `openrouter_decisions` kind → exit 1, the engine line printed. A cloud run record whose
    `openrouter_decisions` entry has `zdr: false` → exit 1. `registry` on a `config.yaml` whose
    `or-d1.1` has no `zdr: true` → exit 1.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-6.1 to AC-6.4, code part: TC-E2E-02 and TC-UNIT-03 to TC-UNIT-06 pass.
- [ ] AC-6.3: `horizon-files` checks the D-7 digests; TC-UNIT-02 passes.
- [ ] AC-6.5: the L1 match of each suffix is printed (TC-UNIT-06).
- [ ] AC-6.9: TC-E2E-01, TC-UNIT-01, TC-UNIT-07 and TC-UNIT-10 pass; TC-E2E-01 fails when
  `guarded_main` is bypassed.
- [ ] AC-6.11, code part: TC-UNIT-08 and TC-UNIT-09 pass.
- [ ] Rule 9 of the plan, ZDR: TC-UNIT-10 passes.
- [ ] No test opens a network connection beyond `127.0.0.1`. No test reads the spike work
  directory.
- [ ] Full regression passes; `eval/.AGENTS.md` and `python/tests/.AGENTS.md` updated.

## Hand-back Evidence

- The red run of commit 1 and the green run.
- The bypass check of TC-E2E-01 and its failure.

## Notes

- `[LOGIC IMPLEMENTATION]`, `tdd-strict`.
- One nonce per dataset (AD-15 reading): the playground asks one inline question per dataset, and
  the fence system block names the nonce. AD-16 draws a nonce per call. The text of every item
  was written before its nonce was drawn, in both cases.
- `config.yaml` at `4f88868` is read as the local file of the playground checkout whose HEAD is
  `4f88868`; the file is git-ignored. The report gives the registry sha256 (Task 003-08).
