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
