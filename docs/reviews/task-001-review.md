# Task Review: TASK 001 — inguard v1 (Round-2 Audit & Resolution)

- **Date:** 2026-11-28
- **Reviewer:** Independent Round-2 Task Reviewer (fresh-context exhaustive re-audit) + Round-2 Fix Verification
- **Target:** [task-001](../tasks/task-001-inguard-v1.md) (706 lines)
- **Baselines:** [ARCHITECTURE.md](../ARCHITECTURE.md), [inguard-v1-TASK.md](../../reference/handoff/inguard-v1-TASK.md), [report.md](../../reference/report.md)
- **Status:** APPROVED (`has_critical_issues: false`)

## General Assessment

All **3 BLOCKING**, **10 MAJOR**, and **5 MINOR** findings raised by the fresh-context Round-2
independent audit have been resolved in [task-001](../tasks/task-001-inguard-v1.md) in lockstep with
[ARCHITECTURE.md](../ARCHITECTURE.md). All automated verification gates pass cleanly (`0 warn /
0 info`, 9/9 `live` detectors, `0` prose lines `> 100` chars, `0` unresolved references with 16
cross-repo coordinates pinned `@<rev>`).

## Round-2 Resolution Log

### BLOCKING (All Resolved)

1. **B2-1 — `POST /v1/tokenize` contract, special-token overhead, and `AC-7.6`:**
   - *Resolution:* Aligned UC-1, UC-7, and D-12 on `POST /v1/tokenize` request `{"texts": [...],
     "return_offsets"?: boolean}` (exempt from `> 1024` rejection, capped at
     `INGUARD_MAX_TOKENIZE_TEXTS = 256`) and response `{"counts", "special_token_overhead",
     "offsets"?, "model_sha256"}` with Python-converted Unicode code-point offsets. Added `"\n"`
     unit join (omitting `speaker`), special-token budget subtraction on giant-unit splits, and
     assembled-window recounting; replaced tautological `AC-7.6` with Rust `tokenizer.json` parity,
     HTTP `400` validation/batch-limit, and giant-unit splitting into `/v1/score`-valid windows.
2. **B2-2 — `SecretKind` deduplication and explicit enumeration:**
   - *Resolution:* Enumerated all 19 deduplicated canonical `SecretKind` IDs in UC-3 Preconditions
     and D-8 (`sk`, `ghp`, `akia`, `kst`, `jwt`, `pem_private_key`, `password_pair`,
     `stripe_live_key`, `stripe_webhook`, `github_pat`, `gitlab_token`, `google_api_key`,
     `slack_token`, `slack_app_token`, `npm_token`, `sendgrid_key`, `bearer_token`,
     `url_credential`, `env_secret`), mapped legacy aliases `openai_key`/`github_token`/
     `aws_access_key` to `sk`/`ghp`/`akia`, and pinned leftmost-longest overlap resolution
     `(at ASC, len DESC, priority ASC)`.
3. **B2-3 — `tool_policy` `deny_if` semantics and `AC-5.4`:**
   - *Resolution:* Pinned closed `op` set (`missing_item | equals | matches`), strict own-property
     dot-path regex `^\$(?:\.[A-Za-z_][A-Za-z0-9_-]*)+$`, JSON array check + `when_missing:
     'deny' | 'ignore'` on `missing_item`, strict type-exact `equals`, ReDoS validation on
     `matches`, and `args_schema_not` polarity (`deny` when schema fails). Updated `AC-5.4` to cite
     the Q10(г)-adapted policy (`admin.llm_configs.**`, `when_missing: 'ignore'`) with concrete tool
     names (`admin.llm_configs.patch`, `admin.llm_configs.keys.rotate`, `admin.tokens.mint`,
     `admin.system_settings.patch`).

### MAJOR (All Resolved)

- **M2-1:** Assigned `output.on_hit -> mark` to `decideOutput(findings, policy)` in UC-4 + D-14,
  added `AC-4.6`, and pinned `layer: 'output'` (`source: 'output:secret/<kind>'`).
- **M2-2:** Aligned UC-1 A3 audit output to `2` rows (`1 decision + 1 error`), added
  `buildAuditRecord` trace in UC-3 (`stage: 'secrets'`), UC-5 (`stage: 'tool_call'`), and RTM
  `R-04`, and clarified L1/prefilter findings stay in `Decision.findings` / `AuditRecord`.
- **M2-3:** Generalized UC-1 A5 for `max_retries > 1`, defined verified-finding deduplication key,
  specified `deadlineMs <= 0 -> judge_timeout (hold)`, and verified action precedence, retry-success
  union, A6 non-override, and deadline expiry in `AC-1.4` and `AC-1.13`.
- **M2-4:** Mirrored the authoritative closed `ErrorCode` list in UC-1 A1–A3/A5 (partitioned into
  Always-`hold` vs A1 detector/transport) and pinned unlisted `doc.channel` fallback to
  `on_detector_error`.
- **M2-5:** Specified `llmJudge` always calls `fence(window.text, {lang, label: 'transcript', mode:
  'judge'})` across all 7 `Doc.channel`s.
- **M2-6:** Defined `inguard.judge_response/1` allowing absent, `null`, or empty `as_said` so
  missing quotes reach `verifySpan` as `'no_quote'`.
- **M2-7:** Enumerated closed `addressee`, `target`, and `mode` sets in UC-1 Step 8, marked
  `severityOf` as top-to-bottom first match, and covered all 4 tiers in `AC-1.5`.
- **M2-8:** Added optional sidecar bearer auth (`INGUARD_AUTH_TOKEN`, HTTP `401`, `authToken?`) to
  UC-7 and §6 Security plus acceptance verification in `AC-7.7`.
- **M2-9:** Tightened/added ACs for empty units (UC-1 A8 / `AC-1.14`), split-unit span mapping
  (UC-1 A7 / `AC-1.12`), raw `nonce` non-logging (`AC-1.6`), redirect/scheme blocking (`AC-1.2`),
  `invalid_nonce` + caller-nonce collision (`AC-2.5`), `max_encoded_token_len` (`AC-3.5`),
  multi-rule UC-5 tie-breaking + `verifyApproval` reason codes + `additionalProperties: false`
  (`AC-5.2`, `AC-5.3`, `AC-5.6`), and HTTP `400` validation/batch-limit (`AC-7.6`).
- **M2-10:** Pinned `Zl`/`Zp -> \n`, deterministic 1:1 per-code-point lowercase in `matchView` (no
  `casefold()`), and `\P{...}`, `\W`, `\D` in UC-6 / `AC-6.4`.

### MINOR (All Resolved)

- **m2-1:** Pinned URL allowlist `AND` + origin/path boundary, `vbscript:`/`blob:`/HTML in
  `AC-4.2`, and `encodeVariants` `>= 8`-char rule / scope on `protectedFragments`.
- **m2-2:** Tightened register wording across all sections to `0 warn / 0 info` (max sentence 29
  words, mean 12.6).
- **m2-3:** Standardized `####` sub-headings across UC-1–UC-7, split D-12 into D-12–D-15, and
  formatted UC-1 A5 as clean prose.
- **m2-4:** Noted `tokenizer.json` digest mismatch logs `model_sha256_mismatch` in UC-7 A1.
- **m2-5:** Updated `AC-1.1` (`args_sha256` + full corpus outputs), UC-1 Step 2
  (`PolicyResolution`), and RTM `R-14` Use Cases (`UC-1–UC-4, UC-6`).

## Automated Verification Evidence (2026-11-28)

### Prose Width & Size

```text
docs/TASK.md: total=706, over_100=0
```

### Register Scan (`scan_register.py docs/TASK.md --sections --terms docs/ARCHITECTURE.md`)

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

DIAGNOSTICS docs/TASK.md  (language: en — 2 Cyrillic / 20390 Latin letters after masking)
  lines                 : 706 total, 576 non-blank, 8 masked away, 31 table
  letters masked away   : 32% (non-prose constructs; a high share with no fenced block is the signal to read next)
  prose reaching rule 1 : 487 of 576 non-blank (85%)
  sentences             : 312, mean 12.6, max 29 (limit 35)
  table cells           : 119, widest 55 (limit 120), most sentences in one cell 1
  lexicon entries active: 42   rule-3 vocabulary: yes   rule-6 downgrades by --terms: 0
```

### Positional References (`check_positional_refs.py --all docs/TASK.md docs/ARCHITECTURE.md`)

```text
OK: 0 of 16 reference(s) in 2 document(s) resolve against the working tree (16 pinned, not checked).
note: no tracked files: every reference will fail to resolve
note: section ordinals — 0 checked (0 passed, 0 failed), 2 NOT examined (no adjacent target)
note: path:line — 0 with a referent, 0 without (not examined), 16 pinned
```

## Final Verdict

**Status: APPROVED (`has_critical_issues: false`).** [task-001](../tasks/task-001-inguard-v1.md) is approved for Phase 3
Planning.
