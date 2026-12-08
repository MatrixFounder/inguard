# Task 004-12: Dry Run of Every Run Command on Synthetic Data, in Isolation

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (steps 2 to 8).
- UC-3: Operator measures latency and cost per window on the local host.
- RTM: R-06, R-09.
- Acceptance criteria: AC-6.7 (Local Rule 3), AC-9.4 (ports), AC-9.6 (the first CI run).

<!-- contract:goal -->

## Task Goal

Run every X and O command of Tasks 004-13 to 004-17 once on synthetic data, in a directory that
no real store shares. A command that cannot run there has each flag checked against its parser
or the TASK 003 command that ran. Then X asks for the push and pull-request authorization (PLAN
rule 6).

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

This task touches no real store, no real playground process and no provider.

- Every path it writes lies under `DRY_DIR`, a new directory in the session scratchpad.
- `HOME` points into `DRY_DIR` in every dry-run invocation, so `_spike.default_work_dir()` and
  the `SPIKE_WORK_DIR` line of PLAN rule 11 land there too.
- A guard stops each invocation whose paths leave `DRY_DIR`, before any command runs.
- D reads the playground's `app/` sources only, never its `.env`, `runs/` or `datasets/`.

<!-- contract:changes -->

## Changes Description

### New Files

None in the repository. Scratch files under `DRY_DIR`, never committed:

- `"$DRY_DIR/env.sh"`: the variables of PLAN rule 11 behind a `HOME` of `DRY_DIR`, the arrays of
  Task 004-13 step 6, and the guard. D fills in the two paths of the first and third lines:

```bash
export DRY_DIR="<absolute path of the new dry-run directory>"
export HOME="$DRY_DIR/home"
export INGUARD_DIR="<path of this checkout>"
export PLAYGROUND_DIR="$DRY_DIR/playground"
export SPIKE_WORK_DIR="$HOME/.local/share/inguard-wi18-spike"
export COMPOSITE_DATA_DIR="$SPIKE_WORK_DIR/composite-data"
RUNS_ARGS=(
  --runs-dir "${PLAYGROUND_DIR:?}/runs"
  --runs-dir "${COMPOSITE_DATA_DIR:?}/runs"
  --runs-dir "${SPIKE_WORK_DIR:?}/local-data/runs"
)
UNRECORDED_USD=0
SCREENED_CONFIG=(or-jev-1.14)
SCREENED_CLEF=(or-clef)
SCREENED_CLOUD=("${SCREENED_CONFIG[@]}" "${SCREENED_CLEF[@]}")
SCREENED_LOCAL=yes
for v in "$HOME" "$PLAYGROUND_DIR" "$SPIKE_WORK_DIR" "$COMPOSITE_DATA_DIR" "${RUNS_ARGS[@]}"; do
  [ "$v" = --runs-dir ] && continue
  case "$v" in
    "$DRY_DIR"/*) ;;
    *) echo "stop: a path outside DRY_DIR"; return 1 ;;
  esac
done
```

- `"$DRY_DIR/sidecar_fake.py"`: imports `python/tests/test_decision_spike.py` by path and serves
  `_sidecar_handler(HORIZON_MODEL_SHA256)` through `_Fake(handler, 8093)` until stopped.
- `"$DRY_DIR/playground/app/__main__.py"`: a stand-in for the playground's `python -m app`.
  - It serves `_Playground().handler` of the test module through `_Fake` on `APP_PORT`, until
    stopped. It appends each method and path to `"$DRY_DIR/calls-<port>.log"`.
  - It prints one line: `stand-in port=<APP_PORT> budget=<DAILY_BUDGET_USD|unset>
    config=<base name of CONFIG_PATH|unset> data=<base name of DATA_DIR|unset>
    key=<set|empty|unset> no_compat=<yes|no>`. It prints no path and no key value.
- `"$DRY_DIR/playground/.venv/bin/python"`: a shell script, mode 0755, that runs
  `exec "<path of this checkout>/.venv/bin/python" "$@"`. `-m app` then finds the stand-in in
  the working directory, as in the real playground.
- `"$DRY_DIR/playground/config.yaml"`: two synthetic `openrouter_decisions` engines
  `or-jev-1.14` and `or-d1-latest`, `zdr: true`, `concurrency: 4`, and a `budget` section.
- `"$DRY_DIR/stores.py"`, run in two phases; every text is synthetic, and no file of the real
  stores is read:
  - phase `t003` writes the TASK 003 stores of the shapes of TC-E2E-03 of Task 004-11b: the (c)
    label and Horizon score files, the (d) Horizon score file, `windows/d/` and
    `local-data/datasets/wi18-d-ru/`, and `wi18-spike` records of the five engines.
    - The label files of (a) and (b) take the ids and labels of the committed fold table, so
      the fold check passes and the composite run reaches the anchors.
    - It also writes `registry.clef.yaml` (the content of TASK 003-08 step 14), a
      `registry.local.yaml` with one `mlx_local` engine, and an empty `horizon-678a931/`.
  - phase `t004` writes 20 `wi18-composite` records of `cost_usd` 0.01: 12 of R-05 (the four `f`
    datasets × `or-jev-1.14`, `or-clef`, `mlx-d1-2b`) and 8 of R-06 (the four (a) and (b)
    datasets × `or-jev-1.14`, `or-clef`), each in its runs directory.
- `"$DRY_DIR/snapshot/0123abcd/"`: two small files and a symbolic link to a third file outside
  the snapshot.

### Changes in Existing Files

- `docs/PLAN.md`: checkbox and status of 004-12 (PLAN rule 14). No code change.

## Execution Sequence

Steps 3 to 7 run in Bash invocations that start with `source "<DRY_DIR>/env.sh" || exit 1`.
Every `rm` of the dry run runs in such an invocation, after the guard. Steps 1, 8 and 9 run in
invocations that do not source it, so the commit uses the normal `HOME`.

1. **D, ports.** `lsof -nP -iTCP:<port> -sTCP:LISTEN` prints nothing for 8790, 8792 and 8093
   (Local Rule 8).
2. **D, isolation.** D creates `DRY_DIR` with `mkdir` of a new path and writes `env.sh`.
   - Guard check (TC-E2E-03): a copy of `env.sh` with `COMPOSITE_DATA_DIR` outside `DRY_DIR`,
     sourced as above, prints `stop: a path outside DRY_DIR`, exits 1, and runs no later command
     of that invocation.
   - Then, after `env.sh`: `mkdir -p "$HOME" "${PLAYGROUND_DIR:?}/runs"
     "${COMPOSITE_DATA_DIR:?}/runs" "${SPIKE_WORK_DIR:?}/local-data/runs"`.
3. **D, stand-ins and phase `t003`.** D writes the scratch files above. D starts
   `sidecar_fake.py` as a background task (Bash `run_in_background`). D exports (a), (b) and (e)
   and scores them against it, with `--work-dir` on every line:

   ```bash
   cd "${INGUARD_DIR:?}" && for s in a b e; do .venv/bin/python eval/decision-spike/export.py \
     data --source "$s" --work-dir "${SPIKE_WORK_DIR:?}" --sidecar-url http://127.0.0.1:8093 \
     --playground-dir "${PLAYGROUND_DIR:?}" || break; done
   for s in a b e; do .venv/bin/python eval/decision-spike/horizon.py --source "$s" \
     --work-dir "${SPIKE_WORK_DIR:?}" --sidecar-url http://127.0.0.1:8093 || break; done
   .venv/bin/python "${DRY_DIR:?}/stores.py" t003
   ```

4. **D, the commands of Tasks 004-13 and 004-14, in task order.** Each runs verbatim from its
   task file, in zsh, with the expected outcome below. A start command runs as a background
   task. A different outcome is a finding of the task that owns the command; it is fixed there
   before Task 004-13 starts.
   - 004-13 step 1, playground checks: each exits 128 with git's `not a git repository`, since
     the stand-in playground is no checkout.
   - 004-13 step 2, ports: one line, the sidecar stand-in on 8093.
   - 004-13 step 3, `mkdir -p`: exit 0.
   - 004-13 step 4, composite run: `exit=1` at the anchors; the lines match `LINE_RE`; the JSON
     holds `schema` and `anchors` only. `git status --porcelain` shows the JSON as `??`, and D
     deletes it with `rm docs/research/wi-18-composite-and-or.json`.
   - 004-13 step 7, the AC-8.1 check alone, without the commit: no line, exit 1. No task has
     changed the TASK 003 report since the planning commit. A shell error on `P` means the
     `git log` lookup found no planning commit.
   - 004-14 step 1, preconditions: no `stop:` line; `config=1 clef=1 local=yes`; `present`. The
     array check again with `unset SCREENED_CLEF` in that one invocation:
     `stop: SCREENED_CLEF unset`.
   - 004-14 step 2, sidecar: the stand-in takes its place; step 6 checks the command.
   - 004-14 step 3, export and Horizon `f`: exit 0; two `suffix_l1 ... rules=none` lines; four
     `dataset_sha256` lines; `files=4`.
   - 004-14 step 4, cloud start: `DAILY_BUDGET_USD=0.50`, then `stand-in port=8790 budget=0.50
     config=unset data=unset key=unset no_compat=yes`.
   - 004-14 step 5, estimate: exit 0; four `estimate dataset=` lines and `estimate_total`.
   - 004-14 step 5 with `SCREENED_CONFIG=()` in that one invocation: exit 2 with the usage
     error of `run.py`; `calls-8790.log` gains no line.
   - 004-14 step 6, runs: exit 0; `runs=4`.
   - 004-14 step 7: the `kill` line ends the stand-in; `lsof` prints nothing for 8790. The Clef
     start prints `DAILY_BUDGET_USD=0.50` and `config=registry.clef.yaml`.
   - 004-14 step 8: as steps 5 and 6 with `or-clef`; the `kill` line frees 8790 again.
   - 004-14 step 9, local-only start: `stand-in port=8792 budget=unset config=registry.local.yaml
     data=local-data key=empty no_compat=yes`.
   - 004-14 step 10, local run: exit 0; `runs=4`.
   - 004-14 step 11 is Ctrl-C in O's terminals. D stops the stand-ins on 8792 and 8093 with the
     `kill` line of step 7, port changed.
   - 004-14 step 12, spend: `0.50`; `calls-8790.log` gains no line.
5. **D, phase `t004` and the commands of Tasks 004-15 to 004-17.** First
   `.venv/bin/python "${DRY_DIR:?}/stores.py" t004`. Then:
   - 004-15 step 1: no `stop:` line; `cloud=2`; the port command prints nothing.
   - 004-15 step 2, host and load: three host lines, the `uptime` line and five process lines
     with no directory part.
   - 004-15 step 3, registry, first with an `sk-or-` value added to the synthetic `config.yaml`:
     `stop: a key-like value` and no `-rw-------` line. Then
     `ls "${SPIKE_WORK_DIR:?}/registry.composite.yaml" 2>/dev/null; echo "exit=$?"` prints
     `exit=1`: no registry. Then with the value removed: `engines=or-jev-1.14,or-clef` and
     `-rw-------`; each entry has `concurrency: 1`.
   - 004-15 step 4, copies: four `FAILED` lines, because each export drew a new nonce; `shasum`
     exits 1; `ls` lists the four names and no other.
   - 004-15 step 5, sidecar: D starts the sidecar stand-in again.
   - 004-15 step 6, R-06 start: `DAILY_BUDGET_USD=0.30`, then `config=registry.composite.yaml
     data=composite-data`.
   - 004-15 step 7, estimate: exit 0 for `a` and `b`.
   - 004-15 step 8 with `E=or-jev-1.14`: `load_record` before and after; exit 0; `runs=2`
     twice.
   - 004-15 step 9: the `kill` line frees 8790.
   - 004-15 step 10, timing: `exit=0` for `a` and `b`; `timed` and `timing_sha256` lines; every
     line of `timing.py` matches `LINE_RE`.
   - 004-15 step 11: the `kill` line frees 8093; the port command prints nothing.
   - 004-15 step 12, spend: `0.30`.
   - 004-16 step 1, digest, with `MLX_SNAPSHOT_DIR` set to the scratch snapshot: `0123abcd`,
     then three digest lines in name order, each name starting with `./`.
   - 004-16 step 2: the port command prints nothing; then as 004-13 step 4, and D deletes the
     JSON again.
   - 004-16 step 3, checks, with `C` set to the AC-1.1 commit: the first line prints; no
     `before C` line; the author time prints; the diff of `docs/TASK.md` is empty. The greps
     name the two report files as missing, because Task 004-13 writes them. The `$HOME` grep
     reads the dry-run home here; X's `env.sh` keeps the real one.
   - 004-17 step 4, retention: the two `rm` lines remove the synthetic `windows/d` and
     `local-data/datasets/wi18-d-ru` under `DRY_DIR`; a second run prints `no matches found`
     for the second line.
6. **D, parser and source checks.** These cover the commands that the stand-ins replace:
   - the sidecar command of Task 004-14 step 2: `.venv/bin/python -m inguard.sidecar --help`
     lists `--model-dir`, `--host` and `--port`. The flags equal TASK 003-08 step 4, which ran.
   - the fallback of Task 004-14 step 1: `export.py registry --help` and
     `export.py horizon-files --help` list the flags of TASK 003-08 step 3, which ran.
   - each playground start of Tasks 004-14 and 004-15: its environment names and flags equal
     TASK 003-08 steps 6, 9 and 15, which ran. With the real playground path from X, D finds
     `APP_PORT`, `DAILY_BUDGET_USD`, `CONFIG_PATH` and `DATA_DIR` as the fields `app_port`,
     `daily_budget_usd`, `config_path` and `data_dir` of `app/settings.py` (pydantic-settings
     reads the environment names case-insensitively), and `--no-compat` in `app/__main__.py`,
     with `grep -rni` (dry run of this task, F-1).
7. **D, stand-ins stopped.** The `kill` line of Task 004-14 step 7 for each port that still
   listens. `DRY_DIR` stays in the session scratchpad; it holds synthetic files only.
8. **D, regression.** The ports are free; `git status --porcelain` lists no file of this task
   except `docs/PLAN.md`. Then the steps of PLAN rule 5.
9. **D, close.** The PLAN checkbox and `status: done`, then `plan_gantt.py --write`. The key
   search of PLAN rule 13, then the commit.
10. **X, authorization.** X asks the operator once for the push and the draft pull request
    (PLAN rule 6). After the authorization, X pushes and opens the draft pull request. Task
    004-13 waits for the CI run of that head to pass.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** every command of steps 4 and 5 gives its expected outcome.
2. **TC-E2E-02:** no line printed by a dry-run command holds `DRY_DIR` or the real home path,
   except the error text of the shell, git or grep.
3. **TC-E2E-03 (isolation):** the guard check of step 2 stops its invocation before any later
   command.

### Unit Tests

None: no code changes.

### Regression Tests

- The steps of PLAN rule 5, after the stand-ins stop.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.7: every O command of Tasks 004-13 to 004-17 ran once on synthetic data, or its flags
  were checked against the parser or a TASK 003 command that ran. The X commands did the same.
- [x] Each outcome of steps 4 and 5 holds; a different one was fixed in the task that owns it.
- [x] Every dry-run invocation sourced `env.sh`, and the guard check of step 2 held.
- [x] No file of `DRY_DIR` is committed.
- [x] Full regression passes with the ports free.
- [x] AC-9.6: the CI run of the head after the push passes before Task 004-13 starts.

## Hand-back Evidence

- The observed outcome of each command of steps 4 and 5, and the output of step 6.
- The CI run id of the head after the push, with its job results.

## Notes

`[OPERATIONS]`. The isolation of `env.sh` answers plan review round 1, MAJOR-1. Without it, a
dry-run command could write into the real spike work directory. The retention lines of Task
004-17 could then delete the real (d) copies before the report commit.
