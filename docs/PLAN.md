# Development Plan: TASK 007 — Horizon weights v2.3.1 and the prefilter threshold 0.0441

- **Task ID:** 007 (`horizon-weights-and-threshold`). Base revision `c6a1f29`.
- **Specification:** [TASK.md](TASK.md).
- **Architecture:** [ARCHITECTURE.md](ARCHITECTURE.md), Index Mode. The delta is AD-21, AD-22 and the
  digest constants: [architecture-decisions.md](architectures/architecture-decisions.md),
  [data-model.md](architectures/data-model.md).
- **Branch:** `task-007-horizon-weights-and-threshold`, one pull request into `main`.

## Planning Rules

1. Tests come first. Each new test fails once on the old code, the old digest or the old threshold.
2. No text of a dataset and no figure of the operator's private set enters the repository.
3. The default weights and the default threshold change in one commit.
4. Tag, merge and GitHub release wait for the operator.

## Schedule

<!-- contract:schedule -->

```json
{
  "schema": "plan-schedule/v1",
  "tasks": [
    {"id": "007-01", "title": "Group names of the probe", "stage": "Probe", "est": 1, "deps": [], "status": "done"},
    {"id": "007-02", "title": "Weights and threshold", "stage": "Default", "est": 3, "deps": [], "status": "in-progress"},
    {"id": "007-03", "title": "Release 0.5.0 documents", "stage": "Release", "est": 2, "deps": ["007-01", "007-02"], "status": "not-started"}
  ]
}
```

<!-- generated:plan-gantt-start -->
<!-- generated:plan-gantt-end -->

## Task Sequence

- [x] **007-01** — [Group names of the probe](tasks/task-007-01-impl-probe-group-names.md). RTM: R-03.
- [ ] **007-02** — [Weights and threshold](tasks/task-007-02-impl-weights-and-threshold.md).
  RTM: R-01, R-02.
- [ ] **007-03** — [Release 0.5.0 documents](tasks/task-007-03-release-version-changelog.md).
  RTM: R-04.

## RTM Coverage

| RTM | Tasks |
| --- | --- |
| R-01 | 007-02 |
| R-02 | 007-02 |
| R-03 | 007-01 |
| R-04 | 007-03 |
