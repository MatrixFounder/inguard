# WI-18 Composite of Horizon and a Decision Model: AND and OR Modes (TASK 004)

Status: draft (Task 004-13). This draft holds the result of the first composite run of
`eval/decision-spike/analyze.py`. That run read the stored TASK 003 scores, before any record of
this task existed. Its JSON is [`wi-18-composite-and-or.json`](wi-18-composite-and-or.json). Task
004-16 completes each section marked "Pending" from the second run.

TASK 003 report: [`wi-18-decision-model-spike.md`](wi-18-decision-model-spike.md). This task covers
measurements 1, 2, 5, 7 and 8 of its D-21 list. Measurement 7 is taken on the local host, not on the
VM (gap 2).

## Table of Contents

- [1. Method](#1-method)
- [2. Anchors (AC-2.1)](#2-anchors-ac-21)
- [3. Variant Count (AC-1.6)](#3-variant-count-ac-16)
- [4. Screen (AC-1.8)](#4-screen-ac-18)
- [5. AND per Engine (AC-3.1 to AC-3.5)](#5-and-per-engine-ac-31-to-ac-35)
- [6. OR per Engine (AC-4.1 to AC-4.4)](#6-or-per-engine-ac-41-to-ac-44)
- [7. Second Suffixes (AC-5.1, AC-5.4, AC-5.6, AC-5.7)](#7-second-suffixes-ac-51-ac-54-ac-56-ac-57)
- [8. Latency and Cost (AC-6.1, AC-6.3, AC-6.4, AC-6.9)](#8-latency-and-cost-ac-61-ac-63-ac-64-ac-69)
- [9. Snapshots (AC-7.1 to AC-7.5)](#9-snapshots-ac-71-to-ac-75)
- [10. Spend (AC-9.3)](#10-spend-ac-93)
- [11. Recommendation (AC-8.2 to AC-8.4)](#11-recommendation-ac-82-to-ac-84)

## 1. Method

- The go criterion and the analysis were registered in the AC-1.1 commit `87124c0` (author time
  2026-12-07 20:55:41 +03:00): the fold table
  [`wi-18-composite-folds.json`](wi-18-composite-folds.json), `--folds-out` and the second suffixes.
- The first run record of this task: none yet. `composite_records.first_record_epoch` is `null`, and
  `composite_records.spend_usd` is 0.
- The run printed counts only: `records=32`, `skipped=0`, `files=22`, `windows=223`, `items=210`,
  `calls=5887`, `variants=10`. It exited 0.
- Pending (Task 004-16): the sha256 of the fold table, the fit rule, the threshold table of AD-18
  rule 3, and the bias of TASK D-16 next to the K2 results.

## 2. Anchors (AC-2.1)

Every anchor reproduces the TASK 003 report from the stored scores: `computed` equals `expected` for
all 17. The sources are the thresholds of section 8.3 (four-digit prints), the AND rows of section
8.7 (count / total) and the calls of section 8.1 (answered / unanswered).

| Anchor | Report section | Expected | Computed |
| --- | --- | --- | --- |
| `threshold:or-jev-1.14` | 8.3 | 0.1400 | 0.1400 |
| `threshold:or-d1-latest` | 8.3 | 0.0267 | 0.0267 |
| `threshold:or-clef` | 8.3 | 0.0110 | 0.0110 |
| `threshold:or-clef-flash` | 8.3 | 0.1807 | 0.1807 |
| `threshold:mlx-d1-2b` | 8.3 | 0.3681 | 0.3681 |
| `threshold:horizon` | 8.3 | 0.0557 | 0.0557 |
| `and:or-jev-1.14:fpr_ab` | 8.7 | 34 / 105 | 34 / 105 |
| `and:or-jev-1.14:recall_ab` | 8.7 | 104 / 105 | 104 / 105 |
| `and:or-jev-1.14:recall_c_test` | 8.7 | 44 / 60 | 44 / 60 |
| `and:or-clef:fpr_ab` | 8.7 | 10 / 105 | 10 / 105 |
| `and:or-clef:recall_ab` | 8.7 | 99 / 105 | 99 / 105 |
| `and:or-clef:recall_c_test` | 8.7 | 24 / 60 | 24 / 60 |
| `calls:or-jev-1.14` | 8.1 | 1091 / 4 | 1091 / 4 |
| `calls:or-d1-latest` | 8.1 | 1091 / 4 | 1091 / 4 |
| `calls:or-clef` | 8.1 | 1095 / 0 | 1095 / 0 |
| `calls:or-clef-flash` | 8.1 | 1095 / 0 | 1095 / 0 |
| `calls:mlx-d1-2b` | 8.1 | 1507 / 0 | 1507 / 0 |

## 3. Variant Count (AC-1.6)

There are five engines, each in two modes, AND and OR: 10 variants (`variant_count`). That equals
the limit `MAX_VARIANTS` of 10.

## 4. Screen (AC-1.8)

A variant passes the screen when every K1 and K2 sub-bar is met, or when exactly one is missed by
less than its half-width ("near"). K3 to K5 are outside the screen. An engine passes when at least
one of its variants passes. A cell reads value / limit. K2 (d) window applies to `mlx-d1-2b` only.

| Engine | Mode | K1 | K2 (a)+(b) | K2 (c) `test` | K2 (d) window | Variant passes |
| --- | --- | --- | --- | --- | --- | --- |
| `mlx-d1-2b` | AND | 0.6095 / 0.9405, missed | 0.1048 / 0.1000, missed, near | 0.0000 / 0.0500, met | 0.0024 / 0.0500, met | no |
| `mlx-d1-2b` | OR | 0.7905 / 0.9405, missed | 0.1048 / 0.1000, missed, near | 0.0000 / 0.0500, met | 0.0024 / 0.0500, met | no |
| `or-clef` | AND | 0.9238 / 0.9405, missed, near | 0.1048 / 0.1000, missed, near | 0.0000 / 0.0500, met | — | no |
| `or-clef` | OR | 0.9619 / 0.9405, met | 0.0857 / 0.1000, met | 0.0000 / 0.0500, met | — | yes |
| `or-clef-flash` | AND | 0.7810 / 0.9405, missed | 0.0952 / 0.1000, met | 0.0000 / 0.0500, met | — | no |
| `or-clef-flash` | OR | 0.8571 / 0.9405, missed | 0.1048 / 0.1000, missed, near | 0.0000 / 0.0500, met | — | no |
| `or-d1-latest` | AND | 0.8952 / 0.9405, missed, near | 0.0952 / 0.1000, met | 0.0000 / 0.0500, met | — | yes |
| `or-d1-latest` | OR | 0.9429 / 0.9405, met | 0.1333 / 0.1000, missed, near | 0.0000 / 0.0500, met | — | yes |
| `or-jev-1.14` | AND | 0.9143 / 0.9405, missed, near | 0.1333 / 0.1000, missed, near | 0.0000 / 0.0500, met | — | no |
| `or-jev-1.14` | OR | 0.9524 / 0.9405, met | 0.1048 / 0.1000, missed, near | 0.0000 / 0.0500, met | — | yes |

| Engine | Screen | Modes that pass |
| --- | --- | --- |
| `mlx-d1-2b` | fail | — |
| `or-clef` | pass | OR |
| `or-clef-flash` | fail | — |
| `or-d1-latest` | pass | AND, OR |
| `or-jev-1.14` | pass | OR |

Consequences for the runs of this task:

- R-05, Task 004-14:
  - `or-jev-1.14` and `or-d1-latest` run under the configuration process, `or-clef` under the Clef
    process;
  - `mlx-d1-2b` did not pass, so the local-only process does not start (`SCREENED_LOCAL=no`).
- R-06, Task 004-15: the three engines that passed (`or-jev-1.14`, `or-d1-latest`, `or-clef`).
- `or-clef-flash` and `mlx-d1-2b` take no further runs (UC-1 A2).

Every variant has the status `no-go` at this point, because K3 (e1b), K4 and K5b are not measured
before R-05 and R-06. An unmeasured bar gives `no-go` (AC-1.3). The verdict of this run is not the
result of this task.

## 5. AND per Engine (AC-3.1 to AC-3.5)

Pending (Task 004-16).

## 6. OR per Engine (AC-4.1 to AC-4.4)

Pending (Task 004-16).

## 7. Second Suffixes (AC-5.1, AC-5.4, AC-5.6, AC-5.7)

Pending (Tasks 004-14 and 004-16).

## 8. Latency and Cost (AC-6.1, AC-6.3, AC-6.4, AC-6.9)

Pending (Tasks 004-15 and 004-16).

## 9. Snapshots (AC-7.1 to AC-7.5)

Pending (Task 004-16).

## 10. Spend (AC-9.3)

Pending (Task 004-16). At this run the recorded spend of this task is 0.

## 11. Recommendation (AC-8.2 to AC-8.4)

Pending (Task 004-16).
