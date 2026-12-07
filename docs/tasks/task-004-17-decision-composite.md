# Task 004-17: The Operator's Decision, WI-18 Record, AD-16 Status Line

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (step 8, postconditions).
- RTM: R-08, R-10.
- Acceptance criteria: AC-8.3 (what a go records), AC-8.5, AC-8.6, AC-10.2 (AD-16 status line),
  AC-10.4.

<!-- contract:goal -->

## Task Goal

Record the operator's go, defer or no-go in TASK §4, in WI-18 and in the AD-16 status line, and
start the retention of the (d) copies.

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

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `docs/TASK.md`

- §4 gains the decision in the Decision form, with the next free D-number of TASK §4 (Local Rule
  5): date, operator, the quoted words, what it decides, what was rejected.

#### Files: the WI-18 record and `docs/BACKLOG.md`

The record is `docs/backlog/wi-18-decision-model-detector-as-a-cheap-l2-prefilter.md`.

- A status block that names TASK 004 and its outcome, by TASK §7:
  - go: mode, engine snapshot, both final thresholds, the question sha256 and both suffix sets
    (AC-8.3); TASK 005 is the next step, the adapter task after it;
  - defer: the open measurements; TASK 005 takes the deferred variant as the input of its
    measurement 6 (TASK D-12);
  - no-go: `open` until TASK 005 reports the judge role (AC-8.5, TASK D-12).
- The index line in `docs/BACKLOG.md` changes with the record. No other record changes (AC-10.4).

#### File: `docs/architectures/architecture-decisions.md`

- AD-16, status line of TASK 004: the clause "Outcome: pending the operator's decision" becomes
  the outcome, go, defer or no-go, with the D-number. No other AD text changes here.

#### File: `docs/research/wi-18-composite-and-or.md`

- A closing line with the operator's decision and its D-number.

## Execution Sequence

1. **X, the question.** X gives the operator the recommendation of Task 004-16, its numbers and
   the list of AC-8.3 and AC-8.4. X asks for go, defer or no-go.
2. **X, records.** X writes the four edits above with the operator's words.
3. **X, commit.** Before it: the key search of PLAN rule 13. Commit message:
   `docs(task-004-17): operator decision on the composite, WI-18 and AD-16 status`.
4. **O-1, retention (TASK D-8).** A (d) step, so O runs it (PLAN rule 10). After the commit of
   Task 004-16, in a terminal with the variables of PLAN rule 11:

   ```bash
   rm -rf "${SPIKE_WORK_DIR:?}/windows/d"
   rm -rf "${SPIKE_WORK_DIR:?}/local-data/datasets/wi18-d-"*
   ```

   `${SPIKE_WORK_DIR:?}` stops each command when the variable is unset or empty. zsh prints
   `no matches found` for the second line when no copy is left. O confirms that the commands ran.
   The (d) run records and the (d) score file stay, as in Task 003-09.
5. **X, regression and close.** The steps of PLAN rule 5. Then the PLAN checkbox and
   `status: done`, then `plan_gantt.py --write`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-8.6):** TASK §4 and WI-18 name the same outcome and D-number.
2. **TC-E2E-02 (AC-10.4):** `git diff` of `docs/backlog/` and `docs/BACKLOG.md` touches WI-18
   and its index line only.
3. **TC-E2E-03 (AC-10.2):** the AD-16 status line names TASK 004 and the outcome.

### Unit Tests

None: no code changes.

### Regression Tests

- The steps of PLAN rule 5.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-8.6: the decision is in TASK §4 in the Decision form, with the next free D-number, and
  in WI-18.
- [ ] AC-8.3 or AC-8.5: the WI-18 block follows the outcome.
- [ ] AC-10.2: the AD-16 status line names this task and its outcome.
- [ ] AC-10.4: WI-18 changes only as TASK §7 states.
- [ ] O confirmed the retention commands.

## Hand-back Evidence

- The operator's words, the D-number and the commit id.
- O's confirmation of the retention step.

## Notes

`[DECISION]`. Reading: the retention of TASK D-8 starts "after the report of this task is
committed", so O-1 follows the commit of Task 004-16, not this task's commit.
