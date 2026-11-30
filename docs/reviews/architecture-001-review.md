# Architecture Review: TASK 001 — inguard v1 (Round-2 Audit & Resolution)

- **Date:** 2026-11-28
- **Reviewer:** Independent Round-2 Architecture Reviewer (fresh-context exhaustive re-audit) + Round-2 Fix Verification
- **Target:** [ARCHITECTURE.md](../ARCHITECTURE.md) (1,146 lines, single living document `<= 1500`)
- **Basis:** [task-001](../tasks/task-001-inguard-v1.md), [task-001-review.md](task-001-review.md)
- **Figures:** `Figures: 2 · lint 0 error · rendered 11.17.2 + 10.9.8 + dark: pass`
- **Status:** APPROVED (`has_critical_issues: false`)

## General Assessment

All **8 BLOCKING**, **10 MAJOR**, and **7 MINOR** technical findings from the fresh-context Round-2
independent audit have been resolved in [ARCHITECTURE.md](../ARCHITECTURE.md) in lockstep with
[task-001](../tasks/task-001-inguard-v1.md). Figure 1 was updated to match the resolved pipeline (`detect and select /
httpDetector, L1 hits, coverage`, `severityOf` in `core`, clean legend), re-linted, re-rendered,
and visually verified in light and dark themes. All automated gates pass with zero warnings.

## Round-2 Resolution Log

### BLOCKING (All Resolved)

1. **R2-B1 — `POST /v1/tokenize`, `Tokenizer`, and `splitToTokenChunks`:**
   - *Resolution:* Defined `/v1/tokenize` request `{"texts": [...], "return_offsets"?: bool}`
     (cap `INGUARD_MAX_TOKENIZE_TEXTS = 256`, no `1024`-token cap) and response `{"counts",
     "special_token_overhead", "offsets"?, "model_sha256"}` with Python-converted Unicode code-point
     offsets. Added `Tokenizer.countTokensBatch`, client batch chunking, `"\n"` unit join (omitting
     `speaker`), special-token budget subtraction on giant-unit splits, and assembled-window
     recounting in §2.1, §5.1, §5.2, and Rule C-1.
2. **R2-B2 — Authoritative Closed `ErrorCode` Enum:**
   - *Resolution:* Added the authoritative Closed `ErrorCode` Enum table in §4.1 partitioned into
     Always-`hold` (`policy_missing`, `policy_invalid`, `judge_invalid`, `critical_span_unverified`)
     vs A1 (`sidecar_error`, `sidecar_timeout`, `sidecar_401`, `sidecar_413`, `sidecar_5xx`,
     `window_exceeds_max_tokens`, `tokenizer_error`, `tokenizer_timeout`, `judge_error`,
     `judge_timeout`, `deadline_exceeded`, `adapter_missing`), plus `fence` thrown codes,
     `verifyApproval` reason codes, and reserved `ToolVerdict.rule_id` codes.
3. **R2-B3 — `channel` parameter in `decide()` for `channel_error_overrides`:**
   - *Resolution:* Extended `decide(findings, policy, errors, opts?: {channel?: Channel, dropped?})`
     in §2.1, §5.1, Rule C-3, and §9.1 so `runGuard` passes `doc.channel` and applies
     `channel_error_overrides` only to A1 error codes while keeping always-`hold` unconditional.
4. **R2-B4 — Eliminated `core <-> detectors` circular dependency:**
   - *Resolution:* Removed `severityOf()` from `llmJudge` in §2.1, Figure 1, and §5.3 so
     `core.runGuard` computes it in Step 8 (`promptfooProvider` invokes `runGuard` / `severityOf`
     explicitly). Added private leaf modules `_canonical` (RFC 8785 JCS) and `_redos`
     (`checkRegexSafety`) to eliminate `tool_policy -> core` and `secrets -> rules` coupling.
5. **R2-B5 — Complete `AuditRecord` and `DetectResult` fields:**
   - *Resolution:* Added `span`, `correlation_id`, `model_sha256`, and typed `window`/`span_check`/
     `approval`/`quote_sha256`/`nonce_sha256` to `AuditRecord` (§4.1, §4.2), aligned A3 to `2` rows,
     and replaced flat `DetectResult` arrays with `windowMeta[]` keyed by global `windowIdx`
     carrying `score?`, `latencyMs?`, `callId?`, and `nonceSha256?`.
6. **R2-B6 — `normalize`, `matchView`, `toSrc`, and `verifySpan` parity & offsets:**
   - *Resolution:* Pinned `Zl`/`Zp -> \n`, NFKC expansion boundary advancement on `toSrc`
     (preventing zero-length spans on `'ﬁ'`), 1:1 per-code-point simple lowercase in `matchView` (no
     length-changing `casefold()`), `Unit.i` addressing in `Window`/`Span`, `normalizeOpts` on
     `verifySpan`, and two-pass `ok -> outside_window -> not_found` search (§2.1, §4.1, Rule C-5).
7. **R2-B7 — `schemas/judge-response.schema.json` structure & `isPlainObject` guard:**
   - *Resolution:* Pinned root `{"findings": [{addressee, target, mode, as_said?}]}`
     (`additionalProperties: false`, `as_said: string | null` permitting empty/null/omitted so
     `'no_quote'` reaches `verifySpan`), and mandated `isPlainObject(item)` before deleting inbound
     `severity` (§4.2, §5.3).
8. **R2-B8 — `tool_policy` `deny_if` safety, type-exact equality, and non-JCS `args`:**
   - *Resolution:* Pinned strict own-property dot-path regex
     `^\$(?:\.[A-Za-z_][A-Za-z0-9_-]*)+$` (JS `Object.hasOwn`, banning `__proto__`/`constructor`/
     `prototype`), enforced `Array.isArray`/`isinstance(..., list)` on `missing_item` with
     `when_missing: 'deny' | 'ignore'`, strict JSON type-exact `equals` (rejecting Python
     `True == 1`), ReDoS validation on `matches`, and fail-closed `{verdict: 'deny', rule_id:
     'invalid_args', args_sha256: null}` on `NaN`/`Infinity` (§4.1, Rule C-8).

### MAJOR (All Resolved)

- **R2-M1:** Deduplicated `SecretKind` to 19 canonical kinds + legacy aliases (`sk`/`ghp`/`akia`),
  defined `kst`, pinned `(at ASC, len DESC, kindPriority ASC)`, single-pass (`depth = 1`)
  URL/base64/`base64url` decoding, and custom placeholder awareness in `_is_masked`.
- **R2-M2:** Pinned WHATWG `URL`/`urllib.parse` allowlist validation (rejecting `@` userinfo,
  dot-segment traversal, host spoofing), `checkOutput` `Finding.source` formats,
  `ProtectedFragment.id` regex, `decideOutput(findings, policy)`, and `encodeVariants` `>= 8`-char
  threshold.
- **R2-M3:** Resolved TS dual ESM/CJS `TS1343`/`TS1479` traps via `dist/{esm,cjs}/_pkgRoot.js` +
  `_pkgRoot.d.ts` shims, explicit `"module": "ES2022"`/`"CommonJS"`, nested `"types"` inside EACH
  `"import"` and `"require"` export condition, and `ajv/dist/2020` CJS/ESM interop note.
- **R2-M4:** Added standalone synchronous memoized `_redos.checkRegexSafety` for `secrets`
  `extraPatterns` and `excludePatterns`.
- **R2-M5:** Specified `llmJudge` always calls `fence(window.text, {lang, label: 'transcript',
  mode: 'judge'})` and integrates `rubric` into the pinned `system` block.
- **R2-M6:** Defined per-window A5 retry (`llmJudge.run([win], ...)`), verified-finding
  deduplication key, and preservation of attempt-1 non-`critical` drops.
- **R2-M7:** Pinned `policy_sha256 = sha256(jcs(policyDoc))` and replaced raw `WeakMap`/`lru_cache`
  in §8.2 with immutable `loadPolicy` handle caching.
- **R2-M8:** Added `runGuard` execution contract in §5.1 covering `adapter_missing`, bundled
  rule-pack loading, `verifySpan` scope (judge L2 only), and `l2.max_tokens <= prefilter.maxTokens`.
- **R2-M9:** Defined `ToolPolicy.rule_of_two` fields, label `'B'` note, reserved `rule_id` codes,
  escaped anchored globs, and shared leaf `_canonical` module.
- **R2-M10:** Updated Figure 1 (`detect and select / httpDetector, L1 hits, coverage`, `severityOf`
  in `core`, clean legend), re-linted (`0 error / 0 warn`), re-rendered (`2/2 pass`), and visually
  inspected rendered light and dark PNGs.

### MINOR (All Resolved)

- **R2-m1:** Clarified RFC 8785 JCS retains mandatory escapes for `\"`, `\\`, and `U+0000..U+001F`.
- **R2-m2:** Documented `hatchling` `packages = ["python/inguard"]`, `sdist.include`, and CI
  `.tar.gz` sdist-to-wheel smoke check in §3.3 and §10.4.
- **R2-m3:** Added `schemas/`/`jsonschema` to `sidecar` deps, CLI/env precedence,
  `INGUARD_MODEL_FILE` containment check, `httpx` non-`200` (`3xx`) handling, and
  `asyncio.Semaphore(INGUARD_MAX_CONCURRENCY)`.
- **R2-m4:** Pinned `MAX_REGEX_LENGTH = 512`, `REDOS_PROBE_MS = 50`, `{{WB_L}}`/`{{WB_R}}` macros,
  and compile flags (`gu` vs Python default Unicode without `re.I`).
- **R2-m5:** Added optional `l1`/`l2` to `PolicyDoc.defaults`, missing `composite -> policy_missing`,
  `invalid_nonce` on `fence()`, and clarified `runGuard` owns L1-window overlap.
- **R2-m6:** Added `npm audit --audit-level=high`, `pip-audit`, and `docker run --network=none` to
  §10.2 CI.
- **R2-m7:** Added `maxLength: 128` single-line identifier regex bounds on `AuditRecord` metadata
  strings in `schemas/audit.schema.json`.

## Automated Verification Evidence (2026-11-28)

### Prose Width & Size

```text
docs/ARCHITECTURE.md: total=1146, over_100=0
```

### Register Scan (`scan_register.py docs/ARCHITECTURE.md --sections`)

```text
0 warn / 0 info — advisory, exit 0

DETECTORS (probe-tested this run)
  live  en  sentence_length      synthesised fixture, 3 line form(s)
  live  en  sentence_near_limit  synthesised fixture, 3 line form(s)
  live  en  cell_width           synthesised fixture, 1 line form(s)
  live  en  cell_sentences       synthesised fixture, 1 line form(s)
  live  en  emoji_severity       synthesised fixture, 1 line form(s)
  live  en  marker               28/28 entries verified
  live  en  maxim                9/9 entries verified
  live  en  metaphor             5/5 entries verified
  live  en  reasoning            11 exercised of 11 patterns, 3 line form(s) each

DIAGNOSTICS docs/ARCHITECTURE.md  (language: en — 0 Cyrillic / 24942 Latin letters after masking)
  lines                 : 1146 total, 972 non-blank, 138 masked away, 103 table
  letters masked away   : 48% (non-prose constructs; a high share with no fenced block is the signal to read next)
  prose reaching rule 1 : 649 of 972 non-blank (67%)
  sentences             : 439, mean 10.4, max 28 (limit 35)
  table cells           : 199, widest 93 (limit 120), most sentences in one cell 1
  lexicon entries active: 42   rule-3 vocabulary: yes   rule-6 downgrades by --terms: 0
```

### Positional References (`check_positional_refs.py --all docs/TASK.md docs/ARCHITECTURE.md`)

```text
OK: 0 of 16 reference(s) in 2 document(s) resolve against the working tree (16 pinned, not checked).
note: no tracked files: every reference will fail to resolve
note: section ordinals — 0 checked (0 passed, 0 failed), 2 NOT examined (no adjacent target)
note: path:line — 0 with a referent, 0 without (not examined), 16 pinned
```

### Mermaid Lint & Render Verification

```text
lint_mermaid.py docs/ARCHITECTURE.md
0 error / 0 warn / 0 expected

render_check.py docs/ARCHITECTURE.md
docs/ARCHITECTURE.md: PASS
  figure 1 (line 239, flowchart-v2): PASS
    v11       mermaid 11.17.2 pass  654x1320 px, text 16.0 px in the column, font Trebuchet MS, swap font .SF NS
    v11 dark  mermaid 11.17.2 pass  654x1320 px, text 16.0 px in the column, font Trebuchet MS, swap font .SF NS
    v10       mermaid 10.9.8  pass  600x1085 px, text 16.0 px in the column, font Trebuchet MS
  figure 2 (line 427, flowchart-v2): PASS
    v11       mermaid 11.17.2 pass  588x585 px, text 16.0 px in the column, font Trebuchet MS, swap font .SF NS
    v11 dark  mermaid 11.17.2 pass  588x585 px, text 16.0 px in the column, font Trebuchet MS, swap font .SF NS
    v10       mermaid 10.9.8  pass  544x485 px, text 16.0 px in the column, font Trebuchet MS
summary: 2 figure(s): 2 pass, 0 pass with geometry not checked, 0 fail, 0 negative as expected, 0 broken negative, 0 not rendered; 0 file(s) without a mermaid fence (exit 0)
```

Visual inspection of rendered PNGs (`ARCHITECTURE-fig01-L239-v11.png`,
`ARCHITECTURE-fig01-L239-v11-dark.png`, `ARCHITECTURE-fig02-L427-v11.png`) confirmed zero text
clipping, zero edge crossings, and exact label alignment with the text.

`Figures: 2 · lint 0 error · rendered 11.17.2 + 10.9.8 + dark: pass`

## Final Verdict

**Status: APPROVED (`has_critical_issues: false`).** [ARCHITECTURE.md](../ARCHITECTURE.md) is
approved for Phase 3 Planning.
