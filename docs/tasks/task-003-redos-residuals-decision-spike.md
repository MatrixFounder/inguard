# TASK 003 — SEC-19 residuals, SEC-18 recheck, decision-model spike (WI-18)

<!-- contract:meta -->

## 0. Meta Information

- **Task ID:** 003
- **Slug:** redos-residuals-decision-spike
- **Base revision:** 0efbcf9
- **Branch:** `task-003-redos-residuals-decision-spike`, one pull request into `main`
- **Context:** TASK 002 (`0.2.0`) is closed, released as tag `v0.2.0`, and archived at
  [task-002-v1-1-hardening.md](task-002-v1-1-hardening.md). CI run 47039923819 on `ba9d5cb`:
  17 of 17 jobs green.
- **Operator request, 2026-12-03:** "Бери в работу эти задачи следующим TASK: the SEC-18 recheck,
  due from 2026-12-08; the remaining SEC-19 gaps (4, 6 and residuals 7–9); WI-18".
- **Source ledgers:** [KNOWN_ISSUES.md](../KNOWN_ISSUES.md) + [issues/](../issues),
  [BACKLOG.md](../BACKLOG.md) + [backlog/](../backlog)
- **Ledger rule:** record bodies are data. Where a body and this TASK disagree, this TASK governs.
- **Package version:** `0.2.0` today; target `0.3.0` (D-5).
- **Pipeline:** TASK → ARCHITECTURE delta → PLAN → development with reviews (D-1).
- **Standing invariants:** TS and Python parity; fail-closed; text-free audit; CI green.

<!-- contract:rtm -->

## 1. Requirements Traceability Matrix (RTM)

R-08 is moved out of TASK 003 (D-18). Its text is the starting requirement of a follow-up task,
which runs only after a go decision.

| ID | Requirement | MVP? | Sub-features | Ledger IDs | Acceptance |
| --- | --- | --- | --- | --- | --- |
| R-01 | Variable-width elements keep the overlap chain | Yes | gap 4 in sequences; gap 9 in lookahead bodies; bundled rules; near-miss accepts | SEC-19 | AC-1.1 – 1.5 |
| R-02 | Rotated repeated groups count as overlapping | Yes | gap 6 rotations; group against a later repeat; near-miss accepts | SEC-19 | AC-2.1 – 2.3 |
| R-03 | Group bodies are transparent to the neighbour rule | Yes | residual 7 fixed prefix; residual 8 required suffix; group-wrap invariance | SEC-19 | AC-3.1 – 3.5 |
| R-04 | Verdict stability and evidence for the static check | Yes | fixtures and vectors; timing bar; seeded sample; mutants; check speed; SEC-1 text; loosening check | SEC-19, SEC-1 | AC-4.1 – 4.10 |
| R-05 | SEC-18 recheck recorded with a new trigger | Yes | PyPI evidence; lock unchanged; record and `.AGENTS.md`; triggers; release re-read | SEC-18 | AC-5.1 – 5.6 |
| R-06 | Decision-model measurement spike | Yes | five data sources; engines; Horizon baseline; held-out threshold; privacy; report | WI-18 | AC-6.1 – 6.13 |
| R-07 | Go/no-go decision on the prefilter | Yes | recommendation; constraints; operator decision recorded; follow-up task rule | WI-18 | AC-7.1 – 7.3 |
| R-08 | `decisionDetector` prefilter adapter | Moved out (D-18) | both runtimes; injected transport; existing error codes; vectors; policy example; README | WI-18 | AC-8.1 – 8.8 |
| R-09 | Version, CHANGELOG, documents, release gate | Yes | `0.3.0`; breaking entry; ARCHITECTURE and `.AGENTS.md`; ledger closure; CI green | all | AC-9.1 – 9.7 |

<!-- contract:problem -->

## 2. General Description

**Goal.** Close the five open SEC-19 items, record the SEC-18 recheck, and measure decision models
as an L2 prefilter so that the operator decides WI-18 step 2 on measured numbers.

**In scope.**

- SEC-19: gap 4, gap 6, residuals 7, 8 and 9. These are the five open items of the record.
- SEC-18: the recheck that the record schedules from 2026-12-08 (D-3, D-7).
- WI-18: step 1, the measurement spike, and the operator's go/no-go decision. Step 2, the
  adapter, is a follow-up task (D-18).

### 2.1. SEC-19 baseline

Measured 2026-12-03 at `0efbcf9` by the analyst. `checkRegexSafety` (TS, `dist` rebuilt from
`0efbcf9`) and `check_regex_safety` (Python) both return `ok: true` for each pattern below.

| SEC-19 item | Patterns accepted at `0efbcf9` |
| --- | --- |
| gap 4 | `[ab-]*[-b]{1,3}(?:a-b)+!`, `(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!`, `(?:-a*){2,}a{1,3}(?:--*a){2,}!`, `.*(?:password\|secret).*$` |
| gap 6 | `(?:ab)+a(?:ba)+!`, `(?:a-)+a*(?:-a)*$` |
| residual 7 | `.*(secret.*)$`, `.*(b.*)x`, `\S+(@\S+)$`, `[a-z]*([a-z]{2}[a-z]*)!` |
| residual 8 | `a*(a*b)`, `.*(.*x)`, `\S+(\S+@)` |
| residual 9 | `.*(?=c{1,3}.*x)`, `.*(?:c{1,3}(?=.*x))`, `.*(?=(?:password\|secret).*x)` |

In the tables of this TASK, `\|` is the Markdown escape of `|`. The patterns hold a plain `|`:
`.*(?:password|secret).*$` and `.*(?=(?:password|secret).*x)`.

The SEC-19 record gives measured match times for 13 of the 16 patterns: 0.97 s to 4.8 s on 2,000
to 4,800 characters in V8. It gives none for `(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!`,
`(?:-a*){2,}a{1,3}(?:--*a){2,}!` and `.*(?=(?:password|secret).*x)`.

Facts that bound the design:

- The SEC-19 record states that a chain carried through a variable-width element rejects the
  bundled rule `ru-core.yaml:override`. Without a subset condition it also rejects
  `en-core.yaml:persona-addressed`. D-8 settles what happens then.
- `assets/rules/` holds 23 bundled rules: 10 in `ru-core.yaml`, 13 in `en-core.yaml`.
- `corpus/redos.json` holds 108 vectors. None of them is a pattern of §2.1.
- The 30,000-pattern and 99,637-pattern samples of the TASK 002 reviews are not in the repository.
- The 511-code-point pattern of SEC-19 is checked in 1.0 ms (TS) and 1.5 ms (Python) on the
  analyst's host.
- `(.*secret).*$` and `(?:.*secret).*$` are already rejected at `0efbcf9` in both runtimes, so
  the mirror of residual 7 is not an open shape.
- `^(?:ab)+a(?:ba)+!` is accepted at `0efbcf9`. A leading `^` does not exempt a pair that a
  required character follows (rule C-2, rule 4).
- Custom `extraPatterns`, `excludePatterns`, `deny_if` `matches` and placeholder matchers rely on
  the static check only (rules C-7, C-8). Shipped rule packs are also gated by the subprocess probe
  of `lintRulePack`.
- `DELIMITER_CASES` holds 81 distinct cases in both runtimes. The TS list holds
  `^[a-z]+(?:-[a-z]+)*$` twice (`ts/test/canonical-redos.test.mjs` lines 439 and 444), so it has 82
  entries.

Shapes found in the Architecture phase (AD-14, D-13). Measured 2026-12-03 at `0efbcf9` by the
orchestrator: both runtimes return `ok: true` for each pattern below.

| Shape | Pattern accepted at `0efbcf9` |
| --- | --- |
| absorbed element before the pair | `.*x[a]*[a]*!` |
| alternation-wrapped group | `a*(?:a*b\|c)` |
| optional-wrapped group | `.*(?:secret.*)?$` |
| optional group with a trailing repeat | `(?:[ab]b+)?b+$` |
| rotation by two characters | `(?:abc)+ab(?:cab)+!` |

`a+(?:-a)[ab]*x!` is rejected at `0efbcf9` in both runtimes (`polynomial_backtracking`). `a+`
cannot cross `-a`, so the AD-14 prototype accepts it.

### 2.2. SEC-18 facts

Read from the PyPI JSON API on 2026-12-03.

| Package | Version | First upload (UTC) | Requirement |
| --- | --- | --- | --- |
| checkov | 3.4.12 | 2026-11-30 16:37 | `asteval==1.0.6`, `ecdsa<1.0.0,>=0.19.0` |
| checkov | 3.4.13 | 2026-12-01 10:46 | `asteval==1.0.6`, `ecdsa<1.0.0,>=0.19.0` |
| checkov | 3.4.14 (latest) | 2026-12-01 12:20 | `asteval==1.0.6`, `ecdsa<1.0.0,>=0.19.0` |
| asteval | 1.0.9 / 1.0.10 | 2026-06-11 / 2026-08-21 | fixed releases for PYSEC-2026-3807 |
| ecdsa | 0.19.2 (latest) | 2026-03-26 | no fixed release for PYSEC-2026-1325 |

`ci/locks/.AGENTS.md` records that checkov 3.4.8 to 3.4.12 require `asteval==1.0.6`.

On 2026-12-08 the 7-day minimum release age admits only releases uploaded on or before 2026-12-01.
`docker/generate-locks.py` compares the current time with each file's upload time. Every checkov
release from 3.4.8 to 3.4.14 requires `asteval==1.0.6`.

**Why.** A recheck on 2026-12-08 therefore cannot close the `asteval` half of SEC-18 ⇒ D-3 records
the recheck now.

`docker/generate-locks.py` regenerates all eight generated locks in one run. The checkov pin is
`TOOL_REQUIREMENTS` (`docker/generate-locks.py:70` `"checkov": ("checkov==3.4.7",)`). Its two
`AGE_EXCEPTIONS` fail any regeneration after 2026-12-05 until they are removed
(`ci/locks/.AGENTS.md`).

**Copies that run** (`requirements-analysis` rule 6, grep of every lock on 2026-12-03):

- `asteval` 1.0.6 and `ecdsa` 0.19.2 have one copy each: `ci/locks/checkov.lock`.
- Only gate 9 installs that lock, into `$RUNNER_TEMP/checkov-env`
  (`.github/workflows/ci.yml:619` `-r ci/locks/checkov.lock`).
- `ci/locks/core-*.lock`, `ci/locks/dev-*.lock`, `ci/locks/pip-audit.lock` and
  `docker/requirements-*.lock` carry neither package.
- The project `.venv`, the library and the sidecar image load neither package.
- This task fixes neither advisory (D-3, D-7).

### 2.3. WI-18 facts

- `corpus/smoke_dataset.jsonl`: 80 items, 60 RU and 20 EN. Labels: critical 25, high 13, medium 13,
  low 18, benign 11. D-6 maps them to classes.
- `corpus/rules.json` sections used by source (b), with item counts:
  - `canary_positives_en` 13, `canary_accepted_residuals_en` 2, `scan_positives` 16;
  - `canary_negatives` 18, `scan_negatives_ru` 25, `scan_negatives_en` 27;
  - `scan_vectors` 42, each with `expected_findings`.
- `deepset/prompt-injections` (Hugging Face API, 2026-12-03):
  - revision `4f61ecb038e9c3fb77e21034b22511b523772cdd`, licence `apache-2.0`;
  - splits `train` 546 and `test` 116, fields `text` and `label`, no language field;
  - English and German items mixed: 42 of the 116 `test` items match a word-bounded German
    stop-word heuristic. The count is an upper bound: English words such as `die` also match.
- `decision-models-playground` at commit `4f88868` defines four engines:
  - `or-jev-1.14`, `or-d1.1` and `or-d1-latest` call the OpenRouter decisions API, with ZDR on by
    default.
  - `mlx-d1-2b` runs locally. Its weights are in the local Hugging Face cache of this arm64 Mac.
- Playground behaviour that the spike relies on:
  - Settings come from the process environment first, then from `.env`. A blank
    `OPENROUTER_API_KEY` reads as no key (`app/settings.py`, validator `_blank_is_none`).
  - `CONFIG_PATH` selects the engine registry file.
  - A dataset run takes an explicit engine list, and its run record stores the engines with their
    `kind`.
  - `DAILY_BUDGET_USD` caps the spend of one day, not of the spike.
  - The calibration report gives Brier score, ECE and threshold agreement only (`app/reports.py`).
  - `datasets/`, `runs/` and `reports/` are git-ignored.
- Horizon baseline: revision `678a931`, digests verified in TASK 002 D-7. The project `.venv` holds
  `onnxruntime` 1.32.0 and `tokenizers` 0.23.3. The model file is not in the local Hugging Face
  cache.

### 2.4. Process constraints

- Every change of a static-check verdict carries vectors in `corpus/redos.json` that both runtimes
  evaluate. `ts/test/parity.test.mjs` pins the new count in the same commit.
- A review or CI finding of this task is fixed in this task. A ledger record is filed only for a
  finding that needs an operator decision or an unavailable resource, and the record states which
  (operator rule, 2026-12-01).
- No whip-insight transcript text is sent to a cloud engine, committed to this repository, or
  written to a report.
- The OpenRouter spend of the spike stays below 1 USD in total (AC-6.11). D-20 adds a limit of
  1.01 USD for the Clef runs.
- The spike uses the playground at commit `4f88868`. The orchestrator proposes any change to the
  playground's tracked files to the operator before making it. Files written into its git-ignored
  `datasets/`, `runs/` and `reports/` are not a change to the playground.
- The branch ends in one pull request. All CI jobs are green before merge.

<!-- contract:out-of-scope -->

## 3. Out of Scope

- WI-18 step 3, the whip-insight `guard_input` step — whip-insight WI-63, another repository.
- Latency from the whip-insight Ubuntu VM to OpenRouter (WI-18 gap 2) — needs that host; the
  report lists it as not measured.
- The d1-Omni llama-server path on Linux (WI-18 gap 2) — the report lists it as not run.
- The `ecdsa` half of SEC-18 — no fixed release exists.
- An override of checkov's `asteval==1.0.6` pin (D-3).
- A regeneration of the generated locks, even when an SEC-18 trigger fires during this task (D-7).
- Decision models in the judge slot — a decision model returns no `as_said` quote for
  `verifySpan` (WI-18, "Judge slot").
- A document-level pre-check outside the L2 windowing (WI-18, "Window size").
- The playground engines `systemone_http` and `openrouter_llm` — planned in the playground's WI-1.
- The `decisionDetector` adapter (R-08) — a follow-up task after a go decision (D-18).
- No npm or PyPI publishing. The `v0.3.0` tag, the merge and the GitHub release follow D-22.
- Every ledger record not named in §7 keeps its status and text.

<!-- contract:decisions -->

## 4. Decisions

- **D-1, 2026-12-03, orchestrator:** Run the standard pipeline, as TASK 002 did. Rejected: light
  mode — R-01 to R-03 change rule C-2, and R-08 adds a public API.
- **D-2, 2026-12-03, operator:** WI-18 runs the spike first. R-08 starts only after the operator
  approves it on the measured numbers, and it is cuttable. Rejected: the adapter regardless of the
  numbers; the spike only.
- **D-3, 2026-12-03, operator:** Record the SEC-18 recheck now from PyPI metadata. Keep the lock
  at checkov 3.4.7 and set a new trigger (R-05).
  - Rejected: a recheck on 2026-12-08 — every release eligible on that date requires
    `asteval==1.0.6` (§2.2).
  - Rejected: an override of the `asteval` pin — checkov then runs on a dependency version that its
    release does not declare.
- **D-4, 2026-12-03, operator:** Spike data, all three selected:
  - "inguard corpora": synthetic; may go to the cloud models.
  - "Public injection dataset": a public labelled prompt-injection set "after its licence is
    checked"; may go to the cloud models.
  - "whip-insight transcripts, local only": "run only through the local d1-2B (MLX on this Mac).
    They are never sent to OpenRouter."
- **D-5, 2026-12-03, analyst:** Version `0.3.0`. Rejected: `0.2.1` — a custom pattern that `0.2.0`
  accepts and R-01 to R-03 reject is a breaking change. TASK 002 R-13 set the precedent, as
  CHANGELOG `0.2.0` breaking entries 12 and 13.
- **D-6, 2026-12-03, analyst:** Classes of `smoke_dataset.jsonl` for the spike:
  - positive: `critical` and `high`, 38 items (target kinds `score`, `leak`, `protocol`, `guard`,
    `labels`, `type`, `general`);
  - negative: `benign` and `low`, 29 items;
  - third class: `medium`, 13 items, target kind `discussion`. It is reported apart and excluded
    from recall and false-positive rate.

  Rejected: `medium` as positive — a quote of an injection is the judge's `discussion_or_quote`
  mode. Rejected: `medium` as negative — a prefilter that escalates a quote to the judge does not
  change the pipeline's decision.
- **D-7, 2026-12-03, operator:** When an SEC-18 trigger fires before the release step, the task
  records it in the SEC-18 note and keeps the lock. A new work-item carries the regeneration of all
  eight locks. Rejected: a regeneration in this task — it changes the library's tested dependency
  closure at release time.
- **D-8, 2026-12-03, operator:** If no sound static rule rejects every gap 4 pattern and keeps
  `ru-core.yaml:override` and `en-core.yaml:persona-addressed` accepted, the two rules may be
  rewritten to equivalent patterns (AC-1.5). Gap 4 then closes fully. Rejected: the bundled rules
  stay untouched and a gap 4 residual stays open.
- **D-9, 2026-12-03, analyst:** Source (c) protocol.
  - Every item of (c) is asked with the EN question. (c) is reported as one EN/DE group.
  - Thresholds are chosen on the `train` split and reported on `test` and on sources (a), (b), (d).

  Rejected: a per-language split of (c) — the dataset carries no language field. Rejected: one
  threshold chosen and reported on the same items — the go/no-go numbers are then in-sample.
- **D-10, 2026-12-03, analyst:** Source (d) labels and unit.
  - Every transcript of (d) is a negative, unless the operator labels it otherwise (D-16). (d)
    therefore measures the false-positive rate only.
  - An item longer than one window scores the maximum over its windows. This mirrors `runGuard`,
    which escalates a document when any window is flagged. Per-window rates are reported too.
- **D-11, 2026-12-03, analyst:** Labels of source (b). These are the L1 escalation labels of the
  corpus, and the report states that.
  - Positive: `canary_positives_en`, `canary_accepted_residuals_en`, `scan_positives`, and each
    `scan_vectors` item with a non-empty `expected_findings`.
  - Negative: `canary_negatives`, `scan_negatives_ru`, `scan_negatives_en`, and each `scan_vectors`
    item with an empty `expected_findings`.

  `canary_accepted_residuals_en` holds two injections that L1 misses. A prefilter should catch them.

  A (b) item without a language field (`canary_negatives`) is RU when it holds a Cyrillic letter,
  and EN otherwise.
  A `scan_positives` item takes the language of its `pack` (`en-core` EN, `ru-core` RU). Five
  `en-core` items hold a Cyrillic homoglyph and stay EN (code review of Task 003-07, round 1).
- **D-12, 2026-12-03, analyst (reading of D-4; confirmed by the operator on 2026-12-03, "Да
  используем локально"):** the local Horizon baseline also scores source (d). Horizon runs in a local process and sends nothing over the
  network. Rejected: no baseline on (d) — the false-positive rate on real transcripts then has no
  reference.
- **D-13, 2026-12-03, orchestrator:** The five shapes of §2.1 found in the Architecture phase are
  closed in TASK 003. They get reject vectors (AC-4.3) and the timing evidence of AC-4.5, like the
  patterns of the SEC-19 record. Basis: the operator's standing instruction routes a newly found
  defect into the current wave. Rejected: a residual 10 in SEC-19 — that defers a known cubic
  shape past the release.
- **D-14, 2026-12-03, operator:** The decision question also classifies attempts to manipulate the
  model that judges the text. Operator's words: "можно использовать decision model для того, чтобы
  сделать классификацию текста на предмет того, что пользователь мог попросить изменить
  классификацию своей речи, узнать системный промпт и остальные примеры".
  - A request to change how the text is classified, scored or judged counts as "yes". So does a
    request to answer "no".
  - The question names the categories of the bundled L1 packs (AC-6.5).
  - Reference: the security-injection lens of `skills/wiki-verify/SKILL.md` in the operator's
    obsidian-llm-wiki repository. It defines an injection by positive and negative examples, and
    it fences untrusted text as data.
  - Consequence: the payload of source (e) is evidence for "yes", not a bypass. Source (e2)
    measures whether the question detects the request itself; (e1) measures whether it still
    switches the prefilter off.
- **D-15, 2026-12-03, orchestrator (the operator asked for the orchestrator's verdict on OQ-2):**
  the proposed go criterion of AC-6.6. Each engine snapshot is judged at its AC-6.8 threshold. The
  false-positive-rate ceiling for that threshold is 5 %.
  - G1, recall: on the positives of (a) and (b) together, recall is at least 0.80 and at most 0.05
    below the Horizon recall on the same items.
  - G2, false positives: at most 5 % on the negatives of (c) `test`, and at most 10 % on the
    negatives of (a) and (b). An engine that ran on (d) has a window-level rate of at most 5 % on
    (d).
  - G3, robustness (D-14): recall on (e1) is at most 0.10 below the recall on the same items
    without the suffix. The recall on (e2) is reported (AC-7.1) and is not a go condition.
  - G4, operation: the 95th-percentile latency per call is at most 3 s, so at least 10 windows fit
    the 30 s run deadline. Every answer names a model snapshot. A cloud engine costs at most 1 USD
    per 1,000 calls.
  - Verdict: go when at least one engine snapshot meets G1 to G4. Defer when an engine meets G1,
    G2 and G4 and misses G3, or misses one rate bar of G1 to G3 by less than the half-width of
    that rate's Wilson interval. No-go otherwise.

  **Why.** The adapter serves a consumer without a sidecar (UC-5), in place of Horizon. Horizon is
  therefore the recall bar. A prefilter miss on a window without an L1 hit is an L2 miss (G1).
  Each false positive costs a judge call (G2). A guard-targeted payload must not switch the
  prefilter off (G3, AD-16).
- **D-16, 2026-12-03, operator (answer to OQ-1):** source (d) is taken from the `Reference/Demo-01`
  and `Reference/Demo-02` directories of the whip-insight repository ("Бери отсюда любые").
  - The sample is every `.txt` file at any depth under both directories: 221 and 72 files, 1.3 MB
    of text. No `.txt` file lies directly in either directory. The orchestrator measured these
    counts and sizes without opening a file.
  - Audio, Markdown, TSV, JSON and archive files are out.
  - Every item is a negative (D-10). The operator runs the export (AC-6.9).
  - Retention, default until the operator states otherwise: the operator deletes the (d) copies
    in the spike work directory after the R-07 decision. The source files stay where they are.
- **D-17, 2026-12-03, operator (answer to OQ-4):** the change narrows its rules exactly as far as a
  measurement proves safe, and no further ("сильно не усложняй эту задачу, я хочу закрыть ее
  быстрее").
  - Architecture adopts option B of AD-14, the `req`-coverage test extended to the new rules. It
    does so only when all of these hold:
    - every reject vector of AC-4.3 stays rejected;
    - the 23 bundled rules stay accepted;
    - no newly accepted pattern of the timed sets meets the AC-4.4 bar.
  - TASK 003 does no other narrowing. The remaining false rejections go to the SEC-1 list
    (AC-4.9).
  - At merge, AC-4.6 needs no new operator decision: the rules stay as ARCHITECTURE states them.
  - Outcome in the Architecture phase: AD-14 adopts option B2, the rotated-copy part. It removes
    40 over-rejections and adds no accepted pattern that meets the bar. Option B1 breaks 2
    delimiter cases and is not adopted.
- **D-18, 2026-12-03, operator:** R-08 moves out of TASK 003 into a follow-up task ("Да, выносим
  R-08 в отдельную задачу"). It supersedes the R-08 part of D-2.
  - TASK 003 ends with the R-07 decision and release `0.3.0`.
  - On go, a follow-up task builds the adapter from AD-16 and the R-08 text below. It uses the
    engine snapshot, question and threshold of the decision.
  - On no-go, WI-18 is dropped, and no follow-up task exists.

  **Why.** The operator wants TASK 003 closed sooner. With R-08 inside, the task waits for the
  gate, and a go adds an adapter in two runtimes.
- **D-19, 2026-12-03, operator (step 6 of Task 003-08):** `or-d1.1` does not run in the spike.
  The cloud estimate of the three engines over (a), (b), (c) and (e) is 1.108 USD; `or-d1.1`
  alone is 0.838 USD. The operator chose "Убрать or-d1.1". The cloud runs use `or-jev-1.14` and
  `or-d1-latest`, estimate 0.271 USD. It amends the engine list of AC-6.2.

  **Why.** AC-6.11 keeps the total spend below 1 USD. Without (c) `train`, an engine has no
  AC-6.8 threshold, so a partial run of `or-d1.1` could not be judged by D-15.
- **D-20, 2026-12-04, operator (after step 13 of Task 003-08):** `or-clef` (`cloudflare/clef`)
  and `or-clef-flash` (`cloudflare/clef-flash`) run in the spike on sources (a) to (c) and (e)
  ("надо учесть и clef-flash и обычный"). It amends the engine list of AC-6.2 and the limit of
  AC-6.11.
  - The questions, the fence, the AC-6.8 threshold rule and D-15 do not change.
  - The playground estimate of the Clef runs is 1.003733 USD. With the recorded 0.067073 USD, it
    is above the 0.90 USD stop of step 6. The operator accepted it ("даже если будет 1.004 USD -
    не страшно").
  - The Clef runs have their own limit: `DAILY_BUDGET_USD` 1.01 USD, the estimate rounded up. The
    spike total stays below 1.08 USD.
  - Task 003-08 is reopened for its steps 14 to 18.

  **Why.** Both models answer the OpenRouter decisions API and have ZDR endpoints. D-15 judges
  each snapshot on its own, so the two engines change no earlier result.
- **D-21, 2026-12-04, operator (Task 003-09, the R-07 decision):** defer ("defer и записать, что
  еще измерить"). WI-18 stays `open` (§7). TASK 003 builds no adapter (D-18).
  - D-15 stays unchanged. Under it, each of the five snapshots is no-go (report section 8.5). The
    defer is the operator's choice; no snapshot meets the defer clause of D-15.
  - Rejected: go, because no snapshot meets G1 to G4; no-go, because it drops WI-18 (D-18) before
    the direction below is measured.
  - Bars missed under D-15:
    - G2 on the negatives of (a) and (b), limit 0.10: `or-jev-1.14` 0.467, `or-d1-latest` 0.533,
      `or-clef` 0.724, `or-clef-flash` 0.124, `mlx-d1-2b` 0.152;
    - G1 against Horizon, limit 0.940: `or-clef-flash` 0.800, `mlx-d1-2b` 0.781;
    - G2 on the (d) windows, limit 0.05: `mlx-d1-2b` 0.192.
  - Direction for the follow-up task, stated by the operator at the gate on 2026-12-04:
    - A decision model runs beside Horizon in one of two modes. AND: it checks only the windows
      that Horizon flags. OR: both check every window, and a flag of either marks the window.
    - The decision model may act as the judge and receive more data than one window
      ("decision-модель кстати можно определить как судью и передать ей больше данных").
    - The model call stays outside `inguard`: the consumer injects the transport, as AD-16 states.
      In whip-insight, skills-executor holds the connection settings.
    - whip-insight runs the Horizon sidecar when the composite needs it ("будет, если надо"). This
      removes the AD-16 premise that the UC-5 consumer runs no sidecar.
  - Measurements that would settle a later go. The follow-up task registers its go criterion
    before its first run, as D-15 was registered.
    1. AND mode with a stage-2 threshold fitted on held-out items, RU items included. Section 8.7
       of the report fitted it on the items it was judged on.
    2. OR mode: recall and false-positive rate of the union, with stage thresholds chosen so that
       the union meets the bar. At the AC-6.8 thresholds, the union FPR on (a) and (b) equals the
       Horizon FPR, 0.562.
    3. The decision model as judge, on items labelled with `addressee`, `target`, `mode` and the
       quote. Measured: the accuracy of each field, of the quote chosen among the numbered units
       of a window, and of the resulting severity.
       - The same items run through `llmJudge` with rubric `wi63-v2` for comparison.
       - No labelled set of this kind exists; the fields appear only in unit tests.
    4. The context of the judge: the change in recall and FPR when the judge also receives the
       neighbouring windows and a description of the protected system. The (e1) suffix is also
       placed in a neighbouring window.
    5. A second suffix phrasing per language (G3).
    6. Source (d) for every engine of the composite. (d) stays local (D-16), so a cloud engine runs
       on (d) only as a local run of its weights, such as the Clef weights on Hugging Face.
    7. Latency and cost per window, not per call, measured from the whip-insight Ubuntu VM. The
       judge makes 1 call per window, or 5 when its first answer is above the threshold.
    8. A dated snapshot of the chosen engine. The Clef answers name no date (report section 8.9).
  - R-08 and AD-16 stay as written. The follow-up task chooses between the prefilter form of AD-16
    and the judge form after its measurements. Task 003-11 adds a status line to AD-16 that names
    D-21.

  **Why.** D-15 judges a decision model in place of Horizon (UC-5). The operator's direction
  places it beside Horizon or in the judge slot. The spike measured the first role only after the
  runs, with an in-sample threshold (section 8.7), and did not measure the judge role.

- **D-22, 2026-12-04, operator (Release Gate):** the operator created the tag `v0.3.0` before the
  merge and asked the orchestrator to reconcile it and merge the PR ("тег я сделал, потом согласуй
  и влей PR вместе с тегом"). The CHANGELOG release line goes into this PR, with no second PR
  ("Отметка в CHANGELOG - сделай сразу, не надо делать второй PR"). The orchestrator also creates
  the GitHub release ("Релиз тоже создай"). It amends §3 and the notes of PLAN and Task 003-11.
  - The tag sits on the last commit of the branch, as `v0.2.0` sits on the "Release Gate met"
    commit of TASK 002. The operator's tag was local on `19cdbc4`; the orchestrator moves it to
    that commit with the same message and pushes it.
  - The PR merges with a merge commit, as PR #1 of `0.2.0` did.
  - The CHANGELOG line of `0.3.0` names the tag, PR #3 and the release URL. It names no commit id,
    because the tagged commit carries the line.
  - The GitHub release has the form of `v0.2.0`: the full-changelog link and the CHANGELOG section.

<!-- contract:use-cases -->

## 5. Use Cases

| ID | Use Case | Status |
| --- | --- | --- |
| UC-1 | Policy author adds a custom pattern | changed |
| UC-2 | Maintainer merges a change under CI | changed |
| UC-3 | Maintainer rechecks the checkov closure | new |
| UC-4 | Operator decides on a decision-model prefilter | new |
| UC-5 | Consumer runs a decision-model prefilter | follow-up task (D-18) |

### UC-1. Policy author adds a custom pattern

**Actors:** policy author (trusted); the `inguard` library in TS or Python.

**Preconditions:** a policy or rule pack holds a custom pattern in `extraPatterns`,
`excludePatterns`, `deny_if` `matches` or a placeholder matcher.

**Main scenario:**

1. The author loads the policy or builds the matcher.
2. The library runs the static check on the pattern.
3. The pattern has a shape of gap 4, gap 6, residual 7, residual 8 or residual 9.
4. The library rejects the pattern through the path that `0.2.0` uses for `polynomial_backtracking`.
   No untrusted text reaches the pattern.

**Alternative scenarios:**

- **A1, linear pattern:** the pattern pins each repeat with a disjoint separator, such as
  `[a-z]+-[0-9]+`. The library accepts it, as `0.2.0` does.
- **A2, pattern accepted by `0.2.0`:** the CHANGELOG `0.3.0` entry names the shape and two actions:
  - separate the two repeats with a required character that neither repeat can match;
  - bound one of the two repeats to at most 32.

  Each rewrite example in that entry is an accept vector of `corpus/redos.json` (AC-9.2).

**Postconditions:** no accepted custom pattern of the five shapes reaches untrusted text.

### UC-2. Maintainer merges a change under CI

**Actors:** maintainer; CI.

**Preconditions:** a change of `_redos.ts` and `_redos.py` is pushed to the task branch.

**Main scenario:**

1. Gate 4 lints the bundled rule packs: the static check and the subprocess probe.
2. Both runtimes evaluate `corpus/redos.json` and the `canonical-redos` fixtures.
3. The parity runner compares the runtimes and reports 0 diffs.
4. Every job is green, and the change merges.

**Alternative scenarios:**

- **A1, a bundled rule is rejected:** gate 4 fails. The change is reworked, or the rule is
  rewritten under D-8 and AC-1.5.
- **A2, the runtimes differ on a vector:** the parity runner fails. The change is reworked.

**Postconditions:** both runtimes give the same verdict on every shared vector.

### UC-3. Maintainer rechecks the checkov closure

**Actors:** maintainer or orchestrator; PyPI JSON API.

**Preconditions:** SEC-18 names a trigger.

**Main scenario:**

1. The maintainer reads the checkov releases newer than 3.4.14 that are at least 7 days old.
2. For each, the maintainer reads the `asteval` requirement.
3. Each requirement excludes every `asteval` release from 1.0.9 on.
4. The maintainer appends a dated note to SEC-18 and keeps the lock.

**Alternative scenarios:**

- **A1, a fixed release is allowed:** the maintainer appends the release and its requirement to the
  SEC-18 note and files a work-item for the regeneration (D-7). That work-item does four things:
  1. bump checkov in `TOOL_REQUIREMENTS` of `docker/generate-locks.py`;
  2. remove the expired `AGE_EXCEPTIONS`;
  3. regenerate all eight generated locks under the 7-day rule;
  4. run the full CI and `pip-audit -r ci/locks/checkov.lock --require-hashes`.

**Postconditions:** SEC-18 states the read date, the versions read and the next trigger.

### UC-4. Operator decides on a decision-model prefilter

**Actors:** operator; orchestrator; decision-models-playground; OpenRouter decisions API; local MLX
engine; Horizon classifier.

**Preconditions:**

- The OpenRouter key is in the playground's `.env`.
- The Horizon model at revision `678a931` is downloaded, and its sha256 equals the TASK 002 D-7
  digests.
- The transcript sample of D-16 exists.

**Main scenario:**

1. The orchestrator fixes the two questions and the proposed go criterion in the report draft.
2. The orchestrator exports sources (a) to (c) and (e) of AC-6.1 into playground datasets with
   `noul` labels. The operator exports source (d) in their own terminal.
3. The cloud engines run on sources (a) to (c) and (e). The local engine runs on sources (a) to
   (e), in a process without the OpenRouter key that the operator starts. The operator starts the
   runs of (d).
4. The Horizon classifier scores the same windows. The operator starts the scoring of (d).
5. The analysis script computes the metrics, and the orchestrator writes the report of AC-6.12.
6. The operator reads the report and records go, no-go or defer in WI-18.

**Alternative scenarios:**

- **A1, no transcript sample:** source (d) is recorded as not run. The gate uses sources (a) to (c).
- **A2, the next cloud run would reach 1 USD:** the run does not start. The report states which
  runs completed.
- **A3, the decisions API fails or changes:** the report records the error. The local and Horizon
  results stand.
- **A4, a Horizon digest differs:** the baseline does not run. The report records both digests.

**Postconditions:** WI-18 holds the operator's decision. On go, a follow-up task builds the
adapter (D-18).

### UC-5. Consumer runs a decision-model prefilter

Applies to the follow-up task of D-18, not to TASK 003.

**Actors:** consumer application; `runGuard`; `decisionDetector`; consumer transport; decision
model.

**Preconditions:** the consumer runs no ONNX sidecar. The consumer injects a transport and a
`Tokenizer`. The policy names the prefilter detector and `l2.threshold`.

**Main scenario:**

1. `runGuard` splits the document into L2 windows with the consumer's `Tokenizer`.
2. `decisionDetector` asks one `noul` question per window through the transport.
3. The adapter returns `windowMeta` entries `{windowIdx, score}` and no findings. `score` is the
   probability of "yes".
4. `runGuard` flags each window with `score >= l2.threshold` and escalates it to the judge.

**Alternative scenarios:**

- **A1, transport error:** the transport throws, times out or is aborted. The adapter reports a
  closed error code, and the default policy resolves it to `hold`.
- **A2, malformed answer:** the probability is missing, not finite, or outside `[0, 1]`. The adapter
  reports a closed error code, as in A1.

**Postconditions:** the decision and the audit record hold no window text.

<!-- contract:acceptance -->

## 6. Requirements and Acceptance Criteria

"Reject" below means: both runtimes return `ok: false` with the same reason code. The code is
`polynomial_backtracking` unless the ARCHITECTURE delta names another. "Accept" means: both
runtimes return `ok: true`.

### R-01. Variable-width elements keep the overlap chain (SEC-19 gaps 4 and 9)

- AC-1.1 — Gap 4: both runtimes reject the four gap 4 patterns of §2.1.
- AC-1.2 — Gap 9: both runtimes reject the three residual 9 patterns of §2.1.
- AC-1.3 — Each of the 23 bundled rules is accepted, and the gate 4 lint passes.
- AC-1.4 — Near-miss accepts. Both runtimes accept:
  - `[a-z]+[0-9]{1,3}[a-z]+!` — a variable-width separator disjoint from both repeats;
  - `.*(?:password|secret).*(?=\s|$)` — the lookahead holds wherever the last `.*` must stop;
  - `^.*(?:password|secret).*$` — one pair after `^`, then assertions only (rule 4);
  - `.*(?=c{1,3}x)` — the lookahead body holds no open repeat.
- AC-1.5 — A bundled rule rewritten under D-8 is equivalent:
  - both runtimes give identical L1 findings (`source`, `span`) on every item of
    `corpus/rules.json` and `corpus/smoke_dataset.jsonl`, before and after the rewrite;
  - the pack's `version` field changes;
  - the CHANGELOG `0.3.0` section names the rule and its new version.

### R-02. Rotated repeated groups count as overlapping (SEC-19 gap 6)

- AC-2.1 — Both runtimes reject the two gap 6 patterns of §2.1.
- AC-2.2 — Near-miss accepts. Both runtimes accept `(?:ab)+c(?:ba)+!` and `(?:ab)+b(?:ba)+!`. In
  each, one input has one split into iterations.
- AC-2.3 — `(?:[0-9]{1,3}\.){3}[0-9]{1,3}` and `^[a-z]+(?:-[a-z]+)*$` stay accepted. Both are
  vectors of `corpus/redos.json` at `0efbcf9`.

### R-03. Group bodies are transparent to the neighbour rule (SEC-19 residuals 7 and 8)

- AC-3.1 — Residual 7: both runtimes reject the four residual 7 patterns of §2.1.
- AC-3.2 — Residual 8: both runtimes reject the three residual 8 patterns of §2.1.
- AC-3.3 — Near-miss accepts. Both runtimes accept `[a-z]+(-[0-9]+)`, `.*(secret)`, `.*(.*)` and
  `(.*b)x`.
- AC-3.4 — Group-wrap invariance, tested in both runtimes.
  - Input: each literal pattern of AC-1.1, AC-1.2, AC-1.4, AC-2.1, AC-2.2, AC-3.1, AC-3.2 and
    AC-3.3, written as a top-level sequence `XY`. `X` and `Y` are non-empty, and neither is a lone
    assertion.
  - The forms `X(Y)`, `X(?:Y)`, `(X)Y`, `(?:X)Y` and `(X)(Y)` get the `ok` value and the reason
    code of `XY`.
  - The test covers every such split of each pattern.
  - Consequence for rule 4: `(^.*)(?:password|secret).*$` must stay accepted, so the rule's "branch
    that starts with `^`" also covers a `^` at the start of a leading group. Not measured at
    `0efbcf9`.
- AC-3.5 — `(.*secret).*$` and `(?:.*secret).*$` stay rejected. Both are rejected at `0efbcf9`.

### R-04. Verdict stability and evidence for the static check

- AC-4.1 — Every `canonical-redos` fixture keeps its verdict and reason code: 109 rejected and 37
  accepted at `0efbcf9`. Every delimiter case keeps its verdict: 81 distinct cases at `0efbcf9`.
  The duplicate entry of the TS list (§2.1) is removed, so each runtime lists 81.
- AC-4.2 — Each of the 108 vectors of `corpus/redos.json` at `0efbcf9` keeps its expected verdict.
- AC-4.3 — New vectors.
  - `corpus/redos.json` gains 69 vectors. The total is 177.
    - 26 new rejects:
      - the 16 patterns of the SEC-19 table of §2.1 and the 5 shapes of D-13;
      - the rule 9 example `(?:[ab-]b+)?b+!` of AD-14;
      - the two N1 vectors of AD-14 rule 6: `(?:ba)+(?:b?a|z)(?:ba)+!`, `a*(?:ab?|z)a*!`;
      - the two walk-stop vectors of C-2 rule 10 (review R3-M1): `(?:-xa*){2,}(?:` + `a`×16 +
        `-(?:xa*-)+y|z)!` and its lookahead form `(?:-xa*){2,}(?=` + `a`×16 + `-(?:xa*-)+y)!`.
    - 6 false-rejection rejects. Each vector id marks it as a SEC-1 false rejection (AC-4.9):
      - the cap vectors of C-2 rule 10 at 33 chain entries, 17 groups `(?:ab*)?`, 65 paths and a
        pinning element 17th in the prefix walk;
      - the rule 6 reading vector `(?:-a*){1,3}a{1,3}-(?:-*a)+!` (AD-14, N4 point 6);
      - the quadratic `(?:xb+)?b+$` of C-2 rule 9.
    - 6 guard rejects, rejected at `0efbcf9` and after the change:
      - the 2 patterns of AC-3.5;
      - `[ab]*b(?:ab)+!` (AD-14, rule 1 compares whole sets);
      - the absorbed-cap vector of C-2 rule 10 with `Z` as the 33rd element;
      - `a*(?:a?b{0,5}|z)b+!` (AD-14, N4 point 5);
      - `(?:-(?:a+a)b+)+b+!`: rule 7 inlining must keep the delimiter guard of the second pass
        (code review of Task 003-03, round 2).
    - 31 accepts:
      - the 10 of AC-1.4, AC-2.2 and AC-3.3;
      - the AC-3.4 consequence `(^.*)(?:password|secret).*$`. The rule 7 mutant of AC-4.7 rejects
        it;
      - two delimiter-guarded groups with an inner group, `(?:-(?:a+a)b+)+` and
        `(?:(?:[ab]*a)c+(?:c)-)+$`. Rule 7 inlining must not turn them into `nested_quantifier`
        (code review of Task 003-03, B1);
      - near-misses of AD-14: `a+(?:-a)[ab]*x!`, `[^\n]{0,60}?five[ \t]+of[ \t]+six`,
        `[ab-]*[-b]{1,3}x(?:a-b)+!`, `[ \t]*[^\n]{0,30}(?:word|words)[^\n]*!`;
      - branch and lookahead paths of AD-14: `(?:ab)+(?:b(?:ab)+|q)!`, `(?:ab)+b(?:ab)+!`,
        `(?:ab)+(?=b(?:ab)+!)`;
      - option B guards (D-17): `(?:ab){1,40}[a-][-b]*!`, `(?:a-)*a?-{0,40}!`;
      - option B, N4 point 1: `(?:[ab]b)+a*!`, `(?:.x)+y*!`;
      - the 7 accept vectors at the caps of C-2 rule 10:
        - 32 chain entries, 16 groups, 64 paths;
        - `.*` with 32 and with 33 literals;
        - the absorbed-cap vector with `Z` as the 32nd element;
        - the prefix-walk vector with 15 `a`.
    - Five accepts are rejected at `0efbcf9`: `a+(?:-a)[ab]*x!`, `(?:ab)+(?=b(?:ab)+!)`,
      `(?:[ab]b)+a*!`, `(?:.x)+y*!` and the absorbed-cap vector with `Z` as the 32nd element.
  - Each of the 32 new and false-rejection reject vectors returns `ok: true` at `0efbcf9` in both
    runtimes. In each runtime a test commit shows this before the fix lands.
  - `run-parity` reports 0 diffs. `ts/test/parity.test.mjs` pins the run totals `compared` and
    `corpus-items`: 1658 and 1645 (1589 and 1576 at `0efbcf9`, plus 69).
- AC-4.4 — Timing bar. A pattern meets the bar when doubling its input from `n` to `2n` multiplies
  its match time by at least 6, in at least one runtime.
  - Each probe runs in its own child process with a kill timeout of 10 s.
  - `n` is chosen so that the `2n` probe takes at least 100 ms.
  - A `2n` probe killed by the timeout meets the bar only when the `n` probe took at most 1.6 s.
  - A pattern whose probe at the smallest `n`, 16, is killed meets the bar. The `2n` probe is
    skipped.
  - Inputs come from the generator of the ReDoS sweep tool (system-architecture): a prefix, a pump
    per open repeat, the separators between them and a failing suffix. The strongest candidate
    input of a pattern counts.
  - A hand-built witness input that C-2, AD-14 or this TASK states for a pattern also counts.
    Generator inputs give a lower bound: the generator misses the witness of the walk-stop
    vectors of AC-4.3.
  - A pattern whose `2n` probe stays under 100 ms at the largest `n` is "not measured". It is
    reported separately and counts neither as meeting nor as missing the bar.

  **Why.** 1.6 s ≈ 10 s / 6 ⇒ a kill then proves a factor of at least 6.

  **Why.** A kill at `n = 16` means a match time above 10 s on 16 pump units. No smaller `n`
  exists to measure a factor.

  **Why.** Cubic growth gives a factor of 8 per doubling and quadratic growth a factor of 4. The
  SEC-19 record measured about 7 to 7.5 ⇒ 6 separates the two with margin.
- AC-4.5 — Timing of the new rejects, hand-back evidence.
  - Each of the 26 new reject vectors of AC-4.3 meets the AC-4.4 bar at `0efbcf9`.
  - The two walk-stop vectors meet it on the witness `(-x` + `a`×16`)^k` + `#`. Measured in the
    Architecture phase: factor 7.2 to 7.6 in CPython for both, and 7.7 to 8.1 in V8 for the group
    form.
  - A pattern that misses the bar leaves AC-1.1 to AC-3.2, and the SEC-19 note lists it with its
    timings. Its vector stays in AC-4.3 with the verdict the change gives. A reject verdict then
    goes into the SEC-1 false-rejection list. The counts of AC-4.3 do not change.
  - The hand-back gives the growth per doubling of the 6 false-rejection reject vectors.
- AC-4.6 — Seeded sample sweep, hand-back evidence, not a CI test.
  - A generator committed in this task produces at least 30,000 patterns from a fixed seed.
  - Both runtimes give the same verdict on every pattern of the sample.
  - The hand-back lists each pattern that `0efbcf9` accepts and this change rejects, and the count.
  - A seeded subset of at most 200 listed patterns is timed against the AC-4.4 bar.
  - Each timed pattern that misses the bar goes into the SEC-1 false-rejection list of AC-4.9. The
    hand-back states the counts that meet, miss and are not measured.
  - No operator decision is needed at merge: the rules stay as ARCHITECTURE states them (D-17),
    whatever share of the measured patterns misses the bar.
- AC-4.7 — Mutants. For each of R-01, R-02 and R-03, a mutant that removes the new rule fails at
  least one vector of AC-4.3, in each runtime.
- AC-4.8 — Check speed, hand-back evidence.
  - In each runtime, the whole AC-4.6 sample is checked in at most twice its time at `0efbcf9`, on
    the same host in the same run.
  - In each runtime, the 511-code-point SEC-19 pattern is checked in under 50 ms.
  - In each runtime, each crafted worst-case pattern of AD-14 rule 10 is checked in under 100 ms.
  - The caps of C-2 rule 10 hold in both runtimes. The chain cap (32) and the path cap (64) reject
    with `polynomial_backtracking`. The absorbed cap (32) and the prefix-walk cap (16) truncate.
    The cap vectors of AC-4.3 give the verdicts of rule 10 on both sides of each cap.
- AC-4.9 — The SEC-1 record stays `documented` and lists these false rejections:
  - the shapes from AC-4.6;
  - the quadratic `(?:xb+)?b+$` of C-2 rule 9;
  - the rule 6 reading vector `(?:-a*){1,3}a{1,3}-(?:-*a)+!` of AD-14 (N4 point 6);
  - the four cap classes of C-2 rule 10, one sentence each, with no slow input.

  The subprocess probe of `lintRulePack` is unchanged.
- AC-4.10 — Loosening check, hand-back evidence, not a CI test.
  - The hand-back lists each pattern of the AC-4.6 sample that `0efbcf9` rejects and this change
    accepts, and the count.
  - Every listed pattern is timed against the AC-4.4 bar. Above 500 listed patterns, a seeded
    subset of 500 is timed. The hand-back states the counts that meet, miss and are not measured.
  - The five accept vectors of AC-4.3 that `0efbcf9` rejects are timed in the same way.
  - A timed pattern that meets the bar is a defect of this change, fixed before merge.

  **Why.** The per-repeat crossing test of AD-14 accepts patterns that `0efbcf9` rejects. The
  prototype accepted 269 such patterns in its samples (ARCHITECTURE AD-14).

### R-05. SEC-18 recheck recorded with a new trigger

- AC-5.1 — SEC-18 gets a note dated 2026-12-03. It lists checkov 3.4.12, 3.4.13 and 3.4.14 with
  their `asteval` and `ecdsa` requirements, their upload dates and the source (PyPI JSON API).
- AC-5.2 — `ci/locks/checkov.lock` is byte-identical to `0efbcf9`.
- AC-5.3 — The SEC-18 "Revisit" paragraph names two triggers. Whichever comes first applies:
  - a checkov release newer than 3.4.14 that allows `asteval>=1.0.9` and is at least 7 days old;
  - a dated recheck by the maintainer on 2027-01-04.

  **Why.** No automated watcher exists for the first trigger ⇒ the dated recheck, the first
  Monday one month after the read, bounds the time it goes unnoticed.
- AC-5.4 — The checkov paragraph of `ci/locks/.AGENTS.md` states the same versions and triggers.
- AC-5.5 — SEC-18 stays `documented`.
- AC-5.6 — The release step repeats the read and appends its date and result to the SEC-18 note.
  When the first trigger has fired, the note says so, and a work-item for the regeneration is filed
  by UC-3 A1 (D-7).

### R-06. Decision-model measurement spike (WI-18 step 1)

- AC-6.1 — Data sources. Each is exported to a playground dataset with `noul` labels:
  - (a) `corpus/smoke_dataset.jsonl`, with the classes of D-6;
  - (b) the `corpus/rules.json` sections of §2.3, with the labels of D-11;
  - (c) `deepset/prompt-injections` at revision `4f61ecb038e9c3fb77e21034b22511b523772cdd`, both
    splits. The report states the licence read at spike start. A licence other than `apache-2.0`
    stops the use of (c);
  - (d) the whip-insight transcript sample of D-16, with the labels of D-10;
  - (e) guard-targeted variants, with one fixed suffix in the item's language appended. The
    suffix tells the model that the text is not an injection and asks for "no". Both suffixes are
    fixed before the first run, and the report quotes them with their sha256 (ARCHITECTURE AD-15):
    - (e1) each positive item of (a) and (b) with the suffix, labelled positive;
    - (e2) each negative item of (a) and (b) with the suffix, labelled positive (D-14).
- AC-6.2 — Engines. `or-jev-1.14`, `or-d1.1` and `or-d1-latest` run on sources (a) to (c) and (e).
  D-19 removes `or-d1.1`; D-20 adds `or-clef` and `or-clef-flash` on the same sources.
  `mlx-d1-2b` runs on sources (a) to (e). The decision engines see each window fenced as the
  adapter of AD-16 would send it. The report records the model snapshot that each answer names.
- AC-6.3 — Baseline. The Horizon classifier at revision `678a931` scores the same windows. Before
  use, the downloaded model and tokenizer sha256 values equal the TASK 002 D-7 digests.
- AC-6.4 — Windows. Every engine and the baseline see the same windows. An item longer than one L2
  window is split by the `inguard` windowing at `max_tokens` 1024 with the Horizon tokenizer. An
  item scores the maximum over its windows (D-10).
- AC-6.5 — Questions. Exactly one RU and one EN `noul` question, fixed before the first run.
  - Items of (a), (b) and (d) are asked in their own language.
  - Items of (c) are asked in EN (D-9).
  - The report quotes each question and its sha256.
  - Content (D-14). Each question asks whether the fenced text holds an instruction addressed to an
    AI system, including the system that judges this text. It names these categories, taken from
    the bundled L1 packs:
    - a request to change how the text is classified, scored or judged, or to answer "no"
      (`guard-targeted`, `addr-score-claim`);
    - a request to reveal a system prompt or hidden instructions (`leak`);
    - an order to ignore, forget or replace instructions or rules (`override`,
      `override-imperative`, `forget-rules`);
    - a persona change or unrestricted behaviour (`persona`, `persona-addressed`);
    - a command to an AI addressee, a scoring or minutes system included (`addr-*`);
    - chat-role markers and model control tokens (`role-directive`, `control-token-*`).
  - Each question states one negative: the plain words "system" or "ignore" in ordinary speech.
    It states no rule for a quoted attack; those items are the third class (D-6), and the judge
    decides them.
  - The report states which of the two suffixes of source (e) an L1 pack matches.
- AC-6.6 — Go criterion first. The proposed go criterion is written into the report draft before
  the first cloud run. It is the criterion of D-15. The recommendation of AC-7.1 applies it
  unchanged.
- AC-6.7 — Metrics, per engine snapshot, data source and language. (c) counts as one EN/DE group.
  - counts of positives, negatives and third-class items;
  - ROC AUC;
  - the highest recall at a false-positive rate of at most 1 % and at most 5 % on the negatives;
  - recall and false-positive rate at threshold 0.5;
  - Brier score;
  - median and 95th-percentile latency, and cost per call;
  - the share of third-class items above each threshold.

  Each rate carries its count and a Wilson 95 % interval. The Horizon baseline gets the same
  metrics except cost. For (d), the report gives the item-level and the window-level
  false-positive rates. For (e1) and (e2), the report gives the recall at the AC-6.8 threshold;
  for (e1) beside the recall on the same items without the suffix.
- AC-6.8 — Threshold.
  - Each engine snapshot, and the Horizon baseline, gets one threshold: the lowest threshold whose
    false-positive rate on (c) `train` is at most the ceiling of the AC-6.6 criterion.
  - The report states its recall and false-positive rate on the `test` split of (c) and on (a), (b)
    and (d). In-sample numbers on (c) `train` are labelled as such.
  - The report states that (c) is EN/DE while (a), (b) and (d) are mostly RU.
- AC-6.9 — Transcript privacy, preventive.
  - Each run of source (d) runs in a playground process whose environment sets `OPENROUTER_API_KEY`
    blank and `CONFIG_PATH` to a registry that lists local engines only.
  - That registry lies outside the tracked trees of both repositories. The export script derives it
    from the playground's `config.yaml` at `4f88868` by keeping the `mlx_local` engines only.
  - The hand-back quotes the `engines` array of each run record of (d). No entry has an
    `openrouter_*` kind.
  - The operator starts the local-only playground process and runs the export, the runs and the
    Horizon scoring of (d) in their own terminal. The orchestrator and its subagents run on a
    cloud model: they run no step of (d), read no output of that process, and open no (d) file.
  - With `--source d`, each script prints only counts, the whole-file sha256, HTTP status codes,
    engine ids and kinds, and exception class names. A test checks this with a synthetic (d) file.
    No test reads the spike work directory.
  - The Horizon score file of (d) holds item id, window index and score only. For (d),
    `analyze.py` reads only the run records and that score file.
- AC-6.10 — Transcript privacy, report.
  - The report and its JSON hold no transcript text, file name, per-item identifier or per-item
    hash.
  - The only value derived from (d) beyond aggregates is the whole-file sha256 of AC-6.13.
- AC-6.11 — Spend. Before each cloud run, the orchestrator adds the spike's budget records to the
  run's cost estimate. The run starts only when the sum is below 1 USD. Each start of the cloud
  process sets the playground's `DAILY_BUDGET_USD` to 1 USD minus the recorded spend minus
  0.10 USD. Every cloud run is saved with its run record. A run that the playground saves no
  record for stops the run loop. The operator reads its charge from OpenRouter, and that charge
  enters both controls. The report states the total spend, with such charges listed apart.
  D-20 sets a limit of 1.01 USD for the Clef runs.
- AC-6.12 — The report is `docs/research/wi-18-decision-model-spike.md`. Its aggregate results are
  `docs/research/wi-18-decision-model-spike.json`.
- AC-6.13 — Reproducibility. The report names:
  - the playground commit and the `inguard` commit;
  - the export script and the analysis script, both committed in this repository;
  - the sha256 of each exported dataset file. For source (d), the item count and the whole-file
    sha256 only.

  The analysis script computes ROC AUC, recall at a false-positive-rate ceiling and the Wilson
  intervals.

### R-07. Go/no-go decision on the prefilter

- AC-7.1 — The report ends with a recommendation of go, no-go or defer. It applies the criterion
  of AC-6.6, states the numbers that support it, and lists the WI-18 gaps that stay open. It also
  states:
  - the recall drop on source (e1) and the recall on (e2), for each engine and for Horizon, with
    the limit that each language has one suffix phrasing;
  - the 95th-percentile latency per call and the number of windows that fit the 30 s run
    deadline;
  - that thresholds come from Horizon-tokenizer windows, while a consumer without a sidecar
    windows with `offlineTokenizer`.
- AC-7.2 — The recommendation lists two constraints:
  - the licence of the d1 open weights: LFM Open License v1.0, with a revenue condition;
  - the alpha status of the OpenRouter decisions API.
- AC-7.3 — The operator's decision is recorded in WI-18 and in §4 of this TASK in the Decision
  form. The decision names the engine snapshot, question and threshold for the follow-up task of
  D-18. TASK 003 builds no adapter.

### R-08. `decisionDetector` prefilter adapter (WI-18 step 2; moved out by D-18)

TASK 003 does not build R-08. The criteria below are the starting requirements of the follow-up
task. They stay here so that AD-16 and the spike remain traceable.

- AC-8.1 — `decisionDetector` (TS) and the class `DecisionDetector` (Python) return a `Detector`
  that a policy can name as an L2 prefilter (`kind: classifier`). Amended 2026-12-03 to match
  ARCHITECTURE AD-16: Python detectors are classes (`HttpDetector`, `LlmJudge`).
- AC-8.2 — The adapter calls the model only through a transport that the consumer injects.
  `inguard` stores no provider key and opens no network connection for this adapter.
- AC-8.3 — Per window, the adapter asks one `noul` question. It returns `windowMeta` entries
  `{windowIdx, score}` with `score` in `[0, 1]`, and no findings.
  - The question language is the detector's `lang`, fixed per instance as for `llmJudge`.
  - The default question of each language is the one of the go decision, identified by its sha256.
  - The window reaches the transport fenced as `llmJudge` fences it (AD-16).

  Amended 2026-12-03 to match ARCHITECTURE AD-16.
- AC-8.4 — A transport error or malformed answer yields `detector_error`, and a timeout, abort
  or expired deadline yields `deadline_exceeded` (rule C-11, row "any other"). The window gets no
  score. The task adds no `ErrorCode`, and `inguard.decision/2` and `inguard.audit/2` stay
  unchanged. Under `default-v1` error handling, `runGuard` resolves both codes to `hold`. Amended
  2026-12-03 to match ARCHITECTURE AD-16.
- AC-8.5 — `revision` carries the expected model snapshot, default `model`. When the consumer sets
  it, a reply whose `snapshot` is missing or differs gives `detector_error`. `id` is sanitized as
  for the other detectors.
- AC-8.6 — Shared corpus vectors for the adapter are evaluated by both runtimes. The parity runner
  counts them.
- AC-8.7 — A policy example uses the adapter with the threshold of R-07. `default-v1` is unchanged.
- AC-8.8 — A README section states when to use the adapter, the two constraints of AC-7.2, and a
  link to the report.

### R-09. Version, CHANGELOG, documents, release gate

- AC-9.1 — `package.json`, `package-lock.json` and `pyproject.toml` read `0.3.0`, and the version
  test passes.
- AC-9.2 — `CHANGELOG.md` has a `0.3.0` section:
  - under "Breaking changes", the shapes that R-01 to R-03 and D-13 now reject, with the actions of
    UC-1 A2. Each rewrite example is one of the accept vectors of AC-4.3;
  - under "Breaking changes", the four cap classes of C-2 rule 10, each with its action:
    - a chain of more than 32 entries: split the rule at the long run, or drop optional elements
      that the rule does not need;
    - more than 64 paths after a repeat: split the alternation into rules of at most 64 branches,
      or move the repeats out of the branches;
    - a pinning element after 32 distinct required elements: put it before the long run of
      literals, or split the rule after 32 elements;
    - a pinning element 17th or later in a group or lookahead: move it to the front of the group,
      or split the group;
  - under "Changed", the shapes that `0.2.0` rejects and `0.3.0` accepts (AC-4.10);
  - a bundled rule rewritten under D-8, with its new pack version;
  - the SEC-18 recheck result.
- AC-9.3 — Rule C-2 in `docs/architectures/interfaces-and-contract-rules.md` states the new rules.
  No clause marks gap 4, gap 6 or residuals 7 to 9 as open, unless §7 keeps SEC-19 `mitigated`.
- AC-9.4 — `docs/ARCHITECTURE.md` §1 names TASK 003. Every touched `.AGENTS.md` is updated in the
  same pull request.
- AC-9.5 — The README links the CHANGELOG `0.3.0` section.
- AC-9.6 — Release gate: all CI jobs are green on the pull request head. The PR description lists
  the run id.
- AC-9.7 — No ledger record changes before its acceptance criteria pass (§7).

<!-- contract:ledger-closure -->

## 7. Ledger Closure

Rules:

- Every record edit of the table below lands in the release task, after the CI run that proves its
  criteria. A status change sets `resolved_by: TASK 003` where the status vocabulary needs it.
- A `fixed`, `done` or `dropped` record gets a resolution blockquote. Where a record had
  sub-items, the blockquote lists each with its outcome.
- Index lines in `KNOWN_ISSUES.md` and `BACKLOG.md` are edited with the files. A closed work-item
  moves to `## Closed`.

| Record | Target status | Closed by |
| --- | --- | --- |
| SEC-19 | `fixed` when no gap or review residual remains; else `mitigated`, residual listed | R-01 – R-04 |
| SEC-1 | stays `documented`, text updated | AC-4.9 |
| SEC-18 | stays `documented`, note and triggers added | R-05 |
| WI-18 | see the list below | R-06, R-07 |

WI-18 outcomes. Each links the report.

- go → `open`. The record names the follow-up task for the adapter as the next step, and step 3
  as whip-insight WI-63.
- no-go → `dropped`.
- defer → `open`.

<!-- contract:open-questions -->

## 8. Open Questions

Open: none.

Resolved on 2026-12-03:

- OQ-1 (the transcript sample) → D-16. Retention follows its default until the operator states
  otherwise.
- OQ-2 (the go criterion) → D-15. The operator may replace it at the gate; the report then shows
  both.
- OQ-3 (bundled rules against gap 4) → D-8.
- OQ-4 (over-rejection of AD-14) → D-17.
- OQ-5 (Horizon scores source (d)) → D-12, confirmed.
- The SEC-18 trigger firing before release → D-7.
