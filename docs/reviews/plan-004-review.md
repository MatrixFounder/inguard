# Plan Review: TASK 004 (`decision-composite-and-or`)

- **Artifacts:** [plan-004](../plans/plan-004-decision-composite-and-or.md) and `docs/tasks/task-004-*.md`.
- **Specification:** [task-004](../tasks/task-004-decision-composite-and-or.md). **Architecture:** AD-15, AD-16, AD-18 of
  [architecture-decisions.md](../architectures/architecture-decisions.md).
- **Loop:** `plan-review`, at most 2 rounds (`.agent/workflows/02-plan-implementation.md`).

## Round 1

- **Date:** 2026-12-07
- **Reviewer:** Plan Reviewer (subagent, read-only)
- **Tree fingerprint:** `6b2d0441a99d`, quoted by the reviewer; recomputed by the orchestrator on
  return: `6b2d0441a99d` (equal).
- **Status:** REJECTED. No BLOCKING item; 5 MAJOR, 15 MINOR.

### Evidence (run by the orchestrator before the spawn)

- Register scan `scan_register.py docs/PLAN.md docs/tasks/task-004-*.md --sections --terms
  docs/ARCHITECTURE.md`: `0 warn / 39 info — advisory, exit 0`; every DETECTORS row `live`.
  The reviewer read every worklist section: the `head` infos are literal git heads; each
  `sentence_near_limit` info carries one claim.
- Resolver `check_positional_refs.py --all`: `OK: 14 of 14 reference(s) in 19 document(s) resolve
  against the working tree.`; `note: path:line — 3 with a referent, 0 without (not examined)`.
  The reviewer checked the three referents (`run.py:35`, `export.py:345@17b14ca`, `analyze.py:251`).
- `validate.py --mode plan`: `Success: All 10 requirements covered in PLAN.md.`
- `plan_gantt.py docs/PLAN.md --check docs/PLAN.md`: `docs/PLAN.md: plan chart is current`, exit 0.
  Schedule valid; all 18 tasks `not-started`; chart current (18 tasks, chart required).
- Figures: no hand-drawn figure; the only mermaid fence is the generated one (*not examined*).
- `skill-session-state` §3 skipped by the reviewer: it needs an execution tool.

### Use Case Coverage

- **UC-1:** step 1 → 004-01; step 2 → 004-02, 004-06, 004-07, 004-08, 004-10, 004-11, check run
  004-13; step 3 → 004-07, 004-11, 004-13; step 4 → 004-08, 004-13; step 5 → 004-03, 004-05,
  runs 004-14; step 6 → 004-09, 004-15; step 7 → 004-10, 004-08, 004-16; step 8 → 004-16, 004-17.
  A1 → 004-01 step 5, 004-13 step 5; A2 → 004-13 step 6, 004-14, 004-15; A3 → 004-04, 004-14
  O-5/O-6; A4 → 004-15; A5 → 004-11 anchors, 004-13 step 5.
- **UC-2:** steps 1–4 → 004-02, 004-06, 004-07, 004-11, runs in 004-13 and 004-16; A1 → 004-06;
  A2 → 004-07 (T-6).
- **UC-3:** steps 1–6 → 004-15 O-1 to O-9, 004-09, 004-10; A1 → 004-09, 004-10; A2 → 004-15 O-3,
  O-4; A3 → 004-09, 004-15; A4 → 004-04, 004-15 O-7; A5 → 004-15 O-7, 004-06.
- **Tests:** T-1, T-2, T-3, T-4, T-6, T-8, T-9, T-11 → 004-07; T-5 → 004-11 (MAJOR-4); T-7 →
  004-08; T-10 → 004-01; T-12 → 004-04; AT-1 → 004-05; AT-2, AT-3, AT-8 → 004-06; AT-4, AT-7 →
  004-09; AT-5 → 004-10; AT-6 → 004-05 and 004-11.
- **Acceptance criteria:** each of AC-1.1 to AC-10.4 maps to a task with a step or a test.

### Structure Verification

- **Stub-First:** PASS. 004-02 and 004-03 precede 004-04 to 004-11. 004-01 is a justified
  exception: TASK AC-1.1 needs the fold procedure in the criterion commit and nothing composite
  before it.
- **Stub scope:** PASS. 004-03 leaves `BUDGET_USD` at 1.0; 004-04 sets 0.60.
- **Atomicity:** PASS with one risk (MINOR-12). **Dependencies:** PASS, one missing edge (MINOR-5).
- **Disjoint scope:** one overlap, the variant cap in 004-08 and 004-11 (MAJOR-3).
- **`tdd-strict`:** 004-01, 004-04, 004-05, 004-06; tests first in 004-07 to 004-11.
- **Local Rules 1–9:** carried (rule 1: PLAN rule 4; 2: PLAN rule 12, 004-09; 3: 004-01 step 4,
  004-12; 4: PLAN rule 6; 5: 004-17; 6: PLAN rule 14; 7: load-record part in 004-15; 8: PLAN
  rule 5; 9: the mutant lists).
- **Pin edits (AD-18 rule 11):** each sits in the commit of the code it pins; exception MAJOR-2.
- **Planner's readings (PLAN rule 16):** sound, except the X→O role change (MAJOR-5).

### BLOCKING

None.

### MAJOR

1. **The 004-12 dry run can write into the real spike work directory and run a destructive
   command against it.** `task-004-12…md:65-72`, `:105-106`; `task-004-17…md:74-75`;
   `export.py:416@5ed1917`. Step 3 runs `export.py data --source a|b` without `--work-dir`, which then
   defaults to the real `~/.local/share/inguard-wi18-spike`. Step 2 overrides `SPIKE_WORK_DIR` in
   prose only; the dry run of 004-17 O-4 (`rm -rf "${SPIKE_WORK_DIR:?}/windows/d"`) could delete the
   real (d) copies before the 004-16 report commit. Fix: an `env.sh` in `$DRY_DIR` with
   `export HOME="$DRY_DIR/home"` before the PLAN rule 11 lines; a guard that stops unless
   `SPIKE_WORK_DIR`, `PLAYGROUND_DIR` and `COMPOSITE_DATA_DIR` start with `"$DRY_DIR/"`; source it
   in every invocation of steps 3–6; `--work-dir "$SPIKE_WORK_DIR"` on both export lines; normal
   `HOME` only for the step-9 commit.
2. **Strict `xfail` on tests that already pass makes the red commit fail the suite.**
   `PLAN.md:41-46@5ed1917`; TC-UNIT-03 of 004-01 (`:173-176`); TC-E2E-03 and TC-UNIT-05 of 004-05
   (`:100-102`, `:115-116`); possibly TC-UNIT-04 of 004-06 (`:109`). Fix: name such tests as
   unmarked pin tests or move them to the green commit; give TC-UNIT-04 of 004-06 a record with
   both tags; PLAN rule 2: run the new tests once without markers before the red commit; a test
   that passes carries no marker and the hand-back lists it as a pin.
3. **The variant cap is owned twice, and the 004-08 test cannot turn green in 004-08.**
   `task-004-08…md:66-67`, `:113`, `:124`, `:139`; `task-004-11…md:64`; `task-004-02…md:46-65`.
   Fix: 004-02 stubs `variants(engine_ids) -> list` with a defined stop above `MAX_VARIANTS`;
   004-08 implements and unit-tests it; 004-11 calls it and maps the stop to exit 1 with an e2e
   test of the exit code.
4. **T-5 does not require a full composite run, so the privacy test can pass vacuously.**
   `task-004-11…md:94-95`, `:122-129`, `:154`. With the real `ANCHORS` on synthetic data the mode
   stops at the anchor check. Fix: T-5 and AT-6 run in-process through
   `an._spike.guarded_main(an.main, argv, always_d=True)` with `an.ANCHORS` replaced and `capfd`,
   and assert exit 0 and JSON keys beyond `schema` and `anchors`.
5. **The X→O role change contradicts the approved TASK.** `PLAN.md:107-117@5ed1917` (rule 8) adds "No
   agent makes a network call to a provider or spends money" and cites TASK §2.3, AC-9.1, AD-15,
   AD-18 rule 12, which do not state it. `PLAN.md:129-139@5ed1917`, `:216` move every real-data step to O.
   `TASK.md:161-163@5ed1917` has the orchestrator run the local R-05 run; `TASK.md:414-418@5ed1917` UC-1 steps
   2–5; `architecture-decisions.md:666-667`, `:676-677`; TASK 003-08 had X run the cloud runs and
   `analyze.py`. Fix proposed: put the reading to the operator before 004-01, or align the plan.

### MINOR

1. `PLAN.md:17@5ed1917` says 57 estimate hours; the schedule sums to 58.
2. TC-UNIT-09 of 004-07 (`:116-118`, `:145`) cannot catch the `round` mutant with 84 negatives;
   use 87 negatives with a 9-FP candidate of higher recall.
3. `timing.py` prints `dataset=<name>`, which `LINE_RE` rejects, while TC-E2E-02 of 004-09
   requires every line to match (`task-004-09…md:53-55`, `:94-95`).
4. The `or-jev-1.14` anchor of 004-11 (`:56-63`) does not say the stage-2 threshold is the AC-6.8
   threshold that `_threshold` computes (print 0.1400); the `or-clef` row uses `t_D = 0.5`.
5. 004-10 TC-UNIT-08 and TC-UNIT-10 assert 004-08 bar verdicts without a dependency on 004-08;
   the R-06 `items_sha256` check has no function name.
6. The 004-12 dry run omits 004-14 O-8 and O-9, does not set `SCREENED_CLOUD`, and expects `0.50`
   at 004-14 O-4 although the synthetic `_record` default cost is 0.01.
7. The planning commit has no owner, no time, and an incomplete content list (`PLAN.md:22-24@5ed1917`).
8. No task ticks the RTM checkboxes (`PLAN.md:225-240@5ed1917`) or the Release Gate checkboxes
   (`:373-379`).
9. No command records the host (AC-6.1); add `sw_vers -productVersion; sysctl -n hw.model
   machdep.cpu.brand_string` to 004-15 O-1.
10. TC-UNIT-03 of 004-04 (`:116-117`) names "an empty set of directories"; `--runs-dir` is
    required, so "one empty runs directory".
11. The report's spend figure comes from the two-decimal `--print-budget`; add `spend_usd` of the
    `wi18-composite` records to `composite_records`.
12. 004-07 (6 functions, 17 tests, 10 mutants) and 004-11 (13 steps, 10 tests) are at or over the
    4 h bound; consider splitting 004-07.
13. Stub signatures are elided in `task-004-02…md:63-65`; give full signatures matching 004-10.
14. 004-13 skips the PLAN rule 5 regression (`task-004-13…md:119-121`).
15. The "no (d) id" check of 004-16 (`:128`) has no command; add a `grep -nE
    '\bd-(ru|en)-[0-9]+'` over the report and its JSON, which must print nothing.

### Final Decision (round 1)

REJECTED, revise for round 2. `{"review_file": "docs/reviews/plan-004-review.md",
"has_critical_issues": true}`

### Orchestrator dispositions (round 1)

- **MAJOR-5, accepted; fix = align the plan with the approved TASK.** The sentence "No agent makes
  a network call to a provider or spends money" came from the orchestrator's planning brief. It
  carried a constraint of the documentation-phase agents into the plan. No approved text states
  it. The fix restores the roles of TASK UC-1, UC-3, §2.2, AD-15 and AD-18 as TASK 003-08 ran
  them: X runs `analyze.py`, `export.py`, `horizon.py`, the cloud process and the cloud runs, the
  local R-05 run of `f` and `timing.py`; O starts the processes that TASK 003 gave to O (sidecar,
  local-only process), reads the host load, and runs every (d) step. With no departure from the
  TASK, no operator decision is needed.
- **MAJOR-1 to MAJOR-4:** accepted as proposed.
- **MINOR-1 to MINOR-15:** accepted; each is fixed in round 2 (retry-limit policy: every MINOR is
  fixed in the same wave). MINOR-12: 004-07 splits into two tasks with the suffixes `a` and `b`
  (precedent `task-002-27a`, `task-002-27b`), so no other task is renumbered; 004-11 is split the
  same way when its revised scope still exceeds 4 h.

## Round 2

- **Date:** 2026-12-07
- **Reviewer:** Plan Reviewer (subagent, read-only; the round-1 reviewer, resumed)
- **Tree fingerprint:** `e1dbec6e73c0`, quoted by the reviewer; recomputed by the orchestrator on
  return: `e1dbec6e73c0` (equal).
- **Status:** APPROVED WITH COMMENTS. No BLOCKING, no MAJOR; 6 new MINOR.

### Evidence (run by the orchestrator before the spawn)

- Register scan over `docs/PLAN.md docs/tasks/task-004-*.md`: `0 warn / 44 info — advisory,
  exit 0`; all 9 DETECTORS rows `live`.
- Resolver: `OK: 14 of 14 reference(s) in 21 document(s) resolve against the working tree.`;
  `note: path:line — 3 with a referent, 0 without (not examined)`.
- `validate.py --mode plan`: `Success: All 10 requirements covered in PLAN.md.`
- `plan_gantt.py --check`: `docs/PLAN.md: plan chart is current`, exit 0.
- Figure lint: not run; no hand-drawn figure. No home path; no authored line over 100 characters.

### Round-1 items

All 20 closed: MAJOR-1 (`task-004-12…md:37-41`, `:51-78`, `:114-116`, `:121-123`, `:131-135`);
MAJOR-2 (`PLAN.md:53-59@5ed1917`, pins checked against the base code; `task-004-06` TC-UNIT-04 rewritten
to fail on base); MAJOR-3 (`task-004-08` single owner of the variant cap; `task-004-11b…md:49-51`
maps the stop to exit 1); MAJOR-4 (`task-004-11b…md:90-92`, `:120-132`); MAJOR-5 (`PLAN.md:149-181@5ed1917`
matches TASK UC-1, UC-3, §2.2, §2.3, AD-15, AD-18 rule 7 and TASK 003-08 steps 1–18; no "spends
money" sentence remains); MINOR-1 to MINOR-15 closed at the lines the planner named.

### Checks named in the brief

- X/O split: holds (sidecar stop by X after R-06, UC-3 step 6; by O after R-05, TASK 003-08
  step 11; no step has X read a console).
- Dry-run isolation: holds; `--work-dir` defaults follow the overridden `HOME`.
- Splits 07a/07b, 11a/11b: dependency order, stub-first, atomicity (all ≤ 4 h) and coverage tables
  agree. Schedule: dependencies equal the sequence; all `not-started`; 63 h, critical path 46 h.

### Use Case Coverage (round 2)

- **UC-1** → 004-01, 03, 04, 05, 08, 11a, 12 to 18.
- **UC-2** → 004-01, 02, 06, 07a, 07b, 08, 10, 11a, 11b, 13, 16.
- **UC-3** → 004-03, 04, 09, 10, 12, 15.

### BLOCKING

None.

### MAJOR

None.

### MINOR

1. **Stub tests are never retired when logic lands.** `PLAN.md:64-84@5ed1917` (rule 3) omits the stub
   tests that each green commit turns red: TC-STUB-03 of 004-02 (`task-004-02…md:164`) at 06,
   07a, 07b, 08, 10, 11a, 11b; TC-STUB-02 of 004-02 (`:158-160`) at 11a; TC-STUB-03 and
   TC-STUB-04 of 004-03 (`task-004-03…md:125-128`) at 004-04; TC-STUB-05 (`:129-130`) at 004-05;
   TC-STUB-02 (`:120-121`) at 004-09. Fix: a rule-3 bullet that each green commit retires or
   narrows the stub assertions of what it implements, as Tasks 003-06 and 003-07 did; name the
   retired test in each task's green-commit line.
2. **The scope of `spend_usd` and the record times is unstated.** `task-004-11b…md:69-77`,
   `PLAN.md:256-258@5ed1917`. Read as the latest-record partition, a repeat run drops the first run's
   cost, the report figure falls below the `run.py` sum, and a superseded record moves
   `first_record_epoch`. Fix: the four values read every record whose `tags` hold
   `wi18-composite`, the set `run.py` sums; add TC-UNIT-04 and TC-UNIT-02 cases (two records of
   one pair both count; a both-tag record counts; a superseded earlier record sets
   `first_record_epoch`) and the mutant "latest records only".
3. **Lost `env.sh` drops the spend inputs.** `PLAN.md:202-206@5ed1917`. A rebuilt `env.sh` resets
   `UNRECORDED_USD` to 0 and loses the `SCREENED_*` arrays; `task-004-15…md:52-53`, `:65` read an
   unset `SCREENED_CLOUD` as empty (UC-1 A2). Fix: rebuild `SCREENED_*` from the `screen` of the
   004-13 JSON and `UNRECORDED_USD` from O's statements in the 004-14 and 004-15 hand-backs; in
   004-14 step 1 and 004-15 step 1, tell an unset array from an empty one.
4. **AC-8.1 needs a stated base.** `task-004-13…md:52-53`, `:145-146` say "changed by one link
   only", but the planning commit already fixes the archive link of the TASK 003 report
   (`PLAN.md:27-29@5ed1917`). Fix: PLAN rule 16 and the 004-18 PR notes state that the archive link fix is
   not the AC-8.1 change; the 004-13 check diffs from the planning commit.
5. **AT-1 passes on the stub.** `task-004-05…md:94-98`. Fix: AT-1 also asserts exit 0 and the
   four files of `windows/f/`, so it fails on the stub and carries the marker.
6. **A dry-run expectation contradicts TC-E2E-02 of 004-12.** `task-004-12…md:174-175` expects
   `ls` to find no registry; its error text holds the `DRY_DIR` path, which TC-E2E-02
   (`:227-228`) does not allow. Fix: allow `ls` and `shasum` error text, or send `ls` stderr to
   `/dev/null` and expect exit 1.

### Final Decision (round 2)

APPROVED WITH COMMENTS. `{"review_file": "docs/reviews/plan-004-review.md",
"has_critical_issues": false}`

### Orchestrator dispositions (round 2)

- MINOR-1 to MINOR-6: accepted; fixed in this wave by the planner before the planning commit
  (retry-limit policy). The orchestrator verifies the fixes with the four checks and a read of the
  changed lines; no third review round runs (loop maximum 2).

### Orchestrator verification of the round-2 fixes

- The planner fixed MINOR-1 to MINOR-6: PLAN rule 3 stub-test retirement (`PLAN.md:86-102@5ed1917`) and
  the green-commit lines of each task; the four record values over every `wi18-composite` record
  (`PLAN.md:448-452@0e68687`, `task-004-11b`); the `env.sh` rebuild rule (`PLAN.md:223-232@5ed1917`) and the
  unset-or-empty check of `task-004-14` step 1 and `task-004-15` step 1; the AC-8.1 base
  (`PLAN.md:463-465@0e68687`, `task-004-13` step 7, `task-004-18` D-4); AT-1 of `task-004-05`; the `ls`
  expectation of `task-004-12` and `task-004-15` step 3. The orchestrator read the changed lines.
- Checks on the final tree: register scan `0 warn / 45 info — advisory, exit 0`, 9 detectors
  `live`; resolver `OK: 15 of 15 reference(s) in 21 document(s) resolve against the working
  tree.`; `validate.py --mode plan` `Success: All 10 requirements covered in PLAN.md.`;
  `plan_gantt.py --check` `docs/PLAN.md: plan chart is current`, exit 0; no home path; no
  authored line over 100 characters.
- Phase-boundary regression, 2026-12-07, ports 8790, 8792, 8093 free: TS 701 tests, 700 passed,
  1 skipped, 0 failed; pytest 1430 passed, 5 skipped; parity 15 corpus files, 1658 vectors
  compared, 0 diffs.
- **Gate:** passed. The plan is approved for development.
