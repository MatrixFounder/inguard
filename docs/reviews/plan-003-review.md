# Plan Review: TASK 003 (`redos-residuals-decision-spike`)

## Round 1

- **Date:** 2026-12-03
- **Reviewer:** Plan Reviewer (read-only subagent)
- **Artifacts:** `docs/PLAN.md` (398 lines) and 11 task files `docs/tasks/task-003-01-*.md` to
  `task-003-11-*.md`
- **Basis:**
  - [TASK](../tasks/task-003-redos-residuals-decision-spike.md) and [task-003-review.md](task-003-review.md);
  - [ARCHITECTURE](../ARCHITECTURE.md) and [architecture-003-review.md](architecture-003-review.md);
  - the planner's list of gaps and readings.
- **Tree fingerprint (quoted):** `b298b623d325`. The orchestrator re-computed it on return:
  `b298b623d325` (match).
- **Verdict:** **CHANGES REQUESTED**, `has_critical_issues: true`: 0 BLOCKING, 1 MAJOR, 11 MINOR.

### Evidence (orchestrator-supplied)

- `plan_gantt.py --check`: the chart is current, exit 0. The block has 11 ids, the deps match and
  every task is `not-started`.
- `validate.py --mode plan`: 9 of 9 requirements covered.
- Register scan: 0 warn, 25 info.
- Positional-reference resolver: NOT RUN. The one coordinate in scope,
  `ts/test/canonical-redos.test.mjs:444`, was read by the reviewer and resolves.
- Tests: NOT RUN (planning documents only). The phase-boundary regression of the Architecture
  phase is green.

### Structure verdicts

| Check | Verdict |
| --- | --- |
| Use-case coverage | PASS; UC-5 belongs to the follow-up task of D-18 |
| AC coverage | PASS; every AC except AC-8.x maps to a task |
| Stub-first | PASS; 003-02 lands the stubs, and 003-03 and 003-04 use `tdd-strict` |
| Stub scope | PASS WITH COMMENTS (m-11) |
| Red before green (AC-4.3) | PASS; 37 red rows per runtime, mutants per R-01 to R-03 |
| Dependencies | PASS; the graph is acyclic |
| Atomicity | PASS WITH COMMENTS; 003-03, 003-04 and 003-07 sit at 4 h, no split per the operator |
| Leanness | PASS; 11 tasks, no over-decomposition |
| Source (d) privacy | PASS; wording gaps in m-3 |
| Cloud and spend | PASS WITH COMMENTS (m-2) |

### MAJOR

- **M-1:** the plan schedules pushes and a draft PR as routine steps, and requires a CI run id per
  task. The operator allows per-task commits on the branch only. Push and PR are not authorized.
  - Fix:
    - Push and the draft PR wait for the operator's authorization. The orchestrator asks once,
      when 003-10 is done.
    - Until then every task commits on the branch and closes on the local regression.
    - The first authorized run on the head (003-11) covers the CI gates of every earlier task.
    - The CI Run Matrix and the per-task run ids are removed.

### MINOR

- **m-1:** `analyze.py` takes the item count and the sha256 of each dataset from the run record,
  and hashes no dataset file (AC-6.13).
- **m-2:** the cost of a failed cloud run lives in memory only at playground `4f88868`. The
  orchestrator asks the operator for that charge and adds it to every later budget sum.
- **m-3:** in the privacy rule, "read no output" becomes "read no console or log output"; the
  scripts call the HTTP APIs for (a), (b), (c) and (e) only.
  - (d) run records and the (d) score file are reached only through `analyze.py`; a failure is
    debugged with synthetic records.
  - An autouse fixture points `HOME` at `tmp_path` in every spike test.
- **m-4:** TC-UNIT-01 of 003-07 cannot pass with a synthetic repository at HEAD `4f88868`. The HEAD
  read becomes a module function that the test replaces.
- **m-5:** the retention command of 003-09 guards an unset variable with `${SPIKE_WORK_DIR:?}`.
- **m-6:** 003-02 names the D-14 reference (the security-injection lens of the `wiki-verify` skill)
  as an input of `questions.json`, without an absolute path.
- **m-7:** an AC-4.5 reject that misses the bar goes into the SEC-1 false-rejection list (003-05,
  003-11).
- **m-8:** PLAN rule 11 adds `git archive` (it changes the ReDoS Sweep Tool text). Options inside
  one script go into the PR notes only. The synthetic export test in the pytest job is listed for
  the architect.
- **m-9:** a stale sentence in 003-04 quotes "the test commit".
- **m-10:** 003-08 checks that the operator's export prints 293 `.txt` files (TASK D-16). 003-07
  states whether the file search is recursive.
- **m-11:** `_spike.py` is final code in a stub task. Its review applies the implementation bar.

### The planner's readings

None of them needs a change to TASK or ARCHITECTURE.
- Items 2 and 6 were fixed in TASK before the round: "in each runtime a test commit", and the
  D-15 defer clause applies to the rate bars of G1 to G3.
- Item 9 is partial (m-8).
- Item 13 changes the architecture text (m-8).

### Disposition

Every item is fixed in this wave. The planner applies M-1 and m-1 to m-11. Round 2 verifies the
fixes.

### Fixes after round 1

- The planner applied M-1 and m-1 to m-11 to `docs/PLAN.md` and nine task files. The Gantt chart
  did not change.
- m-2 needed a code option. `run.py --unrecorded-usd USD` (default 0) adds the operator-read
  charge to both spend controls. It is in 003-02 and 003-07, with a test. PLAN rule 11 lists it
  for the PR notes.
- m-10 correction by the orchestrator: the D-16 counts are recursive. A count of file entries,
  with no names and no content, gives 0 `.txt` files directly in either directory and 221 and 72
  at any depth.
  - 003-07 now reads every `.txt` file at any depth, in sorted order of the relative path. The
    item id carries the ordinal only.
  - TC-E2E-01 asserts that the `.txt` file of the subdirectory is read and that the count is 3.
  - TASK D-16 states "at any depth".

## Round 2

- **Date:** 2026-12-03
- **Reviewer:** Plan Reviewer (read-only subagent)
- **Tree fingerprint (quoted):** `a59b53a8f4e8`. The orchestrator re-computed it on return:
  `a59b53a8f4e8` (match).
- **Evidence:**
  - `plan_gantt.py --check` is current;
  - `validate.py --mode plan` covers 9 of 9;
  - register scan 0 WARN;
  - no home paths;
  - tests NOT RUN.
- **Verdict:** **APPROVED WITH COMMENTS**, `has_critical_issues: false`: 0 BLOCKING, 0 MAJOR,
  5 MINOR.
  - All twelve round-1 items are closed.
  - The five MINOR items come from the fixes.
  - The structure verdicts of round 1 still hold.

### MINOR

- **N-1:** the input check of `run.py --unrecorded-usd` has no test.
- **N-2:** `${UNRECORDED_USD:-0}` fails open in the commands of 003-08. An unset `PLAYGROUND_DIR`
  turns `--runs-dir` into `/runs`, and the spend becomes 0.
- **N-3:** the `--unrecorded-usd` path conflicts with TASK AC-6.11 and AD-15 ("every charge leaves a
  record"). At playground `4f88868` a `run_error` run gets no record.
- **N-4:** a pull request needs a pushed head branch, so "draft PR before the first push" cannot be
  followed. The 003-08 draft commit exists only on the local branch until the first push.
- **N-5:** the `.txt` count of the (d) export prints per dataset, and the (d) datasets split by
  language, so 003-08 can read two count lines.
- Outside scope: the step 7 draft of 003-08 lists the (d) count and sha256 before the (d) export
  of step 11.

### Fixes after round 2 (orchestrator)

- **N-1:**
  - TC-UNIT-08 of 003-07 covers `-0.01`, `nan` and `inf`, each exiting 2 before any HTTP call, in
    both forms.
  - A `--runs-dir` that is not a directory exits 2.
- **N-2:**
  - The 003-08 commands use `${UNRECORDED_USD:?}` (4 places) and `${PLAYGROUND_DIR:?}` (5 places).
  - Step 6 sets `UNRECORDED_USD=0` until step 8 raises it.
- **N-3:**
  - TASK AC-6.11 says that a run with no record stops the loop and that the operator reads its
    charge, which then enters both controls.
  - AD-15 names the playground behaviour and `run.py --unrecorded-usd`.
  - PLAN rule 11 and 003-11 no longer list the option as PR notes only.
- **N-4:**
  - PLAN rule 6 and 003-11 step 1 push the branch, then open the draft PR.
  - Until the first push no commit is rewritten.
- **N-5:**
  - `export.py --source d` prints one `count` line `txt_files` for the whole run.
  - `txt_files` joins the `DPrint` label set.
  - TC-E2E-01 has a Cyrillic text and asserts exactly one `txt_files=3` line.
- Outside scope: step 7 adds the (d) count and sha256 with the results of step 12.
- **Planning gate:** passed. Development starts from this tree.
