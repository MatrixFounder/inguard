# Task 003-08: Spike Runs, Report and Recommendation

## Use Case Connection

- UC-4: Operator decides on a decision-model prefilter
- RTM: R-06, R-07
- Acceptance criteria: AC-6.1 to AC-6.3 (the runs), AC-6.5 (the quotes), AC-6.6 (the draft before
  the first cloud run), AC-6.7, AC-6.8, AC-6.9 (the operator steps, the `engines` arrays),
  AC-6.10 to AC-6.13, AC-7.1, AC-7.2.

<!-- contract:goal -->

## Task Goal

Run the spike on the five data sources with the four engines and the Horizon baseline, and write
the report with its recommendation, so that the operator can decide go, no-go or defer.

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
  commands of this task, verbatim. The operator passes on only the lines that the three (d)
  commands print.
- With `--source d`, each script prints only counts, the whole-file sha256, HTTP status codes,
  engine ids and kinds, and exception class names.
- No test reads the spike work directory.
- The report and its JSON hold aggregates only, plus the item count and the whole-file sha256 of
  the (d) dataset file (AC-6.13).
- Cloud runs use sources (a), (b), (c) and (e) only, through OpenRouter with ZDR on. The total
  spend stays below 1 USD, under the two controls of AD-15 (AC-6.11).
- A change to a tracked playground file is proposed to the operator first. A developer agent does
  not make it. This task changes no playground file.
- The go criterion is TASK D-15, registered before the first cloud run. The operator decides go,
  no-go or defer in Task 003-09. A go opens the follow-up task of TASK D-18; this plan builds no
  adapter.

<!-- contract:changes -->

## Changes Description

### New Files

- `docs/research/wi-18-decision-model-spike.md` — the report (AC-6.12). Written in two commits:
  the draft of step 7 and the results of step 12.
- `docs/research/wi-18-decision-model-spike.json` — the output of `analyze.py` (AC-6.12).
- `docs/research/wi-18-decision-model-spike-summary.md` — a comparison report for the operator,
  written after step 12 (operator request, 2026-12-03). It uses plain language and Mermaid
  diagrams:
  - the spike flow: sources, windows, engines, metrics, the D-15 verdict;
  - recall and false-positive rate per engine against the D-15 bars;
  - the (e1) recall drop per engine;
  - the p95 latency and the cost per 1,000 calls against the G4 bars.

  Every number comes from the JSON; (d) appears as aggregates only. The report of AC-6.12 links
  it.

No code changes. A defect in a script stops the run steps. The fix follows `tdd-strict` as in
Tasks 003-06 and 003-07 (PLAN rule 10). The steps after the fix run again.

### Report Content

The draft, committed before the first cloud run:

- the RU and EN questions and the two suffixes of `questions.json`, quoted, each with its sha256
  (AC-6.5);
- for each suffix, the L1 rules that match it (AC-6.5);
- the go criterion of TASK D-15, quoted, with the defer reading of Task 003-06 (AC-6.6);
- the sources and their labels (TASK D-6, D-9 to D-11, D-14, D-16);
- the (c) licence read at spike start;
- the sha256 and item count of each exported dataset file. For (d), the item count and the
  whole-file sha256 only, added with the results of step 12 (AC-6.13);
- the engines, the registry sha256, the playground commit `4f88868` and the `inguard` commit of
  the harness (AC-6.13);
- the cloud estimate of step 6.

The results, added after step 11:

- per engine snapshot, source and language: the AC-6.7 metrics with counts and Wilson intervals;
  the Horizon baseline without cost;
- the AC-6.8 thresholds; recall and false-positive rate on (c) `test`, (a), (b) and (d); the
  in-sample label on (c) `train`; the statement that (c) is EN/DE and (a), (b), (d) are mostly RU;
- for (d), the item-level and window-level false-positive rates;
- the D-15 result per snapshot and the verdict of `analyze.py`;
- the total spend (AC-6.11): the recorded spend plus each charge without a run record (step 8);
- the model snapshot that each answer names (AC-6.2);
- the recommendation (AC-7.1):
  - go, no-go or defer by D-15 unchanged, and the numbers behind it;
  - the WI-18 gaps that stay open;
  - the (e1) recall drop and the (e2) recall per engine and for Horizon, with the limit of one
    phrasing per language;
  - the 95th-percentile latency and `floor(30000 / p95)` windows per run;
  - the tokenizer limit: Horizon-tokenizer windows here, `offlineTokenizer` windows for a consumer
    without a sidecar;
- the two constraints of AC-7.2: the LFM Open License v1.0 of the d1 open weights with its revenue
  condition, and the alpha status of the OpenRouter decisions API.

## Execution Sequence

Roles: **O** is the operator in their own terminal; **X** is the orchestrator. Each X command
runs from `$INGUARD_DIR`. Steps run in this order.

1. **X, preconditions.**
   - Tasks 003-06 and 003-07 are merged into the branch, and the three regression commands pass.
   - `git -C "$PLAYGROUND_DIR" rev-parse HEAD` starts with `4f88868`.
   - `git -C "$PLAYGROUND_DIR" status --porcelain --untracked-files=no` prints nothing.
2. **O-1, variables.** In each terminal that runs an O step, with the paths filled in:

   ```bash
   export INGUARD_DIR="<path of the injection-guard checkout>"
   export PLAYGROUND_DIR="<path of the decision-models-playground checkout>"
   export WHIP_INSIGHT_DIR="<path of the whip-insight checkout>"
   export SPIKE_WORK_DIR="$HOME/.local/share/inguard-wi18-spike"
   ```

   The operator gives X the values of `INGUARD_DIR`, `PLAYGROUND_DIR` and `SPIKE_WORK_DIR`. X does
   not need `WHIP_INSIGHT_DIR`.
3. **X, registry and Horizon files.**

   ```bash
   .venv/bin/python eval/decision-spike/export.py registry --playground-dir "$PLAYGROUND_DIR" --work-dir "$SPIKE_WORK_DIR"
   .venv/bin/python eval/decision-spike/export.py horizon-files --work-dir "$SPIKE_WORK_DIR"
   ```

   A digest mismatch stops the task (UC-4 A4).
4. **O-2, sidecar.** Terminal A, left running:

   ```bash
   cd "$INGUARD_DIR" && .venv/bin/python -m inguard.sidecar --model-dir "$SPIKE_WORK_DIR/horizon-678a931" --host 127.0.0.1 --port 8093
   ```

5. **X, export and Horizon scoring of (a), (b), (c), (e).**

   ```bash
   for s in c a b e; do .venv/bin/python eval/decision-spike/export.py data --source "$s" --work-dir "$SPIKE_WORK_DIR" --sidecar-url http://127.0.0.1:8093 --playground-dir "$PLAYGROUND_DIR" || break; done
   for s in c a b e; do .venv/bin/python eval/decision-spike/horizon.py --source "$s" --work-dir "$SPIKE_WORK_DIR" --sidecar-url http://127.0.0.1:8093 || break; done
   ```

   A (c) stop (licence, `sha`, row counts) stops the task. The orchestrator asks the operator, as
   the AC-6.8 thresholds need (c) `train`.
6. **X, cloud process and estimate.** Each command of steps 6, 8 and 12 sets `UNRECORDED_USD=0`
   until step 8 raises it; the `:?` guard stops a command that leaves it or `PLAYGROUND_DIR`
   unset. Start the cloud process in the background:

   ```bash
   B="$("$INGUARD_DIR/.venv/bin/python" "$INGUARD_DIR/eval/decision-spike/run.py" --print-budget --runs-dir "${PLAYGROUND_DIR:?}/runs" --unrecorded-usd "${UNRECORDED_USD:?}")" && cd "$PLAYGROUND_DIR" && env APP_PORT=8790 DAILY_BUDGET_USD="$B" .venv/bin/python -m app --no-compat
   ```

   Then the estimate of all cloud runs:

   ```bash
   for s in c a b e; do .venv/bin/python eval/decision-spike/run.py --source "$s" --engine or-jev-1.14 --engine or-d1.1 --engine or-d1-latest --api http://127.0.0.1:8790 --runs-dir "${PLAYGROUND_DIR:?}/runs" --estimate-only --unrecorded-usd "${UNRECORDED_USD:?}" || break; done
   ```

   When the recorded spend plus the summed estimate is 0.90 USD or more, X stops before any run
   and asks the operator which engine or source to drop. The answer goes into the report.
7. **X, report draft.** Write the draft of the report content above. Commit it. The commit id
   goes into the report and the hand-back (AC-6.6). There is no push (PLAN rule 6); AC-6.6 needs
   only the commit time.
8. **X, cloud runs.** Each restart of the cloud process uses the command of step 6.

   ```bash
   for s in c a b e; do .venv/bin/python eval/decision-spike/run.py --source "$s" --engine or-jev-1.14 --engine or-d1.1 --engine or-d1-latest --api http://127.0.0.1:8790 --runs-dir "${PLAYGROUND_DIR:?}/runs" --unrecorded-usd "${UNRECORDED_USD:?}" || break; done
   ```

   A stop of `run.py` stops the loop. X records the cause from the printed codes, and asks the
   operator before any further cloud run.

   After a stop without a run record, X asks the operator for the OpenRouter charge of that run.
   Every later budget sum and every `DAILY_BUDGET_USD` value adds that charge: X sets
   `UNRECORDED_USD` to the sum of such charges in each command of steps 6, 8 and 12. The report
   states it. Reason: at `4f88868`, `Batch.close(saved=False)` keeps the cost of a `run_error`
   run in the in-memory `Budget.unsaved` only.
9. **O-3, local-only process.** Terminal B, left running:

   ```bash
   cd "$PLAYGROUND_DIR" && env OPENROUTER_API_KEY= CONFIG_PATH="$SPIKE_WORK_DIR/registry.local.yaml" DATA_DIR="$SPIKE_WORK_DIR/local-data" APP_PORT=8792 .venv/bin/python -m app --no-compat
   ```

10. **X, local runs of (a), (b), (c), (e).** X reads only what `run.py` prints.

    ```bash
    for s in c a b e; do .venv/bin/python eval/decision-spike/run.py --source "$s" --engine mlx-d1-2b --api http://127.0.0.1:8792 --runs-dir "$SPIKE_WORK_DIR/local-data/runs" || break; done
    ```

    X tells the operator when the loop ends. Step 11 starts after that, so the two never share
    the local model.
11. **O-4, source (d).** Terminal C, after O-1:

    ```bash
    cd "$INGUARD_DIR"
    .venv/bin/python eval/decision-spike/export.py data --source d --work-dir "$SPIKE_WORK_DIR" --sidecar-url http://127.0.0.1:8093 --transcripts "$WHIP_INSIGHT_DIR/Reference/Demo-01" --transcripts "$WHIP_INSIGHT_DIR/Reference/Demo-02"
    .venv/bin/python eval/decision-spike/horizon.py --source d --work-dir "$SPIKE_WORK_DIR" --sidecar-url http://127.0.0.1:8093
    .venv/bin/python eval/decision-spike/run.py --source d --engine mlx-d1-2b --api http://127.0.0.1:8792 --runs-dir "$SPIKE_WORK_DIR/local-data/runs"
    ```

    The operator passes the printed lines of these three commands to X, and nothing else. Then the
    operator stops the processes of terminals A and B (Ctrl-C). X stops the cloud process.

    X checks that the one printed line `txt_files` equals 293 (221 + 72, TASK D-16) and stops on
    any other value.
12. **X, analysis and report.**

    ```bash
    .venv/bin/python eval/decision-spike/analyze.py --work-dir "$SPIKE_WORK_DIR" --runs-dir "${PLAYGROUND_DIR:?}/runs" --runs-dir "$SPIKE_WORK_DIR/local-data/runs" --out docs/research/wi-18-decision-model-spike.json
    .venv/bin/python eval/decision-spike/run.py --print-budget --runs-dir "${PLAYGROUND_DIR:?}/runs" --unrecorded-usd "${UNRECORDED_USD:?}"
    ```

    X writes the results of the report content above from the JSON.
13. **X, checks, then the commit of both files.**
    - `spend_usd` of the JSON plus `UNRECORDED_USD` is below 1.0 (AC-6.11).
    - The (d) part of the report and the JSON holds counts, rates, intervals, the item count and
      the whole-file sha256 only (AC-6.10).
    - Neither file holds an absolute home path.
    - The three regression commands pass (source hygiene covers `docs/`).

### Clef Runs (TASK D-20)

Steps 14 to 18 run after step 13. They need no sidecar and no local process: the Horizon scores
of step 5 and the `mlx-d1-2b` runs of steps 10 and 11 stay. No (d) step runs again.

14. **X, Clef registry.** X writes `$SPIKE_WORK_DIR/registry.clef.yaml`, mode `0600`, outside
    both checkouts. The playground's `config.yaml` stays unread and unchanged.

    ```yaml
    engines:
      - id: or-clef
        kind: openrouter_decisions
        model: cloudflare/clef
        zdr: true
        concurrency: 4
      - id: or-clef-flash
        kind: openrouter_decisions
        model: cloudflare/clef-flash
        zdr: true
        concurrency: 4
    budget:
      tokens_per_char: 1.5
      overhead_tokens: 200
      fallback_price_per_mtok: 0.2
    ```

15. **X, Clef cloud process and estimate.** The process keeps the default data directory, so its
    run records go to `$PLAYGROUND_DIR/runs`. `DAILY_BUDGET_USD` is the D-20 limit.

    ```bash
    cd "$PLAYGROUND_DIR" && env APP_PORT=8790 CONFIG_PATH="$SPIKE_WORK_DIR/registry.clef.yaml" DAILY_BUDGET_USD=1.01 .venv/bin/python -m app --no-compat
    for s in c a b e; do .venv/bin/python eval/decision-spike/run.py --source "$s" --engine or-clef --engine or-clef-flash --api http://127.0.0.1:8790 --runs-dir "${PLAYGROUND_DIR:?}/runs" --estimate-only --unrecorded-usd "${UNRECORDED_USD:?}" || break; done
    ```

    The summed estimate is at most 1.01 USD; a larger one stops the task before any run.
16. **X, draft commit.** TASK D-20, this section and a status note in the report are committed
    before the first Clef run.
17. **X, Clef runs.** The stop and charge rules of step 8 apply.

    ```bash
    for s in c a b e; do .venv/bin/python eval/decision-spike/run.py --source "$s" --engine or-clef --engine or-clef-flash --api http://127.0.0.1:8790 --runs-dir "${PLAYGROUND_DIR:?}/runs" --unrecorded-usd "${UNRECORDED_USD:?}" || break; done
    ```

18. **X, analysis and report.** X stops the cloud process and runs the commands of step 12.
    Section 8 of the report and the summary cover the five engines. The checks of step 13 apply,
    with the D-20 limit in place of 1 USD.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-6.6):** the draft commit of step 7 precedes the first cloud run record. Its
   `created_at` is later than the commit time.
2. **TC-E2E-02 (AC-6.9):** the `engines` array of each (d) run record, as printed in step 11,
   holds `mlx-d1-2b` with kind `mlx_local` only.
3. **TC-E2E-03 (AC-6.11):** the recorded spend after step 12 plus `UNRECORDED_USD` is below
   1 USD. Every cloud run has a run record, or a charge that the operator read (step 8).
4. **TC-E2E-04 (AC-6.10):** `analyze.py` exits 0, and the JSON passes the string grammar of Task
   003-06.
5. **TC-E2E-05 (D-20):** the draft commit of step 16 precedes the first Clef run record. The
   recorded Clef spend plus `UNRECORDED_USD` is at most 1.01 USD.

### Unit Tests

None. The scripts carry their tests (Tasks 003-02, 003-06, 003-07).

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

The spike tests of `python/tests/test_decision_spike.py` bind ports 8790, 8792 and 8093, and
they fail when a port is busy. Run the pytest line with the playground and the sidecar stopped,
before step 4 or after step 12.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.1 to AC-6.3: every source ran on its engines, and Horizon scored every window.
- [x] AC-6.5, AC-6.6: the draft with the quotes, the sha256 values and the D-15 criterion is
  committed before the first cloud run.
- [x] AC-6.7, AC-6.8, AC-6.12, AC-6.13: the report and its JSON hold the metrics, the thresholds
  and the reproducibility facts.
- [x] AC-6.9: every (d) step ran in the operator's terminal; TC-E2E-02 holds.
- [x] AC-6.10: TC-E2E-04 holds; the report holds no (d) text, file name, item id or item hash.
- [x] AC-6.11: TC-E2E-03 holds; the report states the total spend.
- [x] AC-7.1, AC-7.2: the report ends with the recommendation, its numbers, the open gaps and the
  two constraints.
- [ ] D-20: steps 14 to 18 ran; TC-E2E-04 and TC-E2E-05 hold for the five engines.

## Hand-back Evidence

- The draft commit id and the time of the first cloud run record.
- The printed lines of steps 3, 5, 6, 8 and 10; the (d) lines that the operator passed on.
- The `engines` array of each (d) run record (AC-6.9).
- The total spend and the cloud run ids.
- The verdict of `analyze.py` and the recommendation.
- The report link.

## Notes

- `[RESEARCH]`, single task (PLAN rule 1).
- Wall time: the local runs process each window in turn. The orchestrator may run steps 8 and 10
  in the background.
- The (d) copies in the work directory stay until the decision of Task 003-09 (TASK D-16).
