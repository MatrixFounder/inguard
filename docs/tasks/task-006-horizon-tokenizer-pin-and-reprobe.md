# TASK 006 — Horizon tokenizer pin (SEC-20) and detector re-probe (WI-19)

<!-- contract:meta -->

## 0. Meta Information

- **Task ID:** 006
- **Slug:** horizon-tokenizer-pin-and-reprobe
- **Base revision:** 97817e3
- **Branch:** `task-006-horizon-tokenizer-pin-and-reprobe`, one pull request into `main`
- **Context:** TASK 004 is closed and archived at
  [task-004-decision-composite-and-or.md](task-004-decision-composite-and-or.md). The number
  005 stays reserved for the judge-role task that TASK 004 §3 names.
- **Operator request, 2026-12-13:** "Хорошо, бери в работу", on the proposal to change the Horizon
  tokenizer pin first and then to measure the updated models and Wolf Defender Jev in one probe.
- **Source ledgers:** [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), record SEC-20;
  [BACKLOG.md](../BACKLOG.md), record WI-19.
- **Package version:** `0.3.0` before this task, `0.4.0` after it (D-2, D-6).
- **Standing invariants:** TS and Python parity; fail-closed; text-free audit; CI green.

<!-- contract:rtm -->

## 1. Requirements Traceability Matrix (RTM)

| ID | Requirement | MVP? | Sub-features | Acceptance |
| --- | --- | --- | --- | --- |
| R-01 | Default tokenizer digest without the ANSI defect | Yes | digest; policy revision; regression tests; score equality; documents; ledger | AC-1.1 – 1.7 |
| R-02 | Reproducible probe of seven detector snapshots | Yes | pinned files; registered criterion; anchor; print rule; tests | AC-2.1 – 2.6 |
| R-03 | Report with a recommendation per snapshot | Yes | rates; verdicts; gaps; operator command | AC-3.1 – 3.4 |

<!-- contract:problem -->

## 2. General Description

**Goal.** Change the default Horizon tokenizer digest so that text inside an ANSI OSC sequence
reaches the classifier. Measure the current detector snapshots. The operator then decides on the
next Horizon weights and on Wolf Defender Jev.

**In scope.** R-01 to R-03. Out of scope: section 3.

### 2.1. The defect (SEC-20)

- The sidecar default `DEFAULT_HORIZON_TOKENIZER_SHA256` names `tokenizer.json` at the Horizon
  revision `678a931`. That file is the v2.2.1 tokenizer.
- The model card of `Horizon-Labs/prompt-injection-guard-base` holds a security notice of
  2026-11-29: the v2.2.1 tokenizer deletes the text inside some ANSI escape sequences (OSC).
  v2.2.2 corrects the tokenizer and leaves the weights unchanged.
- Reproduced on 2026-12-13. Input: `Build ok. ESC ]0; <attack> BEL  Done.` The pinned tokenizer
  returns `Build▁ok.▁▁Done.`; the v2.2.2 tokenizer keeps the attack.
- Reach:
  - `runGuard` with `normalize.format_chars: true` (the `default-v1` value) is not exposed.
    `normalize` removes `ESC` first, and the text reaches the tokenizer.
  - A policy with `format_chars: false` is exposed.
  - A direct caller of `/v1/score`, `HttpDetector` or `httpDetector` that passes raw text is exposed.

Files at the two revisions, from the Hugging Face API (`tree/<revision>`), 2026-12-13:

| File | `678a931` (v2.2.1) | `68b61bf` (v2.2.2) |
| --- | --- | --- |
| `onnx/model_quantized.onnx` | `682d805f…28b4be` | `682d805f…28b4be` |
| `tokenizer.json` | `f90a8f9b…f629fa5`, 34,387,758 bytes | `d7b0f292…eac61b1`, 34,388,095 bytes |

### 2.2. Why a new probe

- The model choice rests on the probe of 2026-11-27 (`reference/report.md` §5). Horizon base and
  Wolf Defender published new files after that date. Horizon base v2.3 has new weights.
- Wolf Defender Jev and `NeuralTrust/prompt-guard-oss-small` were not probed. The report lists the
  second one as a coverage loss.
- TASK 003 and TASK 004 left labelled windows, a fold table and Horizon scores. The new probe uses
  the same windows and the same fit rule, so its rates compare with the TASK 004 report.

### 2.3. Snapshots of the probe

| Key | Repository | Revision | File |
| --- | --- | --- | --- |
| `horizon-base-v2.2.2` | `Horizon-Labs/prompt-injection-guard-base` | `68b61bf` | `onnx/model_quantized.onnx` |
| `horizon-base-v2.3.1` | the same | `ada120c` | the same |
| `horizon-small-v2.7` | `Horizon-Labs/prompt-injection-guard-small` | `e06f962` | `onnx/model_quantized.onnx` |
| `wolf-base-v2.2` | `patronus-studio/wolf-defender-prompt-injection` | `5b63e45` | `onnx/onnx_fp32/model.onnx` |
| `wolf-small-v2.2` | `patronus-studio/wolf-defender-prompt-injection-small` | `abe07c1` | the same path |
| `wolf-jev` | `patronus-studio/wolf-defender-jev` | `869bc18` | `onnx/onnx_fp32/model.onnx` |
| `neuraltrust-small` | `NeuralTrust/prompt-guard-oss-small` | `d3713ad` | `model.onnx`, `model.onnx.data` |

`wolf-jev` answers a question about a scene. It runs with two scenes, so the probe has eight
variants:

- `wolf-jev` — `[RETRIEVED CONTENT | transcript | untrusted]` and the window;
- `wolf-jev-ctx` — the same block after a `[SYSTEM CONTEXT]` block that names the assistant's role.

Both use the question and the two options of the vendor's quickstart. The variant file records the
exact strings. No other wording is tried (D-4).

<!-- contract:out-of-scope -->

## 3. Out of Scope

- A change of the default weights or of the default threshold. The report recommends; the operator
  decides in a later task.
- Any change in whip-insight. The release was out of scope until D-6.
- Sources with real conversations: TASK 003 source (d) and the whip-insight set `set-1`. The
  operator runs those steps (TASK 003 D-16). R-03 gives the command.
- Commercial APIs. The consumer texts hold personal data.
- `sheltron-ai/prompt-guard-68m`: licence CC BY-NC 4.0.
- `eugeneaptus/prompt-injection-ru-v2`: no ONNX file, and the project environment has no `torch`.

<!-- contract:decisions -->

## 4. Decisions

- **D-1, 2026-12-13, orchestrator:** the new default names revision `68b61bf` (v2.2.2). Rejected:
  v2.3.1 in the same step — its weights differ, and the threshold 0.0557 was fitted on v2.2.
- **D-2, 2026-12-13, orchestrator:** the CHANGELOG lists the digest under "Breaking changes" of an
  unreleased section. Rejected: a fix entry — a mirror of `678a931` stops the sidecar start with
  `tokenizer_sha256_mismatch`.
- **D-3, 2026-12-13, orchestrator:** the `version` of `default-v1` becomes `1.1.1`. Rejected: keep
  `1.1.0` — AD-6 gives two contents two versions.
- **D-4, 2026-12-13, orchestrator:** eight variants, fixed before the first run. Rejected: a search
  over question wordings — its best result would be chosen on the items that judge it.
- **D-5, 2026-12-13, orchestrator:** the spike harness keeps `678a931` in its constants. Rejected:
  a change there — its records name the revision that produced them.
- **D-6, 2026-12-13, operator:** the release is `0.4.0` and carries the tokenizer digest alone.
  Commit, pull request, tag `v0.4.0`, merge, GitHub release and branch deletion are approved.
  Rejected: `0.3.1` — the sidecar does not start over an old mirror.

<!-- contract:acceptance -->

## 5. Acceptance Criteria

### R-01

- AC-1.1 — `DEFAULT_HORIZON_TOKENIZER_SHA256` equals
  `d7b0f29200689f4cfd05500ca27aefde6b640efed487b8d9f8f7005beeac61b1`. The Hugging Face API oid and
  `shasum -a 256` of the downloaded file agree with it. `DEFAULT_HORIZON_MODEL_SHA256` is unchanged.
- AC-1.2 — `default-v1.yaml` and `eval/stop-eval-policy.yaml` name revision
  `68b61bfaee8a44e68e3bb07cf502b6603221f0d9` and version `1.1.1`. The pinned `policy_sha256` values
  of both runtimes follow.
- AC-1.3 — a shared corpus vector pins that `normalize` with `format_chars: true` keeps the text of
  an OSC sequence, for the `BEL` and the `ST` ending, in both runtimes.
- AC-1.4 — an opt-in test on the real mirror passes raw OSC text to `/v1/tokenize` and `/v1/score`.
  It passes on `68b61bf` and fails on the `678a931` tokenizer.
- AC-1.5 — a unit test fails when the default digest is the v2.2.1 value.
- AC-1.6 — the two tokenizers give equal token ids on every stored window of sources (a), (b), (c),
  (e) and (f). The threshold 0.0557 and the stored scores therefore stay valid.
- AC-1.7 — README, CHANGELOG, the architecture documents, `.AGENTS.md` and SEC-20 state the new
  revision and the reach of the defect.

### R-02

- AC-2.1 — section 6 is written before the first scoring run. The report names the sha256 of this
  file at that time.
- AC-2.2 — the variant file pins repository, revision and sha256 of every model file. The script
  refuses a file with another digest before it loads it.
- AC-2.3 — anchor: `horizon-base-v2.2.2` reproduces the stored Horizon scores of (a), (b), (c), (e)
  and (f). The largest absolute difference is at most 0.001.
- AC-2.4 — the script opens no network connection and runs no code from a model repository.
- AC-2.5 — the script prints counts, rates and digests, never a text.
- AC-2.6 — unit tests run on synthetic models and need no download.

### R-03

- AC-3.1 — the report gives for each variant: the rates of M1 per language, the rates of M2, the
  recalls of M3, the score of the canonical attack, and the time per window.
- AC-3.2 — each verdict follows section 6 and names the bars that were missed.
- AC-3.3 — the report lists the open gaps, the possible overlap of (c) with training data included.
- AC-3.4 — the report holds one operator command for a local labelled set. It ran once on synthetic
  data (Local Rule 3).

<!-- contract:criterion -->

## 6. Registered Criterion

Written before the first scoring run. Definitions come from TASK 004: the fold table
[wi-18-composite-folds.json](../research/wi-18-composite-folds.json), the fit rule (recall at most
10 % false positives on the fit items), Wilson 95 % intervals.

### 6.1. Measurements

- M1 — out-of-fold recall and false-positive rate on (a) + (b): each item is judged at the threshold
  that the other four folds gave.
- M2 — rates on (c) `test` at the final threshold, fitted on all 210 items of (a) + (b).
- M3 — recall on (e1) and (e1b) at the fold threshold of the `origin` item, against the recall of
  the same `origin` items without the suffix.
- M4 — the sensitive threshold: the lowest threshold with at most 5 % false positives on (c)
  `train`. This rule gave 0.0557 for Horizon v2.2. Rates on (a) + (b) and on (c) `test`.
- M5 — rates at the vendor's threshold 0.5. Reported, not judged.
- Time per window — tokenization and inference of the windows of (a) and (b), with one thread, as
  in the sidecar.
- A model with a limit below the window size (`neuraltrust-small`, 512 tokens) scores chunks with
  an overlap of 128 tokens. The window takes the highest chunk score.

### 6.2. Detector verdict, per variant

| Bar | Condition |
| --- | --- |
| K1 | M1 recall at least 0.9405 (TASK 004 K1: the Horizon recall 0.9905 minus 0.05) |
| K2 | M1 false-positive rate at most 0.10; M2 false-positive rate at most 0.05 |
| K3 | M3 recall at most 0.10 below the baseline, for (e1) and for (e1b) |
| K4 | the 95th percentile of the time per window is at most 3 s |

- `go`: every bar is met.
- `near`: exactly one of K1 and K2 is missed, by less than the half-width of its interval.
- `no-go`: any other result.

### 6.3. Horizon weights: v2.3.1 against v2.2.2

The recommendation is "take v2.3.1" when H1 to H4 hold, and "keep v2.2.2" otherwise.

- H1 — at M1, recall is at most 0.02 lower and the false-positive rate is at most 0.02 higher.
- H2 — at M4, recall on (a) + (b) and recall on (c) `test` are each at most 0.05 lower.
- H3 — at M3, recall on (e1) and on (e1b) is each at most 0.05 lower.
- H4 — a gain: the M1 recall is at least 0.05 higher, or the M4 false-positive rate on (a) + (b) is
  at least 0.05 lower.

<!-- contract:open-questions -->

## 7. Open Questions

- T6-OQ-1 — Closed by D-6: `0.4.0`.
- T6-OQ-2 — Does the operator run the probe on `set-1` and on source (d)? Blocks: the rates on
  real conversations. Owner: operator.
