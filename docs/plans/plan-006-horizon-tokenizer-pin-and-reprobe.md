# Development Plan: TASK 006 — Horizon tokenizer pin and detector re-probe

- **Task ID:** 006 (`horizon-tokenizer-pin-and-reprobe`). Base revision `97817e3`.
- **Specification:** [TASK.md](../tasks/task-006-horizon-tokenizer-pin-and-reprobe.md).
- **Architecture:** [ARCHITECTURE.md](../ARCHITECTURE.md), Index Mode. The delta is AD-19 and the digest
  constants: [architecture-decisions.md](../architectures/architecture-decisions.md),
  [data-model.md](../architectures/data-model.md).
- **Branch:** `task-006-horizon-tokenizer-pin-and-reprobe`, one pull request into `main`.

## Planning Rules

1. The criterion of TASK §6 is written before the first scoring run and does not change after it.
2. Tests come first. Each new test fails once on the old code or the old digest, and the hand-back
   names that failure.
3. No text of a dataset and no text of a conversation is printed.
4. Commit, push and pull request wait for the operator.

## Schedule

<!-- contract:schedule -->

```json
{
  "schema": "plan-schedule/v1",
  "tasks": [
    {"id": "006-01", "title": "Tokenizer digest v2.2.2", "stage": "Pin", "est": 3, "deps": [], "status": "done"},
    {"id": "006-02", "title": "Probe harness", "stage": "Probe", "est": 4, "deps": ["006-01"], "status": "done"},
    {"id": "006-03", "title": "Probe run and report", "stage": "Probe", "est": 3, "deps": ["006-02"], "status": "done"}
  ]
}
```

<!-- generated:plan-gantt-start -->
<!-- generated:plan-gantt-end -->

## Task Sequence

- [x] **006-01** — [Tokenizer digest v2.2.2](../tasks/task-006-01-security-tokenizer-digest.md).
  RTM: R-01.
- [x] **006-02** — [Probe harness](../tasks/task-006-02-impl-probe-harness.md). RTM: R-02.
- [x] **006-03** — [Probe run and report](../tasks/task-006-03-research-probe-run-report.md). RTM: R-03.

## RTM Coverage

| RTM | Tasks |
| --- | --- |
| R-01 | 006-01 |
| R-02 | 006-02, 006-03 |
| R-03 | 006-03 |
