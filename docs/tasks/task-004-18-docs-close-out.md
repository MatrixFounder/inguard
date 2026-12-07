# Task 004-18: Document Sweep, AC-10.3 Check, PR Description

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (postconditions).
- RTM: R-09, R-10.
- Acceptance criteria: AC-10.1, AC-10.2 (AD-15 check), AC-10.3, AC-9.6 (via the Release Gate).

<!-- contract:goal -->

## Task Goal

Check that the documents describe the built state, confirm that no shipped file and no version
changed, and write the pull request description with the plan-level additions.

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

#### File: `eval/.AGENTS.md`

- Final sweep against the code: the `_spike.py`, `export.py`, `horizon.py`, `run.py`,
  `analyze.py` and `timing.py` entries; the work directory line gains `timing/`,
  `composite-data/` and `registry.composite.yaml`; no line states the budget 1.0 or the tag
  `wi18-spike` for `run.py` (AC-10.1).

#### File: `python/tests/.AGENTS.md`

- The `test_decision_spike.py` entry names the TASK 004 tests by task.

#### Files: `docs/architectures/system-architecture.md` §3.3, `security.md` §7.2, AD-15

- Check only. Each already describes the target state of TASK 004. A difference between them and
  the code goes to the architect through X; no task edits them to match code (PLAN rule 15).
- `technology-stack.md` §6.5 changes only if a new tool was used (AC-10.1). None is planned.

## Execution Sequence

1. **D-1, sweep.** D compares each `eval/.AGENTS.md` entry with its script, and fixes the entry.
2. **D-2, architecture check.** D lists, for system-architecture §3.3, security §7.2 and AD-15,
   each statement about TASK 004 and the code line that holds it. A statement without a line goes
   to X as a finding.
3. **D-3, AC-10.3.** From `$INGUARD_DIR`:

   ```bash
   git diff --exit-code 2124479 HEAD -- package.json package-lock.json pyproject.toml \
     CHANGELOG.md ts python/inguard
   ```

   Exit 0.
4. **D-4, PR description.** It holds:
   - the summary of TASK 004 and the operator's decision with its D-number;
   - the plan-level additions of PLAN rule 16, each with its routing (architect, TASK author, or
     PR notes only);
   - the AC-8.1 note: the archive-link fix of the planning commit is not the AC-8.1 change.
     Task 004-13 checked AC-8.1 with a diff from the planning commit (PLAN rule 16).
   - the mutant tables of the code tasks with their failing test ids (Local Rule 9);
   - the evidence CI run ids.
5. **D-5, commit.** Before it: the key search of PLAN rule 13. Commit message:
   `docs(task-004-18): document sweep and PR description`.
6. **D-6, regression and close.** PLAN rule 5. Then, in one commit:
   - the PLAN checkbox and `status: done` of 004-18, then `plan_gantt.py --write`;
   - each RTM row R-01 to R-08 of the PLAN whose tasks are all `done` gets `[x]`. R-09 and R-10
     name the Release Gate; X ticks them with the gate items (PLAN, Release Gate).
   - Commit message: `docs(task-004-18): close 004-18; RTM rows R-01 to R-08 checked`.

   The Release Gate of the PLAN follows.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-10.3):** the command of D-3 exits 0.
2. **TC-E2E-02 (AC-10.1):** `grep -n "1.0" eval/.AGENTS.md` shows no budget line of `run.py`;
   `grep -n "wi18-spike" eval/.AGENTS.md` shows only the TASK 003 partition and mode.
3. **TC-E2E-03 (AC-10.2):** AD-15 states the second suffix, the cross-fitting rule, the cap 0.60
   USD with its tag, and the R-06 process in its bullet "Two playground processes".

### Unit Tests

None: no code changes.

### Regression Tests

- The steps of PLAN rule 5.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-10.1: `eval/.AGENTS.md`, system-architecture §3.3 and security §7.2 describe the new
  datasets, the composite computation and the local latency run.
- [ ] AC-10.2: AD-15 and the AD-16 status line hold the TASK 004 statements.
- [ ] AC-10.3: no version change, no CHANGELOG entry, no change to `ts/` or `python/inguard/`.
- [ ] The PR description lists the plan-level additions and the mutant evidence.
- [ ] The RTM rows R-01 to R-08 of the PLAN are checked.
- [ ] Full regression passes.

## Hand-back Evidence

- The output of D-2 and D-3.
- The PR description text.

## Notes

`[DOCUMENTATION]`. The Release Gate of the PLAN runs after this task.
