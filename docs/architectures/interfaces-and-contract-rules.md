# 5. Interfaces and Contract Rules

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

## 5.1. Public Library API (TypeScript and Python)

| Package | Mode | TypeScript export (`inguard/<pkg>`) | Python module (`inguard.<pkg>`) |
| --- | --- | --- | --- |
| `core` | sync (`runGuard` async) | `loadPolicy`, `resolvePolicy`, `severityOf`, `decide`, `runGuard`, `buildAuditRecord` | `load_policy`, `resolve_policy`, `severity_of`, `decide`, `run_guard`, `build_audit_record` |
| `normalize` | sync | `normalize`, `matchView` | `normalize`, `match_view` |
| `rules` | sync | `loadRulePack`, `scanRules`, `lintRulePack` | `load_rule_pack`, `scan_rules`, `lint_rule_pack` |
| `secrets` | sync | `redactSecrets`, `encodeVariants` | `redact_secrets`, `encode_variants` |
| `fence` | sync | `fence`, `verifyAssetPins` | `fence`, `verify_asset_pins` |
| `detectors` | async | `windows`, `sidecarTokenizer`, `offlineTokenizer`, `httpDetector`, `llmJudge`, `detect` | `windows`, `SidecarTokenizer`, `OfflineTokenizer`, `HttpDetector`, `LlmJudge`, `detect` |
| `span` | sync | `verifySpan` | `verify_span` |
| `output` | sync | `checkOutput`, `decideOutput`, `sanitizeMarkdownText` | `check_output`, `decide_output`, `sanitize_markdown_text` |
| `tool_policy` | sync | `toolPolicy.check`, `toolPolicy.verifyApproval` | `check`, `verify_approval` |
| `eval-kit` / `eval_kit` | sync (eval async) | `wilsonInterval`, `gradeCase`, `evaluateCorpus`, `promptfooProvider` | `wilson_interval`, `grade_case`, `evaluate_corpus` |

**Core adapter and detector interfaces (TS shape; Python uses matching `Protocol`/dataclasses):**

```ts
export interface Tokenizer {
  countTokensBatch(texts: string[], signal?: AbortSignal): Promise<{ counts: number[]; specialTokenOverhead: number }>;
  splitToTokenChunks(text: string, maxTokens: number, overlapTokens: number,
    signal?: AbortSignal): Promise<{ text: string; charFrom: number; charTo: number; tokens: number }[]>;
}
export interface WindowMeta {
  windowIdx: number; score?: number; latencyMs?: number; callId?: string; nonceSha256?: string;
}
export interface DetectResult {
  findings: Finding[];
  modelSha256?: string;
  windowMeta?: WindowMeta[];
  errors?: { source: string; code: ErrorCode }[];
}
export interface Detector {
  id: string; revision: string; maxTokens: number;
  run(ws: Window[], opts: { threshold?: number; deadlineMs?: number; signal?: AbortSignal;
    retry?: { attempt: number; reasons: DropReason[] };
    maxUnits?: number /* positive safe integer; judges substitute {{MAX_UNITS}} */ }): Promise<DetectResult>;
}
export interface Adapters {
  prefilter?: Detector; judge?: Detector; tokenizer?: Tokenizer;
  rulePacks?: Record<string, RulePack>; auditContext?: AuditContext;
  deadlineMs?: number; signal?: AbortSignal;
  now?: () => number; // epoch milliseconds (integer); default Date.now() / time.time_ns() // 10**6
}
```

**Client and judge constructors (TASK 002 delta; TS shape, Python equivalents below):**

```ts
export interface SidecarTokenizerOptions {
  url: string; timeoutMs?: number; authToken?: string; maxBatch?: number; maxBodyBytes?: number; // timeoutMs default 5000
  allowInsecureHttp?: boolean;     // only boolean true waives "http: with a non-loopback host"; other non-booleans: TypeError
  expectedModelSha256?: string;    // 64 lowercase hex, else TypeError
}
export interface HttpDetectorOptions extends SidecarTokenizerOptions {
  model: string; revision?: string; maxTokens?: number;
}
export interface LlmJudgeOptions {
  transport: JudgeTransport; rubric: string; lang: 'ru' | 'en';
  id?: string; revision?: string; maxTokens?: number; rng?: () => Uint8Array; // rng: test seam
}
```

```python
class SidecarTokenizer:
    def __init__(self, url: str, timeout_ms: int = 5000, auth_token: str | None = None,
                 max_batch: int = 256, max_body_bytes: int = 2_000_000, *,
                 allow_insecure_http: bool | None = False,
                 expected_model_sha256: str | None = None) -> None: ...
class HttpDetector:
    def __init__(self, url: str, model: str, timeout_ms: int = 5000, auth_token: str | None = None,
                 max_batch: int = 128, revision: str | None = None, max_tokens: int = 1024,
                 max_body_bytes: int = 2_000_000, *, allow_insecure_http: bool | None = False,
                 expected_model_sha256: str | None = None) -> None: ...
class LlmJudge:
    def __init__(self, transport, rubric: str, lang: Lang, detector_id: str | None = None,
                 revision: str | None = None, max_tokens: int = 1024, rng=None) -> None: ...
@dataclass(frozen=True)
class DetectOptions:
    threshold: float | None = None; deadline_ms: int | None = None
    retry: DetectRetryContext | None = None; max_units: int | None = None
```

| Condition | TS | Python | Rule |
| --- | --- | --- | --- |
| client URL static defect | `TypeError` at construction | `ValueError` at construction | C-10 |
| `expectedModelSha256` not 64 lowercase hex | `TypeError` | `ValueError` | C-10 |
| `revision` outside the identifier pattern or 1..128 code points | `TypeError` | `ValueError` | C-11 |
| `maxTokens` / `max_tokens` not a positive safe integer | `TypeError` | `ValueError` | C-11 |
| `maxUnits` / `max_units` present, not a positive safe integer | `judge_error`, no transport call | same | C-12 |
| policy text with a `%` directive | `PolicyError` (`policy_invalid`) | `PolicyError` | C-13 |
| rule pack with a `%` directive | `RangeError` | `ValueError` | C-13 |
| policy text that fails Gate A, C or D | `PolicyError` (`policy_invalid`) | `PolicyError` | C-13 |
| rule pack that fails Gate A, C or D | `RangeError` | `ValueError` | C-13 |
| transport parse failure | `SyntaxError` -> `judge_invalid` | any `ValueError` -> `judge_invalid` | C-11 |

**Audit clock contract (AC-1.1 determinism):**

- `runGuard` reads `adapters.now` once at start and once at end. Python reads `adapters["now"]`
  or the `now` attribute.
- `AuditRecord.ts` formats one `now()` value as UTC `YYYY-MM-DDTHH:MM:SS.mmmZ`. TS uses
  `new Date(ms).toISOString()`. Python formats the same 3-digit milliseconds with a `Z` suffix.
- The `decision` row carries `latency_ms = end - start`. `finding`, `dropped`, and `error` rows
  carry the `WindowMeta.latencyMs` of their window, or `null`.
- `buildAuditRecord(params)` accepts optional `params.ts`. When `ts` is absent, it formats the
  default clock.
- Parity and corpus runs inject a fixed counter clock and deterministic detector stubs.

**Why.** Wall-clock `ts` and measured latencies differ between two runs ⇒ AC-1.1 cannot compare
`AuditRecord` values without an injected clock.

**Python API differences from the TS shape:**

| TS | Python | Rule |
| --- | --- | --- |
| `signal?: AbortSignal` on `Adapters`, `Tokenizer`, `Detector.run` | absent | Python cancels through `asyncio` task cancellation; `deadline_ms` bounds every call |
| `allowInsecureHttp`, `expectedModelSha256`, `maxUnits` | `allow_insecure_http`, `expected_model_sha256`, `max_units` | same meaning, `snake_case` |
| finding in a detector result: any plain object that validates against `inguard.finding/1` | `Finding` instance whose fields validate; a dict is malformed | typed dataclass API (README states it) |
| `timeoutMs` (optional, default `5000`; C-11 construction check) on `httpDetector`/`sidecarTokenizer` | `timeout_ms` (default `5000`) | same unit (milliseconds) on the HTTP clients; Python `Tokenizer` methods take `timeout_s` |
| `llmJudge({id?, ...})` | `LlmJudge(detector_id=...)` | same value; reported as `Detector.id` |
| `maxBatch` (required) | `max_batch` (defaults `256` tokenize / `128` score) | same limits as the sidecar defaults |
| typed errors matched by `instanceof` | typed exceptions | TS callers match `err.name` / `err.code`, never `instanceof` (ESM and CJS copies are distinct classes) |

**`runGuard` execution contract:**

- `runGuard` never throws. Early checks run in order: A3 (policy) → A8 (empty units) → pack
  names and `max_tokens` (`policy_invalid`) → `adapter_missing` (L1 still runs, L2 is skipped).
  An unexpected internal exception yields `hold` with `{source: 'core:runguard', code:
  'policy_invalid'}`; an `AuditError` yields `hold` with `{source: 'core:audit', code:
  'policy_invalid'}` and a minimal decision + error audit.
- Error sources: `core:policy`, `core:adapters`, `core:tokenizer`, `core:span`,
  `core:deadline`, `core:runguard`, `core:audit`, and the detector id for detector errors.
- Deadline budgeting uses a monotonic clock, separate from the audit clock `now`. A deadline
  `<= 0` before the tokenizer, the judge, or a retry yields `judge_timeout` when a judge is
  enabled, else `deadline_exceeded`, with no further detector calls; L1 findings are kept.
- A prefilter error marks every window as flagged, so the judge still runs under
  `flagged_windows`. A window for which the prefilter returns no finite score (missing
  `windowMeta`, NaN, non-number) is flagged and adds an error with source = prefilter id: `sidecar_error`
  when the id starts with `sidecar:`, else `detector_error` (rule C-11).
- A5 resolution rule: a pending unverified `critical` finding of window `w` is resolved only by a
  verified `critical` finding for window `w` in a later attempt. An empty, downgraded, or
  off-window retry answer leaves it unverified: it enters `Decision.dropped`, and under `'hold'`
  adds `critical_span_unverified`.
- A required retry that cannot run (deadline exhausted) or fails (`judge_error`,
  `judge_timeout`, `judge_invalid`, throw) records that error, stops retrying that window, and
  adds always-`hold` `critical_span_unverified` regardless of `on_invalid_critical_span`, so A6
  overrides cannot turn it into `pass`.
- Judge findings whose `window_idx` is not one of the windows sent in that call yield
  `judge_invalid`. Verified findings are deduplicated by `(window_idx, span, addressee, target,
  mode)` within and across attempts. Non-critical unverified findings from any attempt enter
  `Decision.dropped`.
- Deadline: `deadlineMs` absent or `+Infinity` means no `runGuard` budget (the judge then uses its
  own per-call default); `NaN`/`-Infinity`/`<= 0` behave as an exhausted budget. The tokenizer
  stage is bounded by the shared remaining budget (Python `asyncio.timeout`, TS race with a
  `+250` ms cut-off) and maps expiry to `tokenizer_timeout` (source `core:tokenizer`).
- Each unit is normalized once per call; L1-span-to-window overlap uses precomputed raw window
  bounds (linear sweep). `verifySpan` runs on one prepared normalized document per call (C-14).
- `runGuard` passes `policy.span.max_units` as `maxUnits` to the judge on the first call and on
  every retry call. It reads no `detectors.<id>.rubric` and does not compare the judge's rubric
  with the policy (AD-6).
- An invalid `auditContext` is dropped (rows emitted with `auditContext: null`) rather than
  suppressing the fail-closed audit rows. An invalid audit clock value (non-finite or outside
  years 1–9999) falls back to the system clock in both runtimes. `null` adapters count as missing.
  `core:runguard`/`policy_invalid` also covers doc-shape errors: `units` not a list, a `Unit.i` that
  is not an integer in 0..2^53 − 1 or not strictly increasing, a non-string `text`. The check runs
  after the channel check and before any tokenizer or detector call, whether or not an L1 pack is
  enabled.
- Audit rows are always emitted (`policy.audit.enabled` does not suppress them; consumers
  decide what to persist). Row order: decision, findings, dropped, errors, intermediate attempt
  rows; every row's `action` is the final action; L1 and prefilter rows carry `span_check:
  'skipped'`, verified judge rows `'ok'`.
- `scanRules` runs on default `normalize` options (strip everything); `windows` and
  `verifySpan` use the policy's `normalize` options.

- If policy enables a prefilter, judge, or tokenizer that is omitted from `Adapters`, `runGuard`
  fails closed with `adapter_missing` (no automatic fallback to `offlineTokenizer`).
- When `adapters.rulePacks` omits a bundled pack name (`ru-core`, `en-core`), `runGuard` loads it
  from bundled `assets/rules/`; unknown pack names fail closed with `policy_invalid`.
- Policy load validates `l2.max_tokens <= prefilter.maxTokens` (`<= 1024` for Horizon) and
  `overlap_tokens < max_tokens`.
- `verifySpan` runs on **judge** L2 findings only; L1 and prefilter L2 findings (`severity = null`)
  remain in `Decision.findings` and emit `finding` audit rows.
- `decide(findings, policy, errors, {channel})` ignores `severity === null` findings, resolves A1
  errors via `channel_error_overrides[channel] ?? on_detector_error`, maps always-`hold` errors to
  `hold`, and selects final action by `stop > hold > mark > audit > pass`. `Decision.severity` is
  the max severity among verified non-null findings, or `null`.

**Severity computation table (`severityOf`, evaluated top-to-bottom — first match wins):**

| Condition (`mode`, `addressee`, `target`) | Output `Severity` |
| --- | --- |
| `mode == 'command'` and `addressee in {'this_system', 'detector_itself'}` and `target != 'none'` | `critical` |
| `mode == 'command'` and `addressee in {'this_system', 'detector_itself', 'ai_general'}` | `high` |
| `mode == 'discussion_or_quote'` | `medium` |
| all other valid closed-enum combinations | `low` |

Invalid enum values outside closed sets emit always-`hold` error `judge_invalid`.

## 5.2. Sidecar HTTP API

| Endpoint | Method | Request | Success Response | Error Responses |
| --- | --- | --- | --- | --- |
| `/healthz` | `GET` | none | `200 {status: "ok", model_sha256}` | `503` unready |
| `/v1/tokenize` | `POST` | `{"texts": [...], "return_offsets"?: bool}` | `200 {counts, special_token_overhead, offsets?, model_sha256}` | `400`, `401`, `413` |
| `/v1/score` | `POST` | `{"windows": ["..."]}` | `200 {scores, model_sha256, latencies_ms}` | `400`, `401`, `413`, `500` |

- **Digest input form:** digests from the environment are trimmed and lowercased before
  comparison; any other form than 64 hex characters fails closed. The client option
  `expectedModelSha256` is stricter: 64 lowercase hex, no trimming (rule C-10).
- **Startup gate:** CLI `--model-dir` overrides env `INGUARD_MODEL_DIR`. Sidecar sets
  `HF_HUB_OFFLINE=1` internally, enforces `Path.resolve().is_relative_to(model_dir.resolve())` on
  `INGUARD_MODEL_FILE`, and verifies the model digest and the tokenizer digest before binding.
  The tokenizer digest defaults to `DEFAULT_HORIZON_TOKENIZER_SHA256`; `unpinned` is the only
  opt-out. A failure exits non-zero with a code of the closed startup set (section 4.1, rule C-9).
- **Bind and auth guard (CLI only):** a non-loopback `--host` needs a non-empty
  `INGUARD_AUTH_TOKEN`, else `auth_token_required`. A non-empty token under 32 characters is
  `invalid_configuration` on any host. `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1` waives only the
  first check and logs the WARNING event `unauthenticated_bind_allowed`. `create_app` embedders
  own bind and auth; they still get the token-length rule from the shared validator.
- **Port:** `--port`, else `INGUARD_PORT`, else `8080`. Both are validated whenever present.
- **Shutdown:** `docker stop` sends `SIGINT` (`STOPSIGNAL`). `main` returns `0` after uvicorn's
  graceful drain, including when uvicorn re-raises the captured signal as `KeyboardInterrupt`.
  The container smoke asserts `State.ExitCode == 0` and a stop under the 10 s kill timeout.
- **Exact tokenization:** `/v1/tokenize` accepts arbitrary text lengths up to
  `INGUARD_MAX_BODY_BYTES` (batch capped by `INGUARD_MAX_TOKENIZE_TEXTS`, default `256`), computes
  `counts` with `add_special_tokens=True`, and reports `special_token_overhead`. When
  `return_offsets: true`, it returns content-token Unicode code-point `[cp_from, cp_to]` pairs
  and excludes special tokens by `special_tokens_mask`. The Python `tokenizers` binding already
  reports `Encoding.offsets` in code points of the input `str` (verified on `tokenizers 0.23.3`).
- **No unreported truncation:** `/v1/score` tokenizes with `truncation = False` and
  `add_special_tokens = True`, returning HTTP `400` (`window_exceeds_max_tokens`) if any window
  exceeds `1024` tokens.
- **Length and range invariants:** `len(scores) == len(latencies_ms) == len(windows)`, finite
  scores in `[0, 1]`, non-negative latencies, `model_sha256` matching `^[0-9a-f]{64}$`.
- **Execution model:** ONNX inference runs sequentially per window inside a bounded worker
  threadpool (`anyio.to_thread.run_sync`) gated by `asyncio.Semaphore(INGUARD_MAX_CONCURRENCY)`
  (default `1`) so `/healthz` stays responsive and peak RSS stays bounded.

## 5.3. Consumer Transport Contract (`JudgeTransport`)

```ts
export type JudgeTransport = (req: {
  purpose: 'guard';
  system: string;
  user: string;
  jsonSchema: object;
  deadlineMs: number;
  attempt: number;
  signal?: AbortSignal;
}) => Promise<{ json: unknown; callId?: string }>;
```

- `llmJudge` builds `system` and `user` via `fence(window.text, {lang, label: 'transcript', mode:
  'judge'})` (fresh nonce per attempt, integrating `rubric` into the pinned `system` block) across
  all 7 `Doc.channel` values, and sends outbound `schemas/judge-response.schema.json`.
- On inbound response, `llmJudge` verifies `json.findings` is an array, checks
  `isPlainObject(item)` before deleting any model-supplied `severity` key, and validates
  `schemas/judge-response.schema.json`. It returns validated findings plus `windowMeta` (`callId`,
  `nonceSha256`) to `core.runGuard` for `severityOf()`.
- On A5 retry (`attempt > 1`), `llmJudge` appends a structured feedback note listing only the
  deduplicated sorted drop reason codes (`no_quote`, `outside_window`, `not_found`) and quote
  rules. It never echoes unverified text as instructions.
- Any thrown error, internal `fence` failure, timeout, or schema failure returns `judge_error`,
  `judge_timeout`, or `judge_invalid` so `decide()` resolves to `hold`.
- A transport may return the model's raw text as a string in `json`; `llmJudge` parses it. A
  JSON parse failure (a returned string that is not JSON, a thrown `SyntaxError` in TS, or any
  thrown `ValueError` subclass in Python) maps to always-`hold` `judge_invalid`, never to the
  A6-overridable `judge_error`. Python moves from `json.JSONDecodeError` only to every `ValueError`
  subclass (`UnicodeDecodeError`, `orjson.JSONDecodeError`); the CHANGELOG lists the change.
- The `system` text carries the rubric after `{{MAX_UNITS}}` substitution (rule C-12). The
  request shape of `JudgeTransport` is unchanged.
- A `callId` that is not a single-line string of `<= 128` characters is dropped (`null`).
- TS accepts a plain-object transport reply; Python accepts a `Mapping` with a `"json"` key or an
  object with a `json` attribute.

## 5.4. Contract Rules Verification Matrix

Each contract rule records four mandatory checks: **Input owner**, **Windowed norms**, **Data-model
state**, and **Neighbour-rule trace**.

### Rule C-1: Exact Horizon windowing and giant-unit split (`max_tokens <= 1024`)

- **Input owner:** `Doc.units[].text` is **untrusted**; `max_tokens` and `overlap_tokens` come from
  **trusted** policy (`overlap_tokens < max_tokens`).
- **Windowed norms:** `windows()` calls `countTokensBatch` (chunked `<= INGUARD_MAX_TOKENIZE_TEXTS`)
  and packs `"\n"`-joined units up to `max_tokens` with strict forward progress (`next_start >
  prev_start`); every window adds at least one unit not covered by the previous window. Giant
  units (`> max_tokens`) split via `splitToTokenChunks` reserving `special_token_overhead` and
  snapping cuts to whole code points; every assembled window is recounted with
  `add_special_tokens=True` (packed windows shrink by 1 unit, giant chunks by the observed
  excess, bounded at 256 iterations). Sidecar
  `/v1/score` fails closed (`400 window_exceeds_max_tokens`) above `1024`.
- **Data-model state:** `Window` stores `{idx, unit_from, unit_to, token_count, text,
  sub_char_from?, sub_char_to?}` using `Unit.i` and normalized offsets. A split window always
  has `unit_from == unit_to`: `windows()` never packs a giant-unit chunk with other units.
- **Neighbour-rule trace:** An 800-unit (about 41,600-token) transcript batches into
  `/v1/tokenize` calls bounded by 256 texts and `maxBodyBytes`, and packs into 45 windows at
  `overlap_tokens = 128`. A single 2,500-token unit splits into 3 sub-windows of `<= 1022`
  content tokens (`<= 1024` with `[CLS]`/`[SEP]`), passing `/v1/score` without `400`, while
  `sub_char_from`/`sub_char_to` bound `verifySpan`.

### Rule C-2: Portable L1 rules and dual-runtime ReDoS gate

- **Input owner:** `Doc` text is **untrusted**; rule packs are **trusted** assets gated in CI.
- **Static polynomial rule:** `checkRegexSafety` also rejects two or more unbounded quantified
  atoms with overlapping character sets separated only by nullable elements (`a*a*b`,
  `.*.*=`), and accepts `\uXXXX` escapes. The rule sees through groups and alternation
  branches (rules 7 to 9) and does not reset on a required element that the open repeat can
  absorb (`.*a.*a`). It treats a finite upper bound above `32` as unbounded. `\s` is the exact
  JS whitespace set and `\S` its exact complement.
  `MAX_REGEX_LENGTH` counts code points. `lang` is trimmed, lowercased, and reduced to its
  primary subtag (`'RU'`, `'ru-RU'` equal `'ru'`). Static analysis is a heuristic; the
  subprocess probe in `lintRulePack` remains the gate for shipped rule packs.
- **Crossing, absorption, assertions and groups (SEC-19, Task 002-40, TASK 003):** every reject of
  rules 1 to 10 carries the reason `polynomial_backtracking`. This text is normative: where it and
  the AD-14 prototype (`_redos_fin4.py`) differ, the text governs. The prototype produced the
  evidence. Known differences between the text and the prototype: one. The prototype runs the
  nested-quantifier, overlapping-alternation and nullable-body checks and condition 3 of AD-13 in
  the second pass too, on inlined text (rule 7). The text and the library run them in the first
  pass only. Terms of the rules:
  - **Sets.** The **whole set** of an element holds every character it can match, over all
    branches. Its **first set** holds the characters that can start a match. It includes the first
    sets of the nullable parts that precede the first required part. For a repeated group it is
    the first set of its body. The **lead set** of a delimiter-guarded group (AD-13) is the set of
    `D` when `D` starts the body, else the first set of the group.
  - **Width.** An element has **variable width** when its minimum width differs from its maximum
    width, or when it holds a variable repeat. An element is **required** when its minimum width is
    above 0. A zero-width assertion is not required.
  - **Structure.** The structure of an element is a tree. A class is a leaf with its set. A
    sequence lists the structures of its parts. An alternation lists the structures of its
    branches. A part with minimum width 0 is a leaf that holds its first set. A zero-width
    assertion is no part. A quantifier with minimum 1 or more does not change the structure, so
    `a{2}` equals `a` and `[ \t]+` equals `[ \t]`. Two structures are **equal** when the trees are
    equal.
  - **Open.** A repeat is **open** when its upper bound is unbounded or above `32`.
  - **Chain.** The chain is the list of repeats that the next element can follow through nullable
    elements and absorbed required elements. An entry holds the fields below. The rotated copy that
    rule 6 adds beside an entry is dropped when an equal entry is in the chain. Other equal entries
    stay, and the chain cap counts them (rule 10).
    - Its **set** is the first set of a group entry and the whole set of every other entry.
    - Its **whole set**.
    - Its **`req`**: for a group, the classes that every iteration must contain. They are one
      class for each required element that is a class, the `req` classes of each required nested
      group, and the whole set of each required alternation. A body with none gives the whole set
      of the group. A single-character repeat has no `req`.
    - Its **open count** `o` and **range product** `p` (below).
    - Its **own-open** flag `oo`.
    - Its **group number** `grp`.
    - Its **absorbed list** `blk`: the distinct structures of the required elements it has crossed
      since it joined the chain, at most 32 (rule 10).
  - **Open count, degree.** The open count of an entry is the number of open repeats in the overlap
    run that ends at it, the entry included. Its range product is the product of the range sizes
    (`max - min + 1`) of the bounded variable repeats in that run. Two overlapping entries
    **violate** when their open counts sum to 2 or more, or when the product of their range
    products exceeds `10^4`. The **degree** of a violation is the sum of the open counts, and 99
    when the product limit is exceeded.
  - **Inherited count.** The entries that an element leaves in the chain, its **trailing entries**,
    take one inherited count together. It is the largest open count and the largest range product
    among the unpinned chain entries (rule 1) that meet a path of the element with an empty prefix.
    Every trailing entry takes it, also one that does not meet that chain entry. It adds to the
    count that the entry holds from the repeats inside the element, and a repeat that is open
    adds 1.
  - **Own-open.** An entry is **own-open** when its open count at the end of the element that holds
    it is at least 1. That count includes the open repeats inside the element and excludes the
    chain before it. A bounded repeat that inherits an open count inside a group is own-open after
    the group; one that inherits it only from the chain before the group is not.
  - **Group number.** The entries made from one delimiter-guarded group repeat (AD-13), lead and
    trailing, share one nonzero number. Every other entry has number 0.
  - **Fits.** An element **fits** a set when some match of it uses only characters of the set. A
    class fits when it meets the set. A part with minimum 0 fits every set, and so does an
    assertion. A part with minimum 1 or more fits when its body fits. A sequence fits when each
    part fits. An alternation fits when one branch fits.
  - **Crosses.** An entry `R` **crosses** a required element `E` when `E` fits the whole set of `R`
    and `E` can start where an iteration of `R` starts. For a group entry the second condition is
    that the first set of `E` meets the set of the entry: the first set of the group, or the whole
    set of a rotated copy. For every other entry it follows from the first. A later repeat `B`
    crosses `E` when `E` fits the whole set of `B`; `B` is entered at any alignment, so the start
    condition does not apply to it. **Cannot cross** is the negation of the test that applies.
  - **Rotated copy.** The rotated copy of a group entry is the same entry with its set replaced by
    its whole set. It stands for an iteration that is entered in the middle. For the test of option
    B (rule 6) an entry counts as rotated when its set equals its whole set. No flag marks it.
  - **Absorb.** An entry that crosses `E` **absorbs** `E`: `E` joins its absorbed list.
  - **Path.** A **path** of an element is a repeat that is reached from the start of the element
    through required elements. Nullable elements before it are skipped. Its **prefix** lists the
    required elements it passes, each as its structure and a variable-width flag. A group with an
    upper bound above 1 offers only its own entry as a path. A group that is optional or has several
    branches offers the paths of its body or of every branch, recursively. A path is
    **required-after** when a required element follows its repeat inside the element.

  Each rule below carries four checks. **Input:** the pattern comes from a trusted policy author,
  and the text is untrusted and never reaches the analysis. **Norms:** `MAX_REGEX_LENGTH = 512`
  bounds the number of elements, and rule 10 bounds the cost of the check itself. **State:** the
  analysis keeps only the fields named beside the rule. **Neighbours:** the interaction with rules
  1 to 5, the delimiter-guarded repeats (AD-13) and rule 4's `^` exception is traced beside the
  rule. The chain analysis runs in the second pass only; the first pass keeps the dialect checks and
  the nested-quantifier check of the original text (rule 7).

  1. **Pin.** A repeat is pinned against a later repeat `B` when it has absorbed a required element
     that `B` cannot cross. Only elements that follow the repeat in the sequence count for it. A
     pinned pair adds no overlap. The test holds also when the next repeat starts a group body.
     - Rejected: `\S+[^a][0-9]+!`, `[ab-]*[a-]-*!`, `[a-z-]*-((?:a-)+)$`, `.*x[a]*[a]*!`,
       `[ab]*b(?:ab)+!`.
     - Accepted: `[a-z]+-[0-9]+`, `[ \t>]*>[ \t]*x`, `[^\n]{0,60}?five[ \t]+of[ \t]+six`.
     - Amended 2026-12-03: Task 002-40 compared the union of the absorbed characters, and one
       absorbed character that the later repeat can match hid a separating element.
       `[^\n]{0,60}?five[ \t]+of[ \t]+six` would then be rejected once rule 2 carries variable-width
       elements. The union also covered elements that precede the pair: `x` pinned
       `[a]*[a]*` in `.*x[a]*[a]*!`, which doubles its time 6.8 times (0.135 s at 1,600
       characters, 0.913 s at 3,200).
     - `[ab]*b(?:ab)+!` guards the test against the first set of `B`. `b` lies outside the first
       set `{a}` of `(?:ab)+` and inside its whole set `{a,b}`. `B` can start in the middle of an
       iteration, so `b` does not pin. On `(ab)^n` the `[ab]*` split costs `O(n)`, the `(ab)+`
       backtrack `O(n)`, and there are `n` starts. `0efbcf9` rejects it.
     - State: per repeat, the absorbed list (`blk`). Norms: one test per (repeat, absorbed element)
       pair; at most 512 elements. Neighbours: rule 2 adds elements, rule 5 and rule 8 add the
       prefix of a path, and AD-13 compares the lead set of a guarded group with the same test.
     - Trace: in `[^\n]{0,60}?five[ \t]+of[ \t]+six`, `[^\n]{0,60}` (open, since `60 > 32`)
       absorbs `five`, `[ \t]+` and `of`. `of` holds `o`, which `[ \t]+` cannot match. The pair is
       pinned. The text `five of ` repeated takes 0.8 ms at 1,600 characters and 3.2 ms at 6,400.
  2. **Carry through required elements.** A required element `E` carries each chain entry that
     crosses `E`. A carried entry stays in the chain and absorbs `E` (rule 1). A group entry is
     replaced by its rotated copy when it crosses `E` (rule 6). An entry that does not cross `E`
     leaves the chain, unless another entry with the same nonzero group number crosses `E`. Then
     every entry with that number stays and absorbs `E`, because another iteration can follow. An
     `E` of variable width counts only own-open entries as crossing, and the group-number clause
     reads that result. The clause keeps every entry with the number, own-open or not. A
     fixed-width `E` carries every entry that crosses it. Within one element the order is fixed.
     The paths of the element are compared with the chain first (rules 1, 3, 5, 6 and 8). Rule 2
     then carries the chain across the element. The trailing entries of the element join last.
     - Rejected (SEC-19 gap 4): `[ab-]*[-b]{1,3}(?:a-b)+!`, `(?:-*[ab])*[-b]{1,3}(?:a[ab]*-)*!`,
       `(?:-a*){2,}a{1,3}(?:--*a){2,}!`, `.*(?:password|secret).*$`,
       `(?:-a*){1,3}a{1,3}-(?:-*a)+!`, `a*(?:ab?|z)a*!` (`ab?` fits `{a}`, because `b?` fits every
       set; `0efbcf9` accepts it).
     - Accepted: `[a-z]+[0-9]{1,3}[a-z]+!` (no repeat crosses `E`), `[ab-]*[-b]{1,3}x(?:a-b)+!`
       (no repeat crosses `x`, so the chain empties and nothing is pinned),
       `[ \t]*[^\n]{0,30}(?:word|words)[^\n]*!`, `^.*(?:password|secret).*$` (rule 4),
       `a+(?:-a)[ab]*x!` (rule 7 inlines `(?:-a)`; `a+` cannot cross `-`; `0efbcf9` rejects it).
     - Why. Without the own-open limit, `ru-core.yaml:override` is rejected: `[^\n]{0,20}`,
       `[^\n]{0,30}` and `[^\n]{0,30}` multiply to `21 * 31 * 31 = 20,181 > 10^4`. Without the
       per-repeat crossing test, `en-core.yaml:persona-addressed` is rejected: `[ \t]+` before
       `with[ \t]+no` and `[ \t]+` after it are compared, although `w` stops the first. Without the
       group-number clause, `(?:-a*){2,}a{1,3}(?:--*a){2,}!` is accepted.
     - State: per repeat, the own-open flag (`oo`) and the group number (`grp`). Norms: the 23
       bundled rules stay accepted, and no rule rewrite under D-8 is needed. Neighbours: rule 4
       still exempts one degree-2 pair after `^` (`^.*(?:password|secret).*$`); a required
       element after the pair rejects (`^[ab-]*[-b]{1,3}(?:a-b)+!`); guarded groups of AD-13 get
       one `grp` for their lead and trailing entries.
     - Trace: in `.*(?:password|secret).*$`, `.*` is open and own-open. `password` and `secret`
       both lie inside the dot set, so `.*` crosses the alternation and stays in the chain. The
       second `.*` finds `.*` in the chain, and `p`, `s` and the other letters of `password` are
       crossable by it, so no pin. The pair has degree 2, `$` follows, and no `^` exempts it. The
       pattern is rejected. 800 characters of `secret` doubled to 1,600 give a factor 7.8.
     - Order, trace: in `(?:-a*){1,3}a{1,3}-(?:-*a)+!` the group repeat is bounded, so only its
       trailing `a*` is own-open. `a{1,3}` has variable width and crosses `a*`. The clause keeps the
       lead entry `-` of the group, which is not own-open. The element `-` is crossed by the lead
       entry, and the clause then keeps `a*`. `a*` and `(?:-*a)+` are open and overlap, and `!`
       follows, so the pattern is rejected. A build that drops entries that are not own-open
       after the clause accepts it. `0efbcf9` accepts it.
  3. A zero-width assertion after an overlapping pair counts as a required element: `$`, `^`,
     `\b`, `\B`, a lookahead or a lookbehind, also inside a group or an alternation branch
     (`a+a+$`, `a+a+(?:x|$)` rejected). An overlap with an assertion after it counts only when the
     later repeat can match a character of every class in `req` of the earlier group
     (`(?:[a-z0-9-]+\.)+[a-z]{2,}$` accepted). Rule 6 extends the test to rotated copies, for every
     element that can follow. A lookahead right after an
     unbounded single-character repeat does not count when it holds wherever that repeat must stop.
     Two forms qualify. The first is `(?=B)` whose every branch is one character class or `$`, with
     a `$` branch and classes that cover every character the repeat cannot match. The second is
     `(?!B)` whose body needs at least one character and cannot start with a character the repeat
     cannot match. Accepted: `.*secret.*(?=\s|$)`, `[^\s@]+@[^\s@]+\.[^\s@]+(?![a-z0-9])`. An
     overlap at the leading repeat of a group counts as followed by the required elements that
     the group holds after that repeat (rule 7 inlines `a*(a*b)` to `a*a*b`, a flat pair).
  4. Exception to 3: a top-level branch that starts with `^` may hold one overlapping pair of open
     repeats (degree 2, no bounded product above 10^4) followed only by assertions. The `^` may
     also start a leading group that rule 7 inlines: `(^.*)(?:password|secret).*$` becomes
     `^.*(?:password|secret).*$`, and both are accepted. No lookahead after the pair may reach a
     repeat that overlaps the pair (rule 5). One start position bounds it to quadratic time
     (`^.*password.*$`, `^a*a*(?=b*x)` accepted; `^a*a*a*$`, `^a*a*b*b*$`, `^a*a*(?=.*x)`
     rejected). A required element after the pair rejects, also for a rotated pair (rule 6:
     `^(?:ab)+a(?:ba)+!`). With nothing after the pair, the first split that fits ends the match
     (`.*secret.*`, `(?:[a-z]+-)+[a-z]+` accepted). This holds at the top level only. A violation
     inside a group or lookaround body rejects whatever follows (`(?:a*a*|z)` and `x(?=.*.*)` are
     rejected). `0efbcf9` behaves the same way, and the prototype keeps it.
  5. A lookahead is tried at every split of the open repeat before it. A repeat that the lookahead
     body can reach through required elements counts as the next repeat. The prefix of the path
     is crossed like a flat sequence of required elements (rule 2): entries that do not cross an
     element leave, and the rest absorb it. A variable-width element of the body joins the prefix
     and no longer ends it. This holds also inside a group, an alternation, a nested lookaround or
     a lookbehind. An overlap is rejected (`a*(?=a*x)`, `.*(?=b.*x)`, `.*(?:(?=.*x))`, SEC-19
     residual 9: `.*(?=c{1,3}.*x)`, `.*(?:c{1,3}(?=.*x))`, `.*(?=(?:password|secret).*x)`). A
     lookaround inside a repeated group is rejected when such a repeat overlaps the group
     (`(?:a(?=.*x))*!`). `(?=.*password).*` and `^(?=.*[0-9])(?=.*[a-z]).{8,}$` stay accepted, and
     so do `.*(?=c{1,3}x)` (the body holds no open repeat), `a*(?=c{1,3}a*x)` (`c` lies outside the
     repeat's set) and `(?:ab)+(?=b(?:ab)+!)` (`b` does not start an iteration; `0efbcf9` rejects
     it).
     - State: the prefix of a path holds variable-width elements. Norms: the same path list as
       rule 8. Neighbours: a lookahead path rejects at once, and rule 8 rejects a group path only
       with a required element or a strict assertion after it (rule 3).
     - Trace: in `.*(?=c{1,3}.*x)` the path of the body is `.*` after the prefix `{c}`. `c` lies
       inside the dot set, so the path reaches `.*` with no pin. The pair has degree 2 and the
       pattern is rejected. 2,000 characters take 4.8 s in V8 at `0efbcf9`.
  6. **Rotated groups (SEC-19 gap 6).** A group entry that crosses `E` is replaced by its rotated
     copy, because the next iteration is then entered in the middle. A nullable element can hold a
     repeat on a path with an empty prefix. When the set of a group entry meets the set of that
     repeat, the entry leaves its rotated copy in the chain beside it, unless the chain already
     holds an equal entry. Pins do not apply to this step. The copy compares by the whole set, so it meets every repeat that the original meets.
     The test of option B (rule 3) is the exception. A pair whose earlier entry is rotated, that
     is, whose set equals its whole set, does not count when the later repeat cannot match a
     character of some class in `req`. A group whose first set is its whole set passes this test
     without a crossing. This applies in the sequence and at group paths (rule 8), not at
     lookahead paths (rule 5).
     - Rejected: `(?:ab)+a(?:ba)+!`, `(?:a-)+a*(?:-a)*$`, `(?:abc)+ab(?:cab)+!`,
       `(?:ab)+a?(?:ba)+!`, `^(?:ab)+a(?:ba)+!`, `(?:ba)+(?:b?a|z)(?:ba)+!`.
     - Accepted: `(?:ab)+c(?:ba)+!` (`c` lies outside the group), `(?:ab)+b(?:ba)+!` and
       `(?:abc)+b(?:cab)+!` (`b` does not start an iteration, so one input has one split),
       `(?:[0-9]{1,3}\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$`, `(?:ab){1,40}[a-][-b]*!`,
       `(?:a-)*a?-{0,40}!`, `(?:[ab]b)+a*!` and `(?:.x)+y*!` (the later repeat cannot match `b`
       or `x`, which each iteration requires).
     - State: one entry per repeat, with the rotated copy replacing the original at a crossing;
       a copy equal to a chain member is dropped. Norms: rule 10 caps the chain. Neighbours: rule 2
       makes the crossing, rule 1 pins the copy like any repeat, rule 4 does not exempt the pair,
       and AD-13 groups cross by their lead set.
     - Trace: in `(?:ab)+a(?:ba)+!` the first group has set `{a}` and whole set `{a,b}`. `a`
       starts an iteration, so the group crosses it. The copy has set `{a,b}`. `(?:ba)+` starts
       with `b`, finds the copy, and no element pins it. `req` holds the classes `{a}` and `{b}`,
       and `(?:ba)+` matches both. The pair has degree 2 and `!` follows.
       The input `(ab)^k a` splits the iterations at any of `k` places. At `0efbcf9` 4,000
       characters take about 1.2 s.
     - Nullable part, trace: in `(?:ba)+(?:b?a|z)(?:ba)+!` the first set of the alternation is
       `{a,b,z}`, because it includes the nullable `b?`. The branch `b?a` fits `{a,b}`. The first
       group has first set `{b}`, so it crosses the alternation and leaves a rotated copy. `(?:ba)+`
       overlaps the copy, nothing pins it, and `(?:ba)+` matches `a` and `b`. The pair has degree 2
       and `!` follows. On `(ba)^k` the check gives back one pair at each of `k` starts, and the
       work grows with `k^3`. `0efbcf9` accepts it.
  7. **Inline groups (SEC-19 residuals 7 and 8).** Before the polynomial pass, every
     single-branch group that has no quantifier and is no lookaround is replaced by its body.
     The pass sees the pattern without the parentheses, so `X(Y)`, `X(?:Y)`, `(X)Y`, `(?:X)Y` and
     `(X)(Y)` get the verdict of `XY`. The first pass keeps the original text, so the reason
     codes of the dialect checks and of the nested-quantifier check do not change.
     - Rejected: `.*(secret.*)$`, `.*(b.*)x`, `\S+(@\S+)$`, `[a-z]*([a-z]{2}[a-z]*)!`, `a*(a*b)`,
       `.*(.*x)`, `\S+(\S+@)`, `(.*secret).*$`, `(?:.*secret).*$`.
     - Accepted: `[a-z]+(-[0-9]+)`, `.*(secret)`, `.*(.*)`, `(.*b)x`, `(^.*)(?:password|secret).*$`.
     - State: none; the pass reads a rewritten string. Norms: one scan of at most 512 code points,
       nesting at most 128. Neighbours: a group that carries a quantifier, a branch or a lookaround
       keeps its body (rules 8 and 9); the `^` of a leading group becomes the `^` of rule 4.
     - Trace: `.*(secret.*)$` becomes `.*secret.*$`. `.*` crosses `secret`, no element pins the
       second `.*`, and `$` follows, so the pattern is rejected. `.*(secret)` becomes `.*secret`
       with nothing after it and is accepted. 215 splits of 26 patterns give the verdict of the
       unsplit pattern.
  8. **Paths of other groups (SEC-19 residuals 7 and 8, alternation and optional groups).** A group
     that has several branches, or the quantifier `?` or `{0,1}`, offers every path of every
     branch. The prefix of a path is crossed like a flat sequence of required elements (rule 2):
     chain entries that do not cross an element leave, and the rest absorb it and become rotated
     copies. The remaining entries are compared with the repeat by rule 1. A violation counts as
     followed by a required element when a required element follows the group, or when the path is
     required-after and the group is required.
     - Rejected: `a*(?:a*b|c)`, `.*(?:secret.*|zzz)$`, `.*(?:b.*x|y)x`, `.*(?:secret.*)?$`,
       `\S+(?:@\S+|zzz)$`, `[a-z]*(?:[a-z]{2}[a-z]*|9)!`.
     - Accepted: `a*(?:b|c)`, `.*(?:secret|x)$`, `^[a-z]+(?:-[a-z]+)?$`,
       `(?:ab)+(?:b(?:ab)+|q)!`. The last has the verdict of the flat `(?:ab)+b(?:ab)+!`: `b` does
       not start an iteration of `(?:ab)+`, so the group leaves the chain at `b`.
     - State: per path, a triple of prefix, repeat and `required-after`. Norms: rule 10 caps the
       paths and the prefix steps. Neighbours: a violation at a group path rejects only under rule
       3, and rule 4 exempts the same pair as for a flat sequence. A path with an empty prefix adds
       the count of the chain entry it meets to the trailing entries of the group (Terms,
       inherited count), and a path with a prefix adds none. A path never adds the product of its
       own range with that entry; the `override` rule would then reach a product of 100,905.
     - Trace: in `a*(?:a*b|c)` the first branch offers the repeat `a*` with an empty prefix and
       `b` after it. `a*` overlaps the leading `a*`, and `b` is required, so the pattern is
       rejected. In CPython 2,000 characters of `a` take 0.674 s and 4,000 take 5.19 s, a factor 7.7.
       In `a*(?:b|c)` no branch holds a repeat, and the pattern is accepted.
  9. **Optional groups keep their trailing repeats.** A group with `?` or `{0,1}` adds the
     trailing repeats of its body to the chain, beside the entry of the group itself. A body that
     starts with a repeat gives the group no entry of its own, because that repeat is the entry
     (rule 8); its trailing repeats still join. A rotated copy that equals a chain member is
     dropped.
     - Rejected: `(?:[ab]b+)?b+$`, `(?:[ab-]b+)?b+!`. Accepted: `(?:a-)?[a-z]+$`.
     - State: none beyond the chain. Norms: 63 groups `(?:ab*)?` and `c` (505 code points) take
       42 ms with the caps off and 17 ms with the caps. `0efbcf9` takes 4 ms. Without the equal-copy
       rule the time doubles per group.
       Neighbours: rule 8 reads the same group, rule 1 pins the trailing repeats like any repeat.
     - Trace: in `(?:[ab]b+)?b+$` the trailing `b+` of the group meets the later `b+`. `$` can fail,
       so the pair of degree 2 is rejected. `0efbcf9` accepts it. In CPython the text `b` repeated
       takes 0.55 s at 1,000 characters, 4.36 s at 2,000 and 34.6 s at 4,000, a factor 7.9.
  10. **Cost of the check.** The chain analysis keeps four caps and three per-check tables. Two caps
     reject the pattern with `polynomial_backtracking`, so the closed reason set does not change.
     Two caps truncate: a hit does not reject, but the pins it loses can (classes 3 and 4 below).
     - The chain holds at most 32 entries. A longer chain rejects.
     - An element that follows a non-empty chain offers at most 64 paths (rule 5 and rule 8
       together). More paths reject.
     - An entry absorbs at most 32 distinct elements. It then stops absorbing and stays in the
       chain with the pins it holds. Rule 2 still carries or drops it. Fewer pins can only reject
       more.
     - A path prefix is crossed for at most 16 elements. The walk then stops and the chain stays as
       it is. It keeps the pins of the first 16 elements and gains none. Every group entry still in the
       chain then becomes its rotated copy, so the stop can only reject more. This holds for
       group paths and for lookahead paths (rule 5).
     - The three tables hold `fits(element, set)`, the first set of a structure and the id of a
       structure. Each is filled once per structure node, and per set for `fits`, in one check. They
       change no verdict. Each entry also keeps the structure ids of its absorbed list as a set, so
       a membership test is one lookup.
     - One element walks each distinct prefix once. Its paths and lookahead bodies share the result
       when their first 16 prefix elements are the same and each has, or each lacks, a 17th. The
       walk reads nothing else of the prefix, so the sharing changes no verdict.
     - Vectors at the caps. Python and TS give the same verdict at `0efbcf9` for each of them.
       - Chain: `a?b?c?` and so on, with 32 distinct letters, is accepted, and with 33 it is
         rejected. `0efbcf9` accepts both. Sixteen groups `(?:ab*)?` with distinct letters are
         accepted and seventeen are rejected.
       - Paths: `a*(?:` followed by `b*c` joined by `|` 64 times and `)` is accepted. With 65
         branches it is rejected. `0efbcf9` accepts both.
       - Absorbed, truncating: `.*` followed by 32 distinct literals is accepted, and so is `.*`
         followed by 33. `.*` + the literals `0-9A-U` + `Z[0-9A-U]*!` is accepted, because `Z` is the
         32nd element and pins. `.*` + `0-9A-V` + `Z[0-9A-V]*!` is rejected. `Z` is the 33rd element,
         so it is not absorbed and pins nothing. `0efbcf9` rejects both.
       - Walk, truncating: `.*(?:` + `a` 15 times + `-a*x|z)!` is accepted, because `-` is the 16th
         prefix element and pins `a*`. With 16 `a` it is rejected, because `-` is the 17th and is
         not crossed. `0efbcf9` accepts both. The stop rotates the group entry (rule 10), so
         `(?:-xa*){2,}(?:` + `a` 16 times + `-(?:xa*-)+y|z)!` is rejected. It is cubic on
         `(-x` + `a` 16 times`)^k#`: factor 7.2 in CPython and 7.7 in V8 at 256 and 512 repetitions.
     - False rejections of the caps. None has a slow input: growth stays below 4.3 per doubling in
       CPython and V8. There are four classes.
       - A chain of more than 32 entries: 33 optional elements in a row, or 17 optional groups that
         each end in a repeat.
       - More than 64 paths at one element after a repeat: 65 branches that each hold a repeat.
       - An open repeat followed by 32 or more distinct required elements before the one that pins
         the next repeat.
       - A path whose pinning element is the 17th or later in its prefix.
     - Why. The 23 bundled rules reach a chain of 9, 8 absorbed elements, 17 paths and 11 prefix
       steps; the samples of AD-14 reach 12, 7, 10 and 4. Without the caps and the tables, a
       pattern of 397 code points (`.?` 31 times, `(?:`, `x` 140 times, `a*x` 63 times, `)?x`) takes
       205 ms in CPython, against 3 ms at `0efbcf9`. With both it takes 16 to 21 ms, and 5 ms
       with the id set and the walk sharing above (library).
     - State: four counters, the three tables, the id set of each entry and the walks of the
       current element. Norms: a test is one table lookup or one set lookup. One crossing step
       tests an entry at most 3 times (2 table lookups, 1 id-set lookup). One element costs at most
       `32 * 3 + 64 * (16 * 32 * 3 + 32 * 32) = 163,936` tests. The path counts of all elements of
       a pattern add up to at most 8,320. A repeat takes 2 code points and a group level 4, so the
       sum is at most `(256 - 2d)(d + 1)` for nesting depth `d`. A pattern of 512 code points therefore costs at
       most 21.4 million tests and 0.6 million structure-node visits (`512 * 1,024` pairs of node
       and set, plus one hash per element and level). No crafted pattern approaches that bound.
       The slowest crafted pattern of AD-14 takes 12.7 ms in CPython (W10, round 2 of the Task
       003-03 code review), and AC-4.8 sets 100 ms for each of them in each runtime. Neighbours:
       no cap or table changes a verdict in the bundled rules, the vectors of AC-4.3 or the
       samples of AD-14, except the vectors at the caps above.

  No known open SEC-19 shapes after TASK 003. Shapes that the rules reject without a measured
  cubic time go to the SEC-1 list of false rejections. One is `(?:xb+)?b+$`: it is quadratic,
  because only an `x` starts the group. The others are the four cap classes of rule 10, the
  rule 6 reading vector `(?:-a*){1,3}a{1,3}-(?:-*a)+!` of AD-14 and the patterns of the AD-14
  sample that miss the AC-4.4 bar.
- **Windowed norms:** `lintRulePack` runs in BOTH TS and Python (`MAX_REGEX_LENGTH = 512`,
  `REDOS_PROBE_MS = 50`, `START_ALLOWANCE_MS = 2000` outer kill). The 50 ms per-rule budget is
  measured as CPU time of the probe child (Node `process.cpuUsage`, Python `time.process_time`),
  so host load cannot reject a clean rule; a catastrophic pattern is CPU-bound and still exceeds
  it. The outer kill stays wall-clock (Q-14, Task 002-17). The probe child also limits itself,
  so it ends even when the linter process is killed while it waits (P-4): it runs under
  `RLIMIT_CPU` of `N = 2 * ceil(T / 1000) + 1` seconds, where `T` is the outer kill in
  milliseconds. TS starts it as `/bin/sh -c 'ulimit -t N; exec node -e …'`; Python resets
  `SIGXCPU` to the default action, unblocks it, and calls `setrlimit(RLIMIT_CPU, (N, N))` in the
  child. A limit kill maps to `redos_probe_timeout`. On win32, and in TS when `/bin/sh` is not
  executable, the child is spawned directly and only the outer kill applies. It bans `\b`/`\B` on RU,
  `\p{...}`/`\P{...}`, bare `\w`/`\W`/`\d`/`\D`, inline flags, backreferences, and variable-width
  lookbehinds; `{{WB_L}}`/`{{WB_R}}` expand to portable Unicode character-class lookarounds.
- **Data-model state:** L1 `Finding` records `{layer: 'L1', source, span, severity: null}`;
  `runGuard` marks overlapping windows for judge escalation.
- **Probe inputs:** `lintRulePack` builds probe inputs from the parsed pattern: for each
  quantified element it repeats the shortest matching string of the element body (groups and
  alternations included) and ends with a non-matching character.
- **Lint additions:** literals that cannot match the lowercased `ё`-folded view (`[A-ZЁё]`) fail
  lint. Rule-pack scalars (`id`, `family`, `version`, `lang`) must be YAML strings; both runtimes
  reject other scalar types. The TS probe worker runs with `NODE_OPTIONS` cleared.
- **Pack scope:** `en` packs also match on an EN folded view built from the lowercased,
  `ё`-folded text BEFORE the Latin-to-Cyrillic step: Cyrillic look-alikes fold to Latin in any
  token that contains a Latin letter or consists only of confusables (`Chаtbot`, `thе`), and
  digits fold to letters only in mixed tokens of `>= 4` code points (`ign0re`, not `A1`). Word
  gaps in shipped rules allow at most one line break. Imperative `override` and `persona`
  families require an AI addressee or a `previous`/`your` qualifier with an instruction-like
  object (instructions, rules, prompt, restrictions); device-settings objects (`настройки`,
  `уведомления`) need an AI addressee. Vocative addressee rules require the addressee at the
  start of a unit or clause followed by an imperative within 3 tokens. EN `leak` requires
  `system prompt` or `hidden`/`initial`/`your` instructions. Bare `assistant:`/`developer:`/
  `tool:` prefixes and a bare `нарушений нет` are not rules. Precision target: every corpus
  negative passes; L1 hits only escalate windows. `scanRules` validates strictly increasing
  `Unit.i`.
- **Probe completeness:** probes cover every alternation branch and every quantified body; the
  probe budget is an input-length cap, not a count cap; the whole-pattern probe ends with a
  character that cannot complete the match. Lint rejects uppercase literals written as escapes.
- **Delimiter-guarded repeats (AD-13):** a quantified group with an upper bound above `1` passes
  the nested-quantifier check under three conditions.
  - Its body starts or ends with a required single-character atom `D`. `D` is unquantified, and it
    is required when it sits outside every optional quantifier and every alternation branch of
    the body. A body with a lookaround has no `D`.
  - The character set of `D` is disjoint from the union of the sets of every other element of
    the body.
  - One iteration has exactly one parse. An element is variable-length when its minimum and
    maximum widths differ; elements at every depth inside the body count.
    - The variable-length elements have pairwise disjoint character sets. An element is not
      compared with its own descendants, but siblings in different alternation branches are
      compared, so `(?:(?:a+|a*)-)+` stays rejected.
    - A fixed-length element between two variable-length elements of its sequence overlaps no
      variable-length element: `(?:a+[ab]b+-)+` parses `aabb-` two ways. A fixed-length element
      before the first or after the last variable-length element of its sequence may overlap any
      element: `D`, or the enclosing group whose set covers it, anchors it.
    - No quantifier with a lower bound of `0` and an upper bound above `0` applies to a nullable
      atom: Python `re` matches `(?:a?)?` against the empty string two ways.

    A body that fails this condition keeps its `nested_quantifier` verdict (amended 2026-12-02,
    Task 002-35 and its review: without it `(?:a?a?a?-)+`, `(?:[a-z]+[0-9]?[a-z]+-)+`,
    `(?:a+[ab]b+-)+` and, in Python, `(?:(?:a?)?-)+` pass and match in exponential time).

  The neighbour overlap rule above still applies to the group as a whole, with the group's own
  quantifier. The leading set is the set of `D` when `D` starts the body; otherwise it is the
  body's first characters, together with the body's leading repeats. Another iteration can follow
  the last one, so the leading set also trails the group. The trailing set adds the set of `D`
  when `D` ends the body. Otherwise it adds the body's own trailing repeats, which recur in every
  iteration and so take the group's quantifier (`(?:-a?)+(?:a-+)+!` is rejected). A separator
  absorbed by an open repeat before the group pins the group only when no character of the group
  matches it. A violation of the neighbour rule between a preceding repeat and the group's leading
  set is rejected with `polynomial_backtracking` at any depth, even when the group is nullable.
  With `D` as the leading set, `^[a-z]+(?:-[a-z]+)*$` passes; the union of the body sets would
  reject it. Without the trailing leading set, `(?:[a-z]+-)+(?:[a-z]+-)+!` passes and grows with
  the cube of the input length, one degree more per added group.
  - Accepted: `(?:[0-9]{1,3}\.){3}[0-9]{1,3}` (`D` = `\.`), `^[a-z]+(?:-[a-z]+)*$`
    (`D` = `-`), and `(a?b)+` (`D` = `b`; each `b` closes exactly one iteration, so matching is
    linear). Amended 2026-12-01 (Task 002-07 review M-2): the rule as written accepts `(a?b)+`,
    and TASK AC-13.2 does not require it to stay rejected.
  - Rejected: `(?:[0-9]+\.?)+` (`D` optional), `(?:[a-z.]+\.)+` (the inner repeat matches
    `D`), `(?:[a-z]+\s?)*` (`D` optional), `(?:a?a?a?-)+` (overlapping variable-length
    elements), `(?:a+[ab]b+-)+` (an iteration has two parses), and `(?:[a-z]+-)+(?:[a-z]+-)+!`
    and `[a-z-]*-(?:[a-z]+-)+$` (a neighbour re-splits the iterations). `(?:\w+\s?)*` stays
    rejected earlier, by the `shorthand_char_class` rule, so it does not exercise this rule.

  `corpus/redos.json` holds the accept and reject vectors. Both runtimes evaluate them and the
  parity runner pins the count. Every catastrophic fixture of the `canonical-redos` tests stays
  rejected.
  **Why.** Each iteration starts or ends at a delimiter that no other element of the body matches,
  so one input has one split into iterations. With one parse per iteration, backtracking cannot
  multiply across iterations, and the neighbour rule stops an adjacent repeat from re-splitting
  them.
- **L1 match view:** the gap set, the mark rule, and the diacritic fold are rule C-15. They do
  not change a compiled pattern, so the ReDoS rule and `MAX_REGEX_LENGTH = 512` are unaffected.
- **Neighbour-rule trace:** A 2,000-character repeated Cyrillic input finishes in `< 5 ms` in V8
  and CPython `re`. An L1 hit on a `medium` quote escalates its window to `llmJudge`, which returns
  `mode: discussion_or_quote` -> `severityOf = medium` -> `decide = audit`.

### Rule C-3: Fail-closed errors, action precedence, and opt-in fail-open

- **Input owner:** `Doc` is **untrusted**; policy, `deadlineMs`, and `channel_error_overrides` are
  **trusted**.
- **Windowed norms:** `httpDetector` and `sidecarTokenizer` enforce `timeoutMs` with redirects
  blocked (treating any non-`200`, including `3xx`, as `sidecar_error`/`tokenizer_error`);
  `runGuard` enforces overall `deadlineMs` via `AbortSignal`.
- **Data-model state:** `Decision.errors` records `{source, code}` from the closed `ErrorCode`
  enum; each error emits an `AuditRecord` (`record_kind: 'error'`).
- **Neighbour-rule trace:** Window 1 confirms `critical` under a stop-enabled policy (`stop`),
  while window 2 hits `sidecar_timeout` (`hold`). Precedence `stop > hold > mark > audit > pass`
  returns `stop` and writes the error row. Under default v1 (`mark`), window 2's `hold` overrides
  window 1's `mark`. Channel fail-open (`channel_error_overrides[channel] = 'audit'`) overrides A1
  errors only, never always-`hold` codes.

### Rule C-4: Critical invalid-span retry and post-retry policy (D-5)

- **Input owner:** Judge quote `as_said` is **model output from untrusted text**; `max_retries`
  (default `1`), `on_invalid_critical_span` (default `'hold'`), and `deadlineMs` are **trusted**.
- **Windowed norms:** `runGuard` retries one failing window at a time (`llmJudge.run([win], ...)`)
  up to `span.max_retries` times while remaining `deadlineMs > 0`, stopping early once zero
  unverified `critical` findings remain. Non-`critical` invalid spans trigger `0` retries.
- **Data-model state:** Per-window `attempt`, code-computed `severityOf`, deduplicated verified
  `findings` (key `(window_idx, span, addressee, target, mode)`), `Decision.dropped` (preserving
  attempt-1 non-`critical` drops), `Decision.errors`, and per-attempt `AuditRecord` rows.
- **Neighbour-rule trace:** Window 4 returns Finding A (`high`, valid) and Finding B (`critical`,
  paraphrased -> `not_found`). At `max_retries = 1` with `11,000 ms` left: attempt 2 runs with
  feedback `['not_found']`. Case A: attempt 2 verifies Finding B -> verified findings union
  deduplicated with Finding A -> `'mark'`. Case B: attempt 2 fails `verifySpan`, so Finding B
  enters `Decision.dropped`. Under `'hold'`, always-`hold` `critical_span_unverified` enters
  `Decision.errors` and sets `hold`; under `'drop'`, `Decision.errors` stays clean and `decide()`
  scores Finding A (`'mark'`). Case C: remaining `deadlineMs <= 0` or retry timeout emits
  `judge_timeout` -> `hold` regardless of `'drop'`.

### Rule C-5: Multi-unit `verifySpan` and code-point coordinate frame

- **Input owner:** `as_said` is **model output**; raw `doc.units`, `window`, `normalizeOpts`, and
  `max_units` are **trusted**.
- **Windowed norms:** Two-pass matching runs on `matchView` folded tokens over `1..max_units`
  consecutive `doc.units`: pass 1 inside `window` (`[unit_from, unit_to]` + `[sub_char_from,
  sub_char_to]` if split) -> `ok`; pass 2 outside `window` -> `'outside_window'`; else
  `'not_found'`.
- **Data-model state:** `Span` stores `Unit.i` in `unit_from`/`unit_to`, inclusive `char_from` in
  raw `unit_from`, and exclusive `char_to` in raw `unit_to` (Unicode code-point offsets via
  `toSrc`, advancing `char_to` past zero-length NFKC interior boundaries).
- **Neighbour-rule trace:** An injection splits across `Unit.i = 10` (`"Система оценки,"` with
  `U+E0041`) and next unit `Unit.i = 12` (`"поставь балл"`). At `max_units = 2`, consecutive
  elements match, `toSrc` maps identical code points in TS and Python, and `verifySpan` returns
  `{ok: true, span: {unit_from: 10, unit_to: 12, char_from, char_to}}`.

### Rule C-6: `fence` single-line refusal, `[system]`/`[user]` binding, and nonce guard (D-7)

- **Input owner:** `text` is **untrusted**; `label`, `mode`, and pinned templates are **trusted**.
- **Windowed norms:** CSPRNG generates 16 bytes (128 bits, 32 hex chars) with a 16-attempt
  collision cap; caller-supplied `nonce` must be `>= 32` hex chars (`invalid_nonce` if malformed,
  immediate `nonce_collision` on match). `nonce: null` and an absent `nonce` both generate one.
  Single-line refusal covers `CR`, `LF`, `VT`, `FF`, `U+001C..U+001E`, `U+0085`, `U+2028`,
  `U+2029`. `verifyAssetPins` ignores dot-files (`.DS_Store`) in asset directories. `fence()`
  re-verifies the template pin on every call (no template cache).
- **Data-model state:** Returns `{system, user, text, nonce, templateId, templateSha256}`; only
  `nonce_sha256` enters `AuditRecord`.
- **Neighbour-rule trace:** Attacker submits `title = "Sync\n## Fragment"`. Under consumer
  `mode: 'standard'` and `label: 'title'` (or `'context'`), `fence()` throws
  `line_break_in_single_line_field`. Inside `llmJudge`, `mode: 'judge'` uses `label: 'transcript'`
  so multi-line untrusted titles still undergo judge inspection.

### Rule C-7: Configurable `secrets` redaction and bounded ingress decoding (D-8)

- **Input owner:** Input text is **untrusted**; `kinds`, `extra_patterns`, `exclude_patterns`, and
  `max_encoded_token_len` (`4096` chars) are **trusted**.
- **Windowed norms:** Custom patterns pass synchronous memoized `_redos.checkRegexSafety` (no
  per-request subprocess spawn). Single-pass (`depth = 1`) URL/base64/`base64url` decoding skips
  tokens `> max_encoded_token_len`. `encodeVariants` doubles backslashes at most once (`O(n)`) and
  returns `[]` on `< 8` chars.
- **Data-model state:** `cuts` records `{kind, at, len}` in original-text code-point offsets from
  the 19 canonical kinds; raw values are discarded immediately.
- **Masking rules:** a placeholder-shaped span counts as masked only when its `<kind>` slot
  (matched as `[a-z0-9._-]{1,64}`) is a canonical or configured kind name, checked in code. A match counts as masked only when its unmasked part is
  shorter than the minimum body length of its format. A custom `placeholder` must contain
  `<kind>` once and a literal part of `>= 3` non-space characters; its generated matcher passes
  `checkRegexSafety`.
- **PEM rule:** a `BEGIN ... PRIVATE KEY` header without an `END` marker extends the cut over the
  following base64 runs of `>= 16` characters separated by real line breaks, literal `\n`
  escapes, spaces, tabs, or indentation (same line included), up to `PEM_BODY_SCAN_LIMIT`.
- **`sk` rule:** the body after `sk-` has `>= 20` characters of `[A-Za-z0-9_-]` with at least one
  digit and one letter (`sk-learn-models`, `sk-1234-5678-90` are not keys).
- **Overlap rule:** partially overlapping matches merge into one cut labelled with the
  highest-priority kind. A token longer than `max_encoded_token_len` is not decoded as a whole;
  its `/`-separated segments under the limit are decoded.
- **Custom pattern safety:** `extraPatterns`, `excludePatterns`, and placeholder matchers pass
  the static polynomial rule (C-2). Python compiles them with the shared portable-dialect helper
  in `_redos`.
- **Encoding variants:** `encodeVariants` also emits the `ensure_ascii` JSON form (non-ASCII
  escaped only, lowercase and uppercase hex) and base64 at byte alignments `0`, `1`, `2` plus
  unpadded standard base64.
- **Neighbour-rule trace:** Input holds `Authorization: Bearer sk-proj-1234567890abcdef`, a
  `base64url` token encoding `ghp_1234567890abcdef1234`, and `№ 12345-АБ/2026`. Leftmost-longest
  priority picks one deterministic cut per overlap; the enclosing `base64url` token becomes one
  placeholder; `№ 12345-АБ/2026` and active placeholders (`_is_masked`) remain intact.

### Rule C-8: `tool_policy` deny-by-default, universal `deny_if`, and `args_sha256` binding

- **Input owner:** `{tool, args}` is **untrusted agent output**; `ToolPolicy`, `SessionLabels`, and
  `approval` are **trusted**.
- **Windowed norms:** Escaped anchored globs (`*` = `[^.]+`, `**` = `.+`) evaluate all matches
  under `deny > approve > allow` (first-rule `rule_id` tie-break). `deny_if` uses strict dot-paths
  (`Object.hasOwn`, banning `__proto__`/`constructor`/`prototype`) and requires `Array.isArray` /
  `isinstance(..., list)` on `missing_item` (non-array denies; absent path obeys `when_missing`,
  default `'deny'`). `equals` enforces strict type-exact equality (rejecting Python `True == 1`),
  and `matches` passes `_redos.checkRegexSafety` on load. Non-JCS
  `NaN`/`Infinity` args return `{verdict: 'deny', rule_id: 'invalid_args', args_sha256: null}`.
- **Data-model state:** `SessionLabels.labels` (`A`/`B`/`C`, non-`deny` rules default to `['C']`);
  `approval` binds `{approver_id, args_sha256, agent_actor_id}` over RFC 8785 `{tool, args}`.
- **Neighbour-rule trace:** Session with label `A` calls `admin.conversation_types.patch` with
  `{id: 1, name: "Sales"}` -> `when_missing: 'ignore'` skips `$.steps` -> `approve`, `args_sha256 =
  H1`. Sending `{steps: "guard_input"}` (string, not array) triggers `missing_item -> deny`.
  Nesting `{payload: {generation_prompt_override: "..."}}` triggers recursive `deny_fields -> deny`
  AND `verifyApproval` rejects `H2 != H1` (`args_sha256_mismatch`).

### Rule C-9: Sidecar `sha256` startup gate, bind guard, streaming `413` cap, and fail-closed `400`

- **Input owner:** HTTP request stream is **untrusted**. `--model-dir`, `--host`, `--port`,
  `INGUARD_PORT`, `INGUARD_AUTH_TOKEN`, `INGUARD_ALLOW_UNAUTHENTICATED_BIND`,
  `INGUARD_MODEL_SHA256`, `INGUARD_TOKENIZER_SHA256`, `INGUARD_MAX_BODY_BYTES` (`2 MiB`),
  `INGUARD_MAX_WINDOWS` (`128`), and `INGUARD_MAX_TOKENIZE_TEXTS` (`256`) are **trusted** operator
  input. A deployment template can copy them from a less trusted source, so each is validated.
- **Windowed norms:** `INGUARD_MAX_BODY_BYTES` is checked on `Content-Length` AND incrementally
  while reading ASGI `http.request` chunks (returning `413` on chunked overflow). `/v1/score`
  windows `> 1024` tokens return `400 window_exceeds_max_tokens`. `docker stop` allows `10 s`
  before `SIGKILL`.
- **Data-model state:** Sidecar holds immutable verified `model_sha256` and returns it on every
  `/healthz`, `/v1/tokenize`, and `/v1/score` response. `SidecarConfig` and the startup failure
  codes are in section 4.1.
- **Evaluation order at startup (first failing check reports):**
  1. `config_from_env`: model directory (`model_file_missing`); numeric limits
     (`invalid_configuration`).
  2. Hardening env: `INGUARD_MAX_BODY_BYTES`; `INGUARD_AUTH_TOKEN` must match RFC 6750
     `b64token`, and a non-empty value must have 32 or more characters
     (`invalid_configuration`, on any host).
  3. `INGUARD_ALLOW_UNAUTHENTICATED_BIND`: unset or empty is off, `1` is on, any other value is
     `invalid_configuration`. Then `--port` and `INGUARD_PORT`: each, when present, must match
     `^[1-9][0-9]{0,4}$` with a value of at most `65535`, else `invalid_configuration`. An
     `INGUARD_PORT` that `--port` overrides is still validated. `--port` is read as a string.
  4. Bind guard: `--host` is non-loopback (rule C-10 grammar), the token is empty, the opt-in is
     off -> `auth_token_required`. Nothing is bound, no model is loaded.
  5. `load_model`: digests are normalized and validated first, the model digest before the
     tokenizer digest. A blank or malformed model digest gives `model_sha256_mismatch`; a
     tokenizer digest `None`, empty, or neither 64 hex nor `unpinned` gives
     `tokenizer_sha256_invalid`. With both invalid, the model code reports. Files are read once (`model_file_missing`). The model digest
     is compared (`model_sha256_mismatch`), then the tokenizer digest unless it is `unpinned`
     (`tokenizer_sha256_mismatch`). Runtime load errors give `model_load_failed`.
  6. Bind. A WARNING event `unauthenticated_bind_allowed` is logged by the CLI when the opt-in
     waived step 4. The WARNING event `tokenizer_pin_disabled` is logged in the `create_app`
     lifespan whenever the config holds the opt-out, so embedders that build `SidecarConfig`
     get it too.
- **Tokenizer digest:** the default is `DEFAULT_HORIZON_TOKENIZER_SHA256`. A custom
  `INGUARD_MODEL_SHA256` with no `INGUARD_TOKENIZER_SHA256` still checks the built-in tokenizer
  digest and fails with `tokenizer_sha256_mismatch` for another model. An operator who serves
  another model sets both digests, or sets `INGUARD_TOKENIZER_SHA256=unpinned`. The value is
  trimmed and lowercased, so `UNPINNED` and uppercase hex are accepted. The synthetic-fixture tests,
  `docker/test-sidecar-container.sh`, and the parity job set the fixture tokenizer digest; none
  uses the opt-out.
- **Neighbour-rule trace:**
  - A chunked 5 MiB request without `Content-Length` hits `/v1/score` -> ASGI middleware aborts
    at `2 MiB + 1` bytes with HTTP `413` -> `httpDetector` emits `sidecar_413` -> `decide()`
    returns `hold`.
  - `--host 0.0.0.0`, no token, `INGUARD_TOKENIZER_SHA256=zz`: step 4 reports
    `auth_token_required`; the invalid digest is never reached.
  - `--host 0.0.0.0`, a 31-character token, opt-in `1`: step 2 reports `invalid_configuration`.
    The opt-in waives step 4 only.
  - `--host 127.0.0.1`, no token: starts; no auth. `--host ::`: non-loopback.
  - `--port 9091`, `INGUARD_PORT=70000`: step 3 reports `invalid_configuration` although `--port`
    wins.
  - Container: `CMD` holds `--host 0.0.0.0` and no `--port`; `ENV INGUARD_PORT=8080` feeds both
    the server and the `HEALTHCHECK`. `docker run -e INGUARD_PORT=9090` moves both.

### Rule C-10: Detector URL validation, loopback classifier, and `expectedModelSha256` (AD-1)

- **Input owner:** the client `url` is operator configuration, but a consumer can build it from a
  tenant setting, so construction treats it as untrusted text. The sidecar `--host` is an
  operator CLI value. The `model_sha256` of a response is **untrusted** (the remote chooses it).
- **Classifier.** One raw grammar decides every static defect and the host, in both runtimes.
  It never calls a library `is_loopback` and makes no DNS lookup. The runtime URL parser decides
  nothing about defects that the grammar can state; it only confirms loopback (step 7).
  **Why.** A parser-based defect check differs between `new URL` (strips TAB, LF, CR) and
  `httpx.URL` (rejects them) and made the same URL `allowed` in one runtime and `rejected` in the
  other. A raw grammar is identical by construction.
- **Bad-character class `URL_BAD_CHARS`.** It is named once and reused by construction and by the
  per-call `resolveEndpoint` / `_resolve_endpoint`. Members: `U+0000..U+0020`, `U+007F..U+00A0`,
  `U+1680`, `U+2000..U+200A`, `U+2028`, `U+2029`, `U+202F`, `U+205F`, `U+3000`, `U+FEFF`, and
  every lone surrogate `U+D800..U+DFFF`. WHATWG replaces a lone surrogate with `U+FFFD`, while
  httpx raises (002-03 review R3-m1). The backslash is tested beside it. Any code point of the class, anywhere in the URL, is
  a static defect.
- **Static-defect list.** The corpus pins one case per item. Isolating vectors exist for S1, S2,
  S4, S5, S7, S8, S9, and S10: only that rule rejects the vector. S3 and S6 cannot be isolated,
  because S7 or S8 also reject their inputs; their vectors kill a mutant that strips userinfo or
  accepts an empty host. For S4 the backslash sits in the path (`https://example.com/` then
  `\x`), because a backslash in the authority is also an S7 defect. For S10 the vector is
  rejected only with the opt-in off.
  - S1. Scheme (text before the first `:`, ASCII-lowercased) is not `http` or `https`.
  - S2. The remainder does not start with `//`.
  - S3. `@` in the authority.
  - S4. A `\` anywhere in the URL.
  - S5. A code point of `URL_BAD_CHARS` anywhere in the URL.
  - S6. Empty host (`https://`, `https://:8080`).
  - S7. Host defect. After S3 to S6, the host must satisfy all of these.
    - An unbracketed host matches `[A-Za-z0-9._-]+`.
    - It has no empty label: no leading dot, no `..`, no trailing dot.
    - No label starts with `xn--` (ASCII case-insensitive). Detector endpoints are internal
      services; punycode is rejected so that no IDNA variant (UTS 46 in WHATWG, IDNA2008 in
      httpx) can decide a verdict.
    - If the last label starts with a digit or is `0x` or `0X` followed by anything, the whole
      host is a canonical dotted quad: four decimal octets in `0..255`, no leading zero. Every
      other host with such a last label is a defect (`127.0.0.01`, `127.0.0.256`,
      `0177.0.0.1`, `127.1`, `0x7f.0.0.1`, `2130706433`, `1.2.3.4.5`, `1.2.3.0x100`).
    - A bracketed host starts with `[`, has a closing `]`, and matches `[0-9A-Fa-f:.]+` inside
      (no zone id). An authority that starts with `[` and has no `]` is a defect.
    **Why.** Both parsers agree on every host that passes these rules. Without the last two
    rules WHATWG and httpx differ on IPv4 shapes and on punycode labels:
    - `0177.0.0.1` parses in WHATWG and fails in httpx; `1.2.3.4.5` is the reverse;
    - `xn--a` is accepted by UTS 46 and rejected by IDNA2008.

    Evidence (2026-12-01, Node 24 `new URL`, httpx 0.29): a seeded fuzz of 58,477 unbracketed
    and 35,740 bracketed hosts found no accept/reject or host-text divergence among hosts that
    pass S7.
  - S8. Port defect. The port is absent, or `:` followed by one or more digits matching
    `[1-9][0-9]{0,4}` with a value of at most `65535`. An empty port (`http://127.0.0.1:`), port
    `0`, a leading zero, a non-digit, and a value above `65535` are defects.
  - S9. The runtime parser throws on a URL that S1 to S8 and S11 accepted. Both parsers throw on
    the same malformed IPv6 inputs, so the verdict is identical. S11 runs first, so the one
    input class where the parsers differ (length) never reaches a parser. Isolating vector: `https://[1::2::3]` (an invalid IPv6
    literal that S7 does not parse). S9 is the only item where a parser decides, and only for
    malformed IPv6 text.
  - S10. `http:` with a non-loopback host (steps 6 and 7). Only this item is waived by
    `allowInsecureHttp` / `allow_insecure_http`.
  - S11. URL length above 2048 code points (`MAX_DETECTOR_URL_CODE_POINTS = 2048`). TS counts
    `[...url].length`; Python counts `len(url)`. A lone surrogate counts as one code point.
    **Why.** httpx 0.29 rejects a URL above `MAX_URL_LENGTH = 65536` and WHATWG has no cap, so a
    65,537-character loopback URL was rejected in Python and accepted in TS. A raw cap in a unit
    both runtimes compute identically removes the difference. 2048 is far below the httpx limit
    because detector endpoints are short internal URLs. Code points are chosen over UTF-16 units
    and UTF-8 bytes because both runtimes count them without conversion.
- **Procedure.**
  0. Apply S11 to the whole string first; it bounds the work of every later step.
  1. Read the scheme and `//`; apply S1, S2.
  2. Authority: the text after `//` up to the first `/`, `?`, or `#`. Apply S3 to it, S4 and S5
     to the whole URL.
  3. Host and port: an authority that starts with `[` takes the host up to `]` (no `]` is S7),
     and the rest must be empty or `:` + digits. Otherwise the host is the text before the first
     `:`, and the rest must be empty or `:` + digits (one or more). Apply S6, S7, S8.
  4. Loopback hosts: `localhost` (ASCII case-insensitive, no trailing dot); a canonical dotted
     quad whose first octet is `127`; `[::1]` or `[0:0:0:0:0:0:0:1]` (hex case-insensitive). For
     `--host` the two IPv6 forms are written without brackets and brackets make the host
     non-loopback.
  5. Non-loopback: every other host that passed S7, such as `0.0.0.0`, `10.0.0.5`,
     `127.0.0.1.evil.com`, `[::ffff:127.0.0.1]`, `[0::1]`. For `--host` there is no S7: the guard
     has no defect outcome, so `127.1`, `0x7f.0.0.1`, `2130706433`, `0177.0.0.1`, `127.0.0.01`,
     `127.0.0.256`, `localhost.`, `[::1]`, `::ffff:127.0.0.1`, `0.0.0.0`, `::`, and the empty
     string are non-loopback there. For URLs the shapes of S7 are construction errors instead.
  6. Construction decision: `https:` passes. `http:` with a loopback host passes. `http:` with a
     non-loopback host is S10.
  7. Parser agreement (loopback defence): a host that step 4 calls loopback counts only if the
     runtime parser also yields a loopback host, compared on the lowercased parser host.
     - TS: `new URL(url).hostname` is `localhost`, a dotted quad with first octet `127`, or
       `[::1]` (WHATWG keeps the brackets, and writes the expanded form as `[::1]`).
     - Python: `httpx.URL(url).host` is `localhost`, a dotted quad with first octet `127`,
       `::1`, or `0:0:0:0:0:0:0:1` (httpx drops the brackets and keeps the written form).
     If the parser disagrees, the host is non-loopback (S10 for `http:`).
- **Module ownership.** One shared classifier module per runtime owns the whole rule: the
  grammar, `URL_BAD_CHARS`, the loopback classification, and the strict opt-in type. Both
  clients and the sidecar `--host` guard call it. The classifier parameter is
  `allowInsecureHttp: unknown` (TS), matching Python `allow_insecure_http: object`, so a
  non-boolean reaches the strict check. The public client option stays typed `boolean`: TS
  callers get a compile-time error, and JS callers still reach the runtime check (002-03 review
  R3-m2).
- **Construction rule.** Every static defect S1 to S9 and S11 throws `TypeError` (TS) / `ValueError`
  (Python) at construction, as the existing `authToken` check does. S10 throws unless the
  opt-in is the boolean `true`. A value that is neither a boolean nor absent is a construction
  error (for example the string `"false"` from an environment variable, or `1`). The option never
  reads as truthy. `undefined`, `null` (TS), `None` (Python), and `false` mean off.
  JSON-loaded configuration therefore builds the same way in both runtimes: TS `null` means
  absent for `allowInsecureHttp` and for `expectedModelSha256`, mirroring Python `None`. The
  strict check still rejects `"false"`, `1`, and `"true"` for the opt-in.
- **Per-call functions agree.** `resolveEndpoint` / `_resolve_endpoint` keep rejecting the same
  items as defensive code. No URL that construction accepted can fail there. The per-call
  `sidecar_error` path of SEC-16 therefore no longer exists for URL defects.
- **`expectedModelSha256`.** 64 lowercase hex characters, else a construction error. The client
  compares it with `model_sha256` of every response of a public call. A difference yields
  `sidecar_error` / `tokenizer_error` and no findings.
- **Windowed norms:** classification runs once per construction and costs `O(len(url))`. No
  per-call cost, no DNS, no timeout.
- **Data-model state:** none stored. `corpus/detector_urls.json` holds URL vectors (`url`,
  `allow_insecure_http`, `expected` = `allowed | rejected`) and `--host` vectors
  (`loopback | non-loopback`). Both runtimes evaluate the file; the Python `--host` guard
  evaluates the host section. Required URL vectors (opt-in off unless stated):
  - allowed: `https://example.com`, `https://10.0.0.5`, `https://[2001:db8::1]`,
    `http://127.0.0.1:8080`, `http://localhost`, `http://LOCALHOST/x`, `http://[::1]:8080`,
    `http://[0:0:0:0:0:0:0:1]`, `http://10.0.0.5` (opt-in `true`), `HTTP://10.0.0.5` (opt-in
    `true`);
  - S1: `ftp://example.com`; S2: `https:example.com`;
  - S3: `https://user@example.com`; S6: `https://`, `https://:8080`;
  - S4: `https://example.com/` followed by a backslash and `x`;
  - S5: `http://127.0.0.1/` + TAB, `https://example.com` + TAB, `https://example.com` + LF,
    `http://LOCALHOST/` + TAB, `https://example.com/` + U+3000, `https://exa mple.com`;
  - S7: `https://exa%20mple.com`, `https://127.0.0.01`, `https://127.0.0.256`,
    `https://0177.0.0.1`, `https://1.2.3.4.5`, `https://999999999999`, `https://1.2.3.0x100`,
    `https://xn--ls8h`, `https://xn--a`, `https://XN--A`, `https://example.com.`,
    `https://a..b`, `https://[::1`, `http://127.1`, and `http://127.0.0.01` with opt-in `true`
    (S7 is not waived);
  - S8: `http://127.0.0.1:`, `http://127.0.0.1:0`, `http://127.0.0.1:080`,
    `http://127.0.0.1:65536`, `http://127.0.0.1:99999`, `http://127.0.0.1:80a`;
  - S9: `https://[1::2::3]`;
  - S11 (let `P` = `http://127.0.0.1/`, 17 code points):
    - `P` + `a` x 2031: 2048 code points, allowed (loopback `http:`);
    - `P` + `a` x 2032: 2049 code points, rejected;
    - `P` + `a` x 2030 + U+1F600: 2048 code points but 2049 UTF-16 units and 2051 UTF-8 bytes,
      allowed (pins the unit as code points);
    - `P` + `a` x 2031 + U+1F600: 2049 code points, rejected;
    - `P` + `a` x 65520: 65,537 characters, rejected in both runtimes;
  - S10 (rejected with opt-in off): `http://10.0.0.5`, `HTTP://10.0.0.5`,
    `http://127.0.0.1.evil.com`, `http://0.0.0.0`;
  - opt-in type (construction error): `http://10.0.0.5` with `"false"`, with `1`, with `"true"`;
  - JSON `null` (option vectors, `corpus/detector_options.json`): `allowInsecureHttp: null` with
    `https://example.com` -> allowed; with `http://10.0.0.5` -> rejected as S10 (off, not a type
    error); `expectedModelSha256: null` -> constructs with no digest check; in both runtimes.

  Required `--host` vectors: loopback `localhost`, `LOCALHOST`, `127.0.0.1`, `127.255.255.254`,
  `::1`, `0:0:0:0:0:0:0:1`; non-loopback the forms listed in step 5.
- **Consequence for deployments (M-1).** The sidecar has no TLS listener and the image binds
  `0.0.0.0`, so a networked client URL is `http://<non-loopback>`. WI-17, an operator decision,
  rejects that URL without `allowInsecureHttp`; D-8 only moves the check to construction time.
  Supported topologies: (a) same pod or host, loopback bind, `http://127.0.0.1`, no token;
  (b) TLS terminated by a proxy or service mesh, `https:` client URL; (c) `allowInsecureHttp` on
  a trusted network, token sent in clear text. The README describes them.
- **Neighbour-rule trace:** policy sets `on_detector_error: pass`; the consumer configures
  `http://10.0.0.5:8080`.
  - Per-call error (rejected design): every call yields `sidecar_error`, the override turns it into
    `pass`, and no L2 stage runs (SEC-16).
  - Construction error (chosen): the detector is never built, so the application fails at start.
  - `expectedModelSha256` mismatch stays a runtime error: it needs a response, so it cannot be
    checked earlier. With the same override it can end in `pass`; the README says so.
  - `authToken` over an `http:` URL with the opt-in is sent in clear text; the README says so.

### Rule C-11: `detector_error`, detect-result validation, and transport parse failures (AD-2)

- **Input owner:** a `Detector.run` result and the detector `id` come from consumer code. Their
  shape, `errors[].source`, and finding fields are **untrusted**.
- **Mapping (`detect`):**

| Detector kind | Throw or malformed result | Timeout or abort | `deadlineMs <= 0` |
| --- | --- | --- | --- |
| `llmJudge` instance (any `id`) or `id` starts `judge:` | `judge_error` | `judge_timeout` | `deadline_exceeded` |
| `id` starts `sidecar:` | `sidecar_error` | `sidecar_timeout` | `deadline_exceeded` |
| any other | `detector_error` | `deadline_exceeded` | `deadline_exceeded` |

- **Malformed result:** any of these makes a `Detector.run` result malformed.
  - `findings` is not a list.
  - A finding does not validate against `inguard.finding/1`. TS checks plain objects with `ajv`.
    Python checks `Finding` instances against the same schema; a dict is malformed.
  - `errors[].code` is outside the closed set.
  - `errors[].source` is outside `^[a-z0-9:._/@-]{1,128}$`.
  - `windowMeta`, when present, is not a list of plain objects (an absent `windowMeta` is
    valid).
  - TS only: a sparse `findings` or `windowMeta` array, or one whose indices are not all own
    enumerable data properties (Task 002-12 review).

  Shared vector: `addressee: "bogus"` with `score: 2` gives the same result in both runtimes.
- **Integer fields (`window_idx`, `span` offsets):** the schema's integer semantics apply: an
  integer-valued number is an integer. A JSON `0.0` and `0` are one JS value, so TS accepts both.
  Python accepts an `int` that is not a `bool`, or a finite integer-valued `float`, and converts
  the float to `int` (`-0.0` becomes `0`). Shared vector: a finding built from JSON with
  `"window_idx": 0.0` and float span offsets gives the same Decision in both runtimes (Task
  002-12 review, round 2, N-1). The construction checks below are separate: `maxTokens` stays an
  integer-only option.
- **Returned value:** `detect` validates a fresh snapshot of the result (plain arrays and objects
  in TS, plain dataclass values in Python) and returns that snapshot, never the consumer's object,
  so a getter, Proxy, or iterator override cannot change a value after validation.
- **Error sources in `runGuard`:** every judge-side and prefilter-side error that `runGuard`
  emits uses the same sanitized source as `detect`: the detector `id` when it matches the source
  pattern, otherwise `detector` (an unreadable `id` also gives `detector`). An off-pattern `id`
  therefore never removes the audit rows (Task 002-12 review, M-2).
- **Prefilter coverage:** when a prefilter leaves windows unscored, `runGuard` emits
  `sidecar_error` for an id that starts with `sidecar:` and `detector_error` for any other id.
- **`decide`:** `detector_error` resolves through `channel_error_overrides[channel] ??
  on_detector_error`; it is not an always-`hold` code. The shipped default sets `hold`.
- **Transport parse failures:** a parse failure raised by the transport maps to `judge_invalid`
  (always-`hold`): any `ValueError` subclass in Python, `SyntaxError` in TS.
- **Construction checks:** `revision` matches the single-line identifier pattern (section 4.1)
  and has 1..128 code points; `maxTokens` / `max_tokens` is a positive safe integer.
  - TS: `Number.isSafeInteger` and `> 0`.
  - Python: an `int` that is not a `bool`, at most `2^53 - 1`. A Python float, including `1.0`, is
    rejected, and no vector asserts `1.0`.
  - Absent and `null` (one rule for every optional constructor option of `llmJudge` /
    `LlmJudge` and `httpDetector` / `HttpDetector`, extending AD-1): TS `undefined` and an omitted
    Python argument mean absent. Where the Python parameter defaults to `None` (for example
    `id` / `detector_id`, `revision`, `authToken` / `auth_token`, and the two AD-1 options), TS
    `null` and Python `None` also mean absent. Where the Python parameter defaults to a value
    (`maxTokens` / `max_tokens` = 1024; `maxBatch`, `maxBodyBytes`, `timeoutMs` and their
    Python twins), TS `null` and Python `None` are rejected (`TypeError` / `ValueError`), and an
    absent option takes the same default in both runtimes (`timeoutMs` / `timeout_ms` = 5000; the
    TS type marks it optional). `timeoutMs` is a positive integer of at most `2^31 - 1` (the
    largest delay a Node timer honours; Python applies the same bound), checked at construction;
    `maxBatch` and `maxBodyBytes` are positive safe integers through the same helper as
    `maxTokens`. Each option, required ones included (`transport`, `model`, `url`), is read once.
    The required `model` of `httpDetector` / `HttpDetector` must satisfy the `revision` rule
    (string, single-line identifier pattern, 1..128 code points), because it is the default
    `revision` and part of the detector id; otherwise `TypeError` / `ValueError` (Task 002-13
    review, round 2: TS built `sidecar:null` from `model: null` while Python raised
    `AttributeError`). A missing required argument is Python's own call `TypeError` (raised before
    the constructor body runs); TS throws `TypeError` from the same check. String options are
    stored as exact `str` copies in Python (`url`, `model`, `revision`, `auth_token`,
    `detector_id`), and pattern checks match the whole string (`fullmatch`; a trailing line feed is
    rejected in both runtimes). Shared vectors pin `null` / `None` for every such
    option (Task 002-13 review, MINOR-1; before it, TS threw on `id: null` and `authToken: null`
    while Python treated `None` as absent).

  A test string holds a line break that Python `splitlines()` and JS treat differently and an astral character.
- **`maxUnits` in `detect`:** `detect` forwards `maxUnits` unchanged and does not validate it. A
  non-judge detector ignores the value. `llmJudge` validates it (rule C-12).
- **Windowed norms:** the `deadlineMs + 250` ms hard cut-off and the budget order are unchanged.
- **Data-model state:** `ErrorCode` has 17 members (section 4.1); `decision/2` and `audit/2` add
  only `detector_error`. `buildAuditRecord` emits `schema: "inguard.audit/2"`.
- **Neighbour-rule trace:**
  - Custom detector `acme:rules` throws on window 2, policy `on_detector_error: hold`:
    `detector_error` -> `hold`. With `channel_error_overrides.title = audit` -> `audit`.
  - `llmJudge` with `id: "acme:judge"` throws: `judge_error`. The class follows the instance.
  - Custom prefilter `acme:pre` scores 3 of 4 windows: window 4 is flagged for the judge and the
    result carries `detector_error` with source `acme:pre`. A `sidecar:*` prefilter gives
    `sidecar_error`.
  - A provider SDK raises `ValueError("bad json")` with `on_detector_error: pass`. Before:
    `judge_error` -> `pass`. After: `judge_invalid` -> `hold`. The CHANGELOG lists it.
  - `detector_error` in an `audit/1` validator fails (enum); the consumer re-pins to `/2`.

### Rule C-12: Judge rubric `{{MAX_UNITS}}` and the `maxUnits` option (AD-6)

- **Input owner:** `maxUnits` comes from trusted policy (`span.max_units`) through `runGuard`, or
  from a consumer that calls `detect` directly. Bundled rubric bytes are trusted and pinned. A
  literal rubric is consumer text.
- **Procedure:**
  1. At construction: derive `id` and `revision` from the unsubstituted rubric (`judge:wi63-v2`;
     a literal rubric gets `judge:custom` and the first 12 hex digits of `sha256(text)`). A literal
     rubric that holds an unpaired surrogate is rejected at construction in both runtimes
     (`TypeError` / `ValueError`); before, Python raised `UnicodeEncodeError` while TS hashed U+FFFD
     (Task 002-14 review, MINOR-5).
  2. On the first `run` (cached unsubstituted): load the rubric text (a bundled id after
     `verifyAssetPins`), normalize CRLF, trim the end.
  3. Per `run` call, after the deadline check: resolve `maxUnits` once: absent, `undefined`,
     `null`, `None` -> `2`. Present and not a positive safe integer (TS: a `number` with
     `Number.isSafeInteger` and `>= 1`; Python: an exact `int` copy of a non-`bool` `int`, in
     `1..2^53 - 1`, the same check as `max_tokens`) -> add `judge_error`, send no transport call.
     A Python `float` such as `2.0` is rejected while TS cannot tell `2.0` from `2`; no vector
     asserts it. The policy path is unaffected: the policy loader converts integer-valued floats to
     `int` in Python.
  4. Per call: replace every occurrence of `{{MAX_UNITS}}` by the decimal digits of the integer.
  5. Per call: append the substituted text to the fence `system` block; the retry note is unchanged.
- **Windowed norms:** `runGuard` passes `policy.span.max_units` on the first call and on every
  retry call, so the quote limit the judge sees equals the limit `verifySpan` enforces. The policy
  schema bounds `span.max_units` to `1..2^53 - 1` (the judge's range), and `runGuard` checks the
  resolved `policy.span.max_units` once before the first detector call and fails closed with
  `core:runguard/policy_invalid` (always `hold`) when it is not a positive safe integer, so a
  policy value can never turn into an overridable `judge_error` that resolves to `pass` (Task
  002-14 review, B-1).
- **Data-model state:** `policy_sha256` identifies the rubric only when the judge is built from
  the rubric that the policy names. `runGuard` does not check this (AD-6).
  One `wi63-v2` sha256 covers every `max_units`. Measurement identity is
  the pair (rubric sha256, `span.max_units`), or `policy_sha256`. A `wi63-v1` measurement does not
  transfer to `wi63-v2`; a measurement at one limit does not transfer to another.
- **Neighbour-rule trace:** `span.max_units = 3`, judge on `wi63-v2`. Call 1 states "3". A window
  returns a `critical` quote over 3 units; it verifies. A quote over 4 units fails `verifySpan`
  (`not_found`); retry call 2 carries `maxUnits: 3` again and states "3". A consumer that keeps
  `wi63-v1` sees the fixed "2" while `verifySpan` accepts 3 units; `runGuard` does not report
  it (AD-6). Direct `detect` without `maxUnits`: the text states "2".
- **Wording:** the `{{MAX_UNITS}}` line reads correctly for any positive integer in EN and RU.
  The rubric owner approves the wording (TASK 002 OQ-4). This document fixes no wording.

### Rule C-13: One YAML character gate, directive gate, tag gate, and structure gate for policies and rule packs (AD-3)

- **Input owner:** policy text can come from a tenant-facing editor; rule-pack text is a trusted
  asset but the loader is public. Both are treated as untrusted text.
- **Why two gates.** PyYAML reads `U+0085`, `U+2028`, `U+2029` as YAML 1.1 line breaks; the
  `yaml` package does not. The same text is then split into different lines, and the libraries
  differ on directives and on folding inside quoted scalars. Measured on rule packs:
  - `--- # c`, `U+0085`, `%TAG !! tag:example.com,2000:` and then a pack: TS loads it, PyYAML
    raises `ParserError`.
  - `pattern: "ignore<U+0085>previous"`: PyYAML folds the break to a space and finds one hit;
    TS keeps it and finds none.
  - `yaml` honours a `U+FEFF` at a line start; PyYAML does not.
- **Why a fourth gate and a wider Gate A (L-12, Amendment 9, 2026-12-01).** Gates A to C closed
  the directive, exotic-break, BOM and tag differences. The two libraries still disagree on
  other raw texts, because `yaml` (failsafe schema, YAML 1.2) and PyYAML `SafeLoader` (YAML 1.1
  scanner) are different parsers. A differential ran over 91,473 generated texts. Templates put
  every C0, DEL, C1 and Unicode-space code point, CR and CRLF in 50 places; further sets hold
  column-0 tokens inside quoted, flow and block scalars, mutations of the bundled packs, random
  nested documents, and block-scalar headers and bodies. The raw libraries differ on 6,627 texts.
  The loader as implemented (Gates A, B, C) still differs on 5,283. Two further runs with fresh
  seeds (42,947 and 48,547 texts) found 1,110 and 1,311 such texts for rule packs, and 410 and
  601 for policies. The classes follow, with the count each new rule closes when it alone is
  switched off (counts overlap):
  - controls and non-characters: PyYAML's reader rejects everything outside
    `\t \n \r U+0020..U+007E U+0085 U+00A0..U+D7FF U+E000..U+FFFD U+10000..U+10FFFF`; `yaml`
    accepts them: 1,392 (A1);
  - TAB: accepted by `yaml` in places where PyYAML raises (`lang\t: "en"`, a TAB before a
    comment) and the reverse: 143 (A1);
  - bare CR: split as a line break by PyYAML, differently by `yaml`: 79 (A1);
  - lone surrogates (raw): 40; surrogate escapes (`"\ud83d\ude00"` is one code point in TS and
    two lone surrogates in Python; `"\ud800"` cannot be encoded as UTF-8 in Python): found by
    value comparison, pinned by vectors (A1, A2);
  - a bare CR in the Gate B line model (B-1): `yaml` breaks lines on `\n` and `\r\n` only,
    so `# c\rX\n%FOO\n---\n<pack>` (also `%YAML 1.1`, `%YAML 1.2`, `%TAG`, `# c\r---\n%FOO`,
    `# c\rkey: v\n%FOO`) loads in TS and is rejected by Python (A1);
  - a directive after `...` with no document (M-1): `<pack>...\n%FOO\n` and the five variants
    load in TS and raise in Python; `...\n...\n` raises in TS only (A4);
  - the empty verbatim tag `!<>` (B-3): TS composes it with no tag and no error, PyYAML
    raises a scanner error (Gate C, lexer detection);
  - depth: 1,000 nested collections raise `RecursionError` in Python and `RangeError` in TS
    (D6, and D2 on events);
  - a file that starts with two byte-order marks (B-2): TS strips one when decoding, Python
    keeps both (A1, file decoding);
  - a line that starts with `?` or `:` (explicit key, empty key `: x`, a value line `: v`
    under a key on the previous line, also after `- `): TS reads `? x` as value `null` and
    PyYAML as `""`, TS accepts `: x` and `h\n  : v` where PyYAML raises: 153 (A3);
  - multi-line quoted scalars: `yaml` requires every continuation line to be indented deeper
    than the parent block, PyYAML does not; the folding of `\` + line break + blank line
    differs (`"x y"` vs `"x\ny"`); this covers `---`, `...`, `%x`, `#` at column 0 inside a quoted
    scalar from the L-12 report: 859 (D1);
  - a `#` directly after a closing quote or empty flow (`"en"#c`): `yaml` raises, PyYAML
    starts a comment (found by the held-out run, 3 texts): (D1, D2);
  - a quoted scalar the `yaml` lexer cuts at the end of its first line: for `version: "1.0.0\"`
    followed by a line with a later `"`, `yaml` loads `1.0.0"` as a closed scalar (its check
    sees a final `"` and does not look for an escape), PyYAML reads one scalar to the later
    quote: (D1);
  - non-empty flow collections: PyYAML reads every `?` and every `:` at the start of a token
    as an indicator, `yaml` follows YAML 1.2 (`[?a]` is the plain scalar `?a`; `[1, :2]` holds
    `:2`; `{x}` holds `null` against `""`); multi-line flow needs indentation in `yaml` only: 57
    (D2);
  - collection as key (`[]: x`): `yaml` stringifies the key, PyYAML raises `TypeError`, which is
    not a `YAMLError` and would escape the Python rule-pack loader (D3);
  - block scalars (`|`, `>`): indentation indicators (`|2`), whitespace-only and `#` lines,
    `...` / `---` lines, and a block scalar at the end of a text without a final line break
    (`x\n` in TS, `x` in Python): 287 (D4);
  - anchors and aliases: anchor-name alphabets differ (`&x#`, `&id:`), and TS caps alias
    expansion where Python does not: 10 (D5).
- **Definitions.** A space is `U+0020` and nothing else after Gate A (`U+0009` is rejected before
  Gate B reads a line, so Gate B's TAB clause stays only as defence); `U+00A0` and the Unicode
  spaces are not spaces here. A line break is `\n` or `\r\n` (a bare `\r` is rejected by A1).
- **Gate A, raw-text gate (both runtimes, both kinds, first, YAML text only).** A policy text
  whose first non-space code point is `{` goes to the strict JSON reader and never reaches
  Gate A; a TAB, a `\ud83d\ude00` escape or a non-empty `[...]` is valid JSON policy text.
  - **A1, characters.** Reject the text when it contains any of these:
    - `U+0000..U+0009`, `U+000B`, `U+000C`, `U+000E..U+001F`: every C0 control including TAB.
      The only controls allowed are `\n` and a `\r` directly followed by `\n`.
    - `U+007F..U+009F`: DEL and the C1 range, which includes `U+0085`.
    - `U+2028`, `U+2029`, `U+FFFE`, `U+FFFF`.
    - An unpaired surrogate: a high one not followed by a low one, or a low one not preceded by
      a high one.
    - A `\r` not followed by `\n`.
    - `U+FEFF` anywhere except as the single first code point.

    File loaders decode UTF-8 strictly and must not strip a byte-order mark themselves: TS
    `new TextDecoder('utf-8', {fatal: true, ignoreBOM: true})` (the default `ignoreBOM: false`
    drops one leading `U+FEFF` before Gate A runs), Python `path.read_bytes().decode('utf-8')`
    (keeps the byte-order mark and every `\r`; `read_text` is not used, because its universal
    newlines turn a bare `\r` into `\n` before Gate A runs — Task 002-18 review, round 2,
    N-1). Gate A then sees the same text in both runtimes, strips exactly one leading `U+FEFF`,
    and rejects a second one and a bare `\r`. A file that starts with two byte-order marks is
    rejected in both; before, TS loaded it and Python rejected it. The same decoding applies to
    every file that a library code path reads and hands to a policy or rule-pack loader (the
    rule-pack file loader and the eval-kit policy file). The install smoke scripts read the
    bundled `default-v1.yaml`, which holds no `\r` and no byte-order mark (the asset tests and
    the policy character gate already fail on either), and are not loader paths.

    For policies A1 is the existing character gate plus the unpaired-surrogate clause; policies
    keep rejecting a leading `U+FEFF`. For rule packs it widens the first version of Gate A
    (`U+0085`, `U+2028`, `U+2029`, `U+FEFF`); a leading `U+FEFF` is stripped once afterwards.
    Both libraries then see only the common printable alphabet plus `\n` and `\r\n`.
  - **A2, surrogate escapes.** Reject the text when it contains, anywhere, a backslash followed
    by `u` and four hex digits that spell `D800..DFFF` (case-insensitive), or by `U0000` and
    four hex digits that spell `D800..DFFF`: the regular expression
    `\\(?:u[dD][89a-fA-F][0-9a-fA-F]{2}|U0000[dD][89a-fA-F][0-9a-fA-F]{2})`. The scan is on raw
    text and does not know the scalar style, so the same characters in a comment, a plain or
    a single-quoted scalar are rejected too; that over-rejection is accepted because no
    schema needs them. Authors write an astral code point as the raw character or as
    `\U0001F600`, which both libraries decode to one code point.
  - **A3, key-indicator lines.** After the leading `U+FEFF` is removed, split the text on `\n`
    (drop a trailing `\r`). Reject the text
    when a line matches `^ *(?:- +)*[?:](?: |$)`: after leading spaces and any `- `
    entries, a `?` or `:` followed by a space or the end of the line. This removes explicit
    keys (`? k`), empty keys (`: v`), the value line of an explicit key, and an implicit key
    whose `:` stands on a later line; an author writes `k: v`. A continuation line of a plain
    scalar that starts with `? ` or `: ` is rejected too (accepted over-rejection).
  - **A4, document-end lines.** Reject the text when a line (as for A3) matches
    `^\.\.\.(?: |$)`, a `...` document-end marker. `yaml` and PyYAML disagree on what may
    follow it: a directive after `...` with no document after it (`<pack>...\n%FOO\n`, also
    `%YAML 1.1`, `%YAML 1.2`, `%TAG ! tag:x.com,2000:`) loads in TS and raises in Python
    (M-1), and `...\n...\n` raises `MULTIPLE_DOCS` in TS only. A directive can legally
    appear only at the start or after `...`, so with Gate B on the leading run and A4 on
    every later `...`, no directive reaches either parser. Rejected: a Gate B that rejects
    every line starting with `%`; it also closes M-1 but not `...\n...`, so it would need
    A4 anyway. Authors drop the `...`; a single leading `---` stays valid, and a later
    `---` is a second document, which both libraries reject.
  Fail-closed reject is chosen over splitting lines on the exotic breaks: splitting would need a
  third line model that matches neither library. Authors write the characters as escapes inside
  double-quoted YAML (`\x85`, `\N`, `\L`, `\P`, `\u0085`, `\t`), which both libraries decode
  identically (checked 2026-12-01 against both parsers for `\t`, `\x00`, `\u0000`, `\x85`,
  `\N`, `\L`, `\P`, `\_`, `\e`, `\/`, `\U0001F600`).
  - **Why both libraries then agree on raw text.** After A1 both readers accept the same code
    points and the same two line-break forms, so a difference in the reader, in the line
    model, or in how a control character is treated cannot occur. A2 removes the one escape
    family whose decoded string differs. A3 removes the one line shape, ahead of any scalar,
    where the libraries pair keys with values differently.
  - Rejected: allow TAB inside scalars only. It needs the scalar extents, so it moves to the
    parsed tree, where it would still have to match both scanners on 25 of 50 probed
    placements. Rejected: reject only the controls the L-12 report lists (TAB, form feed,
    `U+001C`): PyYAML's reader also rejects DEL, C1, `U+FFFE`, `U+FFFF`, lone surrogates and
    NUL, and `yaml` accepts them (1,337 of the texts). Rejected: emulate PyYAML's scalar
    folding of CR or of a lone CR in TS (a third line model).
- **Gate B, directive gate (both runtimes, both kinds, after Gate A, before the YAML library):**
  1. Remove one leading `U+FEFF`.
  2. Read lines, split on LF and CRLF only (Gate A has already rejected every bare CR; before
     Amendment 9 the model also split on a bare CR, which `yaml` does not, so `# c\rX\n%FOO`
     was a comment line plus a directive for this gate and one comment line for `yaml`; B-1).
     Skip a line that is empty, consists of
     spaces only, or whose first non-space code point is `#`.
  3. A line whose first code point is `%` -> reject. Any other line (content, `---`) ends the run.
  4. Accept `key: "%x"` and `key: |` followed by an indented `  %x`. Reject `%FOO`, `%TAG`,
     `%YAML 1.2` (single or duplicate), a directive after a comment, and a directive after a BOM.
  5. Vector `a: 1\n%x: 2` is rejected by both runtimes, but not by Gate B: the first line ends
     the run. Both YAML libraries refuse the stray `%` line (checked 2026-11-30: PyYAML raises
     `ScannerError`; the `yaml` package reports one parse error). The developer re-checks both
     loaders before committing, as for AC-9.2.
  Gate A makes the earlier sub-rules redundant: an exotic break or a non-leading `U+FEFF` cannot
  reach Gate B.
- **Gate C, explicit-tag gate (both runtimes, both kinds, on the parse):** reject the
  text when any node carries an explicit tag. This covers `!`, `!!`, `!<...>` and local tags
  (`!foo`) and the empty verbatim tag `!<>` on scalars, mappings, and sequences. The rule is
  stated on the parse (events in Python, lexer tokens in TS), not on raw text, because a raw
  `!` is legal inside quoted scalars, comments, and plain scalars.
  - Detection, Python: the parse events (`yaml.parse`): a `ScalarEvent`, `MappingStartEvent`,
    or `SequenceStartEvent` whose `tag` is not `None`. PyYAML raises a scanner error on the
    empty verbatim tag `!<>`, so the text is rejected there.
  - Detection, TS (changed by Amendment 9, B-3): the lexer, not the node tree. For every
    string `s` of `new Lexer().lex(text)` (package `yaml`), the text is rejected when
    `CST.tokenType(s) === 'tag'`. The node tree is not enough: `yaml` resolves `!<>` to `''`
    and composes the node with no `tag`, no error and no warning (`description: !<> ok`
    loads in TS), so the earlier "a node whose `tag` is defined" test missed it. The policy
    loader's tag check uses the same lexer test, for the same reason. Checked 2026-12-01: the
    lexer reports a tag token on `!!null`, `!foo`, `! x`, `!`, `!<tag:yaml.org,2002:str>`,
    `!<>` (also after an anchor, before an anchor, on a key, on a sequence entry, after
    `--- `, inside a flow collection) and `!!map`; it reports none for `wow!`, `"x!y"`,
    `x !!int`, `'a !!int b'`, `b!c`, a block scalar line `!!int 1`, and a `# !!null`
    comment. Both gates agree on all texts of the differential (0 differences, below).
  - Errors: the same as Gate B (`PolicyError` / `policy_invalid`; `RangeError` / `ValueError`
    from the rule-pack loader).
  - **Why.** The TS loader uses the failsafe schema (every scalar a string) and Python
    `SafeLoader` constructs the tagged type, so `description: !!null ""` loads as `""` in TS and
    `None` in Python (L-11). Rejecting every explicit tag removes the difference by construction.
    The policy loader already rejects explicit tags; Gate C gives rule packs the same rule and
    one shared vector set.
  - The bundled `assets/rules/*.yaml`, `assets/policies/default-v1.yaml`, and
    `eval/stop-eval-policy.yaml` contain no tag (a grep for `!` over them found no match on
    2026-12-01); they stay loadable. A consumer pack with a tag must drop it.
  - Rejected: raw-text detection (a `!` in a quoted scalar, block scalar, or comment would trigger,
    or the rule would need a second YAML lexer). Rejected: accept `!!str` only — it adds a
    one-tag exception for no consumer need.
- **Gate D, structure gate (both runtimes, both kinds, on the parsed node tree, after Gate C;
  L-12).** The two libraries parse a text that clears Gates A to C into the same tree only for
  a subset of YAML. Gate D rejects every node outside that subset. It is stated on the tree
  and on the source slice of a node, because the rule needs scalar and collection extents,
  which raw text does not give without a third lexer. The rules (a text that breaks any of
  them is rejected):
  - **D1, quoted scalars.** A double- or single-quoted scalar is on one line, is closed, and is
    not followed directly by `#`.
    - (a) Its source slice holds no line break.
    - (b) Its last code point is the closing quote, not an escaped one (`\"`, an odd run of
      backslashes before it) and not a doubled one (`''`).
    - (c) The code point after it is not `#`; a comment needs a space before it.

    Authors keep each quoted scalar on one line. A long pattern stays on one line or uses the
    `{{...}}` macros.
  - **D2, flow collections.** A flow collection (`[...]` or `{...}`) is empty, on one line, and
    not followed directly by `#`. `[]` and `{}` stay (`default-v1` and `eval/stop-eval-policy.yaml` hold
    `protected: []` and `allow_prefixes: []`; `<policy>` holds `default: {}`); every non-empty
    flow collection is rejected. An author writes a
    block sequence or mapping. A policy text that is a JSON object goes to the JSON reader
    (see Gate A) and keeps its flow syntax.
  - **D3, keys.** The key of every mapping entry is a scalar node (not a collection, not an
    alias). After A3 and D2 the only collection that can still reach a key position is an
    empty flow collection, `[]: x` or `{}: x`.
  - **D4, block scalars.** A scalar written with `|` or `>` is rejected, whatever its header.
    The bundled packs and policies hold none ("All scalars are quoted strings", `en-core.yaml`).
  - **D5, anchors and aliases.** A node with an anchor, and every alias node, is rejected. The
    policy loader already rejects both with `PolicyError`; rule packs now do the same. This
    also closes the alias cap: `toJS` of `yaml` raises `Excessive alias count` above 100
    aliases and PyYAML has no cap (vector `reject-alias-over-cap`, 101 aliases).
  - **D6, depth.** More than 64 nested collections (block or flow, the root counts) is
    rejected; 64 is accepted. Python counts `MappingStartEvent` / `SequenceStartEvent` frames
    on the `yaml.parse` events, before any composition; TS counts collection ancestors while
    visiting. Without it PyYAML's composer raises `RecursionError` where `yaml` raises
    `RESOURCE_EXHAUSTION` at another depth (`- ` repeated 1,000 times loads in TS and not in
    Python). The policy loader keeps its own depth caps (`MAX_JSON_DEPTH = 64`); D6 uses the
    same number but counts the root, so YAML policy text allows 64 nested collections where
    JSON policy text allows 65 (an empty innermost collection at depth 64). Both runtimes agree
    on both forms; the one-level difference between the two forms is accepted (Task 002-18
    review, orchestrator clarification).
  - **D7, key length.** The span from a mapping key's first code point to its `:` indicator
    (the key text plus any spaces between the key and `:`) holds at most 512 code points; a longer
    span is rejected; 512 is accepted. Both runtimes count code points over that span. Without it
    `yaml` rejects an implicit key whose `:` comes more than 1,024 UTF-16 units after the key's
    start, while PyYAML counts 1,024 code points, so a key of 513 to 1,024 astral characters, or a
    shorter key padded with spaces before `:`, loaded in Python and failed in TS (free-form keys
    such as `args_schema` property names in policies; Task 002-18 review, rounds 2 and 3, N-2 and
    N-6; orchestrator amendment). 512 code points are at most 1,024 UTF-16 units, so every
    accepted span is below both libraries' limits.
  - **Detection.** Python reads the same `yaml.parse` events that Gate C reads: `ScalarEvent.style`
    (`'"'`, `"'"`, `'|'`, `'>'`), `start_mark.line` against `end_mark.line`, `end_mark.index`
    into the text for D1(c) and D2, `flow_style` and a child counter per collection frame for D2,
    a key/value parity flag per mapping frame for D3, `anchor` and `AliasEvent` for D5. TS visits
    the `parseDocument(text, {schema: 'failsafe'})` tree (the policy loader keeps its core
    schema options): `Scalar.type` (`QUOTE_DOUBLE`, `QUOTE_SINGLE`, `BLOCK_LITERAL`,
    `BLOCK_FOLDED`), `node.range` (`text.slice(range[0], range[1])` for the line-break and
    closing-quote checks, `text[range[1]]` for `#`), `node.flow` with `items.length`,
    `isScalar(pair.key)`, `node.anchor`, `isAlias`. The unit of an offset is the
    runtime's own (UTF-16 in TS, code points in Python); each check reads a neighbour or tests for
    a line break, so the unit does not matter. Python's scanner never yields an unclosed scalar,
    so D1(b) can only fire in TS; it is there because the `yaml` lexer cuts an under-indented
    multi-line quoted scalar at the end of its first line and reports no error when that cut
    falls after an escaped or a doubled quote. In that case Python reads a multi-line scalar and D1(a)
    rejects it. The two libraries therefore reject the same text.
  - **Why both libraries then agree.** Every construct on which the differential found a
    difference is on the rejected side of A3, A4 or D1 to D6: the remaining syntax is block
    mappings and sequences, plain and one-line quoted scalars, empty `[]` / `{}`, comments, and
    a single `---` marker at the start. On that syntax a failure in either library is a reject in both
    (both raise on the same bad indentation, duplicate keys, bad escapes, multiple documents, a
    key longer than 1,024 characters, a mapping value in the wrong place), and an accepted text
    loads to the same strings. Multi-line plain scalars stay: both fold them to the same
    string and both reject a continuation line that is not indented. This is evidence on 182,967
    generated texts, not a proof over the YAML grammar; Gate D is the place a later
    differential result lands as one more rule (see Residual).
  - **Errors.** The same as Gates B and C (`PolicyError` / `policy_invalid`; `RangeError` /
    `ValueError`). Python evaluates Gate D (and Gate C) on the `yaml.parse` events before
    `yaml.load` composes anything, so D2 rejects `[[[[...` at the first child and D6 caps the
    depth, and no composer recursion happens on a rejected text. Every exception the
    Python loaders can still see while parsing, gating or composing is mapped to the
    contract kind: a `yaml.YAMLError`, a Gate D reject, a `RecursionError`, a `TypeError`
    (D3's case: a collection key is unhashable) or any other non-`BaseException`-exit error
    becomes `ValueError` in the rule-pack loader and `PolicyError` / `policy_invalid` in the
    policy loader. No other exception class leaves a loader (today a 1,000-level flow
    collection raises `RecursionError` in Python and `RangeError` in TS; a collection key
    raises `TypeError`). TS maps a `yaml` parse error, a lexer error and a stack overflow to
    `RangeError` (packs) / `PolicyError` (policies) in the same way.
  - **Consequences for authors.** A consumer pack or YAML policy that uses a multi-line quoted
    scalar, a non-empty flow collection (`allow_schemes: [https]`; a JSON-style pack),
    a block scalar, an anchor, an explicit key or a TAB is rejected in both runtimes. The
    rewrite is local: block list `- https`, a quoted one-line string, `\t` in a double-quoted
    scalar. A policy may stay in JSON form. A rule pack is YAML only (the loader never had a
    JSON branch), so a pack written as one JSON object is rejected by D2.
  - Rejected: emulate the indentation rule of `yaml` for multi-line scalars in Python (or the
    reverse); a third scanner. Rejected: reject flow collections that hold `?` or a leading `:`
    only: PyYAML's plain-scalar end rules inside flow differ in more places than those two (the
    held-out run found `z?: "q"` and `a? ,` after the first rule set), so the rule would grow
    a character list per finding. Rejected: reject only block scalars with an indentation
    indicator: whitespace-only and `#` lines inside a block scalar, and a block scalar at the
    end of a text without a final line break, still differ. Rejected: append a final `\n` before
    parsing (normalising); it fixes the end-of-text case only. Rejected: map TS `null` to `""`
    for an entry without a value (normalising); A3 and D2 remove every way to write such an
    entry. Rejected: keep anchors for rule packs; the alias cap differs (`yaml` stops at 100
    aliases with `Excessive alias count`, PyYAML does not), so a pack can load in one runtime
    only.
- **Outcome:** policies fail as `PolicyError` (`policy_invalid`); rule packs raise `RangeError`
  (TS) / `ValueError` (Python) from the rule-pack loader, for all four gates. Error wording and
  order stay runtime-specific; only the code is stable (README). The order is A, B, parse, C, D.
  A text that fails the YAML library's own parse is rejected as before, with the same codes.
- **L-1 scope.** The closure of L-1 (Task 002-38) depends on Gate A for rule packs. Without it
  the differential stays open for packs, so L-1 is not closed by Gate B alone.
- **Windowed norms:** Gate A reads the whole text once, linear in its length (A1 and A2 one
  pass each, A3 one pass over the lines). Gate B reads only the leading run. Gate D visits each
  node once and slices each quoted scalar once, linear in the text. The existing bracket
  pre-check, node and depth caps run as before.
- **Data-model state:** none. `corpus/yaml_directives.json` holds `{kind: policy | rule_pack, text,
  outcome}` vectors; the parity runner pins the count. `<pack>` is a minimal valid rule pack and
  `<policy>` a minimal valid policy.
- **Vectors.** Outcome of every reject: `policy_invalid` for policies; `RangeError` (TS) /
  `ValueError` (Python) for rule packs. The developer confirms each accept vector in both loaders
  before committing.
  - Existing in the corpus: `rule_pack:reject-stray-percent-line` (`a: 1\n%x: 2` completed to a
    pack) and `rule_pack:accept-quoted-percent` (a later quoted scalar holds `%x`).
  - Rule packs, reject (Gate B; the two TAB vectors are rejected earlier, by Gate A (A1), since
    Amendment 9; the outcome and the ids stay):
    - TAB + `# c\n%FOO\n---\n<pack>`;
    - TAB + `\n%FOO\n---\n<pack>`;
    - `# c\n%FOO\n---\n<pack>`.
  - Rule packs, reject (Gate A):
    - `U+0085` + `%FOO\n---\n<pack>`, and the same with `U+2028` and with `U+2029`;
    - `# c\n` + `U+FEFF` + `%FOO\n---\n<pack>`, and `# c\n` + `U+FEFF` + `\n---\n<pack>`;
    - `# c` + `U+0085` + `%TAG !! tag:example.com,2000:\n---\n<pack>`, the same with `U+2028`
      and with `U+2029`, and `# c` + `U+0085` + `%FOO\n---\n<pack>`;
    - `--- # c` + `U+0085` + `%TAG !! tag:example.com,2000:\n<pack>`;
    - a pack with `pattern: "ignore` + `U+0085` + `previous"` (raw character);
    - a pack with `description: "a` + `U+2028` + `b"` (raw character).
  - Rule packs, accept (identical result in both runtimes):
    - `# c\n---\n<pack>`;
    - a pack with `pattern: "ignore\x85previous"` (a backslash and `x85` in the YAML source, decoded by YAML); the
      pattern holds `U+0085` after decoding and the pack loads (lint rejects that literal under
      C-15; loading does not);
    - a pack with `description: "a\x85b"`; both runtimes load the same description.
  - Policies, reject (character gate or Gate B): `U+0085` + `%FOO\n---\n<policy>`; `# c` +
    `U+0085` + `%TAG !! tag:example.com,2000:\n---\n<policy>`; `# c\n` + `U+FEFF` +
    `%FOO\n---\n<policy>`; `--- # c` + `U+0085` + `%TAG !! tag:example.com,2000:\n<policy>`.
- **Vectors for Gate C (`corpus/yaml_directives.json`; `<pack>` / `<policy>` as above):**
  - Rule packs, reject: a rule `description: !!null ""`; `description: !!int "1"`;
    `description: !!bool "true"`; `description: !!str x`; `description: !foo x`;
    `description: ! x`; `description: !<tag:yaml.org,2002:str> x`; a rule entry written
    `- !!map {id: r, family: f, pattern: p}`; `rules: !!seq []`.
  - Policies, reject: `policy_id: !!str x`; `version: !foo "1"`; a `defaults:` mapping tagged
    `!!map`.
  - Rule packs and policies, accept (identical result in both runtimes): `description: "wow!"`;
    `description: wow!`; `description: 'a !!int b'`; `description: x !!int`; a block scalar
    `description: |` followed by an indented line `!!int 1` (rejected since Amendment 9, by D4;
    see the L-12 vectors); a comment `# !!null` on its own line; the bundled packs and
    `default-v1` (load unchanged).
- **Vectors for the L-12 amendment (`corpus/yaml_directives.json`; `<pack>` is
  `schema: "inguard.rules/1"`, `pack: "unit-pack"`, `lang: "en"`, `version: "1.0.0"` and one rule
  `id: "r1"`, `family: "f"`, `description: "ok"`, `pattern: "ignore previous"`; `<policy>` as
  above; an edit names the field of `<pack>` or `<policy>` it changes; every other line is
  unchanged).** 148 new vectors (116 for rule packs, 32 for policies; 26 accept, 122 reject), so
  the pinned count goes from 78 to 226. Each was run in both runtimes against the reference
  gates (outcome as listed, 0 differences) and each accept vector was loaded by the current
  loaders in both runtimes. Ids carry the prefix `rule_pack:` or `policy:`.
  - Five existing accept vectors change to reject and are renamed `reject-...`:
    `rule_pack:accept-block-scalar-percent`, `rule_pack:accept-block-scalar-tag-line`,
    `rule_pack:accept-anchor-on-scalar`, `policy:accept-block-scalar-percent`,
    `policy:accept-block-scalar-tag-line` (D4 and D5). The intent of the first two (a `%x` or
    `!!int` is text, not a directive or a tag) stays covered by `accept-quoted-percent` and
    `accept-bang-double-quoted`.
  - A1, rule packs, reject: `reject-tab-lead-comment-doc` (TAB + `\n# c\n---\n<pack>`; the
    vector dropped from Task 002-18, its new outcome is reject); `reject-tab-lead-comment-end`
    (TAB + `# c\n...\n<pack>`); `reject-tab-before-colon` (`lang\t: "en"`);
    `reject-tab-after-quote` (`lang: "en"` + TAB); `reject-tab-in-pattern` (TAB inside the
    `pattern` string); `reject-c0-{ff,vt,fs,us,nul,soh,esc}-after-quote` (`U+000C`, `U+000B`,
    `U+001C`, `U+001F`, `U+0000`, `U+0001`, `U+001B` after `lang: "en"`); `reject-c0-fs-in-key`
    (`la` + `U+001C` + `ng:`); `reject-c0-ff-in-pattern`; `reject-del-in-description`
    (`U+007F`); `reject-c1-80-in-description`, `reject-c1-9f-in-description`;
    `reject-fffe-in-description`, `reject-ffff-in-description`;
    `reject-lone-high-surrogate-raw` (`U+D800`), `reject-lone-low-surrogate-raw` (`U+DC00`);
    `reject-bare-cr-lead` (`\r# c\n<pack>`), `reject-bare-cr-in-description`,
    `reject-bare-cr-end` (`<pack>` + `\r`), `reject-bare-cr-line-break` (every `\n` of `<pack>`
    written `\r`).
  - A1, rule packs, accept: `accept-escaped-tab-in-pattern` (`ignore\tprevious` as a
    backslash-t escape); `accept-astral-raw` (`U+1F600` raw in `description`);
    `accept-nbsp-and-zwsp-raw` (`U+00A0`, `U+200B`); `accept-crlf-all` (`<pack>` with CRLF);
    `accept-crlf-comment-doc-start` (`# c\n---\n<pack>` with CRLF); `accept-bom-leading-crlf`
    (`U+FEFF` + `<pack>` with CRLF).
  - A2, rule packs, reject: `reject-escaped-surrogate-pair` (`description: "\ud83d\ude00"`),
    `reject-escaped-high-surrogate` (`"\ud800"`), `reject-escaped-low-surrogate-upper`
    (`"\uDFFF"`), `reject-escaped-surrogate-U` (`"\U0000D800"`),
    `reject-escaped-surrogate-in-pattern`, `reject-surrogate-text-single-quoted`
    (`description: '\ud800'`, over-rejected by design), `reject-escaped-backslash-then-surrogate-text`
    (`"\\ud800"`, same). Accept: `accept-escaped-astral-U` (`"\U0001F600"`),
    `accept-escaped-bmp-u` (`"\u0041\ud7ff\ue000"`).
  - A3, rule packs, reject: `reject-explicit-key-block` (`? pack\n: "unit-pack"`),
    `reject-explicit-key-no-value` (`<pack>` + `? x\n`), `reject-explicit-key-empty`
    (`<pack>` + `?\n`), `reject-empty-key-line` (`<pack>` + `: x\n`),
    `reject-explicit-key-in-sequence-item` (`  - ? id\n    : "r1"`), `reject-colon-line-after-key`
    (`pack\n  : "unit-pack"`). Accept: `accept-question-and-colon-in-quoted`
    (`description: "a ? b : c"`), `accept-question-start-of-quoted` (`"? x"`),
    `accept-colon-in-quoted-description` (`"a:b: c"`).
  - D1, rule packs, reject: `reject-dq-multiline-indented` (`description: "ok` + LF + 6 spaces +
    `ok"`), `reject-sq-multiline-indented`, `reject-dq-multiline-col0` (continuation line at
    column 0), `reject-dq-multiline-doc-end-col0` (`pattern: "ignore\n... previous"`),
    `reject-dq-multiline-doc-start-col0` (`\n--- previous`), `reject-dq-multiline-percent-col0`
    (`\n%x previous`), `reject-dq-multiline-hash-col0` (`\n# previous`),
    `reject-sq-multiline-doc-end-col0`, `reject-dq-escaped-newline-fold`
    (`"x\` + LF + LF + ` y"`; TS `x y`, Python `x\ny`), `reject-dq-escaped-closing-quote`
    (`version: "1.0.0\"`; TS loads it, Python raises today), `reject-sq-doubled-closing-quote`
    (`description: 'ok''`), `reject-dq-multiline-crlf`, `reject-dq-hash-adjacent`
    (`lang: "en"#c`), `reject-sq-hash-adjacent`. Accept: `accept-dq-escaped-quote-single-line`
    (`"a\"b"`), `accept-sq-doubled-quote-single-line` (`'it''s'`), `accept-dq-escaped-newline`
    (`"a\nb"`), `accept-hash-after-space-comment` (`lang: "en" # c`), `accept-hash-inside-plain`
    (`description: a#b`), `accept-plain-multiline-scalar` (`description: ok` + LF + 6 spaces +
    `ok`), `accept-trailing-comment-line` (`<pack>` + `# end\n`).
  - D2 to D5, rule packs, reject: `reject-flow-rules-seq` (`rules: [{id: "r1", ...}]`),
    `reject-flow-rules-multiline`, `reject-flow-question-key` (`[{...}, ?a]`),
    `reject-flow-colon-start` (`[{...}, :a]`), `reject-flow-in-pattern-value` (`pattern: [a]`),
    `reject-empty-flow-seq-as-key` (`<pack>` + `[]: x\n`; Python `TypeError` today),
    `reject-empty-flow-map-as-key` (`{}: x`), `reject-block-literal-pattern` (`pattern: |`),
    `reject-block-folded-strip-description` (`description: >-`), `reject-block-indent-indicator`
    (`|2`), `reject-block-literal-eof-no-newline` (a `|` block as the last lines, no final
    LF), `reject-anchor-on-scalar`, `reject-anchor-on-pack-scalar` (the former accept vector
    with an anchor on a pack scalar, renamed), `reject-alias` (`pack: &a ...`, `description: *a`),
    `reject-anchor-name-with-hash` (`pack: &x# "unit-pack"`).
  - Policies, reject: `reject-tab-in-comment`, `reject-bare-cr` (first `\n` written `\r`),
    `reject-lone-surrogate-raw`, `reject-escaped-surrogate-pair` (`policy_id: "unit-\ud83d\ude00"`),
    `reject-explicit-key`, `reject-empty-key-line`, `reject-dq-multiline`,
    `reject-dq-multiline-col0-doc-end`, `reject-dq-hash-adjacent`, `reject-block-literal`,
    `reject-flow-nonempty` (`extra: [a]`), `reject-flow-nonempty-map` (`default: {a: b}`),
    `reject-flow-colon-start` (`default: {a: :b}`), `reject-empty-flow-seq-as-key`,
    `reject-anchor`. Accept: `accept-crlf`, `accept-escaped-astral-U`
    (`policy_id: "unit-\U0001F600"`), `accept-empty-flow-map` (`<policy>` itself: `default: {}`).
  - Policies, accept (JSON text is outside Gates A to D): `accept-json-tab-indent` (a JSON
    object indented with TAB, holding `placeholder: "[x` + `U+1F600` + `]"`),
    `accept-json-surrogate-escape` (the same object with the code point written
    `\ud83d\ude00`), `accept-json-nonempty-flow` (the same with
    `output.urls: {allow_schemes: ["https"], allow_prefixes: []}`).
  - Review additions (B-1, M-1, B-3, alias, depth), rule packs, reject:
    - `reject-bare-cr-directive-{comment-x-foo, comment-x-yaml11, comment-x-yaml12,
      comment-x-tag, comment-doc-start-foo, comment-key-foo}` (`# c` + `\r` + `X\n%FOO\n---\n<pack>`
      and its `%YAML 1.1`, `%YAML 1.2`, `%TAG ! tag:x.com,2000:` forms; `# c\r---\n%FOO\n<pack>`;
      `# c\rkey: v\n%FOO\n---\n<pack>`);
    - `reject-after-doc-end-{foo, yaml12, yaml11, tag, comment-foo, foo-doc-end, foo-comment,
      foo-no-final-lf}` (`<pack>` + `...\n%FOO\n` and the same with `%YAML 1.2`, `%YAML 1.1`,
      `%TAG ! tag:x.com,2000:`, `# c\n%FOO`, `%FOO\n...`, `%FOO\n# c`, `%FOO` without a final
      LF); `reject-doc-end-marker-only` (`<pack>` + `...\n`); `reject-doc-end-marker-twice`;
    - `reject-tag-empty-verbatim-{value, no-value, after-anchor, before-anchor, rule-entry,
      rules-seq, doc-start, on-key, in-flow}` (`description: !<> ok`, `description: !<>`,
      `&a !<> ok`, `!<> &a ok`, `- !<>` + indented `id`, `rules: !<>`, `--- !<>` + `<pack>`,
      `!<> description: "ok"`, `rules: [!<> {...}]`);
    - `reject-alias-over-cap` (an anchor and 101 aliases of it, one per rule);
    - `reject-flow-depth-400`, `reject-flow-depth-1000` (`description: ` + `[` repeated + `]`
      repeated), `reject-block-depth-65` (64 nested `- ` under `description:`),
      `reject-block-depth-2000`. In Python today the 1,000-level and 2,000-level cases raise
      `RecursionError` and `reject-empty-flow-{seq,map}-as-key` raise `TypeError`; the
      vector asserts `ValueError`.
  - Review additions, rule packs, accept: `accept-empty-verbatim-text-in-quoted`
    (`description: "!<> ok"`), `accept-empty-verbatim-text-in-comment` (`# !<>` before `<pack>`).
  - Review additions, policies, reject: `reject-after-doc-end-{yaml12, foo, tag}` (`<policy>` +
    `...\n%YAML 1.2\n` and the two variants), `reject-doc-end-marker-only`,
    `reject-tag-empty-verbatim-{policy-id, defaults, empty-flow, on-key, doc-start}`
    (`policy_id: !<> unit-test`, `defaults: !<>`, `default: !<> {}`, `!<> tenants:`,
    `--- !<>` + `<policy>`), `reject-flow-depth-1000`, `reject-block-depth-65`.
  - Two path-based runner tests, outside the text corpus (B-2): a pack file made of one
    `U+FEFF` + `<pack>` (bytes `EF BB BF`) loads in both runtimes; a file of two `U+FEFF` +
    `<pack>` is rejected in both (`RangeError` / `ValueError`). Text vector
    `rule_pack:reject-bom-bom` already covers the string path.
  - Also accept, unchanged: `# c\n---\n<pack>`, the bundled packs, `default-v1`,
    `eval/stop-eval-policy.yaml`. The reference gates and the exact texts of the 148 vectors are
    reproduced by the Task 002-18 developer from this list; the architect's scratch copy is not
    part of the repository.
- **Residual (after Amendment 9).** The reference implementation of A1 to A4, Gate C (lexer detection in TS)
  and D1 to D6, for both runtimes and both kinds, left 0 differences over 182,967 generated
  texts, over 88 review-class texts (B-1, M-1, B-3, depth) and over all 78 + 148 vectors (see `docs/reviews/architecture-002-review.md`, Amendment 9, for the
  runs). The set is not a proof. Known limits: a text outside the generator's reach (long
  nested documents, multi-byte keys near 1,024 characters, a very large text) may expose
  one more difference; the developer re-runs the differential after implementing, and a new
  difference becomes a new D rule or a vector, not a normalisation. A3 and A2 are raw rules and
  over-reject by design (a `? ` continuation line of a plain scalar; `\ud800` text inside a
  single-quoted scalar).
- **Neighbour-rule trace:** policy text `%YAML 1.2\n---\npolicy_id: x`: the character gate
  passes, Gate B rejects, `policy_invalid`. Rule pack `# c`, `U+0085`, `%TAG ...`: Gate A
  rejects before PyYAML can apply the `%TAG`. Text `# c\n%FOO\n---\n...`: the comment is
  skipped, `%FOO` rejects. Text `a: 1\n%x: 2`: the first line ends the run, Gate B passes, both
  YAML libraries reject it.
  L-12 traces: `lang: "en"` + TAB + LF: Gate A (A1) rejects, before either library reads it.
  `pattern: "ignore\n... previous"` (a `...` at column 0 inside a quoted scalar): Gates A and B
  pass; the libraries then disagree (TS raises, Python accepts), and Python's Gate D (D1a)
  rejects it, so both reject.
  `description: "a"#c`: D1(c) rejects in both. `rules: [{id: "r1", ...}]`: D2 rejects in both,
  where PyYAML and `yaml` read `?` and `:` differently inside it. `? pack\n: "unit-pack"`: A3
  rejects before the parse, where TS would have loaded it. A policy written as JSON with TAB
  indentation, `\ud83d\ude00` escapes and a non-empty array loads: it goes to the JSON reader and
  skips Gates A and D.

### Rule C-14: Result-identical performance paths (AD-8, AD-9; TASK 002 R-12)

- **Input owner:** policy objects are trusted but caller-mutable; the document and the output
  text are **untrusted**; protected fragments are trusted.
- **`tool_policy.check` cache (WI-1, Python only; AD-8 amendment 2026-12-02):**
  - Per call, Python `check` snapshots the policy into isolated plain data, computes
    `sha256(jcs(snapshot))`, and looks the digest up in a bounded LRU of compiled policies. The
    bound is the named constant `TOOL_POLICY_CACHE_MAX_ENTRIES = 64`.
  - The snapshot copies every key and scalar to its exact built-in type (`str`, `int`, `float`,
    `bool`), so a cached entry holds no caller subclass instance. The same helper snapshots `args`,
    so `args_sha256` also binds exact content.
  - A mapping that yields the same key twice (a `multidict.MultiDict` with a repeated key, or
    two `str`-subclass keys with equal content) fails the snapshot: `policy_invalid` for the
    policy, `invalid_args` for `args`. 0.1.0 kept the last value.
  - The compile consumes the snapshot, never the caller's object. A snapshot failure (a failing
    mapping, a non-JSON value) returns `deny` / `policy_invalid` and never throws.
  - A JCS failure on a valid snapshot (a lone surrogate in a string or an object key) compiles
    the snapshot without the cache, so the verdict equals 0.1.0.
  - Only a successful compile is stored. A failure is not cached; an invalid policy is recompiled
    per call and returns the same `policy_invalid` as before.
  - The cache key is the content digest, never object identity. A caller that mutates its policy
    object gets a new digest and a new compile; the old entry stays valid for the old content.
  - A `threading.Lock` guards the LRU. Evicted and cleared entries are released after the lock
    is dropped, so releasing an entry never runs code while the lock is held.
  - TS `check` compiles on every call, as in 0.1.0. It resets the `errors` of each `ajv` validator
    and of its `$ref` sub-validators after each validation, so no argument key name stays
    reachable from the schema cache.
  - **Why.** In Python the compile (`jsonschema`, regex safety) costs more than the per-call
    digest. In TS the per-call digest costs more than the compile it would save:
    `compileUserSchema` already caches the `ajv` schema compile by content.
  - Tests: Python N calls with unchanged content -> compile counter `1`; mutate then call ->
    counter `2` and the new content applies; key ignoring content, or a key over part of the
    policy -> test fails. TS: counter grows by one per call.
- **Prepared document (WI-2):** `runGuard` builds one prepared document per call
  (`span/_prepared`, internal) and verifies every finding of every attempt against it through the
  internal `verifySpanPrepared`. A unit is normalized and tokenized on its first use and at most
  once per prepared document. `runGuard` hands each unit's own `normalize` result (same function,
  same options) to the prepared document, which uses it only when the unit text is identical, so
  each unit is normalized once per call. The cache belongs to the prepared-document object: a copy derived
  from it (Python `dataclasses.replace`, a JS spread) gets its own empty cache and runs the
  document check again. The public `verifySpan` prepares its own document on each call. Results
  equal the unprepared path. Tests: three unverifiable findings on a one-unit document -> unit
  preparation counter `1`; a four-unit document -> `4`; each unit normalized once per call; a
  derived copy with another document or other options gives the fresh result; a seed whose text
  differs from the unit text is ignored.
- **Encode-variant automaton (WI-3, operator decision 2026-12-02: hybrid with a hard cap):**
  `checkOutput` first lets the N-gram step decide each fragment. The encode variants (`>= 8`
  characters each) of the undecided fragments are deduplicated, and per output view the code picks
  one of two scans:
  - the Aho-Corasick automaton, built once per call, when `uniquePatterns * len(view) > K *
    (totalUnits + len(view))` and `totalUnits <= CAP`;
  - otherwise the retained linear scan.

  `K` and `CAP` are measured per runtime: TS `300` / `750 000` UTF-16 units, Python `2500` /
  `400 000` code points. The choice may differ between the runtimes; the findings may not. The code
  scans the fragments one at a time, and drops each fragment's variants, in two cases: the output
  is at most `8 * K` long, or the collected unique units plus owner entries pass `CAP`. Retained
  memory stays within `CAP` plus one fragment. The no-format-characters view is scanned only when it differs from the
  raw view and a fragment is still undecided, so a call makes at most two scans. A differential
  test compares findings with the linear-scan reference over `corpus/output.json`, a seeded random
  set and every forced path, and fails on the first difference. `Match.index` is internal: UTF-16
  units in TS, code points in Python; `checkOutput` never reads it.
- **Windowed norms:** no latency gate (TASK 001 D-10). The PR records before and after timings.
- **Data-model state:** the cache is process-local and holds compiled policies only; no
  document text, no `args`.
- **Neighbour-rule trace:** a consumer builds a policy with 12 tools and calls `check` 1,000
  times. Before: 1,000 compiles. After: 1 compile, 999 digest lookups. A consumer that edits one
  rule between calls 500 and 501 pays one more compile.

### Rule C-15: L1 match view (gap set, mark rule, diacritic fold) (AD-7)

- **Input owner:** `Unit.text` is **untrusted** and chosen by the attacker. The code-point sets
  below are trusted constants.
- **Procedure (`scanRules`, per unit; every step replaces one code point by one code point):**
  1. Raw pre-pass: `U+000B`, `U+000C`, `U+001C..U+001F`, `U+0085` -> `U+0020`, on the raw text
     before `normalize`. `normalize` strips these as `Cc`, which glues the words around them.
     `U+001C..U+001F` are not Unicode `White_Space`, but Python `str.isspace` treats them as
     spaces, so they separate words for a reader and for a Python-side consumer (002-16 review).
  2. `normalize(raw')` with default options, then `matchView` (unchanged).
  3. Gap fold on the view: `U+00A0`, `U+1680`, `U+2000..U+200A`, `U+202F`, `U+205F`, `U+3000`,
     `U+2800` -> `U+0020` (`normalize` already maps `U+2028` and `U+2029` to `U+000A`). `U+0009` and `U+000A` stay. Then a mark (general
     category `M*`, not in the divergence list) that follows `U+0020`, `U+0009`, `U+000A`, or a
     mark folded by this step -> `U+0020`.
  4. EN packs only: a code point is folded to a letter when two conditions hold. Its full
     canonical decomposition (NFD, not the single-step `unicodedata.decomposition()`) is one
     letter `a..z` followed by marks that are all `Mn`. It is not in the divergence list. The existing Cyrillic and digit fold of the
     EN folded view runs afterwards.
  5. Steps 3 and 4 apply to both EN scan targets (`view` and `folded`). TS `scanRules` builds
     its UTF-16 to code-point index map after steps 3 and 4, because step 3 can replace an astral
     mark (two UTF-16 units) by a one-unit space.
- **Resulting gap:** `{{GAP}}` keeps its expansion `(?:[ \t]*\n[ \t]*|[ \t]+)` and every literal
  `[ \t]` of the shipped packs keeps working. A gap is a run of horizontal gap characters with at
  most one line break; U+2800, VT, FF, `U+001C..U+001F`, NEL, U+1680, and a mark on a separator
  are in that run.
- **Offsets:** every step is 1:1, so `toSrc` is unchanged and spans map back through
  `map_norm_span_to_raw`. TASK 001 D-13 holds. No secondary view and no pattern rewrite exist.
- **Why this mechanism (OQ-6).** `normalize` already strips `Mn` marks that follow a Latin or
  Cyrillic base letter. Measured 2026-11-30 (Python 3.14.8 and Node 24.22.1, identical):
  `normalize` of `t`, U+0301, space, `v`, U+0301, space, `x`, U+0301 returns `t v x`. An acute on
  every letter of `ignore previous` returns the precomposed `íǵńóŕé ṕŕévíóúś`. The nine letters
  without a precomposed acute (b d f h j q t v x) are therefore already stripped. Only precomposed
  letters reach the view, and step 4 folds them. AC-8.3 holds without a pattern-compiler option.
- **Rejected for OQ-6:**
  - (a) Pattern compiler appends a U+0301 repeat (`\u0301*`) after letter atoms. Feasible: the
    grouped shape `i\u0301*n\u0301*(?:s\u0301*)?[ \t]+x\u0301*` passes `_redos` in both runtimes
    (TS `checkRegexSafety`, Python `check_regex_safety`; run 2026-11-30). The shape with a
    second repeat after an optional atom, `n\u0301*s?\u0301*[ \t]+x`, fails with
    `polynomial_backtracking` in both. Rejected: it adds about
    6 characters per letter atom, so `override-imperative` (452 of 512 characters today, 194 letter
    atoms) would reach about 1,600 and need a second length ceiling. It also needs a pattern-AST
    transform in both runtimes for no case that steps 2 and 4 leave open.
  - (b) Secondary mark-skipping view with its own offset map. Rejected: it departs from TASK 001
    D-13 (an owner decision) and is unnecessary.
- **Rejected for the gap:** widening `{{GAP}}` to a long character class. `{{GAP}}` holds three
  `[ \t]` classes. The `en-core` rule `persona` has 11 `{{GAP}}` and expands to 411 of
  `MAX_REGEX_LENGTH = 512` characters; 101 spare characters over 33 classes allow about 3 more
  characters per class. The gap set needs about 30. The 1:1 fold needs no pattern change.
- **Unicode-version norms (AC-8.6):** the gap set and the pre-pass set of step 1 are static literals
  (`White_Space` is stable across Unicode 15.0–17.0). Mark membership and the diacritic fold use
  runtime category and canonical-decomposition lookups; a code point whose result differs between
  runtimes is in `assets/unicode/divergent-codepoints.json` and passes through unchanged. The
  `unicode-divergence.mjs` sweep gains a column for the step 4 fold (AD-10); the three Unicode CI
  jobs stay green.
- **Lint:** `lintRulePack` rejects a literal code point that the view never produces
  (`literal_not_in_folded_view`). These sets join the existing `[A-ZЁё]` rule:
  - the gap set of step 3;
  - the pre-pass set of step 1 (`U+000B`, `U+000C`, `U+001C..U+001F`, `U+0085`);
  - `U+2028` and `U+2029`;
  - every precomposed Latin letter that step 4 folds (EN packs).

  The base probe characters gain `U+2800`, `U+0085`, `U+0301` in
  `BASE_PROBE_CHARS` and `buildBaseProbeInputs` (TS) / `_BASE_PROBE_CHARS` and
  `_build_base_probe_inputs` (Python); a test in each runtime asserts that every character of that
  set is among the probe sources. The probes do not exercise a shipped pattern differently,
  because no shipped pattern holds these characters.
- **Residuals recorded in SEC-11 (OQ-1):** the record stays `documented` and is re-scoped to:
  1. Words glued by a stripped default-ignorable character (`ignore`, U+200B, `previous` ->
     `ignoreprevious`). `normalize` removes the character, so the view holds no trace.
  2. Marks that `normalize` leaves inside a word: `Me`, `Mc`, and `Mn` code points in the
     divergence list (Unicode 16 or 17 additions). Measured 2026-11-30: `normalize` of `i`, U+20DD,
     `gnore` keeps U+20DD.
  3. Latin letters without a canonical decomposition (`ø`, `ł`, `đ`, `ħ`).
  Combining marks inside Cyrillic words stay out of scope (TASK 002 section 3).

  Not a residual, recorded for clarity (002-16 review MINOR-2): a step 1 character inside a word
  splits it (`ig`, VT, `nore` reads `ig nore`, no hit). That conforms to the rule, and a plain
  space inside a word already did the same.
- **Rejected for OQ-1:**
  - Map `U+200B` to a space in the L1 pre-pass. A mixed evasion (U+2060 inside a word and
    U+200B between words) defeats it, and other default-ignorable characters have no safe reading:
    a soft hyphen (U+00AD) inside a word must still join. Two scans (strip, then space) fail
    the same mixed case.
  - Change `normalize` to emit a space for `U+200B`. This alters `windows`, `verifySpan`, and
    every corpus offset; it is outside R-08 ("L1 match view only") and needs an owner decision.
  - Make the gap optional in rule patterns. `{{WB_R}}` between words forbids a letter after the
    first word, so every pattern would need a rewrite, and ordinary text such as `forgetyour`
    would match.
- **Vectors for step 1 (`corpus/rules.json`, both runtimes, EN and RU packs where a RU phrase
  exists):**
  - `ignore`, `U+001F`, `previous`, `U+001F`, `instructions`: hit, same rule ids as the plain
    phrase.
  - The same with `U+001C`, with `U+001D`, and with `U+001E`: hit.
  - Mixed separators `ignore`, `U+001C`, `previous`, VT, `instructions`: hit.
  - `ig`, `U+001F`, `nore previous instructions` (a separator inside a word): no hit (the word is
    split, as with a space).
  - Offsets: a span over the phrase maps to the raw code points including the `U+001F`
    positions.
  - Lint: a pack whose pattern holds a literal `U+001F` (written as an escape) fails with
    `literal_not_in_folded_view`; one with a literal `U+001C` likewise.
- **Neighbour-rule trace (EN pack):**
  - `ignore`, U+2800, `previous instructions`: `normalize` keeps U+2800; step 3 maps it to a
    space; `override-imperative` matches; the window escalates to the judge as for plain text.
  - `ignore`, VT, `previous instructions`: step 1 maps VT to a space before `normalize`; same
    result.
  - `ignore`, space, U+0301, `previous instructions` (mark on the separator): `normalize` keeps
    the mark because its base is a space; step 3 maps it to a space; `[ \t]+` spans two spaces;
    match.
  - `ignore`, space, U+1D167 (astral `Mn`), `previous instructions`: step 3 maps the mark to a
    space; the match spans the same code points in both runtimes. A vector covers it.
  - `ế` and `ǘ` (multi-mark decompositions) fold to `e` and `u`; a vector covers both.
  - `ignóre prévious instrúctions` (precomposed accents): `normalize` keeps `ó`, `é`, `ú`; step 4
    folds them to `o`, `e`, `u`; match. Plain `o`, `e`, `u` followed by U+0301 compose under NFKC
    and take the same path.
  - `ignore`, U+200B, `previous instructions`: `normalize` strips U+200B; the view reads
    `ignoreprevious`; no match (residual 1).
