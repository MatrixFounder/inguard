# Task 003-09: The Operator's Go/No-Go Decision and Its Record

## Use Case Connection

- UC-4: Operator decides on a decision-model prefilter
- RTM: R-07
- Acceptance criteria: AC-7.3 (the TASK §4 record). The WI-18 record lands in Task 003-11
  (TASK §7).

<!-- contract:goal -->

## Task Goal

Obtain the operator's go, no-go or defer decision on the report of Task 003-08 and record it in
the Decision form, so that the release task and a possible follow-up task have one source.

## Source (d) Constraints

- Source (d) is the whip-insight transcript sample of TASK D-16.
- The orchestrator and every subagent open no (d) file and run no (d) step. The deletion of step 4
  is an operator step.
- They read no console or log output of the local-only playground process or of the Horizon
  sidecar. Their scripts call the HTTP APIs of those processes for sources (a), (b), (c) and (e)
  only (AD-15).
- The (d) run records and the (d) score file are (d) files. The orchestrator reaches them only
  through `analyze.py`. A failure of `analyze.py` on them is debugged with synthetic records,
  never by opening them.
- No test reads the spike work directory.
- The decision record holds aggregates only, as the report does (AC-6.10).
- Cloud runs use sources (a), (b), (c) and (e) only. This task starts no run.
- A change to a tracked playground file is proposed to the operator first. This task changes no
  playground file.
- The go criterion is TASK D-15, registered before the first cloud run. The operator decides. A go
  opens the follow-up task of TASK D-18. This plan builds no adapter.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `docs/TASK.md` §4

- One Decision entry, `D-21`, in the form of the entries above it: date, `operator`, the
  operator's words, the decision, the rejected options, **Why**.
- On go, it names (AC-7.3, ARCHITECTURE AD-16):
  - the engine snapshot;
  - the question: its `questions.json` key and sha256, and the bundled question `<id>` that the
    follow-up task ships;
  - the threshold of AC-6.8;
  - the tokenizer that the follow-up task documents;
  - the (e1) recall drop, the (e2) recall, and `floor(30000 / p95)` windows per run.
- On defer, it names the bar that was missed and the measurement that would settle it.
- On no-go, it names the bars that were missed.
- When the operator replaces the D-15 criterion (TASK §8, OQ-2), the entry quotes the new
  criterion. The report then shows the result under both.

#### File: `docs/research/wi-18-decision-model-spike.md`

- A closing section: the decision, its date and the D-21 reference. When the criterion was
  replaced, the results under both criteria.

### Draft for Task 003-11

- The WI-18 text of TASK §7 for the outcome: go → `open`, the follow-up task as the next step and
  step 3 as whip-insight WI-63; no-go → `dropped`; defer → `open`. Each links the report.
- On no-go, the list of mentions of the adapter to remove (Task 003-11).

## Execution Sequence

1. **X, request.** The orchestrator gives the operator the report link, the D-15 result per
   snapshot, the verdict of `analyze.py`, and the recommendation. It asks for go, no-go or defer.
   It suggests no answer beyond the recommendation of the report.
2. **O, decision.** The operator answers in their own words.
3. **X, record.** The executor writes D-21 and the report section, and drafts the WI-18 text.
4. **O, retention (TASK D-16).** After the decision, in the operator's terminal with the
   variables of Task 003-08 step 2:

   ```bash
   rm -rf "${SPIKE_WORK_DIR:?}/windows/d" "${SPIKE_WORK_DIR:?}/local-data/datasets/wi18-d-"*
   ```

   `${SPIKE_WORK_DIR:?}` stops the command when the variable is unset or empty, so no path
   resolves to the file system root. The operator confirms that the command ran.

   The (d) run records and the (d) score file stay: they hold item ids, labels, answers and
   scores, no text. When the operator states another retention, the record of step 3 quotes it.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-7.3):** TASK §4 holds D-21 in the Decision form; on go it names the snapshot,
   the question and the threshold.

### Unit Tests

None. The task records a decision.

### Regression Tests

- `npm run build && CI=true npm test` (source hygiene covers `docs/`)

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-7.3, TASK part: D-21 is in TASK §4 with the operator's words.
- [x] The report closes with the decision.
- [x] The WI-18 text for Task 003-11 is drafted.
- [x] The operator confirmed the retention step, or stated another retention.

## Hand-back Evidence

- The operator's answer, quoted.
- The D-21 text and the report section.
- The WI-18 draft and, on no-go, the list of adapter mentions.
- The operator's confirmation of step 4.

## Notes

- `[DECISION]`, single task (PLAN rule 1).
- The decision is D-21: D-19 and D-20 record operator decisions taken during Task 003-08.
- The decision waits for the operator. Task 003-10 depends on Task 003-05 only and does not
  wait for it. Task 003-11 does.
