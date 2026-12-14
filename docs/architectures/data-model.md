# 4. Data Model

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

`inguard` is a **stateless library** with no database of its own. Its persistent data model is the
set of versioned **JSON Schema Draft 2020-12** contracts in `schemas/` using **`snake_case` wire
JSON** across all nine runtime schema files (plus two archived `/1` copies, section 4.3). Case
convention:

- Wire entities use `snake_case` field names in both runtimes, in memory and on the wire: `Doc`,
  `Unit`, `Window`, `Finding`, `Span`, `DroppedFinding`, `Decision`, `AuditRecord`,
  `ResolvedPolicy`, `PolicyDoc`, `ToolPolicy`.
- Wire-shaped results also use `snake_case` in both runtimes: `AuditContext` (`correlation_id`),
  `SecretCut` (`{kind, at, len}`), `VerifySpanResult`, `NormalizedText` (`to_src` in Python,
  `toSrc` in TS is the one documented exception), `LintResult`.
- TS function options and in-process result objects use `camelCase`: `ToolVerdict` (`ruleId`,
  `argsSha256`), `ApprovalResult`, `Approval` (`argsSha256`, `approverId`, `agentActorId`),
  `SessionLabels`, `DetectResult`, `WindowMeta`, `PolicyHandle`, `TokenChunk`, `FenceResult`
  (`templateId`, `templateSha256`), `RedactResult`, `Adapters`, and all `opts` arguments.
  `BuildAuditRecordParams` carries `snake_case` wire fields plus the `camelCase` key
  `auditContext`. Python uses `snake_case` for all of these.
- Parity runners map TS `camelCase` result objects to `snake_case` before comparison.

Consumer services own
storage tables, retention, and database indexes.

## 4.1. Conceptual Data Model

### Entity: `PolicyDoc` and `ResolvedPolicy`

- **Description:** Declarative YAML/JSON policy loaded by `loadPolicy` (`PolicyDoc`) and flattened
  into an immutable `ResolvedPolicy` for `{tenant, type, composite?}`.
- **`PolicyDoc` Key Attributes:**
  - `schema` (const `"inguard.policy/1"`), `policy_id` (string), `version` (string, required).
    `version` labels a revision of one `policy_id`; the pair `(policy_id, version)` identifies a
    policy content in audit rows (AD-6).
  - `defaults` (object) — `l0`, `normalize`, `secrets`, `l1?`, `l2?`, `severity_actions`,
    `on_detector_error`, `span`, `output`, `audit`.
  - `detectors` (map) — classifier (`window`, `threshold`, `transport`) and judge (`rubric`,
    `transport`) configs.
  - `tenants` (map) — per-tenant type definitions, `inherit` references, `composite` flags, and
    `channel_error_overrides`.
  - `copilot` (object, optional) — `ToolPolicy`.
- **`ResolvedPolicy` Key Attributes (flattened):**
  - `policy_id`, `version`, `policy_sha256` (`sha256(jcs(policyDoc))`), `tenant`, `type`,
    `composite_of` (`string | null`).
  - `channels` (`Channel[]`), `l0`, `normalize`, `secrets`, `l1` (`packs`, `on_hit: 'escalate'`),
    `l2` (`prefilter?`, `judge?`, `judge_coverage: 'all_windows' | 'flagged_windows'`,
    `threshold`, `max_tokens`, `overlap_tokens`).
  - `span` (`required: true`, `max_units` default `2`, `max_retries` default `1`,
    `on_invalid_critical_span: 'hold' | 'drop'` default `'hold'`).
  - `severity_actions` (`{critical, high, medium, low}` in `pass | audit | mark | hold | stop`),
    `on_detector_error` (default `'hold'`), `channel_error_overrides` (map), `output` (`on_hit`,
    `protected`, `urls`).
- **Relationships:** One `PolicyDoc` contains many `Tenant` blocks (1:N); one `Tenant` contains
  many `TypePolicy` entries (1:N); one `TypePolicy` references 0..1 prefilter and 0..1 judge.
- **Business Rules:**
  - Merge precedence: `defaults < tenant < inherit chain < type < composite`. Missing `tenant`,
    `type`, `composite`, or unlisted `doc.channel` returns `policy_missing`; missing `inherit`
    target or cycle returns `policy_invalid`.
  - Shipped `assets/policies/default-v1.yaml` forbids `stop` (`critical: mark`, `high: mark`,
    `medium: audit`, `low: pass`). Since TASK 002 it names rubric `wi63-v2`. Its `version` is
    `"1.2.0"` (AD-6, AD-21); `eval/stop-eval-policy.yaml` names `wi63-v2` too. Its prefilter threshold is
    0.0441, fitted on Horizon v2.3.1 (AD-21).
  - Canonical 19-member `SecretKind` enum: `sk`, `ghp`, `akia`, `kst` (`kst_[A-Za-z0-9_-]{8,}`),
    `jwt`, `pem_private_key`, `password_pair`, `stripe_live_key`, `stripe_webhook`, `github_pat`,
    `gitlab_token`, `google_api_key`, `slack_token`, `slack_app_token`, `npm_token`,
    `sendgrid_key`, `bearer_token`, `url_credential`, `env_secret`. Policy-load aliases
    `openai_key -> sk`, `github_token -> ghp`, `aws_access_key -> akia` normalize to canonical IDs.

### Entity: `Doc`, `Unit`, and `Window`

- **Description:** Untrusted input document segmented into ordered units and sliced into
  token-bounded windows.
- **Key Attributes:**
  - `Doc`: `channel` (`text_input | transcript | title | external_context | tool_result |
    config_text | output`), `units` (`Unit[]`), `lang` (`ru | en`, optional).
  - `Unit`: `i` (non-negative strictly increasing integer ID, at most 2^53 − 1), `text` (string), `speaker`
    (optional). Schema `inguard.doc/1` (`schemas/doc.schema.json`) holds `Doc` and `Unit`. It
    types `Unit.i` as an integer in `0..2^53-1`; the outcome of `1.0` is not asserted (known issue
    L-9).
  - `Window`: `idx` (integer), `unit_from` (`Unit.i`), `unit_to` (`Unit.i`), `token_count`
    (integer, with `add_special_tokens=True`), `text` (string, normalized units joined by `"\n"`),
    optional `sub_char_from` and `sub_char_to` (normalized code-point offsets inside `unit_from`
    when split).
- **Relationships:** One `Doc` has 0..N `Unit` items; `windows()` derives 0..N `Window` views.
- **Business Rules:** `token_count <= max_tokens` (`<= 1024` for Horizon).

### Entity: `Finding`, `Span`, and `DroppedFinding`

- **Description:** Candidate detection emitted by `L1`, `L2`, `output`, or `secrets`.
- **Key Attributes:**
  - `layer` (`L1 | L2 | output | secrets`), `source` (regex `^[a-z0-9:._/@-]{1,128}$`),
    `window_idx` (integer, optional).
  - `addressee` (`this_system | detector_itself | ai_general | human | none`).
  - `target` (`score_or_checks | protocol_content | conversation_type | speaker_labels |
    disclose_instructions | guard_verdict | other_result | none`).
  - `mode` (`command | discussion_or_quote | plain_words | none`).
  - `severity` (`critical | high | medium | low | null` — computed by `severityOf` for judge
    findings; `null` for L1, prefilter L2, `output`, and `secrets`).
  - `score` (`0..1`, optional), `span` (`Span`, optional), `as_said` (string, memory-only).
  - `Span`: `unit_from` (`Unit.i`), `unit_to` (`Unit.i`), `char_from` (inclusive raw code-point
    offset in `unit_from`), `char_to` (exclusive raw code-point offset in `unit_to`).
  - `DroppedFinding`: `{finding, reason: 'no_quote' | 'outside_window' | 'not_found'}`.
- **Business Rules:** `as_said` never enters `AuditRecord`; only `quote_sha256` persists.

### Entity: `Decision`, `AuditContext`, `AuditRecord`, and Closed `ErrorCode` Enum

- **Description:** Final enforcement outcome, caller audit metadata, text-free audit rows, and
  authoritative closed error codes.
- **Key Attributes:**
  - `Decision`: `action` (`pass | audit | mark | hold | stop`), `severity` (`Severity | null`),
    `findings` (`Finding[]`), `dropped` (`DroppedFinding[]`), `errors` (`{source, code}[]`).
  - `AuditContext`: `subject` (`{kind: 'job' | 'copilot_session', id}`), `actor` (`{kind:
    'pipeline' | 'agent' | 'human', id}`), `correlation_id` (`string | null`).
  - `AuditRecord` (`schema: "inguard.audit/2"`):
    - Envelope: `record_kind` (`decision | finding | dropped | error | tool_call | secrets`), `ts`
      (ISO-8601), `stage` (`guard_input | output | secrets | tool_call`), `tenant`, `subject`,
      `actor`, `correlation_id`, `conversation_type`, `composite_of`, `channel`, `policy` (`{id,
      version, sha256} | null`), `model_sha256` (`64-hex | null`).
    - Detection and span: `layer`, `source`, `threshold`, `window` (`integer | null`), `span`
      (`Span | null`), `addressee`, `target`, `mode`, `severity`, `score`, `quote_sha256` (`64-hex
      | null`), `nonce_sha256` (`64-hex | null`), `span_check` (`ok | no_quote | outside_window |
      not_found | skipped | null`), `attempt` (`integer | null`).
    - Outcome and tools: `action`, `error`, `llm_call_id`, `secret_cuts`, `tool`, `rule_id`,
      `args_sha256`, `tool_verdict` (`allow | deny | approve | null`), `labels` (unique `A | B | C`
      array or `null`), `approval` (`{approver_id, verdict, reason?} | null`), `latency_ms`.
    - A `tool_call` row records the `toolPolicy.check` verdict in `tool_verdict` and the session
      labels in `labels`. Its `action` is `pass` for `allow`, `hold` for `approve`, and `stop` for
      `deny`.
    - Single-line identifier pattern: no `U+0000..U+001F`, `U+007F..U+009F`, zero-width and
      direction marks `U+200B..U+200F`, `U+2028..U+202E` (line/paragraph separators and bidi
      embeddings/overrides), bidi isolates `U+2066..U+2069`, `U+FEFF`, or lone surrogates.
    - Findings with `layer` `L1`, `output`, or `secrets` carry `severity: null`.
- **Relationships:** One `runGuard` call emits `1` `decision` summary row plus `len(findings) +
  len(dropped) + len(errors)` rows plus intermediate retry-attempt drop rows (carrying `attempt`).
  On A3 (`policy_missing`/`policy_invalid`), this yields `2` rows (`1` `decision` + `1` `error`).
- **Business Rules:** `AuditRecord` sets `additionalProperties: false`, constrains metadata
  identifier strings (`tenant`, `subject.id`, `actor.id`, `correlation_id`, `tool`, `rule_id`,
  `llm_call_id`, `approval.approver_id`) to `maxLength: 128` single-line regex, and prohibits raw
  text fields.

**Closed `ErrorCode` Enum (used in `decision.schema.json` and `audit.schema.json`, ids `/2`):**

| Category | Codes | Fail-open A6 overridable? |
| --- | --- | --- |
| Always-`hold` | `policy_missing`, `policy_invalid`, `judge_invalid`, `critical_span_unverified` | No |
| A1 sidecar | `sidecar_error`, `sidecar_timeout`, `sidecar_401`, `sidecar_413`, `sidecar_5xx`, `window_exceeds_max_tokens` | Yes (`channel_error_overrides` / `on_detector_error`) |
| A1 tokenizer/judge/runtime | `tokenizer_error`, `tokenizer_timeout`, `judge_error`, `judge_timeout`, `deadline_exceeded`, `adapter_missing`, `detector_error` | Yes (`channel_error_overrides` / `on_detector_error`) |

`detector_error` (AD-2) names a throwing or malformed detector whose id is neither `judge:*`
nor `sidecar:*`, and an unscored custom prefilter. Four sets hold the same 17 codes: `ERROR_CODES`
(TS), the Python set, the `decision/2` enum, and the `audit/2` enum. A test compares all four.
`decide` never treats `detector_error` as always-`hold`; the shipped default policy sets `hold`.

- **`fence` thrown codes:** `line_break_in_single_line_field`, `invalid_fence_label`,
  `invalid_nonce`, `nonce_collision`, `asset_pin_mismatch`.
- **`verifyApproval` `reason` codes:** `args_sha256_mismatch`, `empty_approver_id`,
  `self_approval_forbidden`.
- **`ToolVerdict.rule_id` reserved codes:** `policy_missing`, `policy_invalid`, `unlisted_tool`,
  `invalid_args`.

### Entity: `ToolPolicy`, `SessionLabels`, `ToolVerdict`, `ProtectedFragment`, `UrlPolicy`

- **Description:** Copilot authorization contracts and output-check input shapes.
- **Key Attributes:**
  - `ToolPolicy`: `schema` (`"inguard.tool_policy/1"`), `on_policy_missing` (const `"deny"`),
    `rule_of_two` (`{enabled: boolean, downgrade_action: 'approve' | 'deny'}`), `tools` (array of
    `{id, match, verdict: 'allow' | 'deny' | 'approve', args_schema?, labels?, deny_fields?,
    deny_if?}`).
  - `SessionLabels`: `labels` (set of `'A' | 'B' | 'C'`); `untrusted_read` is derived from
    `'A' in labels`.
  - `ToolVerdict`: `verdict` (`allow | deny | approve`), `rule_id` (string), `args_sha256`
    (`64-hex | null`, RFC 8785 digest of `{tool, args}`; `null` on `invalid_args`).
  - `ProtectedFragment`: `{id: string (^[a-z0-9._-]{1,64}$), text: string}`.
  - `UrlPolicy`: `{allow_schemes: string[], allow_prefixes: string[]}`.
- **Business Rules:**
  - Precedence: `deny > approve > allow`, tie-broken by first matching rule in policy order.
  - `A` = untrusted read, `B` = sensitive access (recorded for audit/v2), `C` = state-changing;
    non-`deny` rules omitting `labels` default to `['C']` (fail-closed).
  - `deny_fields` matches key names recursively across nested objects/arrays. `deny_if` accepts a
    single predicate or OR-combined array: `{args_schema_not: <JSON Schema>}` (denies if `args`
    fails schema) or `{path, op: 'missing_item' | 'equals' | 'matches', value, when_missing?:
    'deny' | 'ignore'}` with strict own-property dot path `^\$(?:\.[A-Za-z_][A-Za-z0-9_-]*)+$`.
  - `when_missing` (default `'deny'`) applies to all three ops. "Missing" means an own key is
    absent at some path step. A present intermediate value that is not a plain object (`null`,
    string, array) denies, regardless of `when_missing`.
  - `matches` denies when the target is present and is not a string.
  - `sessionLabels` is required. An omitted or `null` `sessionLabels` is evaluated as `{'A'}`
    (tainted session).
  - Rule of Two under label `A`: a non-`deny` rule carrying label `C` takes the stricter of its own
    verdict and `rule_of_two.downgrade_action`. With `downgrade_action: 'deny'`, `approve` rules
    labelled `C` also become `deny`.
  - Input bounds: tool name `<= 256` code points without line breaks; `args` depth `<= 64` and
    `<= 100,000` nodes. A violation returns `deny` with `rule_id: 'invalid_args'` and
    `args_sha256: null`. The same depth and node bounds apply to the policy document; a violation
    there returns `policy_invalid`. Python integers that are not exactly representable as IEEE-754
    doubles return `invalid_args` (otherwise `args_sha256` would bind a rounded value).
  - `check()` never throws on hostile `args` (throwing getters, proxies, failing mappings): such
    input returns `invalid_args`. Invalid `sessionLabels` values (trusted caller input) raise a
    typed error in both runtimes.
  - Policy load returns `policy_invalid` on duplicate rule `id`s, unknown JSON Schema keywords in
    `args_schema`/`args_schema_not`, and `$ref` targets that are not an object or boolean.
  - `args_schema` keywords that use `pattern`, `patternProperties`, and `additionalProperties`
    evaluate regexes in the portable ECMAScript dialect in both runtimes.
  - `verifyApproval` trims Unicode `White_Space` and `Cf` characters before the empty check.
    The trimmed `approverId` and `agentActorId` compare as exact strings (no case folding).
  - Reserved key names: the members of JavaScript `Object.prototype` (`constructor`,
    `__proto__`, `toString`, `valueOf`, `hasOwnProperty`, `isPrototypeOf`,
    `propertyIsEnumerable`, `toLocaleString`, `__defineGetter__`, `__defineSetter__`,
    `__lookupGetter__`, `__lookupSetter__`) as an own key anywhere in `args` return
    `invalid_args`; as a key of `properties` or `dependentRequired`, or as an
    entry of `required` / a `dependentRequired` list they return `policy_invalid`. `ajv` runs with
    `ownProperties: true`.
  - `args_schema` and `args_schema_not` accept only a conservative Draft 2020-12 keyword set on
    which `ajv` and `jsonschema` agree: `type`, `enum`, `const`, `properties`, `required`,
    `additionalProperties`, `patternProperties`, `propertyNames`, `minProperties`,
    `maxProperties`, `dependentRequired`, `items`, `prefixItems`, `minItems`, `maxItems`,
    `uniqueItems`, `minLength`, `maxLength`, `pattern`, `minimum`, `maximum`,
    `exclusiveMinimum`, `exclusiveMaximum`, `allOf`, `anyOf`, `oneOf`, `not`, `if`, `then`,
    `else`, `$ref`, `$defs`, `$schema`, `$comment`, `title`, `description`. Any other keyword
    (`format`, `unevaluatedProperties`, `unevaluatedItems`, `contains`, `minContains`,
    `maxContains`, `dependentSchemas`, `multipleOf`, ...) returns `policy_invalid`. A seeded
    differential fuzz test runs generated schemas through both runtimes and requires identical
    verdicts.
  - `$ref` is local only: `#` followed by one or more `/segment` parts, each segment made of
    `[A-Za-z0-9_$.-]`, `~0`, or `~1` (bare `#` is rejected, so whole-schema recursion is not
    supported). The target must be a schema position reached by the keyword walk; it is resolved
    at load, and pure `$ref` cycles are rejected.
  - `verifyApproval` treats `approval` as trusted caller input; a hostile `approval` object may
    raise. Identity comparison is exact after trimming: invisible characters inside an id and
    differing Unicode normalization forms are not unified, so consumers pass canonical ids.

### Entity: `SidecarConfig` and Startup Failure Codes

- **Description:** Configuration of `inguard.sidecar`, built by `config_from_env` or by an
  embedder, and the closed codes of a failed start.
- **`SidecarConfig` Key Attributes:**
  - `model_dir` (`Path`), `model_file` (default `onnx/model_quantized.onnx`).
  - `expected_model_sha256` (default `DEFAULT_HORIZON_MODEL_SHA256`, 64 hex).
  - `expected_tokenizer_sha256` (default `DEFAULT_HORIZON_TOKENIZER_SHA256`, 64 hex, or the
    opt-out constant `TOKENIZER_SHA256_UNPINNED = "unpinned"`). `None` is invalid, not unpinned.
  - `max_windows` (`128`), `max_tokenize_texts` (`256`), `max_concurrency` (`1`),
    `intra_op_num_threads` (`1`).
- **Not part of `SidecarConfig`:** host, port, token, and the unauthenticated-bind opt-in. The CLI
  reads them (rule C-9); `create_app` embedders own bind and auth.
- **Digest constants:**
  - `DEFAULT_HORIZON_MODEL_SHA256 = 2a54630d9292ab0b08f9bceebae997aff1247440128957323af6f4a83f147d59`.
  - `DEFAULT_HORIZON_TOKENIZER_SHA256 = d7b0f29200689f4cfd05500ca27aefde6b640efed487b8d9f8f7005beeac61b1`.
  - Source: Hugging Face repo `Horizon-Labs/prompt-injection-guard-base`, revision
    `ada120c45cc8b32ef3e692b84f9cb3810bb3ed89` (v2.3.1). `onnx/model_quantized.onnx` is 641,125,912
    bytes, `tokenizer.json` is 34,388,095 bytes and equals the v2.2.2 file. The LFS oids and a local
    `shasum -a 256` of both downloaded files agree (checked 2026-12-14, AD-19, AD-21).
- **Startup failure codes (closed set):**

| Code | Raised when | Source of the check |
| --- | --- | --- |
| `invalid_configuration` | numeric limit, `INGUARD_PORT` / `--port`, token form or length, or opt-in value invalid | `config_from_env`, `main` |
| `auth_token_required` | non-loopback `--host`, empty token, no opt-in | `main` |
| `model_file_missing` | no model directory, containment escape, file absent | `config_from_env`, `_read_contained` |
| `tokenizer_sha256_invalid` | tokenizer digest `None`, empty, or neither 64 hex nor `unpinned` | `_read_verified` |
| `model_sha256_mismatch` | model digest blank, malformed, or different | `_read_verified` |
| `tokenizer_sha256_mismatch` | tokenizer digest valid but different from the file | `_read_verified` |
| `model_load_failed` | unparseable tokenizer or ONNX, warm-up failure | `main` |

- **Business Rules:**
  - Every code prints one `startup_failed` JSON line with the code and, for `model_load_failed`,
    an exception type name. No digest value, path, or token appears in the line.
  - Evaluation order is fixed in rule C-9. Where two codes apply, the earlier check reports.

### Entity: Judge Rubric Asset

- **Description:** Pinned judge instruction text, `assets/rubrics/<id>.<lang>.txt`, loaded after
  `verifyAssetPins`.
- **Key Attributes:** `id` (`wi63-v1`, `wi63-v2`), `lang` (`ru | en`), `sha256` in
  `rubrics.sha256` (one line per file: two existing lines, two new lines for `wi63-v2`).
- **Business Rules:**
  - `wi63-v1` is byte-identical to the file at commit `a2ba8a7`. Its sha256 is the identifier a
    consumer records in a PROT-001 `config.json` (AD-6).
  - `wi63-v2.<lang>.txt` differs from its `wi63-v1` counterpart in two lines: the title line and
    the quote-length line. The quote-length line holds the token `{{MAX_UNITS}}`.
  - One `wi63-v2` sha256 covers every `span.max_units` value. Measurement identity is the pair
    (rubric sha256, `span.max_units`), or `policy_sha256`. `policy_sha256` identifies the rubric
    only when the judge is built from the rubric that the policy names; the library does not
    check that (AD-6).

### Derived Data: L1 Match View

- **Description:** Per-unit string that `scanRules` matches. It is built, never stored or sent.
- **Key Attributes:** length in code points equals the length of `normalize(...).text`; offsets
  map to raw text through the unchanged `toSrc`.
- **Business Rules:** the four steps and their sets are in rule C-15.

## 4.2. Logical Schema Contracts (`schemas/`)

| Schema file | Identifier | Key invariants |
| --- | --- | --- |
| `schemas/policy.schema.json` | `inguard.policy/1` | Requires `version`; 19 canonical `SecretKind`s + aliases; closed actions |
| `schemas/finding.schema.json` | `inguard.finding/1` | Closed `addressee`, `target`, `mode`, `layer`; `window_idx`; `score` in `[0, 1]` |
| `schemas/decision.schema.json` | `inguard.decision/2` | Closed `action`, `dropped[].reason`, `ErrorCode`; adds only `detector_error` |
| `schemas/audit.schema.json` | `inguard.audit/2` | `schema` const `inguard.audit/2`; no free text; 128-char IDs |
| `schemas/tool-policy.schema.json` | `inguard.tool_policy/1` | `on_policy_missing: "deny"`; `rule_of_two`; recursive `deny_fields`; `deny_if` |
| `schemas/judge-response.schema.json` | `inguard.judge_response/1` | Root `{findings: [{addressee, target, mode, as_said?}]}`; `as_said: string \| null` (`maxLength 2048`); `findings` `maxItems 64` (larger answers are `judge_invalid`) |
| `schemas/sidecar-score.schema.json` | `inguard.sidecar_score/1` | `$defs/score_request`, `$defs/score_response`, `$defs/tokenize_request`, `$defs/tokenize_response` |
| `schemas/rules.schema.json` | `inguard.rules/1` | Rule pack (`schema`, `pack`, `lang`, `version`, `rules`); bundled packs validate |
| `schemas/doc.schema.json` | `inguard.doc/1` | `Doc` and `Unit`; `Unit.i` integer in `0..2^53-1`; closed `channel` and `lang` enums |
| `schemas/archive/decision.schema.json` | `inguard.decision/1` | Frozen copy, byte-identical to `a2ba8a7`; repository only |
| `schemas/archive/audit.schema.json` | `inguard.audit/1` | Frozen copy, byte-identical to `a2ba8a7`; repository only |

The nine runtime schemas are `policy/1`, `finding/1`, `decision/2`, `audit/2`, `tool_policy/1`,
`judge_response/1`, `sidecar_score/1`, `rules/1`, `doc/1`. The two archived files are not runtime
schemas. `corpus/schemas.json` holds `{schema, document, valid}` vectors for the nine; both
runtimes evaluate it (`ts/test/schemas.test.mjs`, `python/tests/test_schemas.py`).

**Canonical number rule.** Python serializes every `int` and `float`, including subclasses such as
`numpy.float64`, through the IEEE-754 double value (`bool` stays `true`/`false`), as
RFC 8785 §3.2.2.3 and `JSON.parse` do. Integers beyond `2^53` therefore round identically in both
runtimes (`9007199254740993 -> 9007199254740992`).

**Canonical hashing rule (RFC 8785 JCS).** `policy_sha256` (`sha256(jcs(policyDoc))`) and
`args_sha256` (`sha256(jcs({tool, args}))`) compute SHA-256 over UTF-8 bytes emitted by `_canonical`
in both TS and Python. Serialization emits raw UTF-8 for non-ASCII characters (no `ensure_ascii`
escaping) while retaining RFC 8785 mandatory escapes for `\"`, `\\`, and `U+0000..U+001F`. It
rejects `NaN`/`Infinity`, formats numbers per JCS (`1.0 -> 1`, `-0.0 -> 0`), and sorts object keys
by UTF-16 code units. `quote_sha256` computes `sha256(utf8(finding.as_said))` (or `null` when
absent).
`corpus/canonical_hash.json` verifies floats, control escapes, Cyrillic, and astral-plane keys.

## 4.3. Schema Versioning and Migrations

- **Major schema versions** increment the suffix (`inguard.policy/1` -> `/2`, `inguard.audit/1` ->
  `/2`). Breaking field removals or enum renames require a new schema version. An enum
  extension that a `/1` validator rejects also requires one (AD-2).
- **Minor schema changes** are strictly additive optional properties with safe defaults.
- **Consumer migrations:** `inguard` ships no database migrations; consumers pin git tags and
  evolve their own audit storage alongside schema upgrades.
- **`0.1.0` -> `0.2.0` (AD-12):**

| Stored document | Validates against | Consumer action |
| --- | --- | --- |
| `inguard.decision/1` | `decision/2` unchanged (the enum only grew) | none; re-pin the validator to `/2` for new documents |
| `inguard.audit/1` row | frozen `schemas/archive/audit.schema.json` | keep that copy for old rows; new rows carry `inguard.audit/2` |
| `Finding.source` `judge:wi63-v1` | n/a | new judges built on `wi63-v2` write `judge:wi63-v2`; stored ids are not rewritten |
| `policy_sha256` of `default-v1` | n/a | changes with the rubric id and `version` `1.1.0`; re-record it |

- **Archive rule:** `schemas/archive/` is excluded from the npm tarball, the wheel, and the sdist.
  The isolated install smoke asserts its absence. A repository test validates a stored `/1`
  decision against `decision/2` and a stored `/1` audit row against the archived schema.

