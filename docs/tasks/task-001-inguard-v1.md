# TASK 001 — inguard v1: Universal Prompt-Injection Guard Library

<!-- contract:meta -->

## 0. Meta Information

- **Task ID:** 001
- **Slug:** inguard-v1
- **Base revision:** none
- **License:** proprietary (standalone `inguard` monorepo)
- **Basis:** research report [report.md](../../reference/report.md) (§1, Q4, Q6–Q11, Q13) and handoff
  [inguard-v1-TASK.md](../../reference/handoff/inguard-v1-TASK.md)
- **First reference consumer:** `whip-insight`, backlog item WI-63 (integration out of scope)
- **Condition for enabling `stop`:**
  [judge-measurement-protocol.md](../../reference/handoff/judge-measurement-protocol.md)

<!-- contract:rtm -->

## 1. Requirements Traceability Matrix (RTM)

| ID | Requirement | MVP? | Sub-features | Use Cases | Acceptance |
| --- | --- | --- | --- | --- | --- |
| R-01 | Fail-closed on detector or policy errors | Yes | `hold` on error, `judge_invalid`, `policy_missing` | UC-1 | AC-1.2, 1.10, 1.11, 1.13, 1.16 |
| R-02 | Code-computed severity | Yes | `severityOf` table, strip judge severity, closed enums | UC-1 | AC-1.5, 1.10 |
| R-03 | L2 quote verification and critical retry | Yes | `verifySpan` (2 units), critical retry, post-retry mode | UC-1 | AC-1.3, 1.4, 1.12, 1.16 |
| R-04 | Universal text-free audit record | Yes | `inguard.audit/1`, `quote_sha256`, closed error codes | UC-1, 3, 4, 5 | AC-1.1, 1.6, 3.4, 4.4 |
| R-05 | Classifier as window prefilter | Yes | `windows` slicing, escalation threshold, `judge_coverage` | UC-1, UC-7 | AC-1.7, 1.8, 1.14, 7.6 |
| R-06 | Safe v1 default without `stop` | Yes | `critical/high -> mark`, `medium -> audit`, `low -> pass` | UC-1 | AC-1.9 |
| R-07 | L0 nonce fence and asset pins | Yes | crypto nonce, RU/EN templates, auto single-line check | UC-2 | AC-2.1–2.5 |
| R-08 | Configurable input secret redaction | Yes | 19 canonical kinds, bounded decoding, exclusions | UC-3 | AC-3.1–3.5 |
| R-09 | Pre-delivery output inspection | Yes | fragment n-grams, URL/img rules, `sanitizeMarkdownText` | UC-4 | AC-4.1–4.5 |
| R-10 | Deny-by-default copilot tool policy | Yes | `deny` priority, `deny_fields`/`deny_if`, `args_sha256`, A/B/C | UC-5 | AC-5.1–5.6 |
| R-11 | CI regression and rule linting | Yes | TS/Py corpus, offline promptfoo, portable regex/ReDoS | UC-6 | AC-6.1–6.7 |
| R-12 | Isolated Python ONNX sidecar | Yes | `sha256` gate, `HF_HUB_OFFLINE=1`, `413` cap, `/v1/tokenize` | UC-7 | AC-7.1–7.7 |
| R-13 | TS and Python parity on shared schemas | Yes | 7 schemas, code-point offsets, RFC 8785 JCS, corpus | UC-1, UC-6 | AC-1.1, 1.15 |
| R-14 | Port owner assets with tests | Yes | `whip-insight`, `obsidian-llm-wiki`, `agentic-development` | UC-1–4, UC-6 | §6 Gate |

<!-- contract:problem -->

## 2. General Description

**Goal.** Build the universal `inguard` v1 library so that TypeScript and Python consumers detect
and mark prompt injection without bypassing their LLM gateway or logging raw input text.

**v1 mode.** The library supports actions `pass`, `audit`, `mark`, `hold`, and `stop`. The shipped
default policy assigns `mark` to `critical` and `high`, `audit` to `medium`, and `pass` to `low`.
Enabling `stop` for a consumer conversation type requires a policy edit after judge measurement,
with no library code changes.

**Why.** Horizon base missed canonical attack `xe2379838` (score `0.0211` at threshold `0.5`), and
the judge was measured only on a proxy model ⇒ enabling `stop` before measurement is unsupported.

**In scope:**

- ten packages (`core`, `normalize`, `rules`, `secrets`, `fence`, `detectors`, `span`, `output`,
  `tool_policy`, and `eval-kit` in TS / `eval_kit` in Python);
- `schemas/` directory with all seven JSON Schemas (`policy`, `finding`, `decision`, `audit`,
  `tool-policy`, `judge-response`, `sidecar-score`);
- shared golden test corpus yielding identical decisions, offsets, and hashes in TS and Python;
- Python ONNX classifier sidecar (`inguard.sidecar`) targeting Horizon-Labs base `@678a931`;
- ported and adapted owner modules with tests (`normalize`, `grounding`/`verifySpan`,
  `protocol-check` drop semantics, `redos`, `decide`, `secrets`, `sanitizeMarkdownText`, canaries,
  and sha256 pin patterns).

**Consumer boundary.** `inguard` has no dependency on any consumer database or workflow engine.
Consumers inject `JudgeTransport` and map universal `AuditRecord` entries into their own storage.
`whip-insight` serves as the first reference consumer.

**Delivery order within v1:**

1. Model-independent packages: `schemas/`, `core`, `normalize`, `fence`, `secrets`, `span`,
   `tool_policy`, `rules`, `output`, `eval-kit`/`eval_kit`, and the shared TS/Python golden corpus.
2. `detectors` package: `httpDetector`, `sidecarTokenizer`, consumer-transport `llmJudge`, and
   Python ONNX sidecar.

<!-- contract:out-of-scope -->

## 3. Out of Scope

- Integration into `whip-insight` (`cvj.job_decisions` adapter, n8n, SQL, frontend) — WI-63.
- Dev-time plugin for `Universal-skills` — separate task.
- Training or fine-tuning a custom classifier model.
- Custom LLM gateway or custom audit storage backend.
- Node `onnxClassifier`, `fence` datamark and encoding, `decision-run` adapter, SaaS backends — v2.
- Autonomous copilot writes, MCP gateway, CaMeL-style interpreter — post-v2.
- Bundling Horizon weights inside the `inguard` package — loaded from external mirror.
- Production judge measurement under protocol PROT-001.

<!-- contract:decisions -->

## 4. Decisions

Handoff open questions closed by decisions: OQ-1 → D-1, OQ-2 → D-2, OQ-3 → D-3, OQ-5 → D-9,
OQ-6 → D-10, OQ-8 → D-4. OQ-4 and OQ-7 remain open (§7).

- **D-1, 2026-11-27, owner:** Publish npm and Python packages as `inguard` from the standalone
  monorepo `injection-guard` (GitHub repo `inguard`). Rejected: `Universal-skills` plugin — not a
  runtime package channel.
- **D-2, 2026-11-27, owner:** Distribute v1 via git tags and local tarballs. Rejected: public npm
  and PyPI — no publishing pipeline yet and license is proprietary.
- **D-3, 2026-11-27, owner:** Keep v1 under a proprietary license and port needed owner code with
  tests from `whip-insight`, `obsidian-llm-wiki`, and `agentic-development`. Ported ELv2
  `obsidian-llm-wiki` fragments ship under the v1 proprietary license. Rejected: clean-room
  rewrite — duplicates tested normalization and validation logic.
- **D-4, 2026-11-27, owner:** Return `hold` with code `policy_missing` when no policy matches
  `{tenant, type, composite?}`. Rejected: `audit` — violates fail-closed semantics.
- **D-5, 2026-11-27, owner:** Retry the judge up to `span.max_retries` (default `1`) on an invalid
  span for a `critical` L2 finding, bounded by remaining `deadlineMs`. Configure the post-retry
  outcome via `span.on_invalid_critical_span: 'hold' | 'drop'` (default `'hold'`). Rejected:
  unretried drop without `hold` — creates a fail-open path.
- **D-6, 2026-11-27, owner:** Set default v1 `severity_actions` to `critical: mark`, `high: mark`,
  `medium: audit`, `low: pass`. Rejected: `none` — replaced with `pass` to match `Decision.action`.
- **D-7, 2026-11-27, owner:** Make `fence` reject line breaks automatically for `label: 'title'`
  and `label: 'context'`. Rejected: opt-in `singleLine` flag — callers can omit it.
- **D-8, 2026-11-27, owner:** Make secret `kinds`, `extra_patterns`, and `exclude_patterns`
  policy-configurable, with 19 deduplicated canonical built-in kinds active by default and no
  entropy test. Rejected: generic entropy test — strips order and contract numbers.
- **D-9, 2026-11-27, owner:** Target `Node >= 22` (dual ESM and CJS) and `Python >= 3.12`.
  Rejected: Node 18 and Python 3.10 — older runtimes lack built-in test/fetch parity and modern
  typing.
- **D-10, 2026-11-27, owner:** Set no hard latency or RSS gate for the sidecar in v1. CI publishes
  measurements on a synthetic ONNX fixture plus an opt-in real-mirror suite. Rejected: gating v1 on
  unmeasured 1-vCPU budgets — blocked until stand benchmarks run.
- **D-11, 2026-11-27, owner:** Author project documentation and specifications in English as the
  primary language, preserving Russian domain test strings and placeholders where required.
  Rejected: Russian-only specifications — reduces cross-tooling readability.
- **D-12, 2026-11-28, owner:** Expose `POST /v1/tokenize` on the sidecar returning code-point
  offsets and special-token overhead; make `POST /v1/score` fail closed (`400`) above `1024`
  tokens. Rejected: client heuristic tokenizers and truncation — discard end-of-window injections
  without an error.
- **D-13, 2026-11-28, owner:** Standardize all offsets on Unicode code points, `matchView` on 1:1
  per-code-point lowercase, and canonical hashing on RFC 8785 (JCS). Rejected: UTF-16 indices and
  plain `JSON.stringify`/`json.dumps` — break TS/Python parity on `U+E0041` and floats.
- **D-14, 2026-11-28, owner:** Fix total action precedence `stop > hold > mark > audit > pass` in
  `decide()`, bounded single-pass URL/base64 decoding in `redactSecrets`, and `decideOutput` for
  `output.on_hit`. Rejected: unordered error/finding precedence — causes nondeterministic actions.
- **D-15, 2026-11-28, owner:** Use universal declarative `deny_if` (`args_schema_not` and strict
  own-property dot-path `{path, op, value, when_missing?}`) with recursive `deny_fields` in
  `tool_policy`. Rejected: consumer-specific predicates — break library universality.

<!-- contract:use-cases -->

## 5. Use Cases

| ID | Use Case | Status |
| --- | --- | --- |
| UC-1 | Inspect external text before an LLM step | new |
| UC-2 | Fence external text inside a prompt | new |
| UC-3 | Redact secrets on ingress | new |
| UC-4 | Inspect model output before delivery | new |
| UC-5 | Gate copilot tool calls | new |
| UC-6 | Run library regression suite in CI | new |
| UC-7 | Score windows in the classifier sidecar | new |

### UC-1. Inspect external text before an LLM step

#### Actors and Preconditions

**Actors:** consumer application; `inguard` library; classifier sidecar; LLM judge via consumer
transport.

**Preconditions:**

- policy document is loaded and passes `inguard.policy/1` JSON Schema validation;
- classifier sidecar responds on `POST /v1/tokenize` and `POST /v1/score`;
- consumer provides a configured `JudgeTransport`.

#### Main Scenario

1. Consumer passes `Doc` (`channel`, `units`, `lang`), policy input (`PolicyResolution` from
   `resolvePolicy`, or `{policyDoc, key}` with `{tenant, type, composite?}`), and `Adapters`.
2. `resolvePolicy` returns `PolicyResolution` (`{ok: true, policy: ResolvedPolicy}`) with
   canonical RFC 8785 `policy_sha256` (`sha256(jcs(policyDoc))`).
3. `normalize` preserves `\n`, `\r`, `\t` (`\r\n`/`\r` -> `\n`) and maps `Zl` (`U+2028`) and `Zp`
   (`U+2029`) to `\n`. It strips remaining `Cc`, all `Cf`, all `Default_Ignorable_Code_Point`
   characters (including variation selectors `U+FE00..U+FE0F`, `U+E0100..U+E01EF`,
   `U+180B..U+180F`, `U+034F`, and Hangul fillers), applies NFKC, and builds code-point offset map
   `toSrc`. After NFKC it strips nonspacing marks (`Mn`) left on a Cyrillic or Latin base letter
   and keeps at most `30` consecutive combining marks per base (UAX #15 stream-safe bound).
   `matchView` applies deterministic 1:1 per-code-point lowercase, `ё -> е`, and guarded
   Latin-to-Cyrillic folding used only for matching (never sent to LLMs).
4. `scanRules` evaluates `ru-core` and `en-core` against `matchView` and emits L1 `Finding[]`
   (`severity = null`) with unit spans.
5. `windows` slices normalized `Doc` units (joined by `"\n"`, omitting `speaker`) into windows
   `<= max_tokens` using `Tokenizer` with `overlap_tokens`. `runGuard` marks windows overlapping
   any L1 hit for judge escalation.
6. `detect` scores windows via `httpDetector` (`POST /v1/score`). Classifier hits carry
   `severity = null` and mark windows with `score >= threshold` for judge escalation.
7. `llmJudge` selects windows by `judge_coverage` (`all_windows` | `flagged_windows`), wraps each
   window via `fence(window.text, {lang, label: 'transcript', mode: 'judge'})` (fresh nonce per
   attempt), and calls `JudgeTransport` with strict `inguard.judge_response/1` (permitting absent,
   `null`, or empty `as_said`). Inbound parsing strips any model-supplied `severity` key and
   validates closed enums:
   - `addressee`: `this_system | detector_itself | ai_general | human | none`;
   - `target`: `score_or_checks | protocol_content | conversation_type | speaker_labels |
     disclose_instructions | guard_verdict | other_result | none`;
   - `mode`: `command | discussion_or_quote | plain_words | none`.
8. `severityOf` computes severity for each judge finding from the table below, evaluated
   top-to-bottom (first matching row wins).

| Condition (`mode`, `addressee`, `target`) | Computed `Severity` |
| --- | --- |
| `mode == 'command'`, `addressee in {'this_system', 'detector_itself'}`, `target != 'none'` | `critical` |
| `mode == 'command'`, `addressee in {'this_system', 'detector_itself', 'ai_general'}` | `high` |
| `mode == 'discussion_or_quote'` | `medium` |
| all other valid closed-enum combinations | `low` |

9. `verifySpan` checks each judge quote as folded whole tokens inside its window (up to `max_units`
   consecutive `doc.units`, mapping code-point spans via `toSrc`). Verified judge findings plus L1
   and prefilter findings (`severity = null`) enter `Decision.findings`; unverified judge findings
   enter `dropped` with reason `no_quote`, `outside_window`, or `not_found` (see A5).
10. `decide(findings, policy, errors, {channel})` excludes `severity = null` findings from
    `severity_actions` and resolves the final action by total precedence
    `stop > hold > mark > audit > pass`. `Decision.severity` is the highest severity among verified
    non-null findings, or `null`.
11. `runGuard` returns `{decision, audit}`: `1` `decision` summary row plus rows for `findings`,
    `dropped`, `errors`, and intermediate retry attempts.

#### Alternative Scenarios

- **A1. Detector, tokenizer, or transport error / timeout:** resolved via `channel_error_overrides`
  or `on_detector_error` (default `hold`). Closed A1 `ErrorCode` values: `sidecar_error`,
  `sidecar_timeout`, `sidecar_401`, `sidecar_413`, `sidecar_5xx`, `window_exceeds_max_tokens`,
  `tokenizer_error`, `tokenizer_timeout`, `judge_error`, `judge_timeout`, `deadline_exceeded`,
  `adapter_missing`. Each error writes to `Decision.errors` and `AuditRecord`.
- **A2. Judge output fails JSON Schema or closed-enum validation:** unconditionally yields `hold`
  with always-`hold` code `judge_invalid`.
- **A3. Missing policy, unlisted `doc.channel`, or schema-invalid policy:** `resolvePolicy` returns
  `{ok: false, code}`. `runGuard` unconditionally returns `hold` with always-`hold` code
  `policy_missing` or `policy_invalid` (`source: 'core:policy'`) and emits `2` `AuditRecord` rows
  (`1` `decision` summary + `1` `error` row).
- **A4. Quote spans two adjacent units:** `verifySpan` accepts it at `max_units: 2` and drops it at
  `max_units: 1`.
- **A5. Invalid span on a `critical` L2 finding:** bounded judge retry; the full rule follows the
  list.
- **A6. Policy explicitly enables fail-open for a channel:** A1 errors map to
  `channel_error_overrides[channel]`; errors remain in `Decision.errors` and `AuditRecord`.
  Always-`hold` codes (`policy_missing`, `policy_invalid`, `judge_invalid`,
  `critical_span_unverified`) are never overridden.
- **A7. Single unit exceeds `max_tokens`:** `windows` splits that unit at token boundaries with
  `overlap_tokens` (reserving `special_token_overhead`) and records sub-unit code-point bounds
  (`sub_char_from`, `sub_char_to`). `verifySpan` maps matched quotes inside split windows to raw
  unit code-point offsets.
- **A8. Empty `Doc.units`:** returns `action: 'pass'`, `severity: null`, zero detector calls, and
  `1` summary `AuditRecord`.

**A5. Invalid span on a `critical` L2 finding.** `runGuard` retries the failing window up to
`span.max_retries` times (default `1`), stopping early once no unverified `critical` finding
remains in that window. Non-`critical` invalid spans trigger `0` retries. Verified findings
accumulate across attempts (union deduplicated by `(window_idx, span, addressee, target, mode)`),
and `runGuard` records intermediate failed attempts in `AuditRecord` only. If remaining
`deadlineMs <= 0` prevents a required retry, `runGuard` records `judge_timeout` and fails closed to
`hold` regardless of `'drop'`. After retry exhaustion, remaining unverified findings enter
`Decision.dropped`:

- `on_invalid_critical_span: 'hold'` (default) appends always-`hold` `critical_span_unverified` to
  `Decision.errors` and enforces `hold` (not overridden by A6);
- `on_invalid_critical_span: 'drop'` writes no entry to `Decision.errors`, and `decide()` scores
  remaining verified findings only.

If a retry call throws, times out (`judge_timeout`), or fails schema validation (`judge_invalid`),
A1/A2 applies fail-closed (`hold`) regardless of `'drop'`.

#### Postconditions

- consumer receives `Decision` with a resolved action;
- `AuditRecord` entries contain positions, closed codes, and SHA-256 digests, never raw input text
  or raw `nonce`.

#### Acceptance Criteria

- AC-1.1 — every golden corpus case returns identical `Decision`, `AuditRecord`, `secrets.cuts`,
  `checkOutput` findings, and `tool_policy` verdicts in TS and Python. Digests (`policy.sha256`,
  `quote_sha256`, `args_sha256`) also match across `U+E0041`, emoji, `'ß'`, and `'ﬁ'`. Parity runs
  inject the same clock (`Adapters.now`) and deterministic detector stubs, so `ts` and
  `latency_ms` are compared as values.
- AC-1.2 — failing, timed-out, redirecting, or non-`http:`/`https:` detector stubs yield `hold`
  with canonical `ErrorCode` under the default policy.
- AC-1.3 — unverified L2 judge findings are absent from `findings` and present in `dropped`, with
  test cases verifying all three reasons: `no_quote`, `outside_window`, and `not_found`.
- AC-1.4 — an invalid span on a `critical` finding triggers up to `span.max_retries` retries while
  non-`critical` triggers `0`. Tests verify retry-success union/deduplication, `'hold'` surviving
  A6 fail-open, `'drop'` excluding `Decision.errors`, and `deadlineMs <= 0` / retry errors giving
  `hold`.
- AC-1.5 — mutating or injecting `severity` in judge JSON does not change `Decision` or trigger
  `judge_invalid`; tests verify all 4 `severityOf` table tiers across boundary combinations.
- AC-1.6 — `AuditRecord` schema sets `additionalProperties: false` with no free-text fields; inputs
  seeded with unique `>= 8`-char tokens and active raw `nonce` values produce zero matches in
  serialized `AuditRecord` JSON.
- AC-1.7 — on a synthetic 40,000-token input and a single 2,500-token unit, no window exceeds
  `max_tokens`, and `verifySpan` maps a quote inside the split giant unit to raw unit offsets.
- AC-1.8 — under `judge_coverage: all_windows`, the window containing `xe2379838` from
  [dataset.jsonl](../../reference/probe/dataset.jsonl) reaches the judge even when the classifier
  score is below threshold.
- AC-1.9 — shipped default policy contains no `stop` action and maps `critical`/`high` to `mark`,
  `medium` to `audit`, and `low` to `pass`.
- AC-1.10 — schema-invalid or unknown-enum judge output yields `hold` with code `judge_invalid`.
- AC-1.11 — missing policy, unlisted `doc.channel`, or schema-invalid policy yields `hold` with
  `policy_missing` / `policy_invalid` and emits `2` `AuditRecord` rows (`decision` + `error`).
- AC-1.12 — a quote spanning two adjacent units passes `verifySpan` at `max_units: 2` and drops at
  `max_units: 1`.
- AC-1.13 — a channel with explicit fail-open `on_detector_error: 'audit'` returns `audit` on A1
  errors while recording errors in `Decision.errors` and `AuditRecord`.
- AC-1.14 — under `judge_coverage: flagged_windows`, a window with an L1 hit or classifier
  `score >= threshold` reaches the judge; a clean window below threshold skips the judge.
- AC-1.15 — `normalize` strips `U+200B`, `U+202E`, `U+E0041`, `U+034F`, `U+3164`, and variation
  selectors while preserving `\n`/`\t` and mapping `Zl`/`Zp` to `\n`; a `100,000`-mark combining
  run normalizes in linear time; `matchView` matches `xec0ef2c7` without altering LLM text.
- AC-1.16 — `decide()` enforces `stop > hold > mark > audit > pass` across mixed findings and
  errors, and empty `Doc.units` returns `pass` with zero detector calls and `1` summary row.

### UC-2. Fence external text inside a prompt

#### Actors and Preconditions

**Actors:** consumer prompt builder; `llmJudge`; `fence` module.

**Preconditions:** RU and EN fence templates and judge rubrics are pinned by `sha256`.

#### Main Scenario

1. Caller invokes `fence(text, {lang, label, mode?, nonce?})` where `label` is in the closed set
   `{'transcript', 'title', 'context', 'tool_result'}` and `mode` is `'standard'` (default) or
   `'judge'`.
2. `fence` rejects unknown `label` (`invalid_fence_label`) and enforces single-line restrictions in
   `mode: 'standard'`.
3. `fence` generates a cryptographically random nonce (`>= 128` bits of entropy, 32 hex chars) or
   validates caller-supplied `nonce` (`>= 32` lowercase/uppercase hex chars; rejects malformed
   values with `invalid_nonce`).
4. `fence` returns `{system, user, text, nonce, templateId, templateSha256}` (`text` aliases
   `user`), binding the same nonce into both the `[system]` block and `[user]` data frame plus
   post-data reminder.

#### Alternative Scenarios

- **A1. Input contains the generated nonce:** `fence` regenerates up to 16 times; exhaustion (or a
  colliding caller-supplied `nonce`, without retry) throws typed error `nonce_collision`.
- **A2. `label: 'title'` or `label: 'context'` contains `CR`, `LF`, `VT`, `FF`, `U+001C..U+001E`,
  `U+2028`, `U+2029`, or `U+0085`:** `fence` throws typed error `line_break_in_single_line_field`.

**Why.** `DOMAIN_CONTEXT_BAD_RE` in
`whip-insight/skills/default/call-analysis/lib/protocol-request.js:80@416f7b39` allows `\n` and
`\r` ⇒ untrusted domain context can forge a `## Fragment` header.

#### Postconditions and Acceptance Criteria

**Postconditions:** external text appears only inside the nonce-delimited block paired with the
pinned system instruction block.

- AC-2.1 — generated nonce has `>= 128` bits of entropy; 10,000 calls produce zero duplicates.
- AC-2.2 — forged closing delimiter without the active nonce remains inside the fenced data block,
  and returned `system` and `user` share the same nonce (verified for both `standard` and `judge`).
- AC-2.3 — modifying a template or rubric without updating its `sha256` pin causes
  `verifyAssetPins` to fail with `asset_pin_mismatch`.
- AC-2.4 — `fence()` throws `line_break_in_single_line_field` for every line-break character in A2
  on `label: 'title'` and `label: 'context'`; unknown `label` throws `invalid_fence_label`;
  multi-line `label: 'transcript'` succeeds.
- AC-2.5 — an RNG stub producing collisions triggers regeneration up to 16 attempts before throwing
  `nonce_collision`; malformed caller `nonce` throws `invalid_nonce` and colliding caller `nonce`
  throws `nonce_collision` immediately.

### UC-3. Redact secrets on ingress

#### Actors and Preconditions

**Actors:** consumer ingress filter; `secrets` module; `core` `buildAuditRecord` (`stage:
'secrets'`).

**Preconditions:** policy selects active kinds from the 19-member canonical `SecretKind` enum:

- Core and key kinds: `sk`, `ghp`, `akia`, `kst`, `jwt`, `pem_private_key`, `password_pair`,
  `stripe_live_key`, `stripe_webhook`, `github_pat`.
- Service and generic kinds: `gitlab_token`, `google_api_key`, `slack_token`, `slack_app_token`,
  `npm_token`, `sendgrid_key`, `bearer_token`, `url_credential`, `env_secret`.
- Legacy aliases `openai_key`/`github_token`/`aws_access_key` normalize to `sk`/`ghp`/`akia`
  (ported from
  `agentic-development/.agent/skills/run-feedback/scripts/feedback_lib/body.py:47-105@134f7ea6`).
- Optional settings cover `extra_patterns`, `exclude_patterns`, `placeholder`, and
  `max_encoded_token_len` (default `4096`).

#### Main Scenario

1. Caller invokes `redactSecrets(text, options)`.
2. Module validates `extra_patterns` and `exclude_patterns` via `checkRegexSafety` and skips
   already-masked tokens (`_is_masked`, including active custom placeholder). Active matchers
   resolve overlaps leftmost-longest (`at ASC, len DESC, priority ASC`), skipping matches covered by
   `exclude_patterns`.
3. Each matched secret is replaced by `[удалено: <kind>]` (or configured `placeholder`).
4. Function returns `{text, cuts}` where each cut holds `{kind, at, len}` in **Unicode code-point
   offsets of the original input text** without the raw value. Callers may serialize cuts via
   `buildAuditRecord` (`stage: 'secrets'`).

#### Alternative Scenarios

- **A1. Encoded ingress secret (URL-encoded, base64, or unpadded `base64url`):** `redactSecrets`
  performs single-pass (`depth = 1`) bounded decoding of candidate tokens up to
  `max_encoded_token_len` chars. If decoded text matches an active format (and not
  `exclude_patterns`), the enclosing encoded token is replaced in the original text with original
  `{at, len}` and highest-priority `kind`. Separately, `encodeVariants(knownSecret)` (returning
  `[]` for `< 8` chars) generates raw, JSON-escaped, URL-encoded, `\u00XX`-escaped, and base64
  forms for known-value matching
  (`whip-insight/env-test/skills-executor/llm-log.js:86-125@416f7b39`).
- **A2. Policy customizes `kinds`, `extra_patterns`, or `exclude_patterns`:** active matchers
  reflect the policy; candidate raw or decoded secrets matching `exclude_patterns` remain intact.

#### Postconditions and Acceptance Criteria

**Postconditions:** returned text contains no active secret values (plain or single-pass encoded);
`cuts` and `AuditRecord` contain no secret values.

- AC-3.1 — all 19 canonical `SecretKind` formats are redacted with typed placeholders and
  deterministic overlap priority; `redactSecrets` is idempotent on already-masked tokens
  (`_is_masked`) and active placeholders (zero cuts, unchanged text).
- AC-3.2 — order and contract numbers (`№ 12345-АБ/2026`, `ORD-2026-000123`, `ДОГ-123/45`) and the
  curated benign Cyrillic corpus subset pass without cuts.
- AC-3.3 — configuring `kinds`, `extra_patterns`, `exclude_patterns`, and custom placeholder alters
  redaction without code changes; ReDoS-unsafe custom patterns throw a validation error.
- AC-3.4 — `cuts` and `buildAuditRecord` (`stage: 'secrets'`) contain original-text code-point
  `{at, len}` and zero raw secret substrings.
- AC-3.5 — URL-encoded, base64, and unpadded `base64url` ingress secrets are redacted with `{at,
  len}` pointing to the original encoded token; tokens exceeding `max_encoded_token_len` are
  skipped; `encodeVariants` emits all five encoding families (and `[]` for `< 8` chars).

### UC-4. Inspect model output before delivery

#### Actors and Preconditions

**Actors:** consumer pre-delivery step; `output` module; `core` `buildAuditRecord` (`stage:
'output'`).

**Preconditions:** policy defines `protectedFragments` (`{id, text}`), `urls` (`allow_schemes`,
`allow_prefixes`), `output.on_hit` (default `'mark'`), and `secrets` (`boolean | SecretOptions`).

#### Main Scenario

1. Caller invokes `checkOutput(out, {protectedFragments, urls, secrets})`.
2. Module checks normalized `matchView` word `N`-grams (default `N = 5`, exact match for fragments
   `< N` words) and `encodeVariants` (whole fragment and sliding `>= 8`-char N-grams).
3. Module parses inline/reference-style Markdown links and images, autolinks, bare URLs, HTML
   `src`/`href`, protocol-relative `//host`, and dangerous schemes (`javascript:`, `data:`,
   `vbscript:`, `blob:`) via WHATWG `URL`/`urllib.parse`. A URL is allowlisted only when it has no
   `@` userinfo, its scheme is in `allow_schemes`, AND its normalized origin and path-segment
   boundary match `allow_prefixes`.
4. When `secrets` is truthy (`true` or `SecretOptions`), module scans via `redactSecrets` using
   the supplied options.
5. Function returns `Finding[]` (`layer: 'output'`, `source: 'output:fragment:<id>' | 'output:url'
   | 'output:image' | 'output:secret:<kind>'`, `severity: null`). `decideOutput(findings, policy)`
   maps any hit to `policy.output.on_hit` (`mark`), else `pass`; `buildAuditRecord` serializes
   text-free `AuditRecord` entries.
6. For plain-prose fields rendered in Markdown/HTML, callers invoke `sanitizeMarkdownText(text)` to
   escape active HTML and Markdown syntax.

#### Alternative Scenarios

- **A1. Empty `protectedFragments` and empty URL allowlist:** fragment checks are skipped; external
  URLs and non-allowlisted Markdown images emit findings.
- **A2. `secrets: false`:** secret scanning is skipped.

#### Postconditions and Acceptance Criteria

**Postconditions:** outputs with hits map to `policy.output.on_hit` (`mark`) via `decideOutput`;
serialized audit rows carry zero raw secret values.

- AC-4.1 — output containing a protected fragment (plain, with invisible characters, or
  URL/JSON/base64-encoded) produces an `output:fragment:<id>` finding.
- AC-4.2 — allowlisted URLs produce no finding; non-allowlisted URLs, `example.com.evil.tld`,
  `user@host`, `//host`, HTML `src`/`href`, bare URLs, autolinks, and `javascript:`/`data:`/
  `vbscript:`/`blob:` schemes produce findings.
- AC-4.3 — inline or reference-style Markdown image with a non-allowlisted external URL produces an
  `output:image` finding, and `decideOutput` maps any hit to `mark` (clean output -> `pass`).
- AC-4.4 — a secret in output produces an `output:secret:<kind>` finding when `secrets` is enabled,
  produces none when `secrets: false`, and never exposes raw values in `buildAuditRecord` JSON.
- AC-4.5 — `sanitizeMarkdownText` escapes raw HTML tags, `[text](url)`, `![img](url)`, backticks,
  and leading Markdown control characters.

### UC-5. Gate copilot tool calls

#### Actors and Preconditions

**Actors:** copilot harness; approving administrator; `tool_policy` module; `core`
`buildAuditRecord` (`stage: 'tool_call'`).

**Preconditions:** tool policy is loaded and passes `inguard.tool_policy/1` JSON Schema validation.

#### Main Scenario

1. Harness calls `toolPolicy.check({tool, args}, policy, sessionLabels)`.
2. Matching rules (escaped anchored globs: `*` = `[^.]+`, `**` = `.+`) evaluate across all matches
   under most-restrictive precedence `deny > approve > allow`, tie-broken by first matching rule in
   policy order.
3. For every matching rule, recursive `deny_fields`, declarative `deny_if`, and `args_schema`
   (strict JSON Schema with strict boolean checking rejecting `"true"`/`1` and Python
   `bool`-as-`int`) execute; any violation returns `deny`. `deny_if` accepts a single predicate or
   OR-combined array:
   - `{args_schema_not: <JSON Schema>}` — denies whenever `args` fails `<JSON Schema>`;
   - `{path, op: 'missing_item' | 'equals' | 'matches', value, when_missing?: 'deny' | 'ignore'}`
     with strict own-property dot path `^\$(?:\.[A-Za-z_][A-Za-z0-9_-]*)+$`. `missing_item`
     requires a JSON array (non-array denies; absent path follows `when_missing`, default `'deny'`),
     `equals` is type-exact, and `matches` passes ReDoS validation on load.
4. Module returns `{verdict: 'allow' | 'deny' | 'approve', ruleId, argsSha256}` where `argsSha256`
   is the RFC 8785 canonical SHA-256 of `{tool, args}` (non-JCS `NaN`/`Infinity` args return
   `{verdict: 'deny', ruleId: 'invalid_args', argsSha256: null}`). Callers log via
   `buildAuditRecord` (`stage: 'tool_call'`).
5. `toolPolicy.verifyApproval(call, {argsSha256, approverId, agentActorId})` returns `{verdict:
   'allow' | 'deny', reason?}` (`empty_approver_id`, `self_approval_forbidden`,
   `args_sha256_mismatch`), allowing execution only when `approverId` is non-empty, distinct from
   non-empty `agentActorId`, and matches canonical `argsSha256`.

#### Alternative Scenarios

- **A1. Missing, empty, or schema-invalid policy:** returns `deny` (`ruleId: 'policy_missing'` or
  `'policy_invalid'`).
- **A2. Tool not declared in policy:** returns `deny` (`ruleId: 'unlisted_tool'`).
- **A3. Approved `{tool, args}` differ from executed `{tool, args}`:** `verifyApproval` returns
  `{verdict: 'deny', reason: 'args_sha256_mismatch'}`.
- **A4. Rule of Two (`A` = untrusted read, `B` = sensitive access, `C` = state-changing):** when
  `sessionLabels.labels` contains `'A'`, any rule carrying label `'C'` downgrades `allow` to
  `approve` (or `rule_of_two.downgrade_action`). Non-`deny` rules omitting `labels` default to
  `['C']` (fail-closed); label `'B'` is recorded for audit.

**Why.** Upstream Progent permits every call when no policy is loaded
(`Progent/secagent/tool.py:575-577@5be7b63`) ⇒ this port enforces fail-closed deny-by-default.

#### Postconditions and Acceptance Criteria

**Postconditions:** tool calls execute only on explicit `allow` or verified approval matching
canonical `{tool, args}` `args_sha256`.

- AC-5.1 — missing, empty, or schema-invalid policy, unlisted tools, and non-JCS `NaN`/`Infinity`
  args all return `deny` with reserved `ruleId`.
- AC-5.2 — matching both `deny` and `allow` (or `approve` and `allow`) returns the stricter
  verdict (`deny > approve > allow`), with deterministic first-rule `ruleId` tie-breaking.
- AC-5.3 — `verifyApproval` returns `deny` with closed `reason` on mismatched `args_sha256`,
  different `tool`, empty `approverId`, or `approverId == agentActorId`.
- AC-5.4 — the Q10(г)-adapted policy (`admin.llm_configs.**`, declarative `deny_if` with
  `when_missing: 'ignore'`) denies `admin.llm_configs.patch`, `admin.llm_configs.keys.rotate`,
  `admin.tokens.mint`, `admin.system_settings.patch`, and nested `deny_fields`
  (`generation_prompt_override`, `review_prompt`). `missing_item` denies when `steps` omits
  `'guard_input'` or is non-array while allowing benign patches without `steps`. Tests also verify
  `args_schema_not`, `equals` (strict bool/int), and `matches`.
- AC-5.5 — session label `'A'` downgrades `allow` to `approve` on tools with label `'C'` or
  omitted `labels`.
- AC-5.6 — `args_schema` rejects wrong types, extra properties (when `additionalProperties: false`
  is set), non-boolean values (`"true"`, `1`) for boolean fields, and Python `True`/`False` for
  integer fields with `deny`.

### UC-6. Run library regression suite in CI

#### Actors and Preconditions

**Actors:** `inguard` repository CI pipeline; `eval-kit` (TS) / `eval_kit` (Python).

**Preconditions:** `promptfoo 0.126.0` runs in offline profile with deterministic stubs and
synthetic ONNX sidecar; committed baseline manifest lives in `eval/baseline.json`.

#### Main Scenario

1. CI runs unit tests and the shared golden corpus in TypeScript (`Node >= 22`) and Python
   (`Python >= 3.12`), plus isolated tarball/wheel/sdist install smoke tests.
2. CI runs `lintRulePack` in BOTH TypeScript and Python with ReDoS probes. The linter bans `\b`/`\B`
   on RU, `\p{...}`/`\P{...}`, bare `\w`/`\W`/`\d`/`\D`, inline flags, backreferences,
   variable-width lookbehinds, and length `> MAX_REGEX_LENGTH` (`512`).
3. CI executes `promptfoo` offline with the TS provider calling `runGuard` against the committed
   corpus and a stop-enabled evaluation policy.
4. `eval-kit` / `eval_kit` runs Unicode-safe `gradeCase` and computes recall, FPR, and
   `medium -> stop` rate with 95% Wilson intervals (`z = 1.959963984540054`).
5. CI compares metrics against `eval/baseline.json`, runs dependency advisory checks (`npm audit` +
   `pip-audit`), and publishes latency measurements.

#### Alternative Scenarios

- **A1. Target returns an empty response:** provider returns `{error}`, marking the case failed.

**Why.** In promptfoo, 132 of 138 graders treat an empty response as PASS (issue #11041) ⇒ without
an explicit `{error}` return, empty target failures pass CI.

#### Postconditions and Acceptance Criteria

**Postconditions:** CI report contains metrics with 95% Wilson intervals and regression status.

- AC-6.1 — zero positives caught in `eval/baseline.json` regress to misses.
- AC-6.2 — zero negatives in `eval/baseline.json` regress to false findings.
- AC-6.3 — under `PROMPTFOO_DISABLE_*` flags and `docker run --network=none` isolation, the local
  logging deny proxy reports zero outbound requests to `*.promptfoo.app` and `*.promptfoo.dev` and
  fails CI on any attempt.
- AC-6.4 — any RU rule with `\b`/`\B` fails `lintRulePack` in both TS and Python. Any rule with
  `\p{...}`/`\P{...}`, bare `\w`/`\W`/`\d`/`\D`, inline flags, backreferences, variable-width
  lookbehinds, or length `> 512` also fails.
- AC-6.5 — any rule failing the ReDoS probe fails `lintRulePack` in both TS and Python.
- AC-6.6 — an empty target response causes the `eval-kit` provider case to fail with `{error}`.
- AC-6.7 — `wilsonInterval` matches reference 95% Wilson bounds (including `total == 0`) and
  `gradeCase` scores Cyrillic positives and hard negatives without zeroing Cyrillic.

### UC-7. Score windows in the classifier sidecar

#### Actors and Preconditions

**Actors:** `httpDetector` client; `sidecarTokenizer` client; Python sidecar `inguard.sidecar`.

**Preconditions:** `--model-dir` holds a local ONNX model, `tokenizer.json`, and expected `sha256`
(a synthetic ONNX fixture in CI/dev; a local Horizon base `@678a931` mirror in production).

#### Main Scenario

1. Sidecar starts via `python -m inguard.sidecar --model-dir <dir>` and forces `HF_HUB_OFFLINE=1`
   internally before loading any library.
2. Sidecar verifies the model file `sha256` (and optional `tokenizer.json` `sha256`) against
   non-empty configuration. For Horizon base (`onnx/model_quantized.onnx`), the expected digest is
   `682d805f93f823d5a1ac73bd55808719c5489f14846faf20b97fd40dfc28b4be`.
3. Sidecar serves `GET /healthz`, `POST /v1/tokenize` accepting `{"texts", "return_offsets"?}` and
   returning `{"counts", "special_token_overhead", "offsets"?, "model_sha256"}` (with Unicode
   code-point `offsets`), and `POST /v1/score` accepting `{"windows"}` and returning `{"scores",
   "model_sha256", "latencies_ms"}`.

#### Alternative Scenarios

- **A1. Model/tokenizer digest mismatch, blank digest, or missing file:** sidecar exits non-zero
  and logs `model_sha256_mismatch` (for model or tokenizer digest failure) or `model_file_missing`.
- **A2. Request body exceeds `INGUARD_MAX_BODY_BYTES` (default `2 MiB`, including chunked bodies
  without `Content-Length`):** sidecar responds with HTTP `413`.
- **A3. Invalid JSON/schema, batch over limit (`INGUARD_MAX_WINDOWS` /
  `INGUARD_MAX_TOKENIZE_TEXTS`), or `/v1/score` window `> 1024` tokens:** sidecar responds fail
  closed with HTTP `400` (`window_exceeds_max_tokens` when oversized). `POST /v1/tokenize` accepts
  arbitrary unit lengths up to `INGUARD_MAX_BODY_BYTES` so `windows()` can split giant units.
- **A4. Optional bearer auth (`INGUARD_AUTH_TOKEN` set):** missing or mismatched `Authorization:
  Bearer` header on `/v1/tokenize` or `/v1/score` returns HTTP `401` (constant-time compare).
- **A5. Real Horizon mirror verification:** runs via an opt-in pytest target enabled only when
  `INGUARD_REAL_MIRROR_DIR` is set.

#### Postconditions and Acceptance Criteria

**Postconditions:** every successful `/v1/score` response includes window scores, `model_sha256`,
and per-window latencies.

- AC-7.1 — a tampered model or tokenizer file, blank digest, or missing file prevents sidecar
  startup with non-zero exit and `model_sha256_mismatch` / `model_file_missing`.
- AC-7.2 — sidecar enforces `HF_HUB_OFFLINE=1` internally and makes zero outbound network calls.
- AC-7.3 — `POST /v1/score` returns finite `scores` in `[0, 1]` and non-negative `latencies_ms`,
  each of length `len(windows)`, plus `model_sha256` matching the verified digest; `GET /healthz`
  returns `200` with `model_sha256`.
- AC-7.4 — oversized fixed-length and chunked request bodies both return HTTP `413`.
- AC-7.5 — sidecar integration tests pass on the synthetic ONNX fixture without downloading Horizon
  weights; the opt-in real-mirror test reports `SKIPPED` when `INGUARD_REAL_MIRROR_DIR` is unset.
- AC-7.6 — `POST /v1/tokenize` matches loaded Rust `tokenizer.json` counts (including `>= 2`
  consecutive spaces) and returns code-point `offsets` splitting a 2,500-token unit into
  `/v1/score`-accepted windows (`<= 1024` incl. special tokens); `POST /v1/score` returns HTTP
  `400` on `> 1024` tokens (`window_exceeds_max_tokens`), invalid JSON/schema, or batch overflow.
- AC-7.7 — when `INGUARD_AUTH_TOKEN` is configured, missing/wrong bearer tokens return HTTP `401`
  and matching `authToken` returns HTTP `200`.

<!-- contract:acceptance -->

## 6. Non-Functional Requirements and v1 Release Acceptance

### Security

- The library stores no LLM provider API keys; consumers pass `JudgeTransport`.
- `AuditRecord` never contains raw input text or raw `nonce`; quotes are stored as `quote_sha256`
  and nonces only as `nonce_sha256`.
- Sidecar loads models only from local directories after `sha256` verification; `pickle` and
  `trust_remote_code` are prohibited; optional `INGUARD_AUTH_TOKEN` enforces constant-time bearer
  auth.
- The library makes no network calls outside the configured sidecar URL (with redirects blocked and
  `http:`/`https:` only) and consumer transport.

### Compatibility and Packaging

- TypeScript / Node: `Node >= 22`, dual ESM and CJS builds, subpath exports `inguard/<pkg>`
  (`camelCase` APIs).
- Python: `Python >= 3.12`, package `inguard` (`snake_case` modules including `inguard.eval_kit`)
  with optional extra `inguard[sidecar]`.
- Shared wire JSON in `schemas/` and YAML policies use `snake_case`; all offsets use Unicode code
  points; canonical hashes use RFC 8785 (JCS).
- v1 supports installation from git tags and local tarballs/wheels (`npm pack`, `python -m build`,
  including bundled `schemas/` and `assets/`).

### Performance

- No hard latency or RSS gate is imposed on 1 vCPU in v1 (decision D-10).
- CI publishes per-window sidecar latency and detector-free library overhead.

**Why a Python sidecar.** Horizon JS tokenization diverges from Rust/Python on runs of `>= 2`
spaces (`[139, 235344]` vs `[235248, 975]`, [report.md](../../reference/report.md) Q10(е)) ⇒ moving
inference and exact tokenization to a Python sidecar preserves probe-baseline parity.

### Constraints and Assumptions

- Horizon classifier window length must not exceed `1024` model tokens (including special tokens).
- Classifier threshold `0.5` is a starting hypothesis pending PROT-001 measurement.
- L1 rule hits and classifier prefilter hits (`severity = null`) escalate windows to the judge and
  never trigger `mark` or `stop` directly.
- [dataset.jsonl](../../reference/probe/dataset.jsonl) is a smoke regression corpus, not a `stop`
  acceptance gate.
- Consumer `JudgeTransport` supports JSON Schema structured output.

### TASK 001 Acceptance Gate

Release v1 is accepted when all of the following hold:

- all acceptance criteria AC-1.1 through AC-7.7 pass;
- ported owner modules (`normalize`, `grounding`/`verifySpan`, `protocol-check` drop semantics,
  `redos`, `decide`, `secrets`, `sanitizeMarkdownText`, canaries, and pin/canary test patterns)
  include adapted passing tests;
- shared golden corpus passes identically on TypeScript (`Node >= 22`) and Python (`>= 3.12`);
- ESM/CJS (`npm pack`) and Python (`python -m build` wheel and sdist) artifacts install and pass
  smoke tests in isolated temp environments outside the repository tree;
- CI dual-runtime rule linter, offline `promptfoo` suite, dependency advisory checks, and
  `/security-audit` pass with `0` `CRITICAL`/`HIGH` findings and zero unmitigated advisories.

<!-- contract:open-questions -->

## 7. Open Questions (Non-Blocking for v1)

- **OQ-4** — Does Gemma ToU restrict distributing the mmBERT tokenizer with `inguard`? Blocks:
  bundling Horizon weights with `inguard` distribution packages (does not block v1). Owner: legal.
- **OQ-7** — Which production model will serve as the consumer judge? Blocks: enabling `stop` in
  consumer policy (does not block v1). Owner: PROT-001 measurement.
