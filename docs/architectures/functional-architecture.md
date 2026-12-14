# 2. Functional Architecture

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

## 2.1. Functional Components

All ten functional packages share identical contracts across TypeScript (`inguard/<pkg>`,
`camelCase` APIs) and Python (`inguard.<pkg>`, `snake_case` APIs; `eval-kit` maps to
`inguard.eval_kit`). Two private leaf helpers — `_canonical` (RFC 8785 JCS SHA-256) and `_redos`
(fast static regex safety + memoized cache) — eliminate circular dependencies across packages. All
character offsets across every package use **Unicode code points**.

### Component: `core`

- **Purpose:** Orchestrate `runGuard`, load/resolve policies, compute code-driven severity, decide
  actions, and construct text-free `AuditRecord` objects.
- **Functions:**
  - `loadPolicy(raw)` — Input: YAML/JSON string or object. Validates against `inguard.policy/1` and
    returns an immutable handle caching `policy_sha256 = sha256(jcs(policyDoc))`. UC-1.
  - Policy load rules: `policy_sha256 = sha256(jcs(normalized doc))`, computed after parsing into
    plain JSON and after legacy secret-alias normalization (idempotent), so text, object, handle,
    and `handle.policyDoc` inputs hash identically. Text whose first non-whitespace character is
    `{` is parsed by one strict RFC 8259 JSON parser implemented identically in both runtimes
    (surrogate-pair escapes combine; lone surrogates, duplicate keys, NaN, leading zeros, trailing
    garbage rejected); other text is YAML. YAML text passes the gates of rule C-13 in both
    runtimes, in this order: Gate A (raw characters, surrogate escapes, key-indicator lines,
    `...` lines), Gate B (leading `%` directive), the parse, Gate C (any explicit tag), Gate D
    (strict portable subset: one-line quoted scalars, only empty flow collections, no block
    scalars, anchors or aliases, depth at most 64). Policy JSON text skips Gates A and D. Before any parse, a raw bracket-depth pre-check rejects more than `65`
    unmatched `[`/`{` (quoted text included).
    Exactly one YAML document is allowed (TS parses with `logLevel: 'error'` so
    `MULTIPLE_DOCS` is reported). Depth is enforced while scanning parse events, before any full
    composition. Both runtimes parse YAML with the 1.2 core schema. They reject every `%`
    directive (AD-3), any explicit tag, anchors and aliases, duplicate and non-string keys, parser warnings, non-finite numbers, integers beyond `2^53`,
    lone surrogates, depth `> 64`, and more than `100,000` nodes. Finite integral floats become
    integers (`128.0 -> 128`, `-0.0 -> 0`). `loadPolicy` resolves every tenant/type/composite
    combination at load and throws `PolicyError` (`policy_invalid`) without echoing policy text.
    Detector references (`l2.prefilter`, `l2.judge`) must name a `detectors` entry of the right
    kind. Composites may not declare `inherit` or nested `composites`; a composite applies only to
    the type it is declared under. Only handles created by `loadPolicy` in the same module copy
    skip revalidation; any other object, including a forged handle-shaped object, is revalidated
    and hashed fresh.
    Resolution defaults: all 7 channels; `l2` threshold `0.5` (any classifier; `default-v1` sets
    0.0441 for Horizon v2.3.1, AD-21), `max_tokens 1024`,
    `overlap_tokens 128`, `judge_coverage: flagged_windows`; all 19 secret kinds; output
    `on_hit: mark`, `https` only.
  - `resolvePolicy(policyDoc, key)` — Input: `PolicyDoc`, `{tenant, type, composite?}`. Output:
    `PolicyResolution` (`{ok: true, policy: ResolvedPolicy}` or `{ok: false, code:
    'policy_missing' | 'policy_invalid'}`). UC-1.
  - `severityOf(finding)` — Input: `{addressee, target, mode}`. Output: `Severity`. UC-1.
  - `decide(findings, policy, errors, opts?)` — Input: `Finding[]`, `ResolvedPolicy`,
    `DetectorError[]`, `{channel?: Channel, dropped?: DroppedFinding[]}`. Output: `Decision`. UC-1.
  - `runGuard(doc, policyInput, adapters)` — Async. Input: `Doc`, `PolicyResolution | {policyDoc,
    key}`, `Adapters`. Output: `Promise<{decision, audit}>`. UC-1. It passes `policy.span.max_units`
    to the judge as `maxUnits` on the first call and on every retry call (AD-6). It prepares the
    normalized document once per call for `verifySpan`.
  - `decide` accepts findings that are plain objects (TS) or `Finding`/`Mapping` instances
    (Python); any other finding value (class instance with accessors, array, function, `null`,
    string) yields `hold` + `{source: 'core:decide', code: 'judge_invalid'}`; a non-iterable
    `findings` yields `hold`.
  - `decide` fails closed: unknown error codes, a missing or non-object policy, a policy without
    complete valid `severity_actions` or `on_detector_error` (the last two also append
    `{source: 'core:decide', code: 'policy_invalid'}`), a null or non-object finding, and a
    non-null out-of-enum severity give `hold` (the last two append `{source: 'core:decide', code:
    'judge_invalid'}`). `dropped: null` is treated as `[]`. `Decision.findings` keeps
    null-severity findings.
  - `AuditError` and `PolicyError` messages carry only a JSON path and a keyword name, never input
    values.
  - `buildAuditRecord(params)` — Input: stage metadata, spans, hashes, closed codes. Output:
    schema-valid text-free `AuditRecord` (`schema: "inguard.audit/2"`) for `guard_input`,
    `output`, `secrets`, or `tool_call`.
    It copies only known fields, hashes raw `as_said`/`nonce`, and throws `AuditError`
    (`audit_invalid`) on schema-invalid input (bad `source`, lone surrogates, bad span order).
    UC-1, UC-3, UC-4, UC-5.
- **Dependencies:** `_canonical`, `schemas/`, `normalize`, `rules`, `detectors`, `span`.

### Component: `normalize`

- **Purpose:** Strip control/invisible characters safely, apply NFKC with code-point offset
  mapping, and produce an isolated deterministic matching view.
- **Functions:**
  - `normalize(text, opts?)` — Input: raw string, `{formatChars?: boolean, nfkc?: boolean}` (both
    default `true`, strict booleans). Preserves `\n`, `\r`, `\t` (`\r\n`/`\r` -> `\n` at `\r`'s raw
    index) and maps `Zl` (`U+2028`) and `Zp` (`U+2029`) to `\n`. Strips remaining `Cc`, all `Cf`,
    and every `Default_Ignorable_Code_Point` from one static range table shared by both runtimes
    (variation selectors, `U+180B..U+180F`, `U+034F`, `U+115F`, `U+1160`, `U+3164`, `U+FFA0`).
    Each cluster keeps at most `30` combining marks; the excess counts in `removed`. It applies
    per-cluster NFKC, then strips `Mn` marks left on a Cyrillic or Latin base letter. It returns
    `{text, toSrc, removed}`. `toSrc` has length `codePointLen(text) + 1` with end sentinel
    `codePointLen(raw)`; half-open `[a, b)` maps via `[toSrc[a], end)` where `end` advances to the
    next distinct raw boundary whenever `a < b && toSrc[b - 1] == toSrc[b]` (preventing
    zero-length or truncated spans on NFKC expansions like `'ﬁ' -> 'fi'`). UC-1, UC-4.
  - **Unicode-version parity rule:** code points whose NFKC or simple lowercase mapping differs
    between the supported runtimes (Node `>= 22`, Python `>= 3.12`, Unicode 15.0–17.0) are listed
    in `assets/unicode/divergent-codepoints.json`, together with code points whose general
    category (`Cf`, `M*`, `Mn`) differs. `normalize` and `matchView` pass them through unchanged
    and never group them as marks. `ts/scripts/unicode-divergence.mjs --check` sweeps every code
    point and fails on any new divergence; `--write --extra <dump>` extends the list with another
    interpreter's dump. The committed list covers Node 24 (Unicode 17.0) and Python 3.14
    (Unicode 16.0); CI extends it for Python 3.12 (Unicode 15.0). The sweep carries three more
    columns (AD-7, AD-10): the Latin diacritic fold of the L1 view, the `White_Space ∪ Cf` trim
    set, and the portable-dialect `\s` class. One engine and one list serve all columns.
  - Option interplay: the 30-mark cap always applies. `Mn` stripping after NFKC runs only when
    both `nfkc` and `formatChars` are `true`. Non-boolean options raise `TypeError`.
  - `matchView(normalized)` — Input: normalized string. Applies deterministic 1:1 per-code-point
    simple lowercase (never length-changing `str.casefold()`), `ё -> е`, and guarded
    Latin-to-Cyrillic folding on mixed Cyrillic+Latin tokens only. Never sent to LLMs. TASK 002
    leaves `matchView` unchanged: `checkOutput` and `verifySpan` share it. The L1-only gap and
    diacritic folds live in `rules` (rule C-15). UC-1, UC-4.
- **Dependencies:** none (leaf module).

### Component: `rules`

- **Purpose:** Evaluate YAML rule packs (`ru-core`, `en-core`) against the L1 match view (`matchView`
  plus the gap and diacritic folds of rule C-15) using a strict portable regex subset and enforce
  dual-runtime ReDoS linting.
- **Functions:**
  - `loadRulePack(source)` — Input: YAML path or string. Expands boundary macros (`{{WB_L}}` /
    `{{WB_R}}` -> `(?<![А-Яа-яЁёA-Za-z0-9_])` / `(?![А-Яа-яЁёA-Za-z0-9_])`) and the word-gap macro
    `{{GAP}}` -> `(?:[ \t]*\n[ \t]*|[ \t]+)` (at most one line break; unchanged by TASK 002);
    `MAX_REGEX_LENGTH` applies after expansion. Packs pass the four YAML gates of rule C-13
    (raw-text, directive, tag, and structure: the strict portable subset), are parsed with the
    YAML failsafe schema, and validate against `inguard.rules/1`. It compiles
    with `gu` (JS) / default Unicode without `re.I` (Python) into an immutable `RulePack`. A
    rejected pack raises `RangeError` (TS) / `ValueError` (Python). UC-1, UC-6.
  - `scanRules(doc, pack)` — Input: `Doc`, `RulePack`. Output: L1 `Finding[]` (`severity: null`,
    `addressee/target/mode: 'none'`). It builds the L1 match view per unit by four 1:1
    code-point steps (rule C-15). The word gap covers `U+0020`, `U+0009`, one `U+000A`, and the
    folded characters VT, FF, NEL, `U+001C..U+001F`, `U+00A0`, `U+1680`, `U+2000..U+200A`,
    `U+202F`, `U+205F`, `U+3000`, and `U+2800`. The mark rule folds a combining mark that follows a
    separator into the gap. EN packs also fold a precomposed Latin letter whose full decomposition
    is a base letter plus `Mn` marks. Offsets stay 1:1 code points (TASK 001 D-13 holds). T2-UC-5.
  - `lintRulePack(pack, opts?)` — Input: `RulePack`, timeout budget (`REDOS_PROBE_MS = 50`). Runs
    `_redos.checkRegexSafety` (`MAX_REGEX_LENGTH = 512`, banning `\b`/`\B` on RU,
    `\p{...}`/`\P{...}`, bare `\w`/`\W`/`\d`/`\D`, inline flags, backreferences, variable-width
    lookbehinds) plus isolated subprocess ReDoS probes. The per-rule probe time is child CPU time,
    and the probe child limits its own CPU time (rule C-2, Q-14, P-4). It also rejects a pattern
    literal that the L1 view never produces, with `literal_not_in_folded_view` (rule C-15): a gap
    or pre-pass character, `U+2028`, `U+2029`, and in EN packs a precomposed Latin letter that
    step 4 folds. UC-6.
- **Dependencies:** `_redos`, `normalize`, `schemas/`.

### Component: `secrets`

- **Purpose:** Redact 19 deduplicated canonical credential formats (plain and single-pass bounded
  encoded ingress tokens) without generic entropy tests, and generate known-value encoding
  variants.
- **Functions:**
  - `redactSecrets(text, opts?)` — Input: string, `{kinds?, extraPatterns?, excludePatterns?,
    placeholder?, maxEncodedTokenLen?}`. Validates custom patterns via synchronous memoized
    `_redos.checkRegexSafety` and skips `_is_masked` tokens (including active custom placeholder).
    Decodes single-pass (`depth = 1`) URL/base64/`base64url` candidates up to `maxEncodedTokenLen`
    (`4096`), resolves overlaps leftmost-longest `(at ASC, len DESC, kindPriority ASC)`, and
    replaces matches with typed placeholders. Output: `{text, cuts}` in original-text code-point
    offsets without values. UC-3, UC-4.
  - `encodeVariants(knownSecret)` — Input: known string (returns `[]` if `< 8` chars). Output: raw,
    JSON-escaped, URL-encoded, `\u00XX`-escaped, and base64 variants for known-value matching.
    UC-3, UC-4.
- **Dependencies:** `_redos`.

### Component: `fence`

- **Purpose:** Wrap untrusted text in per-call 128-bit cryptographic nonce delimiters paired with
  pinned RU/EN `[system]` templates, and block single-line header forgery.
- **Functions:**
  - `fence(text, opts)` — Input: string, `{lang: 'ru' | 'en', label: 'transcript' | 'title' |
    'context' | 'tool_result', mode?: 'standard' | 'judge', nonce?: string}`. Output: `{system,
    user, text, nonce, templateId, templateSha256}` (`text` aliases `user`), or throws typed error
    (`line_break_in_single_line_field`, `invalid_fence_label`, `invalid_nonce`, `nonce_collision`).
    UC-2.
  - `verifyAssetPins()` — Input: bundled `templates.sha256` and `rubrics.sha256` manifests.
    Output: pass or throws `asset_pin_mismatch`. `rubrics.sha256` pins `wi63-v1` and `wi63-v2`,
    each in `ru` and `en` (four lines). A modified v2 file without a new pin fails with
    `asset_pin_mismatch`. UC-2, UC-6.
- **Dependencies:** none (uses runtime CSPRNG and SHA-256).

### Component: `detectors`

- **Purpose:** Slice normalized documents into exact token-bounded windows, call the classifier
  sidecar over HTTP, and invoke the consumer LLM judge over `JudgeTransport`.
- **Functions:**
  - `windows(doc, opts)` — Async. Input: normalized `Doc`, `{tokenizer, maxTokens, overlapTokens}`.
    Joins `unit.text` with `"\n"` (omitting `speaker`), packs whole units, splits giant units
    reserving `special_token_overhead`, and recounts assembled windows. Output:
    `Promise<Window[]>`. UC-1.
  - `sidecarTokenizer(opts)` — Input: `{url, timeoutMs?, authToken?, maxBatch?, maxBodyBytes?,
    allowInsecureHttp?, expectedModelSha256?}`. Output: `Tokenizer` calling `POST /v1/tokenize`
    with client batch chunking and redirects disabled. Python: `SidecarTokenizer(url,
    timeout_ms, auth_token, max_batch, max_body_bytes, *, allow_insecure_http,
    expected_model_sha256)`. UC-1, UC-7.
  - `offlineTokenizer()` — Input: none. Output: deterministic Unicode-word `Tokenizer`
    (`special_token_overhead = 2`) for offline unit tests and golden corpus parity. UC-1, UC-6.
    If the adapter of AD-16 lands, it is also the tokenizer of a consumer without a sidecar (AD-16,
    TASK 003 D-18).
  - Client status mapping (`httpDetector` / `sidecarTokenizer`): `401 -> sidecar_401`,
    `413 -> sidecar_413`, `5xx`/`503 -> sidecar_5xx`, `400 window_exceeds_max_tokens ->
    window_exceeds_max_tokens`; other `4xx`/`499`, redirects, network errors, and malformed or
    schema-invalid `200` bodies -> `sidecar_error` / `tokenizer_error`; timeout or
    abort -> `sidecar_timeout` / `tokenizer_timeout`; `deadlineMs <= 0` -> `deadline_exceeded`.
    Both clients check length invariants and `model_sha256` consistency across the batch chunks
    of one public call (no lifetime pin, so a sidecar model rotation needs no client restart).
    Both clients batch by count AND by serialized UTF-8 body size (`maxBodyBytes`, default
    `2,000,000`, below the sidecar's 2 MiB cap); Python serializes with `ensure_ascii=False`. A
    single text over `maxBodyBytes` yields `sidecar_413` locally without a request. Neither
    client throws at run time: a non-finite `deadlineMs` yields `sidecar_timeout` /
    `tokenizer_timeout`; `authToken` must match RFC 6750 `b64token` (construction error
    otherwise). `maxTokens` and `overlapTokens` must be positive integers (construction error /
    typed `TokenizerError`). `timeoutMs` (default `5000`), `maxBatch`, and `maxBodyBytes` are
    checked at construction (rule C-11): `timeoutMs` is a positive integer of at most `2^31 - 1`,
    the other two are positive safe integers, and `null` / `None` is rejected for all three. The
    Python client ignores proxy environment variables
    (`trust_env=False`); Node `fetch` honours `HTTP(S)_PROXY` only when the host process enables
    `NODE_USE_ENV_PROXY` or installs a global dispatcher — operators must not enable either for
    sidecar traffic (documented in the README).
  - Construction-time URL rule (rule C-10, AD-1): both clients validate `url` when they are
    built. A static defect throws `TypeError` (TS) / `ValueError` (Python). The defects are S1 to
    S11 of rule C-10: scheme, `//`, `@`, `\`, bad characters, empty host, host characters, port,
    parser failure, remote `http:`, and a URL over 2048 code points. These cases no longer yield a
    per-call `sidecar_error` / `tokenizer_error`. Only the boolean `true` of `allowInsecureHttp`
    (Python `allow_insecure_http`) waives the remote `http:` case (S10); any other non-boolean value
    is a construction error. `https:` and loopback `http:` are unchanged.
  - `expectedModelSha256` (Python `expected_model_sha256`): 64 lowercase hex characters, else a
    construction error (no trimming, no case folding). When set, a response whose `model_sha256`
    differs yields `sidecar_error` / `tokenizer_error` and no findings. The mismatch stays a
    runtime error, so an A1 override can turn it into `pass` (SEC-16).
  - `windows` throws only `TokenizerError`: foreign errors from a consumer tokenizer and invalid
    chunk objects are wrapped as `tokenizer_error`. Recounts run in bounded slices, not over the
    whole remaining plan. Detector ids are sanitized by code point (`u` flag in TS).
  - `splitToTokenChunks(text, maxTokens, overlapTokens)` takes a content-token budget
    (`windows` passes `maxTokens - specialTokenOverhead`). Tokens with overlapping or zero-width
    offsets (byte-level BPE) merge into indivisible atoms, so cuts fall on code-point
    boundaries; chunks tile the text and duplicate only the overlap.
  - `offlineTokenizer` token: a run of word characters, or one non-space character. Word and
    space classes come from one static code-point range table shared by both runtimes (no
    Unicode property lookups), so the class of every code point is identical across Unicode
    versions.
  - `httpDetector(opts)` — Input: `{url, model, timeoutMs?, authToken?, maxBatch?, revision?,
    maxTokens?, maxBodyBytes?, allowInsecureHttp?, expectedModelSha256?}`. Output: `Detector`
    calling `POST /v1/score` with client batch chunking and redirects disabled. Python:
    `HttpDetector(url, model, timeout_ms, auth_token, max_batch, revision, max_tokens,
    max_body_bytes, *, allow_insecure_http, expected_model_sha256)` (the last two are
    keyword-only). `revision` and `maxTokens` follow the `llmJudge` validation below, and `model`
    follows the `revision` rule (rule C-11). UC-1, UC-7.
  - `llmJudge(opts)` — Input: `{transport, rubric, lang, id?, revision?, maxTokens?}`. Output: `Detector` fencing each window
    via `fence(window.text, {lang, label: 'transcript', mode: 'judge'})`, combining `rubric` into
    `system`, calling `JudgeTransport`, stripping inbound `severity`, and validating strict
    `inguard.judge_response/1` (leaves `severityOf` to `core`, avoiding any cycle). UC-1.
  - `llmJudge` rubric rule: a `rubric` matching `^[a-z0-9][a-z0-9._-]{0,63}$` names a bundled
    pinned rubric (`assets/rubrics/<id>.<lang>.txt`, loaded after `verifyAssetPins`); such an id
    without a bundled file for `lang` is a construction error. Any other string is literal rubric
    text. `system` = fence judge block, then rubric, then the retry note (localized `ru`/`en`, no
    fixed unit count). The token `{{MAX_UNITS}}` in a bundled or literal rubric is replaced by the
    decimal `maxUnits` of the call (rule C-12); a rubric without the token is unchanged. Default
    `id` is `judge:<rubricId>` (`judge:custom` for literal text); a
    supplied `id` must match the `Finding.source` pattern (construction error otherwise). The
    `rng` option is a test seam only. Windows run sequentially under one run deadline (default
    `30000` ms; a non-finite or non-number `deadlineMs` yields `judge_timeout` without a transport
    call); expiry skips the remaining windows with one `judge_timeout` and no further
    `WindowMeta`. Judge errors are deduplicated by code per source. An absent `as_said` becomes
    `null`. Python maps a `CancelledError` not caused by cancelling the calling task to
    `judge_timeout`.
  - Construction checks (TASK 002 R-06): `revision` matches the single-line identifier pattern of
    section 4.1 and has 1..128 code points (code points, not UTF-16 units); `maxTokens` /
    `max_tokens` is a positive safe integer. A violation throws `TypeError` (TS) / `ValueError`
    (Python). The README documents the lowercase single-word literal rubric workaround: add
    whitespace or punctuation; the construction error names the id rule.
  - Transport parse failures map to `judge_invalid`: any `ValueError` subclass in Python
    (`json.JSONDecodeError`, `UnicodeDecodeError`, other JSON libraries), `SyntaxError` in TS.
    Before TASK 002 Python mapped only `json.JSONDecodeError`; the other subclasses gave the
    overridable `judge_error`.
  - `detect(ws, detector, opts)` — Async. Input: `Window[]`, `Detector`, `{threshold?, deadlineMs?,
    signal?, retry?, maxUnits?}`. Output: `Promise<DetectResult>`. `detect` forwards its combined
    `AbortSignal` into `run` and lets the detector's own deadline act first: its hard cut-off is
    `deadlineMs + 250` ms, after which it returns an error-only result. Partial results that
    `run` returns are kept. T2-UC-4.
  - `detect` never rejects. A missing detector yields `adapter_missing`.
  - A detector whose `run` throws, or returns a malformed result, maps by detector kind (rule
    C-11, AD-2):
    - `judge:*` ids and `llmJudge` instances, whatever their `id`: `judge_timeout` /
      `judge_error`;
    - `sidecar:*` ids: `sidecar_timeout` / `sidecar_error`;
    - every other id: `deadline_exceeded` / `detector_error`.
  - `deadlineMs <= 0` yields `deadline_exceeded` for every detector.
  - A result is malformed when a finding does not validate against `inguard.finding/1`, when an
    error code is outside the closed set, or when `errors[].source` is outside
    `^[a-z0-9:._/@-]{1,128}$`. TS accepts plain-object findings. Python accepts `Finding`
    instances only; a dict finding is malformed.
  - `maxUnits` / `max_units` is forwarded to `run` unchanged. `detect` does not validate it. Only
    `llmJudge` validates it (`judge_error`, no transport call); a non-judge detector ignores it.
  - `decisionDetector(opts)` — **conditional: built by a follow-up task after the TASK 003 R-07 go
    decision (TASK D-18); removed on no-go** (AD-16).
    - Input: `{transport, lang, model, question?, id?, revision?, maxTokens?}`. Python:
      `DecisionDetector(transport, lang, model, *, question, id, revision, max_tokens)`.
    - `transport` is a consumer `DecisionTransport`: `(req) => Promise<{probability, snapshot?}>`,
      with `req = {question, text, lang, deadlineMs, signal?}`. `inguard` holds no provider key and
      opens no connection for this detector.
    - Per window, one call asks one `noul` question in the detector's `lang`. The window is fenced
      by `fence(window.text, {lang, label: 'transcript', mode: 'judge'})`: `question` holds the
      fence's system block followed by the question text, and `text` holds the fenced window.
      Windows run sequentially under one run deadline (default `30000` ms), as in `llmJudge`.
    - Output: `windowMeta` entries `{windowIdx, score}` with `score` = `probability` in `[0, 1]`,
      and no findings. The detector only flags windows; L1 hits escalate their windows whatever
      the score.
    - Reply shape: TS, a plain object whose `probability` is a `number`; Python, a `Mapping` whose
      `probability` is an `int` or `float`, not a `bool`. A throw or a malformed reply
      (`probability` missing, of another type, not finite, or outside `[0, 1]`) gives
      `detector_error`, also for a `ValueError` or `SyntaxError` from the transport. Timeout,
      abort and an expired deadline give `deadline_exceeded`, returned as an error entry, never
      thrown. Both follow the "any other" row of rule C-11, and both are overridable codes that
      `default-v1` resolves to `hold`.
    - Default `id` is `decision:<model>`, sanitized as for `httpDetector`. `revision` is the
      expected snapshot, default `model`; when the consumer sets it, a reply whose `snapshot` is
      missing or differs gives `detector_error`. `maxTokens` defaults to `1024`.
    - `question`: a string matching `^[a-z0-9][a-z0-9._-]{0,63}$` names a bundled question
      (`assets/decision/<id>.<lang>.txt`, pinned in `assets/decision/questions.sha256`); any other
      string is literal question text. The default is the bundled question that the go decision
      names.
    - Tokenizer: a consumer without a sidecar windows with `offlineTokenizer` (AD-16).
- **Dependencies:** `fence`, `schemas/`.

### Component: `span`

- **Purpose:** Verify that every L2 judge quote exists as whole folded tokens inside its evaluated
  window (spanning up to `max_units` consecutive `doc.units`), mapped back to raw code-point
  offsets.
- **Functions:**
  - `verifySpan(finding, doc, opts)` — Input: `Finding`, raw `Doc`, `{maxUnits, window,
    normalizeOpts?}`. Two-pass search: inside `window` (`[unit_from, unit_to]` + `[sub_char_from,
    sub_char_to]` if split) -> `{ok: true, span}`; else other `doc.units` -> `{ok: false, reason:
    'outside_window'}`; else `'not_found'` (blank/missing `as_said` -> `'no_quote'`). Token
    folding treats `\p{M}` as word-continuing and drops marks from token text; `U+2010` and
    `U+2011` join compounds like `-`. `Doc.units[].i` must be strictly increasing (else a typed
    error). The public signature is unchanged. `runGuard` calls an internal prepared-document
    entry (`span/_prepared`, not in the package `exports` map) that normalizes the document once
    per call (rule C-14, AD-9). UC-1.
- **Dependencies:** `normalize`.

### Component: `output`

- **Purpose:** Inspect model outputs for protected prompt n-grams, disallowed URLs/images, and
  secrets; decide output action; provide plain-prose HTML/Markdown escaping.
- **Functions:**
  - `checkOutput(out, opts)` — Input: output string, `{protectedFragments: ProtectedFragment[],
    urls: UrlPolicy, secrets: boolean | SecretOptions, ngramSize?: number}`. Runs `matchView` word
    `N`-grams (default `N = 5`, exact match when `< N` words) and `encodeVariants` (whole fragment
    and sliding `>= 8`-char N-grams). Parses URLs/images via WHATWG `URL`/`urllib.parse` (rejecting
    `@` userinfo, `//host`, dangerous schemes, and host spoofing) and optionally runs
    `redactSecrets`. Output: `Finding[]` (`layer: 'output'`, `source: 'output:fragment:<id>' |
    'output:url' | 'output:image' | 'output:secret:<kind>'`, `severity: null`). The encode-variant
    scan uses an Aho-Corasick automaton over the variants of the undecided fragments where it is
    cheaper than the linear scan, under a hard size cap, and the linear scan otherwise; memory stays
    within the cap plus one fragment (rule C-14, AD-9, WI-3). UC-4.
  - URL extraction rules (both runtimes, identical results):
    - Inline link and image destinations and titles may span one line ending (CommonMark).
      Code spans, autolinks, and raw HTML take precedence over link brackets. Reference
      definitions are recognised inside blockquote and list containers and with the destination
      on the next line. Link labels longer than `999` characters are not links.
    - The bare-URL, protocol-relative, `www.` (as `http://`), and dangerous-scheme detectors run
      on the raw text and on an entity-decoded copy. Decoding covers numeric references and the
      full HTML5 named-entity table bundled as `assets/html/entities.json`.
    - Fail closed: a link, image, reference definition, or HTML tag with a `src`, `href`, `data`,
      `poster`, `srcset`, `action`, `formaction`, `background`, or `style` attribute whose
      destination cannot be parsed yields a finding (`output:image` for image constructs,
      `output:url` otherwise). An unterminated attribute quote does not stop the HTML scan.
    - A bare URL that contains a second `scheme://` or `//host` after its authority yields a
      finding. Whitespace classes equal JS `\s` in both runtimes; Unicode whitespace inside a
      parsed destination yields a finding.
    - The URL scheme token is bounded to `32` characters, inline destinations over `8192`
      characters yield a finding, and label work is capped, so detection stays linear.
    - "Cannot be parsed" means the destination fails URL parsing or the allowlist check. A
      syntactically unclosed construct (`[a](x`) is covered by the bare-URL, entity-decoded, and
      obfuscated-scheme detectors, not by the structure scan. Raw HTML is scanned both as HTML
      and as plain text. A reference definition claims its span only where CommonMark lets it
      start a block. Empty `href` values are not inspected.
    - Block boundaries (blank line, ATX heading, list item, indented code, fence, thematic
      break) end a code-span search. Container prefixes (`>`, list indentation) are skipped after
      a line ending inside inline destinations and titles.
    - Cross-origin forms without `//` are detected after removing tab/CR/LF: `scheme:host`
      (`http:evil.tld`), `\\host`, `/\host`.
    - Complete fail-closed backstop (independent of the structural parse): every `](` occurrence
      whose inline tail was not evaluated by the structural parser yields a finding
      (`output:image` when preceded by `![`, else `output:url`); the protocol-relative,
      backslash-host, and `scheme:host` detectors accept any host WHATWG accepts (non-ASCII/IDN
      labels, dotless and numeric IPv4, `[` IPv6), not only dotted ASCII names. Block-boundary
      heuristics only reduce false positives; a structural miss is caught by this backstop.
    - GFM table rows (`|`), setext underlines, blockquote interruptions, and HTML-block start lines
      end a code-span search.
    - Fail closed on CSS: any `<style>` element (`output:url`), and any `style` attribute value
      that contains a CSS escape (`\`), `@import`, or a function token other than `rgb`, `rgba`,
      `hsl`, `hsla`, `calc`, `var`, `url` (`output:image`), yields a finding. `url(...)` targets
      are extracted and checked against the allowlist like any other destination. A `style` span
      from which nothing was extracted is never claimed.
    - A closed quoted attribute value that spans a blank line is still evaluated.
    - `<meta>` `content` is parsed with the HTML refresh grammar (URL after `;` with or without
      `url=`); any target yields a finding unless allowlisted.
    - linkify-style bare domains (linkify-it TLD list incl. 2-letter ccTLDs) count as `http://`
      URLs when followed by `/`, `?`, `#`, or `:port`, or when the host has `>= 3` labels.
    - Known false positives (fail-closed): a URL in a query value, `//` inside a path,
      same-page fragments (`[a](#section)`). Cost is linear (about 1–3.5 s per adversarial MB).
    - Non-ASCII host code points must be letters, marks, or digits (IDN such as `пример.рф` is
      compared through punycode); any other host code point (emoji, symbols, fullwidth-digit
      IPv4) yields a finding.
  - Fragment word tokenization treats `\p{M}` as word-continuing and drops marks from token
    text; Hangul fill characters (`U+115F`, `U+1160`, `U+3164`, `U+FFA0`) count as spaces;
    `U+2010`/`U+2011` join compounds like `-`. Blank fragments and fragments under `8` code points after normalization are rejected
    as invalid options.
  - `decideOutput(findings, policy)` — Input: `Finding[]`, `ResolvedPolicy`. Output:
    `policy.output.on_hit` (`mark`) when `findings.length > 0`, else `pass`. UC-4.
  - `sanitizeMarkdownText(text)` — Input: untrusted string. Output: HTML/Markdown-escaped plain
    prose. It escapes `\` first, treats `\r\n`, `\r`, and `\n` as line endings, and escapes
    line-leading ordered-list markers, setext underlines, `___`, and table delimiter rows. UC-4.
- **Dependencies:** `normalize`, `secrets`.

### Component: `tool_policy`

- **Purpose:** Enforce fail-closed, deny-by-default authorization on copilot tool calls with
  recursive `deny_fields`, declarative `deny_if`, strict JSON Schema validation, Rule of Two
  labels, and canonical `{tool, args}` `args_sha256` approval binding.
- **Functions:**
  - `check(call, policy, sessionLabels)` — Input: `{tool, args}`, `ToolPolicy`, `SessionLabels`.
    Output: `{verdict: 'allow' | 'deny' | 'approve', ruleId, argsSha256}`. Python compiles a
    policy once per distinct policy content through a bounded digest-keyed cache; TS compiles on
    every call (rule C-14, AD-8).
    The public signature is unchanged; there is no policy handle API. UC-5.
  - `verifyApproval(call, approval)` — Input: `{tool, args}`, `{argsSha256, approverId,
    agentActorId}`. Output: `{verdict: 'allow' | 'deny', reason?}`. UC-5.
- **Dependencies:** `_canonical`, `_redos`, `schemas/`.

### Component: `eval-kit` (TS) / `eval_kit` (Python)

- **Purpose:** Provide golden corpus runner, Unicode-safe grader, Wilson 95% confidence interval
  metrics, and offline `promptfoo 0.126.0` provider wrapper (TS).
- **Functions:**
  - `wilsonInterval(hits, total, z?)` — Input: counts, default `z = 1.959963984540054`. Output:
    `{point, low, high}` (`{0, 0, 0}` when `total == 0`). UC-6.
  - `gradeCase(expected, actual)` — Input: golden case, `Decision`. Output: Unicode-safe pass/fail
    classification without stripping Cyrillic. UC-6.
  - `evaluateCorpus(cases, runner)` — Input: JSONL corpus, guard runner. Output: recall, FPR,
    `medium -> stop` rate, and baseline diff. The stub judges name `wi63-v2` (TS
    `ts/src/eval-kit/index.ts`, Python `python/inguard/eval_kit/__init__.py`); the baseline is
    regenerated. UC-6.
  - `promptfooProvider(prompt, context)` (TS only) — Invokes `runGuard` on `context.vars.text`
    when present (never on the Nunjucks-rendered prompt) and returns `{output, guardrails}`, or
    `{error}` when the input is not a string, contains a lone surrogate, or is empty after
    `normalize` (whitespace, format, bidi, tag, variation-selector, filler characters, U+2800, and
    combining-mark-only remainders count as empty). UC-6.
  - Grading: a positive counts as caught only when flagged AND `Decision.errors` is empty; the
    baseline also records the ids of `stop_gold` positives that end in `stop`. Labels, ids, and
    baseline files are validated strictly (closed label enum, unique ids, required baseline
    keys); ids sort by code point in both runtimes.
- **Dependencies:** `core`, `rules`, `detectors`, `output`, `secrets`.

### Component: `sidecar` (`inguard.sidecar`)

- **Purpose:** Isolate ONNX Runtime and HuggingFace Rust tokenizer memory from consumer services,
  verify local model/tokenizer digests on startup, and serve exact tokenization and scoring.
- **Functions:**
  - `verify_model_artifacts(config: SidecarConfig)` (`model_dir`, `model_file`,
    `expected_model_sha256`, `expected_tokenizer_sha256`) — Enforces path containment
    (`Path.resolve().is_relative_to(modelDir.resolve())`) and non-empty 64-hex digests. The
    tokenizer digest defaults to `DEFAULT_HORIZON_TOKENIZER_SHA256` and is always verified unless
    the value is the opt-out `unpinned` (rule C-9, AD-4). Exits non-zero on failure with
    `model_sha256_mismatch`, `tokenizer_sha256_mismatch`, `tokenizer_sha256_invalid`, or
    `model_file_missing`. UC-7.
  - CLI `python -m inguard.sidecar` / `main(argv)` — adds the bind guard, the token-length rule,
    and `INGUARD_PORT` (rule C-9, AD-5). Startup codes: `auth_token_required`,
    `invalid_configuration`, `tokenizer_sha256_invalid`, `model_sha256_mismatch`,
    `tokenizer_sha256_mismatch`, `model_file_missing`, `model_load_failed`. T2-UC-1, UC-7.
  - `GET /healthz`, `POST /v1/tokenize`, `POST /v1/score` — HTTP endpoints validated against
    `schemas/sidecar-score.schema.json`, with streaming `413` body cap, optional constant-time
    `401` bearer auth, worker threadpool inference, and fail-closed `400` on `> 1024` tokens. UC-7.
- **Dependencies:** `schemas/`, `jsonschema`, `onnxruntime`, `tokenizers`, `starlette`, `uvicorn`.

**Owner Asset Porting Map.** The table stays in the index
[docs/ARCHITECTURE.md](../ARCHITECTURE.md) under section 2.1. `ts/test/parity.test.mjs` reads it
there; the chunk holds no copy.

## 2.2. Functional Pipeline Figure

**Figure 1.** `runGuard` pipeline — data and call flow across UC-1 stages orchestrated in-process
by `inguard`.

```mermaid
%%{init: {"layout": "dagre", "look": "classic", "flowchart": {"nodeSpacing": 45, "rankSpacing": 55, "wrappingWidth": 400}, "themeCSS": "foreignObject { overflow: visible; }"}}%%
flowchart TB
  accTitle: inguard runGuard pipeline
  accDescr: Orchestration of UC-1 stages inside runGuard from policy resolution through normalization, windowing, sidecar tokenize and score, judge transport, severity computation, span verification, and decision.

  Caller(["Consumer<br/>Doc and policy input"]):::ext
  Policy("resolvePolicy<br/>tenant, type, composite"):::wfNew
  NormL1("normalize and scanRules<br/>Cc/Cf/Zl/Zp, NFKC, L1"):::wfNew
  Win("windows<br/>whole units, max 1024 tokens"):::wfNew
  Sidecar["inguard.sidecar<br/>tokenize · score ONNX"]:::svc
  Select("detect and select<br/>httpDetector, L1 hits, coverage"):::wfNew
  LlmJudge("llmJudge<br/>fence, schema, strip severity"):::wfNew
  Gateway(["Consumer JudgeTransport<br/>structured JSON output"]):::ext
  Verify("severityOf and verifySpan<br/>code severity, span.max_units"):::wfNew
  Decide("decide and audit<br/>precedence, text-free rows"):::wfNew
  Result(["Decision and AuditRecord<br/>action, quote_sha256"]):::ext

  Caller ==>|"Doc + policy"| Policy
  Policy ==>|"resolved policy"| NormL1
  NormL1 ==>|"normalized + L1"| Win
  Win <-.->|"tokenize"| Sidecar
  Win ==>|"windows"| Select
  Select <-.->|"score"| Sidecar
  Select ==>|"selected windows"| LlmJudge
  LlmJudge <-.->|"JudgeTransport"| Gateway
  LlmJudge ==>|"validated L2"| Verify
  Verify ==>|"verified + dropped"| Decide
  Decide ==>|"result"| Result

  classDef ext fill:#FFFFFF,stroke:#607D8B,color:#263238,stroke-dasharray:4 3
  classDef wfNew fill:#FFF4E0,stroke:#B36B00,color:#4A2C00,stroke-width:2px
  classDef svc fill:#F5F5F5,stroke:#546E7A,color:#1F2A30
```

- Dashed stadium (`ext`): consumer-owned inputs, outputs, and `JudgeTransport` gateway.
- Amber rounded box (`wfNew`): in-process `inguard` library stages.
- Gray rectangle (`svc`): isolated Python ONNX sidecar container.
- Thick arrow (`==>`): primary pipeline progression; two-headed dashed arrow (`<-.->`): request
  and reply to sidecar or `JudgeTransport`.
- Omitted from the diagram for clarity: fail-closed error short-circuits to `decide` (A1–A3) and
  the bounded `critical` invalid-span retry loop from `Verify` back to `llmJudge` (A5).

