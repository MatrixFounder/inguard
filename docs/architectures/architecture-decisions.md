# 12. Architecture Decisions

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

Decisions of the Architect for TASK 002 (`v1-1-hardening`), written on 2026-11-30. Form:
`<id>, <date>, <owner>: <decision>. Rejected: <alternative> — <reason>`. Operator decisions
D-1 to D-9 of the TASK are inputs, not repeated here. TASK 001 decisions (D-13: 1:1 code-point
L1 match view) stay in force.

Open-question ids below carry the prefix `T2-` to separate them from TASK 001 OQ-4 and OQ-7.

| TASK 002 question | Resolution | Decision |
| --- | --- | --- |
| T2-OQ-1 glued default-ignorable (SEC-11) | not detectable in a 1:1 view; residual, SEC-11 stays `documented` | AD-7 |
| T2-OQ-2 final names | all proposed names accepted by the operator, 2026-11-30 | section 11 |
| T2-OQ-3 YAML `%YAML 1.2` | reject every `%` directive; confirmed by the operator, 2026-11-30 | AD-3 |
| T2-OQ-4 RU and EN wording of `wi63-v2` | not resolved here; the operator reviews it in the pull request | section 11 |
| T2-OQ-5 `version` of `default-v1` | `1.1.0` | AD-6 |
| T2-OQ-6 mechanism for AC-8.3 | neither (a) nor (b): existing `normalize` mark strip plus a 1:1 diacritic fold | AD-7 |
| T2-OQ-7 `runGuard` rubric check | no check; documented | AD-6 |
| T2-OQ-8 tool-policy handle API | digest-keyed cache only | AD-8 |

## AD-1. Construction-time URL validation and one loopback classifier (D-8)

- AD-1, 2026-11-30, architect: both detector clients validate `url` at construction with the
  grammar of rule C-10. A static defect throws `TypeError` (TS) / `ValueError` (Python).
  `allowInsecureHttp` waives only the remote `http:` case. The sidecar `--host` guard uses the
  same grammar.
- Rejected: a per-call `sidecar_error` — an A1 override turns it into `pass` and no L2 stage runs
  (SEC-16).
- Rejected: asking the system resolver or `ipaddress.is_loopback` — forms such as `127.1`,
  `2130706433`, and `[::ffff:127.0.0.1]` differ between libraries and runtimes, and a DNS lookup
  adds a rebinding window.
- Rejected: one flag for every static defect — `@` in the authority and `\` are parser-differential
  inputs, not a transport choice.
- **Why.** The raw grammar is identical in both runtimes by construction. The parser-agreement step
  keeps a URL that the request library reads differently from the grammar non-loopback.
- **Consequence (M-1).** The sidecar has no TLS listener and the image binds `0.0.0.0`, so a
  networked `http:` client URL needs `allowInsecureHttp`. That follows from WI-17, which the
  operator chose; D-8 moves the check to construction time and does not reopen it. Supported
  topologies: (a) same pod or host, loopback bind, `http://127.0.0.1`, no token; (b) TLS
  terminated by a proxy or service mesh, `https:` client URL; (c) `allowInsecureHttp` on a
  trusted network, token in clear text. The README describes them.
- **Agreement by construction.** The raw grammar of rule C-10 (defects S1 to S11) decides every
  static defect and every host verdict. Only S9 (malformed IPv6 text) and the loopback
  confirmation consult a parser. Both parsers throw on the same malformed IPv6 inputs.
  - Cause: a code review found the parser-based check disagreeing between runtimes (TAB, LF,
    empty host, port out of range, expanded IPv6 loopback, IPv4 shapes such as `0177.0.0.1` and
    `1.2.3.4.5`, punycode labels such as `xn--a`).
  - Rule: S7 rejects empty labels, any label starting `xn--`, and every unbracketed host whose
    last label starts with a digit or `0x` unless it is a canonical dotted quad. Consequence:
    `127.0.0.01`, `127.0.0.256`, `127.1`, and `localhost.` are construction errors for URLs
    (not waivable); for `--host` they are non-loopback.
  - Rejected: let the parser decide the host and accept differences — the verdict would depend
    on the runtime. Rejected: map WHATWG IPv4 parsing into httpx — a second grammar in each
    runtime with no consumer need. Rejected: allow punycode with a shared IDNA profile — no rule
    is provably shared by UTS 46 and IDNA2008, and endpoints are internal services (non-ASCII
    names are not supported; operators use ASCII names).
  - Opt-in type: only boolean `true` waives remote `http:`; any other non-boolean value is a
    construction error (fail closed). One shared classifier module per runtime owns the whole rule,
    including this check.
  - The class `URL_BAD_CHARS` is named once and reused per call.
  - Length: S11 caps a URL at 2048 code points, checked first. httpx has a 65,536 cap and WHATWG
    none, so only a raw cap makes both runtimes agree. Rejected: leave the parsers to decide —
    verdict by runtime; rejected: cap in UTF-16 units or UTF-8 bytes — a conversion in one runtime.
    Boundary vectors: 2048 allowed, 2049 rejected, an astral character at the boundary.
  - JSON `null`: TS `null` means absent for `allowInsecureHttp` and `expectedModelSha256`,
    mirroring Python `None`, so JSON-loaded configuration builds the same in both runtimes. The
    strict opt-in check still rejects every other non-boolean. Rejected: `null` as a TypeError in
    TS only — a config that builds in Python and throws in TS.
  - Corpus: `corpus/detector_urls.json` carries an isolating vector per defect S1, S2, S4, S5,
    S7, S8, S9, S10 (the S4 backslash sits in the path). S3 and S6 are pinned by vectors that
    kill a userinfo-stripping or empty-host-accepting mutant. The full vector list is in rule C-10.
  - This stays inside D-8: every static defect is a construction error, and the opt-in waives
    only remote `http:`.
- Status: D-8 confirmed by the operator, 2026-11-30.

## AD-2. `detector_error`, `decision/2`, `audit/2` (D-5)

- AD-2, 2026-11-30, architect: the closed `ErrorCode` set gains `detector_error` (A1 category,
  overridable). `decision.schema.json` and `audit.schema.json` move to `/2`; both enums add only
  this code. The `/1` files move byte-identical to `schemas/archive/`.
- Rejected: reuse `sidecar_error` for custom detectors — it hides the failing class from
  dashboards and A1 overrides.
- Rejected: bump only `decision` — `audit.schema.json` carries the same enum (D-5).
- Rejected: an always-`hold` class for `detector_error` — a custom detector is operator-chosen and
  the existing A1 override mechanism already expresses the trade-off.
- Rejected: leave the `/1` files in `schemas/` — the runtime loader and the corpus must list nine
  schemas, and a consumer must not pick up a stale id from the package.

## AD-3. One YAML directive rule (T2-OQ-3)

- AD-3, 2026-11-30, architect: both runtimes reject every `%` directive in the leading run of a
  policy or rule-pack text (Gate B of rule C-13), before the YAML library. A single `%YAML 1.2` is
  rejected too. Rule packs also pass a raw-character gate (Gate A): `U+0085`, `U+2028`, `U+2029`
  anywhere, and `U+FEFF` anywhere but the first position, are rejected, the set the policy
  character gate already rejects. L-1's closure for rule packs depends on Gate A. Gate C rejects
  every explicit YAML tag on any node of a policy or rule pack, detected on the parsed node tree
  (closes L-11). Rejected: raw-text tag detection.
- AD-3 amendment, 2026-12-01, architect (closes L-12): the two YAML libraries are two parsers,
  so rule C-13 fixes the accepted syntax instead of emulating either one.
  - Gate A is widened to every C0 control including TAB, DEL, the C1 range, `U+FFFE`, `U+FFFF`,
    unpaired surrogates, a bare CR, `\uD800..DFFF` and `\U0000D800..DFFF` escapes, and lines
    that start with `?` or `:`.
  - A new Gate D rejects, on the parsed tree, multi-line or unclosed quoted scalars, non-empty
    or multi-line flow collections, collection keys, block scalars, anchors and aliases.
  - A text outside that subset is rejected in both runtimes (`PolicyError` / `RangeError` /
    `ValueError`), never normalised. Policies in JSON form are unaffected.
  - Over 182,967 generated texts the differential falls from 7,704 (rule packs, Gates A to C as
    built) and 2,707 (policies) to 0.
  - Cost: consumer packs and YAML policies that use those forms are rewritten (block list,
    one-line quoted string, `\t` escape); JSON policy text is not.
- Rejected: reject only the controls L-12 names. PyYAML's reader also rejects DEL, C1 and
  non-characters, and `yaml` accepts them.
- Rejected: allow TAB inside scalars. It needs scalar extents and still differs.
- Rejected: emulate PyYAML's or `yaml`'s indentation rule for multi-line scalars. It is a third
  scanner.
- Rejected: map TS `null` to `""`, or append a final line break. Each normalisation covers one
  case.
- Rejected: keep anchors in rule packs. `yaml` caps aliases at 100, PyYAML does not.
- Rejected: split lines on the exotic breaks in the gate — a third line model that matches
  neither library.
- Rejected: accept exactly one `%YAML 1.2` — it needs duplicate-count vectors in two libraries and
  no consumer needs it.
- Rejected: rely on each library — L-1 shows they differ (`%FOO`, duplicate `%YAML 1.2`).
- Status: T2-OQ-3 confirmed by the operator, 2026-11-30 (owner: operator).

## AD-4. Tokenizer digest checked by default (D-7, R-04)

- AD-4, 2026-11-30, architect: `SidecarConfig.expected_tokenizer_sha256` defaults to
  `DEFAULT_HORIZON_TOKENIZER_SHA256`; `INGUARD_TOKENIZER_SHA256=unpinned` is the only opt-out and
  logs a WARNING event. A custom model digest does not unpin the tokenizer. Mismatch is
  `tokenizer_sha256_mismatch`, a malformed value is `tokenizer_sha256_invalid`.
- Rejected: empty string as the opt-out — a blank variable in a template would disable the check
  with no log line.
- Rejected: a separate boolean variable — two knobs allow a digest and an opt-out together.
- Rejected: derive the tokenizer digest from the model digest — the two files have independent
  digests.
- **Why.** The value is the sha256 of `tokenizer.json` at the Horizon revision `678a931c...`,
  confirmed against the Hugging Face LFS oid and a local `shasum -a 256` (section 4.1).

## AD-5. Sidecar bind guard, token length, port (D-9)

- AD-5, 2026-11-30, architect: the CLI refuses a non-loopback `--host` without a token
  (`auth_token_required`).
  - A non-empty token under 32 characters is `invalid_configuration` on any host and in the
    shared validator.
  - `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1` waives the first check only.
  - `INGUARD_PORT` follows rule C-9. SEC-13 closes `mitigated`.
- Rejected: a guard inside `create_app` — embedders own bind and auth; the shared validator still
  protects their token.
- Rejected: warn instead of fail — a warning in a default deployment is the state SEC-13 records.
- Rejected: treat `0`, `false`, `no` as off — an unrecognised value fails, so a typo cannot
  leave the guard in an unintended state.
- Status: D-9 confirmed by the operator, 2026-11-30: SEC-13 closes `mitigated` (not `fixed`:
  `401` stays unthrottled); `401` rate limiting is out of scope.

## AD-6. Rubric `wi63-v2`, `maxUnits`, policy `version` (T2-OQ-5, T2-OQ-7)

- AD-6, 2026-11-30, architect: `wi63-v2.{ru,en}.txt` differ from `wi63-v1` in the title line and
  the quote-length line; the latter holds `{{MAX_UNITS}}`. `llmJudge` substitutes it per call
  from `maxUnits` (rule C-12). `runGuard` passes `policy.span.max_units` on every call.
  `default-v1` and `eval/stop-eval-policy.yaml` name `wi63-v2`; the `default-v1` `version` becomes
  `1.1.0`.
- Rejected for `version`: keep `1.0.0` — two contents (`policy_sha256` differs) would share one
  `(policy_id, version)` pair in audit rows.
- Rejected for `version`: `2.0.0` — the policy schema is unchanged; a major number suggests a
  schema break.
- Decision T2-OQ-7: `runGuard` does not compare the judge's rubric with the policy. The `Detector`
  interface exposes `revision`, which a caller can override and which is a hash prefix for a literal
  rubric. A check would need a new closed code (a third schema bump) or a new audit field. The gap
  is documented in README and in the L-2 record: a consumer on `wi63-v1` keeps the fixed "2".
- Rejected: edit `wi63-v1` in place (D-6).
- Rejected: render `{{MAX_UNITS}}` in `fence` — the rubric is the only text that carries the
  limit, and `fence` templates have their own pins.
- Open: the RU and EN wording of the quote-length line (T2-OQ-4). The operator reviews it in the
  pull request; the description shows renderings for N = 1, 2, and 5.

## AD-7. L1 match view: 1:1 folds only (T2-OQ-1, T2-OQ-6)

- AD-7, 2026-11-30, architect: the L1 view is built by four 1:1 steps (rule C-15): raw VT, FF,
  `U+001C..U+001F`, NEL to space; gap fold and marks-on-separators to space; EN diacritic fold. `{{GAP}}` is unchanged.
  Offsets stay 1:1 code points; TASK 001 D-13 holds.
- Decision T2-OQ-6: neither (a) nor (b) is needed. `normalize` already strips `Mn` marks after a
  Latin base letter, so only precomposed letters reach the view. (a) is feasible under `_redos`
  (grouped shape) but inflates compiled patterns past `MAX_REGEX_LENGTH`; (b) departs from D-13.
  No departure from D-13 is recorded and no blocking question is raised.
- Decision T2-OQ-1: words glued by a stripped default-ignorable character stay undetected. SEC-11
  is `documented` and re-scoped (rule C-15, residuals 1 to 3). `U+200B`-as-space and a changed
  `normalize` are rejected there with reasons.
- **Why.** The three residuals share one cause: the information is removed before the view exists.
  Only a view with its own offset map (T2-OQ-6 option (b)) or a changed `normalize` could recover
  it; both need an owner decision. The operator can open that decision as a new work item.

## AD-8. `tool_policy` digest-keyed cache only (T2-OQ-8)

- AD-8, 2026-11-30, architect: `check` compiles a policy once per distinct content through a
  bounded LRU keyed by `sha256(jcs(snapshot))` (rule C-14). No handle API.
- AD-8 amendment, 2026-12-02, operator: the cache is Python-only. TS `check` compiles on every
  call, as in 0.1.0. Measured in Task 002-31: the TS per-call digest costs more than the compile
  it saves, because `compileUserSchema` already caches the `ajv` schema compile by content. A
  1-rule policy goes from 3.0 to 4.5 µs per call, and 200 plain rules take 35 % longer. Only a
  51-rule policy with 50 `args_schema` gained (−18 %). The Python cache is 2.3 to 3.6 times
  faster.
- Rejected: a trusted `compilePolicy(policy)` handle — it adds a public export in both runtimes,
  and a Python handle can be tampered in process (SEC-8). In Python the digest cost is below the
  compile cost, so the handle saves little; TS has no cache.
- Rejected: cache by object identity — a mutated policy would return a stale compile.
- Rejected: cache invalid policies — the failure path is rare and an unbounded variety of invalid
  inputs would fill the bound.

## AD-9. Prepared document and automaton (WI-2, WI-3)

- AD-9, 2026-11-30, architect: `runGuard` calls an internal prepared-document entry
  (`span/_prepared`); `checkOutput` scans with one Aho-Corasick automaton. Public signatures are
  unchanged and results are identical (rule C-14).
- Rejected: a public `PreparedDoc` type — it widens the API for a speed-up and invites misuse
  across calls.

## AD-10. Parity and test infrastructure

- AD-10, 2026-11-30, architect: the full-set sweeps of WI-9 are columns of
  `ts/scripts/unicode-divergence.mjs` (trim set `White_Space ∪ Cf`, portable-dialect `\s`, Latin
  fold), so one engine and one list serve all of them. `run-parity` starts each runner in its own
  process group and kills the group on timeout; it exits `2` with a message when Node is below 22
  or Python is below 3.12. The leak scan includes the fixed probe nonces. New shared corpora:
  `detector_urls.json`, `schemas.json`, `yaml_directives.json`, `redos.json`; the parity runner
  pins every count. The Python fixture directory is renamed to `python/tests/synthetic/` and the
  builder emits a byte-level BPE `tokenizer.json` beside the WordPiece one.
- Rejected: a second divergence list for the new sets — two lists drift.
- AD-10 amendment, 2026-12-01, orchestrator (Task 002-21 review): the trim and `\s` columns are
  swept but never listed. Only `normalize` and `matchView` read the divergence list; the trim /
  blank checks and regex `\s` follow each runtime's own Unicode data or a literal, so listing a
  trim or `\s` divergence would only silence the gate. `--check` reports such a divergence
  separately from the listable ones and fails; `--write` writes the listable divergences and fails
  for the rest. Remedy by class: a new `White_Space` code point → replace `\p{White_Space}` in TS
  `TRIM_RE` / `BLANK_RE` with the shared literal; a new `Zs` code point (`\s`) or a new `Cf`
  code point → an architect decision (TS `\s` translation like Python's, or a frozen `Cf`
  literal in both runtimes). No supported runtime pair (Node 22 / 24, Python 3.12 / 3.14,
  Unicode 15.0 to 17.0) has such a divergence. Every hand-written copy of the JS `\s` set in
  either runtime (rules probe set, output, secrets, tool-policy translator) is built from, or
  tested equal to, `WHITESPACE_EXACT_INTERVALS`.
- Rejected: Windows process-group handling — CI and supported hosts are POSIX.

## AD-11. CI supply chain

- AD-11, 2026-11-30, architect: the CI supply chain has these parts.
  - Hash-locked installs everywhere (section 10.2), with a 7-day minimum release age.
  - Trivy as a verified release binary, and checkov from a lock.
  - Two CycloneDX SBOMs.
  - An arm64 job on `ubuntu-24.04-arm`.
  - An entrypoint that exits `0` on `SIGINT`.
- Rejected: `trivy-action` and `setup-trivy` — the tags were force-pushed in the March 2026
  compromise (GHSA-69fq-xp46-6x23).
- Rejected: a Trivy container image — tag pull adds a registry trust step; the release tarball
  has a sigstore-signed checksum file.
- Rejected: a separate `.[sidecar]` lock for gate 6 — `docker/requirements-sidecar.lock` is the same
  closure for cp312.
- Rejected: `buildx` + QEMU as the primary arm64 job — native runners exist for public
  repositories; QEMU stays the fallback.

## AD-12. Version `0.2.0` and migration

- AD-12, 2026-11-30, architect: `0.2.0` with the migration table of section 4.3 and the CHANGELOG
  list of section 10.4. Stored `decision/1` documents validate against `decision/2`; stored
  `audit/1` rows validate against the archived schema.
- Rejected: `0.1.1`, `1.0.0` — see D-4.

## AD-13. ReDoS delimiter-guarded repeats (WI-8)

- AD-13, 2026-11-30, architect: rule C-2 accepts a repeated group whose iteration holds a required
  single-character delimiter outside the sets of its other elements. The three reject cases of
  AC-13.3 and every catastrophic fixture stay rejected. SEC-1 stays `documented`.
- AD-13 amendment, 2026-12-02, orchestrator (Task 002-35, R-13 "same safety"): the variable-length
  elements of the body must also have pairwise disjoint character sets. The two original
  conditions accept `(?:a?a?a?-)+`, which takes 241 ms at 16 iterations in V8 and grows about
  nine times per two iterations.
- AD-13 amendment, 2026-12-02 (Task 002-35 review): one iteration must have one parse. A
  fixed-length element between two variable-length elements overlaps none of them, and no optional
  quantifier applies to a nullable atom. Without these, `(?:a+[ab]b+-)+` (2 s at 24 iterations,
  doubling per iteration in V8 and CPython) and `(?:(?:a?)?-)+` (exponential in CPython) pass. The
  neighbour rule treats the group as a repeat of its leading set, which also trails it; otherwise
  `(?:[a-z]+-)+(?:[a-z]+-)+!` passes (cubic; 40 such groups exceed 15 s on 100 characters).
- AD-13 amendment, 2026-12-02 (Task 002-35 review round 2): when `D` does not end the body, the
  body's trailing repeats take the group's quantifier; otherwise `(?:-a?)+(?:a-+)+!` passes
  (cubic: 18 s on 6,000 characters in V8).
- Rejected: a general ambiguity analysis (automaton product construction) — it exceeds the need of
  two shapes and the subprocess probe remains the gate for shipped packs.
