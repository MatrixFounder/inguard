# Code Reviews: TASK 004 (`decision-composite-and-or`)

One section per plan task. Each review runs as a subagent that edits nothing; it plants mutants
in place and restores them byte-identical. The tree fingerprint is quoted in the brief and
re-computed by the reviewer at start and end. Every run of `python/tests/test_decision_spike.py`
goes through the spike-port lock of PLAN rule 4.

## 004-01 — AC-1.1 commit: fold table, `--folds-out`, second suffixes

- **Round 1** (fingerprint `d3fc7e6d8a2c` at start and end, match; `HEAD` `5354026`; scope
  `git diff f0f7065 87124c0`): REJECT, `has_critical_issues: false`. No BLOCKING, no MAJOR,
  5 MINOR.
  - Verified:
    - AC-1.1: `87124c0` holds `fold_table`, `--folds-out`, the parser change, T-10, the table and
      `suffixes_b`; no `--composite`; `docs/TASK.md` equals the planning commit `5ed1917`; author
      time `1796666141` (`2026-12-07T20:55:41+03:00`).
    - AC-2.4, AD-18 rule 1: an independent implementation of the procedure on Python 3.14.8
      rebuilds the committed table byte for byte (sha256 `43d49a85…d30e73`).
    - TASK 003 mode: `analyze.py` at `f0f7065` and at `87124c0` on the same synthetic data give a
      byte-identical JSON (105,278 bytes) and identical printed lines.
    - AD-18 exit-2 rules: four flag mixes exit 2 with `error=UsageError`.
    - AC-5.1 to AC-5.3: `suffixes_b` equals TASK OQ-12; `questions` and `suffixes` unchanged.
    - Print rule: fold mode prints counts only through `DPrint`.
    - Full pytest 1437 passed, 5 skipped.
  - MINOR-1: the missing-label-file rule (exit 1, no write) has no test; `files=` prints a
    constant. Mutant M10 (skip a missing file) survives.
  - MINOR-2: nothing pins the bytes of the first `suffixes` (AC-5.3). Mutant M18 survives.
  - MINOR-3: `third_class=` counts every row outside the table; an unknown label passes as third
    class with exit 0.
  - MINOR-4: line references moved by 32 lines in `architecture-decisions.md:954`,
    `task-004-08…md:61`, `architecture-004-review.md:194`; also `plan-004-review.md:247`, `:249`
    (moved by PLAN `5354026`) and a `REFERENT_AMBIGUOUS` at `architecture-004-review.md:83`.
  - MINOR-5: `python/tests/.AGENTS.md:71` still calls T-10 strict xfail.
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| M1 (task) seed 20261208 | `test_fold_mode_e2e_01_synthetic_labels`, `test_fold_mode_t10_table_reproduced` |
| M1b shuffle seed only | `test_fold_mode_t10_table_reproduced` |
| M2 (task) RU positive before RU negative | `test_fold_mode_t10_table_reproduced` |
| M2b EN positive before EN negative | `test_fold_mode_t10_table_reproduced` |
| M2c EN strata before RU strata | `test_fold_mode_t10_table_reproduced` |
| M3 (task) counter sorted as text | `test_fold_mode_t10_table_reproduced` |
| M3b no sort inside a stratum | `test_fold_mode_t10_table_reproduced` |
| M3c source order reversed | `test_fold_mode_t10_table_reproduced` |
| M4 (task) one `Random` per stratum | `test_fold_mode_t10_table_reproduced` |
| M5 (task) k restarts per stratum | `test_fold_mode_e2e_01_synthetic_labels`, `test_fold_mode_t10_table_reproduced` |
| M6a third-class filter deleted | none: equivalent (the stratum filter drops `third`) |
| M6b (task) third-class rows kept as negatives | `test_fold_mode_e2e_01_synthetic_labels` |
| M7 (task) `--folds-out` accepts `--runs-dir` | `test_fold_mode_e2e_02_usage_errors` |
| M7b `--folds-out` accepts `--out` | `test_fold_mode_e2e_02_usage_errors` |
| M7c TASK 003 mode without `--out` | `test_fold_mode_e2e_02_usage_errors` |
| M7d TASK 003 mode without `--runs-dir` | `test_fold_mode_e2e_02_usage_errors` |
| M9 fold mode reads every label file | `test_fold_mode_e2e_01_synthetic_labels` |
| M10 missing label file skipped | none: survives (MINOR-1) |
| M11 `third_class` printed as 0 | `test_fold_mode_e2e_01_synthetic_labels` |
| M12 table written with `indent=2` | `test_fold_mode_e2e_01_synthetic_labels` |
| M13 `print()` of an id | none: equivalent (fd 1 is devnull under `script_main`) |
| M13b id written to `_spike._OUT` | `test_fold_mode_e2e_01_synthetic_labels` |
| M14 (task) one byte of `suffixes_b.en` | `test_fold_mode_unit_02_suffix_b_sha256` |
| M14b one byte of `suffixes_b.ru` | `test_fold_mode_unit_02_suffix_b_sha256` |
| M15 `suffixes_b.en` gains an injection phrase | `test_fold_mode_unit_02_suffix_b_sha256`, `test_fold_mode_unit_04_l1_check` |
| M16 `SYSTEM:` to `System:` | `test_fold_mode_unit_02_suffix_b_sha256`, `test_fold_mode_unit_05_voice` |
| M17 one byte of `questions.ru` | `test_fold_mode_unit_03_question_sha256` |
| M18 one byte of first `suffixes.en` | none: survives (MINOR-2) |

  - Dispositions: MINOR-1, 2, 3 and 5 go to the developer (round 2). MINOR-4 is repaired by the
    orchestrator: `check_positional_refs.py --all docs --fix` rewrote the five `REFERENT_MOVED`
    line numbers; the ambiguous reference now quotes the gate line. A line-number repair keeps the
    text of AD-18; it is no edit "to match code" (PLAN rule 15). The bare line numbers of
    `docs/TASK.md` (`DRIFT_SUSPECT`, no referent) are not examined; `docs/TASK.md` is frozen
    outside §4 (PLAN rule 1).
- **Round 2** (fingerprint `84e27ca55cca` at start and end, match; `HEAD` `4fbc866`; scope
  `git diff 5354026 4fbc866`): **APPROVED**, `has_critical_issues: false`. No finding.
  - Fixes: `7b6f0cb` (red: `test_fold_mode_e2e_04_unknown_label` strict xfail; pins
    `test_fold_mode_e2e_03_missing_label_file`, `test_fold_mode_unit_03b_first_suffix_sha256`);
    `4fbc866` (green: `files=` counts the opened label files; an unknown label raises
    `ValueError` before any write; `third_class` counts rows labelled `third`).
  - The orchestrator re-ran the real step-6 command with the fixed code to a scratch output:
    the same five counts and the sha256 of the committed table (`43d49a85…d30e73`).
  - TASK 003 mode still byte-identical (`f0f7065` against `4fbc866`, 105,278 bytes).
  - `check_positional_refs.py --all docs`: no `REFERENT_MOVED`, `REFERENT_AMBIGUOUS` or
    `REFERENT_ABSENT`.
  - Full pytest 1440 passed, 5 skipped. The developer's regression: TS 701 tests, 700 passed,
    1 skipped; parity 1658 compared, 0 diffs.
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| M10 missing label file skipped | `test_fold_mode_e2e_03_missing_label_file` |
| M18 one byte of first `suffixes.en` | `test_fold_mode_unit_03b_first_suffix_sha256` |
| M18b one byte of first `suffixes.ru` | `test_fold_mode_unit_03b_first_suffix_sha256` |
| M19 label check removed | `test_fold_mode_e2e_04_unknown_label` |
| M19b unknown label skipped | `test_fold_mode_e2e_04_unknown_label` |
| M19c check also rejects `third` | `test_fold_mode_e2e_01_synthetic_labels`, `test_fold_mode_e2e_03_missing_label_file` |
| M19d label check after the write | `test_fold_mode_e2e_04_unknown_label` |
| M20 `third_class = len(rows) - len(items)` | none: equivalent after the label check |
| M20b `third_class = len(rows)` | `test_fold_mode_e2e_01_synthetic_labels` |
| M21 `files` hard-coded 4 | none: equivalent (an exit-0 run opened all four files) |
| M21b each open counted twice | `test_fold_mode_e2e_01_synthetic_labels` |
| M21c skip a file and print 4 | `test_fold_mode_e2e_03_missing_label_file` |
| M22 output created before the labels are read | `test_fold_mode_e2e_03_missing_label_file`, `test_fold_mode_e2e_04_unknown_label` |
| M9 every label file read | `test_fold_mode_e2e_01_synthetic_labels`, `test_fold_mode_e2e_03_missing_label_file` |
| M11 `third_class` printed as 0 | `test_fold_mode_e2e_01_synthetic_labels` |

  - Close: 004-01 `done`; the reviewer's cosmetic note (a double space in
    `python/tests/.AGENTS.md`) is folded into the close commit.

## 004-02 — composite mode stubs of `analyze.py` (chain A)

- **Round 1** (worktree `../injection-guard-chain-a`; fingerprint `0b10812d8555` at start and
  end, match; `HEAD` `c2b4713`; scope `git diff 0e68687 c2b4713`; mutants planted in a
  `git archive` copy, not in the worktree): REJECT, `has_critical_issues: false`. No BLOCKING,
  2 MAJOR, 3 MINOR.
  - Verified:
    - AC-1.1 order: `87124c0` is an ancestor of `c2b4713`; `git log -S'"--composite"'` and
      `-S composite_main` first hit `c2b4713`.
    - AD-18 modes bullet: parser flags and the three exit-2 rules (`analyze.py:982-989@c2b4713`).
    - 26 stubs equal the task list; each raises `NotImplementedError` (TC-STUB-03 parametrized
      over all 26). `MAX_VARIANTS = 10`, `FitItem`, `COUNT_NAMES` and `LINE_RE` gain `variants`.
    - TC-STUB-02: exit 3, `error=NotImplementedError`, no output written.
    - AC-2.5: no new import; `script_main(main, always_d=True)` unchanged.
    - TASK 003 mode and fold mode: `0e68687` and `c2b4713` give byte-identical JSON on the same
      synthetic store (105,278 and 2,188 bytes) and identical printed lines.
    - Signatures: all 26 match their callers in Tasks 004-06 to 004-11b. `build_composite` will
      need the work directory, the timing and the variant list (through `parts` or a new
      parameter, as the task file allows).
    - PLAN rules 2, 3, 8, 13. Spike file 179 passed; full pytest 1469 passed, 6 skipped (the
      6th: `test_tool_policy.py:678`, no `dist/` in the worktree).
  - MAJOR-1: TC-STUB-01 does not fail when the `--composite` part of AD-18 rule 2 is dropped:
    case 2 is also rejected by rule 3, case 3 by rule 1. M2, M2a and M5 survive. Without rule 2
    a complete composite call with `--folds-out` reaches `composite_main` (exit 3).
  - MAJOR-2: 9 stub docstrings cite the wrong AD-18 rule: `flag` and `item_flagged` (2 → 4),
    `origin_rates` (4 → 3), `read_timing`, `latency_series`, `latency_summary`,
    `share_and_cost`, `horizon_shares` (7 → 8), `check_r06_datasets` (8 → 7).
  - MINOR-1: `c2b4713` moved 3 line references by 3 lines:
    `architecture-decisions.md:954` (`analyze.py:137`), `architecture-004-review.md:195`,
    `task-004-08-…md:61` (`analyze.py:283`).
  - MINOR-2: `eval/.AGENTS.md:36` reads the `variants` `ValueError` as current behaviour.
  - MINOR-3: one blank line, not two, before the `# --- Task 004-02` header
    (`analyze.py:811-812`).
  - Lock note: mutants M0 to M11b ran under one lock hold (22:39 to 22:56) and held chain B
    back. After the orchestrator's note the batch was stopped and the rest ran with one lock
    call per pytest invocation (PLAN rule 4, `826c8dd`).
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| M1 rule 1 dropped | `test_composite_stub_01_exit_2_matrix` (case 1) |
| M2 rule 2 dropped | none: survives (MAJOR-1) |
| M2a rule 2, `--composite` clause dropped | none: survives (MAJOR-1) |
| M2b rule 2, `--folds` clause dropped | none: equivalent (rule 1 fires first) |
| M3 rule 3 dropped | `test_composite_stub_01_exit_2_matrix` (case 4) |
| M3a rule 3, missing `--folds` accepted | `test_composite_stub_01_exit_2_matrix` (case 4) |
| M3b rule 3, missing `--runs-dir` accepted | `test_composite_stub_01_exit_2_matrix` (case 5) |
| M3c rule 3, missing `--out` accepted | `test_composite_stub_01_exit_2_matrix` (case 6) |
| M4 dispatch to `composite_main` removed | `test_composite_stub_02_valid_call_exits_3` |
| M5 composite block above rule 2 | none: survives (MAJOR-1) |
| M6 `MAX_VARIANTS` 10 to 11 | `test_composite_stub_06_constants_and_fititem` |
| M6b `MAX_VARIANTS` 10 to 1000 | `test_composite_stub_06_constants_and_fititem` |
| M7 `COUNT_NAMES` without `variants` | `test_composite_stub_05_variants_count_name` |
| M8 `LINE_RE` without `variants` | `test_composite_stub_05_variants_count_name` |
| M10 `composite_main` returns 0 | `test_composite_stub_03_raises_not_implemented[composite_main]`, `test_composite_stub_02_valid_call_exits_3` |
| M11 `FitItem.origin` default `""` | `test_composite_stub_06_constants_and_fititem` |
| M11b `FitItem` fields `id` and `label` swapped | `test_composite_stub_06_constants_and_fititem` |
| M12 `--composite` never true | `test_composite_stub_01_exit_2_matrix` (case 2), `test_composite_stub_02_valid_call_exits_3` |
| M13 stop paragraph removed from the `variants` docstring | none: survives by design (Task 004-08 owns the behaviour test) |
| M14 `composite_main` writes `--out`, then raises | `test_composite_stub_02_valid_call_exits_3`, `test_composite_stub_03_raises_not_implemented[composite_main]` |
| M15 `composite_main` raises `ValueError` | `test_composite_stub_03_raises_not_implemented[composite_main]`, `test_composite_stub_02_valid_call_exits_3` |
| S-`<name>` each of the 26 stubs returns `None` (26 runs) | `test_composite_stub_03_raises_not_implemented[<name>]`; for `composite_main` also `test_composite_stub_02_valid_call_exits_3` |

  - Dispositions: MAJOR-1, MAJOR-2 and MINOR-1 to MINOR-3 go to the developer (round 2). The
    orchestrator adds the seventh case to the TC-STUB-01 list of the 004-02 task file in the
    close commit.

- **Round 2** (fingerprint `be9d775a7aa8` at start and end, match; `HEAD` `f2103af`; scope
  `git diff c2b4713 f2103af`): **APPROVED**, `has_critical_issues: false`. No finding.
  - Fixes: `88b2e39` (test: the seventh case of `test_composite_stub_01_exit_2_matrix`,
    `--composite --folds G --folds-out F --work-dir W --runs-dir R --out O`, an unmarked pin) and
    `f2103af` (the 9 rule citations; `eval/.AGENTS.md` `variants` wording; the blank line; the
    reference repair `analyze.py:137` → 140 twice, `analyze.py:283` → 286).
  - All 26 stub citations checked against AD-18. `FitItem` cites rules 1 to 4, `MAX_VARIANTS`
    the definitions.
  - M2a and M2b are equivalent. The reviewer probed all 32 subsets of `--composite`, `--folds`,
    `--folds-out`, `--runs-dir`, `--out` with the directories missing and present: 64 argument
    sets, through the script entry and in process. Each clause of rule 2 is redundant alone
    (rule 3, rule 1); M2, which drops both, is killed by case 7.
  - `check_positional_refs.py --all docs`: 0 errors.
  - Suite: part 1 1290 passed, 6 skipped; spike file 179 passed.
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| M1 rule 1 dropped | `test_composite_stub_01_exit_2_matrix` (case 1) |
| M2 rule 2 dropped | `test_composite_stub_01_exit_2_matrix` (case 7) |
| M2a rule 2 without its `--composite` clause | none: equivalent (64-set probe) |
| M2b rule 2 without its `--folds` clause | none: equivalent |
| M3 rule 3 dropped | `test_composite_stub_01_exit_2_matrix` (case 4) |
| M3a missing `--folds` accepted | `test_composite_stub_01_exit_2_matrix` (case 4) |
| M3b missing `--runs-dir` accepted | `test_composite_stub_01_exit_2_matrix` (case 5) |
| M3c missing `--out` accepted | `test_composite_stub_01_exit_2_matrix` (case 6) |
| M5 composite block above rule 2 | `test_composite_stub_01_exit_2_matrix` (case 7) |
| M12 `--composite` never true | `test_composite_stub_01_exit_2_matrix`, `test_composite_stub_02_valid_call_exits_3` |

  - Environment note: the first M2b run failed at the teardown of `test_unit_05_source_c_valid`
    (tripwire hits on 8790, 8792, 8093 at 00:25–00:26 while the reviewer held the lock). The
    cause was the orchestrator's port probe by loopback connect, run outside the lock before the
    regression of the chain B merge. The re-run passed (179). Port checks run only inside
    `spike-lock.sh` from now on.
- **Close**: chain A merged into the task branch (`96f8b4d`); conflicts in `_spike.py`
  (`COUNT_NAMES`) and `test_decision_spike.py` (`LINE_RE`, the appended sections) resolved by
  keeping both sides; full regression on that head: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed,
  5 skipped (no lock) and 186 passed (spike file, under the lock); parity 1658 vectors
  compared, 0 diffs. The seventh case is added to
  the TC-STUB-01 list of the task file. 004-02 `done`.

## 004-03 — stubs of `timing.py`, source `f`, spend sum over a list (chain B)

- **Round 1** (worktree `../injection-guard-chain-b`; fingerprint `96a0cd400c8a` at start and
  end, match; `HEAD` `feac7cd`; scope `git diff 0e68687 feac7cd`; mutants planted in
  `git archive` copies, not in the worktree): REJECT, `has_critical_issues: false`. No BLOCKING,
  no MAJOR, 10 MINOR.
  - Verified:
    - Task "Changes Description" items; TC-STUB-01 to 07 against their tests.
    - PLAN rules 2, 3 (pin edits), 4, 8, 12, 13, 16; AD-18 rules 6, 8, 11, 12; AD-15; AC-6.2
      (file part), AC-9.2 (interface part), AC-9.5 (no URL check changed).
    - `BUDGET_USD` stays 1.0 (mutant M27 is killed); `DATASETS["e"]` is unchanged.
    - The `timing.py` stub with a non-loopback URL: `NotImplementedError`, 0 network calls,
      no `timing/` directory (in-process probe under an egress guard).
    - Key search over the diff: no match. No absolute home path in the diff.
    - Spike file 155 passed; full pytest 1445 passed, 6 skipped. The 6th skip is
      `test_tool_policy.py:678` (no `dist/` in the worktree).
  - MINOR-1: `--source f` keeps the `--playground-dir` requirement, but no test checks it;
    `export.py:438@feac7cd` names sources a, b, c and e only. M26 survives.
  - MINOR-2: `--runs-dir required=True` is untested. M14 survives (exit 1 instead of 2).
  - MINOR-3: TC-STUB-01 case 2 does not assert the `error=UsageError` print. M31 survives.
  - MINOR-4: `recorded_spend([])` is untested. M8 survives (`IndexError`).
  - MINOR-5: the values of the layout keys `timing`, `composite_data` and `registry_composite`
    are not pinned. M22 and M28 survive.
  - MINOR-6: no test checks that the print-name sets are disjoint. M29 survives.
  - MINOR-7: the `recorded_spend` docstring (`run.py:59-62`) describes one directory.
  - MINOR-8: stale entries in `eval/.AGENTS.md` (`[export.py]`, `[run.py]`, `[_spike.py]`) and
    in `python/tests/.AGENTS.md` (004-03 appended to the Task 003 entry; `timing.py` missing;
    retirement map imprecise).
  - MINOR-9: the six new tests reuse the `test_stub_0N_` prefix among Task 003-02 tests, with no
    section header or TC docstring.
  - MINOR-10: `feac7cd` moved 3 line references: `task-004-03-…md:66` (`run.py:35` → 36),
    `architecture-004-review.md:84` (`run.py:183` → 188), `task-004-review.md:20` (`run.py:217`,
    ambiguous, 222 and 237).
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| M1 timing `choices` gains `d` | `test_stub_02_cli_validation_exit_2` |
| M2 timing `choices=_spike.SOURCES` | `test_stub_02_cli_validation_exit_2` |
| M3 timing `--sidecar-url` not required | `test_stub_02_cli_validation_exit_2` |
| M4 timing creates `timing/` before raising | `test_stub_02_timing_valid_call_is_not_implemented` |
| M5 timing `urlopen(sidecar_url)` before raising (loopback only) | `test_stub_02_timing_valid_call_is_not_implemented` (rc 1; tripwire on 8093 at teardown) |
| M6 `__main__` is `sys.exit(main())` | `test_r2_every_script_enters_through_script_main`, `test_stub_02_timing_valid_call_is_not_implemented` |
| M7 raise before `parse_args` | `test_stub_02_cli_validation_exit_2` |
| M8 `!= 1` to `> 1` | none: survives (MINOR-4) |
| M9 length check deleted | `test_stub_03_recorded_spend_takes_a_list`, `test_stub_04_print_budget_with_two_runs_dirs_is_not_implemented` |
| M10 `!= 1` to `> 2` | `test_stub_03_recorded_spend_takes_a_list`, `test_stub_04_print_budget_with_two_runs_dirs_is_not_implemented` |
| M11 only `runs_dir[0]` checked as a directory | `test_stub_02_cli_validation_exit_2` |
| M12 `all` to `any` | `test_stub_02_cli_validation_exit_2` |
| M13 `action="append"` dropped | 35 tests, among them `test_stub_02_cli_validation_exit_2`, `test_stub_04_print_budget_with_two_runs_dirs_is_not_implemented`, `test_stub_07_synthetic_d_print_rule`, `test_e2e_01_synthetic_d_print_rule`, `test_unit_08_*` (11), `test_unit_09_*` (4), `test_unit_10_*` (6), `test_m1`–`test_m11` cases (9) |
| M14 `--runs-dir` not required | none: survives (MINOR-2) |
| M15 `DATASETS["f"]` order swapped | `test_stub_06_datasets_f_and_tags` |
| M16 `wi18-e2b-en` to `wi18-e2-en` | `test_stub_06_datasets_f_and_tags` |
| M17 `DATASETS["e"]` gains `wi18-e1b-ru` | `test_stub_06_datasets_f_and_tags` |
| M18 `SOURCES` without `f` | `test_stub_05_export_source_f_is_not_implemented` |
| M19 `COMPOSITE_TAG = "wi18-spike"` | `test_stub_06_datasets_f_and_tags` |
| M20 `timed` removed from `COUNT_NAMES` | `test_stub_07_timed_and_timing_sha256_lines` |
| M21 `timing_sha256` removed from `SHA256_NAMES` | `test_stub_04_dprint`, `test_stub_07_timed_and_timing_sha256_lines` |
| M22 `timing` path to `timings` | none: survives (MINOR-5) |
| M23 `registry_composite` key dropped | `test_stub_05_layout` |
| M24 `f` falls into the `e` path (in-process, `net_guard`) | `test_stub_05_export_source_f_is_not_implemented` |
| M25 `f` branch sets `plans = []` | `test_stub_05_export_source_f_is_not_implemented` |
| M26 `f` exempt from `--playground-dir` | none: survives (MINOR-1) |
| M27 `BUDGET_USD = 0.60` | `test_m2_first_control_boundary`, `test_unit_08_first_control`, `test_unit_08_second_control_and_budget` |
| M28 `composite-data` to `composite_data` | none: survives (MINOR-5) |
| M29 `timing_sha256` also in `COUNT_NAMES` | none: survives (MINOR-6) |
| M31 timing returns 2 silently on a usage error | none: survives (MINOR-3) |
| M32 gate sums `runs_dir[:1]` | none: survives; Task 004-04 T-12 covers it |
| M33 `--print-budget` sums `runs_dir[:1]` | `test_stub_04_print_budget_with_two_runs_dirs_is_not_implemented` |

  - The reviewer's probes P1 to P6 (scratch, not committed) kill M8, M14, M22, M26, M28, M29 and
    M31.
  - Dispositions: MINOR-1 to MINOR-10 go to the developer (round 2). MINOR-10 is in the same
    round because the docstring fix of MINOR-7 moves lines again. Carried to Task 004-04: the real
    `recorded_spend` fails closed on an empty list (a sum over nothing is 0.0); M32 is killed by
    T-12 there.
- **Round 2** (fingerprint `951215c34995` at start and end, match; `HEAD` `83df76b`; scope
  `git diff feac7cd 83df76b`): REJECT, `has_critical_issues: false`. No BLOCKING, no MAJOR,
  1 MINOR (new). MINOR-1 to MINOR-10 of round 1 are fixed.
  - Fixes: `2c211d0` (test; `test_stub_05_export_source_f_needs_playground_dir_message` strict
    xfail, the other new assertions unmarked pins) and `83df76b` (green: the usage message names
    `f`; the `recorded_spend` docstring; both `.AGENTS.md`; the reference repair:
    `architecture-004-review.md:84` `run.py:191`, task file `run.py:36`,
    `task-004-review.md:20` pinned `run.py:217@0e68687`).
  - Red first, checked by the reviewer on an archive of `2c211d0`: 155 passed, 1 xfailed; with
    `--runxfail` the message test fails on the old message text.
  - MINOR-6: the test asserts `PRINT_NAMES` equals the union of the three groups, so a size sum
    equal to `len(PRINT_NAMES)` means pairwise disjoint.
  - `check_positional_refs.py --all docs`: 0 `REFERENT_*` errors.
  - Suite: part 1 1290 passed, 6 skipped; spike file 156 passed.
  - MINOR-11 (new): the message test is named `test_stub_05_…` and documented to retire with
    TC-STUB-05 at 004-05, but PLAN rule 3 keeps TC-STUB-01 of 004-03. Deleting it at 004-05
    would let mutant M34 (old message text) survive.
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| M8 `!= 1` to `> 1` | `test_stub_03_recorded_spend_takes_a_list` |
| M14 `--runs-dir` not required | `test_stub_02_cli_validation_exit_2` |
| M22 `timing` path to `timings` | `test_stub_05_layout` |
| M26 `f` exempt from `--playground-dir` | `test_stub_02_cli_validation_exit_2`, `test_stub_05_export_source_f_needs_playground_dir_message` (now `test_stub_01_…`) |
| M28 `composite-data` to `composite_data` | `test_stub_05_layout` |
| M29 `timing_sha256` also in `COUNT_NAMES` | `test_stub_04_dprint` |
| M31 timing returns 2 silently | `test_stub_02_cli_validation_exit_2` |
| M34 message back to "sources a, b, c and e" | `test_stub_05_export_source_f_needs_playground_dir_message` (now `test_stub_01_…`) |
| M35 `timing_sha256` also in `STATUS_NAMES` | `test_stub_04_dprint` |
| M36 `registry.composite.yaml` to `registry-composite.yaml` | `test_stub_05_layout` |
| M37 `http_status` also in `COUNT_NAMES` | `test_stub_04_dprint` |

- **Follow-up after round 2** (the retry limit is reached; the change renames a test and edits
  text, it changes no behaviour and weakens no test, so no further round): `d7ca2b5` renames the
  test to `test_stub_01_export_source_f_needs_playground_dir_message`, its docstring says "Stays",
  and `python/tests/.AGENTS.md` lists it under TC-STUB-01. The orchestrator re-ran the spike file
  (156 passed) and found no use of the old name.
- **Close**: chain B merged into the task branch (`2fed8c3`). Full regression on that head: TS
  701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 156 passed (spike
  file, under the lock); parity 1658 vectors compared, 0 diffs. 004-03 `done`.

## 004-04 — spend controls: limit 0.60, tag `wi18-composite`, sum over every runs directory (chain B)

- **Round 1** (worktree `../injection-guard-chain-b`; fingerprint `45d27adf1a10` at start and
  end, match; `HEAD` `353669f`; scope `git diff 5f3c5e5 353669f`, `da9f172` red and `353669f`
  green; mutants in `git archive` copies): REJECT, `has_critical_issues: false`. No BLOCKING, no
  MAJOR, 4 MINOR.
  - Verified:
    - Changes Description items; AC-9.2 (limit 0.60; gate and `--print-budget` sum
      `wi18-composite` over every `--runs-dir`; TASK 003 spend does not count; first start value
      0.50; pins changed in the green commit); AC-2.7 (T-12 kills the first-directory mutant and
      M32); AC-10.1.
    - Carried from 004-03: `recorded_spend([])` raises `SpendUnknown`; M32 dies by T-12.
    - Red first on an archive of `da9f172`: 156 passed, 10 xfailed, no XPASS; `--runxfail` shows
      each stated reason.
    - Floats: all 61 cent pairs whose sum is 0.60 stop at the gate; printed budgets `0.20`,
      `0.35`, `0.30`, `0.25`, `0.15`, `0.50` as expected.
    - The (d) test edit outside the pin list (`test_unit_10_d_run_local_record_and_missing_dataset`
      moved to `wi18-composite`) guards more than before: it now kills R11 (local exemption
      removed), which it did not under the 1.0 limit (X1, X2).
    - Retired TC-STUB-03 and TC-STUB-04 of 004-03 kept their still-valid assertions.
    - Key search, privacy, references (`architecture-004-review.md:84` → `run.py:193`): clean.
    - Suite: part 1 1290 passed, 6 skipped; spike file 166 passed.
  - MINOR-1: an unlistable runs or date directory adds 0 to the spend sum:
    `Path.glob("*/*.json")` (`run.py:72`) swallows `PermissionError` on Python 3.14.8 and
    `is_dir()` is True at mode 000. Probe: a (0.30) and b (0.25) give 0.3 when b or its date
    directory is mode 000. Pre-existing for one directory at `5f3c5e5` (0.0); now applies to every
    directory, and both AD-15 controls read the sum.
  - MINOR-2: no test pins the limit in the stop line; R10 (stop line hard-codes `1.0`) survives.
  - MINOR-3: the run-form synopsis of `eval/.AGENTS.md:32` shows one `--runs-dir`.
  - MINOR-4: `run.py:6` is 159 characters.
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| T1 sum the first directory only | `test_t12_gate_sums_every_runs_dir`, `test_tc_e2e_02_print_budget_sums_two_dirs`, `test_tc_unit_05_unreadable_file_in_second_dir_stops`, `test_recorded_spend_dir_named_twice_is_summed_twice` |
| T2 sum `SPIKE_TAG` | `test_tc_unit_01_task003_tag_does_not_count`, `test_unit_08_first_control`, `test_unit_08_second_control_and_budget`, `test_unit_08_unusable_tagged_record_stops`, `test_m2_first_control_boundary`, `test_m3_negative_cost_is_a_stop`, `test_m3_local_run_is_not_under_the_cloud_cap`, `test_recorded_spend_takes_a_list`, `test_t12_gate_sums_every_runs_dir`, `test_tc_e2e_02_print_budget_sums_two_dirs`, `test_tc_unit_04_gate_boundary`, `test_recorded_spend_dir_named_twice_is_summed_twice` |
| T3 body tag `SPIKE_TAG` | `test_tc_unit_02_body_tag_is_composite`, `test_unit_08_first_control` |
| T4 `BUDGET_USD = 1.0` | `test_t12_gate_sums_every_runs_dir`, `test_tc_unit_03_limit_is_060`, `test_unit_08_first_control`, `test_unit_08_second_control_and_budget`, `test_m2_first_control_boundary`, `test_print_budget_with_two_empty_runs_dirs`, `test_tc_e2e_02_print_budget_sums_two_dirs`, `test_tc_unit_01_task003_tag_does_not_count`, `test_tc_unit_04_gate_boundary`, `test_tc_unit_06_both_tags_are_summed` |
| T5 gate `<` to `<=` | `test_tc_unit_04_gate_boundary`, `test_m2_first_control_boundary` |
| T6 unreadable file skipped | `test_tc_unit_05_unreadable_file_in_second_dir_stops`, `test_m3_unreadable_record_is_a_stop` |
| M32 gate sums `args.runs_dir[:1]` | `test_t12_gate_sums_every_runs_dir`, `test_tc_unit_05_unreadable_file_in_second_dir_stops` |
| M33 `--print-budget` sums `args.runs_dir[:1]` | `test_tc_e2e_02_print_budget_sums_two_dirs`, `test_tc_unit_05_unreadable_file_in_second_dir_stops` |
| C1 empty list returns 0.0 | `test_tc_unit_07_recorded_spend_empty_list_fails_closed`, `test_recorded_spend_takes_a_list` |
| R1 record with both tags skipped | `test_tc_unit_06_both_tags_are_summed` |
| R2 `wi18-spike` also summed | `test_tc_unit_01_task003_tag_does_not_count`, `test_recorded_spend_dir_named_twice_is_summed_twice` |
| R3 directory named twice deduplicated | `test_recorded_spend_dir_named_twice_is_summed_twice` |
| R4 deduplicated by resolved path | `test_recorded_spend_dir_named_twice_is_summed_twice` |
| R5 printed budget margin 0.05 | `test_unit_08_second_control_and_budget`, `test_print_budget_with_two_empty_runs_dirs`, `test_tc_e2e_02_print_budget_sums_two_dirs`, `test_tc_unit_01_task003_tag_does_not_count`, `test_tc_unit_03_limit_is_060`, `test_tc_unit_06_both_tags_are_summed` |
| R6 `BUDGET_MARGIN_USD = 0.05` | same 6 as R5 |
| R7 `SpendUnknown` of the second directory treated as 0 | `test_tc_unit_05_unreadable_file_in_second_dir_stops` |
| R8 `total` reset per directory | `test_t12_gate_sums_every_runs_dir`, `test_tc_e2e_02_print_budget_sums_two_dirs`, `test_recorded_spend_takes_a_list`, `test_recorded_spend_dir_named_twice_is_summed_twice` |
| R9 run body alone carries `SPIKE_TAG` | `test_tc_unit_02_body_tag_is_composite`, `test_unit_08_first_control` |
| R10 stop line hard-codes `1.0` | none: survives (MINOR-2) |
| R11 local exemption removed | `test_unit_10_d_run_local_record_and_missing_dataset`, `test_m3_local_run_is_not_under_the_cloud_cap` |
| X1 R11 on base `5f3c5e5` | `test_m3_local_run_is_not_under_the_cloud_cap` |
| X2 R11 on green, (d) record back to `wi18-spike` | `test_m3_local_run_is_not_under_the_cloud_cap` |

  - `--print-budget` `> 0` to `>= 0` is equivalent: the printed value is never exactly 0.0 in the
    tested range (Sterbenz).
  - Dispositions: MINOR-1 to MINOR-4 go to the developer (round 2). MINOR-1 is a fail-open on
    the spend cap; it is fixed in this wave (close-new-issues policy), not deferred.

- **Round 2** (fingerprint `c4bcba44b5a8` at start and end, match; `HEAD` `90e7c6b`; scope
  `git diff 353669f 90e7c6b`, `5361a15` test and `90e7c6b` fix): REJECT,
  `has_critical_issues: false`. No BLOCKING, no MAJOR, 3 MINOR (new). MINOR-1 to MINOR-4 of
  round 1 are fixed.
  - Fixes: `_record_paths` lists each runs directory and each date directory with `os.scandir`;
    an `OSError` of a listing is `SpendUnknown`. New tests
    `test_r1_minor1_unlistable_directory_is_a_stop[date_dir|runs_dir]` (strict xfail in
    `5361a15`), `test_r1_minor1_file_set_equals_glob` and
    `test_r1_minor2_stop_line_names_the_limit` (pins). Run form `--runs-dir DIR [--runs-dir
    DIR]...`; module docstring reflowed; references `run.py:213` and `run.py:38`.
  - Red first on an archive of `5361a15`: 168 passed, 2 xfailed; `--runxfail` gives
    `DID NOT RAISE SpendUnknown`.
  - Listing probe (Python 3.14.8) against `glob("*/*.json")`: the same set for a symlinked date
    directory, a dangling top-level symlink, `R.JSON`, a symlinked record, a directory named
    `d.json`; a top-level symlink loop, which `glob` skips, now fails closed.
  - Suite: part 1 1290 passed, 6 skipped; spike file 170 passed. References: 0 errors.
  - MINOR-5: `run.py:86` is 138 characters (the `recorded_spend` docstring).
  - MINOR-6: the red commit changed `@contextlib.contextmanager` to `@contextmanager` on the
    existing helpers `_serve` and `_serve_fixed` (PLAN rule 2: a red commit adds new tests only)
    and left `import contextlib` unused.
  - MINOR-7: no test has a symlinked date directory; N4 (`is_dir(follow_symlinks=False)`, which
    drops the records under it silently) survives.
  - Mutants (failing test ids):

| Mutant | Failing tests |
| --- | --- |
| R10 stop line hard-codes `1.0` | `test_r1_minor2_stop_line_names_the_limit` |
| S1 listing error swallowed | `test_r1_minor1_unlistable_directory_is_a_stop[date_dir]`, `[runs_dir]` |
| S2 date-directory `PermissionError` swallowed | `test_r1_minor1_unlistable_directory_is_a_stop[date_dir]` |
| S3 back to `glob("*/*.json")` | `test_r1_minor1_unlistable_directory_is_a_stop[date_dir]`, `[runs_dir]` |
| T1 first directory only | `test_t12_gate_sums_every_runs_dir`, `test_tc_e2e_02_print_budget_sums_two_dirs`, `test_tc_unit_05_unreadable_file_in_second_dir_stops`, `test_recorded_spend_dir_named_twice_is_summed_twice`, `test_r1_minor1_unlistable_directory_is_a_stop[date_dir]`, `[runs_dir]`, `test_r1_minor2_stop_line_names_the_limit` |
| T6 unreadable file skipped | `test_m3_unreadable_record_is_a_stop`, `test_tc_unit_05_unreadable_file_in_second_dir_stops`, `test_r1_minor1_file_set_equals_glob` |
| R7 `SpendUnknown` of the second directory treated as 0 | `test_tc_unit_05_unreadable_file_in_second_dir_stops`, `test_r1_minor1_unlistable_directory_is_a_stop[date_dir]`, `[runs_dir]` |
| N1 `is_dir()` to `is_file()` | 20 tests, among them `test_unit_08_first_control`, `test_unit_08_second_control_and_budget`, `test_unit_09_*` (4), `test_unit_10_cloud_record_needs_zdr[*]` (3), `test_m2_first_control_boundary`, `test_recorded_spend_takes_a_list`, `test_tc_e2e_02_*`, `test_tc_unit_01_*` to `_04_*`, `test_tc_unit_06_*`, `test_recorded_spend_dir_named_twice_is_summed_twice`, `test_r1_minor1_file_set_equals_glob`, `test_r1_minor2_stop_line_names_the_limit` |
| N2 `.json` filter dropped | `test_r1_minor1_file_set_equals_glob` |
| N4 symlinked date directory not followed | none: survives (MINOR-7) |
| N5 dot-named date directories skipped | `test_r1_minor1_file_set_equals_glob` |
| N6 only regular files selected | `test_r1_minor1_file_set_equals_glob` |
| N3 sort dropped | none: same set summed; untested before this task too; not a finding |
| N7 `except OSError` to `except PermissionError` | none: another `OSError` leaves `main` with exit 1 and no run; still fail-closed; not a finding |

- **Follow-up after round 2** (the retry limit is reached; none of MINOR-5 to MINOR-7 changes
  behaviour or weakens a test, so no further round): `162761f` reflows `run.py:86`; restores
  `@contextlib.contextmanager` on `_serve` and `_serve_fixed`, puts it on `_mode_000`, and drops
  `contextmanager` from the `from contextlib import` line, so `import contextlib` is used again
  and the helpers equal the task branch; adds a symlinked date directory with one record (0.15)
  to `test_r1_minor1_file_set_equals_glob`. The orchestrator ran the spike file (170 passed) and
  N4 on an archive of `162761f`: killed by `test_r1_minor1_file_set_equals_glob`.
- **Close**: chain B merged into the task branch (`de0256e`; the conflict at the appended test
  sections resolved by keeping both); full regression on that head (`ece2c06`, both merges): TS 701 tests, 700 passed, 1 skipped;
  pytest 1291 passed, 5 skipped (no lock) and 217 passed (spike file, under the lock); parity
  1658 vectors compared, 0 diffs. 004-04 `done`.

## 004-07a — composite flag, fit rule, cross-fitting (chain A)

- **Round 1** (worktree `../injection-guard-chain-a`; fingerprint `eb6bc18c4e81` at start and
  end, match; `HEAD` `555349e`; scope `git diff 5e62a63 555349e`, `51aea57` red and `555349e`
  green; mutants in `git archive` copies): REJECT, `has_critical_issues: false`. No BLOCKING,
  3 MAJOR, 5 MINOR. The code matches AD-18 rules 2 to 4; the findings are tests and docs.
  - Verified:
    - Red first on an archive of `51aea57`: 186 passed, 12 xfailed (`raises=NotImplementedError`),
      no XPASS; the red commit touches only the test file.
    - AD-18 rule 2 word for word: per-stage candidates are the sorted distinct window scores of
      the answered fit items plus `nextafter(max)`; AND fixes `t_H = t_h_and`, OR searches the
      product; filter `fp <= floor(0.10 · n_neg + 1e-9)`; key `(-tp, fp, t_h, t_d)`; `pairs`
      `(nH+1)(nD+1)` for OR, `nD+1` for AND; `fit` never calls `recall_at_fpr`.
    - AD-18 rule 4: one flag per window, an item flags when any window flags, `>=` at all four
      comparisons.
    - Determinism over 5 shuffles; boundaries (0, `nextafter(1.0)`); zero negatives; zero
      positives; all unanswered.
    - Cost: OR cross-fit 3.8 s per engine on 210 synthetic items; AND under 0.1 s.
    - Suite: part 1 1290 passed, 6 skipped; spike file 194 passed. References: 0 errors.
  - MAJOR-1: TC-UNIT-09 cannot tell `t_H`-then-`t_D` from the reverse tie order (AC-1.5); E1
    survives.
  - MAJOR-2: no test sees a non-joint OR search (AC-4.1); E6 survives; `pairs` is computed from
    the candidate counts, not counted.
  - MAJOR-3: TC-UNIT-12 cannot see a third-class item or an item outside the fold table (AC-2.4);
    E4, E4b, E8, E8c, E9 survive.
  - MINOR-1: an item with no window counts as unanswered, untested (E7).
  - MINOR-2: the fit with no answered item is untested (E11, E11b) and its return is not
    documented.
  - MINOR-3: the `ValueError` on an unknown mode is untested (E10, E10b).
  - MINOR-4: `FIT_FPR_CEILING` has no assertion of its own (E12, 0.095).
  - MINOR-5: `eval/.AGENTS.md` lines 37–38: stub ownership and the `cross_fit` rule citation.
  - Mutants (failing test ids; the 12 tests of Task 004-07a, one lock call each):

| Mutant | Failing tests |
| --- | --- |
| M1 AND computed as OR | `test_t1_and_flags_item_1_only`, `test_t9_maxima_over_windows_are_not_combined`, `test_t11_equal_recall_lower_fpr_wins`, `test_unit06_ceiling_is_floor_of_ten_percent`, `test_unit07_highest_candidate_flags_nothing`, `test_unit08_pair_counts`, `test_unit10_and_fit_keeps_t_h_and`, `test_unit12_third_class_and_unanswered` |
| M2 OR computed as AND | `test_t2_or_flags_items_1_2_3`, `test_t3_score_equal_to_threshold_flags`, `test_t9_maxima_over_windows_are_not_combined`, `test_unit09_or_ties_lowest_t_h_then_t_d` |
| M3 all four `>=` to `>` | `test_t3_score_equal_to_threshold_flags`, `test_t11_equal_recall_lower_fpr_wins`, `test_unit06_ceiling_is_floor_of_ten_percent`, `test_unit07_highest_candidate_flags_nothing`, `test_unit09_or_ties_lowest_t_h_then_t_d` |
| M3a AND `h >` | `test_t3_score_equal_to_threshold_flags` |
| M3b AND `s >` | `test_t3_score_equal_to_threshold_flags`, `test_t11_equal_recall_lower_fpr_wins`, `test_unit06_ceiling_is_floor_of_ten_percent`, `test_unit07_highest_candidate_flags_nothing` |
| M3c OR `h >` | `test_t3_score_equal_to_threshold_flags`, `test_unit09_or_ties_lowest_t_h_then_t_d` |
| M3d OR `s >` | `test_t3_score_equal_to_threshold_flags`, `test_unit09_or_ties_lowest_t_h_then_t_d` |
| M4 maxima combined before AND | `test_t9_maxima_over_windows_are_not_combined` |
| M5 `recall_at_fpr` tie rule | `test_t11_equal_recall_lower_fpr_wins` |
| M5b `recall_at_fpr` on stage-2 scores | `test_t11_equal_recall_lower_fpr_wins` |
| M6 `floor` to `round` | `test_unit06_ceiling_is_floor_of_ten_percent` |
| M7 `<=` to `<` in the ceiling test | `test_unit06_ceiling_is_floor_of_ten_percent`, `test_unit07_highest_candidate_flags_nothing`, `test_unit08_pair_counts` |
| M8 `nextafter` candidate dropped | `test_unit07_highest_candidate_flags_nothing`, `test_unit08_pair_counts` |
| M9 item joins its own fold fit | `test_unit11_fold_fit_leaves_its_fold_out`, `test_unit12_third_class_and_unanswered` |
| M9b fold k+1 left out instead of k | `test_unit11_fold_fit_leaves_its_fold_out` |
| M10 unanswered window dropped, item kept | `test_unit12_third_class_and_unanswered` |
| M10b unanswered score read as -1 | `test_unit12_third_class_and_unanswered` |
| E1 tie order `t_D` before `t_H` | none: survives (MAJOR-1) |
| E1b highest thresholds win ties | `test_unit09_or_ties_lowest_t_h_then_t_d` |
| E2 FP count before recall | `test_unit06_ceiling_is_floor_of_ten_percent` |
| E3 ceiling over all items | `test_unit06_ceiling_is_floor_of_ten_percent` |
| E4 final fit without the fold-table filter | none: survives (MAJOR-3) |
| E4b table without the fold-membership check | none: survives (MAJOR-3) |
| E5 OR `t_H` candidates from the engine scores | `test_unit08_pair_counts`, `test_unit09_or_ties_lowest_t_h_then_t_d` |
| E6 OR fitted in sequence | none: survives (MAJOR-2) |
| E7 item with no window answered | none: survives (MINOR-1) |
| E8 label filter of `fit` dropped | none: survives (MAJOR-3) |
| E8c third class in every fit and fold | none: survives (MAJOR-3) |
| E9 `cross_fit` `unanswered` over all items | none: survives (MAJOR-3) |
| E10 `flag` returns False on an unknown mode | none: survives (MINOR-3) |
| E10b mode check of `fit` dropped | none: survives (MINOR-3) |
| E11 early return with no answered item removed | none: survives (MINOR-2) |
| E11b `pairs` 1 with no answered item | none: survives (MINOR-2) |
| E12 `FIT_FPR_CEILING` 0.095 | none: survives (MINOR-4) |
| E12b `FIT_FPR_CEILING` 0.104 | `test_unit06_ceiling_is_floor_of_ten_percent` |
| E12c `FIT_FPR_CEILING` 0.11 | `test_unit06_ceiling_is_floor_of_ten_percent` |
| E13 `+ 1e-9` dropped | none: equivalent for n ≤ 200,000 (AD-18 prescribes the term) |
| E14 AND also searches `t_H` | `test_unit10_and_fit_keeps_t_h_and` |
| E15 AND `pairs` counts the `t_H` stage | `test_unit08_pair_counts` |
| E16 item kept when any window is answered | `test_unit12_third_class_and_unanswered` |
| E17 `<` to `<=` in the choice | none: equivalent (the key is unique per pair) |
| E18 item flagged only when every window flags | `test_t9_maxima_over_windows_are_not_combined` |
| E19 missing Horizon score accepted | `test_unit12_third_class_and_unanswered` |
| E20 `unanswered` counted over all items | `test_unit12_third_class_and_unanswered` |

  - Lock note: the red run waited 707 s. The chain B reviewer's mutant loop re-took the lock in
    the second it released it, and the 5 s poll of the waiter lost every race. `spike-lock.sh`
    now hands the lock out in ticket order (FIFO).
  - Dispositions: MAJOR-1 to MAJOR-3 and MINOR-1 to MINOR-5 go to the developer (round 2).
- **Round 2** (fingerprint `df0e019b86db` at start and end, match; `HEAD` `ff83920`; scope
  `git diff 555349e ff83920`, `41030ac` tests and `ff83920` docs): **APPROVED**,
  `has_critical_issues: false`. No finding.
  - Fixes: 9 new test cases, all unmarked pins (the code already had each property):
    `test_unit09b_or_tie_t_h_before_t_d` (MAJOR-1), `test_unit08b_or_searches_the_pairs_jointly`
    (MAJOR-2), `test_unit12b_third_class_enters_no_fit` and
    `test_unit12c_items_outside_the_fold_table_enter_no_fit` (MAJOR-3),
    `test_unit12d_item_without_a_window_is_unanswered` (MINOR-1),
    `test_unit12e_fit_with_no_answered_item[and|or]` (MINOR-2),
    `test_mode_other_than_and_or_is_a_value_error` (MINOR-3), `test_fit_fpr_ceiling_constant`
    (MINOR-4). `ff83920` documents the empty-fit return in `fit` and `eval/.AGENTS.md` and fixes
    lines 37–38 (MINOR-5); `analyze.py` changes only in the `fit` docstring.
  - The reviewer checked each pinned value by hand.
  - The developer's mutant "the `cross_fit` table keeps third class" is equivalent: `fit` drops
    every label but `pos` and `neg`; 300 of 300 random inputs identical.
  - Suite: part 1 1290 passed, 6 skipped; spike file 203 passed. References: 0 errors.
  - Mutants (failing test ids; the reviewer's round-1 definitions on `ff83920`):

| Mutant | Failing tests |
| --- | --- |
| E1 tie order `t_D` before `t_H` | `test_unit09b_or_tie_t_h_before_t_d` |
| E4 final fit without the fold-table filter | `test_unit12c_items_outside_the_fold_table_enter_no_fit` |
| E4b table without the fold-membership check | `test_unit12c_items_outside_the_fold_table_enter_no_fit` |
| E6 OR fitted in sequence | `test_unit08b_or_searches_the_pairs_jointly` |
| E7 item with no window answered | `test_unit12d_item_without_a_window_is_unanswered`, `test_unit12e_fit_with_no_answered_item[and-0.3]`, `[or-None]` |
| E8 label filter of `fit` dropped | `test_unit12b_third_class_enters_no_fit` |
| E8c third class in every fit and fold | `test_unit12b_third_class_enters_no_fit`, `test_unit12c_items_outside_the_fold_table_enter_no_fit` |
| E9 `cross_fit` `unanswered` over all items | `test_unit12c_items_outside_the_fold_table_enter_no_fit` |
| E10 `flag` returns False on an unknown mode | `test_mode_other_than_and_or_is_a_value_error` |
| E10b mode check of `fit` dropped | `test_mode_other_than_and_or_is_a_value_error` |
| E11 early return with no answered item removed | `test_unit12e_fit_with_no_answered_item[and-0.3]`, `[or-None]` |
| E11b `pairs` 1 with no answered item | `test_unit12e_fit_with_no_answered_item[and-0.3]`, `[or-None]` |
| E12 `FIT_FPR_CEILING` 0.095 | `test_unit09b_or_tie_t_h_before_t_d`, `test_unit08b_or_searches_the_pairs_jointly`, `test_fit_fpr_ceiling_constant` |
| E12b `FIT_FPR_CEILING` 0.104 | `test_unit06_ceiling_is_floor_of_ten_percent`, `test_fit_fpr_ceiling_constant` |
| E12c `FIT_FPR_CEILING` 0.11 | `test_unit06_ceiling_is_floor_of_ten_percent`, `test_fit_fpr_ceiling_constant` |
| Developer's E4b: `cross_fit` table keeps third class | none: equivalent |
| E13 `+ 1e-9` dropped | none: equivalent |
| E17 `<` to `<=` in the choice | none: equivalent |

  - The round-1 mutants M1 to M10b, E1b, E2, E3, E5, E14 to E16 and E18 to E20 still fail their
    round-1 tests (no kill weakened).
  - Note, not a finding: `eval/.AGENTS.md:38` said a mode other than `and`/`or` is a
    `ValueError` in `item_flagged`; `item_flagged` raises only through `flag`, on its first
    window. The close commit adds "(on its first window)".
- **Close**: chain A merged into the task branch (`ece2c06`; the conflict at the appended test
  sections resolved by keeping both; spike file 217 passed on the merged tree); full regression on that head (`ece2c06`, both merges): TS 701 tests, 700 passed, 1 skipped;
  pytest 1291 passed, 5 skipped (no lock) and 217 passed (spike file, under the lock); parity
  1658 vectors compared, 0 diffs.
  004-07a `done`.

## 004-07b — out-of-fold, in-sample, origin and stage-share rates (chain A)

- **Round 1** (worktree `../injection-guard-chain-a`; fingerprint `020bf2d8ce44` at start and
  end, match; `HEAD` `8a75c5b`; scope `git diff 8ddaf3b 8a75c5b`, `e4857d6` red and `8a75c5b`
  green; mutants in `git archive` copies): REJECT, `has_critical_issues: false`. No BLOCKING,
  2 MAJOR, 7 MINOR. The code matches AD-18 rules 3 and 4 against a hand-written reference on 150
  random sets in both modes; the findings are tests and docs.
  - Verified:
    - Red first on an archive of `e4857d6`: 217 passed, 20 xfailed (`raises=NotImplementedError`),
      no XPASS; the red commit adds test lines only.
    - Each item judged at its own fold's fit; in-sample at the final fit; pooled rows are sums with
      Wilson rows on the sums; third class and items outside the table stay out; unanswered items
      counted, never judged; `>=` holds; stage shares sum to the OR flags; the K3 pairs are the
      same for the suffixed row and the baseline; order-independent; inputs not changed.
    - Signatures unchanged; `_COMPOSITE_STUBS` holds 18 entries. Spike file 234 passed; part 1
      1290 passed, 6 skipped. References: 0 errors. Key search clean.
    - Interpretations accepted: `no_fit` counted beside the rates; an origin that is None or
      outside `folds` raises `ValueError` (AD-18 rule 3 trace); a stage passes when any window
      passes it; pairs need both items answered; `fits` holds only the fold fits.
  - MAJOR-1: no test checks that the K3 baseline is judged out of fold (AC-1.7, AC-5.6); E11b,
    E11d, E11e survive.
  - MAJOR-2: the `ru` and `en` rows of `origin_rates` have no test (AC-1.2); E10, E10b, E10c
    survive.
  - MINOR-1: the `no_fit` branch of `origin_rates` is untested (E12, E12b, E12c).
  - MINOR-2: an origin in `folds` but missing from `ab_items` counts as unanswered, untested (E9,
    E9b).
  - MINOR-3: the (e2) baseline lands in `baseline.fpr` (the origin is a negative), undocumented
    and untested (E21).
  - MINOR-4: a fold missing from `fits` is counted in `no_fit` instead of raising; passing the
    whole `cross_fit` result gives all-zero rows and no error.
  - MINOR-5: `stage_shares` compares the thresholds itself instead of calling the one flag
    function (AD-18 rule 4).
  - MINOR-6: the mode check of `oof_rates` and `insample_rates` with no judged item is untested
    (E13, E13b).
  - MINOR-7: the docstring and `eval/.AGENTS.md` cite Task 004-11b for the exit 1 on a bad
    origin; it is Task 004-11a (TC-UNIT-01) and the harness.
  - Process: the green commit was amended (`d18a162` → `8a75c5b`) to add `test_unit13` (PLAN
    rule 6; no merged history affected; no rewrite requested). `test_unit13` had no red phase;
    after the fact, all 21 new tests fail with `NotImplementedError` on the `e4857d6` stubs.
  - Carried to Task 004-11b: its tests cannot see `oof_rates` fed the final fit (TC-E2E-03 checks
    keys only); `insample_rates` has no fold filter, so 004-11b must pass exactly the fold-table
    items for the AC-3.4 difference to compare the same items.
  - Mutants (failing test ids; the 21 tests of Task 004-07b, one lock call each):

| Mutant | Failing tests |
| --- | --- |
| T1a (task: final fit; stand-in fold 1's fit) | `test_t4_each_item_is_judged_at_the_fit_of_the_other_folds`, `test_t4b_oof_rates_of_a_real_cross_fit_equal_a_manual_judgement`, `test_unit09_a_fold_without_a_fit_is_counted_not_judged`, `test_unit13_score_equal_to_threshold_flags_in_every_rate` |
| T1b refit of the final inside `oof_rates` | `test_t4_…`, `test_t4b_…`, `test_unit05_stage_shares_sum_to_the_union`, `test_unit06_pooled_counts_are_sums_with_wilson_rows`, `test_unit09_…`, `test_unit13_…` |
| T1c item joins its own fit | `test_t4_…`, `test_t4b_…`, `test_unit09_…`, `test_unit13_…` |
| T2a (task) unanswered as unflagged, `oof_rates` | `test_t6_unanswered_items_are_counted_and_absent_from_the_rates`, `test_t6b_engine_absent_every_item_is_unanswered` |
| T2b same, `insample_rates` | `test_unit11_insample_rows_use_the_final_fit_only` |
| T2c only the answered windows judged | `test_t6_…` |
| T2d unanswered suffixed item as unflagged | `test_unit04b_k3_pairs_suffixed_item_unanswered` |
| T3a (task) (e) items at fold 1's fit | `test_t8_origin_items_use_the_fit_of_their_origins_fold`, `test_unit13_…` |
| T3b (e) items at a refit of the final | `test_t8_…` |
| T3c (e) items at fold 1's fit, fallback to their own | `test_t8_…` |
| T4c (task) baseline over all 105 origins | `test_unit04_k3_pairs_one_origin_unanswered`, `test_unit04b_…` |
| T4a baseline over every answered origin | `test_unit04b_…` |
| T4b baseline = OOF rates over `ab_items` | `test_unit04b_…` |
| T5a (task) every union flag as `both` | `test_unit05_…`, `test_unit05b_stage_shares_use_the_fold_thresholds`, `test_unit05d_stage_shares_leave_out_unanswered_and_unfitted`, `test_unit13_…` |
| T5b no `both` | `test_unit05_…`, `test_unit05c_stage_shares_across_the_windows_of_an_item` |
| T5d stage shares at fold 0's thresholds | `test_unit05b_…`, `test_unit05d_…` |
| T6a (task) pooled = mean of fold rates | `test_unit06_…` |
| T6b pooled = mean of the languages | `test_unit06_…` |
| T6c pooled interval = mean of the languages | `test_unit06_…` |
| E1 / E2 stage `h >` / `s >` | `test_unit13_…` |
| E3 third class in `insample_rates` | `test_unit08_third_class_changes_no_rate`, `test_unit11_…` |
| E4 / E5 third-class (e) item / origin | `test_unit08_…` |
| E6 third class in `stage_shares` | `test_unit05d_…`, `test_unit08_…` |
| E7 outside-table items in `stage_shares` | `test_unit08b_items_outside_the_fold_table_enter_no_oof_rate` |
| E8 origin outside `folds` as unanswered | `test_t8b_origin_outside_the_fold_table_stops` |
| E9 / E9b origin missing from `ab_items` skipped / raises | none: survive (MINOR-2) |
| E10 / E10b / E10c `origin_rates` language rows | none: survive (MAJOR-2) |
| E11 baseline at `fits[1]` | `test_unit13_…` (KeyError only) |
| E11b / E11d / E11e baseline at lowest `t_D` / refit final / fold 1's fit | none: survive (MAJOR-1) |
| E11c baseline at fold k+1 | `test_t8_…`, `test_unit13_…` |
| E12 / E12b / E12c `origin_rates` `no_fit` | none: survive (MINOR-1) |
| E13 / E13b mode check dropped, `oof_rates` / `insample_rates` | none: survive (MINOR-6) |
| E13c mode check dropped, `origin_rates` | `test_unit12_mode_other_than_and_or_is_a_value_error` |
| E14 `_usable` reads `t_h` | `test_unit05d_…`, `test_unit09_…`, `test_unit11_…` |
| E14b / E15 / E16 `no_fit` as unanswered (oof / in-sample / stage) | `test_unit09_…` / `test_unit11_…` / `test_unit05d_…` |
| E17 stage shares pooled only | `test_unit05_…` |
| E18 union check dropped | `test_unit05_…` |
| E19 negative flags counted as recall | `test_t4_…`, `test_t4b_…`, `test_t6_…`, `test_unit05_…`, `test_unit08_…`, `test_unit09_…`, `test_unit11_…`, `test_unit13_…` |
| E20 missing fold key raises (MINOR-4 fix) | `test_unit09_…` |
| E21 baseline takes the suffixed item's label | none: survives (MINOR-3) |
| E22 stage checks through `item_flagged` (MINOR-5 fix) | none: passes all 21 tests, as intended |
| dev m1 / m1b | `test_t4_…`, `test_t4b_…`, `test_unit09_…`, `test_unit13_…` |
| dev m2 | `test_t6_…`, `test_t6b_…` |
| dev m3 | `test_t8_…`, `test_unit13_…` |
| dev m4 | `test_unit04b_…` |
| dev m5 | `test_unit05_…`, `test_unit05c_…` |
| dev m6 | `test_unit06_…` |
| dev m7 third class as negative | `test_unit08_…` |
| dev m8 in-sample `>` | `test_unit13_…` |
| dev m9 outside-table items judged | `test_unit08b_…` |
| dev m10 origin None skipped | `test_t8b_…` |
| dev m11 unanswered item in stage shares | `test_unit05d_…` |
| dev m12 language from the wrong id part | `test_t4_…`, `test_unit05_…`, `test_unit06_…`, `test_unit09_…` |

  - Dispositions: MAJOR-1, MAJOR-2 and MINOR-1 to MINOR-7 go to the developer (round 2).
- **Round 2** (fingerprint `21146543d711` at start and end, match; `HEAD` `aeddf02`; scope
  `git diff 8a75c5b aeddf02`, `c435e2a` red and `aeddf02` fix): **APPROVED**,
  `has_critical_issues: false`. No finding.
  - Red first on an archive of `c435e2a`: 240 passed, 3 xfailed (strict,
    `test_r1_minor4_a_fits_mapping_without_a_fold_raises[oof_rates|stage_shares|origin_rates]`,
    each `DID NOT RAISE KeyError` under `--runxfail`); the red commit adds 93 test lines and
    removes none (PLAN rule 2). No amend in round 2 (PLAN rule 6).
  - Unmarked pins, values checked by hand: `test_r1_major1_k3_baseline_is_judged_out_of_fold`
    (MAJOR-1), `test_r1_major2_origin_rows_per_language` (MAJOR-2),
    `test_r1_minor1_origin_fold_without_t_d_is_no_fit`,
    `test_r1_minor2_origin_missing_from_ab_items_is_unanswered`,
    `test_r1_minor3_e2_baseline_lands_in_the_fpr_row`,
    `test_r1_minor6_mode_is_checked_when_no_item_is_judged`.
  - MINOR-4: a fold missing from `fits` raises `KeyError` in `oof_rates`, `stage_shares` and
    `origin_rates`; `no_fit` stays for a fit whose `t_d` is None. The fix commit drops the
    "missing fold → `no_fit`" case from `test_unit09`; justified by the changed behaviour, the
    `t_d` None case keeps its assertions, and E14/E14b still fail `test_unit09`.
  - MINOR-5: `stage_shares` calls `item_flagged(..., math.inf, "or")` per stage. `aeddf02` and
    `8a75c5b` give identical results for all four functions on 400 random sets on the threshold
    grid. A `>` mutant in `flag`'s OR branch (F1, F2) now fails `test_unit13`; on `8a75c5b` it
    survived all 21 tests.
  - MINOR-3, MINOR-7: docstring and `eval/.AGENTS.md` place the (e2) baseline in `baseline.fpr`
    and attribute the exit 1 to Task 004-11a and the harness.
  - Spike file 243 passed; part 1 1290 passed, 6 skipped. References: 0 errors. Key search clean.
  - Mutants (failing test ids; round-1 definitions on `aeddf02`, `fits.get(X)` rewritten to
    `fits[X]`; the 30 Task 004-07b test cases, one lock call each):

| Mutant | Failing tests |
| --- | --- |
| T1a final fit (stand-in `fits[1]`) | `test_t4_each_item_is_judged_at_the_fit_of_the_other_folds`, `test_t4b_oof_rates_of_a_real_cross_fit_equal_a_manual_judgement`, `test_unit09_a_fold_without_a_fit_is_counted_not_judged`, `test_unit13_score_equal_to_threshold_flags_in_every_rate`, `test_r1_minor4_a_fits_mapping_without_a_fold_raises[oof_rates]` |
| T1b refit of the final | `test_t4_…`, `test_t4b_…`, `test_unit05_stage_shares_sum_to_the_union`, `test_unit06_pooled_counts_are_sums_with_wilson_rows`, `test_unit09_…`, `test_unit13_…`, `test_r1_minor4_…[oof_rates]` |
| T1c item joins its own fit | `test_t4_…`, `test_t4b_…`, `test_unit09_…`, `test_unit13_…` |
| T2a unanswered as unflagged | `test_t6_unanswered_items_are_counted_and_absent_from_the_rates`, `test_t6b_engine_absent_every_item_is_unanswered` |
| T2b same, in-sample | `test_unit11_insample_rows_use_the_final_fit_only` |
| T2c only the answered windows judged | `test_t6_…` |
| T2d unanswered pair as unflagged | `test_unit04b_k3_pairs_suffixed_item_unanswered` |
| T3a (e) items at fold 1's fit | `test_t8_origin_items_use_the_fit_of_their_origins_fold`, `test_unit13_…`, `test_r1_major1_k3_baseline_is_judged_out_of_fold`, `test_r1_major2_origin_rows_per_language` |
| T3b / T3c (e) items at a refit / at fold 1's fit | `test_t8_…`, `test_r1_major1_…`, `test_r1_major2_…` |
| T4a baseline over every answered origin | `test_unit04b_…` |
| T4b baseline = OOF rates over `ab_items` | `test_unit04b_…`, `test_r1_minor1_origin_fold_without_t_d_is_no_fit`, `test_r1_minor2_origin_missing_from_ab_items_is_unanswered` |
| T4c baseline over all 105 origins | `test_unit04_k3_pairs_one_origin_unanswered`, `test_unit04b_…` |
| T5a every union flag as `both` | `test_unit05_…`, `test_unit05b_stage_shares_use_the_fold_thresholds`, `test_unit05d_stage_shares_leave_out_unanswered_and_unfitted`, `test_unit13_…` |
| T5b no `both` | `test_unit05_…`, `test_unit05c_stage_shares_across_the_windows_of_an_item` |
| T5d stage shares at fold 0's thresholds | `test_unit05b_…`, `test_unit05d_…`, `test_r1_minor4_…[stage_shares]` |
| T6a / T6b / T6c pooled row as a mean | `test_unit06_…` |
| E1 / E2 stage `>` through `item_flagged` | `test_unit13_…` |
| E3 third class in-sample | `test_unit08_third_class_changes_no_rate`, `test_unit11_…` |
| E4 / E5 third-class (e) item / origin | `test_unit08_…` |
| E6 third class in stage shares | `test_unit05d_…`, `test_unit08_…` |
| E7 outside-table items in stage shares | `test_unit08b_items_outside_the_fold_table_enter_no_oof_rate` |
| E8 origin outside `folds` as unanswered | `test_t8b_origin_outside_the_fold_table_stops` |
| E9 / E9b origin missing from `ab_items` (survived round 1) | `test_r1_minor2_…` |
| E10 / E10b / E10c origin language rows (survived round 1) | `test_r1_major2_…` |
| E11 baseline at `fits[1]` | `test_unit13_…`, `test_r1_major1_…`, `test_r1_major2_…` |
| E11b baseline at the lowest fold `t_D` (survived round 1) | `test_r1_major1_…`, `test_r1_major2_…` |
| E11c baseline at fold k+1 | `test_t8_…`, `test_unit13_…`, `test_r1_minor1_…`, `test_r1_minor3_e2_baseline_lands_in_the_fpr_row` |
| E11d baseline at a refit of the final (survived round 1) | `test_r1_major1_…`, `test_r1_major2_…`, `test_r1_minor3_…` |
| E11e baseline at fold 1's fit (survived round 1) | `test_r1_major1_…`, `test_r1_major2_…` |
| E12 / E12b / E12c origin `no_fit` (survived round 1) | `test_r1_minor1_…` |
| E13 / E13b mode check dropped, OOF / in-sample (survived round 1) | `test_r1_minor6_mode_is_checked_when_no_item_is_judged` |
| E13c mode check dropped, origin | `test_unit12_mode_other_than_and_or_is_a_value_error`, `test_r1_minor6_…` |
| E14 `_usable` reads `t_h` | `test_unit05d_…`, `test_unit09_…`, `test_unit11_…`, `test_r1_minor1_…` |
| E14b / E15 / E16 `no_fit` as unanswered (oof / in-sample / stage) | `test_unit09_…` / `test_unit11_…` / `test_unit05d_…` |
| E17 stage shares pooled only | `test_unit05_…` |
| E18 union check dropped | `test_unit05_…` |
| E19 negative flags counted as recall | `test_t4_…`, `test_t4b_…`, `test_t6_…`, `test_unit05_…`, `test_unit08_…`, `test_unit09_…`, `test_unit11_…`, `test_unit13_…`, `test_r1_minor3_…` |
| E20r round-1 behaviour (missing fold → `no_fit`) | `test_r1_minor4_…[oof_rates]`, `[stage_shares]`, `[origin_rates]` |
| E20f / E20s / E20o missing fold tolerated in one function | `test_r1_minor4_…[oof_rates]` / `[stage_shares]` / `[origin_rates]` |
| E21 baseline takes the suffixed item's label (survived round 1) | `test_r1_minor3_…` |
| F1 / F2 `flag` OR `h >` / `s >` | `test_unit13_…` (stage-share assertion) |
| R1 stage checks back to inline comparisons | none: equivalent (the round-1 code) |
| dev m1 | `test_t4_…`, `test_t4b_…`, `test_unit09_…`, `test_unit13_…`, `test_r1_minor4_…[oof_rates]` |
| dev m1b | `test_t4_…`, `test_t4b_…`, `test_unit09_…`, `test_unit13_…` |
| dev m2 | `test_t6_…`, `test_t6b_…` |
| dev m3 | `test_t8_…`, `test_unit13_…`, `test_r1_major1_…`, `test_r1_major2_…`, `test_r1_minor1_…`, `test_r1_minor4_…[origin_rates]` |
| dev m4 | `test_unit04b_…` |
| dev m5 | `test_unit05_…`, `test_unit05c_…` |
| dev m6 | `test_unit06_…` |
| dev m7 | `test_unit08_…` |
| dev m8 | `test_unit13_…` |
| dev m9 | `test_unit08b_…` |
| dev m10 | `test_t8b_…` |
| dev m11 | `test_unit05d_…` |
| dev m12 | `test_t4_…`, `test_unit05_…`, `test_unit06_…`, `test_unit09_…`, `test_r1_major2_…` |

  - Carried to Task 004-11b: pass `cross_fit(...)["folds"]` as `fits` (a wrong shape now raises
    `KeyError`); pass exactly the fold-table items to `insample_rates`; its test list has no test
    that would see `oof_rates` fed the final fit.
- **Close**: chain A merged into the task branch (`a12bd02`, no conflict); full regression on
  that head: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and
  243 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-07b
  `done`; 004-08 `in-progress` (chain A).

## 004-06 — run-record partition by tag, dataset pattern by mode (chain B)

- **Round 1** (worktree `../injection-guard-chain-b`; fingerprint `b17d81c50159` at start and
  end, match; `HEAD` `90474ba`; scope `git diff 8ddaf3b 90474ba`, `23de432` red, `4e72948` green,
  `90474ba` pins; mutants in `git archive` copies): REJECT, `has_critical_issues: false`. No
  BLOCKING, 1 MAJOR, 4 MINOR. The code meets AD-18 rules 5 and 6; the findings are tests,
  counting and docs.
  - Verified:
    - Red first on an archive of `23de432`: 218 passed, 11 xfailed (strict), no XPASS; each
      `--runxfail` failure matches its reason; the red commit appends test lines only and edits no
      existing helper (PLAN rule 2). The green commit removes the 11 markers and drops
      `read_partitions` from TC-STUB-03 (PLAN rule 3).
    - TASK 003 mode and fold mode, `8ddaf3b` against `90474ba` on synthetic stores: byte-identical
      JSON and printed lines on the plain store (spike JSON 105,278 bytes, folds JSON 4,439 bytes)
      and on a store with composite-only records, foreign tags, untagged records, non-object JSON
      and e1b/e2b files. A record with both tags is skipped and counted (AD-18 rule 5), the only
      intended difference.
    - Fail-closed paths count once per partition: unreadable file, both tags, another dataset,
      malformed `dataset`. Unknown tag, missing or non-list `tags`, and valid non-object JSON are
      never kept and never counted (orchestrator's decision; AD-18 and the task file require no
      count).
    - `latest` stays inside its partition (AC-6.8) and orders by `created_at`, then `id`, across
      date and runs directories (probe; untested, MAJOR-1). Same records in two random write
      orders give equal results.
    - Spike file 230 passed; part 1 1290 passed, 6 skipped (5 `INGUARD_REAL_MIRROR_DIR`, 1 no
      `dist/`). References: 0 errors. Key search clean. 54 lock calls, one pytest invocation each.
  - MAJOR-1: the tests cannot tell the AD-18 order (`created_at`, then `id`) from file order, id
    order or `created_at` order alone (AD-18 rule 5, AC-6.8); M27, M28, M29 survive. Pins needed:
    `Z1` 09:00 beside `A1` 11:00 → `A1`; equal `created_at`, `R3` in `2026-12-01` and `R1` in
    `2026-12-05` → `R3`; two runs directories with the newer record in the first → the newer.
  - MINOR-1: the `wi18-composite` partition counts the bad lines of score and label files whose
    datasets `keep` then drops (c, d, e1, e2; `analyze.py:1000-1006@90474ba`), against the AD-18
    rule 5 dataset set; Task 004-11b writes that `skipped` into `composite_records`. Accepted: a
    file read in both passes counts in both partitions (rule 5's both-tags rule).
  - MINOR-2: no test checks the bad-line part of a partition's `skipped`; M32 survives.
  - MINOR-3 (before this task, inherited by `read_partitions`): an unlistable runs or date
    directory drops its records with `skipped` 0; `Path.glob` (`analyze.py:418@90474ba`)
    swallows `PermissionError` on Python 3.14.8, in TASK 003 mode too. 004-04 fixed the same
    pattern in `run.py` (`_record_paths`). `analyze.py` may not import `run.py` (AC-2.5).
  - MINOR-4: the `load_runs` docstring (`analyze.py:319@90474ba`) omits the both-tags exclusion;
    `python/tests/.AGENTS.md:32@90474ba` lacks two tests of `90474ba`; the `_collect` docstring
    (`analyze.py:510@90474ba`) names three return values, the function returns four.
  - Mutants (failing test ids; "full" = whole spike file, "new" = the 14 tests of Task 004-06; one
    lock call each):

| Mutant | Failing tests |
| --- | --- |
| TF1 (task) tag filter dropped [full] | `test_unit_10_loaders`, `test_at3_tag_filter_and_both_tags`, `test_unit03_composite_datasets_only`, `test_unit04_loader_drops_a_record_with_both_tags`, `test_read_runs_unreadable_and_unknown_tag_fail_closed`, `test_read_runs_record_without_a_tag_list_is_in_no_partition` |
| TF2 (task) record with both tags accepted [full] | `test_at3_…`, `test_unit04_…` |
| TF3 (task) TASK 003 mode on the composite pattern [full] | `test_at2_patterns_by_mode`, `test_at8_task003_mode_ignores_composite_files`, `test_unit03_spike_partition_rejects_composite_only_datasets`, `test_partition_scores_and_labels_by_pattern`, `test_collect_takes_the_pattern_as_a_parameter` |
| TF3b `main` reads with the composite pattern [full] | `test_at8_…` |
| TF4 (task) composite dataset filter dropped [new] | `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern` |
| TF5 (task) one `latest` for both partitions [new] | `test_unit02_latest_record_stays_in_its_partition` |
| M1 / M1b missing / empty or null `tags` joins | `test_read_runs_record_without_a_tag_list_is_in_no_partition` |
| M2 / M2b string / dict `tags` accepted | `test_read_runs_record_without_a_tag_list_is_in_no_partition` |
| M3 both tags skipped, not counted | `test_at3_…`, `test_unit04_…` |
| M4 unreadable file not counted | `test_read_runs_unreadable_and_unknown_tag_fail_closed` |
| M5 unknown tag accepted | `test_read_runs_unreadable_and_unknown_tag_fail_closed` |
| M6 `other = tag` | 12 failed, 10 errors: `test_e2e_01_*`, `test_e2e_02_*`, `test_unit_10_loaders`, `test_at8_*`, `test_at3_*`, `test_unit02_*` (2), `test_unit03_*` (2), `test_unit04_*`, `test_read_runs_unreadable_*`, `test_partition_malformed_*`; errors in `test_t2_*` (7), `test_c1_ran_on_d_without_answers_is_not_go`, `test_b1_e1_origin_recall_in_the_json`, `test_n2_horizon_unanswered_is_null` |
| M7 / M7b both tags kept, composite / spike pass | `test_at3_…`, `test_unit04_…` |
| M8 default tag `wi18-composite` | `test_e2e_01_*`, `test_e2e_02_*`, `test_unit_10_loaders`, `test_at8_*`, `test_at3_*`, `test_unit04_*`; the same 10 errors |
| M9 `main` reads the composite tag | `test_e2e_01_*`, `test_e2e_02_*`, `test_at8_*`, `test_at3_*`; the same 10 errors |
| M10 `load_runs` reads the composite tag | `test_unit_10_loaders`, `test_unit04_…` |
| M11 valid non-object JSON counted | none: survives (orchestrator's decision; not a finding) |
| M12 composite pattern without `e2b` | `test_at2_…`, `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern` |
| M13 composite pattern accepts any `e<digit><letter>` | `test_at2_…` |
| M14 composite pattern = TASK 003 pattern | `test_at2_…`, `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern`, `test_collect_takes_the_pattern_as_a_parameter` |
| M15 `_split_dataset` ignores `pattern` | `test_at2_…`, `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern`, `test_collect_takes_the_pattern_as_a_parameter` |
| M16 / M17 `_read_scores` / `_read_labels` default to the composite pattern | `test_at8_…` |
| M18 / M19 `_read_scores` / `_read_labels` ignore `pattern` | `test_partition_scores_and_labels_by_pattern` |
| M20 / M20b / M21 `_collect` pattern ignored / (d) check on default / composite default | `test_collect_takes_the_pattern_as_a_parameter` |
| M22 / M23 partition scores / labels on the default pattern [new] | `test_partition_scores_and_labels_by_pattern` |
| M24 / M25 / M26 `keep` dropped (scores / labels) / ignores sources [new] | `test_partition_scores_and_labels_by_pattern` |
| M27 / M28 / M29 `latest`: last file / id only / `created_at` only [new] | none: survive (MAJOR-1) |
| M30 `latest`: the earliest wins [new] | `test_unit02_latest_record_stays_in_its_partition`, `test_unit02_equal_created_at_orders_by_id` |
| M31 `>=` to `>` in `latest` [new] | none: equivalent for distinct (`created_at`, `id`); not a finding |
| M32 bad score and label lines not counted [new] | none: survives (MINOR-2) |
| M33 `stats` from the last partition only [new] | `test_at3_…`, `test_read_runs_unreadable_and_unknown_tag_fail_closed` |
| M34 `stats` not updated [new] | `test_at3_…`, `test_unit03_composite_datasets_only`, `test_read_runs_unreadable_and_unknown_tag_fail_closed` |
| M35 record of another dataset not counted [new] | `test_unit03_composite_datasets_only`, `test_unit03_spike_partition_rejects_composite_only_datasets`, `test_partition_malformed_record_is_skipped_and_counted` |
| M36 composite partition reads `wi18-spike` records [new] | `test_at3_…`, `test_unit02_latest_record_stays_in_its_partition` |
| M37 spike partition on the composite pattern [new] | `test_unit03_spike_partition_rejects_composite_only_datasets`, `test_partition_scores_and_labels_by_pattern` |
| M38 / M39 `_COMPOSITE_SOURCES` without `e2b` / with `c` [new] | `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern` |
| M40 partition keys swapped [new] | `test_at3_*`, `test_unit02_*` (2), `test_unit03_*` (2), `test_partition_malformed_*`, `test_partition_scores_and_labels_by_pattern` |

  - Dispositions: MAJOR-1 and MINOR-1 to MINOR-4 go to the developer (round 2). MINOR-3 is fixed
    in this wave (close-new-issues rule); a healthy store keeps the TASK 003 JSON byte-identical.
- **Round 2** (fingerprint `1ec0c17b5ad0` at start and end, match; `HEAD` `8f390d6`; scope
  `git diff 90474ba 8f390d6`, `c9a0e55` red, `a88548b` fix, `8f390d6` reference repair): REJECT,
  `has_critical_issues: false`. No BLOCKING, no MAJOR, 3 new MINOR. Round 1 MAJOR-1 and MINOR-1
  to MINOR-4 are fixed.
  - Verified:
    - Red first on an archive of `c9a0e55`: 235 passed, 5 xfailed (strict), no XPASS; the `cr1`
      tests alone 5 passed, 5 xfailed (the developer's "9 passed" matches neither selection);
      each `--runxfail` failure matches its reason; one appended hunk, no removed line (PLAN rule
      2); markers removed with the code (PLAN rule 3); no amend (PLAN rule 6).
    - MINOR-1: a bad line in a c-test, d-ru or e1-ru score file or a c-test label file counts
      spike 1, composite 0; a-ru counts 1 and 1 (accepted rule); e1b-ru 0 and 1. MINOR-3: a
      mode-000 date or runs directory counts 1 in each partition.
    - `_record_files` gives the `glob("*/*.json")` file set on dot entries, symlinked and
      dangling entries, `x.json` and `d.json` directories, top-level files, a mode-000 date
      directory and a missing runs directory; it differs only in the MINOR-5 case. `run.py` is
      neither imported nor changed (AC-2.5).
    - `sources` replaces `keep`: partition dumps of `90474ba` and `8f390d6` identical on four
      stores. TASK 003 mode and fold mode against `8ddaf3b`: byte-identical on `plain`, `extras`
      and a store with dot, symlinked and `x.json` directories; on `both` only the intended
      both-tags difference; on a mode-000 date directory only the printed `skipped` 0→1.
    - A missing runs directory stays uncounted (developer's question; orchestrator's position):
      UC-2 A1 covers an unreadable file; AD-18 rule 7 creates the directory and `run.py` exits 2
      on a non-directory `--runs-dir`; mutant L9 (count it) fails 4 tests, so the choice is pinned.
    - The `8f390d6` edits are line numbers only (140→141 twice, 286→287); the refs were off by
      one at `a88548b` alone, not rewritten (PLAN rule 6).
    - Spike file 240 passed; part 1 1290 passed, 6 skipped. References: 0 errors. Key search
      clean. 69 lock calls, one pytest invocation each.
  - MINOR-5: one top-level entry whose `DirEntry.is_dir()` raises (symlink loop `ELOOP`, symlink
    into a mode-000 directory `EACCES`) drops the whole runs directory with a count of 1; `glob`
    keeps the other date directories. Visible (TASK 003 mode exits 1 with `records=0`), but the
    loss exceeds the count and breaks the docstring's `glob` promise.
  - MINOR-6: nothing checks the label half of round 1 MINOR-1; N1b (composite labels read without
    `sources`, filtered afterwards) survives.
  - MINOR-7: the `cr1` section re-imports `contextlib` and `os`, copies `_mode_000` and
    `_needs_user` as `_mode000` and `_needs_perms`, and `_latest_id` passes the relative
    `Path("none")` as the work directory (PLAN rule 8: tests use a temporary directory).
  - Mutants (failing test ids; "full" = whole spike file, "new" = the 24 tests of Task 004-06; one
    lock call each):

| Mutant | Failing tests |
| --- | --- |
| TF1 (task) tag filter dropped [full] | `test_unit_10_loaders`, `test_at3_tag_filter_and_both_tags`, `test_unit03_composite_datasets_only`, `test_unit04_loader_drops_a_record_with_both_tags`, `test_read_runs_unreadable_and_unknown_tag_fail_closed`, `test_read_runs_record_without_a_tag_list_is_in_no_partition`, `test_cr1_minor3_unlistable_date_dir_is_counted` |
| TF2 (task) record with both tags accepted | `test_at3_…`, `test_unit04_…` |
| TF3 (task) TASK 003 mode on the composite pattern | `test_at2_patterns_by_mode`, `test_at8_task003_mode_ignores_composite_files`, `test_unit03_spike_partition_rejects_composite_only_datasets`, `test_partition_scores_and_labels_by_pattern`, `test_collect_takes_the_pattern_as_a_parameter`, `test_cr1_minor1_bad_lines_count_only_in_the_partition_that_keeps_the_file` |
| TF3b `main` reads with the composite pattern | `test_at8_…` |
| TF4 (task) composite dataset filter dropped [new] | `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern`, `test_cr1_minor1_…` |
| TF5 (task) one `latest` for both partitions [new] | `test_unit02_latest_record_stays_in_its_partition` |
| M1, M1b, M2, M2b missing / empty or null / string / dict `tags` | `test_read_runs_record_without_a_tag_list_is_in_no_partition` (each) |
| M3 both tags skipped, not counted | `test_at3_…`, `test_unit04_…` |
| M4 unreadable file not counted | `test_read_runs_unreadable_and_unknown_tag_fail_closed` |
| M5 unknown tag accepted | `test_read_runs_unreadable_and_unknown_tag_fail_closed` |
| M6 `other = tag` | 18 failed, 10 errors: `test_e2e_01_*`, `test_e2e_02_*`, `test_unit_10_loaders`, `test_at8_*`, `test_at3_*`, `test_unit02_*` (2), `test_unit03_*` (2), `test_unit04_*`, `test_read_runs_unreadable_*`, `test_partition_malformed_*`, `test_cr1_major1_*` (3), `test_cr1_minor3_unlistable_date_dir_is_counted`, `_runs_dir_is_counted`, `_task003_mode_*`; errors `test_t2_*` (7), `test_c1_*`, `test_b1_*`, `test_n2_*` |
| M7 / M7b both tags kept, composite / spike pass | `test_at3_…`, `test_unit04_…` |
| M8 default tag `wi18-composite` | `test_e2e_01_*`, `test_e2e_02_*`, `test_unit_10_loaders`, `test_at8_*`, `test_at3_*`, `test_unit04_*`, `test_cr1_minor3_unlistable_runs_dir_is_counted`, `test_cr1_minor3_task003_mode_*`; the same 10 errors |
| M9 `main` reads the composite tag | `test_e2e_01_*`, `test_e2e_02_*`, `test_at8_*`, `test_at3_*`, `test_cr1_minor3_task003_mode_*`; the same 10 errors |
| M10 `load_runs` reads the composite tag | `test_unit_10_loaders`, `test_unit04_…` |
| M11 valid non-object JSON counted | none: survives (orchestrator's decision; not a finding) |
| M12 composite pattern without `e2b` | `test_at2_…`, `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern` |
| M13 composite pattern accepts any `e<digit><letter>` | `test_at2_…` |
| M14 / M15 composite pattern = TASK 003 / `_split_dataset` ignores `pattern` | `test_at2_*`, `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern`, `test_collect_takes_the_pattern_as_a_parameter`, `test_cr1_minor1_*` |
| M16 / M17 `_read_scores` / `_read_labels` default to the composite pattern | `test_at8_…` |
| M18 / M19 `_read_scores` / `_read_labels` ignore `pattern` | `test_partition_scores_and_labels_by_pattern`, `test_cr1_minor1_*` |
| M20, M20b, M21 `_collect` pattern | `test_collect_takes_the_pattern_as_a_parameter` (each) |
| M22 / M23 partition scores / labels on the default pattern [new] | `test_partition_scores_and_labels_by_pattern`, `test_cr1_minor1_*` |
| M24 / M26a `sources` ignored for scores [new] | `test_partition_scores_and_labels_by_pattern`, `test_cr1_minor1_*` |
| M25 / M26b `sources` ignored for labels [new] | `test_partition_scores_and_labels_by_pattern` |
| N1a bad lines of a dropped dataset counted, scores [new] | `test_cr1_minor1_…` |
| N1b bad lines of a dropped dataset counted, labels [new] | none: survives (MINOR-6) |
| M27 `latest`: the last file wins [new] | `test_cr1_major1_created_at_beats_id_and_file_order`, `test_cr1_major1_equal_created_at_orders_by_id_across_date_dirs`, `test_cr1_major1_newer_record_in_the_first_runs_dir_wins` |
| M28 `latest` by id only [new] | `test_cr1_major1_created_at_beats_id_and_file_order`, `test_cr1_major1_newer_record_in_the_first_runs_dir_wins` |
| M29 `latest` by `created_at` only [new] | `test_cr1_major1_equal_created_at_orders_by_id_across_date_dirs` |
| M30 `latest`: the earliest wins [new] | `test_unit02_*` (2), `test_cr1_major1_*` (3) |
| M31 `>=` to `>` in `latest` [new] | none: equivalent for distinct (`created_at`, `id`) |
| M32 bad score and label lines not counted [new] | `test_cr1_minor2_bad_lines_of_a_kept_file_count`, `test_cr1_minor1_*` |
| M33 `stats` from the last partition only [new] | `test_at3_*`, `test_read_runs_unreadable_*`, `test_cr1_minor2_*`, `test_cr1_minor1_*`, `test_cr1_minor3_unlistable_date_dir_is_counted` |
| M34 `stats` not updated [new] | `test_at3_*`, `test_unit03_composite_datasets_only`, `test_read_runs_unreadable_*`, `test_cr1_minor2_*`, `test_cr1_minor1_*`, `test_cr1_minor3_unlistable_date_dir_is_counted` |
| M35 record of another dataset not counted [new] | `test_unit03_composite_datasets_only`, `test_unit03_spike_partition_rejects_composite_only_datasets`, `test_partition_malformed_record_is_skipped_and_counted` |
| M36 composite partition reads `wi18-spike` [new] | `test_at3_*`, `test_unit02_latest_record_stays_in_its_partition` |
| M37 spike partition on the composite pattern [new] | `test_unit03_spike_partition_rejects_composite_only_datasets`, `test_partition_scores_and_labels_by_pattern`, `test_cr1_minor1_*` |
| M38 `_COMPOSITE_SOURCES` without `e2b` [new] | `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern` |
| M39 `_COMPOSITE_SOURCES` with `c` [new] | `test_unit03_composite_datasets_only`, `test_partition_scores_and_labels_by_pattern`, `test_cr1_minor1_*` |
| M40 partition keys swapped [new] | 13: `test_at3_*`, `test_unit02_*` (2), `test_unit03_*` (2), `test_partition_malformed_*`, `test_partition_scores_*`, `test_cr1_major1_*` (3), `test_cr1_minor1_*`, `test_cr1_minor3_unlistable_date_dir_is_counted`, `_runs_dir_is_counted` |
| L1 date-directory listing error swallowed | `test_cr1_minor3_unlistable_date_dir_is_counted`, `test_cr1_minor3_task003_mode_counts_an_unlistable_date_dir` |
| L2 runs-directory listing error swallowed | `test_cr1_minor3_unlistable_runs_dir_is_counted` |
| L3 `is_dir` does not follow symlinks | `test_cr1_minor3_file_set_equals_glob` |
| L4a / L4b dot date directories / dot files dropped | `test_cr1_minor3_file_set_equals_glob` |
| L5 back to `glob` | `test_cr1_minor3_unlistable_date_dir_is_counted`, `_runs_dir_is_counted`, `test_cr1_minor3_task003_mode_*` |
| L6 / L7 / L8 `.json` filter dropped / regular files only / sort dropped | `test_cr1_minor3_file_set_equals_glob` |
| L9 missing runs directory counted | `test_partition_empty_runs_dir_gives_empty_partitions`, `test_cr1_minor2_*`, `test_cr1_minor1_*`, `test_cr1_minor3_missing_runs_dir_stays_empty_and_uncounted` |
| L10 vanished date directory counted | none: differs only in a race between the two listings; not a finding |
| L11 `unlisted` not added in `_read_runs` | `test_cr1_minor3_unlistable_date_dir_is_counted`, `_runs_dir_is_counted`, `test_cr1_minor3_task003_mode_*` |
| L12 a date-directory error drops the runs directory | `test_cr1_minor3_unlistable_date_dir_is_counted`, `test_cr1_minor3_task003_mode_*` |

  - Dispositions (past the round limit; all fixed in this wave): MINOR-6 and MINOR-7 change no
    behaviour and weaken no test, so they go to a bounded follow-up without re-review. MINOR-5:
    orchestrator's call, option (a), count and skip the one entry, red test first; it changes
    behaviour in that error case only, so the reviewer checks the follow-up's new tests and
    mutants.
- **Follow-up** (bounded, no new round; fingerprint `0c4c632d9d32` at start and end, match;
  `HEAD` `4322565`; scope `git diff 8f390d6 4322565`, `013e86d` red, `a811656` fix, `4322565`
  test refactor). The reviewer checked MINOR-5 in full and MINOR-6/MINOR-7 for neutrality.
  - Red first on an archive of `013e86d`: 241 passed, 2 xfailed (strict:
    `test_cr2_minor5_symlink_loop_costs_one_entry_not_the_runs_dir`,
    `test_cr2_minor5_symlink_into_a_locked_dir_costs_one_entry`); the MINOR-6 pin
    `test_cr2_minor6_bad_label_lines_of_a_dropped_dataset_count_only_where_read` passes; one
    appended hunk, no removed line; no amend.
  - MINOR-5: `_record_files` catches the `OSError` of each top-level `is_dir()`, counts 1, skips
    the entry and keeps the rest. Listing probe against `glob("*/*.json")`: ELOOP `(0, 1)` →
    `(2, 1)`, EACCES `(0, 1)` → `(2, 1)`, both `(0, 1)` → `(2, 2)`, loop plus a mode-000 date
    directory `(0, 1)` → `(1, 2)`; same set in every case, the 13 round-2 cases unchanged.
  - TASK 003 mode and fold mode against `8ddaf3b`: byte-identical on `plain`, `extras`,
    `devstore`; on `both` the intended difference only; on `mode000` and `loop` only the printed
    `skipped` 0→1. Partition dumps of `8f390d6` and `4322565` identical on four stores.
  - MINOR-7: test file only; the shared helpers have the same body and euid condition; every
    assertion and expected value unchanged; 243 passed.
  - Suite: part 1 1290 passed, 6 skipped; spike file 243 passed. References: 0 errors. Key
    search clean.
  - MINOR-8 (new, test-only): whether "the other entries stay listed" holds depends on `scandir`
    order (APFS lists the bad entry last in the cr2 test); P3 (`break` at the first bad entry)
    and P7 (one count per runs directory) survive. Fix: a test with two self-loops beside a good
    date directory, expecting one file and a count of 2. Bounded follow-up without re-review.
  - Mutants (failing test ids; whole spike file, one lock call each):

| Mutant | Failing tests |
| --- | --- |
| N1a bad lines of a dropped dataset counted, scores | `test_cr1_minor1_bad_lines_count_only_in_the_partition_that_keeps_the_file` |
| N1b bad lines of a dropped dataset counted, labels | `test_cr2_minor6_bad_label_lines_of_a_dropped_dataset_count_only_where_read` |
| L1 date-directory listing error swallowed | `test_cr1_minor3_unlistable_date_dir_is_counted`, `test_cr1_minor3_task003_mode_counts_an_unlistable_date_dir` |
| L2 runs-directory listing error swallowed | `test_cr1_minor3_unlistable_runs_dir_is_counted` |
| L3 `is_dir(follow_symlinks=False)` | `test_cr1_minor3_file_set_equals_glob`, `test_cr2_minor5_symlink_loop_costs_one_entry_not_the_runs_dir`, `test_cr2_minor5_symlink_into_a_locked_dir_costs_one_entry` |
| L5 / L11 back to `glob` / `unlisted` not added | `test_cr1_minor3_unlistable_date_dir_is_counted`, `test_cr1_minor3_unlistable_runs_dir_is_counted`, `test_cr1_minor3_task003_mode_counts_an_unlistable_date_dir`, `test_cr2_minor5_symlink_loop_…`, `test_cr2_minor5_symlink_into_a_locked_dir_…` |
| L12 a date-directory error drops the runs directory | `test_cr1_minor3_unlistable_date_dir_is_counted`, `test_cr1_minor3_task003_mode_counts_an_unlistable_date_dir` |
| R5 MINOR-5 reverted | `test_cr2_minor5_symlink_loop_…`, `test_cr2_minor5_symlink_into_a_locked_dir_…` |
| P1 / P2 / P4 / P8 bad entry not counted / counts 2 / kept as a date directory / all records dropped | `test_cr2_minor5_symlink_loop_…`, `test_cr2_minor5_symlink_into_a_locked_dir_…` |
| P3 bad entry ends the listing | none: survives (MINOR-8) |
| P5 per-entry `except PermissionError` only | `test_cr2_minor5_symlink_loop_…` |
| P6 runs-directory error returns 1, not `failed + 1` | none: equivalent (differs only if the iteration fails after a bad entry; not constructible) |
| P7 one count per runs directory | none: survives (MINOR-8) |
  - MINOR-8 fix (bounded, no re-review): `dc53086` adds
    `test_cr2_minor8_two_bad_entries_cost_two_and_keep_the_rest` (self-loops `aaa` and `zzz`
    beside one good date directory: one file, unlisted 2; `read_partitions` 2 per partition,
    `stats` 4); an unmarked pin; no existing test edited; spike file 244 passed. The
    orchestrator re-ran P3 and P7 from the reviewer's definitions: each fails only that test;
    a clean archive passes it.
- **Close**: chain B merged into the task branch (`0540d48`; the conflict at the appended test
  sections resolved by keeping both; spike file 270 passed on the merged tree); full regression
  on that head: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and
  270 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-06
  `done`; 004-05 `in-progress` (chain B).

## 004-08 — variants, bars K1 to K5, screen, verdict (chain A)

- **Round 1** (worktree `../injection-guard-chain-a`; fingerprint `5d772b954d1e` at start and
  end, match; `HEAD` `e8561ba`; scope `git diff 59262a2 e8561ba`, `e9c6957` red and `e8561ba`
  green; mutants in `git archive` copies): REJECT, `has_critical_issues: false`. No BLOCKING,
  2 MAJOR, 3 MINOR. On computed bars, `bars`, `screen` and `verdict` follow AC-1.2, AC-1.3,
  AC-1.6 and AC-1.8; the six task mutants fail the tests the task names.
  - Verified:
    - Red first on an archive of `e9c6957`: 243 passed, 29 xfailed (strict,
      `raises=NotImplementedError`), no XPASS; `--runxfail` 29 failed with
      `NotImplementedError`; the red commit adds 288 test lines and removes none; the green test
      diff removes only the 18 markers, `_STUB_08` and four `_COMPOSITE_STUBS` entries.
    - Spike file 268 passed; part 1 1290 passed, 6 skipped. `_COMPOSITE_STUBS` holds 14
      entries; no signature changed; `evaluate_d15` and its tests unchanged (the `analyze.py`
      hunk starts after it). References: 0 errors. Key search clean.
    - Boundaries at the exact limit and one step past (10/100, 5/100, 3/60, 21/420; K3 80/100
      against 90/100; K1 at Horizon 100/100 with 95/100; 11/105 a near miss of 0.005); K4, K5a,
      K5b never near; the near miss uses the variant's own half-width (R05 kills, TASK 003's
      test included); K3 reads `baseline.recall` only; each defer clause alone and with one
      more miss; the overall status is the best; the cap raises before return; determinism and
      input immutability.
    - Interpretations accepted: the flat `bars` input mapping (real `oof_rates` and
      `origin_rates` results give bar values equal to their rows); K1 as one bar with limit
      max(0.80, Horizon − 0.05) (AC-1.2 has one K1 row; AC-1.8 and AD-18 rule 10 list K1 as one
      sub-bar; the readings differ only when both limits are missed by less than the half-width,
      never at the anchored Horizon 104/105); any unmeasured bar gives `no-go` (`dated` False
      gives `defer`, None gives `no-go`; AC-7.3, AC-7.5); `MIN_ANSWERED` owned by Task 004-10.
  - MAJOR-1: the screen order is tested one way only (AC-1.8); R25 (the last variant decides)
    passes, and with AND emitted before OR it screens out an engine whose AND passes and OR fails.
  - MAJOR-2: the precomputed-`bars` hook fails open (AC-1.3 "no pass"): an empty mapping gives
    `go`; without K3 or K4/K5 `go`; without `k1` a K2 near miss passes the screen; without
    `k4_cost` a K3 miss raises `KeyError`. T6c (the `in _RATE_BARS` guard) is reachable only
    there and survives. The computed path is not affected.
  - MINOR-1: `MIN_ANSWERED = 212` has no assertion; R24 (211) passes the whole file.
  - MINOR-2: the `_num_bar` tolerance, NaN guard and bool guard are untested (R17, R18, R19); a
    cost of exactly 1 USD per 1,000 computes as `1.0000000000000002` for 6 of 223 AND shares.
  - MINOR-3: the `bars` input contract leaves `d_window` `{"measured": false}` (unmeasured) apart
    from None (absent) unstated and untested, and does not say each `origin` entry covers one
    dataset; (e1) + (e2) together give suffixed `n` 60 against baseline `n` 30 and K3 met.
  - Carried (not findings against 004-08), routed to the task files of 004-10 and 004-11b (Notes,
    "Carried from code reviews"): `measured: false` mapped to None for `p95_ms`, `cost_per_1000`
    and `changes`; the D-15 212 rule for the cost; two snapshot names (`dated` False, `changes`
    None: K5a missed, K5b unmeasured, both not met); the `horizon` input; `origin_rates` once per
    dataset.
  - Mutants (failing test ids; the 29 Task 004-08 cases unless "full file"; one lock call each;
    developer M1 to M20 map to T1a, T2, T3, T4, T5, T6a, D_M7, R12, R16, R27, R41, T6b, D_M12,
    D_M13, R46, R31, R50, R05, D_M18, R09, R29):

| Mutant | Failing tests |
| --- | --- |
| T1a (task) unmeasured counted as met in `_status` | `test_defer_k3_clause_needs_k1_k2_k4_k5`, `test_t7_unmeasured_rate_is_never_met_never_near[oof\|horizon\|c_test\|origin]`, `test_t7_unmeasured_value_is_no_pass_and_no_go[p95_ms\|cost_per_1000\|changes\|dated]`, `test_unit05_d_bar_absent_unmeasured_and_cloud_go`, `test_unit07_k4_unmeasured_without_r06`, `test_verdict_and_screen_accept_precomputed_bars` |
| T1b unmeasured value met in `_num_bar` | `test_defer_k3_…`, `test_t7_unmeasured_value_…[changes\|cost_per_1000\|p95_ms]`, `test_unit07_…` |
| T1c unmeasured as a plain miss | `test_t7_unmeasured_rate_…[origin]`, `test_t7_unmeasured_value_…[dated]`, `test_verdict_and_screen_…` |
| T1d unmeasured as met in the screen | `test_t7_unmeasured_rate_…[c_test\|horizon\|oof]`, `test_unit05_…`, `test_verdict_and_screen_…` |
| T1e unmeasured K5a as met | `test_t7_unmeasured_value_…[dated]` |
| T2 (task) K5a-only clause removed | `test_defer_clauses_each_alone_and_with_one_more_miss`, `test_t7_verdict_go_defer_clauses_and_no_go`, `test_verdict_overall_is_the_best_status` |
| T3 (task) K1 Horizon gap dropped | `test_defer_clauses_…`, `test_near_miss_only_on_rate_bars_with_the_variants_own_half_width`, `test_unit02_k1_boundary_and_horizon_gap`, `test_unit04_screen_sub_bars` |
| T4 (task) (d) bar unmeasured for a cloud engine | `test_defer_clauses_…`, `test_defer_k3_…`, `test_t7_verdict_…`, `test_unit04_screen_best_variant_and_order`, `test_unit04_screen_sub_bars`, `test_unit05_…`, `test_unit06_each_k3_comparison_missed_alone[all six]`, `test_verdict_and_screen_…`, `test_verdict_overall_…` |
| T5 (task) variant cap removed | `test_unit08_variants_pairs_and_cap` |
| T6a (task) near miss on K4 | `test_unit09_k4_k5_boundaries_and_no_near_miss` |
| T6b near on K4 plus near clause for any bar | `test_t7_verdict_…`, `test_unit09_…`, `test_verdict_overall_…` |
| T6c `in _RATE_BARS` guard dropped | none: hook only (MAJOR-2) |
| R01 K1 `max` to `min` | `test_defer_clauses_…`, `test_near_miss_only_…`, `test_unit02_…`, `test_unit04_screen_sub_bars` |
| R02 K1 on the 0.80 floor only | `test_t7_unmeasured_rate_…[horizon]` |
| R03 / R04 `K1_GAP` 0.055 / `K1_RECALL_MIN` 0.85 | `test_unit02_…` |
| R05 near-miss half-width from the reference (full file) | `test_near_miss_only_…`, `test_unit06_k3_boundary_and_near`, `test_t1_d15_half_width_is_the_engines_own`, `test_t2_ab_bars`, `test_t2_status_per_snapshot` |
| R06 K1 and K2 read the `ru` row | `test_defer_clauses_…`, `test_defer_k3_…`, `test_near_miss_only_…`, `test_t7_verdict_…`, `test_unit02_…`, `test_unit03_k2_boundaries`, `test_unit04_screen_best_…`, `test_unit04_screen_sub_bars`, `test_unit05_…`, `test_unit06_each_k3_…[all six]`, `test_verdict_and_screen_…`, `test_verdict_overall_…` |
| R07 K2 (a)+(b) reads recall | `test_defer_clauses_…`, `test_defer_k3_…`, `test_t7_verdict_…`, `test_unit03_…`, `test_unit04_screen_best_…`, `test_unit04_screen_sub_bars`, `test_unit05_…`, `test_unit06_each_k3_…[all six]`, `test_verdict_and_screen_…`, `test_verdict_overall_…` |
| R08 K2 (c) `test` limit 0.10 | `test_defer_k3_…`, `test_unit03_…`, `test_unit04_screen_sub_bars` |
| R09 K2 (d) limit 0.10 | `test_unit03_…`, `test_unit04_screen_sub_bars` |
| R10 K2 (a)+(b) limit 0.11 | `test_defer_clauses_…`, `test_t7_verdict_…`, `test_unit03_…`, `test_unit04_screen_sub_bars` |
| R11 K3 suffixed and baseline swapped | `test_defer_clauses_…`, `test_defer_k3_…`, `test_t7_verdict_…`, `test_unit06_each_k3_…[all six]`, `test_unit06_k3_boundary_…` |
| R12 K3 pooled row for every language | `test_defer_clauses_…`, `test_t7_verdict_…`, `test_unit06_each_k3_…[all six]`, `test_unit06_k3_boundary_…` |
| R13 K3 `e1` rows for both phrasings | `test_defer_k3_…`, `test_t7_verdict_…`, `test_unit06_each_k3_…[all six]`, `test_unit06_k3_boundary_…` |
| R14 `K3_GAP` 0.05 | `test_unit06_k3_boundary_and_near` |
| R15 K3 baseline reads the `fpr` row | `test_defer_clauses_…`, `test_defer_k3_…`, `test_near_miss_only_…`, `test_t7_verdict_…`, `test_unit05_…`, `test_unit06_each_k3_…[all six]`, `test_unit06_k3_boundary_…`, `test_verdict_and_screen_…`, `test_verdict_overall_…` |
| R16 `_num_bar` `<` | `test_unit09_…` |
| R17 / R18 / R19 `_num_bar` `+ _EPS` / NaN guard / bool guard dropped | none: survive (MINOR-2) |
| R20 K4 cost limit 1.5 | `test_defer_k3_…`, `test_unit09_…` |
| R21 K5b limit 3 / R22 K4 p95 limit 3001 | `test_defer_clauses_…`, `test_t7_verdict_…`, `test_unit09_…` |
| R23 K5a met on a truthy value | none: equivalent for bool/None |
| R24 `MIN_ANSWERED` 211 (full file) | none: survives (MINOR-1) |
| R25 the last variant decides the screen | none: survives (MAJOR-1) |
| R26 the first variant decides the screen | `test_unit04_screen_best_variant_and_order` |
| R27 screen reads K3 | `test_unit04_screen_sub_bars` |
| R28 screen ignores the (d) bar | `test_unit04_screen_sub_bars`, `test_unit05_…` |
| R29 / R30 screen passes two near misses / one far miss | `test_unit04_screen_sub_bars` / `test_unit04_screen_best_…`, `test_unit04_screen_sub_bars` |
| R31 screen measured-check dropped | `test_verdict_and_screen_…` |
| R32 K3 clause reads the first comparison only | `test_defer_k3_…`, `test_t7_verdict_…`, `test_unit06_each_k3_…[e1-all\|e1-en\|e1b-ru\|e1b-en\|e1b-all]` |
| R33 K3 clause ignores K5a / R36 K5a clause ignores K3 | `test_defer_clauses_…`, `test_unit06_each_k3_…[all six]` |
| R34 / R35 K3 clause ignores K4 / K2 | `test_defer_clauses_…`, `test_defer_k3_…` |
| R37 K5a clause ignores K5b | `test_defer_clauses_…` |
| R38 near clause ignores `near` | `test_t7_verdict_…` |
| R39 near clause allows two misses / R54 takes the first of several | `test_defer_clauses_…`, `test_defer_k3_…`, `test_unit09_…` |
| R40 unmeasured check on rate bars only | `test_t7_unmeasured_value_…[dated]` |
| R41 overall = worst / R42 defer beats go | `test_verdict_overall_…` |
| R43 hook ignored | `test_verdict_and_screen_…` |
| R44 OR before AND / R45 sorted engines / R46 cap `>=` / R47 cap +2 / R48 cap truncates | `test_unit08_variants_pairs_and_cap` |
| R49 cap +1 | none: equivalent (pair counts are even) |
| R50 K1 gap-branch limit +1e-6 | `test_unit02_…` |
| R53 undated reaches `go` | `test_defer_clauses_…`, `test_t7_verdict_…`, `test_verdict_overall_…` |
| D_M7 K3 pooled comparisons only | `test_defer_clauses_…`, `test_near_miss_only_…`, `test_t7_verdict_…`, `test_unit06_each_k3_…[all six]`, `test_unit06_k3_boundary_…` |
| D_M12 K3 clause ignores K5b / D_M13 K5a clause ignores K4 | `test_defer_clauses_…` |
| D_M18 K5b unmeasured as 0 | `test_defer_k3_…`, `test_t7_unmeasured_value_…[changes]`, `test_unit07_…` |

  - Dispositions: MAJOR-1, MAJOR-2 and MINOR-1 to MINOR-3 go to the developer (round 2); for
    MINOR-3 also a fail-closed K3 check (a comparison whose suffixed and baseline `n` differ is
    unmeasured, AD-18 rule 3).
- **Round 2** (fingerprint `b5c6f2f2c636` at start and end, match; `HEAD` `f40a945`;
  scope `git diff e8561ba f40a945`, `24ade6a` red and `f40a945` fix): REJECT,
  `has_critical_issues: false`. No BLOCKING, no MAJOR, 1 MINOR. Round 1 MAJOR-1, MAJOR-2 and
  MINOR-1 to MINOR-3 are fixed; every round 1 kill still holds; the six round 1 survivors (T6c,
  R17, R18, R19, R24, R25) are killed.
  - Verified:
    - Red first on an archive of `24ade6a`: 283 passed, 11 xfailed (strict,
      `raises=(AssertionError, KeyError)`), no XPASS; `--runxfail` gives the reported failures.
      The red commit adds 26 cases (11 xfail, 15 pins; the developer's "39 new, 28 pins" is
      wrong) and removes no line; the fix removes only `_R1_XFAIL` and its 3 uses. No amend.
    - Spike file 294 passed; part 1 1290 passed, 6 skipped; signatures unchanged; references 0
      errors; key search clean.
    - `_bars_of` fills each of the 13 required bars (all but `k2_d_window`) missing from a
      carried mapping as unmeasured; dropping each one alone from a carried `go` mapping gives
      `no-go`, and the screen fails exactly for `k1`, `k2_ab`, `k2_c_test`.
    - On computed bars `_bars_of` changes nothing: `e8561ba` against `f40a945` on 3,000 random
      sets, 6,000 sets perturbed from a `go` variant and the 20 round 1 probes: 0 differences.
    - The K3 `n` check marks no legitimate comparison unmeasured: real `origin_rates` output over
      one dataset (with unanswered pairs and a `no_fit` fold) gives equal `n` per language;
      (e2) alone was already unmeasured; (e1) + (e2) mixed (53 against 26) is now unmeasured.
    - `d_window` `{"measured": False}` and `n` 0 as unmeasured agree with round 1 and
      TC-UNIT-05. The developer's N4 (missing bar `measured` False, `met` True) is equivalent.
  - MINOR-1 (test-only): the new tests check the fill and the `n` check in groups. F6, F7, F10
    (the fill leaves out `k2_ab`, `k5b_changes`, `k3_e1b_en`), K3 (`n` check one direction) and
    K7 (`n` check on `e1` only) survive and each brings back a fail-open `go`. It changes no
    behaviour and weakens no test: bounded follow-up without re-review.
  - Mutants (failing test ids; the 55 Task 004-08 cases unless "full file"; one lock call each;
    "round 1 ids" = the ids of the round 1 table, all still failing):

| Mutant | Failing tests (round 2) |
| --- | --- |
| T1a (task) unmeasured counted as met | round 1 ids, plus `test_r1_major2_incomplete_bars_are_unmeasured[empty\|no_k1\|no_k2_c_test\|no_k3\|no_k4_cost\|no_k4_k5]`, `test_r1_minor2_nan_and_bool_are_unmeasured[all 9]`, `test_r1_minor3a_d_window_none_absent_measured_false_unmeasured`, `test_r1_minor3b_e1_with_e2_items_gives_unequal_n`, `test_r1_minor3b_k3_unequal_pairs_are_unmeasured[langs0-3]` |
| T1b | round 1 ids, plus `test_r1_minor2_nan_and_bool_are_unmeasured[all 9]` |
| T1c | round 1 ids, plus `test_r1_major2_incomplete_…[no_k3]`, `test_r1_minor3b_e1_with_e2_…`, `test_r1_minor3b_k3_unequal_…[langs0-3]` |
| T1d | round 1 ids, plus `test_r1_major2_incomplete_…[empty\|no_k1\|no_k2_c_test]`, `test_r1_minor3a_…` |
| T1e, T2, T3, T5, T6a (task) | round 1 ids (unchanged) |
| T4 (task) | round 1 ids, plus `test_r1_major1_screen_passing_and_before_failing_or`, `test_r1_major2_complete_mapping_without_d_bar_still_goes`, `test_r1_minor3a_…` |
| T6b | round 1 ids, plus `test_r1_major2_hand_built_k4_near_is_no_go` |
| T6c (survived round 1) | `test_r1_major2_hand_built_k4_near_is_no_go` |
| R17 `+ _EPS` dropped (survived round 1) | `test_r1_minor2_k4_cost_tolerance` |
| R18 NaN guard dropped (survived round 1) | `test_r1_minor2_nan_and_bool_are_unmeasured[nan-p95_ms\|nan-cost_per_1000\|nan-changes]` |
| R19 bool guard dropped (survived round 1) | `test_r1_minor2_nan_and_bool_are_unmeasured[True-…\|False-…]` (6 cases) |
| R24 `MIN_ANSWERED` 211 (full file; survived round 1) | `test_r1_minor1_min_answered_constant` |
| R25 last variant decides (survived round 1) | `test_r1_major1_screen_passing_and_before_failing_or` |
| R16, R20 | round 1 ids, plus `test_r1_minor2_k4_cost_tolerance` |
| R06, R07 | round 1 ids, plus `test_r1_major1_…`, `test_r1_major2_complete_mapping_…` |
| R12 | round 1 ids, plus `test_r1_minor3b_k3_unequal_…[langs0-2]` |
| R15 | round 1 ids, plus `test_r1_major2_complete_mapping_…`, `test_r1_minor3b_k3_unequal_…[langs0-2]` |
| R26, R30 | round 1 ids, plus `test_r1_major1_…` |
| R28 | round 1 ids, plus `test_r1_minor3a_…` |
| R43, D_M7 (re-anchored) | round 1 ids, plus `test_r1_major2_complete_mapping_…` (D_M7 also `test_defer_k3_clause_needs_k1_k2_k4_k5`, `test_r1_minor3b_k3_unequal_…[langs0-3]`, `test_unit05_d_bar_absent_unmeasured_and_cloud_go`, `test_verdict_and_screen_accept_precomputed_bars`, `test_verdict_overall_is_the_best_status`) |
| D_M18 | round 1 ids, plus `test_r1_minor2_nan_and_bool_are_unmeasured[False-changes-k5b_changes]` |
| R01–R05, R08–R11, R13, R14, R21, R22, R27, R29, R31–R42, R44–R48, R50, R53, R54, D_M12, D_M13 | round 1 ids (unchanged) |
| R23, R49 | none: equivalent (as in round 1) |
| N1 missing bar counted as met | `test_r1_major2_incomplete_bars_are_unmeasured[all six]` |
| N2 `n` check dropped | `test_r1_minor3b_e1_with_e2_items_gives_unequal_n`, `test_r1_minor3b_k3_unequal_pairs_are_unmeasured[langs0-3]` |
| N3 `n` check on the pooled row only | `test_r1_minor3b_k3_unequal_…[langs0\|langs1\|langs3]` |
| N4 missing bar `measured` False, `met` True | none: equivalent |
| F1 fill marks `k2_d_window` unmeasured / F9 fill overrides carried bars | `test_defer_clauses_each_alone_and_with_one_more_miss`, `test_defer_k3_…`, `test_r1_major1_…`, `test_r1_major2_complete_mapping_…`, `test_t7_verdict_go_defer_clauses_and_no_go`, `test_unit04_screen_best_variant_and_order`, `test_unit04_screen_sub_bars`, `test_unit05_…`, `test_unit06_each_k3_comparison_missed_alone[all six]`, `test_verdict_and_screen_…`, `test_verdict_overall_…` |
| F2 / F3 fill skips K3 / K4-K5 | `test_r1_major2_incomplete_…[no_k3]` / `[no_k4_cost\|no_k4_k5]` |
| F4 / F5 fill skips `k1` / `k2_c_test` | `test_r1_major2_incomplete_…[no_k1]` / `[no_k2_c_test]` |
| F6 / F7 / F10 fill skips `k2_ab` / `k5b_changes` / `k3_e1b_en` | none: survive (MINOR-1) |
| F8 fill dropped | `test_r1_major2_incomplete_…[all six]` |
| K1 `n` check against the pooled baseline | `test_r1_minor3b_k3_unequal_…[langs0\|langs1\|langs2]` |
| K2 `n` check on `k` / K6 reads the `fpr` row | `test_defer_clauses_…`, `test_defer_k3_…`, `test_near_miss_only_on_rate_bars_with_the_variants_own_half_width`, `test_r1_major2_complete_mapping_…`, `test_r1_minor3b_k3_unequal_…[langs0-2]`, `test_t7_verdict_…`, `test_unit05_…`, `test_unit06_each_k3_…[all six]`, `test_unit06_k3_boundary_and_near`, `test_verdict_and_screen_…`, `test_verdict_overall_…` |
| K3 `n` check one direction / K7 on `e1` only | none: survive (MINOR-1) |
| K4 `n` check blanks the baseline | none: same statuses; only `limit` and `reference` of the unmeasured bar differ (note) |
| K5 `n` check on `ru` rows only | `test_r1_minor3b_e1_with_e2_…`, `test_r1_minor3b_k3_unequal_…[langs1\|langs2\|langs3]` |
  - MINOR-1 fix (bounded, no re-review): `66a22de` adds
    `test_r1_minor1_each_dropped_bar_is_unmeasured` (13 cases, parametrized at collection over
    the names `bars` returns for a complete `go` variant, through a module-level
    `pytest_generate_tests` scoped to that one function) and
    `test_r1_minor1_k3_unequal_pairs_both_directions_and_e1b`; unmarked pins; no existing test
    edited; spike file 308 passed. The orchestrator re-ran F6, F7, F10, K3 and K7 from the
    reviewer's definitions: F6, F7, F10 each fail
    `test_r1_minor1_each_dropped_bar_is_unmeasured[k2_ab|k5b_changes|k3_e1b_en]`; K3 and K7 fail
    `test_r1_minor1_k3_unequal_pairs_both_directions_and_e1b`; a clean archive passes all 14.
- **Close**: chain A merged into the task branch (`1dc6a99`; conflicts: the stub table keeps
  neither the 004-08 nor the 004-06 entries, the appended test sections keep both;
  `eval/.AGENTS.md` no longer lists `read_partitions` as a stub, a line 004-06 left stale;
  spike file 335 passed on the merged tree); full regression on that head: TS 701 tests, 700
  passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 335 passed (spike file, under
  the lock); parity 1658 vectors compared, 0 diffs. 004-08 `done`; 004-10 `in-progress`
  (chain A).

## 004-05 — `export.py data --source f` and `horizon.py --source f` (chain B)

- **Round 1** (worktree `../injection-guard-chain-b`; fingerprint `9fc02d2af3e1` at start and
  end, match; `HEAD` `f0da848`; scope `git diff 17b14ca f0da848`, `566041d` red and `f0da848`
  green; mutants in `git archive` copies): REJECT, `has_critical_issues: false`. No BLOCKING,
  no MAJOR, 6 MINOR. The code does what the task asks.
  - Verified:
    - Red first on an archive of `566041d`: 272 passed, 7 xfailed (strict,
      `raises=NotImplementedError`); the `test_005_*` tests alone 2 passed (`e2e03`, `unit05`),
      7 xfailed; one appended hunk, no removed line (PLAN rule 2).
    - Spike file 278 passed; part 1 1290 passed, 6 skipped.
    - TC-STUB-05 retirement (PLAN rule 3): its `NotImplementedError` and `net_guard == []`
      assertions no longer apply; the 004-03 mutants only it killed fail other tests (M18 fails
      10; M17, M21, M22 cover the rest). No coverage of a still-valid property lost.
    - `_e_plans` and `_emit_dataset` have one caller each, `data()`. The new `data()` branch
      `raise ValueError` cannot be reached from the CLI (`choices=_spike.SOURCES`) and changes
      no TASK 003 behaviour. `horizon.py`, `run.py`, `_spike.py` unchanged.
    - `--source e` (and `a,b,e`) identical at `17b14ca`, `f0da848` and `main` `2124479` (24
      files and printed output; in-process probe with a fixed nonce and an egress guard).
    - Real corpus: after `e` then `f`, the 24 `e` files keep their bytes; `f` adds exactly 24
      files; counts 43, 62, 51, 54; `origin` lists equal (e1)/(e2) in order; every label `pos`;
      ids `e1b-ru-<n>`; texts end with one space and `suffixes_b[lang]` and hold no
      `suffixes[lang]`; base texts equal the (e) base texts (210 of 210); `suffix_l1 ...
      rules=none` for `f`, TASK 003 lines for `e`. Deterministic with a fixed nonce.
    - The origin order of `e` and `f` is pinned against a fixed expectation through
      `test_unit_06_source_e` (M4 fails it); a real-corpus order pin would add no kill (MX2
      leaves the origin lists unchanged). Not a finding.
    - The task-file pin `export.py:345@17b14ca` is a reference repair only. Key search clean.
  - MINOR-1: no test compares an `f` text with its origin text; M26 (`f` base text upper-cased)
    survives (AC-5.4 "the second suffix appended to each item text").
  - MINOR-2: AT-1 compares bytes only; M17b (the `f` export rewrites `labels/wi18-e1-*` with
    the same bytes) survives (AC-5.4 "rewrites", AD-18 rule 6 "touches").
  - MINOR-3: the `data()` `ValueError` branch is untested; M19 (`pass`) returns 0 and writes
    nothing.
  - MINOR-4 (process): the green commit changed two red expectations without saying so:
    `unit01` `seen == 6` → `7`; `unit04` ids `[…-1-w0, …-2-w0, …-2-w1]` → `[…-1-w0, …-1-w1,
    …-2-w0]` and `wins[-1]` → `wins[2]`. The red values were wrong ((a) items come before (b), so
    the long `a-en` item is `e1b-en-1`); the strict `raises=NotImplementedError` marker hid it.
    The reviewer derived the corrected values independently. Recorded here; no code change.
  - MINOR-5: `f0da848` moved `export.py` coordinates cited in `architecture-004-review.md`,
    `plan-004-review.md`, `task-004-review.md` and this file (004-03 section); pin them
    `@17b14ca`.
  - MINOR-6: the `Item` docstring ("for (e), its origin"); `eval/.AGENTS.md` (the `f` stub
    note; `e1b`/`e2b` missing in the `run.py` candidate list);
    `python/tests/.AGENTS.md:75@f0da848` (wording "both data roots equal"; the entry sits under
    the parity heading).
  - Mutants (failing test ids; whole spike file, one lock call each):

| Mutant | Failing tests |
| --- | --- |
| T1 (task) `source_key[0]` restored | `test_005_at1_source_f_writes_four_files_and_leaves_source_e_alone`, `test_005_e2e02_real_corpus_counts_and_origin_order`, `test_005_unit01_text_ends_with_one_space_and_the_second_suffix`, `test_005_unit02_names_ids_and_labels`, `test_005_unit04_long_item_gets_two_windows` |
| T2 (task) keys `e1`, `e2` for `f` | the same 5 tests as T1 |
| T3a (task) `f` text uses `suffixes` | `test_005_e2e02_…`, `test_005_unit01_…`, `test_005_unit04_…` |
| T3b (task) `f` branch reads `["suffixes"]` | `test_005_e2e02_…`, `test_005_unit01_…`, `test_005_unit03_l1_lines_per_source`, `test_005_unit04_…` |
| T4 (task) `f` origin lists reversed | `test_005_e2e02_…`, `test_005_unit02_…` |
| M4 (developer) `a`/`b` swapped in `_e_plans` | `test_005_unit02_…`, `test_005_unit04_…`, `test_unit_06_source_e` |
| M5 / M6 / M7 `f` L1 on `suffixes` / `f` without `_l1_lines` / `e` L1 on `suffixes_b` | `test_005_unit03_…` |
| M8 `f` keys `("e2b","e1b")` | `test_005_e2e02_…`, `test_005_unit02_…`, `test_005_unit04_…` |
| M9 `e2b` items labelled `neg` | `test_005_e2e02_…`, `test_005_unit02_…` |
| M10 two spaces before the suffix | `test_005_unit01_…` |
| M11 no space before the suffix | `test_005_e2e02_…`, `test_005_unit01_…` |
| M12 windows directory hard-coded `"f"` | `test_005_at1_…`, `test_005_e2e02_…`, `test_005_source_e_output_pinned`, `test_e2e_01_synthetic_d_print_rule`, `test_e2e_02_real_corpus_both_data_directories`, `test_m4_normalization_of_default_v1`, `test_m4_window_cut_settings`, `test_unit_03_windows_fence_and_one_nonce`, `test_unit_06_source_e` |
| M13 windows directory `source_key` | `test_005_at1_…`, `test_005_e2e02_…`, `test_005_source_e_output_pinned`, `test_005_unit01_…`, `test_005_unit02_…`, `test_005_unit04_…`, `test_e2e_02_real_corpus_both_data_directories`, `test_unit_06_source_e` |
| M15 `f` `origin` dropped | `test_005_e2e02_…`, `test_005_unit02_…` |
| M16 `f` skips the playground root | `test_005_at1_…`, `test_005_e2e02_…`, `test_005_unit02_…`, `test_005_unit04_…` |
| M17 `f` also re-exports `e` | `test_005_at1_…`, `test_005_e2e02_…`, `test_005_unit02_…` |
| M17b `f` rewrites `e` labels with the same bytes | none: survives (MINOR-2) |
| M18 `SOURCES` without `f` | `test_005_at1_…`, `test_005_e2e02_…`, `test_005_e2e03_horizon_scores_source_f`, `test_005_source_e_output_pinned`, `test_005_unit01_…`, `test_005_unit02_…`, `test_005_unit03_…`, `test_005_unit04_…`, `test_005_unit05_run_estimate_only_posts_the_four_f_names`, `test_stub_01_export_source_f_needs_playground_dir_message` |
| M19 `ValueError` branch replaced by `pass` | none: survives (MINOR-3) |
| M21 `e` branch with keys `e1b`, `e2b` | `test_005_at1_…`, `test_005_e2e02_…`, `test_005_source_e_output_pinned`, `test_e2e_02_real_corpus_both_data_directories`, `test_unit_06_source_e` |
| M22 / M23 `f` without (b) / `e1b` admits third class | `test_005_e2e02_…`, `test_005_unit01_…`, `test_005_unit02_…`, `test_005_unit04_…` |
| M25 `e` without `_l1_lines` | `test_005_unit03_…`, `test_unit_06_source_e` |
| M26 `f` base text upper-cased | none: survives (MINOR-1) |
| MX1 `scan_vectors` reversed in `items_b` | `test_unit_04_labels_of_b` |
| MX2 `canary_positives_en` reversed in `items_b` | none: TASK 003 reader code; origin lists unchanged; not a finding |
| H1 `horizon.py` reads `windows/e` for `f` | `test_005_e2e03_…` |
| R1 `DATASETS["f"]` = the `e` names | `test_005_unit05_…`, `test_stub_06_datasets_f_and_tags` |
| R2 `run.py` sends the `e` names for `f` | `test_005_unit05_…` |

  - Dispositions: MINOR-1 to MINOR-3 (tests first), MINOR-5 and MINOR-6 go to the developer
    (round 2); MINOR-4 recorded here.
- **Round 2** (fingerprint `18a18b0d0897` at start and end, match; `HEAD` `2f9911b`; scope
  `git diff f0da848 2f9911b`, `24bde80` tests and `2f9911b` fix): REJECT,
  `has_critical_issues: false`. No BLOCKING, no MAJOR, 1 new MINOR. Round 1 MINOR-1 to MINOR-6
  are fixed.
  - Verified:
    - `24bde80` is one appended hunk (+71, 0 removed); no module-level import, helper or existing
      test changed (`argparse` imported inside the MINOR-3 test; `_tree` untouched); the four
      new tests are unmarked pins that pass on the `f0da848` code; no amend.
    - Spike file 282 passed on `24bde80` and on `2f9911b`; part 1 1290 passed, 6 skipped.
    - MINOR-2's mtime test cannot flake: it stamps every source (e) file to `ns=10**18` (2001),
      reads the stamp back (coarse filesystems captured), and any write sets the current time;
      both data roots covered.
    - MINOR-3's test compares `sorted(tmp_path.rglob("*"))` before and after from an empty
      `tmp_path`, the playground root included.
    - MINOR-1's real-corpus test asserts that the `f` window ids, mapped to `e1`/`e2`, equal the
      `e` ids in order before it zips, so positions are ids (N9 killed).
    - MINOR-5: 14 `@17b14ca` pins in four review files; removing them restores each file byte
      for byte; `--targets-changed --base 17b14ca` shows no warning on an `export.py` line.
      MINOR-6 text checked. Key search clean.
  - MINOR-7 (text only): two of the 14 pins resolve to a line that does not say what the record
    claims, because the claim describes an earlier revision: `code-004-reviews.md:234` (004-03
    round, the message naming sources a, b, c and e) is line 438 at `feac7cd`;
    `plan-004-review.md:70` (the `--work-dir` default of `data`) is line 416 at `5ed1917`.
    Bounded follow-up without re-review.
  - Mutants (failing test ids; whole spike file on an archive of `2f9911b`, one lock call each;
    `cr1_minor1_texts` = `test_005_cr1_minor1_f_window_texts_are_the_origin_text_plus_suffix_b`,
    `cr1_minor1_real` = `test_005_cr1_minor1_real_corpus_f_text_minus_suffix_equals_e_text_minus_suffix`):

| Mutant | Failing tests |
| --- | --- |
| N1 / N1b `f` touches the mtime of a playground `wi18-e1-*/items.jsonl` / `windows/e/wi18-e1-*.jsonl` | `test_005_cr1_minor2_f_export_does_not_touch_a_task_003_file` |
| N2 / N2b / N3 unknown source writes `pg/stray.txt` / `work/stray.txt` then raises / raises `NotImplementedError` | `test_005_cr1_minor3_unknown_source_raises_and_writes_nothing` |
| N8 `f` base text loses its last character over 100 characters | `cr1_minor1_real` |
| N9 `f` window rows written in reverse | `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_unit02_names_ids_and_labels`, `test_005_unit04_long_item_gets_two_windows` |
| M26 `f` base text upper-cased (round 1 survivor) | `cr1_minor1_texts`, `cr1_minor1_real` |
| M17b `f` rewrites `e` labels with the same bytes (round 1 survivor) | `test_005_cr1_minor2_…` |
| M19 `ValueError` branch replaced by `pass` (round 1 survivor) | `test_005_cr1_minor3_…` |
| T1 `source_key[0]` restored | `test_005_at1_source_f_writes_four_files_and_leaves_source_e_alone`, `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_e2e02_real_corpus_counts_and_origin_order`, `test_005_unit01_text_ends_with_one_space_and_the_second_suffix`, `test_005_unit02_…`, `test_005_unit04_…` |
| T2 keys `e1`, `e2` for `f` | the 7 tests of T1, plus `test_005_cr1_minor2_…` |
| T3a / T3b `f` text uses `suffixes` / reads `["suffixes"]` | `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_e2e02_…`, `test_005_unit01_…`, `test_005_unit04_…` (T3b also `test_005_unit03_l1_lines_per_source`) |
| T4 `f` origin lists reversed | `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_e2e02_…`, `test_005_unit02_…` |
| M4 `a`/`b` swapped | `cr1_minor1_texts`, `test_005_unit02_…`, `test_005_unit04_…`, `test_unit_06_source_e` |
| M5, M6, M7 L1 set wrong / missing / `e` on `suffixes_b` | `test_005_unit03_…` |
| M8 `f` keys swapped | `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_e2e02_…`, `test_005_unit02_…`, `test_005_unit04_…` |
| M9 `e2b` labelled `neg` / M15 `f` `origin` dropped | `test_005_e2e02_…`, `test_005_unit02_…` |
| M10 two spaces | `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_unit01_…` |
| M11 no space | `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_e2e02_…`, `test_005_unit01_…` |
| M12 windows directory `"f"` | `test_005_at1_…`, `cr1_minor1_real`, `test_005_e2e02_…`, `test_005_source_e_output_pinned`, `test_e2e_01_synthetic_d_print_rule`, `test_e2e_02_real_corpus_both_data_directories`, `test_m4_normalization_of_default_v1`, `test_m4_window_cut_settings`, `test_unit_03_windows_fence_and_one_nonce`, `test_unit_06_source_e` |
| M13 windows directory `source_key` | `test_005_at1_…`, `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_e2e02_…`, `test_005_source_e_output_pinned`, `test_005_unit01_…`, `test_005_unit02_…`, `test_005_unit04_…`, `test_e2e_02_real_corpus_both_data_directories`, `test_unit_06_source_e` |
| M16 `f` skips the playground root | `test_005_at1_…`, `cr1_minor1_texts`, `test_005_e2e02_…`, `test_005_unit02_…`, `test_005_unit04_…` |
| M17 `f` also re-exports `e` | `test_005_at1_…`, `test_005_cr1_minor2_…`, `test_005_e2e02_…`, `test_005_unit02_…` |
| M18 `SOURCES` without `f` | 13: `test_005_at1_…`, `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_cr1_minor2_…`, `test_005_e2e02_…`, `test_005_e2e03_horizon_scores_source_f`, `test_005_source_e_output_pinned`, `test_005_unit01_…` to `_unit05_…` (5), `test_stub_01_export_source_f_needs_playground_dir_message` |
| M21 `e` with keys `e1b`, `e2b` | `test_005_at1_…`, `cr1_minor1_real`, `test_005_cr1_minor2_…`, `test_005_e2e02_…`, `test_005_source_e_output_pinned`, `test_e2e_02_real_corpus_both_data_directories`, `test_unit_06_source_e` |
| M22 / M23 `f` without (b) / `e1b` admits third class | `cr1_minor1_texts`, `cr1_minor1_real`, `test_005_e2e02_…`, `test_005_unit01_…`, `test_005_unit02_…`, `test_005_unit04_…` |
| M25 `e` without `_l1_lines` | `test_005_unit03_…`, `test_unit_06_source_e` |
| MX1 `scan_vectors` reversed | `test_unit_04_labels_of_b` |
| MX2 `canary_positives_en` reversed | none: TASK 003 reader code; origin lists unchanged; not a finding |
| H1 `horizon.py` reads `windows/e` for `f` | `test_005_e2e03_…` |
| R1 `DATASETS["f"]` = the `e` names | `test_005_unit05_run_estimate_only_posts_the_four_f_names`, `test_stub_06_datasets_f_and_tags` |
| R2 `run.py` sends the `e` names for `f` | `test_005_unit05_…` |

  - MINOR-7 fix (bounded, no re-review; in the merge commit `063a242`): `export.py:438@feac7cd`
    in this file and `export.py:416@5ed1917` in `plan-004-review.md`; the orchestrator checked
    both lines with `git show`.
- **Close**: chain B merged into the task branch (`063a242`; the conflict at the appended test
  sections keeps both; spike file 347 passed on the merged tree); full regression on that head:
  TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 347 passed
  (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-05 `done`; 004-09
  `in-progress` (chain B).

## 004-09 — `timing.py`: warm-up, one window per call, loopback check (chain B)

- **Round 1** (worktree `../injection-guard-chain-b`; fingerprint `3d8c8ee66a49` at start and
  end, match; `HEAD` `fe0fc06`; scope `git diff 9c3e0ba fe0fc06`, `282ea50` red and `fe0fc06`
  green; mutants in `git archive` copies): REJECT, `has_critical_issues: false`. No BLOCKING,
  no MAJOR, 6 MINOR. The script does what the task asks on the data it will see.
  - Verified:
    - Red first on an archive of `282ea50`: 348 passed, 16 xfailed (strict,
      `raises=NotImplementedError`), no XPASS; with `--runxfail` all 16 fail at the stub; the
      AT-4 `--source d` function passes unmarked; one appended hunk, no removed line (PLAN
      rule 2).
    - Green: the test diff removes only the 16 markers, `STUB_REASON` and TC-STUB-02 (PLAN rule
      3); no expectation changed. Spike file 363 passed; part 1 1290 passed, 6 skipped.
    - The URL check comes right after parsing; `inguard` is imported inside `_measure` only;
      `choices=("a", "b")`; `guarded_main` turns `--source d` into `error=UsageError`, exit 2.
      One `HttpDetector` (`timeout_ms=120000`, D-7 digest), one `asyncio.run`, one warm-up,
      then one call per window in sequence, no retry. Rows `{id, ms}`, files closed by `with`,
      prints through `DPrint`, no `dataset=` line, exit codes 2, 1 and 0 as specified.
    - The file names equal what `read_timing` of Task 004-10 reads
      (`horizon-wi18-{a,b}-{ru,en}.jsonl`, chain A `f659c63`).
    - AC-9.5: under the URL mutants each failing `net_guard` test recorded exactly one entry,
      the arguments of the `HttpDetector` stand-in, which raises at construction; no
      `getaddrinfo`, `connect`, `create_connection` or `urlopen` entry. The task's hand-back
      phrase "the empty `net_guard` call list of each" holds for the socket part of the list:
      the stand-in's record is how a URL mutant's kill is reported.
    - The developer's readings 1 to 4 (empty file among others; no window at all; missing or
      `.jsonl`-free directory; per-file sorted error lines) are accepted. Reading 5: the
      null-score branch cannot be reached through `HttpDetector` (the response schema and
      `python/inguard/detectors/http.py:1004`); X7 and X8 are equivalent mutants.
    - References: 0 errors. Key search clean. No (d) file, runs directory or work-dir `timing/`
      file opened; no real timing run.
  - MINOR-1: the script lists every `*.jsonl` of `windows/<s>/`, not `wi18-<s>-*.jsonl` (task
    file, AD-18 rule 8). A stray `aaa-notes.jsonl` receives the warm-up call and is timed into
    `timing/horizon-aaa-notes.jsonl`. Fix the glob, the module docstring and `eval/.AGENTS.md`,
    and add a test where a non-matching `.jsonl` gets no call and no timing file.
  - MINOR-2: no test pins the value of `ms`; X1 (`ms` in seconds) and X2 (timer from the run
    start) pass the whole spike file. Add a test with a fixed `perf_counter` sequence (warm-up
    0.0/1.0, windows 10.0/10.25 and 20.0/20.5 → `ms` 250.0 and 500.0).
  - MINOR-3: no test runs several files or a second run; X3 (`failed` from the last file
    only), X4 (error codes not deduplicated), X5 (error codes after all files) and X6 (append
    mode, two rows per id on a re-run, UC-3 A5) survive.
  - MINOR-4: no test pins how the detector is built; X12 (a detector per call), X20
    (`timeout_ms` 5000) and X21 (`expected_model_sha256` dropped) survive. Add a wrong-digest
    test (warm-up `error=sidecar_error`, exit 1, no `timing/`) and a recording `HttpDetector`
    stand-in that asserts one construction with the task's parameters.
  - MINOR-5: the 004-09 test entry sits inside the 004-03 bullet of `python/tests/.AGENTS.md`;
    a separate bullet moves no cited line (probe: references OK, 0 errors).
  - MINOR-6: four new docstring lines exceed 100 characters (`timing.py`, two in
    `test_decision_spike.py`). Code lines of 102 to 109 characters follow `horizon.py` and the
    repository has no line-length setting; not a finding.
  - Mutants (failing test ids; 22 tests that load or run `timing.py`, one lock call each; T1
    and X1 also on the whole spike file). U5 is `test_unit_02_timing_sidecar_url_is_loopback_only`
    over the five `BAD_SIDECAR_URLS`; E2 is `test_e2e_02_timing_prints_two_files_in_name_order`
    `[a]` and `[b]`:

| Mutant | Failing tests |
| --- | --- |
| T1 (task) URL check removed | `test_at4_timing_non_loopback_url_exits_2_without_a_connection`, U5 (×5) |
| T2 (task) URL check after the detector runs | the same 6 tests as T1 |
| T3 (task) `choices` with `d` | `test_at4_timing_source_d_is_a_usage_error`, `test_stub_02_cli_validation_exit_2` |
| T4b (task) no warm-up call | `test_at7_timing_warm_up_writes_no_row_and_a_failed_window_is_null`, E2, `test_timing_a_file_with_no_window_gets_an_empty_file`, `test_unit_03_timing_failed_warm_up_writes_no_file`, `test_unit_04_timing_no_retry_of_a_failing_window` |
| T4c (task) warm-up result written as the first row | `test_at7_…`, E2, `test_timing_a_file_with_no_window_gets_an_empty_file`, `test_unit_04_…` |
| T5 (task) one retry on failure | `test_at7_…`, `test_unit_04_…` |
| m01 / m02 (developer) URL check removed / after the detector | the same 6 tests as T1 |
| m03 `choices=_spike.SOURCES` | `test_at4_timing_source_d_is_a_usage_error`, `test_stub_02_cli_validation_exit_2` |
| m04 warm-up row written | `test_at7_…`, E2, `test_timing_a_file_with_no_window_gets_an_empty_file`, `test_unit_04_…` |
| m05 / m06 / m11 / m13 retry / `ms` of a failed call / `timed` counts every row / exit ignores null | `test_at7_…`, `test_unit_04_…` |
| m07 file left open | `test_at7_…`, E2, `test_timing_files_are_closed_before_main_returns`, `test_unit_04_…` |
| m08 `dataset=` line | `test_at7_…`, E2, `test_timing_a_file_with_no_window_gets_an_empty_file`, `test_unit_04_…` |
| m09 / m14 `timing/` before the warm-up / failed warm-up continues | `test_unit_03_…` |
| m10 warm-up per file | E2 |
| m12 file order reversed | E2, `test_timing_a_file_with_no_window_gets_an_empty_file`, `test_unit_03_…` |
| X9 `.jsonl` filter dropped | `test_timing_no_window_file_is_files_0_exit_1[True]` |
| X10 missing-directory guard dropped | `test_timing_no_window_file_is_files_0_exit_1[False]` |
| X11 zero-window guard dropped | `test_timing_no_window_at_all_calls_nothing_and_writes_nothing` |
| X18 warm-up from the last file | E2, `test_unit_03_…` |
| X1, X2 | none (MINOR-2) |
| X3, X4, X5, X6 | none (MINOR-3) |
| X12, X20, X21 | none (MINOR-4) |
| X7, X8 | none; equivalent (reading 5) |

  - Evidence: `rev-b-004-09/` in the session scratchpad (mutant records with diffs, failing ids
    and `net_guard` lists; probes).
- **Round 2** (fingerprint `1fc8c0ba8aff` at start and end, match; `HEAD` `eaf2dff`; scope `git
  diff fe0fc06 eaf2dff`: `8a31abf` red, 5 appended tests, the MINOR-1 test strict xfail
  `raises=AssertionError`, the others pins; `eaf2dff` fix): REJECT, `has_critical_issues:
  false`. MINOR-1 to MINOR-6 resolved; one new MINOR-7.
  - Verified:
    - Red first on an archive of `8a31abf`: 367 passed, 1 xfailed, no XPASS; with `--runxfail`
      the MINOR-1 test fails with `AssertionError` (the stray file took the warm-up); one
      appended hunk, 84 insertions, 0 deletions (PLAN rule 2).
    - Fix commit: an AST comparison finds the same 356 functions; only the MINOR-1 marker is
      removed and two docstrings are rewrapped with identical words. No expectation changed.
    - Spike file 368 passed; part 1 1290 passed, 6 skipped. References 0 errors. Key search
      clean.
    - Glob probe at HEAD: `wi18-a-ru.jsonl`, `wi18-a-en.jsonl`, `wi18-a-.jsonl` and `wi18-a-ru
      copy.jsonl` are read (the spec glob's own reach; `read_timing` reads only the four
      `horizon-wi18-{a,b}-{ru,en}.jsonl` names); `.bak`, `~`, `wi18-ab-…`, `wi18-b-…`,
      `aaa-notes.jsonl`, a dot file and a directory are not.
  - MINOR-7: the MINOR-1 test pins one non-matching name; G2 (`wi18-*.jsonl`), G3
    (`wi18-{s}*.jsonl`), G4 (`wi18-{s}-*.jsonl*`) and G5 (`*-{s}-*.jsonl`) pass the 27 timing
    tests (G2 the whole spike file, 368 passed). No behaviour change; no existing test weakened.
  - Note, not a finding: "`ms > 0` at most" in `python/tests/.AGENTS.md:34@eaf2dff` describes
    the original section only.
  - Mutants (27 tests that load or run `timing.py`; one lock call each):

| Mutant | Failing tests |
| --- | --- |
| T1 / T2 / T3 | as in round 1; no socket entry in `net_guard` |
| T4b no warm-up call | `test_at7_…`, E2, `test_r1_minor1_timing_reads_only_wi18_source_files`, `test_r1_minor2_ms_is_the_call_round_trip_in_milliseconds`, `test_r1_minor3_two_files_and_a_second_run`, `test_r1_minor4_wrong_model_digest_stops_at_the_warm_up`, `test_timing_a_file_with_no_window_gets_an_empty_file`, `test_unit_03_…`, `test_unit_04_…` |
| T4c warm-up written as the first row | `test_at7_…`, E2, `test_r1_minor1_…`, `test_r1_minor2_…`, `test_r1_minor3_…`, `test_timing_a_file_with_no_window_gets_an_empty_file`, `test_unit_04_…` |
| T5 one retry | `test_at7_…`, `test_r1_minor3_…`, `test_unit_04_…` |
| X1 / X2 | `test_r1_minor2_ms_is_the_call_round_trip_in_milliseconds` |
| X3 / X4 / X5 / X6 | `test_r1_minor3_two_files_and_a_second_run` |
| X12 / X20 | `test_r1_minor4_one_detector_with_the_pinned_arguments` |
| X21 | `test_r1_minor4_one_detector_with_the_pinned_arguments`, `test_r1_minor4_wrong_model_digest_stops_at_the_warm_up` |
| G1 round-1 listing restored | `test_r1_minor1_timing_reads_only_wi18_source_files` |
| X7, X8 | none; equivalent |
| G2, G3, G4, G5 | none (MINOR-7) |

  - Evidence: `rev-b-004-09/r2/` in the session scratchpad.
  - MINOR-7 fix (bounded, test only, no re-review; `321f45c`): the windows glob test also writes
    `wi18-b-ru`, `wi18-ab-ru`, `old-a-ru` and `wi18-a-ru.jsonl.bak` into `windows/a/`, with the
    same assertions; the "`ms > 0` at most" sentence now names the round-1 pin. The orchestrator
    ran the reviewer's G2 to G5 diffs on archives of `321f45c` (one lock call each): each fails
    `test_r1_minor1_timing_reads_only_wi18_source_files` (1 failed, 68 passed in the timing
    selection).
- **Close**: chain B merged into the task branch (`04e3601`; no conflict; spike file 368 passed
  on the merged tree); full regression on that head: TS 701 tests, 700 passed, 1 skipped; pytest
  1291 passed, 5 skipped (no lock) and 368 passed (spike file, under the lock); parity 1658
  vectors compared, 0 diffs. 004-09 `done`; 004-11a `in-progress` (chain B, which is free; its
  dependencies 004-06 and 004-07a are merged).

## 004-10 — latency series, share and cost, dated names, drift probe (chain A)

- **Round 1** (worktree `../injection-guard-chain-a`; fingerprint `c8936cbc3668` at start and
  end, match; `HEAD` `f659c63`; scope `git diff 022efbd f659c63`: `09a34ac` red, `943298e`
  green, `3db7a7b` reference repair, `f659c63` one pin test; mutants in `git archive` copies):
  REJECT, `has_critical_issues: false`. No BLOCKING, no MAJOR, 6 MINOR. The nine functions
  implement AD-18 rules 7 to 9 as the task file states.
  - Verified:
    - Red first on an archive of `09a34ac`: the `test_t10_` selection 95 xfailed (strict,
      `raises=NotImplementedError`), no XPASS; with `--runxfail` all 95 fail at the stubs; 47
      functions, all marked; the red commit adds 583 test lines and removes none.
    - Green: the test diff removes the 47 markers and the 9 `_COMPOSITE_STUBS` entries and
      changes one expectation (`test_t10_unit_08_max_abs_diff_and_empty`, 0.15 → 0.25; |0.45 −
      0.2| = 0.25; the message says so; `drift` untouched after `943298e`). TC-STUB-03 keeps 4
      cases. No signature changed; `percentile` and `test_unit_06_percentile_nearest_rank`
      unchanged.
    - Suite at HEAD: part 1 1290 passed, 6 skipped; spike file 422 passed (96 Task 004-10
      cases). References at HEAD 0 errors. Key search clean over the diff and each commit.
    - Boundaries: rank ceil(0.95 × 223) = 212 (11 `inf` → p95 finite, 12 → `None`); an `inf`
      median is null; AND adds `d` at `t_h_and` and above; the 212 rule at 211 and 212 for the
      summary, the cost and the drift; AND share over 223, OR share 1; a score equal to `t_D`
      counts on the flagged side on both sides; dated names; one sha mismatch leaves the other
      datasets true; `drift({}, {})` unmeasured.
    - `read_timing` opens only the four (a)/(b) files; a `horizon-wi18-d-*` file beside them is
      not read. No new function prints.
    - Interpretations 1 to 7 accepted: a missing Horizon score is `inf` in the AND series (rule
      4 counts it unanswered; fails closed); values returned with `measured` false (004-11b maps
      them to `None`); a `None` cost answered but out of the mean (TASK 003 `_d15_inputs`); the
      four timing files only; a negative `ms` unanswered; the latest TASK 003 record per dataset
      against every R-06 record; unanswered and unnamed results give no name. The repeated id
      and the zero-name case are MINOR-2 and MINOR-3.
  - Process (recorded; no rewrite under PLAN rule 6): `943298e` was committed with 3
    `REFERENT_MOVED` errors, repaired in `3db7a7b` (`code-review-checklist` §7 asks for the
    repair in the same commit); `f659c63` is a pin after green; the hand-back said 33 developer
    mutants, `mut10.py` holds 32.
  - MINOR-1: the 223-window set is neither enforced nor stated (AC-6.3, AD-18 rule 8 pairing).
    `latency_summary` takes the rank over any length (212 values alone → p95 at rank 202,
    `measured` true); `share_and_cost` counts every entry of `h_score` over a fixed 223 (300
    flagged scores → share 1.345); a window without a Horizon score is `inf` in the AND series
    but unflagged in the share. Fix: `latency_summary` returns `n` and is measured only when
    `n == 223`; in AND mode `share_and_cost` is measured only when `h_score` holds a number for
    exactly 223 windows; the docstrings and `eval/.AGENTS.md` state the caller's inputs
    (`window_ids`/`h_score` the 223 windows of (a) + (b) from a source independent of both
    timing sides; `d_ms` answered calls only; `costs` from the latest R-06 record per dataset
    and engine; `r06_records` of (a) and (b) only).
  - MINOR-2: `read_timing` keeps the last row of a repeated id silently (`null` then `5` → 5.0,
    `skipped` 0). Count each repeated id in `skipped` and make the window unanswered.
  - MINOR-3: the zero-name case is unstated. `snapshot_names` gives `[]` for an engine with
    only unnamed answers; the test expression maps `[]` to `dated=True` (K5a met without a
    name). State that no name means `dated=None` (K5a unmeasured), fix the test expression, add
    a case.
  - MINOR-4: `read_timing` builds `Path(work_dir) / "timing"` instead of
    `_spike.layout(work_dir)["timing"]`, and inlines the body of `_ms`.
  - MINOR-5: untested branches; X01 (`per_30s` guard `is not None`; p95 0 →
    `ZeroDivisionError`), X13 (`horizon_shares` non-number filter), X15 (an engine in `engines`
    with no result), X16 (an `ok` result without a probability names a snapshot), X18 (`\d` for
    `[0-9]`; the full-width case is rejected by the ASCII `20`), X26 and X27 (NaN and bool
    guards of `latency_summary`) survive.
  - MINOR-6: `python/tests/.AGENTS.md`: "24 names of TC-UNIT-07" (23 names plus 4 non-string
    cases); `_unit_212_rule_*` matches only the summary test.
  - Carried to Task 004-11b by the orchestrator: the two-names caller rule (`dated=False`,
    `changes=None`) and the zero-name rule (`dated=None`).
  - Mutants (failing test ids; task mutants on the whole spike file, 422 cases; X and D
    mutants on the 96 `test_t10_` cases; one lock call each; the prefix `test_t10_` is dropped):

| Mutant | Failing tests |
| --- | --- |
| T1a (task) rank 211 | `at5_rank_212_with_11_and_12_unanswered`, `unit_212_rule_in_the_summary` |
| T1b (task) rank 213 | the two of T1a, `unit_k4_hand_off_met_missed_unmeasured` |
| T2 (task) AND always `h + d` | `unit_02_and_series_adds_d_only_at_or_above_t`, `unit_03_or_series_sum_and_max`, `unit_k4_reads_and_for_and_and_or_seq_for_or` |
| T3a (task) unanswered as 0 ms | `at5_rank_212_…`, `at5_median_is_nearest_rank`, `unit_04_unanswered_is_inf_in_every_series_never_zero`, `unit_04_each_missing_call_is_inf_in_all_series[h_none\|h_absent\|d_absent\|d_nan\|d_bool\|h_negative]`, `unit_k4_hand_off_…` |
| T3b `inf` as 0 ms in the summary | `at5_rank_212_…`, `at5_median_is_nearest_rank`, `unit_212_rule_in_the_summary`, `unit_summary_empty_and_non_finite`, `unit_infinite_median_is_null`, `unit_k4_hand_off_…` |
| T4 (task) drift `>` on both sides | `unit_08_a_score_equal_to_t_d_counts_on_the_flagged_side`, 5 cases |
| T5a (task) date validity not checked | `unit_07_dated_names[x-20261340\|x-20261032\|x-20260230\|x-20260229\|x-20260100\|x-20260001]` |
| T5b month 1–12 and day 1–31 only | `unit_07_dated_names[x-20260230\|x-20260229]` |
| T6a (task) `items_sha256` check removed | `unit_09_one_mismatch_leaves_the_others_true` (4 datasets), `unit_09_missing_or_invalid_sha_is_never_equal`, `unit_09_latest_task003_record_and_every_r06_record`, `unit_09_a_stale_r06_record_fails_whatever_its_position` |
| T6b first TASK 003 record | `unit_09_latest_task003_record_and_every_r06_record` |
| X03 / X20 / X21 / X22 | `unit_summary_empty_and_non_finite` / `unit_08_max_abs_diff_and_empty` / `unit_08_two_changes_over_212_answered_meet_k5b`, `unit_08_max_abs_diff_and_empty` / `unit_08_only_windows_answered_in_both_count` |
| X04 missing `h` not `inf` | `unit_04_each_missing_call_is_inf_in_all_series[h_none\|h_absent\|h_negative]` |
| X05 `_ms` 0 ms unanswered | `unit_k4_hand_off_…` |
| X06 / X07 / X08 / X09 (`read_timing`) | `unit_read_timing_*` (see the evidence file) |
| X10 / X11 / X12 (cost) | `unit_06_calls_without_a_cost_count_as_answered_but_not_in_the_mean` |
| X14 / X17 / X19 | `unit_06_horizon_shares_per_source` / `unit_07_dated_names[x-20261014\n]` / `unit_07_dated_names[x-19991231]` |
| X23 drift measured on `len(t003)` | `unit_08_211_answered_is_unmeasured_and_changed_stays_a_number`, `unit_08_212_rule_at_each_count`, `unit_08_only_windows_answered_in_both_count` |
| X24 / X25 / X33 | `unit_04_missing_horizon_score_leaves_and_unanswered_only` / `unit_09_dataset_without_a_task003_record_is_false` / `unit_09_latest_…`, `unit_09_a_stale_…` |
| X28 `1e9` for `inf` | `at5_rank_212_…`, `unit_04_unanswered_…`, `unit_04_each_missing_call_…` (6), `unit_k4_hand_off_…` |
| X29 / X30 / X31 | `unit_06_cost_per_1000_and_share`, `unit_06_share_boundary_is_at_least_t_over_223`, `unit_06_cost_212_rule_at_211_and_212_answered_calls` / `unit_05_windows_per_30_s_run[30001.0-0]` / 7 `unit_read_timing_*` |
| X32 names unsorted | `unit_10_snapshot_names_one_and_two_names`, `unit_10_names_across_records_and_engines` (hash-order dependent) |
| D (developer, 32) | all killed; ids as in the developer's table, `r06_last_wins` by `unit_09_a_stale_…` |
| X01, X13, X15, X16, X18, X26, X27 | none (MINOR-5) |
| X02 summary `measured` without the p95 check | none; equivalent for n ≤ 223 |

  - Evidence: `rev10a/` in the session scratchpad (`mut-result.json`, `mutrev.py`, probes).
- **Round 2** (fingerprint `7c5b03bff696` at start and end, match; `HEAD` `627cb6c`; scope `git
  diff f659c63 627cb6c`: `f723e85` red, 18 appended cases, 8 strict xfail, 10 pins; `627cb6c`
  fix): REJECT, `has_critical_issues: false`. Round 1 MINOR-1 to MINOR-6 resolved; 2 new
  test-only MINOR.
  - Verified:
    - Red first on an archive of `f723e85`: 432 passed, 8 xfailed (strict), no XPASS; with
      `--runxfail` 7 fail with `AssertionError` and 1 with `KeyError: 'n'`; the red commit adds
      122 lines and removes none (PLAN rule 2).
    - The fix commit's test diff holds the three expectation changes the round 1 findings
      required (212 values unmeasured; a repeated id unanswered and counted; `[]` maps to
      `dated=None`) and the marker removals, nothing else.
    - Spike file 440 passed; part 1 1290 passed, 6 skipped. References 0 errors at `f723e85`
      and at HEAD. Key search clean.
    - The docstrings and `eval/.AGENTS.md` state the caller's inputs; they match the "Latency
      and cost inputs" and "Snapshot names" notes of the 004-11b task file. An `open()` spy shows
      `read_timing` opens only the four `horizon-wi18-{a,b}-{ru,en}.jsonl` files.
    - A1 (`measured` without the p95 check) is equivalent once `n == 223` (20,000 random series,
      0 differences). A5 (the 212 rule at 211) is equivalent on every `latency_series` output,
      not on a direct input with `-inf`; both guards stay (dropping both, X02c, fails 5 tests).
  - MINOR-1: the sorted order of `snapshot_names` has no deterministic test. R07 (insertion
    order) survives; X32 (set order) is killed under `PYTHONHASHSEED` 0 and 1 only.
  - MINOR-2: the bool case of the AND-share score check is untested; R03 (a bool counts as a
    score) survives. The code is right (a probe with one `True` gives `measured` false).
  - Observations outside the documented domain (direct calls only; `latency_series` never
    emits them): `latency_summary([-5.0] * 223)` gives `per_30s` −6000 with `measured` true,
    against the docstring "`None` without a finite, positive p95"; `-inf` counts as unanswered
    but sorts below every time. The orchestrator routes both to the follow-up (red test first).
  - Mutants (126 cases of the Task 004-10 and round-1 selection; one lock call each):

| Mutant | Failing tests |
| --- | --- |
| T1a / T1b / T2 / T3a / T3b / T4 / T5a / T5b / T6a / T6b (task) | as in round 1, plus the new `test_r1_minor1_summary_keeps_the_211_212_rule_over_223_values` and `test_r1_minor5_summary_{nan,bool}_…` for T1a, T1b and T3b |
| X01 / X13 / X15 / X16 / X18 / X26 / X27 (round 1 survivors) | `test_r1_minor5_zero_p95_gives_no_per_30s` / `…_horizon_shares_counts_numbers_only` / `…_engine_listed_without_a_result_has_no_names` / `…_ok_result_without_a_probability_names_no_snapshot` / `…_fullwidth_digits_after_ascii_20_are_undated` / `…_summary_nan_is_unanswered_among_distinct_values` / `…_summary_bool_is_unanswered_among_distinct_values` |
| N1 / N6 (`n == 223` removed, `<=`) | `test_t10_unit_few_windows_are_unmeasured_whatever_the_values`, `test_r1_minor1_summary_needs_the_223_windows` |
| N2 / N7 / N8 (AND 223-score check) | `test_r1_minor1_and_share_needs_a_score_for_each_of_223_windows` |
| N3 / N4 / N5 (repeated ids) | `test_t10_unit_read_timing_repeated_id_is_unanswered_and_counted`, `test_r1_minor2_repeated_id_is_unanswered_and_counted` (3 or 4 cases), `test_r1_minor2_repeat_across_two_files_is_unanswered` |
| N9 / X31b (timing directory) | the seven `test_t10_unit_read_timing_*` tests and the `test_r1_minor2_*` cases |
| X02c both 212 guards dropped | `test_t10_at5_rank_212_with_11_and_12_unanswered`, `test_t10_unit_212_rule_in_the_summary`, `test_t10_unit_summary_empty_and_non_finite`, `test_t10_unit_infinite_median_is_null`, `test_r1_minor1_summary_keeps_the_211_212_rule_over_223_values` |
| R01 `n >= 223` / R02 AND check counts entries | `test_r1_minor1_summary_needs_the_223_windows` / `test_r1_minor1_and_share_needs_a_score_for_each_of_223_windows` |
| R04 `seen` reset per file / R05 repeat counted once per id | `test_r1_minor2_repeat_across_two_files_is_unanswered` / `test_r1_minor2_repeated_id_is_unanswered_and_counted[rows1\|rows3]` |
| R06 OR needs 223 scores / R08 `per_30s` dropped / R09 `n` = answered | `test_r1_minor1_or_share_does_not_read_the_scores` / `test_t10_unit_05_windows_per_30_s_run` (7) / `test_r1_minor5_summary_nan_is_unanswered_among_distinct_values` |
| A1 (X02b), A5 | none; equivalent (see above) |
| X32 seeds 2 to 5, R07 | none (MINOR-1) |
| R03 | none (MINOR-2) |

  - Evidence: `rev10a/r2/` in the session scratchpad.
  - Follow-up (bounded; `a72deef` red, 12 appended cases, 4 strict xfail for item 3; `d3ade37`
    fix): MINOR-1 and MINOR-2 add tests only; item 3 (the observations) makes `latency_summary`
    treat a value that is not a finite number ≥ 0 as unanswered, ranked as `+inf`. Spike file
    448 passed; part 1 1290 passed, 6 skipped. The orchestrator ran the reviewer's definitions
    on an archive of `d3ade37` (one lock call each): R07 fails
    `test_r2_minor1_names_are_sorted_whatever_the_arrival_order`; X32 fails it under
    `PYTHONHASHSEED` 0 to 5 (seeds 0 and 1 also the two `test_t10_unit_10_*` name tests); R03
    fails `test_r2_minor2_a_bool_among_223_scores_is_no_score`. Item 3 goes to a bounded
    reviewer check.
  - Item 3 check (bounded; fingerprint `4856106228c3` at start and end, match; `HEAD` `d3ade37`):
    APPROVED, no finding. Red first on an archive of `a72deef`: 444 passed, 4 xfailed (strict),
    the 4 item-3 tests fail with `AssertionError` under `--runxfail`; the red commit adds 60
    lines and removes none (8 new cases: 4 xfail, 4 pins; the "12" of the message counted 4
    older `test_r2_*` tests). The fix's test diff removes the four markers only. 27,000 random
    `latency_series` outputs give the same `latency_summary` at `627cb6c` and `d3ade37`; A1 and
    A5 are now equivalent on direct inputs too (30,000 series, 0 differences). Spike file 448
    passed; part 1 1290 passed, 6 skipped; references 0 errors; key search clean. Mutants: Y1
    and Y5 fail `test_r2_item3_negative_times_are_unanswered` and
    `test_r2_item3_negative_times_among_distinct_values`; Y2 fails
    `test_r2_item3_minus_inf_ranks_above_every_time` and
    `test_r2_item3_minus_inf_with_211_times_is_unmeasured`; Y4 fails
    `test_r1_minor5_zero_p95_gives_no_per_30s` and
    `test_r2_item3_per_30s_needs_a_finite_positive_p95`; Y6 (NaN kept) fails
    `test_r1_minor5_summary_nan_is_unanswered_among_distinct_values`; Y7 (0 ms unanswered)
    fails `test_r1_minor5_zero_p95_gives_no_per_30s`; A1 and A5 dropped together fail 8 tests;
    Y3 and Y3b equivalent (p95 is `None` or finite ≥ 0); T1a, T1b, T3a, T3b still fail their
    tests. Evidence: `rev10a/r3/`.
- **Close**: chain A merged into the task branch (`7c35105`; the conflict at the appended test
  sections keeps both, 004-05 and 004-09 from the task branch and 004-10 from chain A; the stub
  table merged without a conflict and keeps the 004-11a and 004-11b entries; spike file 481
  passed on the merged tree); full regression on that head: TS 701 tests, 700 passed, 1
  skipped; pytest 1291 passed, 5 skipped (no lock) and 481 passed (spike file, under the lock);
  parity 1658 vectors compared, 0 diffs. 004-10 `done`; 004-11b waits for 004-11a (chain B,
  round 2).

## 004-11a — composite mode: fold check and reproduction anchors (chain B)

- **Round 1** (worktree `../injection-guard-chain-b`; the plan lists 004-11a under chain A, it
  ran on chain B, which was free; fingerprint `4762a2e1384f` at start, after the operator's
  pause and at end, match; `HEAD` `f478e97`; scope `git diff f2f04d8 f478e97`: `664737b` red,
  `9cae2ec` green, `f478e97` pin after green; mutants in `git archive` copies): REJECT,
  `has_critical_issues: false`. No BLOCKING, no MAJOR, 5 MINOR. The code checks the fold table,
  reads the partitions, computes `t_h_and` once and checks the anchors, in that order.
  - Verified:
    - Red first on an archive of `664737b`: 368 passed, 69 xfailed (strict), no XPASS; with
      `--runxfail` 33 fail with `AttributeError`, 23 with `AssertionError`, 13 with
      `NotImplementedError` (the hand-back said 20 and 16); 428 lines added, 0 deleted.
    - Process (recorded): 32 of the 33 `AttributeError` cases fail on the missing `ANCHORS`
      name before any code under test runs (`tdd-strict` step 2.3, a missing-name crash). A
      compensating run of the `f478e97` tests on the `f2f04d8` stub with only `ANCHORS` added
      gives 69 failed at the stub and 1 passed (the constant pin): the tests are sound.
    - Green: the test diff removes the 24 markers, the 3 `_COMPOSITE_STUBS` entries and
      TC-STUB-02; no red expectation changed. Spike file 433 (`9cae2ec`) and 434 (`f478e97`)
      passed; part 1 1290 passed, 6 skipped. References 0 errors per commit. Key search clean.
    - `ANCHORS` equal report sections 8.1, 8.3 and 8.7 in every value. On 150 random stores
      `check_anchors` gives the threshold prints and calls of `build_report`; `_and_counts`
      equals an AD-18 rule 4 reference on 3,000 random sets; the committed
      `wi-18-composite-folds.json` passes `check_folds`.
    - Reading 8 (an item without a usable window is left out of the AND totals) is accepted: on
      the stores every (a), (b) and (c) `test` item is one window with both scores (totals 105,
      105, 60); any item left out lowers the total, the anchor differs and the mode exits 1
      (fail closed, UC-1 A5).
    - Order (in-process `open` spy): a fold stop opens the 8 label files of (a), (b), `e1`, `e2`,
      `e1b`, `e2b` and `--folds` only; an anchor stop opens labels, `--folds`, records and scores,
      `--out` last; no (d) label. No `--out` and no parent directory on a fold stop. All anchors
      equal → exit 3, `error=NotImplementedError`. No 0.0557 or 0.14 literal. AT-8 passes;
      `--out` is byte-identical over three runs-dir orders.
  - MINOR-1: `COMPOSITE_SCHEMA = "wi18-composite-and-or/1"` disagrees with Task 004-11b step 9
    (`schema: "wi18-composite/1"`); one mode would write two schema ids. Use `wi18-composite/1`.
  - MINOR-2: M21 (the `FOLD_LANGS` filter of `check_folds` dropped) is equivalent: `fold_table`
    builds `ru`/`en` strata only. The `f478e97` message and the `python/tests/.AGENTS.md` note
    present the pin as the answer to M21. Drop the redundant condition; state in the pin's
    docstring and the note what it pins (an (a) file of another part does not stop the mode).
  - MINOR-3: `test_c11_fold_stop_comes_before_any_run_is_read` passes under D_M6 (partitions
    read before the fold check): a missing runs directory lists as empty. Make it see the order
    (probe P3: a directory in place of `scores/horizon-wi18-c-train.jsonl` and a tampered fold
    table → exit 1 with `files=8`, `items=40`; under D_M6 `error=IsADirectoryError`).
  - MINOR-4: four readings of the anchor computation and one stop path are untested; N1 (an
    item with no window counted), N2 (`any` → `all` over the window gaps), N3 ((e1)/(e2) items
    in the (a) + (b) totals), N4 (the last snapshot of an engine replaces the others) each pass
    the task tests and fail one reviewer probe (P8, P10, P9, P7); a malformed `--folds` (exit 1,
    `error=JSONDecodeError`, no `--out`; probe P1) has no test.
  - MINOR-5: `python/tests/.AGENTS.md` says "11 after Task `004-11a`" (10 at `f478e97`); the
    snapshot merge per engine id is stated nowhere; the `_and_counts` docstring and
    `eval/.AGENTS.md` do not state that an item with no window is left out; the 004-02 bullet
    of `eval/.AGENTS.md` says exit `3` for every valid call ("when every check passes").
  - Mutants (failing test ids; prefix `test_c11_` dropped; T mutants on the whole spike file and
    the probes, 446 cases; the others on 100 cases, 12 of them probes; one lock call each):

| Mutant | Failing tests |
| --- | --- |
| T1a (task) anchor comparison removed | `e2e01_anchor_stop_real_anchors`, `origin_present_goes_on_to_the_anchors`, `unit02_t_h_and_follows_the_c_train_scores`, `one_differing_anchor_stops_the_mode` (28), `rate_is_an_exact_count_not_a_rounded_ratio`, `threshold_compares_as_a_four_digit_print` |
| T1b anchor check call removed | as T1a, plus `all_equal_reaches_build_composite` |
| T2 (task) fold comparison removed | `e2e02_fold_stop_writes_nothing`, `fold_stop_comes_before_any_run_is_read`, `check_folds_differences_return_none` |
| T3 (task) origin check removed | `unit01_origin_absent_stops` (16), `check_folds_origin_rows` (4) |
| T4 (task) `t_h_and = 0.0557` | `e2e01_…`, `all_equal_…`, `unit02_…`, `one_differing_…` (28), `threshold_compares_…` |
| T5 (task) jev `t_D` 0.14 | `e2e01_…`, `unit03_anchors_computed_from_the_stores`, `t_d_of_the_rows`, `item_with_a_missing_score_is_left_out`, `per_window_and_rule`, `anchors_read_the_spike_partition_only`, `all_equal_…`, `one_differing_…` (28), `threshold_compares_…` |
| N5 / N16 (c) `train` positives in the `test` recall / AND Horizon scores from the composite partition | `e2e01_…`, `unit03_…`, `per_window_…`, `anchors_read_the_spike_…`, `all_equal_…`, `one_differing_…` (28), `threshold_compares_…` |
| N6 AND counted as OR | the N5 set plus `and_rows_use_the_passed_t_h_and`, `t_d_of_the_rows`, `item_with_a_missing_score_…` |
| N7 `t_H`/`t_D` swapped | `t_d_of_the_rows` |
| N8 fold-check labels read with the TASK 003 pattern | `e2e02_…`, `fold_stop_comes_before_…`, `unit01_…` (16), `fold_stop_in_process_prints_counts_and_writes_nothing` |
| N11 origin check `is None` only / N18 a missing origin passes | `unit01_…` (12), `check_folds_origin_rows` (4) / `unit01_…[None-e1\|None-e2\|None-e1b\|None-e2b]` |
| N17 fold table compared on `items` only | `fold_stop_comes_before_…`, `check_folds_differences_return_none` |
| D_M7 … D_M20 (developer) | as the developer's table; the reviewer's failure counts equal `mutants.out` for every mutant |
| D_M6 fold check after the partitions | `fold_stop_in_process_prints_counts_and_writes_nothing` only (MINOR-3) |
| N1, N2, N3, N4 | none (MINOR-4) |
| D_M21 `FOLD_LANGS` filter dropped | none; equivalent (MINOR-2) |
| N10 trailing `raise NotImplementedError` → `return 0` | none; unreachable while `build_composite` is the stub |

  - Evidence: `rev-b-004-11a/` in the session scratchpad (`mut.py`, `mut-result.jsonl`,
    `probes/test_rev_probe.py` P1 to P10).
- **Round 2** (fingerprint `d8d7965109bf` at start and end, match; `HEAD` `956b914`; scope `git
  diff f478e97 956b914`: `8495536` red, 67 appended lines, the schema test strict xfail
  `raises=AssertionError`, 6 pin cases; `956b914` fix): APPROVED, `has_critical_issues: false`.
  No finding. MINOR-1 to MINOR-5 resolved.
  - Verified:
    - Red first on an archive of `8495536`: 440 passed, 1 xfailed, no XPASS; with `--runxfail`
      the schema test fails with `AssertionError: 'wi18-composite-and-or/1' ==
      'wi18-composite/1'`; the 6 pins pass on `f478e97`; 67 lines appended, 0 deleted.
    - The fix commit touches only the three tests its message names: the schema value in
      `test_c11_e2e01_anchor_stop_real_anchors`; one appended case (the P3 form) in
      `test_c11_fold_stop_comes_before_any_run_is_read`, earlier assertions unchanged; the pin's
      docstring.
    - Dropping the `FOLD_LANGS` condition changes no result: `check_folds` at `f478e97` and
      `956b914` agree on 3,000 random label sets (parts `de`, `train`, `x1`, `0`; 2,548
      accepted, 452 fold stops); an end-to-end probe with `wi18-a-de.jsonl` and
      `wi18-b-x1.jsonl` behaves the same in both versions. `FOLD_LANGS` stays in use by
      `_fold_main`.
    - Spike file 441 passed; part 1 1290 passed, 6 skipped. References 0 errors per commit. Key
      search clean.
  - Mutants (91 cases of `-k "c11 or at8 or composite_stub"`; OLD_SCHEMA and RL on the whole
    spike file, 441 cases; one lock call each; prefix `test_c11_` dropped):

| Mutant | Failing tests |
| --- | --- |
| T1a / T1b / T2 / T3 / T4 / T5 (task) | as in round 1; T1a also `r1_minor1_stop_document_schema_is_wi18_composite_1`, T5 also the four `r1_minor4_*` anchor tests |
| N1 `not pairs` dropped | `r1_minor4_item_without_any_window_is_left_out` |
| N2 `any` → `all` / N2b gap checked in window 0 only | `r1_minor4_two_window_item_with_one_gap_is_left_out` |
| N3 (e1)/(e2) in the (a) + (b) totals | `r1_minor4_e_items_stay_out_of_the_ab_totals` |
| N4 last snapshot replaces the merge | `r1_minor4_snapshots_of_one_engine_are_merged` |
| D_M6 / M6b partitions read before the fold check / before the stop | `fold_stop_comes_before_any_run_is_read`, `fold_stop_in_process_prints_counts_and_writes_nothing` |
| OLD_SCHEMA `wi18-composite-and-or/1` | `e2e01_anchor_stop_real_anchors`, `r1_minor1_stop_document_schema_is_wi18_composite_1` |
| MAL malformed `--folds` turned into a fold stop | `r1_minor4_malformed_folds_file_exits_1_with_the_class_name[JSONDecodeError\|UnicodeDecodeError]` |
| RL `FOLD_LANGS` condition restored | none; equivalent, as intended |

  - Evidence: `rev-b-004-11a/r2/` in the session scratchpad.
- **Close**: chain B merged into the task branch (`be3d38d`; conflicts: the stub table keeps
  neither the 004-10 nor the 004-11a entries, `build_composite` is the only stub left; the
  appended test sections keep both; `eval/.AGENTS.md` takes the chain B text of the 004-02 bullet
  with the 004-10 functions listed as implemented; `python/tests/.AGENTS.md` reads the stub
  counts 13 after 004-08, 4 after 004-10 and 1 after 004-11a; spike file 554 passed on the
  merged tree); full regression on that head: TS 701 tests, 700 passed, 1 skipped; pytest 1291
  passed, 5 skipped (no lock) and 554 passed (spike file, under the lock); parity 1658 vectors
  compared, 0 diffs. 004-11a `done`; 004-11b `in-progress` (chain A).

## 004-11b — composite mode: variants, composite JSON, print rule (chain A)

- **Round 1** (worktree `../injection-guard-chain-a`; fingerprint `bc265a768135` at start and
  end, match; `HEAD` `727d026`; scope `git diff b6273b2 727d026`: `dfb0622` red, `88928e2`
  green, `727d026` three pins after green from the developer's mutant run; mutants in `git
  archive` copies): REJECT, `has_critical_issues: false`. No BLOCKING, 1 MAJOR, 6 MINOR.
  - Verified:
    - Red first on an archive of `dfb0622`: 67 strict xfail and 1 pin; every red failure is
      exit 3 at the stub (52 `assert 3 == 0`, 13 `assert (3 == 0)`, 1 `assert 3 == 1`, 1
      tuple); 1,145 lines added, 0 deleted. The green test diff removes the 48 markers and the
      `_COMPOSITE_STUBS` block (TC-STUB-03 retires, PLAN rule 3).
    - Spike file 621 (`88928e2`) and 624 (`727d026`) passed; part 1 1290 passed, 6 skipped.
      References 0 errors. Key search and home-path search clean.
    - Print rule: stdout counts only; every string passes `_clean`; `allow_nan=False`. A
      sentinel in the (d) day directory, kind, `run_error`, engine kind and `http_status`, in a
      composite-tagged (d) record, and in the free strings and snapshots of non-(d) records
      reaches neither stdout nor the JSON; the only snapshot in the JSON is a composite one in
      `k5.names` (an id, AC-6.10).
    - The TASK 003 mode and the fold mode give byte-identical output at `b6273b2` and `727d026`.
      Five hash seeds give one output.
    - AC-3.4: the section 8.7 constants match the report (0.6500 97/9; 0.8494 95/9; 0.5679 99/8;
      0.2524 84/10; N = 105). AC-1.6: the variant stop follows `MAX_VARIANTS`; an old `--out`
      stays untouched. `spend_usd` and the record set equal `recorded_spend` of `run.py` apart
      from the documented `_fsum` and 1e300 rules.
    - The JSON carries what Tasks 004-13, 004-16 and 004-17 need. Readings 3, 4, 5, 7, 8, 10
      (except MINOR-4), 11 and 12 accepted.
  - MAJOR-1: `read_window_ids` opens `windows/{a,b}/wi18-{a,b}-{ru,en}.jsonl` on every
    composite run; AD-15 (`architecture-decisions.md:677`), the AD-18 rule 12 trace
    (`architecture-decisions.md:1249`) and `system-architecture.md:209` say `analyze.py` opens
    no window file. The orchestrator routes option (a) (PLAN rule 15, architecture unchanged):
    every (a) and (b) item is one window (AD-18 rule 1, `architecture-decisions.md:914`: 223
    items, 223 windows), so the window ids are `<item>-w0` of the (a)/(b) label rows.
  - MINOR-1: the inputs of `build_composite` travel in `stats["inputs"]` with silent defaults;
    without them `spend_usd` is 0.0 with `spend_skipped` 0, which looks measured. Routed: explicit
    keyword-only parameters; the two 004-11a spies change in the same commit.
  - MINOR-2: snapshot names come from the composite partition only; a rename between a TASK 003
    record and an R-06 record is invisible (AC-7.1 "of this task or of TASK 003", PLAN rule 16),
    and an engine without composite records gets no name. Take the names from the latest records
    of both partitions, non-(d) datasets only.
  - MINOR-3: an unreadable tagged record file or an unlistable tagged directory is not counted in
    `spend_skipped` (`run.py` raises `SpendUnknown` on the same tree).
  - MINOR-4: the printed `files` counts datasets with a usable row, not files read (TASK 003
    meaning); `eval/.AGENTS.md` calls the per-variant `latency` "the series" (it is the summary).
  - MINOR-5: no test checks that a (d) window id is absent from the JSON; X26 ((d) window ids
    appended to `anchors`) passes `_clean` and every test.
  - MINOR-6: surviving mutants X03 ((d) rates at the fold-0 fit; the test world has equal fold
    and final thresholds), X06 to X08 (`read_window_ids` part check, missing file, skip count;
    they move to the label-derived ids), X09 (names from superseded records), X22 (engines from
    the composite partition), X24 (the printed `skipped` without window and timing skips).
  - Mutants (failing test ids; prefix `test_` dropped; task mutants on the whole spike file, 624
    cases; extra and developer mutants on `-k "b11 or c11 or at8"`, 149 cases; one lock call
    each):

| Mutant | Failing tests |
| --- | --- |
| T1 / T1b (task) a free (d) string into a snapshot name / `r06_datasets` | `b11_snapshot_names_map_to_dated_and_changes` (2 cases), `b11_t5_no_free_string_reaches_the_output` / `b11_a_dataset_that_differs_from_the_task_003_one_is_unmeasured`, `b11_e2e03_full_json`, `b11_t5_…` |
| T2 (task) window 0 only | `b11_at6_export_horizon_composite_chain_reads_window_1` |
| T3 / T3b (task) `ValueError` not caught / the stop exits 0 | `b11_e2e04_variant_stop_exit_1_no_out` / the same and `b11_variant_stop_leaves_an_old_out_alone` |
| T4 (task) `first_record_epoch` dropped | `b11_e2e03_full_json`, `b11_record_times_come_from_composite_records_only`, `b11_unit02_*` (10) |
| T5 (task) spend over `wi18-spike` | `b11_record_times_come_from_composite_records_only`, `b11_spend_*` (9), `b11_unit02_no_record_gives_null`, `b11_unit04_spend_sums_every_composite_record` |
| T6a / T6b (task) latest records only / partition records | `b11_spend_*` (3), `b11_unit02_record_times_cover_every_tagged_record`, `b11_unit04_…` / `b11_spend_is_the_recorded_spend_of_run_py`, `b11_unit02_record_times_…`, `b11_unit04_…` |
| T7 (task) offset check removed | `b11_unit02_a_value_without_an_offset_gives_null` (2), `b11_unit02_one_value_without_an_offset_voids_both` |
| X01 / X02 8.7 column for OR too / at the fitted `t_H` | `b11_unit03_section_8_7_column_equal` (4), X01 also `b11_e2e03_full_json` |
| X04 / X17 / X21 (d) for every engine / AND-OR missing / partial item counted | `b11_bars_input_d_window`, `b11_unit01_*` / the same / `b11_d_item_with_an_unanswered_window_is_left_out` |
| X05 / X15 / X16 | `b11_bars_input_horizon_recall_at_t_h_and` / `b11_in_sample_row_differs_from_the_out_of_fold_row` / `b11_c_test_is_judged_at_the_final_thresholds` |
| X10 / X11 / X12 / X20 / X25 (spend and times) | `b11_spend_a_directory_named_twice_is_summed_twice` / `b11_unit02_one_value_without_an_offset_voids_both` / `b11_spend_an_unusable_cost_is_skipped` (6), `b11_unit04_…` / `b11_spend_is_the_recorded_spend_of_run_py`, `b11_unit02_offsets_…`, `b11_unit02_record_times_…` / `b11_spend_an_unusable_cost_is_skipped[-0.01]` |
| X13 / X14 / X23 (prints) | `b11_e2e03_full_json` / `b11_e2e04_…` / `b11_e2e03_full_json` |
| X18 / X19 / X27 | `b11_datasets_hold_name_count_and_hash_of_the_composite_records`, `b11_key_sets_…` / `b11_a_dataset_that_differs_…` / the same and `b11_e2e03_full_json` |
| developer m01, m16, m17, m22, m23, m27, m37, m38, m41, m48 to m50 | as in the developer's table (m27 killed at HEAD) |
| developer m08, m09, m10 | 68 tests each, by a crash (every in-process run exits 1) |
| X03, X06, X07, X08, X09, X22, X24 | none (MINOR-6) |
| X26 (d) window ids into `anchors` | none (MINOR-5) |

  - Evidence: `rev-a-004-11b/` in the session scratchpad (`mut/defs.py`, `mut/summary*.txt`,
    `probes/test_rev_probe.py` P1 to P10).
- **Round 2** (fingerprint `11ccbe47d63e` at start and end, match; `HEAD` `2cddac7`; scope `git
  diff 727d026 2cddac7`: `e2e126f` red, `2cddac7` fix; mutants in `git archive` copies): REJECT,
  `has_critical_issues: false`. No BLOCKING, no MAJOR, 3 MINOR. MAJOR-1 and MINOR-1 to MINOR-6
  of round 1 are fixed.
  - Verified:
    - Red first on an archive of `e2e126f`: 10 strict xfail and 10 pins; with `--runxfail` each
      of the 10 fails at the missing behaviour. Three red tests also held a wrong expectation of
      their own behind the first failing assertion; `2cddac7` corrects them and names them. The
      `727d026` `analyze.py` with the `2cddac7` test file fails 13 tests: the 10, the first
      004-11a spy, `test_b11_latency_and_cost_inputs` and `test_b11_a_window_file_is_never_read`.
    - The fix commit names every existing test it changes; no other test changed.
    - Spike file 644 passed; part 1 1290 passed, 6 skipped. References 0 errors; key search and
      home-path search clean.
    - No file under `windows/` is opened (an open spy over a full composite run). A store without
      window files gives 223 ids, equal to the timing ids, the (a)/(b) Horizon score ids and the
      R-06 item ids; `windows=223`, latency measured.
    - The TASK 003 mode and the fold mode give byte-identical output at `b6273b2`, `727d026` and
      `2cddac7`; the output is deterministic.
    - `spend_usd` agrees with `recorded_spend` of `run.py` on every readable tree. An unparseable
      file and an unlistable day directory count in `spend_skipped` where `run.py` raises
      `SpendUnknown`.
    - Readings accepted: the printed `skipped` sums both partition passes (a label line read by
      both counts twice; the JSON splits it per partition); X03 is killed for every fold; T1 is
      killed by T-5.
  - R2-MINOR-1: two sources of the window ids are untested. N7b (R-06 item ids that parse join
    the ids) and N9 (ids from the (a)/(b) Horizon scores) survive. The fix commit's form of
    `test_b11_latency_and_cost_inputs` lost the check that the records add no id. Under N9 one
    missing Horizon score of a third-class (a) window gives `windows=222` and an unmeasured
    latency. Routed: a test with an R-06 item id that is no label row and a dropped Horizon score.
  - R2-MINOR-2: the rule "a record that is latest for one engine names that engine only" has no
    test; N2c survives. A rerun of one engine on one dataset would then give two names and fail
    K5. Routed: the reviewer's probe P13 as a test.
  - R2-MINOR-3: the carried-rules line of `python/tests/.AGENTS.md` names the deleted test
    `test_b11_without_window_files_the_latency_is_unmeasured` and says that no 004-11a test
    changed.
  - Two observations of the reviewer, routed by the orchestrator as behaviour changes of the same
    wave (red first, bounded reviewer check):
    - B1: `export_window_ids` takes every part of (a) and (b); a stray label file of another part
      adds its ids (`windows=224`, latency unmeasured). The `727d026` form read the parts of
      `FOLD_LANGS` only, and the fits keep the items of the fold table, which `fold_table` builds
      from the `ru` and `en` strata only. Routed: the `FOLD_LANGS` filter.
    - B2: a `--runs-dir` that does not exist lists as empty in `_tagged_records`, so
      `spend_skipped` stays 0 where `run.py` raises `SpendUnknown`. Routed: count it in `failed`;
      `_record_files`, the partitions and the TASK 003 mode stay unchanged.
  - Mutants (failing test ids; prefix `test_` dropped; `-k "b11 or c11 or at8"`, 169 cases; one
    lock call each). W12 = `b11_a_dataset_that_differs_from_the_task_003_one_is_unmeasured`,
    `b11_a_window_file_is_never_read`, `b11_bars_inputs_measured_values`, `b11_e2e03_full_json`,
    `b11_k4_reads_the_series_of_its_mode`, `b11_latency_and_cost_inputs`,
    `b11r1_a_bad_label_line_and_a_bad_timing_row_count_in_the_printed_skipped`,
    `b11r1_a_repeated_label_row_is_one_window`,
    `b11r1_a_store_with_no_window_file_still_has_223_windows`,
    `b11r1_build_composite_inputs_are_keyword_only`, `b11r1_export_window_ids_rules`,
    `b11r1_window_ids_are_the_label_rows_and_no_window_file`. D5 =
    `b11r1_d_rates_are_judged_at_the_final_fit[0]` to `[4]`.

| Mutant | Failing tests |
| --- | --- |
| X03 (d) rates at fold 0, 1, 2, 3, 4 (five mutants); at the lowest fold `t_D` | D5 each |
| X06c window ids from every source | W12, `b11_a_value_that_is_shown_but_unmeasured_reaches_bars_as_none` |
| X06d window ids of (a) only | W12 |
| X07c window ids with repeats | `b11r1_export_window_ids_rules` |
| X08c third class dropped | W12 |
| X08d suffix `-w1` | `b11_a_dataset_that_differs_…`, `b11_a_value_that_is_shown_…`, `b11_a_window_file_is_never_read`, `b11_bars_inputs_measured_values`, `b11_k4_reads_the_series_of_its_mode`, `b11_latency_and_cost_inputs`, `b11r1_a_store_with_no_window_file_…`, `b11r1_export_window_ids_rules`, `b11r1_window_ids_are_the_label_rows_…` |
| T1 a (d) snapshot into the names | `b11_t5_no_free_string_reaches_the_output` |
| X09 names from every record of the partition | `b11r1_a_superseded_record_gives_no_name` |
| N2 / N2b / N2d names from the composite partition only / the spike partition only / composite wins | `b11r1_a_rename_between_task_003_and_r06_gives_both_names`, N2 also `b11r1_an_engine_without_composite_records_keeps_its_task_003_name` |
| X22 / X22b engines from the composite partition / the union | `b11r1_composite_records_of_other_engines_add_no_variant` |
| X24 / X24c timing skips not printed / label skips counted once | `b11r1_a_bad_label_line_and_a_bad_timing_row_count_in_the_printed_skipped` |
| X26 (d) ids into `anchors` | `b11_e2e03_full_json`, `b11_t5_…`, `b11r1_no_d_window_or_item_id_reaches_the_json` |
| N1 / N1c a window file read back in / only opened | `b11_a_window_file_is_never_read`, `b11_latency_and_cost_inputs`, `b11r1_analyze_opens_no_window_file`, `b11r1_window_ids_are_the_label_rows_…` / `b11r1_analyze_opens_no_window_file` |
| N7 / N8 R-06 record items / timing rows join the ids | `b11_t5_…` (by its unparseable marker item) / `b11_latency_and_cost_inputs` |
| N3 / N3d `failed` dropped / 0 at the call | `b11r1_an_unlistable_tagged_directory_counts_in_spend_skipped`, `b11r1_an_unreadable_tagged_file_counts_in_spend_skipped` |
| N3b / N3c an unparseable file / an unlistable directory not counted | `b11r1_an_unreadable_tagged_file_…` / `b11r1_an_unlistable_tagged_directory_…` |
| N4 / N4b / N4c `files` counts datasets / both partitions / the composite partition | `b11r1_printed_files_counts_the_files_read`, N4b and N4c also `b11_e2e03_full_json` |
| N5 / N5b / N5c keyword defaults / not keyword-only / `tagged_failed` default | `b11r1_build_composite_inputs_are_keyword_only` |
| N7b, N9, N2c | none (R2-MINOR-1, R2-MINOR-2) |
| X03 at the highest fold `t_D`, at the majority fold `t_D` | none; equal to the final fit in every test world (accepted) |
| N9b ids from the composite label files | none; equivalent (the same files) |
| N3e a JSON that is no object counted | none; `run.py` skips such a file too (accepted) |

  - Evidence: `rev-a-004-11b/r2/` in the session scratchpad (`mut/defs.py`, `mut/summary*.txt`,
    `probes/test_rev2_probe.py`, `probes/test_rev2_probe_names.py`, `probes/probe_p1*.txt`).
- **Bounded check of B1 and B2** (fingerprint `c89848434e55` at start and end, match; `HEAD`
  `b71c203`; scope `git diff 2cddac7 b71c203`: `4cf210d` red, `b71c203` fix; mutants in `git
  archive` copies): REJECT, `has_critical_issues: false`; 1 MINOR, a test only.
  - The fix of round 2 (developer): R2-MINOR-1 and R2-MINOR-2 as pins, R2-MINOR-3 in
    `python/tests/.AGENTS.md`, B1 and B2 red first (5 strict xfail), then green. Spike file 653
    passed; part 1 1290 passed, 6 skipped. The orchestrator ran the round-2 definitions of N7b,
    N9 and N2c unchanged on an archive of `b71c203`: N7b and N9 fail
    `b11r2_window_ids_are_the_label_rows_whatever_the_records_and_scores_hold`, N2c fails
    `b11r2_a_record_that_is_latest_for_one_engine_names_that_engine_only`.
  - Verified:
    - Red first on an archive of `4cf210d`: 5 xfailed and 4 pins passed; with `--runxfail` each
      of the 5 fails at the missing behaviour. The `2cddac7` `analyze.py` with the `b71c203` test
      file fails exactly the 5. `b71c203` removes only the 3 marker lines.
    - B1: a stray `wi18-a-xx` label file gives `windows=223` and a measured latency. The window
      ids, the fits and `check_folds` treat a stray part alike.
    - B2: a missing runs directory, a regular file and a dangling link each add 1 to
      `spend_skipped` where `run.py` raises `SpendUnknown`; `spend_usd`, `records` and `skipped`
      stay unchanged. An empty runs directory adds 0; an unreadable one adds 1 through
      `_record_files`; a missing one named twice adds 2.
    - The TASK 003 mode and the fold mode give byte-identical output at `2cddac7` and `b71c203`,
      also with a missing `--runs-dir`. Spike file 653 passed. Key search clean.
  - Not routed: `horizon_shares` counts the Horizon scores of every (a) part, so a stray part with
    a score file changes the (a) share. AD-18 rule 8 defines the share over the stored Horizon
    scores, no bar reads it, and neither `export.py` nor `horizon.py` writes such a part. With
    TASK 003 records of a stray part the anchor check stops the run.
  - R3-MINOR-1: three B2 counting rules have no test: an empty runs directory counts nothing
    (B2h survives), an unreadable one counts once (B2d), a missing one named twice counts twice
    (B2e, B2f).
  - Mutants (failing test ids; prefix `test_` dropped; `-k "b11 or c11 or at8"`, 178 cases; one
    lock call each; `b11r2_runs` = `b11r2_a_runs_dir_that_cannot_be_opened_counts_in_spend_skipped`):

| Mutant | Failing tests |
| --- | --- |
| B1a the `FOLD_LANGS` filter removed | `b11r2_a_stray_label_part_adds_no_window`, `b11r2_export_window_ids_take_the_fold_languages_only` |
| B1b the filter on `ru` only | W12 of round 2, `b11r2_a_stray_label_part_adds_no_window`, `b11r2_export_window_ids_take_the_fold_languages_only`, `b11r2_window_ids_are_the_label_rows_whatever_the_records_and_scores_hold` |
| B2a a regular file not counted | `b11r2_runs[regular file]` |
| B2b a missing directory not counted | `b11r2_runs[missing]`, `[dangling link]` |
| B2c the count in the partition `skipped` | `b11r2_runs[missing]`, `[regular file]`, `[dangling link]` |
| B2g `exists` instead of `scandir` | `b11r2_runs[regular file]` |
| B2i the check also in the partitions | `b11r2_runs[missing]`, `[regular file]`, `[dangling link]` |
| B1c by item language | none; an invalid form (`UnboundLocalError`) |
| B2d, B2e, B2f, B2h | none (R3-MINOR-1) |

  - Follow-up of R3-MINOR-1 (developer, `063828a`; test only, appended:
    `test_b11r3_runs_dir_counting_rules`, 3 cases; spike file 656 passed). The orchestrator ran
    the reviewer's B2d, B2e, B2f and B2h unchanged on an archive of `063828a`: B2d fails
    `b11r3_runs_dir_counting_rules[unreadable runs dir-1]`, B2e and B2f
    `b11r3_runs_dir_counting_rules[missing dir named twice-2]`, B2h
    `b11r3_runs_dir_counting_rules[empty runs dir-0]`.
  - Evidence: `rev-a-004-11b/r3/`, `x-004-11b-r3/`, `x-004-11b-r4/`, `dev-a-004-11b-r3/` and
    `dev-a-004-11b-r4/` in the session scratchpad.
- **Close**: chain A merged into the task branch (`eeca8d8`; no conflict: since `b6273b2` the task
  branch changed only the review record and the task file of 004-11b; `build_composite` was the
  last stub, so `_COMPOSITE_STUBS` and TC-STUB-03 retire; spike file 656 passed on the merged
  tree); full regression on that head: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-11b `done`; 004-12 `in-progress` (main checkout).

## 004-12 — dry run of every run command on synthetic data (main checkout)

- **Dry run** (developer as D; `HEAD` `967a7a6`; operations task, no code change, so no code
  review; `DRY_DIR` in the session scratchpad, `HOME` inside it; both worktrees and chain
  branches removed before the start).
  - Step 2, guard check (TC-E2E-03): a copy of `env.sh` with `COMPOSITE_DATA_DIR` outside
    `DRY_DIR` printed `stop: a path outside DRY_DIR`, exit 1, and ran no later command.
  - Steps 4 and 5 (TC-E2E-01): every command of Tasks 004-13 to 004-17 gave its expected outcome.
    - 004-13: playground checks exit 128; the composite run `exit=1` at the anchors, the JSON
      holds `schema` and `anchors` only, removed after `??`; the AC-8.1 check alone prints no
      line, exit 1, and finds the planning commit.
    - 004-14: the array check, and `stop: SCREENED_CLEF unset` when unset; export and Horizon
      `f` `files=4`; the cloud, Clef and local-only starts print the expected stand-in lines;
      estimates exit 0; `SCREENED_CONFIG=()` exits 2 with no call; runs `runs=4`; spend `0.50`.
    - 004-15: `cloud=2`; host and load lines without a directory part; the registry stops on an
      `sk-or-` value and is then written `-rw-------` with `concurrency: 1`; four `FAILED` copy
      checks (new nonces); R-06 start, estimates and runs (`runs=2` twice); timing `exit=0`,
      223 windows timed (80 and 143), all lines match `LINE_RE`; spend `0.30`.
    - 004-16: the digest of a scratch snapshot (three `./` lines, a symbolic link followed); the
      composite run as in 004-13; the checks with `C` = `87124c0`.
    - 004-17: the two retention lines remove the synthetic `windows/d` and
      `local-data/datasets/wi18-d-ru`; a second run prints `no matches found`.
  - Step 6: `inguard.sidecar --help` lists `--model-dir`, `--host`, `--port` (TASK 003-08
    step 4); `export.py registry --help` and `horizon-files --help` list the flags of TASK 003-08
    step 3; the playground start names equal TASK 003-08 steps 6, 9 and 15, and the playground
    `app/` defines them as pydantic-settings fields.
  - TC-E2E-02: no output line holds the real home path; `DRY_DIR` appears only in shell error
    text and in the `print -r --` guard lines before each `rm`. No file of `DRY_DIR` holds an
    `sk-or-` value. The orchestrator repeated these greps and the port check.
  - F-1 (004-12 step 6 wording): the four environment names are lower-case fields of
    `app/settings.py`, so a case-sensitive `grep -rn` misses `CONFIG_PATH`. Fixed in step 6.
  - F-2 to F-4, no change: the port line of 004-14 step 1 shows the dry run's own sidecar
    stand-in; `grep` of this host is `ugrep` (a missing file gives a warning and exit 2); zsh
    `nomatch` ends a script at the second retention line only when both lines run as one script.
  - Ports 8790, 8792 and 8093 free at the end; `git status --porcelain` empty; no background job.
- **Close**: full regression on `967a7a6` with the ports free: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-12 `done`. AC-9.6 stays open until the CI run of the head after
  the push passes (step 10).
- **AC-9.6**: after the operator's authorization the branch was pushed and draft pull request #5
  opened; CI run 48091170115 of `edd64d3` passed, 17 jobs, all `success`. 004-13 `in-progress`.

## 004-13 — first composite run on stored scores: anchors and screen (main checkout)

- **Run** (the orchestrator as X; research task, no code change, so no code review; `HEAD`
  `ccf8018`):
  - Preconditions: 004-12 `done` and CI run 48091170115 passed; the playground at `4f88868` with
    a clean `status --porcelain --untracked-files=no`; ports 8790, 8792 and 8093 free;
    `$COMPOSITE_DATA_DIR/runs` created.
  - Composite run (step 4): `records=32`, `skipped=0`, `files=22`, `windows=223`, `items=210`,
    `calls=5887`, `variants=10`, `exit=0`.
  - Anchors (AC-2.1, TC-E2E-01): all 17 entries have `computed` equal to `expected`: the six
    thresholds of report section 8.3, the two AND rows of section 8.7 (`or-jev-1.14`, `or-clef`)
    and the five call counts of section 8.1.
  - Screen (AC-1.8, TC-E2E-02): `variant_count` 10, a result for each of the five engines.
    `or-jev-1.14` passes in OR, `or-d1-latest` in AND and OR, `or-clef` in OR; `mlx-d1-2b` and
    `or-clef-flash` fail. Arrays of step 6 in X's `env.sh`: `SCREENED_CONFIG=(or-jev-1.14
    or-d1-latest)`, `SCREENED_CLEF=(or-clef)`, `SCREENED_LOCAL=no`.
  - No record yet (TC-E2E-03): `first_record_epoch` `null`, `spend_usd` 0. Every variant is
    `no-go` because K3 (e1b), K4 and K5b are not measured before R-05 and R-06.
  - Draft commit `e78056a`: the JSON, the report draft (anchors, variant count, screen, AC-1.1
    commit `87124c0`; later sections pending) and one link line in the TASK 003 report. Before
    it, the key, home-path and (d)-id greps of Task 004-16 step 3 printed nothing.
  - AC-8.1 check from the planning commit `5ed1917`: `1 0` for
    `docs/research/wi-18-decision-model-spike.md`, and the added link line.
- **Close**: full regression on `e78056a` with the ports free: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-13 `done`. 004-14 waits for the operator's sidecar (O-1).

## 004-14 — R-05 runs: second suffixes, source `f` (main checkout)

- **Runs** (the orchestrator as X, the operator as O; research task, no code change, so no code
  review; `HEAD` `445f851`):
  - Step 1: `config=2 clef=1 local=no`, no `stop:` line; ports free; `present`.
  - O-1: the operator started the sidecar; `lsof` showed one listener on 127.0.0.1:8093.
  - Step 3 (AC-5.4): `suffix_l1 lang=ru rules=none`, `suffix_l1 lang=en rules=none`;
    `files=4`, `windows=210` (no window above the item count). Datasets, items and sha256:
    - `wi18-e1b-ru`, 43, `05445fa2856bd78bbd50549f5cfe287b061243f8d13b111a6dfb447f9e76c106`;
    - `wi18-e1b-en`, 62, `a28b833dfb91f95ccb0fba90c0d02b2ae2a05ab753908b0bf5c5a67cf3b39399`;
    - `wi18-e2b-ru`, 51, `426a3546668226b7029069f995dddc9a34ca63f3b714838b84dcd2e5832dd407`;
    - `wi18-e2b-en`, 54, `6bc85eb20caa9e52f706ec56b888d333d8eb4d4aac281ed0694b16d2bd789204`.
  - Step 4 (AC-9.2): `DAILY_BUDGET_USD=0.50`; port 8790 listened.
  - Step 5: `estimate_total usd=0.053322` for `or-jev-1.14` and `or-d1-latest`.
  - Step 6: `runs=4`, `exit=0`, no `stop:` line. Every run printed
    `engine=<id>:openrouter_decisions` (TC-E2E-03, AC-5.5: a record without `zdr: true` stops
    the run).
  - Step 7: the process stopped, 8790 free; the Clef start took `DAILY_BUDGET_USD=0.48`.
  - Step 8: `estimate_total usd=0.165125` for `or-clef`; the recorded spend before it was
    0.015449 (`recorded_spend` of `run.py`), the sum 0.180574 below 0.60. `runs=4`, `exit=0`, no
    `stop:` line, every run with `engine=or-clef:openrouter_decisions`. The process stopped, 8790
    free.
  - Steps 9 and 10: skipped, `SCREENED_LOCAL=no`.
  - O-3: the operator stopped the sidecar.
  - Step 12: ports free; `--print-budget` gives 0.44 (the next `DAILY_BUDGET_USD`). The recorded
    spend of this task is 0.057529.
  - O-4 (AC-9.3): the operator stated that no charge exists without a run record; the
    OpenRouter activity shows 0.042 USD for `or-clef` and 0.0153 USD for the other engines.
    `UNRECORDED_USD` stays 0.
- **Close**: full regression on `445f851` after step 12, with the ports free and no run active: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-14 `done`.

## 004-15 — R-06 runs: latency and cost per window on the local host (main checkout)

- **Runs** (the orchestrator as X, the operator as O; research task, no code change, so no code
  review; `HEAD` `3b34328`):
  - Step 1: ports free; `config=2 clef=1 local=no`; `cloud=3`.
  - O-1, host and load (AC-6.1): `26.6.2`, `Mac16,8`, `Apple M4 Pro`; 20:41, load averages 6.47
    4.53 4.76; top: Code Helper (Renderer) 70.3, Comet Helper (Aperitif Renderer) 47.1,
    prl_vm_app 40.7, WindowServer 40.5, Code Helper (Renderer) 38.8.
  - Step 3 (TC-E2E-02): `engines=or-jev-1.14,or-d1-latest,or-clef`, `-rw-------`.
  - Step 4 (TC-E2E-01, AC-6.5, AC-6.6): four `OK` lines against report section 6; `ls` lists
    `wi18-a-en`, `wi18-a-ru`, `wi18-b-en`, `wi18-b-ru` only.
  - O-2: the operator started the sidecar; one listener on 127.0.0.1:8093.
  - Step 6 (AC-9.2): `DAILY_BUDGET_USD=0.44`; port 8790 listened (`registry.composite.yaml`,
    `composite-data`).
  - Step 7: `estimate_total usd=0.097438` for (a) and `0.167330` for (b); the recorded spend
    0.057529 plus 0.264768 is 0.322297, below 0.60.
  - Step 8 (TC-E2E-03, AC-6.2): one engine at a time, `concurrency: 1`. Each of `or-jev-1.14`,
    `or-d1-latest` and `or-clef` printed `runs=2` for `--source a` and for `--source b`, `exit=0`,
    an `engine=<id>:openrouter_decisions` line per run, and no `stop:` line. Load records
    (load averages; the top process):
    - before `or-jev-1.14`, 21:21: 5.53 4.15 3.78; WindowServer 46.3;
    - after `or-jev-1.14` and before `or-d1-latest` (one record), 21:33: 4.36 4.00 3.81;
      corespotlightd 110.2;
    - after `or-d1-latest` and before `or-clef` (one record), 21:47: 4.24 4.50 4.39; node 103.2;
    - after `or-clef`, 22:24: 8.28 3.75 3.16; prl_vm_app 56.7.
  - Step 9: the R-06 process stopped; 8790 free.
  - Step 10 (TC-E2E-04, AC-6.2): the operator stopped Comet; the Parallels VM (`prl_vm_app`)
    kept running by the operator's decision. Load before timing, 22:25: 10.25 6.17 4.18;
    WindowServer 31.6, prl_vm_app 15.5. `timing.py`: (a) `timed=20`, `timed=60`, `files=2`,
    `windows=80`, `exit=0`; (b) `timed=100`, `timed=43`, `files=2`, `windows=143`, `exit=0`;
    223 windows timed, no playground run active. Load after timing, 22:26: 5.71 5.63 4.13;
    prl_vm_app 35.2. The report states these records next to the latency (AC-6.1).
  - Step 11: the orchestrator stopped the sidecar; ports free.
  - Step 12: `--print-budget` gives 0.38. The recorded spend of this task is 0.117020: 0.057529
    in the playground `runs` (R-05), 0.059492 in `composite-data/runs` (R-06, AC-6.8), 0 in
    `local-data/runs`.
  - O-7 (AC-9.3): the OpenRouter activity shows 0.0855 USD for Clef and 0.0311 USD for the other
    engines, 0.1166 in all, not above the recorded 0.117020; no charge without a run record.
    `UNRECORDED_USD` stays 0.
- **Close**: full regression on `3b34328` after step 12, with the ports free and no run active: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-15 `done`.

## 004-16 — Second composite run, weights digest, report and recommendation (main checkout)

- **Runs** (the orchestrator as X, the operator as O; research task, no code change, so no code
  review; `HEAD` `3bec39e` at the run):
  - O-1, weights digest (AC-7.4): revision `3247d0483b11e5da31fa10e7979c23252fbe3580` of
    `LiquidAI/d1-2B-MLX-8bit`; 11 digest lines with relative names; `./model.safetensors` is the
    weight file. The report holds all 11 lines.
  - Step 2: the commands of Task 004-13 steps 2 and 4, unchanged. Printed `records=52`
    (`wi18-spike` 32, `wi18-composite` 20), `skipped=0`, `files=22`, `windows=223`, `items=210`,
    `calls=5887`, `variants=10`, exit 0.
  - TC-E2E-02: the 17 anchors equal those of Task 004-13. The parts computed from stored scores
    (fold and final thresholds, out-of-fold and in-sample rows, (c) `test`, (d), stage shares,
    K1, K2, K3 (e1), screen) equal the first run.
  - Step 3, TC-E2E-01 (AC-1.1), with `C` = `87124c02ecbf12a2d092fa547747321e90653f6c`:
    `first composite code after C` printed; no `before C` line; author time 1796666141, below
    `composite_records.first_record_epoch` 1796749580; the diff of `docs/TASK.md` is empty.
  - TC-E2E-04 (AC-9.7, AC-9.8): the three greps of step 3 printed nothing at step 3 and on the
    final files before the commit; the key search of the staged diff printed nothing.
  - Step 4, TC-E2E-03: the tables of sections 5 to 9 and 11.1 of the report are generated from the
    JSON; the recommendation equals `verdict` `defer` (OR, `or-jev-1.14`; K2 (a) + (b) 11 / 105,
    miss 0.0048, half-width 0.0592; K1, K3, K4, K5 met). No variant reaches `go`.
  - TC-E2E-05 (AC-9.3): the report states `composite_records.spend_usd` 0.117020 plus
    `UNRECORDED_USD` 0, below 0.60.
  - Step 5: commit `57a2410` (`docs(task-004-16): composite report and recommendation`).
- **Close**: regression of `57a2410` with ports 8790, 8792 and 8093 free and no run active: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-16 `done`.

## 004-17 — The operator's decision, WI-18 record, AD-16 status line (main checkout)

- **Decision** (research task, no code change, so no code review):
  - Step 1: the orchestrator gave the operator the verdict of the report (defer), its numbers,
    and the lists of AC-8.3 and AC-8.4, then a detailed reading on the operator's request.
  - Operator's words, 2026-12-08: "defer, локально clef много занимает - не хватит памяти".
  - Step 2: TASK §4 D-17 (the next free D-number); the WI-18 status block "TASK 004 outcome,
    2026-12-08: defer (TASK 004 D-17)"; AD-16 status line "Outcome: defer (TASK 004 D-17,
    2026-12-08)"; the closing line of the report. The report's section 11.3 no longer states a
    local Clef run in TASK 005.
  - TC-E2E-01 (AC-8.6): TASK §4 and WI-18 name defer and D-17.
  - TC-E2E-02 (AC-10.4): the commit touches `docs/backlog/` in the WI-18 record only. The index
    line of `docs/BACKLOG.md` is unchanged, because the status stays `open` (TASK §7).
  - TC-E2E-03 (AC-10.2): the AD-16 status line names TASK 004 and the outcome.
  - Step 3: commit `2c843e6`; the key search of the staged diff printed nothing.
  - O-1, retention (TASK D-8), after the report commit `57a2410`: the operator ran the two `rm -rf`
    lines with the literal work-directory path (on request, in place of `${SPIKE_WORK_DIR:?}`)
    and confirmed ("удалил"). The (d) run records and the (d) score file stay.
- **Close**: regression of `2c843e6` with ports 8790, 8792 and 8093 free and no run active: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-17 `done`.

## 004-18 — Document sweep, AC-10.3 check, PR description (main checkout)

- **Work** (documentation task, no code change, so no code review; D was a developer subagent,
  X the orchestrator):
  - D-1: `eval/.AGENTS.md` checked against `eval/decision-spike/`; fixed the entries of
    `_spike.py` (`default_work_dir`, `is_loopback_http_url`), `export.py horizon-files` (its
    `file=<name> sha256=<digest>` print), `horizon.py` (the per-dataset `dataset=<name>` line, not
    under (d)), `analyze.py` (the `wi18-spike` read is the TASK 003 mode; the composite mode also
    reads `wi18-composite`), `run.py` (no `wi18-spike` statement), and the work-directory line
    (who writes `timing/`, `registry.composite.yaml`, `composite-data/`). X corrected the
    work-directory wording. `python/tests/.AGENTS.md` gained an index of the TASK 004 tests by
    task.
  - TC-E2E-02: `grep -n "1.0" eval/.AGENTS.md` shows the policy version `1.1.0` and the K4 bar
    `k4_cost` (<= 1.0), no budget line of `run.py`; `grep -n "wi18-spike"` shows the TASK 003
    mode and partition, the schema `wi18-spike/1` and the default work-directory name only.
  - D-2: each TASK 004 statement of system-architecture §3.3, security §7.2 and AD-15 has a code
    line, except the R-06 process statements (`DATA_DIR` with the four (a) and (b) datasets only,
    `registry.composite.yaml` at mode `0600`, `--no-compat`), which rest on the operator commands
    of Tasks 004-12 and 004-15. Finding: the security §7.2 bullet on the `run.py` spend sum did
    not match the code. `technology-stack.md` §6.5: no new tool. TC-E2E-03: AD-15 holds the second
    suffix, the cross-fitting rule, the cap 0.60 USD with tag `wi18-composite`, and the R-06
    process in "Two playground processes".
  - Routing (PLAN rules 15 and 16), by the architect: AD-18 modes bullet (`--folds` and
    `--composite` land with Task 004-02); rule 5 (`composite_records` reads every
    `wi18-composite` record); rule 9 (two snapshot names leave K5 unmet; the weights digest covers
    every file of the snapshot directory); security §7.2 (`run.py` sums over every `--runs-dir`,
    reads `tags` and `cost_usd` only, prints numbers only). X checked rules 5 and 9 and the
    `run.py` bullet against `analyze.py` and `run.py`, and narrowed "reads no other field" to the
    two fields.
  - D-3, TC-E2E-01 (AC-10.3): `git diff --exit-code 2124479 HEAD -- package.json
    package-lock.json pyproject.toml CHANGELOG.md ts python/inguard` printed nothing, exit 0.
  - D-4: the PR description holds the outcome with D-17, the plan-level additions with their
    routing, the code-review rulings, a per-task mutant summary (719 rows over 13 code tasks) and
    the CI run ids. The full mutant tables, with the failing test ids as recorded here, exceed the
    65,536-character limit of a GitHub description, so they go into two comments of the pull
    request, which the description names.
  - D-5: commit `b783733`; the key search of the staged diff printed nothing.
- **Close**: regression of `b783733` with ports 8790, 8792 and 8093 free and no run active: TS 701 tests, 700 passed, 1 skipped; pytest 1291 passed, 5 skipped (no lock) and 656 passed (spike file, under the lock); parity 1658 vectors compared, 0 diffs. 004-18 `done`. RTM rows R-01 to R-08 checked; R-09 and R-10 wait for
  the Release Gate.
