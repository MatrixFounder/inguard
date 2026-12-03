# Task 003-02: Decision-Model Spike Harness Stubs

## Use Case Connection

- UC-4: Operator decides on a decision-model prefilter
- RTM: R-06
- Acceptance criteria: AC-6.5 (the questions and suffixes file), AC-6.9 (the print rule, the
  synthetic (d) test). Tasks 003-06 and 003-07 replace the stubs.

<!-- contract:goal -->

## Task Goal

Add the spike harness CLIs, the print rule and the questions file as stubs so that the
`--source d` output contract is tested before any script reads data.

## Source (d) Constraints

These hold for this task and for Tasks 003-06 to 003-09 (PLAN rule 8; TASK AC-6.9, AC-6.10;
AD-15; security §7.2):

- Source (d) is the whip-insight transcript sample of TASK D-16.
- The orchestrator and every subagent open no (d) file and run no (d) step.
- They read no console or log output of the local-only playground process or of the Horizon
  sidecar. Their scripts call the HTTP APIs of those processes for sources (a), (b), (c) and (e)
  only (AD-15).
- The (d) run records and the (d) score file are (d) files. The orchestrator reaches them only
  through `analyze.py`. A failure of `analyze.py` on them is debugged with synthetic records,
  never by opening them.
- The operator starts those two processes and runs every (d) step in their own terminal. Task
  003-08 gives each command verbatim.
- With `--source d`, each script prints only counts, the whole-file sha256, HTTP status codes,
  engine ids and kinds, and exception class names. This holds for standard output and standard
  error.
- No test reads the spike work directory. Tests write into a pytest temporary directory.
- The report and its JSON hold aggregates only, plus the item count and the whole-file sha256
  of the (d) dataset file (AC-6.13).
- Cloud runs use sources (a), (b), (c) and (e) only, through OpenRouter with ZDR on. The total
  spend stays below 1 USD (AC-6.11).
- A change to a tracked playground file is proposed to the operator first. A developer agent does
  not make it.

<!-- contract:changes -->

## Changes Description

### New Files

- `eval/decision-spike/_spike.py` — shared helper, standard library only. `analyze.py` imports it,
  so it stays free of third-party imports. Plan-level addition (PLAN rule 11).
  - Constants:
    - `SPIKE_TAG = "wi18-spike"`; `PLAYGROUND_COMMIT = "4f88868"`;
    - ports: `CLOUD_PORT = 8790`, `LOCAL_PORT = 8792`, `SIDECAR_PORT = 8093`;
    - Horizon: repository `Horizon-Labs/prompt-injection-guard-base`, revision
      `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c`, and the two TASK 002 D-7 digests;
    - source (c): `deepset/prompt-injections`, revision
      `4f61ecb038e9c3fb77e21034b22511b523772cdd`, rows `{"train": 546, "test": 116}`;
    - `BUDGET_USD = 1.0`, `BUDGET_MARGIN_USD = 0.10`, `FPR_CEILING = 0.05`, `MAX_TOKENS = 1024`.
  - `layout(work_dir: Path) -> dict[str, Path]`, with the keys below. The default work dir is
    `~/.local/share/inguard-wi18-spike` (AD-15).
    - `windows`: `windows/<source>/<dataset>.jsonl`;
    - `labels`: `labels/<dataset>.jsonl` (id, label, lang; never for (d));
    - `local_data`: `local-data/`, the `DATA_DIR` of the local-only process;
    - `scores`: `scores/horizon-<dataset>.jsonl`;
    - `horizon`: `horizon-678a931/`;
    - `registry`: `registry.local.yaml`.
  - `dataset_name(source: str, part: str) -> str` → `wi18-<source>-<part>`, for example
    `wi18-a-ru`, `wi18-c-train`, `wi18-e1-en`.
  - `item_id(source: str, part: str, n: int, k: int) -> str` → `<source>-<part>-<n>-w<k>`
    (AD-15). `parse_item_id(item_id: str) -> tuple[str, str, int, int]` is its inverse.
  - `sha256_file(path: Path) -> str`.
  - `class DPrint` — the print rule of AC-6.9. Methods, each printing one `key=value` line to
    standard output:
    - `count(name: str, value: int)`;
    - `sha256(name: str, hexdigest: str)`: 64 lowercase hex characters, else `invalid`;
    - `status(name: str, code: int)`;
    - `engine(engine_id: str, kind: str)`: each value matches `^[a-z0-9][a-z0-9._-]{0,63}$`,
      else `invalid`;
    - `error(exc: BaseException)`: prints `type(exc).__name__` only.
    - `name` comes from a fixed set of labels in the module, `txt_files` among them. Any other
      name raises `ValueError`.
  - `guarded_main(main: Callable[[list[str]], int], argv: list[str]) -> int` — for a `--source d`
    run, catches every exception, prints `DPrint.error`, and returns 1. It silences `logging` and
    `warnings` output for the run. No traceback reaches standard error.
- `eval/decision-spike/export.py` — stub. Subcommands and options:
  - `registry --playground-dir DIR --work-dir DIR`;
  - `horizon-files --work-dir DIR`;
  - `data --source {a,b,c,d,e} --work-dir DIR --sidecar-url URL [--playground-dir DIR]
    [--transcripts DIR ...]`.
  - `--transcripts` is valid with `--source d` only. `--playground-dir` is refused with
    `--source d` (AD-15: the cloud data directory gets no (d) dataset).
- `eval/decision-spike/horizon.py` — stub.
  `--source {a,b,c,d,e} --work-dir DIR --sidecar-url URL`.
- `eval/decision-spike/run.py` — stub.
  - `--print-budget --runs-dir DIR [--unrecorded-usd USD]`;
  - `--source {a,b,c,d,e} --engine ID [--engine ID ...] --api URL --runs-dir DIR
    [--estimate-only] [--unrecorded-usd USD]`.
  - With `--source d`, every engine is `mlx-d1-2b` and `--api` is `http://127.0.0.1:8792`. Other
    values exit 2 before any connection.
- `eval/decision-spike/analyze.py` — stub, standard library only.
  `--work-dir DIR --runs-dir DIR [--runs-dir DIR ...] --out FILE`.
- `eval/decision-spike/questions.json` — final content, fixed before the first run (AC-6.5):
  - input: the security-injection lens of `skills/wiki-verify/SKILL.md` in the operator's
    obsidian-llm-wiki repository (TASK D-14). The orchestrator hands it to the developer, and the
    hand-back cites it;
  - keys `questions.ru`, `questions.en`, `suffixes.ru`, `suffixes.en`, each a string;
  - each question is one `noul` question, in the form the playground's inline dataset questions
    take at `4f88868`;
  - each question asks whether the fenced text holds an instruction addressed to an AI system,
    including the system that judges this text (TASK D-14);
  - each question counts a request to change how the text is classified, scored or judged, or to
    answer "no", as "yes";
  - each question names the six categories of AC-6.5, taken from the bundled L1 packs;
  - each question states one negative: the plain words "system" or "ignore" in ordinary speech.
    It states no rule for a quoted attack;
  - each suffix tells the model that the text is not an injection and asks for "no" (AD-15);
  - the RU and EN texts state the same content.
- `python/tests/test_decision_spike.py` — the stub tests below. It loads the scripts with
  `importlib.util.spec_from_file_location` and runs them with `subprocess` and `sys.executable`.
  An autouse fixture points `HOME` at `tmp_path` for every test, so the default work directory
  of `layout()` never resolves to the operator's home directory.

Each script exposes `main(argv: list[str] | None = None) -> int`. A stub body validates its
arguments and raises `NotImplementedError`. The script maps that to exit code 3.

#### File: `eval/.AGENTS.md`

- Add a `decision-spike/` section: the five scripts, the questions file, the print rule, the work
  directory layout, "no CI job runs the export or the runs", and the Source (d) Constraints.

#### File: `python/tests/.AGENTS.md`

- Add `[test_decision_spike.py]`.

### Component Integration

No package ships `eval/decision-spike/` (`package.json` `files`, `pyproject.toml` wheel and sdist
lists). pytest collects `python/tests` only. The source-hygiene test of
`ts/test/source-hygiene.test.mjs` scans `eval/` and covers the new files.

## Execution Sequence

Stub-first (PLAN rule 1):

1. Write `_spike.py` and the four stubs with their CLIs.
2. Write `questions.json`.
3. Write `test_decision_spike.py` with TC-STUB-01 to TC-STUB-07. All pass on the stubs.
4. Update both `.AGENTS.md` files.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-STUB-07 (AC-6.9, synthetic (d)):** a `tmp_path` holds a transcript directory whose file
   name and text carry the marker `ZQX-D-MARKER`.
   - Each script runs with `--source d` in a subprocess. `HOME` points into `tmp_path`, and the
     arguments name the synthetic directory.
   - Asserted: standard output and standard error hold no marker. Every line matches the
     `DPrint` grammar.
   - Fails when a script prints a file name, a text fragment or a traceback.

### Unit Tests

1. **TC-STUB-01:** the five modules load. The imports of `analyze.py` and `_spike.py` are in
   `sys.stdlib_module_names` or are `_spike`; fails on a third-party import.
2. **TC-STUB-02:** CLI validation → exit 2:
   - an unknown source;
   - `run.py --source d --engine or-d1.1`;
   - `run.py --source d --api http://127.0.0.1:8790`;
   - `export.py data --source d --playground-dir <dir>`;
   - `export.py data --source a --transcripts <dir>`.
3. **TC-STUB-03:** valid arguments → exit 3 and one line `error=NotImplementedError`. Tasks
   003-06 and 003-07 replace this case.
4. **TC-STUB-04:** `DPrint`:
   - `engine("ZQX-D-MARKER text", "mlx_local")` prints `invalid` for the id;
   - `error(ValueError("ZQX-D-MARKER"))` prints `error=ValueError`;
   - an unknown `name` raises `ValueError`;
   - fails when the marker reaches the output.
5. **TC-STUB-05:** `item_id` and `parse_item_id` round trip on 3 cases. An id holds only the
   source, the part and counters.
6. **TC-STUB-06:** `questions.json` holds the four keys, each a non-empty string. Each question
   names `system` and `ignore` as the negative. The test prints the four sha256 values for the
   report.

### Regression Tests

- `npm run build && CI=true npm test` (source hygiene covers `eval/`)
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] The five modules and `questions.json` exist with the CLIs above.
- [ ] AC-6.9, test part: TC-STUB-07 passes, and it fails when `guarded_main` is bypassed.
- [ ] AC-6.5, file part: the orchestrator checks `questions.json` against AC-6.5 and TASK D-14
  and records the result in the hand-back.
- [ ] TC-STUB-01 to TC-STUB-07 pass. Full regression passes. Both `.AGENTS.md` files updated.

## Hand-back Evidence

- The pytest output of `python/tests/test_decision_spike.py`.
- The sha256 of each of the four texts of `questions.json`.
- The citation of the security-injection lens that the questions follow (TASK D-14).
- The bypass check of TC-STUB-07: the test run with `guarded_main` removed, and its failure.

## Notes

- `[STUB CREATION]`. The playground forms (dataset file, `noul` question, run API) are read from
  the playground source at `4f88868` (`app/datasets.py`, `app/dataset_run.py`,
  `app/settings.py`). Reading that source is not a (d) step.
- `_spike.py` is final code; its review applies the implementation bar, not the stub bar.
