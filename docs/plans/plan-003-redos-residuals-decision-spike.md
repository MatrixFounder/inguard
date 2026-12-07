# Development Plan: TASK 003 — SEC-19 residuals, SEC-18 recheck, decision-model spike

- **Task ID:** 003 (`redos-residuals-decision-spike`). Base revision `0efbcf9`.
- **Specification:** [TASK.md](../tasks/task-003-redos-residuals-decision-spike.md), reviewed in [task-003-review.md](../reviews/task-003-review.md).
- **Architecture:** [ARCHITECTURE.md](../ARCHITECTURE.md), Index Mode, reviewed in
  [architecture-003-review.md](../reviews/architecture-003-review.md) (gate passed after round 3):
  - rule C-2, rules 1 to 10: [interfaces-and-contract-rules.md](../architectures/interfaces-and-contract-rules.md);
  - AD-14 to AD-17: [architecture-decisions.md](../architectures/architecture-decisions.md);
  - Decision-Model Spike Harness and ReDoS Sweep Tool:
    [system-architecture.md](../architectures/system-architecture.md) §3.3;
  - spike data: [security.md](../architectures/security.md) §7.2;
  - research tooling: [technology-stack.md](../architectures/technology-stack.md) §6.5.
- **Branch:** `task-003-redos-residuals-decision-spike`, one pull request into `main`.
- **Format reference:** [plan-002-v1-1-hardening.md](plan-002-v1-1-hardening.md).
- **Size:** 11 tasks. Every task carries at least one RTM row. R-08 has no task (TASK D-18).

## Planning Rules

1. **Stub-first and `tdd-strict`.**
   - Rule C-2 changes an existing function and adds no interface. Tasks 003-03 and 003-04 are
     `tdd-strict`. The first commit of each holds the failing tests.
   - The spike harness is a new component with a pytest test. Task 003-02 lands its stubs and
     the stub tests. Tasks 003-06 and 003-07 replace the stubs, each with its tests first.
   - The ReDoS sweep tool is an evidence tool. No CI job runs it, and it adds no library
     interface. Task 003-01 is one task.
   - Tasks 003-05 and 003-08 to 003-11 add no code interface. Each is one task. A library fix
     inside Task 003-05 follows `tdd-strict`.
2. **Cross-runtime parity, staged by runtime.**
   - Task 003-03 lands rule C-2 in Python with Python tests. `corpus/redos.json` stays as it is.
   - Task 003-04 ports rule C-2 to TS and adds the 69 shared vectors to `corpus/redos.json`.
   - At the end of each task `run-parity` reports 0 diffs.
   - Between the two tasks the runtimes may differ on patterns outside the corpus. No release is
     cut between them.

   **Why.** The AD-14 prototype is a Python design aid. The Python port is checked against the
   C-2 text first. The TS port then follows reviewed Python code ⇒ each port is one task.
3. **Parity pins.** `ts/test/parity.test.mjs` pins `files=15 compared=1589` and
   `corpus-items=1576` at `0efbcf9`. The first commit of Task 003-04 sets `compared=1658` and
   `corpus-items=1645` (AC-4.3). A later task that adds a vector updates the pins in the same
   commit (rule 10).
4. **Merge order on shared files.** Tasks merge into the branch one at a time. A task that edits
   one of these files rebases on the tasks merged before it. It then recomputes its pins from its
   own run.
   - `python/inguard/_redos.py`, `ts/src/_redos.ts`, `python/tests/test_canonical_redos.py`,
     `ts/test/canonical-redos.test.mjs`: Tasks 003-03, 003-04, 003-05.
   - `corpus/redos.json`, `ts/test/parity.test.mjs`, `ts/test/stub-perf.test.mjs`,
     `python/tests/test_stub_perf.py`: Tasks 003-04, 003-05.
   - `eval/decision-spike/*`, `python/tests/test_decision_spike.py`, `eval/.AGENTS.md`: Tasks
     003-02, 003-06, 003-07.
   - `python/tests/.AGENTS.md`: Tasks 003-02, 003-03, 003-04, 003-06, 003-07.
   - `CHANGELOG.md`: Tasks 003-10, 003-11. `docs/TASK.md` §4: Task 003-09.

   Two chains may run at the same time. The ReDoS chain is 003-01, 003-03, 003-04, 003-05 and
   003-10. The spike chain is 003-02 and 003-06 to 003-09. They share `python/tests/.AGENTS.md`.
5. **Local regression.** Every task ends with these three commands passing:
   - `npm run build && CI=true npm test`
   - `.venv/bin/python -m pytest python/tests`
   - `node scripts/run-parity.mjs`

   Plan-time baseline on the architecture tree: TS 693 passed and 1 skipped; pytest 1175 passed
   and 5 skipped; parity 1589 compared, 0 diffs.
6. **CI-only gates.** The developer host has Node 24 and Python 3.14, no Docker, no checkov and
   no trivy.
   - Push and the draft pull request wait for the operator's authorization, which is not given
     at plan time. The orchestrator asks once, when Task 003-10 is done. Until then every task
     commits on the branch only and closes on the local regression of rule 5.
   - After the authorization, the orchestrator pushes the branch and opens the draft pull request
     into `main` right after. The `opened` event starts the run of the head. `ci.yml` runs on
     `pull_request` for branches.
   - Until the first push, no commit on the branch is rewritten (no rebase, amend or squash). The
     report of Task 003-08 names its draft commit (AC-6.6).
   - A push waits until the run of the previous push completes. Runs of one pull request cancel
     each other (`cancel-in-progress`).
   - A cancelled run is re-run. The hand-back records the id of the completed run.
7. **Host limits.** Python packages go only into the project `.venv`. The playground runs from
   its own `.venv`. No system tool is installed on the host.
8. **Source (d) privacy** (TASK AC-6.9, AC-6.10; AD-15; security §7.2). Tasks 003-02 and 003-06
   to 003-09 state these constraints in full:
   - Source (d) is the whip-insight transcript sample of TASK D-16.
   - The orchestrator and every subagent open no (d) file and run no (d) step.
   - They read no console or log output of the local-only playground process or of the Horizon
     sidecar. Their scripts call the HTTP APIs of those processes for sources (a), (b), (c) and
     (e) only (AD-15).
   - The (d) run records and the (d) score file are (d) files. The orchestrator reaches them only
     through `analyze.py`. A failure of `analyze.py` on them is debugged with synthetic records,
     never by opening them.
   - The operator starts those two processes in their own terminal.
   - The operator runs every (d) step with the commands that Task 003-08 gives verbatim.
   - With `--source d`, each script prints only counts, the whole-file sha256, HTTP status codes,
     engine ids and kinds, and exception class names.
   - No test reads the spike work directory. Tests use a temporary directory.
   - The report and its JSON hold aggregates only, plus the item count and the whole-file
     sha256 of the (d) dataset file (AC-6.13).
9. **Spend and playground.**
   - Cloud runs use sources (a), (b), (c) and (e) only, through OpenRouter with ZDR on.
   - The total OpenRouter spend stays below 1 USD, under the two controls of AD-15 (AC-6.11).
   - A change to a tracked file of the playground is proposed to the operator first. A developer
     agent does not make it.
   - Files in the playground's git-ignored `datasets/`, `runs/` and `reports/` are not a change
     (TASK §2.4).
10. **Findings and vector counts.**
    - A review or CI finding is fixed in this task (TASK §2.4).
    - A fix that changes a static-check verdict adds a vector to `corpus/redos.json` and moves the
      pins.
    - The executor records the new totals beside the AC-4.3 totals in the PR notes. The
      orchestrator amends AC-4.3.
11. **Documentation.**
    - Each task updates the `.AGENTS.md` of every directory it edits (AC-9.4).
    - The ARCHITECTURE delta describes the target state. No task edits rule C-2 or AD-14 to match
      code.
    - Code that cannot follow the C-2 text stops the task. The orchestrator routes the conflict to
      the architect.
    - A plan-level addition that the chunks do not name, or that differs from their text, is
      listed in the PR notes. Task 003-11 routes it to the chunk text. The additions of this plan:
      - the helper `eval/decision-spike/_spike.py` (Task 003-02);
      - the option `--dist` of `scripts/redos-verdicts.mjs` (Task 003-01);
      - the base extract of Task 003-01 by `git archive <base> python/inguard`. The ReDoS Sweep
        Tool text of `system-architecture.md` names `git show <base>:python/inguard/...`.
    - Options inside one script go into the PR notes only, not into the chunk text:
      `run.py --estimate-only` and the ZDR checks of `export.py registry` and `run.py` (Task
      003-07). AD-15 and TASK AC-6.11 name `run.py --unrecorded-usd`.
    - For the architect and the PR notes: TC-E2E-01 of Task 003-07 runs the export on synthetic
      data inside the pytest job. The plan reads AD-15 "No CI job runs the export or the runs" as
      "no CI job runs the export or the runs on real data".
12. **Paths.** No committed document holds an absolute home path. Commands name directories
    outside this repository through four shell variables:
    - `INGUARD_DIR` — this checkout;
    - `PLAYGROUND_DIR` — decision-models-playground at commit `4f88868`;
    - `WHIP_INSIGHT_DIR` — the whip-insight checkout of TASK D-16;
    - `SPIKE_WORK_DIR` — the spike work directory, default `~/.local/share/inguard-wi18-spike`
      (AD-15).

**Why rule 4.** Pins and goldens are exact counts. Two tasks computed in parallel produce two
different values for the same line.

**Why the draft PR (rule 6).** `ci.yml` triggers on `push` to `main` and on `pull_request` ⇒ a
branch push without an open pull request produces no run id.

## RTM Coverage Checklist

One item maps one RTM requirement of [TASK.md](../tasks/task-003-redos-residuals-decision-spike.md) §1 to its tasks:

- [x] [R-01] Variable-width elements keep the overlap chain (gap 4, residual 9) — Tasks `003-03`,
  `003-04`, `003-05`, `003-11`
- [x] [R-02] Rotated repeated groups count as overlapping (gap 6) — Tasks `003-03`, `003-04`,
  `003-05`, `003-11`
- [x] [R-03] Group bodies are transparent to the neighbour rule (residuals 7, 8) — Tasks `003-03`,
  `003-04`, `003-05`, `003-11`
- [x] [R-04] Verdict stability and evidence for the static check — Tasks `003-01`, `003-03`,
  `003-04`, `003-05`, `003-10`, `003-11`
- [x] [R-05] SEC-18 recheck recorded with a new trigger — Task `003-11`
- [x] [R-06] Decision-model measurement spike — Tasks `003-02`, `003-06`, `003-07`, `003-08`,
  `003-11`
- [x] [R-07] Go/no-go decision on the prefilter — Tasks `003-08`, `003-09`, `003-11`
- [R-08] `decisionDetector` prefilter adapter — not planned. TASK D-18 moves it to a follow-up
  task. That task starts only on a go decision (Task 003-09).
- [x] [R-09] Version, CHANGELOG, documents, release gate — Tasks `003-10`, `003-11`, Release Gate

<!-- contract:sequence -->

## Task Execution Sequence

### Stage 1: Tools and Stubs

- [x] [R-04] **Task 003-01** — ReDoS sweep tool: seeded generator, verdict lists, timing probes,
  witness inputs (`[TOOLING]`)
  - Use Cases: UC-2
  - Description File: [003-01](../tasks/task-003-01-tool-redos-sweep.md)
  - Priority: High
  - Dependencies: none
- [x] [R-06] **Task 003-02** — Spike harness stubs: CLIs, print rule, questions, stub tests
  (`[STUB CREATION]`)
  - Use Cases: UC-4
  - Description File: [003-02](../tasks/task-003-02-stub-decision-spike-harness.md)
  - Priority: High
  - Dependencies: none

### Stage 2: Rule C-2

- [x] [R-01] [R-02] [R-03] [R-04] **Task 003-03** — Rule C-2 rules 1 to 10 in Python
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1, UC-2
  - Description File: [003-03](../tasks/task-003-03-impl-redos-c2-python.md)
  - Priority: Critical
  - Dependencies: none
- [x] [R-01] [R-02] [R-03] [R-04] **Task 003-04** — Rule C-2 in TS, 69 shared vectors, parity
  pins (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1, UC-2
  - Description File: [003-04](../tasks/task-003-04-impl-redos-c2-ts-vectors.md)
  - Priority: Critical
  - Dependencies: Task 003-03
- [x] [R-04] **Task 003-05** — SEC-19 evidence: timing of the new rejects, sample sweep,
  loosening check, check speed (`[EVIDENCE]`)
  - Use Cases: UC-2
  - Description File: [003-05](../tasks/task-003-05-evidence-redos-sweep.md)
  - Priority: High
  - Dependencies: Task 003-01, Task 003-04

### Stage 3: Decision-Model Spike

- [x] [R-06] **Task 003-06** — `analyze.py`: metrics, thresholds, go criterion
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-4
  - Description File: [003-06](../tasks/task-003-06-impl-spike-analyze.md)
  - Priority: High
  - Dependencies: Task 003-02
- [x] [R-06] **Task 003-07** — `export.py`, `horizon.py`, `run.py` (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-4
  - Description File: [003-07](../tasks/task-003-07-impl-spike-export-horizon-run.md)
  - Priority: High
  - Dependencies: Task 003-02
- [x] [R-06] [R-07] **Task 003-08** — Spike runs, report and recommendation (`[RESEARCH]`)
  - Reopened by TASK D-20 for the Clef runs (steps 14 to 18); closed again after step 18.
  - Use Cases: UC-4
  - Description File: [003-08](../tasks/task-003-08-research-spike-runs-report.md)
  - Priority: High
  - Dependencies: Task 003-06, Task 003-07
- [x] [R-07] **Task 003-09** — The operator's go/no-go decision and its record (`[DECISION]`)
  - Use Cases: UC-4
  - Description File: [003-09](../tasks/task-003-09-decision-prefilter-go-no-go.md)
  - Priority: High
  - Dependencies: Task 003-08

### Stage 4: Release

- [x] [R-04] [R-09] **Task 003-10** — Version `0.3.0`, CHANGELOG `0.3.0`, README link
  (`[DOCUMENTATION]`)
  - Use Cases: UC-1, UC-2
  - Description File: [003-10](../tasks/task-003-10-release-version-changelog.md)
  - Priority: High
  - Dependencies: Task 003-05
- [x] [R-01] [R-02] [R-03] [R-04] [R-05] [R-06] [R-07] [R-09] **Task 003-11** — Ledger closure,
  SEC-18 recheck record, final sweep, PR description (`[RELEASE]`)
  - Use Cases: UC-2, UC-3, UC-4
  - Description File: [003-11](../tasks/task-003-11-release-ledger-sec18.md)
  - Priority: Critical
  - Dependencies: Task 003-09, Task 003-10

### Release Gate (after Task 003-11)

The orchestrator runs these steps after Task 003-11 is `done`, after the operator's push and PR
authorization (rule 6). Every item blocks the merge.

- [x] [R-09] Local regression on the pull request head:
  - the three commands of rule 5;
  - `bash scripts/smoke-install-ts.sh`.
  - The Python install smoke runs in CI only. The gate 3 run ids of Python 3.12 and 3.14 cover it.
- [x] [R-09] AC-9.6: all 17 CI jobs pass on the pull request head. The PR description lists the
  run id.
- [x] [R-05] AC-5.2: `git diff --exit-code 0efbcf9 -- ci/locks/checkov.lock` exits 0 on the head.
- [x] [R-04] AC-4.3: `node scripts/run-parity.mjs` prints `compared=1658` and `corpus-items=1645`.
  After a rule 10 fix, it prints the totals that the orchestrator amended into AC-4.3.
- [x] [R-07] AC-7.3: TASK §4 holds the decision of Task 003-09. WI-18 holds the outcome of TASK
  §7.
- [x] [R-09] AC-9.7: every record edit of Task 003-11 names the CI run that proves its criteria.

TASK D-22: the tag `v0.3.0` sits on the last commit of the branch; the orchestrator pushes it,
merges the PR with a merge commit and creates the GitHub release.

## Schedule

<!-- contract:schedule -->

```json
{
  "schema": "plan-schedule/v1",
  "tasks": [
    {"id": "003-01", "title": "ReDoS sweep tool", "stage": "Stage 1 Tools and stubs", "est": 4, "deps": [], "status": "done"},
    {"id": "003-02", "title": "Stub spike harness", "stage": "Stage 1 Tools and stubs", "est": 3, "deps": [], "status": "done"},
    {"id": "003-03", "title": "C-2 rules in Python", "stage": "Stage 2 Rule C-2", "est": 4, "deps": [], "status": "done"},
    {"id": "003-04", "title": "C-2 in TS, vectors", "stage": "Stage 2 Rule C-2", "est": 4, "deps": ["003-03"], "status": "done"},
    {"id": "003-05", "title": "SEC-19 evidence run", "stage": "Stage 2 Rule C-2", "est": 3, "deps": ["003-01", "003-04"], "status": "done"},
    {"id": "003-06", "title": "Spike analyze.py", "stage": "Stage 3 Spike", "est": 3, "deps": ["003-02"], "status": "done"},
    {"id": "003-07", "title": "Spike export, run", "stage": "Stage 3 Spike", "est": 4, "deps": ["003-02"], "status": "done"},
    {"id": "003-08", "title": "Spike runs, report", "stage": "Stage 3 Spike", "est": 4, "deps": ["003-06", "003-07"], "status": "done"},
    {"id": "003-09", "title": "Go/no-go decision", "stage": "Stage 3 Spike", "est": 1, "deps": ["003-08"], "status": "done"},
    {"id": "003-10", "title": "Version, CHANGELOG", "stage": "Stage 4 Release", "est": 3, "deps": ["003-05"], "status": "done"},
    {"id": "003-11", "title": "Ledger, SEC-18, release", "stage": "Stage 4 Release", "est": 4, "deps": ["003-09", "003-10"], "status": "done"}
  ]
}
```

<!-- generated:plan-gantt-start -->

**Plan chart.** Each bar starts when its last dependency ends and lasts its estimate; the axis counts estimate hours from the start, not dates.

```mermaid
%%{init: {"look": "classic", "themeVariables": {"doneTaskBkgColor": "#C8E6C9", "doneTaskBorderColor": "#2E7D32", "activeTaskBkgColor": "#FFF3C4", "activeTaskBorderColor": "#F9A825", "taskBkgColor": "#FFFFFF", "taskBorderColor": "#9E9E9E", "critBkgColor": "#FFFFFF", "critBorderColor": "#C62828", "taskTextColor": "#212121", "taskTextDarkColor": "#212121"}, "gantt": {"barHeight": 16, "barGap": 4, "topPadding": 50, "fontSize": 12, "sectionFontSize": 12, "numberSectionStyles": 2, "useWidth": 900, "leftPadding": 190, "rightPadding": 311}, "themeCSS": ".grid .tick line { stroke-opacity: 0.25; } .activeText0.taskTextOutsideRight, .activeText1.taskTextOutsideRight, .activeText2.taskTextOutsideRight, .activeText3.taskTextOutsideRight, .activeCritText0.taskTextOutsideRight, .activeCritText1.taskTextOutsideRight, .activeCritText2.taskTextOutsideRight, .activeCritText3.taskTextOutsideRight, .doneText0.taskTextOutsideRight, .doneText1.taskTextOutsideRight, .doneText2.taskTextOutsideRight, .doneText3.taskTextOutsideRight, .doneCritText0.taskTextOutsideRight, .doneCritText1.taskTextOutsideRight, .doneCritText2.taskTextOutsideRight, .doneCritText3.taskTextOutsideRight, .activeText0.taskTextOutsideLeft, .activeText1.taskTextOutsideLeft, .activeText2.taskTextOutsideLeft, .activeText3.taskTextOutsideLeft, .activeCritText0.taskTextOutsideLeft, .activeCritText1.taskTextOutsideLeft, .activeCritText2.taskTextOutsideLeft, .activeCritText3.taskTextOutsideLeft, .doneText0.taskTextOutsideLeft, .doneText1.taskTextOutsideLeft, .doneText2.taskTextOutsideLeft, .doneText3.taskTextOutsideLeft, .doneCritText0.taskTextOutsideLeft, .doneCritText1.taskTextOutsideLeft, .doneCritText2.taskTextOutsideLeft, .doneCritText3.taskTextOutsideLeft { fill: #ffffff !important; mix-blend-mode: difference; }"}}%%
gantt
  accTitle: Plan chart
  accDescr: Each bar starts when its last dependency ends and lasts its estimate, the axis counts estimate hours from the start, not dates.
  dateFormat x
  axisFormat %Q
  tickInterval 2millisecond
  todayMarker off
  section Stage 1 Tools and stubs
    003-01 ReDoS sweep tool:done, t003x01, 0, 4ms
    003-02 Stub spike harness:done, t003x02, 0, 3ms
  section Stage 2 Rule C-2
    003-03 C-2 rules in Python:done, crit, t003x03, 0, 4ms
    003-04 C-2 in TS, vectors:done, crit, t003x04, 4, 4ms
    003-05 SEC-19 evidence run:done, crit, t003x05, 8, 3ms
  section Stage 3 Spike
    003-06 Spike analyze.py:done, t003x06, 3, 3ms
    003-07 Spike export, run:done, t003x07, 3, 4ms
    003-08 Spike runs, report:done, t003x08, 7, 4ms
    003-09 Go/no-go decision:done, t003x09, 11, 1ms
  section Stage 4 Release
    003-10 Version, CHANGELOG:done, crit, t003x10, 11, 3ms
    003-11 Ledger, SEC-18, release:done, crit, t003x11, 14, 4ms
```

Legend: green fill — done · red border — critical path.

Ready to start: none.

Critical path — 18 h by estimates, 5 of 5 tasks done, 0 h remaining: 003-03 → 003-04 → 003-05 → 003-10 → 003-11.

<!-- generated:plan-gantt-end -->

<!-- contract:coverage -->

## Use Case Coverage

| Use Case | Tasks |
| --- | --- |
| UC-1 | 003-03, 003-04, 003-10 |
| UC-2 | 003-01, 003-03, 003-04, 003-05, 003-10, 003-11, Release Gate |
| UC-3 | 003-11 |
| UC-4 | 003-02, 003-06, 003-07, 003-08, 003-09, 003-11 |
| UC-5 | none: the follow-up task of TASK D-18 |

Use cases of [TASK.md](../tasks/task-003-redos-residuals-decision-spike.md) §5:

- UC-1 Policy author adds a custom pattern.
- UC-2 Maintainer merges a change under CI.
- UC-3 Maintainer rechecks the checkov closure.
- UC-4 Operator decides on a decision-model prefilter.
- UC-5 Consumer runs a decision-model prefilter (follow-up task, TASK D-18).

## Acceptance Criteria Coverage

Every acceptance criterion of [TASK.md](../tasks/task-003-redos-residuals-decision-spike.md) §6 maps to at least one task. AC-8.1 to AC-8.8
belong to the follow-up task of TASK D-18.

| AC | Tasks | AC | Tasks |
| --- | --- | --- | --- |
| AC-1.1 | 003-03, 003-04 | AC-5.1 | 003-11 |
| AC-1.2 | 003-03, 003-04 | AC-5.2 | 003-11, Release Gate |
| AC-1.3 | 003-03, 003-04 | AC-5.3 | 003-11 |
| AC-1.4 | 003-03, 003-04 | AC-5.4 | 003-11 |
| AC-1.5 | not applicable (AD-14, rule 2) | AC-5.5 | 003-11 |
| AC-2.1 | 003-03, 003-04 | AC-5.6 | 003-11 |
| AC-2.2 | 003-03, 003-04 | AC-6.1 | 003-07, 003-08 |
| AC-2.3 | 003-03, 003-04 | AC-6.2 | 003-07, 003-08 |
| AC-3.1 | 003-03, 003-04 | AC-6.3 | 003-07, 003-08 |
| AC-3.2 | 003-03, 003-04 | AC-6.4 | 003-07 |
| AC-3.3 | 003-03, 003-04 | AC-6.5 | 003-02, 003-07, 003-08 |
| AC-3.4 | 003-03, 003-04 | AC-6.6 | 003-06, 003-08 |
| AC-3.5 | 003-03, 003-04 | AC-6.7 | 003-06, 003-08 |
| AC-4.1 | 003-03, 003-04 | AC-6.8 | 003-06, 003-08 |
| AC-4.2 | 003-03, 003-04 | AC-6.9 | 003-02, 003-07, 003-08 |
| AC-4.3 | 003-03, 003-04, Release Gate | AC-6.10 | 003-06, 003-08 |
| AC-4.4 | 003-01 | AC-6.11 | 003-07, 003-08 |
| AC-4.5 | 003-05 | AC-6.12 | 003-08 |
| AC-4.6 | 003-01 (generator), 003-05 | AC-6.13 | 003-06, 003-08 |
| AC-4.7 | 003-03, 003-04 | AC-7.1 | 003-08 |
| AC-4.8 | 003-01 (speed mode), 003-05 | AC-7.2 | 003-08 |
| AC-4.9 | 003-05 (lists), 003-11 (SEC-1 text) | AC-7.3 | 003-09, 003-11, Release Gate |
| AC-4.10 | 003-05 | AC-9.1 | 003-10 |
| AC-9.2 | 003-10, 003-11 (SEC-18 line) | AC-9.3 | 003-11 |
| AC-9.4 | every task, 003-11 (final sweep) | AC-9.5 | 003-10 |
| AC-9.6 | Release Gate | AC-9.7 | 003-11, Release Gate |

AC-1.5 applies only to a bundled rule rewritten under D-8. AD-14 (decisions on rule 2) states
that no rewrite is needed. A bundled rule that Task 003-03 or 003-04 rejects stops the task
(rule 11).

## CI Run Matrix

No per-task run ids. The first authorized run on the head (Task 003-11 step 1, all 17 jobs)
covers gates 2 to 5 of every earlier task. The Release Gate records the run of the final head.

## Notes

- **SEC-18 date.** TASK D-3 replaces the recheck "from 2026-12-08" with a read of the PyPI
  metadata on 2026-12-03. The note of AC-5.1 carries that read date.
  - No step of this plan waits for 2026-12-08.
  - Task 003-11 repeats the read on its own date (AC-5.6) and appends the result.
  - A Task 003-11 run on or after 2026-12-08 also covers the date that the record names today.
  - A trigger that fires is recorded, and the lock stays (TASK D-7).
- **Ledger edits.** Every record edit of TASK §7 lands in Task 003-11, after the CI run that proves
  its criteria. This holds for SEC-1, SEC-18, SEC-19 and WI-18 (AC-9.7).
- **R-08.** TASK D-18 moves the adapter out. On go, the follow-up task builds it from AD-16 with
  the engine snapshot, question and threshold of the decision. On no-go, WI-18 is dropped.
- **Retention (TASK D-16).** The operator deletes the (d) copies in the spike work directory
  after the decision of Task 003-09. Task 003-09 gives the command.
- **Not planned.**
  - any npm or PyPI publishing (TASK §3);
  - WI-18 step 3 (whip-insight WI-63) and the WI-18 gap 2 measurements (TASK §3);
  - the `ecdsa` half of SEC-18, an `asteval` override, a lock regeneration (TASK D-3, D-7).
