# Project

Project-specific agent instructions live in this file.

The agentic-development framework is imported via `CLAUDE.local.md`.

## Local Rules

Lessons of the TASK 003 retro (2026-12-04) and the TASK 004 retro (2026-12-09: rules 10 and 11, the
probe of rule 8). They hold for every task in this repository.

1. **Subagent working directory.** A subagent starts in the session's current directory. Keep the
   session in the main checkout. Every subagent brief names the absolute repository path and makes
   `cd` to it the first step. A worktree path goes into a brief only for work on that worktree's
   branch.
2. **Mutants near network code.** Mutants of code that guards network access (loopback checks, URL
   validation, proxy settings) run under an in-process egress guard. The guard raises before any
   socket call to a non-loopback host.
3. **Operator commands.** Before a task file hands a command to the operator, run it once on
   synthetic data, or check each flag against the script's argument parser. One flag can take one
   value or many; the parser decides.
4. **CI runs as evidence.** `ci.yml` cancels an in-progress `pull_request` run when the branch gets
   a new push. Do not push to a pull request branch while a run that a record names as evidence is
   in progress. A pushed `v*` tag starts a new run on the same commit, and the protection of `main`
   blocks the merge until that run passes.
5. **Decision ids.** A task file refers to a decision it will record as "the next free D-number of
   TASK §4", not as a fixed id. The executor takes the number when it writes the entry.
6. **PLAN schedule.** A commit that changes a task checkbox in `docs/PLAN.md` also sets that
   task's `status` in the schedule block (`done`, `in-progress`). Then run `plan_gantt.py` of
   `.agent/skills/mermaid-authoring-guidelines/scripts/` with `docs/PLAN.md --write docs/PLAN.md`.
   Its `--check` compares the chart with the schedule block only, not with the checkboxes.
7. **Timing runs.** Before a ReDoS timing run, read the host load (`uptime` and the top CPU
   processes) and ask the operator to stop heavy processes. Re-time every result with a growth
   ratio from 5.0 to 7.0 on a quiet host before it is reported as meeting or missing the bar.
8. **Spike ports.** `python/tests/test_decision_spike.py` binds ports 8790, 8792 and 8093. Before
   a local regression, check that no process listens on them, with a loopback connect that has a
   timeout (`nc -z -G 2 127.0.0.1 <port>`); `lsof` can hang for minutes on this host. Run no
   probe while a spike test runs: a stray connection fails its teardown. While the playground or
   the Horizon sidecar runs, postpone the regression.
9. **Mutant evidence.** A review that runs mutants records the ids of the failing tests or corpus
   rows of each mutant, not only their count. A later task may need the ids, and scratch
   directories do not last.
10. **Subagent briefs.** A brief quotes each command and rule it relies on; a rule number alone is
    not enough. It also states: no amend, a fix is a new commit; commit only after
    `check_positional_refs.py --all docs` reports 0 errors; every wait has a timeout and also
    matches the failure output.
11. **Verify before recording.** A claim of a reviewer, developer or architect about code is checked
    in the code before it enters a record, a binding note or an architecture document. A probe or
    mutant is quoted, not paraphrased.
