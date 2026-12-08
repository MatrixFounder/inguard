# Task 004-14: R-05 Runs — Suffix Datasets, Horizon Scores, Screened Engines

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (step 5, alternatives A2
  and A3).
- RTM: R-05, R-09.
- Acceptance criteria: AC-5.4 (export on real data), AC-5.5, AC-9.1 to AC-9.4.

<!-- contract:goal -->

## Task Goal

Export the four second-suffix datasets and score their 210 windows with Horizon. Then run each
screened engine on them: the cloud engines with ZDR on under the 0.60 USD cap, and `mlx-d1-2b`
locally when it passed the screen.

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

The roles follow TASK UC-1 step 5, §2.2 and TASK 003-08 steps 4 to 11 (PLAN rule 10). O starts
the sidecar and the local-only process in their own terminals; their logs stay there. X calls
the local-only process for source `f` only, which holds no (d) item. Cloud runs use source `f`
only, with ZDR on.

<!-- contract:changes -->

## Changes Description

No repository change except the PLAN checkbox. The stores gain the `f` windows, labels, Horizon
scores, the four playground datasets and the R-05 run records (git-ignored or outside both
checkouts).

## Execution Sequence

X runs each X step in a Bash invocation that first sources its `env.sh` (PLAN rule 11). O runs
each O step in a terminal with the variables of PLAN rule 11. Each command runs from the
directory its `cd` names.

1. **X, preconditions.**
   - Task 004-13 is `done`.
   - The arrays of Task 004-13 step 6 are set. `typeset -p` tells an unset name from an empty
     array in zsh and bash:

     ```bash
     for a in SCREENED_CONFIG SCREENED_CLEF SCREENED_CLOUD SCREENED_LOCAL; do
       typeset -p "$a" >/dev/null 2>&1 || echo "stop: $a unset"
     done
     echo "config=${#SCREENED_CONFIG[@]} clef=${#SCREENED_CLEF[@]} local=${SCREENED_LOCAL-}"
     ```

     A `stop:` line stops the task until X rebuilds `env.sh` (PLAN rule 11). A count of 0 is an
     empty array: the steps of that group are skipped (UC-1 A2).
   - The command of Task 004-13 step 2 prints nothing.
   - The TASK 003 files that this task reuses exist (TASK D-8):

     ```bash
     test -d "${SPIKE_WORK_DIR:?}/horizon-678a931" \
       && test -f "${SPIKE_WORK_DIR:?}/registry.local.yaml" && echo present
     ```

     Without `present`, X runs the two commands of TASK 003-08 step 3 (`export.py registry`
     and `export.py horizon-files`). A digest mismatch stops the task.
2. **O-1, sidecar.** Terminal A, left running until step 11, as TASK 003-08 O-2:

   ```bash
   cd "${INGUARD_DIR:?}" && .venv/bin/python -m inguard.sidecar \
     --model-dir "${SPIKE_WORK_DIR:?}/horizon-678a931" --host 127.0.0.1 --port 8093
   ```

   O tells X when it runs. X checks that `lsof -nP -iTCP:8093 -sTCP:LISTEN` prints one line. X
   reads nothing of terminal A.
3. **X, export and Horizon scores of `f`.**

   ```bash
   cd "${INGUARD_DIR:?}" && .venv/bin/python eval/decision-spike/export.py data --source f \
     --work-dir "${SPIKE_WORK_DIR:?}" --sidecar-url http://127.0.0.1:8093 \
     --playground-dir "${PLAYGROUND_DIR:?}" \
     && .venv/bin/python eval/decision-spike/horizon.py --source f \
     --work-dir "${SPIKE_WORK_DIR:?}" --sidecar-url http://127.0.0.1:8093
   ```

   Expected: `suffix_l1 lang=ru rules=none`, `suffix_l1 lang=en rules=none`; items 43, 62, 51,
   54; a `dataset_sha256` line per dataset; `files=4`. A `windows` count above the item count is
   reported, not a stop (AD-18 rule 6).
4. **X, the R-05 cloud start for `SCREENED_CONFIG`.** Skipped when the array is empty. X starts
   the process in the background (Bash `run_in_background`), as TASK 003-08 step 6, with the
   default data directory:

   ```bash
   B="$("${INGUARD_DIR:?}/.venv/bin/python" "${INGUARD_DIR:?}/eval/decision-spike/run.py" \
     --print-budget "${RUNS_ARGS[@]}" --unrecorded-usd "${UNRECORDED_USD:?}")" \
     && echo "DAILY_BUDGET_USD=$B" && cd "${PLAYGROUND_DIR:?}" \
     && env APP_PORT=8790 DAILY_BUDGET_USD="$B" .venv/bin/python -m app --no-compat
   ```

   The first start gives `B` 0.50 (AC-9.2). X checks that port 8790 listens.
5. **X, estimate.**

   ```bash
   ENGINE_ARGS=(); for e in "${SCREENED_CONFIG[@]}"; do ENGINE_ARGS+=(--engine "$e"); done
   cd "${INGUARD_DIR:?}" && .venv/bin/python eval/decision-spike/run.py --source f \
     "${ENGINE_ARGS[@]}" --api http://127.0.0.1:8790 "${RUNS_ARGS[@]}" \
     --unrecorded-usd "${UNRECORDED_USD:?}" --estimate-only
   ```

   X checks that the recorded spend plus `estimate_total` is below 0.60 USD. Otherwise the task
   stops before any run (UC-1 A3), and X asks O which engine to drop.
6. **X, runs.** The command of step 5 without `--estimate-only`.
   - A `stop:` line or a terminal event other than `run_done` ends the step. The datasets not
     run are unmeasured (UC-3 A4). X asks O before any further cloud run.
   - After a stop without a run record, X asks O for the OpenRouter charge of that run (AC-9.3).
     X adds it to `UNRECORDED_USD` in `env.sh`, so every later command reads it. X records O's
     statement, the amount and the run, for the hand-back.
7. **X, stop, then the Clef start for `SCREENED_CLEF`.** X stops the process of step 4:

   ```bash
   kill $(lsof -t -iTCP:8790 -sTCP:LISTEN)
   ```

   `lsof -nP -iTCP:8790 -sTCP:LISTEN` then prints nothing. The start is skipped when
   `SCREENED_CLEF` is empty. X starts it in the background, as TASK 003-08 step 15, with `B` in
   place of 1.01:

   ```bash
   B="$("${INGUARD_DIR:?}/.venv/bin/python" "${INGUARD_DIR:?}/eval/decision-spike/run.py" \
     --print-budget "${RUNS_ARGS[@]}" --unrecorded-usd "${UNRECORDED_USD:?}")" \
     && echo "DAILY_BUDGET_USD=$B" && cd "${PLAYGROUND_DIR:?}" \
     && env APP_PORT=8790 CONFIG_PATH="${SPIKE_WORK_DIR:?}/registry.clef.yaml" \
     DAILY_BUDGET_USD="$B" .venv/bin/python -m app --no-compat
   ```

8. **X, Clef estimate and runs.** Steps 5 and 6 with `SCREENED_CLEF` in place of
   `SCREENED_CONFIG`. Then X stops the process with the `kill` line of step 7.
9. **O-2, local-only process.** Only when `SCREENED_LOCAL` is `yes`; X tells O. Terminal B, left
   running until step 11, as TASK 003-08 O-3:

   ```bash
   cd "${PLAYGROUND_DIR:?}" && env OPENROUTER_API_KEY= \
     CONFIG_PATH="${SPIKE_WORK_DIR:?}/registry.local.yaml" \
     DATA_DIR="${SPIKE_WORK_DIR:?}/local-data" APP_PORT=8792 .venv/bin/python -m app --no-compat
   ```

   Its `DATA_DIR` holds the (d) datasets, so its log stays with O (AD-15). O tells X when it
   runs.
10. **X, the local run of `f`.** Informational (TASK D-6, §2.2). X reads only what `run.py`
    prints:

    ```bash
    cd "${INGUARD_DIR:?}" && .venv/bin/python eval/decision-spike/run.py --source f \
      --engine mlx-d1-2b --api http://127.0.0.1:8792 "${RUNS_ARGS[@]}"
    ```

    X tells O when the run ends.
11. **O-3, stop.** O stops the processes of terminals A and B (Ctrl-C), as TASK 003-08 step 11.
12. **X, spend.** The command of Task 004-13 step 2 prints nothing. Then:

    ```bash
    cd "${INGUARD_DIR:?}" && .venv/bin/python eval/decision-spike/run.py --print-budget \
      "${RUNS_ARGS[@]}" --unrecorded-usd "${UNRECORDED_USD:?}"
    ```

    The value is the next `DAILY_BUDGET_USD`. The report takes the spend from the JSON of Task
    004-16 (`composite_records.spend_usd`).
13. **O-4, charges (AC-9.3).** O reads the OpenRouter activity. O names each charge without a run
    record that X has not listed yet, with its amount and run, or states that none exists. X adds
    the amounts to `UNRECORDED_USD` in `env.sh` and records the statement.
14. **X, regression and close.** The steps of PLAN rule 5, with the ports free and not before
    step 12. Then the PLAN checkbox and `status: done`, then `plan_gantt.py --write`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (datasets, AC-5.4):** the export prints four datasets of 43, 62, 51 and 54 items,
   each with `rules=none` for its language.
2. **TC-E2E-02 (Horizon, AC-5.5):** `horizon.py` prints `files=4` and a `scored` count per
   dataset equal to its windows.
3. **TC-E2E-03 (ZDR, AC-5.5):** every cloud run prints `engine=<id>:openrouter_decisions`; a
   record without `zdr: true` would have stopped it (Task 003-07).
4. **TC-E2E-04 (spend, AC-9.2):** the value of step 12 is positive; the recorded spend of this
   task stays below 0.60 USD minus the R-06 estimate, or Task 004-15 records which runs it skips.

### Unit Tests

None: no code changes.

### Regression Tests

- The steps of PLAN rule 5 after step 12, with the ports free (AC-9.4).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-5.4: the four datasets exist with the counts above; the report lists their sha256.
- [x] AC-5.5: Horizon scored the 210 new windows; each screened engine answered them; every
  cloud run had ZDR on.
- [x] AC-9.2: each cloud start took `DAILY_BUDGET_USD` from `--print-budget` over the three runs
  directories.
- [x] AC-9.3: charges without a run record are in `UNRECORDED_USD`, or O stated that none exist.
- [x] AC-9.4: no regression overlapped a run.

## Hand-back Evidence

- The printed lines of each X step, with the step number.
- The values of `DAILY_BUDGET_USD`, the estimates and the value of step 12.
- Each statement of O on charges without a run record (steps 6, 8 and 13): the amount and the
  run of each charge, or `none`. Then the resulting `UNRECORDED_USD`. PLAN rule 11 rebuilds the
  value from this list.

## Notes

`[RESEARCH]`.

- The R-05 cloud runs use the default data directory of the playground. Its datasets now include
  `wi18-e1b-*` and `wi18-e2b-*`, which the export wrote there (git-ignored).
- The local run needs no `--unrecorded-usd`: `run.py` gates cloud runs only, as in TASK 003-08
  step 10.
