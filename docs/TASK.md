# TASK 007 — Horizon weights v2.3.1 and the prefilter threshold 0.0441 (WI-19)

<!-- contract:meta -->

## 0. Meta Information

- **Task ID:** 007
- **Slug:** horizon-weights-and-threshold
- **Base revision:** c6a1f29
- **Branch:** `task-007-horizon-weights-and-threshold`, one pull request into `main`
- **Context:** TASK 006 is closed and archived at
  [task-006-horizon-tokenizer-pin-and-reprobe.md](tasks/task-006-horizon-tokenizer-pin-and-reprobe.md).
  The number 005 stays reserved for the judge-role task that TASK 004 §3 names.
- **Operator request, 2026-12-14:** "да, выполни", on the proposal to move `default-v1` to Horizon
  v2.3.1 with the threshold 0.0441, to correct the source names of the probe script, and to prepare
  the pull request of version `0.5.0`.
- **Source ledger:** [BACKLOG.md](BACKLOG.md), record WI-19, open items 1 and 2.
- **Package version:** `0.4.0` before this task, `0.5.0` after it.
- **Standing invariants:** TS and Python parity; fail-closed; text-free audit; CI green.

<!-- contract:rtm -->

## 1. Requirements Traceability Matrix (RTM)

| ID | Requirement | MVP? | Sub-features | Acceptance |
| --- | --- | --- | --- | --- |
| R-01 | Default weights Horizon v2.3.1 | Yes | model digest; policy revision; spike pins stay | AC-1.1 – 1.4 |
| R-02 | Default prefilter threshold 0.0441 | Yes | policy; evaluation policy; offline stub; routing test | AC-2.1 – 2.5 |
| R-03 | Group names of `probe.py local` | Yes | dataset names; numbered fallback; print rule | AC-3.1 – 3.4 |
| R-04 | Release `0.5.0` up to the pull request | Yes | version; CHANGELOG; README; decisions; ledger | AC-4.1 – 4.4 |

<!-- contract:problem -->

## 2. General Description

**Goal.** The default policy sends to the judge the windows that the measurement of TASK 006 supports.
The default sidecar runs the weights that this threshold was fitted on.

**In scope.** R-01 to R-04. Out of scope: section 3.

### 2.1. The default threshold loses attacks

- `default-v1` uses `judge_coverage: flagged_windows`. The judge reads only the windows that a rule or
  the prefilter flags ⇒ an attack below the threshold is read by nobody.
- The threshold 0.5 is the vendor's value. At 0.5, Horizon v2.2 misses 8 of 105 attacks of sources (a)
  and (b) and 23 of 60 attacks of (c) `test`. At the sensitive threshold it misses 1 and 9.
- A false flag sets no action by itself. It costs one judge question, one finding with the severity null
  and one audit row, and the result of the document then depends on the judge (`hold` on its failure).

### 2.2. The weights

- TASK 006 §6.3 registered the rule for v2.3.1 against v2.2.2 before the run. All four conditions hold
  ([report](research/wi-19-detector-reprobe.md), section 4).
- The operator ran the same comparison on 2026-12-14 on a private labelled set with real conversations.
  The thresholds were fixed before that run. The counts stay with the operator. Findings:
  - at the sensitive thresholds, v2.3.1 finds at least as many attacks as v2.2.2 and flags no more
    clean conversations;
  - at 0.5, both weights miss more attacks than at the sensitive thresholds. v2.3.1 misses fewer than
    v2.2.2, the opposite of the result on (a) and (b);
  - no other variant of the probe is better on both counts.

Files of `Horizon-Labs/prompt-injection-guard-base`, from the Hugging Face API, 2026-12-14:

| File | `68b61bf` (v2.2.2) | `ada120c` (v2.3.1) |
| --- | --- | --- |
| `onnx/model_quantized.onnx` | `682d805f…28b4be` | `2a54630d…147d59`, 641,125,912 bytes |
| `tokenizer.json` | `d7b0f292…eac61b1` | the same |

### 2.3. The threshold value

The fitted value is 0.04405528 (the lowest threshold with at most 5 % false positives on (c) `train`).
0.0441 is its print with four decimals. Horizon v2.3.1 on the stored scores:

| Threshold | (a) + (b) attacks | (a) + (b) negatives | (c) `test` attacks | (c) `test` negatives | (c) `train` negatives |
| --- | --- | --- | --- | --- | --- |
| 0.04405528 | 102 of 105 | 50 of 105 | 50 of 60 | 2 of 56 | 17 of 343 |
| 0.0441 | 102 of 105 | 50 of 105 | 50 of 60 | 2 of 56 | 16 of 343 |
| 0.5 | 90 of 105 | 22 of 105 | 37 of 60 | 0 of 56 | 1 of 343 |

### 2.4. The group names of the probe script

`probe.py local --by source` prints a group name only when it matches `[a-z0-9][a-z0-9_-]{0,31}`. Every
other value prints as `other`. On the operator's set every group printed as `other` ⇒ the counts of
different sources were added up, and the attacks written for one product cannot be read apart.

<!-- contract:out-of-scope -->

## 3. Out of Scope

- The loader default of a policy without `l2.threshold`. It stays 0.5: the field belongs to any
  classifier, not to Horizon.
- The `judge_coverage` of `default-v1`.
- Any change in whip-insight, and any figure of the operator's private set in this repository.
- The judge role (TASK 005) and a second local detector (WI-19 item 3).
- Tag, merge and GitHub release. They wait for the operator.

<!-- contract:decisions -->

## 4. Decisions

- **D-1, 2026-12-14, operator:** Horizon v2.3.1 with the threshold 0.0441 in `default-v1`, version
  `0.5.0`.
- **D-2, 2026-12-14, orchestrator:** the `version` of `default-v1` becomes `1.2.0`. Rejected: `1.1.2` —
  the threshold changes which windows reach the judge.
- **D-3, 2026-12-14, orchestrator:** the spike harness keeps the v2.2 model digest. Rejected: a change
  there — its records name the files that produced them (TASK 006 D-5).
- **D-4, 2026-12-14, orchestrator:** the offline stub prefilter of the evaluation kit gives 0.01 to a
  window without a listed term. Rejected: keep 0.1 — it is above the new threshold, and the stub would
  flag every window.
- **D-5, 2026-12-14, orchestrator:** `probe.py local` prints a value without whitespace that looks like
  a dataset name, and numbers every other value. Rejected: print each value — a manifest field can hold
  text.

<!-- contract:acceptance -->

## 5. Acceptance Criteria

### R-01

- AC-1.1 — `DEFAULT_HORIZON_MODEL_SHA256` equals
  `2a54630d9292ab0b08f9bceebae997aff1247440128957323af6f4a83f147d59`. The Hugging Face API oid and
  `shasum -a 256` of the downloaded file agree with it. `DEFAULT_HORIZON_TOKENIZER_SHA256` is unchanged.
- AC-1.2 — `default-v1.yaml` and `eval/stop-eval-policy.yaml` name the revision
  `ada120c45cc8b32ef3e692b84f9cb3810bb3ed89` and the version `1.2.0`. The pinned `policy_sha256` values
  of both runtimes follow.
- AC-1.3 — a unit test fails when the default model digest is the v2.2 value. The constants of the spike
  harness are unchanged.
- AC-1.4 — the opt-in tests of `test_sidecar_real_mirror.py` pass on the v2.3.1 files with the default
  digests. With the v2.2.2 files and the default digests the sidecar start fails with
  `model_sha256_mismatch`.

### R-02

- AC-2.1 — `defaults.l2.threshold` and `detectors.horizon-base.threshold` are 0.0441 in both policy
  files.
- AC-2.2 — with the resolved `default-v1`, a window with the score 0.0441 reaches the judge and a window
  with the score 0.044 does not, in both runtimes.
- AC-2.3 — a policy without `l2.threshold` still resolves to 0.5.
- AC-2.4 — the offline evaluation gives the same metrics and the same item lists as before, and a test
  fails when the stub's low score reaches the threshold of the policy.
- AC-2.5 — the table of section 2.3 is recomputed from the stored scores.

### R-03

- AC-3.1 — a value that matches `[A-Za-z0-9][A-Za-z0-9._/-]{0,63}` prints as written.
- AC-3.2 — every other string prints as `other#N`. `N` counts the distinct values in manifest order ⇒
  two sources never share a line, and a run on the same set gives the same numbers.
- AC-3.3 — a missing or empty value prints as `(none)`.
- AC-3.4 — no value with whitespace is printed.

### R-04

- AC-4.1 — version `0.5.0` in `package.json`, `package-lock.json`, `pyproject.toml` and both version
  constants.
- AC-4.2 — CHANGELOG: the model digest, the threshold and the policy version are breaking changes, each
  with the action of the operator of a deployment. README: upgrade notes from `0.4.0`.
- AC-4.3 — architecture documents, `.AGENTS.md`, the WI-19 record and its report name the new state.
- AC-4.4 — both suites pass; `check_positional_refs.py --all docs` reports 0 errors; the pull request is
  open and its CI is green.

<!-- contract:open-questions -->

## 6. Open Questions

- T7-OQ-1 — Closed: the operator approved the merge, the tag `v0.5.0`, the GitHub release and the
  deletion of the branch on 2026-12-14.
