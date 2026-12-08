# Task 004-13: First Composite Run on Stored Scores — Anchors and Screen

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (steps 2 to 4, alternatives
  A1, A2 and A5).
- UC-2: Maintainer reproduces the composite numbers from stored scores.
- RTM: R-01, R-02, R-03, R-04, R-08.
- Acceptance criteria: AC-1.8 (screen), AC-2.1 (anchors), AC-8.1 (report file), AC-9.1, AC-9.4,
  AC-9.7.

<!-- contract:goal -->

## Task Goal

Run the composite mode once on the stored TASK 003 scores, before any record of this task exists.
Confirm the anchors, record the screen, and commit the JSON and a report draft. The screen names
the engines of Tasks 004-14 and 004-15.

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

X runs every step of this task (TASK UC-1 steps 2 to 4, PLAN rule 10). The composite mode reads
the `mlx-d1-2b` (d) records and the Horizon (d) scores under the print rule. X reads its printed
counts and the JSON only.

<!-- contract:changes -->

## Changes Description

### New Files

- `docs/research/wi-18-composite-and-or.json`: written by step 4.
- `docs/research/wi-18-composite-and-or.md`: the report draft. It states the anchors, the screen,
  the variant count and the AC-1.1 commit id and time, and marks every later section `pending`.

### Changes in Existing Files

- `docs/research/wi-18-decision-model-spike.md`: one link to the new report, on one line
  (AC-8.1). No other change. The archive-link fix of the planning commit is not part of it (PLAN
  rule 16).

## Execution Sequence

Each step runs in a Bash invocation of X that first sources its `env.sh` (PLAN rule 11). Each
command runs from the directory its `cd` names.

1. **X, preconditions.**
   - Task 004-12 is `done`, and the CI run of its head passed (PLAN rule 6).
   - `env.sh` holds the values of PLAN rule 11. When it is gone, X asks O for them again (O-1 of
     Task 004-01).
   - The playground checks of TASK 003-08 step 1:

     ```bash
     git -C "${PLAYGROUND_DIR:?}" rev-parse HEAD
     git -C "${PLAYGROUND_DIR:?}" status --porcelain --untracked-files=no
     ```

     The first line starts with `4f88868`; the second command prints nothing.
2. **X, ports.** No process listens on the spike ports:

   ```bash
   for p in 8790 8792 8093; do lsof -nP -iTCP:$p -sTCP:LISTEN; done
   ```

3. **X, R-06 runs directory.** It exists before the first composite run, so both runs use one
   command (AD-18 rule 7, PLAN rule 16):

   ```bash
   mkdir -p "${COMPOSITE_DATA_DIR:?}/runs"
   ```

4. **X, composite run.**

   ```bash
   cd "${INGUARD_DIR:?}" && .venv/bin/python eval/decision-spike/analyze.py --composite \
     --folds docs/research/wi-18-composite-folds.json --work-dir "${SPIKE_WORK_DIR:?}" \
     "${RUNS_ARGS[@]}" --out docs/research/wi-18-composite-and-or.json
   echo "exit=$?"
   ```

   The printed lines are counts only.
5. **X, anchors (AC-2.1).** Every `anchors` entry has `computed` equal to `expected`.
   - Exit 1 with `anchors` only: the task stops (UC-1 A5). The report draft lists each value that
     differs. The operator decides whether to continue.
   - Exit 1 at the fold check: the task stops; X asks O whether the label files changed (UC-1
     A1).
6. **X, screen (AC-1.8).** X reads `screen` and writes these arrays into `env.sh`, built from the
   engines that passed:

   ```bash
   SCREENED_CONFIG=(<passed ids among or-jev-1.14 and or-d1-latest>)
   SCREENED_CLEF=(<passed ids among or-clef and or-clef-flash>)
   SCREENED_CLOUD=("${SCREENED_CONFIG[@]}" "${SCREENED_CLEF[@]}")
   SCREENED_LOCAL=<yes when mlx-d1-2b passed, else no>
   ```

   When no engine passed, Tasks 004-14 and 004-15 run no cloud engine (UC-1 A2).
7. **X, draft commit.** The JSON, the report draft and the link, before any R-05 record (AD-18
   rule 10). Before it: the key search of PLAN rule 13, and the greps of Task 004-16 step 3 on
   both new files. Commit message:
   `docs(task-004-13): composite screen on stored scores, report draft`.

   After the commit, X checks AC-8.1 with a diff from the planning commit (PLAN rules 1 and 16):

   ```bash
   cd "${INGUARD_DIR:?}" && P="$(git log -1 --format=%H --fixed-strings \
     --grep='docs(task-004): TASK, architecture delta and plan of TASK 004')" \
     && git diff --numstat "${P:?}" HEAD -- docs/research/wi-18-decision-model-spike.md \
     && git diff -U0 "${P:?}" HEAD -- docs/research/wi-18-decision-model-spike.md \
     | grep -F 'wi-18-composite-and-or.md'
   ```

   Expected: the `--numstat` line with 1 added and 0 removed lines, then the added link line,
   starting with `+`. Other counts are a finding; X fixes them in a new commit.
8. **X, regression.** The command of step 2 prints nothing. Then the steps of PLAN rule 5.
9. **X, close.** The PLAN checkbox and `status: done`, then `plan_gantt.py --write`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (anchors):** the JSON `anchors` hold the section 8.3 thresholds, the two section
   8.7 rows and the section 8.1 call counts, each `computed` equal to `expected`.
2. **TC-E2E-02 (screen):** `screen` names a result for each of the five engines; `variant_count`
   is 10.
3. **TC-E2E-03 (no record yet):** `composite_records.first_record_epoch` is `null`, and
   `composite_records.spend_usd` is 0.

### Unit Tests

None: no code changes.

### Regression Tests

- The steps of PLAN rule 5 (step 8), with the ports free (AC-9.4).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-2.1: the anchors match, or the task stopped by UC-1 A5 with the values listed.
- [x] AC-1.8: the screen of each engine is in the JSON and in the report draft.
- [x] AC-8.1: the report and its JSON exist under `docs/research/`; since the planning commit,
  the TASK 003 report gained one link line and lost none (step 7).
- [x] The draft commit precedes every R-05 record (`first_record_epoch` is `null`).
- [x] AC-9.7: the key and home-path greps print nothing.
- [x] AC-9.4: the regression of step 8 passed with the ports free.

## Hand-back Evidence

- The printed lines of step 4 and its exit code.
- The anchor table and the screen table.
- The arrays of step 6.
- The draft commit id and the two lines of the AC-8.1 check.

## Notes

`[RESEARCH]`. The composite mode runs twice with the same command (AD-18 modes bullet); Task
004-16 runs it again after the R-05 and R-06 records exist.
