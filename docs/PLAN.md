# Development Plan: TASK 004 — Decision-model composite beside Horizon, AND and OR modes

- **Task ID:** 004 (`decision-composite-and-or`). Base revision `2124479`.
- **Specification:** [TASK.md](TASK.md), reviewed in
  [task-004-review.md](reviews/task-004-review.md).
- **Architecture:** [ARCHITECTURE.md](ARCHITECTURE.md), Index Mode, reviewed in
  [architecture-004-review.md](reviews/architecture-004-review.md) (gate passed):
  - AD-15, the AD-16 status line and AD-18:
    [architecture-decisions.md](architectures/architecture-decisions.md);
  - Decision-Model Spike Harness: [system-architecture.md](architectures/system-architecture.md)
    §3.3;
  - spike data: [security.md](architectures/security.md) §7.2;
  - research tooling: [technology-stack.md](architectures/technology-stack.md) §6.5.
- **Plan review:** [plan-004-review.md](reviews/plan-004-review.md).
- **Branch:** `task-004-decision-composite-and-or`, one pull request into `main`.
- **Format reference:**
  [plan-003-redos-residuals-decision-spike.md](plans/plan-003-redos-residuals-decision-spike.md).
- **Size:** 20 tasks, 63 estimate hours. Every RTM row R-01 to R-10 has a task. Tasks 004-07a,
  004-07b, 004-11a and 004-11b carry a letter suffix, so no other task is renumbered (precedent
  `002-27a`, `002-27b`).

## Planning Rules

1. **Commit order of AC-1.1 (TASK D-3, AD-18 modes bullet).**
   - **The planning commit.** X makes it after the plan review approves this plan and before
     Task 004-01 starts. It holds:
     - the TASK 003 archive: `docs/TASK.md` and `docs/PLAN.md` of TASK 003 renamed into
       `docs/tasks/` and `docs/plans/`, with the link fixes staged in `docs/ARCHITECTURE.md`,
       `docs/research/wi-18-decision-model-spike.md` and `docs/reviews/plan-003-review.md`;
     - `docs/TASK.md` of TASK 004 and `docs/reviews/task-004-review.md`;
     - the architecture delta: `docs/ARCHITECTURE.md`, the four changed files of
       `docs/architectures/`, and `docs/reviews/architecture-004-review.md`;
     - this plan, every `docs/tasks/task-004-*.md` file and `docs/reviews/plan-004-review.md`.
   - Before it: the key search of rule 13. Commit message:
     `docs(task-004): TASK, architecture delta and plan of TASK 004`.
   - `docs/TASK.md` with the criterion is therefore in the tree of every later commit.
   - Task 004-01 makes the AC-1.1 commit. It holds the fold procedure of AC-2.4 in
     `analyze.py`, the `--folds-out` mode, the AD-18 parser change, test T-10, the committed fold
     table `docs/research/wi-18-composite-folds.json` and the second suffixes of TASK D-13.
   - `--composite` is the first composite code. Task 004-02 adds it, after the AC-1.1 commit.
   - No run record of this task predates the AC-1.1 commit. The first record comes from Task
     004-14.
   - After the AC-1.1 commit, `docs/TASK.md` changes in §4 only. Any other change goes to the
     operator first, and the report names it.
2. **Stub-first and `tdd-strict`.**
   - New interfaces get a stub task with stub tests before their logic: `--composite` and its
     functions (Task 004-02); `timing.py`, source key `f` and the list form of the spend sum
     (Task 004-03).
   - A stub task carries no infrastructure, no performance budget and no hardening.
   - A change to an existing function follows `tdd-strict`: the first commit of the task holds
     the failing tests (Tasks 004-01, 004-04, 004-05, 004-06).
   - A logic task that replaces stubs also commits its tests first (Tasks 004-07a to 004-11b).
   - A red commit adds new tests only. Before it, D runs the new tests once without markers.
     - A test that fails gets
       `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: ...")`. The green commit
       removes the marker with the code.
     - A test that passes carries no marker. It is a pin test, and the hand-back lists it.
   - Known pin tests: TC-E2E-02 and TC-UNIT-03 of Task 004-01; TC-E2E-03 and TC-UNIT-05 of Task
     004-05; AT-8 of Task 004-06; the `--source d` function of AT-4 in Task 004-09.

   **Why.** A strict `xfail` fails the suite when its test passes. A test that passes before the
   change therefore carries no marker. Every commit of the branch then passes the suite, as rule
   3 requires.
3. **Same-commit test changes (AD-18 rule 11, TASK AC-9.2).** An edit of an existing pin lands
   in the commit of the code it pins. Every commit leaves the suite green.

   Pin edits in `python/tests/test_decision_spike.py`, by task and commit:
   - Task 004-01, the AC-1.1 commit: the key set of `test_stub_06_questions_file` gains
     `suffixes_b`.
   - Task 004-02, the stub commit: `COUNT_NAMES` gains `variants`; `LINE_RE` accepts
     `variants=`.
   - Task 004-03, the stub commit:
     - `SCRIPTS` gains `timing`, for `test_stub_01` and
       `test_r2_every_script_enters_through_script_main`;
     - the key set of `test_stub_05_layout` gains `timing`, `composite_data` and
       `registry_composite`;
     - the `SHA256_NAMES` pin of `test_stub_04_dprint` gains `timing_sha256`;
     - `LINE_RE` accepts `timed=` and `timing_sha256=`;
     - `rn.recorded_spend(runs)` becomes `rn.recorded_spend([runs])` in
       `test_m3_unreadable_record_is_a_stop` and `test_m3_negative_cost_is_a_stop`.
   - Task 004-04, the green commit: the pins of 1.0 and `wi18-spike` for `run.py` in
     `test_unit_08_*`, `test_m1_*`, `test_m2_*` and `test_m3_*`.
   - Task 004-06: `load_runs([runs])` in `test_unit_10_loaders` stays valid, because the tag
     parameter of `_read_runs` has a default.

   Stub tests, by task. A green commit retires or narrows the stub assertions on what it
   implements, in the same commit. Tasks 003-06 and 003-07 did so with TC-STUB-03 of Task 003-02:
   `python/tests/test_decision_spike.py:3` `TC-STUB-03, the exit 3 of a valid stub call, is gone`.
   The green-commit step of each task names them:
   - Task 004-04: TC-STUB-03 and TC-STUB-04 of Task 004-03 retire. T-12, TC-E2E-02 and
     TC-UNIT-03 of Task 004-04 cover the sum over one and two directories.
   - Task 004-05: TC-STUB-05 of Task 004-03 retires.
   - Task 004-09: TC-STUB-02 of Task 004-03 retires.
   - Tasks 004-06, 004-07a, 004-07b, 004-08, 004-10 and 004-11a: TC-STUB-03 of Task 004-02 drops
     the functions that the task implements.
   - Task 004-11a: TC-STUB-02 of Task 004-02 retires. A valid call now stops at the fold check,
     before it reaches a stub.
   - Task 004-11b: TC-STUB-03 of Task 004-02 retires with its last function, `build_composite`.
   - The other stub tests stay as they are: TC-STUB-01, 04, 05 and 06 of Task 004-02, and
     TC-STUB-01, 06 and 07 of Task 004-03.

4. **Chains and merge order on shared files.** Amended on 2026-12-07 at the operator's request
   ("если есть возможность параллельно запускать несколько разработчиков по параллельным задачам,
   то сделай"). Task 004-01 runs alone in the main checkout. After it is `done`, two chains run at
   the same time, each in a worktree of its own on a branch of its own (Local Rule 1):

   | Chain | Tasks, in this order | Branch |
   | --- | --- | --- |
   | A | 004-02, 004-07a, 004-07b, 004-08, 004-10, 004-11a, 004-11b | `task-004-chain-a` |
   | B | 004-03, 004-04, 004-06, 004-05, 004-09 | `task-004-chain-b` |

   - Worktrees: `../injection-guard-chain-a` and `../injection-guard-chain-b`, beside the main
     checkout.

   - Both branches start at the head of `task-004-decision-composite-and-or` after Task 004-01.
   - Inside a chain, tasks run one at a time. A task starts on the head that the previous task of
     its chain left, and recomputes its pins from its own run.
   - Amended on 2026-12-08: when the next task of a chain waits for a dependency that sits on the
     other chain and is not yet approved, X starts the next task of the same chain whose
     dependencies the chain branch holds, and records the swap in this table. Chain B runs 004-04
     before 004-06: 004-06 needs 004-02 (in review), 004-04 needs only 004-03, and the two tasks
     change different files (`run.py`, `_spike.py` against `analyze.py`).
   - A task starts only when its chain branch holds every dependency of the schedule block. Before
     it, X merges the task branch into the chain branch when a dependency sits on the other chain:
     004-06 needs 004-02; 004-10 needs 004-06; 004-11b needs 004-05.
   - X merges a chain branch into the task branch in the main checkout after each approved task of
     that chain: `git merge --no-ff`. No rebase, amend or squash (rule 6). X resolves a conflict in
     the merge commit by keeping the additions of both sides, then runs rule 5 on the merged head.
   - No developer works in the main checkout while the chains run. X makes the merges, the status
     commits of rule 14 and the regression of rule 5 there.
   - Task 004-12 and every later task run in the main checkout, after both chains are merged. X
     then removes both worktrees and deletes both chain branches.
   - Port lock (Local Rule 8): every run that loads `python/tests/test_decision_spike.py` (the
     full pytest, that file alone, a mutant run) runs under the wrapper `spike-lock.sh` of X's
     session scratchpad. It serialises the binds of 8790, 8792 and 8093 across the chains and
     their reviews, and stops when another process listens on one of them.
     - One lock call wraps one pytest invocation. A mutant batch takes the lock once per
       mutant, never once for the batch.
     - No other test file binds those ports. The full Python suite runs through `py-suite.sh`
       of the same scratchpad: every other test file without the lock, the spike file under it.
     - The wrapper appends each wait and hold time to `spike-lock.log` of the same scratchpad.
   - In a worktree, D and the reviewer run `$INGUARD_DIR/.venv/bin/python` and the Python suite,
     with `PYTHONPATH` set to the absolute `python/` directory of the worktree. The editable
     install of `inguard` points at the main checkout; without the variable,
     `test_get_resource_dir_resolves_repo_directories[schemas]` and `[assets]` of
     `python/tests/test_scaffold.py` fail in a worktree.
   - The worktree has no `node_modules`; TS and parity run on the merged head in the main
     checkout. TASK 004 changes no file under `ts/` or `corpus/`.
   - Every commit of a chain branch passes the Python suite in its worktree. Each merge commit
     passes rule 5.

   Shared files, by task:
   - `eval/decision-spike/analyze.py`: Tasks 004-01, 004-02, 004-06, 004-07a, 004-07b, 004-08,
     004-10, 004-11a, 004-11b.
   - `eval/decision-spike/_spike.py`: Tasks 004-02, 004-03, 004-04. `run.py`: Tasks 004-03, 004-04.
   - `eval/decision-spike/export.py`: Tasks 004-03, 004-05. `questions.json`: Task 004-01.
   - `eval/decision-spike/timing.py`: Tasks 004-03, 004-09.
   - `python/tests/test_decision_spike.py`: Tasks 004-01 to 004-11b.
   - `eval/.AGENTS.md`, `python/tests/.AGENTS.md`: Tasks 004-01 to 004-11b and 004-18.
   - `docs/research/wi-18-composite-and-or.md` and `.json`: Tasks 004-13, 004-16, 004-17.
   - `docs/TASK.md` §4: Task 004-17. `docs/PLAN.md` schedule block: every task (rule 14).

   The chart shows the dependencies. Inside each chain, the execution order is the chain order of
   the table above.
5. **Local regression (Local Rule 8, TASK AC-9.4).** Every task ends with these steps:
   - the ports 8790, 8792 and 8093 are free: `lsof -nP -iTCP:<port> -sTCP:LISTEN` prints no
     listener line for each. A warning of `lsof` on stderr, as about an unreadable mount, is no
     listener;
   - `npm run build && CI=true npm test`;
   - `.venv/bin/python -m pytest python/tests`;
   - `node scripts/run-parity.mjs`.

   Baseline, 2026-12-07: TS 701 tests, 700 passed, 1 skipped, 0 failed; pytest 1430 passed,
   5 skipped; parity 15 corpus files, 1658 compared, 0 diffs. The regression never overlaps a
   run of Tasks 004-14 or 004-15. While the playground or the sidecar runs, it waits.
6. **CI and git (Local Rule 4, TASK AC-9.6).**
   - Push and the draft pull request wait for the operator's authorization. The orchestrator
     asks once, when Task 004-12 is done. Until then every task commits on the branch only.
   - After the authorization, the orchestrator pushes the branch and opens the draft pull
     request into `main`. The `opened` event starts the run of the head.
   - Task 004-13 starts after that run passes. The pytest job runs T-10 on Python 3.12 and
     3.14 before any money is spent (AD-18 rule 1, interpreter neighbour rule).
   - Until the first push, no commit on the branch is rewritten: no rebase, amend or squash.
   - `ci.yml` cancels an in-progress `pull_request` run on a new push. A push waits until the
     run that a record names as evidence completes. A cancelled run is re-run, and the hand-back
     records the id of the completed run.
7. **Host limits.** Python packages go into the project `.venv` only. The playground runs from
   its own `.venv`. No system tool is installed. No version change and no CHANGELOG entry
   (OQ-9, AC-10.3). No change to `ts/` or `python/inguard/`.
8. **Privacy and safety (TASK §2.3, AC-9.1, AC-9.7, AC-9.8; AD-15).** Every task file states
   these constraints in full:
   - No agent opens a source (d) file, a runs directory, playground `runs/`, or any whip-insight
     file, and no agent runs a (d) step.
   - Records are reached only through `analyze.py` (print rule,
     `script_main(main, always_d=True)`) and the spend sum of `run.py`.
   - X reads no console or log output of the Horizon sidecar or of the local-only process.
   - X writes the spike work directory only through the harness scripts and the commands of the
     task files. It opens no (d) file there.
   - The OpenRouter key never enters the repository, a report, a JSON or an agent message.
   - No test reads the spike work directory; tests use a temporary directory.
   - No script accepts a non-loopback URL.
   - The playground at `4f88868` stays unchanged unless the operator approves a change first.
9. **Spend and playground (TASK D-7, AC-9.2, AC-9.3).**
   - The spend limit is 0.60 USD over the records of tag `wi18-composite`. The 0.297572 USD of
     TASK 003 does not count.
   - Every gate and every `--print-budget` names the three runs directories through `RUNS_ARGS`
     (rule 11).
   - Each start of a cloud process sets `DAILY_BUDGET_USD` from `--print-budget`.
   - A charge without a run record is read from OpenRouter by the operator. It enters both
     controls through `UNRECORDED_USD`.
   - Cloud runs use sources (a), (b) and `f` only, with ZDR on. No cloud engine runs on (d).
   - Files in the playground's git-ignored `datasets/` and `runs/` are not a change (TASK 003
     §2.4).
10. **Roles (TASK UC-1, UC-3, §2.2, §2.3; AD-15; AD-18 rule 7; Local Rule 3).** The split follows
    TASK 003-08, steps 1 to 18.
    - **O** is the operator, in their own terminal. **X** is the orchestrator. **D** is the
      developer subagent of a task. D runs no command on the real stores or processes.
    - **X runs:**
      - the fold-table command of Task 004-01;
      - `export.py registry` and `export.py horizon-files` when a TASK 003 file is missing;
      - `export.py data --source f` and `horizon.py --source f`;
      - each start of the cloud process, in the background, with `DAILY_BUDGET_USD` from
        `--print-budget`: the R-05 starts with the default data directory, and the R-06 start
        with `--no-compat`, `CONFIG_PATH` and the `DATA_DIR` of `composite-data/`;
      - the `--estimate-only` and cloud runs of `run.py`, and `run.py --print-budget`;
      - the local R-05 run of `f` through `run.py` against the local-only process on 8792;
      - the R-06 registry and the `composite-data/` copies with their sha256 check;
      - `timing.py`, and both composite runs of `analyze.py`;
      - the stop of the cloud process; after R-06, the stop of the sidecar (UC-3 step 6);
      - the report and every commit of Tasks 004-13 to 004-17.
    - **O runs:**
      - the variables (O-1 of Task 004-01): O gives X the paths of rule 11;
      - the Horizon sidecar, in a terminal, as TASK 003-08 O-2;
      - the local-only process, in a terminal, as TASK 003-08 O-3, because its `DATA_DIR` holds
        the (d) datasets; after R-05, the stop of both, as TASK 003-08 step 11;
      - the host record, and the host load before and after each R-06 run (Local Rule 7, its
        load step only);
      - every (d) step, and the reading of OpenRouter charges without a run record (AC-9.3);
      - the weights digest of `mlx-d1-2b`, which reads a home path outside the repository;
      - the retention `rm` lines of Task 004-17.
    - O passes on only the lines that its commands print.
    - Task 004-12 runs every X and O command of Tasks 004-13 to 004-17 once on synthetic data, or
      checks each flag against the parser or the TASK 003 command that ran (AC-6.7). Task 004-01
      does the same for its own X command.
    - `run.py --engine` takes one value per occurrence (`action="append"`). Several engines
      repeat the flag.
11. **Paths and shell variables.** No committed document holds an absolute home path. Commands
    name outside directories through shell variables:

    ```bash
    export INGUARD_DIR="<path of the injection-guard checkout>"
    export PLAYGROUND_DIR="<path of the decision-models-playground checkout>"
    export SPIKE_WORK_DIR="$HOME/.local/share/inguard-wi18-spike"
    export COMPOSITE_DATA_DIR="$SPIKE_WORK_DIR/composite-data"
    RUNS_ARGS=(
      --runs-dir "${PLAYGROUND_DIR:?}/runs"
      --runs-dir "${COMPOSITE_DATA_DIR:?}/runs"
      --runs-dir "${SPIKE_WORK_DIR:?}/local-data/runs"
    )
    UNRECORDED_USD=0
    ```

    - `RUNS_ARGS` is one shell array for the three runs directories of AD-18 rule 11: R-05
      cloud, R-06 and R-05 local. zsh and bash expand `"${RUNS_ARGS[@]}"` alike.
    - O pastes the block into each terminal that runs an O step, and gives X the three paths
      (O-1 of Task 004-01, as TASK 003-08 step 2).
    - X keeps the block in `env.sh` in its session scratchpad, outside both checkouts. Its shell
      state does not persist between tool calls, so each X command runs in a Bash invocation that
      first sources `env.sh`.
    - X adds to `env.sh` the arrays of the screened engines (Task 004-13 step 6) and each new
      value of `UNRECORDED_USD`. O sets `MLX_SNAPSHOT_DIR` in Task 004-16.
    - When `env.sh` is gone, X rebuilds it:
      - the paths: X asks O for them again;
      - the `SCREENED_*` arrays: from `screen` of the JSON that the draft commit of Task 004-13
        holds (`git show <draft commit>:docs/research/wi-18-composite-and-or.json`), by the rule
        of its step 6;
      - `UNRECORDED_USD`: the sum of the charges that O named (AC-9.3). The hand-backs of Tasks
        004-14 and 004-15 list each charge with its amount and run. A running task takes them
        from the evidence it has collected so far.
    - Step 1 of Tasks 004-14 and 004-15 checks that the arrays are set. An unset array stops the
      task. An empty one means no screened engine of its group (UC-1 A2).
    - The dry run of Task 004-12 uses its own `env.sh` under a scratch `HOME`.
12. **Mutants (Local Rules 2 and 9, TASK AC-2.8, AC-9.5).**
    - Each code task lists its mutants. The review runs them and records, per mutant, the ids
      of the failing tests, not only their count.
    - Mutants of a loopback or URL check in `run.py`, `_spike.py` or `timing.py` run under the
      in-process egress guard `net_guard` of `python/tests/test_decision_spike.py`. It raises
      before any socket call. Tests that pass a non-loopback URL run in-process under it.
      Subprocess tests pass loopback URLs only.
13. **Key search before each commit (TASK AC-9.8).** Before each commit of this task:

    ```bash
    git diff --cached | grep -nE 'sk-or-[a-z0-9]+-[0-9a-f]{16}'
    ```

    It prints nothing and exits 1. The pattern does not match its own text. Task 004-16 also
    runs it on the report and its JSON.
14. **Decision ids and schedule (Local Rules 5 and 6).**
    - A task file names a decision it will record as "the next free D-number of TASK §4". The
      executor takes the number when it writes the entry.
    - A commit that changes a task checkbox here also sets that task's `status` in the schedule
      block (`in-progress`, `done`). It then runs:

      ```bash
      python3 .agent/skills/mermaid-authoring-guidelines/scripts/plan_gantt.py docs/PLAN.md \
        --write docs/PLAN.md
      ```

    - `--check` compares the chart with the schedule block only, not with the checkboxes.
15. **Findings and documentation.**
    - A review or CI finding is fixed in this task (TASK §2.3). A ledger record is filed only
      for a finding that needs an operator decision or an unavailable resource.
    - Each code task updates `eval/.AGENTS.md` and `python/tests/.AGENTS.md` for what it
      changes (AC-10.1).
    - The architecture delta describes the target state. Code that cannot follow AD-18 stops
      the task, and X routes the conflict to the architect. No task edits AD-18 to match code.
16. **Plan-level additions.** The PR description lists these. Task 004-18 routes each to the
    architect or the TASK author when it changes their text.
    - Red commits use strict `xfail` markers; a test that passes before the change is an
      unmarked pin test (rule 2).
    - `--folds` and `--composite` land with the composite stub of Task 004-02. AD-18 places
      "the parser change" in the AC-1.1 commit; `--composite` may not precede that commit.
    - The AC-1.1 commit also holds `suffixes_b` with its sha256 test (TASK D-13).
    - The spend-sum stub of Task 004-03 takes the list. Two or more directories raise
      `NotImplementedError` until Task 004-04.
    - The egress guard of Local Rule 2 is the existing fixture `net_guard`.
    - `timing.py` sends one warm-up call per invocation, so the (a) and (b) runs send one each.
      A failed warm-up call stops with exit 1 before any file is written.
    - `export.py data --source e` keeps its `suffix_l1` lines for `suffixes`; `--source f`
      prints them for `suffixes_b`.
    - The composite JSON holds `first_record_epoch`, `last_record_epoch`, `spend_usd` and
      `spend_skipped`. They read every record whose `tags` hold `wi18-composite`, the set that
      `run.py` sums: superseded records and records with both tags count. The latest-record
      partition of AD-18 rule 5 does not apply to them. The AC-1.1 time check and the report's
      spend read them, not the runs directories.
    - On an anchor difference the composite JSON holds `schema` and `anchors` only (UC-1 A5).
    - The expected anchor values live in one module constant. In-process tests replace it.
    - Task 004-13 commits the screen JSON and a report draft before any R-05 record.
    - Task 004-15 builds `registry.composite.yaml` with an X heredoc that copies entries.
    - The weights digest of AC-7.4 covers every file of the snapshot directory.
    - Answers of one engine that name two snapshot names leave K5 of its variants unmet. The JSON
      lists both names, and the report raises them to the operator.
    - After R-06, X stops the sidecar, which runs in O's terminal, with `kill` on the process
      that listens on 8093 (TASK UC-3 step 6).
    - `$COMPOSITE_DATA_DIR/runs` exists before the first composite run. Both composite runs
      then use one command.
    - A record with both tags enters the spend sum of `run.py`; it holds `wi18-composite`.
    - The planning commit fixes the archive link of `docs/research/wi-18-decision-model-spike.md`
      (rule 1). That fix is not the AC-8.1 change. Task 004-13 step 7 checks AC-8.1 with a diff
      from the planning commit: one added link line, no removed line.

## RTM Coverage Checklist

One item maps one RTM requirement of [TASK.md](TASK.md) §1 to its tasks. Task 004-18 checks
R-01 to R-08; X checks R-09 and R-10 with the Release Gate.

- [ ] [R-01] Go criterion and analysis registered before the first run — Tasks `004-01`,
  `004-08`, `004-11a`, `004-11b`, `004-13`, `004-16`
- [ ] [R-02] Reproducible composite computation with tests — Tasks `004-01`, `004-02`, `004-06`,
  `004-07a`, `004-07b`, `004-11a`, `004-11b`, `004-13`
- [ ] [R-03] AND mode with held-out stage-2 thresholds — Tasks `004-07a`, `004-07b`, `004-11b`,
  `004-13`, `004-16`
- [ ] [R-04] OR mode with fitted stage thresholds — Tasks `004-07a`, `004-07b`, `004-11b`,
  `004-13`, `004-16`
- [ ] [R-05] Second suffix phrasing per language — Tasks `004-01`, `004-03`, `004-05`, `004-14`,
  `004-16`
- [ ] [R-06] Latency and cost per window on the local host — Tasks `004-03`, `004-09`, `004-10`,
  `004-12`, `004-15`, `004-16`
- [ ] [R-07] Dated snapshot of each engine — Tasks `004-08`, `004-10`, `004-15`, `004-16`
- [ ] [R-08] Report, recommendation, licence of a go — Tasks `004-13`, `004-16`, `004-17`
- [ ] [R-09] Privacy, spend and process constraints — Tasks `004-03`, `004-04`, `004-06`,
  `004-09`, `004-12`, `004-14`, `004-15`, `004-16`, `004-18`, Release Gate
- [ ] [R-10] Documents, version, ledger closure — Tasks `004-17`, `004-18`, Release Gate

<!-- contract:sequence -->

## Task Execution Sequence

### Stage 1: Criterion

- [x] [R-01] [R-02] [R-05] **Task 004-01** — The AC-1.1 commit: fold procedure, `--folds-out`,
  parser change, T-10, fold table, second suffixes (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1, UC-2
  - Description File: [004-01](tasks/task-004-01-criterion-fold-table.md)
  - Priority: Critical
  - Dependencies: none

### Stage 2: Stubs

- [x] [R-02] **Task 004-02** — Composite mode stubs: `--composite`, `--folds`, exit-2 rules,
  `MAX_VARIANTS`, full function signatures (`[STUB CREATION]`)
  - Use Cases: UC-2
  - Description File: [004-02](tasks/task-004-02-stub-analyze-composite.md)
  - Priority: High
  - Dependencies: Task 004-01
- [x] [R-05] [R-06] [R-09] **Task 004-03** — Stubs of `timing.py`, source key `f` and the spend
  sum over a list (`[STUB CREATION]`)
  - Use Cases: UC-1, UC-3
  - Description File: [004-03](tasks/task-004-03-stub-timing-source-f-spend.md)
  - Priority: High
  - Dependencies: Task 004-01

### Stage 3: Logic

- [ ] [R-09] **Task 004-04** — Spend controls: limit 0.60, tag `wi18-composite`, sum over every
  runs directory (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1, UC-3
  - Description File: [004-04](tasks/task-004-04-impl-spend-controls.md)
  - Priority: Critical
  - Dependencies: Task 004-03
- [ ] [R-05] **Task 004-05** — `export.py data --source f` and `horizon.py --source f`
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1
  - Description File: [004-05](tasks/task-004-05-impl-export-source-f.md)
  - Priority: High
  - Dependencies: Task 004-03
- [ ] [R-02] [R-09] **Task 004-06** — Record partition by tag and dataset pattern by mode
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-2
  - Description File: [004-06](tasks/task-004-06-impl-record-partition.md)
  - Priority: High
  - Dependencies: Task 004-02
- [ ] [R-02] [R-03] [R-04] **Task 004-07a** — Composite flag, fit rule, cross-fitting
  (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-2
  - Description File: [004-07a](tasks/task-004-07a-impl-flag-fit-cross-fit.md)
  - Priority: Critical
  - Dependencies: Task 004-02
- [ ] [R-02] [R-03] [R-04] **Task 004-07b** — Out-of-fold, in-sample, origin and stage-share
  rates (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-2
  - Description File: [004-07b](tasks/task-004-07b-impl-oof-origin-stage-rates.md)
  - Priority: Critical
  - Dependencies: Task 004-07a
- [ ] [R-01] [R-07] **Task 004-08** — Variants and their cap, bars K1 to K5, screen, verdict
  (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-1, UC-2
  - Description File: [004-08](tasks/task-004-08-impl-bars-screen-verdict.md)
  - Priority: Critical
  - Dependencies: Task 004-07b
- [ ] [R-06] [R-09] **Task 004-09** — `timing.py`: warm-up, one window per call, loopback check
  (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-3
  - Description File: [004-09](tasks/task-004-09-impl-timing-script.md)
  - Priority: High
  - Dependencies: Task 004-03
- [ ] [R-06] [R-07] **Task 004-10** — Latency series, share and cost, dated name, drift probe
  (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-2, UC-3
  - Description File: [004-10](tasks/task-004-10-impl-latency-snapshot.md)
  - Priority: High
  - Dependencies: Task 004-06, Task 004-07b, Task 004-08
- [ ] [R-01] [R-02] **Task 004-11a** — Composite mode: fold check, `t_h_and`, reproduction
  anchors (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-1, UC-2
  - Description File: [004-11a](tasks/task-004-11a-impl-fold-check-anchors.md)
  - Priority: Critical
  - Dependencies: Task 004-06, Task 004-07a
- [ ] [R-01] [R-02] [R-03] [R-04] **Task 004-11b** — Composite mode: variant stop, composite
  JSON, print rule (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-2
  - Description File: [004-11b](tasks/task-004-11b-impl-variants-composite-json.md)
  - Priority: Critical
  - Dependencies: Task 004-05, Task 004-08, Task 004-10, Task 004-11a

### Stage 4: Runs

- [ ] [R-06] [R-09] **Task 004-12** — Dry run of every run command on synthetic data, in
  isolation (`[OPERATIONS]`)
  - Use Cases: UC-1, UC-3
  - Description File: [004-12](tasks/task-004-12-ops-dry-run-commands.md)
  - Priority: Critical
  - Dependencies: Task 004-04, Task 004-09, Task 004-11b
- [ ] [R-01] [R-02] [R-03] [R-04] [R-08] **Task 004-13** — First composite run on stored scores:
  anchors and screen (`[RESEARCH]`)
  - Use Cases: UC-1, UC-2
  - Description File: [004-13](tasks/task-004-13-research-screen-run.md)
  - Priority: Critical
  - Dependencies: Task 004-12
- [ ] [R-05] [R-09] **Task 004-14** — R-05 runs: suffix datasets, Horizon scores, screened
  engines (`[RESEARCH]`)
  - Use Cases: UC-1
  - Description File: [004-14](tasks/task-004-14-research-r05-suffix-runs.md)
  - Priority: High
  - Dependencies: Task 004-13
- [ ] [R-06] [R-07] [R-09] **Task 004-15** — R-06 runs: composite registry and data, paired
  timing, host and load record (`[RESEARCH]`)
  - Use Cases: UC-1, UC-3
  - Description File: [004-15](tasks/task-004-15-research-r06-latency-run.md)
  - Priority: High
  - Dependencies: Task 004-14
- [ ] [R-01] [R-03] [R-04] [R-05] [R-06] [R-07] [R-08] [R-09] **Task 004-16** — Second
  composite run, weights digest, report and recommendation (`[RESEARCH]`)
  - Use Cases: UC-1, UC-2
  - Description File: [004-16](tasks/task-004-16-research-report.md)
  - Priority: Critical
  - Dependencies: Task 004-15

### Stage 5: Decision and Close-out

- [ ] [R-08] [R-10] **Task 004-17** — The operator's decision, WI-18 record, AD-16 status line
  (`[DECISION]`)
  - Use Cases: UC-1
  - Description File: [004-17](tasks/task-004-17-decision-composite.md)
  - Priority: Critical
  - Dependencies: Task 004-16
- [ ] [R-09] [R-10] **Task 004-18** — Document sweep, AC-10.3 check, PR description, RTM rows
  R-01 to R-08 checked (`[DOCUMENTATION]`)
  - Use Cases: UC-1
  - Description File: [004-18](tasks/task-004-18-docs-close-out.md)
  - Priority: High
  - Dependencies: Task 004-17

### Release Gate (after Task 004-18)

X runs these steps after Task 004-18 is `done`. Every item blocks the merge.

- [ ] [R-09] Local regression on the pull request head: the steps of rule 5, with the ports free.
- [ ] [R-09] AC-9.6: every job of the CI run on the pull request head passes. The PR description
  names the run id, and no later push cancels it (Local Rule 4).
- [ ] [R-10] AC-10.3: the `git diff --exit-code` command of Task 004-18 step D-3 exits 0 on the
  pull request head.
- [ ] [R-08] AC-8.6: TASK §4 and WI-18 hold the decision of Task 004-17.
- [ ] [R-10] AC-10.4: the WI-18 diff matches TASK §7 and nothing else.

When every item holds, X checks them here and the RTM rows R-09 and R-10 in one commit that
changes this file only: `docs(task-004): Release Gate met; CI run <id> on <head>`. That commit
starts its own CI run, and the protection of `main` blocks the merge until it passes (Local Rule
4). X then merges the pull request on the operator's word and deletes the branch. No tag and no
release: the version stays `0.3.0` (OQ-9).

## Schedule

<!-- contract:schedule -->

```json
{
  "schema": "plan-schedule/v1",
  "tasks": [
    {"id": "004-01", "title": "Criterion, fold table", "stage": "Stage 1 Criterion",
     "est": 4, "deps": [], "status": "done"},
    {"id": "004-02", "title": "Stub composite mode", "stage": "Stage 2 Stubs",
     "est": 3, "deps": ["004-01"], "status": "done"},
    {"id": "004-03", "title": "Stub timing, f, spend", "stage": "Stage 2 Stubs",
     "est": 3, "deps": ["004-01"], "status": "done"},
    {"id": "004-04", "title": "Spend cap 0.60, tag", "stage": "Stage 3 Logic",
     "est": 3, "deps": ["004-03"], "status": "in-progress"},
    {"id": "004-05", "title": "Export source f", "stage": "Stage 3 Logic",
     "est": 3, "deps": ["004-03"], "status": "not-started"},
    {"id": "004-06", "title": "Tag partition, pattern", "stage": "Stage 3 Logic",
     "est": 3, "deps": ["004-02"], "status": "not-started"},
    {"id": "004-07a", "title": "Flag, fit, cross-fit", "stage": "Stage 3 Logic",
     "est": 3, "deps": ["004-02"], "status": "in-progress"},
    {"id": "004-07b", "title": "OOF, origin, stage rates", "stage": "Stage 3 Logic",
     "est": 3, "deps": ["004-07a"], "status": "not-started"},
    {"id": "004-08", "title": "Variants, bars, verdict", "stage": "Stage 3 Logic",
     "est": 3, "deps": ["004-07b"], "status": "not-started"},
    {"id": "004-09", "title": "Timing script", "stage": "Stage 3 Logic",
     "est": 3, "deps": ["004-03"], "status": "not-started"},
    {"id": "004-10", "title": "Latency, cost, drift", "stage": "Stage 3 Logic",
     "est": 4, "deps": ["004-06", "004-07b", "004-08"], "status": "not-started"},
    {"id": "004-11a", "title": "Fold check, anchors", "stage": "Stage 3 Logic",
     "est": 2, "deps": ["004-06", "004-07a"], "status": "not-started"},
    {"id": "004-11b", "title": "Variants stop, JSON", "stage": "Stage 3 Logic",
     "est": 4, "deps": ["004-05", "004-08", "004-10", "004-11a"], "status": "not-started"},
    {"id": "004-12", "title": "Dry run of commands", "stage": "Stage 4 Runs",
     "est": 4, "deps": ["004-04", "004-09", "004-11b"], "status": "not-started"},
    {"id": "004-13", "title": "Screen on stored scores", "stage": "Stage 4 Runs",
     "est": 2, "deps": ["004-12"], "status": "not-started"},
    {"id": "004-14", "title": "R-05 suffix runs", "stage": "Stage 4 Runs",
     "est": 3, "deps": ["004-13"], "status": "not-started"},
    {"id": "004-15", "title": "R-06 latency runs", "stage": "Stage 4 Runs",
     "est": 4, "deps": ["004-14"], "status": "not-started"},
    {"id": "004-16", "title": "Second run, report", "stage": "Stage 4 Runs",
     "est": 4, "deps": ["004-15"], "status": "not-started"},
    {"id": "004-17", "title": "Operator decision", "stage": "Stage 5 Close-out",
     "est": 2, "deps": ["004-16"], "status": "not-started"},
    {"id": "004-18", "title": "Documents, PR text", "stage": "Stage 5 Close-out",
     "est": 3, "deps": ["004-17"], "status": "not-started"}
  ]
}
```

<!-- generated:plan-gantt-start -->

**Plan chart.** Each bar starts when its last dependency ends and lasts its estimate; the axis counts estimate hours from the start, not dates.

```mermaid
%%{init: {"look": "classic", "themeVariables": {"doneTaskBkgColor": "#C8E6C9", "doneTaskBorderColor": "#2E7D32", "activeTaskBkgColor": "#FFF3C4", "activeTaskBorderColor": "#F9A825", "taskBkgColor": "#FFFFFF", "taskBorderColor": "#9E9E9E", "critBkgColor": "#FFFFFF", "critBorderColor": "#C62828", "taskTextColor": "#212121", "taskTextDarkColor": "#212121"}, "gantt": {"barHeight": 16, "barGap": 4, "topPadding": 50, "fontSize": 12, "sectionFontSize": 12, "numberSectionStyles": 2, "useWidth": 900, "leftPadding": 147, "rightPadding": 254}, "themeCSS": ".grid .tick line { stroke-opacity: 0.25; } .activeText0.taskTextOutsideRight, .activeText1.taskTextOutsideRight, .activeText2.taskTextOutsideRight, .activeText3.taskTextOutsideRight, .activeCritText0.taskTextOutsideRight, .activeCritText1.taskTextOutsideRight, .activeCritText2.taskTextOutsideRight, .activeCritText3.taskTextOutsideRight, .doneText0.taskTextOutsideRight, .doneText1.taskTextOutsideRight, .doneText2.taskTextOutsideRight, .doneText3.taskTextOutsideRight, .doneCritText0.taskTextOutsideRight, .doneCritText1.taskTextOutsideRight, .doneCritText2.taskTextOutsideRight, .doneCritText3.taskTextOutsideRight, .activeText0.taskTextOutsideLeft, .activeText1.taskTextOutsideLeft, .activeText2.taskTextOutsideLeft, .activeText3.taskTextOutsideLeft, .activeCritText0.taskTextOutsideLeft, .activeCritText1.taskTextOutsideLeft, .activeCritText2.taskTextOutsideLeft, .activeCritText3.taskTextOutsideLeft, .doneText0.taskTextOutsideLeft, .doneText1.taskTextOutsideLeft, .doneText2.taskTextOutsideLeft, .doneText3.taskTextOutsideLeft, .doneCritText0.taskTextOutsideLeft, .doneCritText1.taskTextOutsideLeft, .doneCritText2.taskTextOutsideLeft, .doneCritText3.taskTextOutsideLeft { fill: #ffffff !important; mix-blend-mode: difference; }"}}%%
gantt
  accTitle: Plan chart
  accDescr: Each bar starts when its last dependency ends and lasts its estimate, the axis counts estimate hours from the start, not dates.
  dateFormat x
  axisFormat %Q
  tickInterval 5millisecond
  todayMarker off
  section Stage 1 Criterion
    004-01 Criterion, fold table:done, crit, t004x01, 0, 4ms
  section Stage 2 Stubs
    004-02 Stub composite mode:done, crit, t004x02, 4, 3ms
    004-03 Stub timing, f, spend:done, t004x03, 4, 3ms
  section Stage 3 Logic
    004-04 Spend cap 0.60, tag:active, t004x04, 7, 3ms
    004-05 Export source f:t004x05, 7, 3ms
    004-06 Tag partition, pattern:t004x06, 7, 3ms
    004-07a Flag, fit, cross-fit:active, crit, t004x07a, 7, 3ms
    004-09 Timing script:t004x09, 7, 3ms
    004-07b OOF, origin, stage rates:crit, t004x07b, 10, 3ms
    004-11a Fold check, anchors:t004x11a, 10, 2ms
    004-08 Variants, bars, verdict:crit, t004x08, 13, 3ms
    004-10 Latency, cost, drift:crit, t004x10, 16, 4ms
    004-11b Variants stop, JSON:crit, t004x11b, 20, 4ms
  section Stage 4 Runs
    004-12 Dry run of commands:crit, t004x12, 24, 4ms
    004-13 Screen on stored scores:crit, t004x13, 28, 2ms
    004-14 R-05 suffix runs:crit, t004x14, 30, 3ms
    004-15 R-06 latency runs:crit, t004x15, 33, 4ms
    004-16 Second run, report:crit, t004x16, 37, 4ms
  section Stage 5 Close-out
    004-17 Operator decision:crit, t004x17, 41, 2ms
    004-18 Documents, PR text:crit, t004x18, 43, 3ms
```

Legend: green fill — done · amber fill — in progress · white fill — not started · red border — critical path.

Ready to start — every dependency done:

- **004-07a** Flag, fit, cross-fit — 3 h, critical path, in progress
- **004-06** Tag partition, pattern — 3 h, slack 6 h
- **004-05** Export source f — 3 h, slack 10 h
- **004-04** Spend cap 0.60, tag — 3 h, slack 14 h, in progress
- **004-09** Timing script — 3 h, slack 14 h

Critical path — 46 h by estimates, 2 of 14 tasks done, 39 h remaining: 004-01 → 004-02 → 004-07a → 004-07b → 004-08 → 004-10 → 004-11b → 004-12 → 004-13 → 004-14 → 004-15 → 004-16 → 004-17 → 004-18.

<!-- generated:plan-gantt-end -->

<!-- contract:coverage -->

## Use Case Coverage

| Use Case | Tasks |
| --- | --- |
| UC-1 | 004-01, 004-03 to 004-05, 004-08, 004-11a, 004-12 to 004-18 |
| UC-2 | 004-01, 004-02, 004-06 to 004-08, 004-10, 004-11a, 004-11b, 004-13, 004-16 |
| UC-3 | 004-03, 004-04, 004-09, 004-10, 004-12, 004-15 |

Use cases of [TASK.md](TASK.md) §5:

- UC-1 Operator decides on a Horizon plus decision-model composite.
- UC-2 Maintainer reproduces the composite numbers from stored scores.
- UC-3 Operator measures latency and cost per window on the local host.

## Acceptance Criteria Coverage

Every acceptance criterion of [TASK.md](TASK.md) §6 maps to at least one task. A range such as
"004-06 to 004-08" includes 004-07a and 004-07b.

| AC | Tasks | AC | Tasks |
| --- | --- | --- | --- |
| AC-1.1 | 004-01, 004-11b, 004-16 | AC-6.1 | 004-15, 004-16 |
| AC-1.2 | 004-08, 004-16 | AC-6.2 | 004-03, 004-09, 004-15 |
| AC-1.3 | 004-08, 004-16 | AC-6.3 | 004-10, 004-16 |
| AC-1.4 | 004-11b, 004-16 | AC-6.4 | 004-10, 004-16 |
| AC-1.5 | 004-07a | AC-6.5 | 004-10, 004-15 |
| AC-1.6 | 004-02, 004-08, 004-11b, 004-16 | AC-6.6 | 004-15 |
| AC-1.7 | 004-07b, 004-10, 004-11b | AC-6.7 | 004-12 |
| AC-1.8 | 004-08, 004-13 | AC-6.8 | 004-06, 004-15 |
| AC-2.1 | 004-11a, 004-13 | AC-6.9 | 004-16 |
| AC-2.2 | 004-07a | AC-7.1 | 004-10, 004-16 |
| AC-2.3 | 004-07a, 004-11b | AC-7.2 | 004-10, 004-15, 004-16 |
| AC-2.4 | 004-01, 004-07a, 004-07b, 004-11a | AC-7.3 | 004-08, 004-16 |
| AC-2.5 | 004-02, 004-11a, 004-11b | AC-7.4 | 004-16 |
| AC-2.6 | 004-11b | AC-7.5 | 004-10, 004-16 |
| AC-2.7 | per test below | AC-8.1 | 004-13, 004-16 |
| AC-2.8 | 004-01 to 004-11b (reviews) | AC-8.2 | 004-16 |
| AC-3.1 | 004-07a, 004-11b | AC-8.3 | 004-16, 004-17 |
| AC-3.2 | 004-07b, 004-16 | AC-8.4 | 004-16 |
| AC-3.3 | 004-11b, 004-16 | AC-8.5 | 004-17 |
| AC-3.4 | 004-07b, 004-11b, 004-16 | AC-8.6 | 004-17, Release Gate |
| AC-3.5 | 004-11b, 004-16 | AC-9.1 | every task (rule 8), 004-13 to 004-17 |
| AC-4.1 | 004-07a | AC-9.2 | 004-03, 004-04, 004-14, 004-15 |
| AC-4.2 | 004-07b, 004-16 | AC-9.3 | 004-11b, 004-14, 004-15, 004-16 |
| AC-4.3 | 004-07b, 004-16 | AC-9.4 | every task (rule 5) |
| AC-4.4 | 004-07a, 004-16 | AC-9.5 | 004-03, 004-09 |
| AC-5.1 | 004-01, 004-16 | AC-9.6 | rule 6, Release Gate |
| AC-5.2 | 004-01, 004-05 | AC-9.7 | 004-13, 004-16 |
| AC-5.3 | 004-01 | AC-9.8 | every commit (rule 13), 004-16 |
| AC-5.4 | 004-05, 004-14, 004-16 | AC-10.1 | 004-04, code tasks, 004-18 |
| AC-5.5 | 004-14 | AC-10.2 | 004-17, 004-18 |
| AC-5.6 | 004-07b, 004-16 | AC-10.3 | 004-18, Release Gate |
| AC-5.7 | 004-16 | AC-10.4 | 004-17, Release Gate |

Test obligations of TASK AC-2.7 and AD-18:

| Test | Task | Test | Task |
| --- | --- | --- | --- |
| T-1 | 004-07a | T-12 | 004-04 |
| T-2 | 004-07a | AT-1 | 004-05 |
| T-3 | 004-07a | AT-2 | 004-06 |
| T-4 | 004-07b | AT-3 | 004-06 |
| T-5 | 004-11b | AT-4 | 004-09 |
| T-6 | 004-07b | AT-5 | 004-10 |
| T-7 | 004-08 | AT-6 | 004-11b |
| T-8 | 004-07b | AT-7 | 004-09 |
| T-9 | 004-07a | AT-8 | 004-06 |
| T-10 | 004-01 | T-11 | 004-07a |

## CI Run Matrix

No per-task run ids before the authorization of rule 6. The first run on the head after Task
004-12 covers Tasks 004-01 to 004-12. Each later push gets its own run. The Release Gate records
the run of the final head.

## Notes

- **Two composite runs (AD-18 modes bullet).** Task 004-13 runs the composite mode before any
  R-05 or R-06 record exists. Task 004-16 runs the same command after them. A bar whose inputs
  are absent is unmeasured, and an unmeasured bar is no pass.
- **No engine passes the screen (UC-1 A2).** Tasks 004-14 and 004-15 then run no cloud engine.
  Task 004-14 still runs the local engine when it passes. Task 004-16 reports the offline result.
- **Spend estimate.** About 0.250 USD for R-05 and 0.257 USD for R-06 (TASK §2.2). The
  `--estimate-only` output replaces both before any run.
- **Retention (TASK D-8).** The operator deletes the (d) copies after the report commit of Task
  004-16. Task 004-17 gives the command.
- **Plan review round 1** (REJECTED, 5 MAJOR, 15 MINOR). Round 2 restores the X and O roles of
  the approved TASK (rule 10) and isolates the dry run (Task 004-12). It splits Tasks 004-07 and
  004-11, and it fixes each MINOR in place.
- **Not planned.** TASK 005 measurements 3, 4 and 6; the `decisionDetector` adapter; any
  version, tag, CHANGELOG entry or publishing (TASK §3, OQ-9).
