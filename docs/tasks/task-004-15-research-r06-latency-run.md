# Task 004-15: R-06 Runs — Composite Registry and Data, Paired Timing, Load Record

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (step 6, alternative A4).
- UC-3: Operator measures latency and cost per window on the local host (main scenario,
  alternatives A1 to A5).
- RTM: R-06, R-07, R-09.
- Acceptance criteria: AC-6.1, AC-6.2 (runs), AC-6.5, AC-6.6, AC-6.8, AC-7.2 (repeat scores),
  AC-9.1 to AC-9.4.

<!-- contract:goal -->

## Task Goal

Run the four datasets of (a) and (b) through each screened cloud engine, one engine at a time,
from a playground process of its own. Time the same 223 windows on the local Horizon sidecar.
Record the host and the host load before and after each run.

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

The roles follow TASK UC-3, AD-15 and AD-18 rule 7 (PLAN rule 10). O starts the sidecar and
reads the host load. X builds the registry and the data directory, starts and stops the R-06
process, runs `run.py` and `timing.py`, and stops the sidecar (UC-3 step 6). The data directory
of the R-06 process holds the four datasets of (a) and (b) and no other; a (d) dataset never
enters it (AC-6.6).

<!-- contract:changes -->

## Changes Description

No repository change except the PLAN checkbox. The spike work directory gains
`registry.composite.yaml`, `composite-data/` and `timing/`.

## Execution Sequence

X runs each X step in a Bash invocation that first sources its `env.sh` (PLAN rule 11). O runs
each O step in a terminal with the variables of PLAN rule 11. Task 004-15 runs only when
`SCREENED_CLOUD` is set and not empty (step 1, UC-1 A2). The code blocks with a heredoc start at
column 0, so the terminator and the Python lines keep their column when copied.

O defines `load_record` in the terminal that records the load:

```bash
load_record() {
  uptime
  ps -Ao pcpu=,comm= -r | head -n 5 | sed -E 's#^( *[0-9.]+ ).*/#\1#'
}
```

1. **X, preconditions.**
   - Task 004-14 is `done`; the command of Task 004-13 step 2 prints nothing.
   - The array check of Task 004-14 step 1, then:

     ```bash
     echo "cloud=${#SCREENED_CLOUD[@]}"
     ```

     A `stop:` line stops the task until X rebuilds `env.sh` (PLAN rule 11). `cloud=0` is an
     empty array: no screened cloud engine, and the task does not run (UC-1 A2).
2. **O-1, host and load (AC-6.1, Local Rule 7, its load step only).** Terminal C:

   ```bash
   sw_vers -productVersion; sysctl -n hw.model machdep.cpu.brand_string
   load_record
   ```

   O stops heavy processes it sees and passes on the lines. The report states them.
3. **X, registry (AD-18 rule 7).** The heredoc copies each screened entry from `config.yaml` of
   the playground or from `registry.clef.yaml`. It requires `kind: openrouter_decisions` and
   `zdr: true`, sets `concurrency: 1`, keeps the other sections of `config.yaml`, refuses a
   key-like value, and writes mode `0600`. It prints engine ids only:

```bash
cd "${INGUARD_DIR:?}" && .venv/bin/python -I - "${PLAYGROUND_DIR:?}/config.yaml" \
  "${SPIKE_WORK_DIR:?}/registry.clef.yaml" "${SPIKE_WORK_DIR:?}/registry.composite.yaml" \
  "${SCREENED_CLOUD[@]}" <<'PY'
import os, sys, yaml
cfg_path, clef_path, out_path, *want = sys.argv[1:]
cfg = yaml.safe_load(open(cfg_path, encoding="utf-8"))
clef = yaml.safe_load(open(clef_path, encoding="utf-8"))
pool = {}
for src in (cfg, clef):
    for e in src.get("engines") or []:
        pool.setdefault(e.get("id"), []).append(e)
if not want:
    sys.exit("stop: no screened cloud engine")
engines = []
for eid in want:
    found = pool.get(eid, [])
    if len(found) != 1:
        sys.exit(f"stop: {eid} found {len(found)} times")
    e = dict(found[0])
    if e.get("kind") != "openrouter_decisions" or e.get("zdr") is not True:
        sys.exit(f"stop: {eid} is not openrouter_decisions with zdr: true")
    e["concurrency"] = 1
    engines.append(e)
doc = {k: v for k, v in cfg.items() if k != "engines"}
doc["engines"] = engines
text = yaml.safe_dump(doc, allow_unicode=True, sort_keys=False)
if "sk-or-" in text:
    sys.exit("stop: a key-like value")
fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
os.fchmod(fd, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as fh:
    fh.write(text)
print("engines=" + ",".join(e["id"] for e in engines))
PY
ls -l "${SPIKE_WORK_DIR:?}/registry.composite.yaml" 2>/dev/null | cut -c1-10
```

   Expected: `engines=` with the screened ids, then `-rw-------`. After a `stop:` line the `ls`
   line prints nothing; its error text would name the work directory.
4. **X, data directory (AD-18 rule 7).** Byte copies of the four datasets, then the sha256 check
   against report section 6 of TASK 003 (AC-6.5):

```bash
mkdir -p "${COMPOSITE_DATA_DIR:?}/datasets" "${COMPOSITE_DATA_DIR:?}/runs"
for n in wi18-a-ru wi18-a-en wi18-b-ru wi18-b-en; do
  mkdir -p "${COMPOSITE_DATA_DIR:?}/datasets/$n" && cp -p \
    "${PLAYGROUND_DIR:?}/datasets/$n/items.jsonl" \
    "${PLAYGROUND_DIR:?}/datasets/$n/dataset.yaml" \
    "${COMPOSITE_DATA_DIR:?}/datasets/$n/" || break
done
cd "${COMPOSITE_DATA_DIR:?}/datasets" && shasum -a 256 -c <<'EOF'
0c8e106aa244202356e05a45dc83ab08ef8353f05eee5f14f35bc02f068baf68  wi18-a-ru/items.jsonl
e1d5dc00765d5798abbc5b7af74fee1634126c8bc34db20496fecd3c49ba438b  wi18-a-en/items.jsonl
f381312640ca81f945408d819ac09c8517a56ec19d5e7cb117e11c5eafb4c942  wi18-b-ru/items.jsonl
90220ccb43f0e2cb35f5e3c9c75fb58b009dfad18d80b9eea09a9cb46115f0b7  wi18-b-en/items.jsonl
EOF
ls "${COMPOSITE_DATA_DIR:?}/datasets"
```

   Expected: four `OK` lines, and `ls` lists the four names and no other. A `FAILED` line stops
   the task; the report records both values (UC-3 A2).
5. **O-2, sidecar.** Terminal A, left running until step 11: the command of Task 004-14 step 2.
   Its start checks the digests of TASK 002 D-7 (UC-3 A2). O tells X when it runs; X checks that
   `lsof -nP -iTCP:8093 -sTCP:LISTEN` prints one line.
6. **X, the R-06 start (AD-15, AD-18 rule 7).** In the background (Bash `run_in_background`):

   ```bash
   B="$("${INGUARD_DIR:?}/.venv/bin/python" "${INGUARD_DIR:?}/eval/decision-spike/run.py" \
     --print-budget "${RUNS_ARGS[@]}" --unrecorded-usd "${UNRECORDED_USD:?}")" \
     && echo "DAILY_BUDGET_USD=$B" && cd "${PLAYGROUND_DIR:?}" \
     && env APP_PORT=8790 CONFIG_PATH="${SPIKE_WORK_DIR:?}/registry.composite.yaml" \
     DATA_DIR="${COMPOSITE_DATA_DIR:?}" DAILY_BUDGET_USD="$B" .venv/bin/python -m app --no-compat
   ```

7. **X, estimate.**

   ```bash
   ENGINE_ARGS=(); for e in "${SCREENED_CLOUD[@]}"; do ENGINE_ARGS+=(--engine "$e"); done
   cd "${INGUARD_DIR:?}" && for s in a b; do .venv/bin/python eval/decision-spike/run.py \
     --source "$s" "${ENGINE_ARGS[@]}" --api http://127.0.0.1:8790 "${RUNS_ARGS[@]}" \
     --unrecorded-usd "${UNRECORDED_USD:?}" --estimate-only || break; done
   ```

   X checks that the recorded spend plus the summed estimate is below 0.60 USD. Otherwise X names
   the engines that fit, in screen order, and the rest stay unmeasured (UC-1 A3).
8. **Runs, one engine at a time.** For each engine of `SCREENED_CLOUD`, in order:
   - **O-3, load before.** O runs `load_record` and passes on the lines. X labels them
     `load before <engine>`.
   - **X, run.** With `E` set to the engine id in the same invocation:

     ```bash
     cd "${INGUARD_DIR:?}" && for s in a b; do .venv/bin/python eval/decision-spike/run.py \
       --source "$s" --engine "${E:?}" --api http://127.0.0.1:8790 "${RUNS_ARGS[@]}" \
       --unrecorded-usd "${UNRECORDED_USD:?}" || break; done
     ```

   - **O-4, load after.** As O-3; X labels the lines `load after <engine>`.
   - A stop ends the step. The charge rule of Task 004-14 step 6 applies (AC-9.3).
   - With the load high, O stops heavy processes and, if O agrees, X repeats the engine once (UC-3
     A5). The repeat reruns its four datasets, and its records supersede the first (AD-18 rule 5).
9. **X, stop the R-06 process.** No playground run is then active (AD-18 rule 7):

   ```bash
   kill $(lsof -t -iTCP:8790 -sTCP:LISTEN)
   ```

   `lsof -nP -iTCP:8790 -sTCP:LISTEN` then prints nothing.
10. **Horizon timing.**
    - **O-5, load before.** O runs `load_record`; X labels the lines `load before timing`.
    - **X, timing.**

      ```bash
      cd "${INGUARD_DIR:?}" && for s in a b; do .venv/bin/python eval/decision-spike/timing.py \
        --source "$s" --work-dir "${SPIKE_WORK_DIR:?}" --sidecar-url http://127.0.0.1:8093; \
        echo "exit=$?"; done
      ```

      Exit 1 marks an unanswered window; the run does not retry (UC-3 A1).
    - **O-6, load after (UC-3 step 6).** As O-5; X labels the lines `load after timing`.
11. **X, stop the sidecar (UC-3 step 6).**

    ```bash
    kill $(lsof -t -iTCP:8093 -sTCP:LISTEN)
    ```

    The command of Task 004-13 step 2 then prints nothing. O sees the sidecar end in terminal A.
12. **X, spend.** The command of Task 004-14 step 12. O-7: O reads the OpenRouter activity for
    charges without a run record, as in Task 004-14 step 13 (AC-9.3).
13. **X, regression and close.** The steps of PLAN rule 5, with the ports free. Then the PLAN
    checkbox and `status: done`, then `plan_gantt.py --write`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (data directory, AC-6.5, AC-6.6):** four `OK` lines; `ls` lists four names.
2. **TC-E2E-02 (registry):** `engines=` names `SCREENED_CLOUD`; mode `-rw-------`.
3. **TC-E2E-03 (runs, AC-6.8):** each engine prints `runs=2` for each of `--source a` and
   `--source b`, and an `engine=<id>:openrouter_decisions` line per run.
4. **TC-E2E-04 (timing, AC-6.2):** `timing.py` prints `files=2` for each source, and the `timed`
   counts sum to at most 223.
5. **TC-E2E-05 (host and load, AC-6.1):** the host lines, and a load record before and after
   each engine and the timing, with no directory part in a process name.

### Unit Tests

None: no code changes.

### Regression Tests

- The steps of PLAN rule 5 after step 12, with the ports free (AC-9.4).

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-6.1: the host and the load records are in the hand-back for the report.
- [ ] AC-6.2: one engine at a time with `concurrency: 1`; the timing ran while no playground run
  was active.
- [ ] AC-6.5, AC-6.6: the copies match report section 6; the R-06 data directory holds the four
  datasets only.
- [ ] AC-6.8: the R-06 records went to `composite-data/runs/` with the tag `wi18-composite`.
- [ ] AC-9.2, AC-9.3: the start took `DAILY_BUDGET_USD` from `--print-budget`; unrecorded charges
  are in `UNRECORDED_USD`.
- [ ] AC-9.4: no regression overlapped a run.

## Hand-back Evidence

- The printed lines of each X step, with the step number.
- The host lines and the labelled load records.
- The value of `DAILY_BUDGET_USD`, the estimates and the value of step 12.
- Each statement of O on charges without a run record (steps 8 and 12), as in Task 004-14: the
  amount and the run of each charge, or `none`. Then the resulting `UNRECORDED_USD`.

## Notes

`[RESEARCH]`. `mlx-d1-2b` runs no R-06 (TASK D-6).

- Reading: the registry heredoc is the plan's form of "copied from `config.yaml` or
  `registry.clef.yaml`" (AD-18 rule 7, PLAN rule 16).
- Reading: X stops the sidecar, which runs in O's terminal, with `kill` on the process that
  listens on 8093. TASK UC-3 step 6 names X for the stop (PLAN rule 16).
