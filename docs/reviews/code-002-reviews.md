# Code Reviews: TASK 002 (`v1-1-hardening`)

One section per plan task. Each review ran as a read-only subagent against a tree fingerprint the
orchestrator re-computed on return; the orchestrator ran the regression evidence.

## 002-01 — `detector_error`, `decision/2`, `audit/2`, archived `/1` schemas

- **Round 1** (fingerprint `3d9d0086eb27`, match): CHANGES_REQUESTED, `has_critical_issues: false`.
  - M-1 `docs/architectures/system-architecture.md` described a wheel `exclude` that does not reach
    force-included paths (leak reproduced with three patterns under hatchling 1.33.0).
  - M-2 stale `.AGENTS.md` in `ts/test`, `python/tests`, `scripts`.
  - M-3 no test pinned the schema `$id` values (reverting either `$id` left every suite green).
  - MINOR: unused constant; stale `type: ignore`; smoke headers; TC-UNIT-04 could not fail on its
    first assertion; TS TC-UNIT-04 covered CJS only; Python `ErrorCode` `Literal` unchecked;
    TC-UNIT-03 lacked a negative check; schema titles still "v1" (no action); stale doc line
    references (orchestrator: pinned to `@a2ba8a7` / `@ee8925a`).
  - Developer deviations accepted: per-file wheel `force-include`; `E2E_GOLDEN_SHA256` update;
    extra installed-archive smoke check; titles kept; only `audit_sha256` goldens changed.
- **Round 2** (fingerprint `4eebd1e09797`, match): **APPROVED**, `has_critical_issues: false`. All
  findings resolved; reviewer mutants (decision/audit `$id` revert, loosened audit const, bystander
  `$id`, ESM-only `decide` mutant, ignored `on_detector_error`, `Literal` without the code) each turn
  the new tests red in both runtimes.
- **Evidence (orchestrator):** `npm test` 339/339, `pytest` 539 passed / 5 skipped, `run-parity` 907 / 0,
  `smoke-install-ts.sh` and `smoke-install-py.sh` exit 0, `git grep` for `/1` ids in source: none.
- **CI:** run `46545245731` on `20a08a0`: all jobs green.

## 002-02 — `inguard.rules/1`, `inguard.doc/1`, shared schema corpus

- **Round 1** (fingerprint `56b8e589cf2e`, match): CHANGES_REQUESTED, `has_critical_issues: true`.
  - B-1 no test killed the new `loadRulePack` / `load_rule_pack` schema gate (deleting it left every
    suite green; TC-UNIT-02 passed on an older branch).
  - MAJOR-1 `rules/1` `lang` accepted `RU` / `ru-RU`, which the loader rejects (the reduction belongs
    to `checkRegexSafety` `opts.lang`, rule C-2) — closed to `enum: ["ru","en"]`; task line amended.
  - MINOR: a new Python-only rejection of `description: !!null` (reverted; older value divergence
    filed as L-11); stale counts and docstrings; misplaced banner; stale doc references (pinned
    `@20a08a0`); `run-parity` golden check crashed instead of failing; `doc/1` null note.
- **Round 2** (fingerprint `ce45ff8568dd`, match): **APPROVED**, `has_critical_issues: false`. Gate mutants
  (TS and Python), the `!!null` regression mutant, the round-1 loader file and a `lang` revert are each
  killed; 17 edge packs behave exactly as at `20a08a0` in both runtimes. Cosmetic leftovers (docstring
  wording, `.AGENTS.md` entries) applied by the orchestrator; the two schema files keep expanded
  arrays (content identical).
- **Evidence (orchestrator):** `npm test` 345/345, `pytest` 545 passed / 5 skipped, `run-parity` 11 files /
  938 / 0, both smoke scripts exit 0 (wheel holds nine runtime schemas), positional refs 0 errors.
- **CI:** run `46550322713` on `0e18d9c`: all jobs green.

## 002-03 — stubs: loopback classifier, option validators, detector corpora

- **Round 1** (fingerprint `9b33d92529ee`, match): CHANGES_REQUESTED, `has_critical_issues: true`. B-1 no
  TAB/LF vectors, and C-10 itself diverged (TS `new URL` strips TAB/LF/CR, httpx rejects), so TS would
  construct and then fail per call (the SEC-16 path D-8 closes). M-1/M-2 further parser divergences
  (expanded IPv6, port 99999, space in host, empty host); M-3 defect rules not isolated; M-4 URL
  `expected` unpinned; M-5 TS TC-UNIT-02 a tautology; M-6 stale pins; M-7 trailing-LF vectors.
  C-10 amendment 1 by the Architect (raw grammar decides S1–S10, `URL_BAD_CHARS`, strict boolean
  opt-in, C-11 safe integer).
- **Round 2** (fingerprint `e45761aafc59`, match): CHANGES_REQUESTED, `has_critical_issues: true`. R2-B1 S4
  not isolated (masked by S7); R2-M1 S9 isolatable but no vector; R2-M2 hosts passing S1–S8 still
  diverging through the parsers (`127.0.0.01`, `1.2.3.4.5`, `xn--` labels). C-10 amendment 2 by the
  Architect (S7: no empty label, no `xn--`, numeric last label ⇒ canonical dotted quad; fuzz 94k hosts).
- **Round 3** (fingerprint `fbade7b2c329`, match): **APPROVED**, `has_critical_issues: false`. Amended-C-10
  oracles in TS and Python: 86/86 URL, 20/20 host, 48/48 option vectors, 0 mismatches; per-rule removal
  mutants S1, S2, S4, S5, S7, S8, S9, S10 and opt-in strictness killed in both runtimes; independent
  40,000-URL fuzz: no host-text difference and no construct-then-fail URL in either runtime.
  MINOR R3-m1 (lone surrogates) and R3-m2 (public option type) amended in C-10 by the orchestrator and
  carried into Task 002-08. Round 3 is within the retry limit (two retries).
- **Evidence (orchestrator):** `npm test` 350/350, `pytest` 550 passed / 5 skipped, `run-parity` 13 files /
  1092 / 0 (pins 1079 / 1092 / 13), both smoke scripts exit 0, positional refs 0 errors.
- **CI:** run `46559339322` on `086cbb0`: all jobs green.

## 002-04 — stubs: sidecar startup contract, digest constants, startup codes

- **Round 1** (fingerprint `ff098769545e`, match): CHANGES_REQUESTED, `has_critical_issues: true`. B-1 the new
  `_fail` membership check turned a reachable warm-up `WindowExceedsMaxTokens` (code outside the
  closed set) into an uncaught traceback instead of one `startup_failed` line (reproduced with a
  1025-special-token tokenizer). M-1 the `SidecarErrorCode` members were checked by a tautology.
  MINOR: `__main__.__all__` helpers unchecked; no subprocess timeout; env leakage; docs; stale doc
  references (pinned `@086cbb0`); a 002-10 carry-over; the scratch download (deleted).
- **Round 2** (fingerprint `a20cbbfd8cc5`, match): **APPROVED**, `has_critical_issues: false`. `main()` maps the
  warm-up overflow to `model_load_failed` (data-model §4.1, C-9 step 5) — four mutants killed; the
  `get_args(SidecarErrorCode)` check kills drop/add mutants; 25 of 26 mutants killed (the survivor is
  the inherent stub-stage `main()` wiring). Doc nits (task deviation note, CHANGELOG item for
  002-37, `.AGENTS.md`, 002-10 placement) applied by the orchestrator.
- **AC-4.8 evidence:** HF paths-info LFS oid and `shasum -a 256` of the downloaded `tokenizer.json`
  both `f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5`, 34,387,758 bytes, revision
  `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c` (reproduced independently by the orchestrator and the
  developer).
- **Evidence (orchestrator):** `npm test` 350/350, `pytest` 557 passed / 5 skipped, `run-parity` 1092 / 0,
  both smoke scripts exit 0.
- **CI:** run `46563229757` on `1296143`: all jobs green.

## 002-05 — stubs: `maxUnits` option, `wi63-v2` rubric assets and pins

- **Round 1** (fingerprint `b33f594b1e04`, match): CHANGES_REQUESTED, `has_critical_issues: false`. MAJOR-1 the
  TS half of TC-UNIT-04 could not fail (`.mjs` checks no type; removing `maxUnits` stayed green).
  MAJOR-2 the draft line 30 read as plural ("spanning consecutive units") and contradicted the bound
  at `N` = 1. MINOR: a single `REQUIRED_RUBRICS` entry drop survived in both runtimes; append instead
  of a same-length flip; no positive control; `.AGENTS.md` placement; task wording ("does not
  forward"); unrecorded `wi63-v9` deviation; v2 digests to pin after approval (carried to 002-38).
- **Round 2** (fingerprint `768207b997f4`, match): **APPROVED**, `has_critical_issues: false`. Line 30 uses
  "one or more" / "одну или несколько"; `.d.ts` assertion kills four TS type mutants; per-language
  drop cases kill single-entry drops in both runtimes; positive control kills a vacuity mutant.
  Duplicate test label (n-1) renamed by the orchestrator.
- **Rubric digests submitted for operator approval (T2-OQ-4):** `wi63-v2.en.txt`
  `729b4dd7c2541723572792a90489f3db310a42a9eba90bb453c029e3395c0e1e`, `wi63-v2.ru.txt`
  `a0b349bef7cc09be9433809ad3e13b5e46712469e7b9f8971402842dd185530f`.
- **Evidence (orchestrator):** `npm test` 355/355, `pytest` 563 passed / 5 skipped, `run-parity` 1092 / 0,
  both smoke scripts exit 0.
- **CI:** run `46567387806` on `042b68d`: all jobs green. Operator approval request for the rubric
  wording: PR #1 comment `7299544365`.

## 002-06 — stubs: L1 view builder, YAML directive gate, `corpus/yaml_directives.json`

- **Round 1** (fingerprint `fda2cc48c918`, match): CHANGES_REQUESTED, `has_critical_issues: false`. M-1
  `buildL1Targets` / `L1Targets` leaked into the public TS API (root and `inguard/rules`, ESM and
  CJS; no exports contract test; Python kept it private). M-2 C-13 left the L-1 differential open
  for rule packs (NEL/LS/PS, BOM at a line start) — Architect amendment 3. MINOR: reference gates
  disagreed on "space" (decided `U+0020` / `U+0009`); weak stray-line oracle; TS target order and
  freezing unpinned; misleading "flip" wording; `Any` / `ReturnType` types; doc text; layout
  invariant. Differential over 13,088 inputs: the extraction is a pure refactor (0 diffs, offsets
  included, both runtimes).
- **Round 2** (fingerprint `85c313c37b88`, match): **APPROVED**, `has_critical_issues: false`. Internal leaf
  `ts/src/rules/_l1_view.ts`; new exports-surface tests (TS runtime keys of the root and every
  subpath, ESM and CJS; Python `__all__`) kill re-export mutants; the 13,088-input differential is
  re-run clean. N-2 (the libraries split lines differently across the whole document; a raw NEL/LS
  inside a quoted `pattern` folds only in PyYAML) — Architect amendment 4: Gate A, a rule-pack
  raw-character gate before the directive gate; vectors carried into 002-18. N-1 docstring sync
  and N-4 type-only re-export check applied in a follow-up.
- **Evidence (orchestrator):** `npm test` 375/375, `pytest` 584 passed / 5 skipped, `run-parity` 14 files /
  1110 / 0 (pins 1097 / 1110 / 14), both smoke scripts exit 0, positional refs 10 of 10.
- **CI:** run `46573318855` on `c8514b7`: all jobs green.

## 002-07 — stubs: performance counters, prepared-document and matcher seams, `corpus/redos.json`

- **Round 1** (fingerprint `1c47e3318b77`; reviewer pinned the diff by sha256 instead): CHANGES_REQUESTED,
  `has_critical_issues: false`. All five developer deviations accepted; routing `checkOutput` through
  the `_aho` seam is behaviour-identical (4,000-case differential, 0 diffs in both runtimes;
  no-match cost unchanged, match path loses its short-circuit until 002-33). M-1 stale corpus counts
  and runner docs. M-2 `(a?b)+` was pinned as rejected although the AD-13 rule accepts it (decided:
  accepted; C-2 and 002-35 amended). M-3 `(?:\w+\s?)*` is rejected earlier by `shorthand_char_class`
  (portable twin `(?:[a-z]+\s?)*` added). MINOR: three-drop witness, two sources of normalize options,
  `.d.ts` regex gaps, `Match.index` units, pattern copy, CJS-vs-ESM comparison.
- **Round 2** (fingerprint `bdc27621692e`, reproduced by the reviewer): **APPROVED**, `has_critical_issues: false`.
  Precedence mutants RT8a/b and RP5a/b/c killed; type-only export mutants killed. Follow-ups applied:
  TS `verifySpanPrepared` throws `TypeError` on an explicit `normalizeOpts` (mirrors Python
  `ValueError`); `.AGENTS.md` contract; `\bMatch\b` in the negative regex. N-4 (no run_guard vector
  with non-default normalize options) carried to 002-32; N-5 (`D` is an unquantified atom) to 002-35.
- **Evidence (orchestrator):** `npm test` 387/387, `pytest` 591 passed / 5 skipped, `run-parity` 15 files /
  1117 / 0 (pins 1104 / 1117 / 15), both smoke scripts exit 0.
- **CI:** run `46580668528` on `3b6f179`: gate 6 failed on a new advisory GHSA-ghv9-86vm-4v8m
  (published 2026-12-01; `cross-spawn` 7.0.0–7.0.6 under promptfoo's `@opencode-ai/sdk`, `eval/`
  only). Fixed in `78589e7` with an `eval/package.json` override to 7.1.2 (`npm audit` 0, `npm ci`
  dry-run passes with npm 11 and npm 10); run `46581207709`: all jobs green.

## 002-08 — client URL rules (C-10), `expectedModelSha256`

- **Round 1** (fingerprint `176f75bb8399`, match): CHANGES_REQUESTED, `has_critical_issues: true`. The
  classifier matches amended C-10 literally (independent oracles: corpus and 160,000-URL fuzz × opt-in,
  0 mismatches; no construct-then-fail URL). B-1 TS re-read `expectedModelSha256` and `url` from the
  caller's live options after validating them (reproduced: a post-construction `undefined` silently
  disabled the digest pin; a two-value `url` getter reached remote `http:` without the opt-in).
  M-1 httpx caps URLs at 65,536 characters and WHATWG does not — C-10 amendment 5 (S11, 2048 code
  points, step 0) and the TS `null` = absent decision. MINOR: astral `u` flag, `[0::1]` forms, `#`/`?`
  after the host, prefix schemes, `windowMeta` clear, step-7 call site, docs.
- **Round 2** (fingerprint `304a49ed9be9`, match): **APPROVED**, `has_critical_issues: false`. Options read once
  (a Proxy shows one read each); S11 mutants (removed, `>=`, UTF-16, UTF-8, cap 2049) killed; 90,000-URL
  fuzz with lengths near 2048 and 65,536, opt-in false / true / null: 0 mismatches of any kind.
  Follow-ups: TS `expectedModelSha256: null` run test (kills the `?? undefined` mutant); `.AGENTS.md`;
  C-10 byte count corrected by the orchestrator.
- **Evidence (orchestrator):** `npm test` 399/399, `pytest` 600 passed / 5 skipped, `run-parity` 15 files /
  1137 / 0 (pins 1124 / 1137), both smoke scripts exit 0.
- **CI:** run `46590238326` on `741fd84`: all jobs green.

## 002-09 — sidecar bind guard, 32-character token minimum, strict opt-in, `INGUARD_PORT`

- **Round 1** (fingerprint `17146488e43c`, match): **APPROVED**, `has_critical_issues: false`, all findings MINOR.
  C-9 order followed; 130 real-CLI failure cases each printed exactly one `startup_failed` line from
  the closed set, no traceback; the token minimum lives in `_validated_token` (CLI, `create_app`,
  `BearerAuthMiddleware`); the guard uses the shared C-10 bind-host classifier and agrees with all 20
  `hosts` vectors; container smoke exercised through a docker CLI shim with planted regressions
  turning it red. Follow-ups applied before commit: no-token smoke requires exactly
  `[auth_token_required]`; the token no longer appears in `docker run` argv (name-only `-e`); waiver
  computed once and logged before `create_app`; order-gap tests (port and max-body before the guard)
  and port-grammar tests (non-ASCII digit, trailing newline) kill mutants M1, M2, M13, M14; env
  hermeticity; docs.
- **Evidence (orchestrator):** `npm test` 399/399, `pytest` 652 passed / 5 skipped, `run-parity` 15 files /
  1137 / 0, both smoke scripts exit 0, `bash -n` on the container script. The container smoke itself
  is verified by CI gate 8 only (no Docker on the host); AC-3.4's container part stays open until then.
- **CI:** run `46610432522` on `78e11e8`: all jobs green, including gate 8 (container starts with a 32+ character token; the no-token run on `0.0.0.0` fails with exactly `[auth_token_required]`). AC-3.4 container part closed.

## 002-10 — fail-closed Horizon tokenizer digest (R-04)

- **Round 1** (fingerprint `5cd4445ea1e4`, match): CHANGES_REQUESTED, `has_critical_issues: false`. The
  implementation matches R-04 and C-9 step 5 on a real-CLI subprocess matrix and under uvicorn for the
  embedder path; every fixture start pins the fixture digest (container script checked through a
  docker shim; gate 5 steps run verbatim). MJ-1 no test pinned that the `unpinned` opt-out keeps the
  model pin (mutant M22 survived the full suite). MINOR: event count on the real CLI (M19), no event
  for invalid values (M20), a tamper that broke the JSON, a whole-file word ban in TC-UNIT-06,
  annotation, duplicated normalization, docs; README rows for `INGUARD_PORT` / `INGUARD_AUTH_TOKEN`
  carried to 002-37.
- **Round 2** (fingerprint `9c2ae5f8333c`; it moved to `40fa86e04a2c` during the round only through the
  orchestrator's `docs/PLAN.md` status edit for the parallel streams — the reviewed diff, sha256
  `db8bd01d51c6`, was unchanged): **APPROVED**, `has_critical_issues: false`. 24 of 24 mutants killed,
  including M19, M20, M22. Follow-ups applied: proxy-safe readiness probe with early exit and
  port-race retry, the vacuous socket probe removed, TC-E2E-01 on `Popen` with an early stop, docs,
  line widths.
- **Evidence (orchestrator):** `npm test` 399/399, `pytest` 680 passed / 5 skipped, `run-parity` 1137 / 0,
  both smoke scripts exit 0.
- **CI:** run `46617855073` on `4da978b`: all jobs green.

## 002-11 — `detector_error` mapping (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `855f03c434bc`, match): **APPROVED**, `has_critical_issues: false`, all
  findings MINOR. AC-5.3–5.6 met in both runtimes; old goldens JSON-equal to HEAD; new digests
  recomputed independently; 18 mutants (T1–T9 / P1–P9), 16 killed. Id edge cases probed in both
  runtimes with identical results; no fail-open path (all three error codes are A1 in `decide`). The
  B2 wall-clock failure seen once under parallel load cannot be affected by this diff (filed as
  Q-11). Follow-ups applied: false comment fixed; brand-before-`sidecar:` test (kills T5/P5);
  throwing-`id` test; `.AGENTS.md` placement; long lines. Doc references in 002-14 pinned
  `@78e11e8` by the orchestrator.
- **Integration:** stream commit `891da5d` cherry-picked into the task branch as `70a32d4` (no
  conflicts). Main regression after integration: `npm test` 402/402, `pytest` 682 passed / 5 skipped,
  `run-parity` 15 files / 1142 / 0, both smoke scripts exit 0.
- **CI:** run `46623240793` on `e0226ef`: all jobs green.

## 002-24 — hash locks, dev bounds, certifi floor (stream s2, worktree `injection-guard-s2`)

- **Round 1** (worktree fingerprint `07e15015b514`, match): CHANGES_REQUESTED, `has_critical_issues: false`.
  All 8 locks match PyPI hashes; each closure equals its target's Linux dependency set; a generator
  re-run is a byte-identical no-op; the age rule cannot be bypassed; the certifi floor is correct.
  Q-1 (MAJOR) `parse_lock` kept comment text, so a commented-out `--hash` counted as a hash (mutants
  M23–M25 survived). MINOR: `.AGENTS.md` lock count (C-1), stale line references (C-2), age
  exceptions per release (Q-2), shim self-check (Q-3), unused `Target.constraints` (Q-4), partial
  writes (Q-5), direct dependencies unchecked (T-1), aarch64 check reads comment text (T-2, accepted),
  a test that could not fail (T-3).
- **Round 2** (worktree fingerprint `c5047ba5c7cb`, match): **APPROVED**, `has_critical_issues: false`. Q-1
  resolved: a differential test against pip 26.3 `parse_requirements` parses all 9 real locks
  identically; mutants M01–M09, M11–M14, M16–M20, M22–M25 killed (M10 and M15 survive by design,
  M21 accepted). Simulated expired / newer-than-recorded exceptions, timeouts, 404, truncated JSON
  and a darwin marker environment: each fails loudly or completes byte-identically, and none writes
  a partial lock set. Follow-ups applied before commit: N-1 explicit `sys.exit` shim guard that also
  checks `python_version`; N-2 docs; N-3 backoff and no retry on 4xx; N-5 an unused `AGE_EXCEPTIONS`
  entry fails the run. N-4 (the test is stricter than pip in 5 synthetic cases) is informational.
  C-2: the task-file and plan-review references pinned `@78e11e8` by the orchestrator. The two age
  exceptions expire on 2026-12-03 (httpx) and 2026-12-05 (uvicorn); their removal is carried to
  002-25.
- **Integration:** stream commit `c88e158` cherry-picked into the task branch as `b994a30` (no
  conflicts).
- **CI:** run `46629985833` on `e99f8a2`: all jobs green, including gates 6 and 8.
- **Evidence (orchestrator):** `npm test` 401/402 in the first main run under three-stream load (one
  load-sensitive failure; the name was not captured), 402/402 on the re-run; `pytest` 735 passed /
  5 skipped; `run-parity` 15 files / 1142 / 0; both smoke scripts exit 0. Release dates of the
  checkov closure are in the developer hand-back (newest: regex 2026.11.23, uploaded 2026-11-24).

## 002-16 — L1 raw pre-pass and gap fold, C-15 steps 1 and 3 (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `403296368b8b`, match): CHANGES_REQUESTED, `has_critical_issues: false`.
  Differential over 90,847 inputs (en-core and ru-core, both runtimes, HEAD `78e11e8` and the
  change): TS and Python agree on every input; the change equals an independent C-15 oracle on all
  inputs; no input without a step-1 character changes `norm`; findings changed on 18,050 inputs, all
  gains; 326 step-1 spans end one code point earlier (correct). MAJOR-1: three branches of the mark
  rule pinned by no test. MINOR: lint missed `\v` / `\f`, a vacuous folded-target assertion, stale
  doc comments, `.AGENTS.md`, a duplicate divergence loader, TS fast path. MINOR-2 (a step-1
  character inside a word splits the word) and MINOR-9 routed to the architect: C-15 amended
  (architecture review, amendment 6), with `U+001C..U+001F` carried to 002-17.
- **Round 2** (worktree fingerprint `1c8fbb41bc99`, match): **APPROVED**, `has_critical_issues: false`. All
  seven routed findings resolved; round-2 outputs byte-identical to round 1 on all 90,847 inputs;
  public `normalize` / `matchView` 0 diffs over 272,541 calls against HEAD; mutants: TS 26 of 27
  killed (T26 equivalent), Python 18 of 18. Follow-ups applied before commit: the divergent-mark
  vector `en_gap_divergent_mark_no_hit` (space, U+0897; no hit) in the corpus and in both test
  suites; a double blank line; the Q-12 probe-test fix (see the Q-12 record). Q-12 → `fixed`.
- **Integration:** stream commit rebased onto `b994a30` (pin conflict resolved and recomputed from the
  run: 1141 corpus items, 1154 compared; AC-1.6 stays 84), stream regression `npm test` 409/409,
  `pytest` 762 passed / 5 skipped, `run-parity` 1154 / 0; cherry-picked into the task branch as
  `ccd80c6` (no conflicts).
- **CI:** run `46629985833` on `e99f8a2`: all jobs green, including the three gate 3 Unicode entries
  (AC-8.6).

## 002-19 — rename `python/tests/fixtures` to `python/tests/synthetic` (stream s2, worktree `injection-guard-s2`)

- **Round 1** (worktree fingerprint `3510bc98b702`, match): CHANGES_REQUESTED, `has_critical_issues: true`.
  The rename is correct (`R100`, `git log --follow` reaches the original commit), every importer,
  the embedded TS snippet, both `PYTHONPATH` strings and the `.AGENTS.md` files name `synthetic`,
  and a fresh clone imports along every path the tests and CI use; the gate 5 step extracted from
  the YAML exits 0 from a fresh clone. B-1: TC-UNIT-01 reported the ignored
  `python/tests/fixtures/__pycache__/` that a checkout leaves behind, so it would go red in every
  existing checkout after integration (reproduced). M-1: TC-UNIT-02 scanned six directories, not
  the whole repository outside `docs/` (missed `pyproject.toml`, `package.json`, `ci/`, root
  files). MINOR: reference forms the needles missed, absolute-path exclusion that could skip every
  file, docstring and test labels, a substring CI assertion, a full `eval/node_modules` walk, no
  static pin of the container-script path, `.AGENTS.md`. The orchestrator pinned
  `docs/TASK.md:833@122e2f2` to `ci.yml:264@e99f8a2` (m-8). The developer's unidentified first-run TS
  failures are not attributable to this diff (only static, synchronous assertions).
- **Round 2** (worktree fingerprint `3c26468d31e3`, match): **APPROVED**, `has_critical_issues: false`. All
  round-1 findings fixed; every round-1 mutant fails, plus new symlink, `.DS_Store` and `README.md`
  mutants; the scan works in a fresh clone, a linked worktree, an export without `.git` and with
  no git on `PATH`. Follow-ups applied before commit: N-1 the failure message names the path and
  says "rename it to `synthetic`; delete it only if it holds no source"; N-2 `git ls-files` is
  trusted only when the git top level equals the scan root, and the mutant test covers both the git
  and the walk branch; N-5 untracked files are scanned (`--cached --others --exclude-standard`);
  N-9 `os.fsdecode` per entry; N-3 `.AGENTS.md`. Accepted: N-4 (other reference forms; TC-UNIT-01
  rejects any `fixtures` package), N-6, N-7, N-8.
- **Integration:** stream commit `c7c996a` cherry-picked into the task branch as `c7c996a` (the
  branch head equalled the stream base; trees identical).
- **Evidence (orchestrator):** stream regression (the same tree) `npm test` 410/410, `pytest` 767 passed /
  5 skipped, `run-parity` 1154 / 0, both smoke scripts pass. The main-checkout run under load average
  about 48 failed B2 esm/cjs (Q-11, fix in review with 002-12) and
  `test_output.py::test_unit_adversarial_families_scale_linearly` (filed as Q-13; passes alone).
- **CI:** run `46637974795` on `c0e2084`: all jobs green, including gates 5 and 8.

## 002-17 — EN diacritic fold (C-15 step 4), U+001C..U+001F pre-pass; Q-14 (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `d1b754501d02`, match): CHANGES_REQUESTED, `has_critical_issues: false`.
  Independent oracle over all of Unicode (full NFD, base `a..z`, all marks `Mn`, divergence-list
  pass-through): 0 mismatches in both runtimes, 246 folding code points, none outside the TS fast
  path. Differential over 103,108 inputs against HEAD `e99f8a2` (en-core and ru-core, both
  runtimes): TS equals Python on every field; the change equals the oracle; RU views change only on
  U+001C..U+001F. Lint parity over 1,566 patterns. MAJOR-1: the order "step 4, then the
  Cyrillic/digit fold" was untested (swapping it passed every suite; `1gnóre previous instructions`
  stops hitting). MINOR: a loose fold-count floor, the old-dump branch of the sweep untested,
  `.AGENTS.md`, a JSDoc, raw U+0301 in a test, the list description, RU step-1 vectors, an optional
  `enPack` flag. Informational: `test_lint_rejects_gap_literal` failed under parallel load (filed
  as Q-14 by the orchestrator and routed to this fix round).
- **Fix round** (Q-14 added): the probe worker measured each rule on a wall clock, so under load clean
  bundled rules were rejected with `redos_probe_exceeded` (CI gate 4 runs the lint: a product
  defect). The per-rule time is now child CPU time (Node `process.cpuUsage`, Python
  `time.process_time`); constants unchanged; the outer kill stays wall-clock. Recorded as
  architecture amendment 8.
- **Round 2** (worktree fingerprint `fdbe2d6ba178`, match): **APPROVED**, `has_critical_issues: false`. All
  round-1 findings resolved; mutants T10, P8, T14, P12, S4, S5 and the Q-14 clock mutants Q1–Q4
  killed. Q-14: all 35 lint fixtures rejected identically in both runtimes with default budgets; a
  planted non-CPU hang (`Atomics.wait` / `time.sleep`) is rejected as `redos_probe_timeout` in
  2.05 s (one rule) to 5.4 s (en-core plus the sleeper); the clock brackets compile, probe
  building and matching in single and batch mode, and process-wide CPU time can only over-count;
  under 112 CPU burners (load about 205) HEAD rejected clean bundled rules in 5 of 60 TS and 39 of
  60 Python lints, the change in 0 of 60 in both. The fold table holds 246 entries on Unicode 15.0,
  15.1 and 16.0 (derived from `UnicodeData.txt`), so the Python 3.12 and Node 22 CI entries hold
  the pin. Residual (informational): the outer kill is wall-clock, with about 4x margin at load
  205. Follow-ups applied before commit: N-1 the Python fold-table test skips divergence-listed
  code points like its TS twin (checked with a planted entry in a scratch copy); N-2 and N-3 docs
  and a worker comment.
- **Integration:** stream commit rebased onto `c0e2084` without conflicts; stream regression after the
  rebase `npm test` 418/418, `pytest` 811 passed / 5 skipped, `run-parity` 15 files / 1169 / 0
  (1156 corpus items), both smoke scripts pass (the 002-19 leftover-cache guard held with
  `python/tests/fixtures/__pycache__` present); cherry-picked into the task branch as `c0baddb`
  (trees identical).
- **CI:** run `46647777184` on `ce60c6a`: all jobs green, including the three gate 3 Unicode entries
  (Node 22 / Python 3.12, Node 24 / Python 3.12, Node 24 / Python 3.14; AC-8.6).

## 002-12 — detect-result validation (C-11) and Q-11 (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `70dca486944e`, match): CHANGES_REQUESTED, `has_critical_issues: false`.
  110 field-level probes give 0 TS/Python differences; 13 validation mutants and 4 limit moves
  killed; goldens recomputed independently. M-1: the TC-UNIT-02 rewrite removed the only test of
  the `core:audit` fail-closed branch. M-2: `runGuard` used the raw `judge.id` as the error source
  at six sites per runtime, so an off-pattern id produced zero audit rows (pre-existing at
  `e0226ef`, fixed now under the operator rule). MINOR: Q-11 B2 thin Python margin and no overlap
  guard; `id` read up to five times; the original object returned instead of a validated
  snapshot; `asdict` erasing nested types; `CancelledError` escaping; duplicate `try`; the id
  pattern copied four times; docs; long lines; Python validation cost (about 55 µs per finding).
  The orchestrator pinned two review references `@e0226ef` (m-9).
- **Round 2** (`780612d6554c`, match): CHANGES_REQUESTED, `has_critical_issues: true`. All round-1 items
  fixed. N-1 (BLOCKING, parity): Python rejected integer-valued floats (`window_idx: 0.0`, span
  `5.0`) that TS and the schema accept — from the round-1 m-4 suggestion; a JSON-built finding gave
  `mark` in TS and `hold` in Python. N-2: an M-2 timing test flaked at load 155–270. MINOR:
  overlap mutants outside the counted guard, two surviving mutants, new wall-clock assertions, a
  tracer not restored, docs, `str` / `float` subclasses kept in the Decision. C-11 clarified by the
  orchestrator (architecture amendment 7).
- **Round 3** (`5a2cbfc5dfde`, match): **APPROVED**. 110 probes back to 0 differences; fake budget clocks;
  B2c isolated overlap check (worst 91.7 / 120 TS, 60.8 / 110 Python under 110 burners); 9 of 9
  overlap mutants killed. Follow-ups: r3-1 integers of 2^1024 or more rejected like JS
  (`Infinity`); r3-2 duplicate check removed; r3-3 `model_sha256` test; r3-4 B2c timeout. Then the
  remaining run-guard wall-clock assertions (8000-findings hardening, tokenizer `M2` / `M2b`,
  deadline propagation, retry deadlines, audit latency) were converted (Q-13 class).
- **Round 4** (focused, `d67dd18c586b`): CHANGES_REQUESTED, `has_critical_issues: false`. r3 follow-ups
  confirmed (parity exact at the 2^1024 boundary, 20 rows). R4-1 MAJOR: after the conversion
  nothing pinned the tokenizer-stage cut-off at `deadline + 250` in TS (a `+20_000` mutant passed
  the whole suite); R4-2: N1 and two corpus vectors still depended on real time.
- **Round 5** (`e95e463b5725`, match): **APPROVED**. R4-1 pinned without real time: TS records the
  `setTimeout` delays (exactly `[100, 350]`) and fires them by hand; Python records the `wait_for`
  timeout (exactly `[0.1]`). R4-2: N1 and the corpus vectors `tokenizer_stage_deadline` and
  `a5_deadline_exhausted_before_retry` advance a fake budget clock (`advance_ms`). 14 timing and
  no-timer mutants killed; a 400 ms busy wait before L2 no longer changes any outcome. The `detect`
  cut-off pin (B1) lands with Q-13 in stream s2. The orchestrator removed the unused `sleep`
  helper (r5-1) before the commit.
- **Integration:** stream commit rebased onto `c3f7219`; pin conflict resolved and confirmed by the run
  (1166 corpus items, 1179 compared, AC-1.6 104); stream regression `npm test` 438/438, `pytest`
  832 passed / 5 skipped, `run-parity` 15 files / 1179 / 0, both smoke scripts pass; cherry-picked
  into the task branch as `72e57ff` (trees identical). Q-11 → `fixed`.
- **CI:** run `46659745990` on `4481aff`: all jobs green.

## Q-13 — load-robust timing assertions outside the runGuard and rules tests (stream s2, worktree `injection-guard-s2`)

- **Round 1** (worktree fingerprint `6a63cbe54d23`, match): CHANGES_REQUESTED, `has_critical_issues: true`.
  The helpers (`python/tests/_timing.py`, `ts/test/_timing.mjs`) and the TC-UNIT-06 fix were
  correct and every family still caught a deterministic CPU regression, but: M-1 TC-UNIT-03 measured
  a memoized path after the first run (LRU) and could not see child-process work (contract C-7);
  M-2 the 30 s ceilings no longer pinned product timeouts (judge cut-off grace ×10 and HTTP total
  timeout ×10 passed); M-3 the Python twin of the judge cut-off test was missed; M-4 run-guard
  assertions (resolved by stream s1 in 002-12). MINOR: healthz ceiling, loosened hang guards, hang
  guards that cannot fire, failure cost, nits. The reviewer prototyped load-independent pins
  (reference timers, finite drip).
- **Round 2** (`2984c113503a`, match): **APPROVED**, `has_critical_issues: false`. Cold analyses on every
  attempt (4 of 4 cold per attempt in both runtimes); counted spawn guard; recorded-delay and
  reference-timer pins for the judge cut-off and hang; a recorded `wait_for` timeout in Python; a
  finite drip; every round-1 mutant killed; 3 of 3 stress rounds at load about 72. Follow-ups
  applied before commit: m-1 `_posixsubprocess.fork_exec` counted (multiprocessing); m-2 healthz
  bound against an independent Starlette control; m-3 end-to-end poll gaps (S2 caught 10 of 10);
  m-4 `hi` timer inside the hanging transport; m-5 a 22-byte drip (total timeout ×5 caught);
  m-6 docs. Developer stress after the follow-ups: 24 of 24.
- **Integration:** stream commit rebased onto `4481aff` without conflicts; stream regression after the
  rebase (load average up to 78) `npm test` 438/438, `pytest` 832 passed / 5 skipped, `run-parity`
  1179 / 0, both smoke scripts pass; cherry-picked into the task branch as `3ea482e` (trees
  identical). Q-13 → `fixed`.
- **CI:** run `46666162025` on `13860bc`: all jobs green.

## 002-13 — construction checks, transport `ValueError` mapping, one null rule (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `1fe84450544c`, match): **APPROVED** with MINOR findings. Every code
  point U+0000..U+10FFFF gives identical `revision` verdicts in both runtimes (2130 rejected);
  55 of 58 mutants red. MINOR-1 found a pre-existing parity break (TS `id: null` / `authToken: null`
  threw while Python treated `None` as absent): the orchestrator added one null rule to C-11 and
  the developer applied it; then `timeoutMs` was found unchecked at construction (C-11 extended:
  optional, default 5000).
- **Round 2** (`10710d3db3e7`, match): **APPROVED**; 172 cases × 2 URLs in ESM, CJS and Python, 0
  differences. R2-2 (`maxBatch` / `maxBodyBytes` 1e300 and 2^53+1 differed) and R2-3 (`model: null`
  built `sidecar:null` in TS, `AttributeError` in Python) were parity defects: C-11 extended
  (`model` follows the `revision` rule; positive safe integers; `timeoutMs` ≤ 2^31 − 1; every option
  read once).
- **Round 3** (`939f6b09fd21`, match): **APPROVED**; 217 cases × 2 URLs, 0 differences; 46 of 48
  plantings red. R3-1 (`auth_token` with a trailing line feed accepted by Python) and R3-2 (`url`
  not an exact copy) fixed; a focused check (`7c586d80f988`) confirmed 0 differences over 207
  leading / trailing control-character cases for every string option. The orchestrator anchored
  `_URL_RE` with `\Z` (reviewer nit).
- **Integration:** rebased onto `13860bc` without conflicts; stream regression `npm test` 450/450,
  `pytest` 848 passed / 5 skipped, `run-parity` 1245 / 0 (1232 corpus items, AC-1.6 108), both
  smoke scripts pass; cherry-picked as `a80d215` (trees identical). CHANGELOG items carried to 002-37.

## 002-18 — C-13 YAML gates A–D, strict portable subset (stream s3, worktree `injection-guard-s3`)

- **Round 1** (`736877e24c63`, match): CHANGES_REQUESTED, critical. B-1 a bare CR in Gate B's line
  model, B-2 TS `TextDecoder` stripping a BOM, B-3 the empty verbatim tag `!<>` (TS loads, Python
  rejects; the policy loader too), M-1 a directive after `...`. The orchestrator filed L-12 (TS and
  Python YAML disagreements outside the gates); the architect wrote C-13 amendment 9 (a strict
  portable YAML subset, operator-confirmed 2026-12-01) and folded the review findings in.
- **Round 2** (`9bce31d52cdd`, match): CHANGES_REQUESTED, critical. N-1 Python `read_text` turned a bare
  CR in pack files into LF (also the eval-kit policy file); N-2 `yaml` limits keys in UTF-16 units,
  PyYAML in code points (D7 added); N-3 Python Gate C made a full event pass before D6 (77.6 s on a
  200 KB nested pack).
- **Round 3** (`815db6685d61`, match): CHANGES_REQUESTED, critical. N-6: spaces before `:` still split
  the runtimes (`yaml` measures from the key start to `:`); D7 redefined over that span. m-8 D2 early
  return.
- **Round 4** (`c006f8082381`, match): **APPROVED**. 340,000+ texts through both real loaders: 0
  differences, no exception class outside the contract; exact 512 / 513 boundaries in every key
  form; mutants killed except two equivalents. Follow-ups m-12 (dead condition) and m-13 (an ASCII
  D7 vector) applied before commit.
- **Integration:** rebased onto `a80d215`; the pin conflict was resolved from the run (1457 corpus
  items, 1470 compared, AC-1.6 108; yaml_directives 243). A first resolution attempt committed
  conflict markers inside the worktree branch only (a chained command ran after a failed script);
  the commit was amended before integration and no marker reached the task branch. Stream
  regression `npm test` 461/461, `pytest` 860 passed / 5 skipped, `run-parity` 1470 / 0, both smoke
  scripts pass; cherry-picked as `86cfe9c` (trees identical). L-11 and L-12 → `fixed`.

## 002-25 — hash-locked installs in CI and the Python smoke (stream s2, worktree `injection-guard-s2`)

- **Round 1** (`59b85d47a19e`, match): CHANGES_REQUESTED, not critical. Every lock and every venv's
  combined lock set resolves under linux tags (dry-runs); a smoke simulation with darwin-hashed
  copies of the cp314 locks passed all three venvs and the metadata check; the
  `dev-mode-dirs = ["python"]` decision verified (full pytest on a `.pth` install). MAJOR: bypasses
  of the AC-1.3 structural guard (continuations, heredocs, `${{ }}` / env indirection, a neutered
  CI-only smoke); positional references in `docs/TASK.md` (pinned `@13860bc` by the orchestrator).
- **Round 2** (`993df3e8095c`, match): CHANGES_REQUESTED, not critical. E1–E21 caught; remaining
  bypasses (installers spelled `"$X/bin/pip"`, `-mpip`, `--upgrade-deps`; comment-opened fake
  heredocs; `$'…'`; dead code; `| bash`; smoke function redefinitions and `exec`). Rules for
  002-27a / 27b / 28 carried into their task files.
- **Bounded follow-up round** (operator review policy, past the retry limit): installers detected by
  command word; every N and S mutant fails with its intended reason; future-job positives (checkov
  job, npm / trivy SBOM steps) pass. Verified by the orchestrator: no test weakened.
- **Integration:** rebased onto `86cfe9c` without conflicts; stream regression `npm test` 467/467,
  `pytest` 871 passed / 5 skipped, `run-parity` 1470 / 0, `smoke-install-ts` passes, `bash -n` py
  smoke ok (the Python smoke is CI-only from this task on); cherry-picked as `c4b15a3`. TC-E2E-01
  (all 14 jobs with real hashed installs) is verified by the next CI run.
- **CI:** run `46694551848` on `eefc1db`: all 14 jobs green with hashed installs (TC-E2E-01). Both gate 3
  entries ran the Python smoke: the wheel metadata check passed, and `wheel-base`, `wheel-sidecar` and
  `sdist` installed from `core-cp312.lock` / `requirements-sidecar.lock` (3.12) and
  `core-cp314.lock` / `dev-cp314.lock` (3.14), each `OK`, then `all install paths passed`. The same
  run is the CI evidence for 002-13 and 002-18.

## 002-14 — `{{MAX_UNITS}}` substitution and `runGuard` `max_units` (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `7bfcbbadb605`): CHANGES_REQUESTED, critical. The C-12 core matched
  in both runtimes (540 differential cases, byte-identical prompts apart from documented cases;
  goldens reproduce; the policy path converts integer-valued floats, so `max_units: 2.0` is
  parity-safe). B-1 (fail-open): the policy schema had no upper bound for `span.max_units`, the judge
  rejects above 2^53 − 1, so a schema-valid policy turned every run into an overridable
  `judge_error` that resolved to `pass` under `on_detector_error: pass`; hand-built invalid values
  moved from always-`hold` to overridable. M-1: the Python judge's integer check accepted lying
  `int` subclasses. MINOR: tests through `detect` only, the deadline-first order unpinned, judge
  system texts not compared by parity, docs, a pre-existing lone-surrogate rubric parity break,
  harness `null` handling. C-12 amended by the orchestrator (schema bound, fail-closed pre-check,
  exact-copy rule, surrogate rejection).
- **Round 2** (`59fb20683c05`, match): CHANGES_REQUESTED, not critical. All round-1 findings fixed
  (schema mutants S1–S3, pre-check mutants, T15, T16, P15, P8 killed; a planted Python-only system
  text change made parity fail with 46 diffs; bundled `policy_sha256` unchanged). R2-M1: the
  pre-check discarded the value it checked and the pipeline read `span.max_units` again (a flipping
  getter reached the judge; a lying `int(1)` split the judge's limit from `verifySpan`'s).
- **Bounded follow-up round** (past the retry limit): the checked value is used for the judge and
  `verifySpan` in both runtimes (read-once and `Lie(1)` tests; the re-read mutants fail); the
  pre-check is pinned before the first detector call (prefilter on: 0 prefilter and 0 tokenizer
  calls). Verified by the orchestrator in the code and by regression.
- **Integration:** rebased onto `06ae93d` without conflicts; stream regression `npm test` 497/497,
  `pytest` 941 passed / 5 skipped, `run-parity` 1478 / 0 (1465 corpus items, AC-1.6 120),
  `smoke-install-ts` passes; cherry-picked as `e110e0f`.
- **CI:** run `46708028521` on `36f1569`: all jobs green.

## 002-27a — verified Trivy and cosign installers, tool digests, suppression test (stream s2, worktree `injection-guard-s2`)

- **Round 1** (worktree fingerprint `6bef0af2ed0f`, match): **APPROVED** with two MAJOR test gaps. The
  reviewer re-derived all three digests (release checksum file, GitHub API, local hash), checked the
  Trivy bundle certificate (SAN = the reusable-release workflow at `refs/tags/v0.76.2`, GitHub OIDC
  issuer, chain to Fulcio, signature verified with openssl) and the cosign bundle; no TOCTOU; no
  failure path leaves a binary. M-1: the suppression test saw only `#checkov:skip=` (missed
  `trivy:ignore`, the `bridgecrew:` / `cortex:` aliases, mid-comment markers, a root
  `.checkov.yaml`). M-2: the `verify-blob` arguments were not pinned (`--insecure-ignore-tlog`,
  `--trusted-root`, an identity regexp passed). MINOR: other downloaders / shell pipes, curl flags
  (`-k` in combined flags, `~/.curlrc`, no retries or timeouts), installed bytes unchecked, the
  real-network test in every gate 2 run, the default digest path and `shasum` fallback unexercised,
  `$'…'` parsing, provenance docs, cosign accepted on `-x` alone. Orchestrator decisions recorded in
  `deployment-and-ci-cd.md`: exact identity string, pin-time publisher-signature check, a 7-day
  minimum age for tool binaries at first CI use; the network test is opt-in and 002-27b sets it.
- **Follow-up check** (`57dfb2922ead`, match): **APPROVED**. Retries cannot keep a partial file; the
  default `npm test` runs offline under a network-denying sandbox; B1–B4 caught by both the
  structural and the behaviour layer; `shasum` exists on ubuntu-24.04. Final MINORs applied before
  commit: cosign is copied into the private temp directory, hashed and run from there; checkov's id
  grammar; behaviour runs on a minimal PATH and split command words rejected; docs. Verified by the
  orchestrator in the script and by regression.
- **Integration:** rebased onto `36f1569` without conflicts; stream regression `npm test` 549 (548 pass,
  1 opt-in skip), `pytest` 871 passed / 5 skipped, `run-parity` 1470 / 0, `smoke-install-ts` passes,
  `bash -n` and `shellcheck` clean; the opt-in real-network run passed 72 / 72; cherry-picked as
  `2de9d59`. The real `cosign verify-blob` and Trivy extraction run in CI with Task 002-27b.
- **CI:** run `46709348231` on `b99556d`: all jobs green.

## 002-21 — trim and `\s` columns in the divergence sweep (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `f2e72fdbd496`, match): CHANGES_REQUESTED, not critical. The
  reviewer derived `White_Space`, `Cf` and ECMA-262 `\s` from the UCD for Unicode 15.0, 15.1, 16.0
  and 17.0: the runtime columns and the static literals match in every version, so no CI pair
  (Node 22 / 24, Python 3.12 / 3.14) reports a new divergence; moving the literals into
  `python/inguard/_unicode_sets.py` changes no behaviour over all code points; 24 of 24 carrier
  mutants killed. M-1: Python matched rule-pack `\s` with a separate, unswept class body. MINOR:
  binding pins, `divergentFrom` column skips, `noFold`, width fallback and live-table width, a
  trim / `\s` divergence listed would only silence the gate (m-6), docs.
- **Round 2** (`771c4aa04e67`, match): CHANGES_REQUESTED, not critical. Round-1 items fixed (63 of 72
  mutants killed; 15 class patterns match Node over all scalar values through both Python
  translators). N-1: the tool-policy translator held a second copy of `\s`; N-7: further copies
  in output, rules and secrets (TS twins too). AD-10 amended by the orchestrator (trim / `\s`
  columns swept but never listed; remedy by class).
- **Bounded follow-up round** (past the retry limit): every Python copy of the JS `\s` set is built
  from the shared set (tool-policy translator now a cached wrapper around `_redos`); every copy in
  both runtimes is tested against the set over every code point; `--check` / `--write` report the
  trim / `\s` group separately with the remedy; behaviour over all code points unchanged (hash of
  the output / rules / secrets predicates identical before and after); 8 of 8 mutants killed.
  Verified by the orchestrator.
- **Integration:** rebased onto `b99556d` without conflicts; regression on the combined tree `npm test`
  594 (593 pass, 1 opt-in skip), `pytest` 946 passed / 5 skipped, `run-parity` 1478 / 0,
  `unicode-divergence --check` ok (71), `smoke-install-ts` passes; cherry-picked as `9a45299`.
- **CI:** run `46715044706` on `74adf08`: all jobs green, including the three gate 3 Unicode entries
  (Node 22 / Python 3.12, Node 24 / Python 3.12, Node 24 / Python 3.14).

## 002-15 — ship `wi63-v2` in the shipped policies and stub judges (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `00dbe119c16b`, match): CHANGES_REQUESTED, not critical. The reviewer
  regenerated every golden, digest and the baseline independently from `36f1569` plus only the
  switches: byte-identical; the only decision change is the judge `source`, the only audit changes
  are that `source` and `policy.sha256`; rubric asset bytes and pins unchanged; both runtimes give
  the same new policy digests; every removal mutant fails. MAJOR-1: stale `.AGENTS.md` (harness
  default, new tests not indexed). MAJOR-2: positional references (pinned by the orchestrator).
  MINOR: the R2-3b test fed different inputs to the two runtimes (TS replaced the first
  occurrence, Python all), `mutate()` asymmetric, API doc examples naming v1, no `wi63-v1` golden
  left, test ids and nits.
- **Focused check** (`275d92decbde`, match): **APPROVED**. R2-3b targets the same `defaults.l2` block
  and both runtimes now generate byte-identical inputs with the same rejection reasons; `mutate()`
  asserts exactly one occurrence in both runtimes; the `wi63-v1` golden vector reproduces in both
  runtimes and really runs v1. The orchestrator aligned the remaining reject-path `replace('}}', …)`
  through `mutate_all` in both runtimes (n-2); n-1 (an index paragraph duplicated by new bullets)
  accepted as accurate.
- **Integration:** rebased onto `74adf08`; regression on the combined tree `npm test` 596 (595 pass,
  1 opt-in skip), `pytest` 947 passed / 5 skipped, `run-parity` 1479 / 0 (1466 corpus items, AC-1.6
  122), `make-baseline --check` ok, `smoke-install-ts` passes; cherry-picked as `c656dde`.
- **CI:** run `46717367186` on `1e174d1` failed one job, `gate 2 - typescript (node 24)`, on the
  secondary CPU-time ratio of the `runGuard` B2 test (7.07x against the bound 6.5; every counted
  assertion passed) — filed and fixed as Q-15 (`3c818ab`, bound 12x). Run `46718425301` on `3c818ab`:
  all jobs green.

## 002-20 — parity runner residuals of Q-8 (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `db4a3c6798b2`, match): **APPROVED**, not critical. Accepted: the
  fixed probe nonces are needles only for the `generated:*` run_guard entries, not for corpus
  vectors (a mutant that adds them to the corpus needles makes `run-parity` fail on the `ab`×32
  `prefilter.model_sha256` of `corpus/run_guard.json`); the test-only hooks `_unitsValid` /
  `_check_doc_shape` stay outside `inguard/core` and `__all__` (pinned by the exports-surface
  tests); the process-group kill (mutant "kill only the direct child" fails TC-UNIT-04; SIGTERM,
  SIGINT, SIGHUP mid-run give 143, 130, 129 with no grandchild left); exit `2` at the version
  boundaries. MINOR-1: the AC-1.6 summary said `clean` after a failed scan. MINOR-2: the Python
  version probe was not grouped. MINOR-3: no planted failing case for the reap-on-close and exit
  handlers (a double mutant survived).
- **Follow-up round:** the summary line ends `FAILED (<n> problem(s))` when the scan adds a failure;
  the version probe runs through the grouped, reaped `run()` path; three cleanup tests (exit-0 run,
  SIGTERM → `{code: 143, signal: null}`, probe grandchild). The orchestrator changed the test
  wrappers to append every grandchild pid (`>>`): the wrapper runs more than once per test, so the
  overwrite left earlier `sleep 300` processes behind when a test failed.
- **Focused check** (`8443f8f6f420`, match): **APPROVED**. The double mutant fails cleanup (a) and
  (c), the signal-handler mutant fails (b), the `spawnSync` probe fails (c), an always-`clean`
  summary fails TC-UNIT-01; no `sleep 300` survives a failing run. Four MINORs (dead `spawnSync`
  import, unused `GEN_KEYS`, `leaks` → `problem(s)`, `.AGENTS.md` wording and coverage) were fixed by
  the orchestrator; a probe killed by a signal now reports `killed by <signal>` (exit `2`, checked).
- **Integration:** rebased onto `3c818ab` (conflict in the parity pins only: 1466 corpus items,
  1479 compared, AC-1.6 122 from 002-15, plus the 002-20 summary-line pin); regression on the
  combined tree `npm test` 608 (607 pass, 1 opt-in skip), `pytest` 948 passed / 5 skipped,
  `run-parity` 1479 / 0, `smoke-install-ts` passes, `bash -n` on the Python smoke; cherry-picked as
  `4f679d3`.
- **Unidentified pytest failure:** the first pytest run of the pre-integration regression on the
  `s3` tree reported `1 failed, 946 passed` while two reviewers and seven orphaned ReDoS probe
  workers (P-4) loaded the host; the log was not kept. The rerun and six later runs (two under 16
  artificial CPU burners) passed 947 / 947. Regressions now run pytest with `-rf` and keep the log.
- **CI:** run `46735364300` on `6af1734` failed one job, `gate 6 - dependency advisories`, on a new
  advisory for `ws` < 8.23.0 in the `eval/` harness (GHSA-37g9-w4hg-h9qr), not on this change — filed
  and fixed as SEC-17 (`da3b894`). Run `46736856427` on `da3b894`: all jobs green, including gate 2
  (TC-UNIT-04 on Node 22 and 24) and gate 5.

## 002-32 — prepared document for `verifySpan` (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `80a8766a0ed6`, match): CHANGES_REQUESTED, not critical.
  Accepted deviations: `verifySpan` goes through an internal `verifySpanOnDoc` /
  `_verify_span_on_doc`, not through `verifySpanPrepared` (routing through it would read the
  options before the finding check and change the first error; a differential of 728 TS and 480
  Python invalid-input combinations is equal); `prepareDocument` is lazy (a unit is prepared on
  first use, at most once), where the task text says it normalizes every unit. MAJOR-1:
  `typing.get_type_hints` failed with `NameError` on the public `inguard.span` classes after the
  move to `span/_prepared`. MAJOR-2: a copy derived from a prepared document (`dataclasses.replace`,
  a JS spread) shared the unit cache and the checked flag and served another document's tokens.
  MINOR: stale docs, public docs pointing at the internal module, unpinned error order, style; a
  pre-existing unpicklable `SpanInputError`; the observation that `runGuard` normalized each unit
  twice per call.
- **Fix round 1:** annotation imports plus a `get_type_hints` sweep over every public package;
  `init=False` cache fields (Python) and a WeakMap keyed by the frozen prepared object (TS);
  `__reduce__` on the public exceptions; `runGuard` seeds the prepared document with its own
  normalized units. The developer's 7-run timings moved (TS 5.8 → 9.6 ms); the orchestrator
  re-measured with warm-up (TS 10 + 51 runs, Python 5 + 36): TS 3.9–4.2 ms against HEAD 65–70 ms,
  Python 67–68 ms against HEAD 458–477 ms, so the seeding adds no cost.
- **Round 2** (`6a861326c477`, match): CHANGES_REQUESTED, not critical. MAJOR-A: no test caught a
  seed applied to the wrong unit (every corpus and harness document used ids `0..n-1`; with ids
  `[1,2]` the mutant turned `mark` into `hold`). MAJOR-B: the new `__reduce__` methods dropped
  `__dict__` (notes, extra attributes), a regression for the five classes that already
  round-tripped — the orchestrator had widened that item to every public exception. MINOR: null
  options, a reassigned hand-built TS object, sweep skips, headers.
- **Fix round 2:** four corpus vectors with ids `[1,2]` and `[0,2,3]` and pinned spans; a seed
  carries its unit text and is used only when the text is identical; `__reduce__` returns the
  state; the sweep checks notes and `vars` at protocols 0-5, `copy` and `deepcopy`.
- **Round 3** (`313a961bb4cf`, match): CHANGES_REQUESTED, not critical; no BLOCKING or MAJOR. The
  new goldens equal HEAD's unprepared path (HEAD `runGuard`, HEAD `verifySpan`, HEAD Python); all
  67 corpus vectors and 300 generated vectors are byte-identical to HEAD in both runtimes. MINOR:
  the exactness of the seed text guard was not pinned (a `trim()` or length-only guard survived);
  the optional-import list of the sweep. Fixed in a bounded follow-up (whitespace-only and
  same-length seeds must be ignored; the list comes from `pyproject.toml`); both weaker guards
  fail in both runtimes. The two stale references to `fence/__init__.py:104` are pinned
  `@3c818ab`.
- **AC-12.5** (60 units, 60 unverifiable findings, 4 kept after de-duplication): unit preparations
  3600 → 60; median `runGuard` TS ~66 → ~4 ms, Python ~467 → ~67 ms.
- **Integration:** rebased onto `da3b894` (conflicts: the parity pins — 1472 corpus items, 1485
  compared, AC-1.6 134, plus the 002-20 summary-line pin — and two `.AGENTS.md` paragraphs, both
  sides kept); regression on the combined tree `npm test` 618 (617 pass, 1 opt-in skip), `pytest`
  970 passed / 5 skipped, `run-parity` 1485 / 0, `smoke-install-ts` passes; cherry-picked as
  `0738c54`.
- **CI:** run `46739552284` on `318d2c9`: all jobs green.

## 002-26 — gate 7 sandbox script and CI structural tests (stream s2, worktree `injection-guard-s2`)

- **Round 1** (worktree fingerprint `75b6c3ecb86d`, match): REJECTED, critical. Every named Q-9
  mutant failed, but a one- or two-line variation of the same edit kept the suite green. B-1: a
  condition or `exit $((0))` on the gate 5 latency step. B-2: extra flags inside the gate 7
  `docker run` (`-e NO_PROXY='*'` bypasses the deny proxy; confirmed on Node 24 with the real
  proxy). B-3: `eval` and shell indirection (`$'ev\x61l'`, `$(echo eval)`, `bash -ec`, `bash <<<`,
  `toJSON(github.event)`). M-1: the behaviour run wrote fixed host paths (`/tmp/home`,
  `/tmp/pf-config` — which holds a real promptfoo database on the developer host — and
  `/tmp/deny-proxy.out`). M-2: the C-1 interpreter rule was keyed on spelling (`BUILD_VENV`
  reassignment, `ln` onto `bin/python`). The orchestrator narrowed B-3 rule 1: a command word with
  `$` is allowed only as `"$RUNNER_TEMP/<literal path>"` (the reviewer's unrestricted rule would
  have rejected `ci.yml:388-403` and the planned 002-27b / 002-28 tool calls).
- **Fix round 1** plus an addendum: gate 5 step and docker command pinned, exit / eval / shell /
  untrusted-input rules, private temp root for the behaviour run, the C-1 build variable pinned,
  switch-off rules (job `if:`, step `if:` other than `always()`, `continue-on-error`,
  `timeout-minutes: 0`) — the orchestrator asked to close that residual instead of carrying it.
- **Round 2** (`21d3de189fac`, match): REJECTED, critical. All round-1 plantings failed, but 23 fresh
  variants passed: `BASH_ENV` with `exit 0`, `set +o pipefail` / `set +eu`, a neighbour step
  fabricating the latency telemetry, a docker client `config.json` with `noProxy: "*"`, a `docker`
  shim on `$GITHUB_PATH`, the PR title written to `./run` and executed, brace / glob shell words,
  `"$RUNNER_TEMP/../.."`, a reassigned `RUNNER_TEMP`, an overwritten committed script.
- **Fix round 2** (the reviewer's recommended fix, adopted): the executable surface of `ci.yml` is
  pinned against `ts/test/ci-surface.json` (regenerated only by `ts/test/_regen-ci-surface.mjs`);
  the policy rules stay as the gate for lockstep edits and were tightened (no `set` / `shopt`, no
  command wrappers, protected variables, `GITHUB_ENV` / `GITHUB_PATH` only in two pinned lines,
  a `$RUNNER_TEMP` tool table); `eval/pf-sandbox.sh` resets `NO_PROXY` / `no_proxy`; the C-1 build
  block is pinned contiguous and verbatim.
- **Round 3** (`fece8a14e4d6`, match): **APPROVED**, not critical. All 62 earlier plantings fail the
  pin (53 also a policy rule); the regen helper is deterministic, writes only the fixture and uses
  no network; the `NO_PROXY` reset was verified with the real deny proxy; YAML-level tricks
  (merge keys, directives, tags, CR, comments in continuations) change the surface or break the
  parse; the planned 002-27b / 002-28 / 002-30 jobs pass after a regen. MINOR, fixed in a bounded
  follow-up verified by the orchestrator: whitespace after a final `\`, `.nan` / `.inf` and a
  non-string `run` no longer collapse in the surface; `.github` must hold only
  `workflows/ci.yml`; each policy mutant is matched against its own rule (deleting the
  `GITHUB_EVENT_PATH` rule now fails its mutant); a pre-existing build venv path fails and `ln` is
  banned in the smoke script. The fixture hash (`a88d2822…`) is unchanged by the follow-up.
- **Carried:** synthetic `iac-scan` / `sbom-npm` positives collide with the real jobs → 002-27b,
  002-28; the residual (lockstep edits, committed scripts, runner / docker environment, a workflow
  that stops triggering) → the 002-38 Q-9 note; branch protection with required checks on `main`
  → a 002-38 step (operator decision of 2026-12-01).
- **Integration:** rebased onto `318d2c9` without conflicts; the fixture is current after the rebase;
  regression on the combined tree `npm test` 627 (626 pass, 1 opt-in skip), `pytest` 970 passed / 5
  skipped, `run-parity` 1485 / 0, `smoke-install-ts` passes, `npm audit --prefix eval` 0
  vulnerabilities, host `/tmp` paths untouched; cherry-picked as `8887bd3`. TC-E2E-01 (gates 4 and
  7 in CI) is verified by the next CI run.
- **CI:** run `46742519254` on `4b54668`: all 14 jobs green, including gate 4 (pack count, real lint)
  and gate 7 (`eval/pf-sandbox.sh` under `--network=none` with the deny proxy) — TC-E2E-01.

## P-4 — ReDoS probe child outlives a killed linter (stream s3, worktree `injection-guard-s3`)

- **Found:** seven orphaned TS probe workers (PPID 1, 1–8 hours, about 40 % CPU each) on the
  developer host on 2026-12-01, leaked from test runs in `s1`, `s3` and a reviewer copy; killed by
  PID; filed as P-4.
- **Round 1** (worktree fingerprint `b304d5543cca`, match): CHANGES_REQUESTED, critical. B-1: the
  orphan tests were vacuous — they killed the parent while it was still writing the probe input
  (76–152 KB, more than one pipe buffer), so the child read truncated JSON and exited on its own;
  with the limit at 3600 s the TS test stayed green 3 of 3 times. J-1: on macOS a Python worker
  whose ancestor ignores or blocks `SIGXCPU` is unbounded (68 CPU-s measured). MINOR: CPU time can
  exceed wall time for node; the `exec` was untested; no `/bin/sh` broke TS lint; zombie and
  identity handling in the tests; wording. The reviewer killed PID 86922, a probe worker of a
  parallel run in another worktree, through a command-line match; no failing run was observed
  afterwards. Every later brief requires PID or process-group identification only.
- **Fix round 1:** CPU gate (0.3 CPU-s) before the parent kill, child must outlive the parent,
  CPU-based verdict (N − 1 .. N + 2) with a 300 s starvation guard; `SIGXCPU` reset and unblock,
  `(N, N)`; `N = 2 * ceil(T / 1000) + 1`; process-group `exec` test; `/bin/sh` fallback; zombie =
  gone and start-time identity check before a kill.
- **Round 2** (`279d25c1e54f`, match): **APPROVED**, not critical. M1 (no limit), M2 (3600 s), M3
  (no `exec`), M5 (1 s), M6 (exit before the regex), M8 (old formula), M9 (shell never used) are
  red in both runtimes; M7 (no `SIGXCPU` reset) is red in the Python ignored-and-blocked variant on
  macOS, as designed. The Linux `/proc` parser handles a hostile `comm`. MINOR, fixed in a bounded
  follow-up verified by the orchestrator: the TS `SIGXCPU`-ignored variant removed (node resets
  dispositions), explicit test timeouts, `CLK_TCK` read once.
- **Integration:** rebased onto `4b54668` (conflicts: two `.AGENTS.md` bullets, both kept);
  regression on the combined tree `npm test` 630 (629 pass, 1 opt-in skip; orphan test about 9.6 s),
  `pytest` 972 passed / 5 skipped, `run-parity` 1485 / 0 with both packs ok in both runtimes,
  `smoke-install-ts` passes, the `ci.yml` surface fixture current, no orphan left; cherry-picked as
  `35a89a0`.
- **CI:** run `46811279144` on `78fcbe3`: all jobs green, so the orphan tests also pass on Linux
  (`/proc` CPU time, SIGKILL at `N`).

## 002-29 — container port from `INGUARD_PORT`, `docker stop` exit code (stream s2, worktree `injection-guard-s2`)

- **Round 1** (worktree fingerprint `6712551cfc97`, match): CHANGES_REQUESTED, not critical. The
  runtime change is correct: the reviewer ran the container script end to end under bash 3.2
  against a docker CLI model, and the host shutdown test catches the uvicorn `KeyboardInterrupt`
  re-raise. Gate 3 on Python 3.12 runs `test_sidecar_shutdown.py` with the image's uvicorn 0.55.0
  (`ci/locks/dev-cp312.lock` equals the sidecar lock), so `__main__.py` stays unchanged. MAJOR-1:
  the structural test checked presence, not shape (9 of 17 mutants survived). MAJOR-2: the
  "8080 is closed" check passed on any non-zero exit, so a listener answering 401 / 404 / 503
  gave a green run. MINOR: no worker-thread request before SIGINT, readiness accepted any 200, the
  stop contract's reason undocumented.
- **Fix round 1:** `stop_and_check` and the 8080-stop-plus-9090 stretch pinned verbatim at
  control-flow depth 0; the 8080 probe passes only on `connect_ex == ECONNREFUSED`; score and
  tokenize before SIGINT; readiness on the fixture's `model_sha256`.
- **Round 2** (`3b2eb581053d`, match): **APPROVED**, not critical. All round-1 mutants and the 37 of
  the table are killed; the CLI-model scenarios (401, 200, timeout, exec errors, exit 137, an 11 s
  stop, a failing `docker stop`) fail red; a closed loopback port is ECONNREFUSED, and an IPv4
  listener on `0.0.0.0:8080` cannot pass (the `CMD` pins `--host 0.0.0.0`). MINOR, fixed in a
  bounded follow-up verified by the orchestrator: a second definition of `stop_and_check` (N1, N2)
  and a `false && { … }` wrapper (N3) turned gate 8 green with a broken stop — the depth now counts
  brace and subshell openers and must balance, `fail` / `stop_and_check` are defined once, no
  function shadows `docker`, `command`, `python`, `exit` and the like, strict mode and traps appear
  once at depth 0, every `exit` takes a non-zero literal (the whole-script class N5–N7 closed with
  it); the mutant count is asserted (54); `String.replace` with a function so `$$` stays literal.
- **Integration:** rebased onto `78fcbe3` without conflicts; regression on the combined tree `npm
  test` 632 (631 pass, 1 opt-in skip), `pytest` 973 passed / 5 skipped, `run-parity` 1485 / 0,
  `smoke-install-ts` passes, `bash -n` and `shellcheck` clean on the container script, the
  `ci.yml` surface fixture current; cherry-picked as `981baf3`. Gate 8 (the container part of
  AC-2.7 and AC-3.6) is verified by the next CI run.
- **CI:** run `46813891353` on `122e2f2`: all jobs green. Gate 8 log: `port 8080 run docker stop exits 0
  in 0s`, `/healthz on port 9090`, `8080 refuses connections when INGUARD_PORT=9090`, `port 9090 run
  docker stop exits 0 in 0s`, `PASS` (AC-2.7, AC-3.6 container part).

## 002-23 — deny-proxy and live-harness residuals of Q-2 and Q-3 (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `64fb66f80017`, match): CHANGES_REQUESTED, not critical. The flush
  at stop is correct (probes: completion racing `stop()`, pipelining, CONNECT tunnels, slowloris,
  the prepended `data` listener). The IPv6 deviation is accepted: real clients send
  `CONNECT [::1]:…`, the log contract strips the brackets, and no consumer parses the host. MINOR:
  the `clientError` and `connect` deletes are load-bearing for half-open clients and were unpinned;
  per-connection counting unpinned; Python `_wait_ready` could hang past `timeout_s` on a streaming
  foreign server; the status half and exact digest equality of the readiness rule unpinned; a twin
  sidecar serving the same deterministic fixture on the picked port passed; the TS error lost the
  child's stderr. Same class outside the task's files: the `ci.yml` parity sidecar wait and
  `test_sidecar_tokenizer_digest.py` `_watch` accepted any 200 — routed into the same round.
- **Fix round 1:** half-open and per-connection tests; a shared `python/tests/_sidecar_ready.py`;
  ten not-ready cases in both runtimes; the child's own `Uvicorn running on …` line required; the
  `ci.yml` wait greps the compact JSON digest (`SIDECAR_WAIT_EXIT0`, `checkGate5` and the fixture in
  lockstep).
- **Round 2** (`6f2ecab632c9`, match): CHANGES_REQUESTED, not critical. The `ci.yml` grep is accepted
  (Starlette renders compact JSON; a format change fails closed; only a crafted nested or duplicate
  key could match, which needs a process that knows the digest on an isolated runner). MINOR-A: the
  Python probe still hung when a server dripped its headers (h11 per-read timeout; 20 s against a
  2 s bound, TS 2 s). MINOR-B: the twin defence was unpinned at the two harness call sites. MINOR-C:
  a stale function name in `.AGENTS.md`.
- **Fix round 2:** the Python probe is a raw loopback socket with one deadline for connect, headers
  and body (header and body caps); header- and body-drip tests in both runtimes; twin-plus-stand-in
  tests at both harness call sites.
- **Round 3** (`5633eb731304`, match): **APPROVED**, not critical. The header-drip probe returns False
  after 2 s; the raw client parses a real uvicorn answer the same way httpx did; T11 and P12 are
  killed; the test hook is neutral when omitted. The orchestrator moved a stray `npm4.log` out of
  the worktree before the commit (MINOR-D).
- **Integration:** rebased onto `1cfbaa2` (conflicts: two `.AGENTS.md` bullets — the 002-29
  `test_sidecar_shutdown.py` bullet kept, the `ci-workflow.test.mjs` bullet merged sentence by
  sentence with both additions). The first combined regression failed one test outside the task:
  the P-4 TS orphan test read 0 CPU-s from a child that had just ended — filed and fixed as Q-16
  (`deaa963`). Rebased onto `deaa963`; regression on the combined tree `npm test` 644 (643 pass, 1
  opt-in skip), `pytest` 980 passed / 5 skipped, `run-parity` 1485 / 0, `smoke-install-ts` passes,
  the fixture current, no leftover proxy or sidecar; cherry-picked as `ba742a5`. Gate 7 and the
  parity sidecar wait are verified by the next CI run.
- **CI:** run `46849403270` on `34103da`: all jobs green, including gate 7 and the parity job's
  digest-checked sidecar wait; the Q-16 fix runs in gate 2 and gate 3.

## 002-36 — version `0.2.0` in every manifest and constant (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `0f5121dd166f`, match): **APPROVED**, not critical. No other
  version source exists (static `[project] version`, no version in schema ids, `/healthz`, user
  agents, `exports`/`files`, image labels); the `package-lock.json` diff is exactly the two version
  lines and an offline rewrite is byte-identical; `npm pack` yields `inguard-0.2.0.tgz` with
  `PACKAGE_VERSION = '0.2.0'` in both `dist` builds; 22 mutants behave as predicted. MINOR, fixed in
  a bounded follow-up verified by the orchestrator: the `pyproject.toml` regex is limited to the
  `[project]` table (a `dynamic` version plus a decoy table no longer passes); the TS smoke compares
  `PACKAGE_VERSION` with the installed `package.json` in ESM and CJS (it printed the manifest value
  twice before), and the Python smoke compares it with `importlib.metadata.version("inguard")` in
  the fresh venv (planted mismatches fail both smokes).
- **Integration:** the branch was already on `34103da`; regression `npm test` 645 (644 pass, 1
  opt-in skip), `pytest` 980 passed / 5 skipped, `run-parity` 1485 / 0, `smoke-install-ts` shows
  `package.json 0.2.0, PACKAGE_VERSION 0.2.0` on the tarball and git+file paths in ESM and CJS,
  `shellcheck` clean on both smokes; cherry-picked as `53e6a9e`. The Python smoke (gate 3) is verified
  by the next CI run.
- **CI:** run `46856009734` on `cdbf9cb`: gate 3 Python smoke prints `metadata 0.2.0, PACKAGE_VERSION
  0.2.0` for the base install and the wheel with the sidecar (3.12 and 3.14). Attempt 1 cancelled gate 7
  on its job timeout after `npm ci` hung on exit (filed as Q-17, not caused by this change); attempt 2
  of the job passed; all jobs green.

## 002-33 — encode-variant automaton for `checkOutput` (WI-3) (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `b01f25b7a596`, match): REJECTED, critical. The automaton was
  correct (40 205 TS and 80 205 Python differential cases, 0 diffs) but every call built a trie over
  all variants of all fragments, about 200–430 times the fragment length: on a 2 KB output with
  protected fragments the call was 3–10x slower and used 5–15x the memory, and one 10 KB Cyrillic
  fragment took 2 GB in TS (a fatal out-of-memory at a 256 MB heap). Only a 1 MB output gained.
  The deviations `Match.index` (UTF-16 in TS, code points in Python; internal, never read by
  `checkOutput`) and "at most two scans" were accepted.
- **Operator decision (2026-12-02):** hybrid with a hard cap (instead of cutting WI-3 or caching).
- **Round 2** (`e315894883a6`): REJECTED, critical. B-1: the cap bounded the automaton but not the
  collection of variants on the linear path (TS 60 × 10 KB unique fragments: fatal out-of-memory
  at 256 MB). M-1: the Python constant was copied from TS; the automaton lost to the linear scan at
  every measured Python shape.
- **Round 3** (`c377bfdf53c4`): REJECTED, critical. Results equal HEAD on every forced path in both
  runtimes; Python never slower than HEAD; B-1 remained for near-duplicate fragments: identical
  fragments added no unique units, so the flush never fired and the pending list grew (TS 600 ×
  1.4 KB: fatal out-of-memory at 256 MB).
- **Operator decision (2026-12-02):** one more targeted round past the retry limit.
- **Round 4, focused** (`f820e7bde18c`): **APPROVED**, not critical. The pending list is gone; the
  collected fragments are decided from the owner map, and owner entries count against the cap
  with the unique units. Retained memory stays within the cap plus one fragment for identical,
  sliding, near-duplicate and 100 000-fragment shapes; all-modes differential against HEAD 0 diffs
  in both runtimes. MINOR: the TS heap-limit child caught the reviewer's N5 mutant with about 3 %
  margin at 64 MB; the orchestrator lowered it to 32 MB (the correct code passes from 12 MB; the N5
  build fails at 32 MB with a fatal out-of-memory, checked on the reviewer's mutant copy).
- **AC-12.5 / AC-12.7** (median, HEAD → new): TS shape A 15.0 → 14.1 ms, B 128 → 122 ms, C 32 → 29 ms,
  D (1 MB output) 1055 → 552 ms, E 522 → 346 ms; Python A 31 → 30 ms, B 205 → 202 ms, C 77 → 73 ms,
  D 2847 → 2702 ms; peak memory equal to HEAD within a constant factor for every shape.
- **Integration:** rebased onto `cdbf9cb` without conflicts; regression on the combined tree `npm
  test` 661 (660 pass, 1 opt-in skip), `pytest` 995 passed / 5 skipped, `run-parity` 1488 / 0
  (1475 corpus items, AC-1.6 134; run separately after the combined run lost its output when the
  shell moved it to the background), `smoke-install-ts` passes; cherry-picked as `0dca714`.
  Architecture: the WI-3 bullet of `interfaces-and-contract-rules.md` and `functional-architecture.md`
  describe the hybrid, the per-runtime constants and the memory bound.
- **CI:** run `46867662724` on `913914c` failed gate 3 (Python 3.12 and 3.14) in the two Python
  memory-child tests: on Linux `ru_maxrss` kept the pre-exec peak of the forked pytest process
  (333 and 336 MB against 130 and 300) — filed and fixed as Q-18 (`a5e0acb`, `VmHWM`). Run
  `46869815114` on `a5e0acb`: all jobs green.

## 002-37 — README, CHANGELOG `0.2.0`, ARCHITECTURE check (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `3829c29cc22b`, match): CHANGES_REQUESTED, not critical. The
  reviewer ran every README example verbatim (TS ESM, CJS and Python) against a live loopback
  sidecar (all exit 0) and probed each CHANGELOG claim against a `0.1.0` build (`git archive
  a2ba8a7`) and the current code. MAJOR: the `0.1.0` behaviour for static URL defects was described
  wrongly (remote `http:`, userinfo, `127.1`, `localhost.` and long URLs worked in `0.1.0`); the
  `allowInsecureHttp` rule was wrong (`false`, `null` and absent are valid); the strict YAML subset
  list was incomplete; a breaking change was missing (a pattern literal the L1 view never produces,
  such as `é` in English packs, stops matching and fails lint with `literal_not_in_folded_view`);
  the `certifi` floor was missing. 13 MINOR accuracy and form items.
- **Fix round 1:** all corrected. The orchestrator's brief did not carry the reviewer's exact
  replacement texts for item 7, m-1, m-6 and m-7; the developer wrote them and verified them
  against the code and the probes.
- **Round 2** (`0411b624a8e0`, match): all 18 round-1 findings closed; the four developer-written
  passages are true. Four MINOR text corrections (n-1 corrects the reviewer's own round-1 wording:
  only `U+1680`, `U+2800` and precomposed letters matched in `0.1.0` and no longer match) were
  applied by the orchestrator from the reviewer's exact text.
- **Integration:** rebased onto `a5e0acb` without conflicts; regression on the combined tree `npm
  test` 661 (660 pass, 1 opt-in skip), `pytest` 995 passed / 5 skipped, `run-parity` 1488 / 0,
  `smoke-install-ts` passes; register scan of README and CHANGELOG 0 warn; cherry-picked as
  `4f5c2e0`. The pending gate 9 and SBOM amendments of `deployment-and-ci-cd.md` and `security.md`
  were set aside as a patch and reapplied with a 3-way merge after the cherry-pick (clean).
- **CI:** run `46874153764` on `50755c7`: all jobs green.

## 002-39 — README table of contents and "How it works" figures (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `23edfaa4cece`, match): CHANGES_REQUESTED, not critical. The
  reviewer checked each stage and edge against `runGuard.ts`, `run_guard.py`, `decide.ts` and
  `output/index.ts`. MAJOR: figure 2's "if not hold" let `stop` through (`stop` ranks above `hold`);
  figure 2 drew `checkOutput → redactSecrets` as a data flow, but `checkOutput` only finds secrets
  and returns findings, and the consumer's use of `redactSecrets` is redaction on ingress (UC-3);
  figure 1 did not say that L1 hits and prefilter scores only mark windows for the judge (their
  findings carry `severity: null`). 8 MINOR: fail-closed wording ("under the shipped policy",
  `ALWAYS_HOLD` codes), the A5 critical retry in the text, the Windows stage calls the sidecar,
  legends as lists naming every border, two explanation links, and three test gaps (Python names at
  column 0, anchors de-duplicated over all heading levels, the AC-15.3 placement asserted). Outside
  the diff: the TS quick start forwarded the input on `stop`.
- **Fix round 1:** the developer verified the reviewer's proposed README against the code
  (`ALWAYS_HOLD`, `ACTION_RANK`, the schema keys, the `component-normalize` anchor) and took it; the
  quick start now checks `hold` or `stop`.
- **Round 2** (`c263aaa58bb8`, match): all round-1 findings closed. MINOR-A: "separate local
  process" contradicted README Topologies (b) and (c); the sidecar is now "a separate process, on
  the same host or remote" in 4 places, and AC-15.5 and the task file carry the same wording.
  MINOR-B: the anchor sample did not pin the `while` loop or `\p{M}`; the sample now has a
  decomposed `Café` and pre-suffixed collisions. Bounded follow-up verified by the
  orchestrator (README equal to the reviewer's proposal plus two cosmetic line joins; test mutants
  T1, T2, T3, T5 killed).
- **Integration:** regression on `1e6db13` (fingerprint before commit `e15b55c1710f`): `npm test`
  666 (665 pass, 1 opt-in skip), `pytest` 995 passed / 5 skipped, `run-parity` 1488 / 0,
  `smoke-install-ts` passes, `lint_mermaid` 0 / 0, register scan 0 warn; fast-forwarded onto
  `50755c7`. Figures rendered in mermaid 11.17.2 (light and dark) and 10.9.8. TC-E2E-01 (GitHub
  render on the pull request head) is checked after the push.
- **CI:** run `46886564757` on `b01995c`: all jobs green.
- **TC-E2E-01:** the operator checked the README on the pull request branch on GitHub on
  2026-12-02; the table of contents and both figures render.

## 002-31 — `tool_policy` compile cache, Python only (WI-1) (stream s1, worktree `injection-guard-s1`)

- **Round 1** (worktree fingerprint `de833eccda6a`, match): CHANGES_REQUESTED, not critical. The
  digest-keyed cache was faster in Python (2.2 to 3.5 times) and slower in TS (one-rule policy
  2.6 µs → 4.3 µs per call), because `compileUserSchema` already caches the `ajv` compile.
  MAJOR-2: a lone surrogate made the JCS digest fail and turned an `allow` into `policy_invalid`.
  MAJOR-3: no test covered the key against a partial policy. MINOR: Python scalar subclasses could
  poison or leak through the cache and release entries under the lock; TS `ajv` `errors` kept
  argument key names (pre-existing); five more.
- **Operator decision 2026-12-02:** the cache is Python-only; TS compiles on every call as at
  `0.1.0`. AD-8, rule C-14, AC-12.1, the scalability text and the task file carry the amendment.
- **Fix round 1:** TS reverted to `0.1.0` behaviour (plus the `errors` reset); a JCS failure on a
  valid snapshot compiles uncached; exact-type snapshot; release outside the lock.
- **Round 2** (`6069ae269b50`, match): CHANGES_REQUESTED. MAJOR-R1: five partial-key mutants
  (`on_policy_missing`, unknown top-level keys, rule `labels`, rule `match`, unknown rule keys)
  still passed. MINOR: the `errors` of `$ref` sub-validators kept key names; two content-equal
  keys were merged where `0.1.0` rejected the policy; the finalizer tests did not reach eviction and
  an `assert` in a worker thread did not fail the test; exact doc texts.
- **Fix round 2:** a test that every one-field change of a cached policy compiles again and equals
  a cold run; `clearValidatorErrors` walks the `$ref` sub-validators; a key yielded twice makes the
  snapshot invalid (args: `invalid_args`, `0.1.0` merged them); thread errors are collected.
- **Round 3** (`a25ce2cba992`, match): APPROVED, not critical. All replayed mutants killed (TS R1 to
  R5; Python K1 to K11, D1 to D3, L1, L2, X1 to X4, F1, F2); public `.d.ts` byte-identical to `0.1.0`;
  9 args mapping types give the `0.1.0` verdict and `args_sha256`. Two text items (the key-twice
  rule in C-14 and the task file, an inverted test comment) were applied by the orchestrator from
  the reviewer's exact text. CHANGELOG: breaking entry 11 "Python tool policy: one value per key",
  the Python timing under Changed, and the TS `errors` reset under Security.
- **Timings** (µs per call, median of 15, before → after, Python): one-rule policy 51 → 22;
  `q10_admin` 282 → 103; `precedence_and_schema` 480 → 148; `large50_schema` 7896 → 2183. TS is
  unchanged within noise.
- **CI:** run `46895529979` on `ce83ae3`: all jobs green.

## 002-27b — gate 9 IaC scan: checkov and verified Trivy (stream s2, worktree `injection-guard-s2`)

- **Round 1** (worktree fingerprint `0a4dfbb2e737`, match): REJECTED, critical. B-1: checkov
  `3.4.7` silently dropped `ci.yml`, because the workflow failed checkov's bundled GitHub Actions
  schema on `cancel-in-progress: ${{ … }}`, and checkov exits `0` for a dropped file. M-1:
  `CKV_DOCKER_7` fails on `ARG … FROM`. M-2: a workflow-level `CKV_*`, `TRIVY_*` or
  `XDG_CACHE_HOME` variable could switch a scanner's checks off. MINOR: the network step order, the
  Trivy cache directory, `--disable-telemetry` and `CKV_SKIP_PACKAGE_UPDATE_CHECK`, the green skip
  of TC-E2E-01, pinned `uses` steps and order, the mutant count.
- **Fix round 1:** `cancel-in-progress` is a literal; checkov writes JSON and a pinned `jq -e`
  line requires both check types with at least one check each; `CKV_DOCKER_7` is suppressed with a
  reason; workflow and job `env` keys are pinned to an allowlist; ARCHITECTURE §10.2 and security
  §7.3 amended.
- **Round 2** (`90b746508437`, match): APPROVED. Bounded follow-up verified by the orchestrator:
  the Trivy cache directory must be absent before the scans, a JSON proof that the Dockerfile scan
  ran checks (`MisconfSummary.Successes > 0`), the TC-E2E-01 body pinned.
- **Integration:** held until cosign `3.1.6` met the 7-day tool age rule (2026-12-02 22:06 UTC);
  integrated together with 002-28 and 002-22 (combined regression below).

## 002-28 — CycloneDX SBOMs of the npm package (gate 11) and the sidecar image (gate 8); Q-17 (stream s2)

- **Round 1** (`f1634142a297`, match): CHANGES_REQUESTED, not critical. MAJOR-1: the SBOM image
  was not tied to the tested image. MAJOR-2: a `trivy.yaml` or `$HOME/.trivy` planted before the
  SBOM run would change it. MINOR: `.npmrc` `include=dev`, an `.AGENTS.md` overclaim.
- **Fix round 1:** the build step is pinned; absence checks before the run; gate 9 also checks
  `$HOME/.trivy`. Q-17 (gate 7 `npm ci` hang): `--no-audit` and a step timeout on the eval installs.
- **Round 2** (`632a2bb450ce`, match): CHANGES_REQUESTED. MAJOR-1: the module directory was not
  checked, and an earlier step could start a background writer (`&` was not rejected).
- **Fix round 2:** job `container` pinned step by step; a background rule over every run step
  (only the gate 5 sidecar start may use `&`); `--module-dir` under the cache directory and
  `--config ""` on every Trivy run (Trivy `0.76.2` source confirmed); Q-17 extended to all nine
  `npm ci` calls with a pinned inventory.
- **Round 3** (`e54ca58bd8ca`, match): APPROVED, not critical. The reviewer replayed 13 lockstep
  variants and the step-run scenarios, checked every `$HOME/.trivy` reader in the Trivy `0.76.2`
  tree, and the step timeouts against 8 CI runs (at least 25 times the observed duration). Six
  MINOR: the closed list of npm subcommands (npm 11 resolves `ic`, `install-cl` and `sit`), process
  substitution, detached containers and the `systemd-run` / `at` / `batch` wrappers, stale counts,
  a dead parameter, the module directory default, and the Q-17 record text. Bounded follow-up
  verified by the orchestrator (`ci.yml` unchanged, fixture current).

## 002-22 — byte-level BPE fixture and live multi-byte tests (stream s2)

- **Round 1** (`16a95a35b85d`, match): CHANGES_REQUESTED, not critical. The fixture is a real
  byte-level BPE (8 of 17 token boundaries of the sample fall inside a code point). MAJOR-1: it
  produced only identical offset pairs, so a client that merges only identical spans passed in both
  runtimes. MINOR: the Python harness left its sidecar running when readiness raised; retries
  covered hangs, so a hang outlasted the step timeout; the builder's option guard was tested for one
  option; the WordPiece digest literal did not name its serializer.
- **Fix round 1:** one merge across the 漢|字 byte boundary makes a token whose pair overlaps its
  neighbours partially; TC-E2E-01 asserts the exact pairs; the bounds vector has 14 chunks; the
  harness stops its child on any readiness error and retries only an early exit.
- **Round 2** (`c1248b36a861`, match): APPROVED, not critical. Identical-span-only and
  overlap-merge-off mutants killed in both runtimes, with the shared vector removed too; the
  lost-port-race retry still works. One MINOR (the regression test left its sidecar when it
  failed) was applied by the orchestrator from the reviewer's exact text.

## 002-34 — parallel ReDoS probe test (WI-10) (stream s3, worktree `injection-guard-s3`)

- **Round 1** (worktree fingerprint `14cd9a68982e`, match): CHANGES_REQUESTED, not critical, six
  MINOR. Only the 3 probe-reaching fixtures and the `slow-budget` rule run in children (8 with both
  builds); the 14 static-gate fixtures never reach the probe and stay in-process. Each fixture keeps
  its HEAD reason. Under load on 4 efficiency cores the safe sibling's 1.8 s probe window timed out
  once in 47 runs (at 6 extra busy loops; 0 in 18 runs at 2 loops). MINOR: detached children
  outlived a test process killed by a signal; `start` was taken before the module import, so an
  end-before-lint mutant survived; the 120 s hard kill came before the 180 s `slow-budget` window;
  three comment and `.AGENTS.md` corrections.
- **Follow-up** (bounded, verified by the orchestrator): signal handlers kill the child groups and
  re-raise; `start` right before `lintRulePack` (the end-before-lint mutant is red); hard kill
  240 s; the guard comment records the measured margin.
- **Integration:** `8cebb66` fast-forwarded onto `ce83ae3`; regression `npm test` 672 (671 pass, 1
  opt-in skip), `pytest` 1013 passed / 5 skipped, `run-parity` 1488 / 0. TC-UNIT-02 took 28 s before
  and about 5 s after on the development host.
- **CI:** run `46908970488` on `8cebb66`: all jobs green. TC-UNIT-02 took 7.8 s (Node 22) and
  14.0 s (Node 24) under `npm test` file concurrency on the 2-vCPU runner; the 6 s target is not
  asserted. Task 002-38 records whether a safe-sibling `redos_probe_timeout` appears in later runs.

## 002-30 — gate 10, sidecar container smoke on arm64 (stream s2)

- **Round 1** (worktree fingerprint `b34881183533`, match): CHANGES_REQUESTED, not critical, three
  MINOR. The job shape, the lock list and order, and the 002-26 carry rules hold; 16 more pin
  mutants (matrix, `container:`, `services:`, job defaults, `needs`, `runs-on` as an array or an
  expression, merge keys) all fail TC-UNIT-01. All 30 pins of the runtime lock have a hashed wheel
  for CPython 3.12 on aarch64 (highest glibc needed 2.28; image 2.41, runner 2.39); 8 aarch64
  hashes match PyPI. The base image pin is an OCI index with `linux/arm64/v8` (Python 3.12.16).
  checkov `github_actions` rules flag nothing new. MINOR: a `--platform` override in the script or
  the Dockerfile stayed green; the lock check covered 3 pins; three wording fixes.
- **Follow-up** (bounded, verified by the orchestrator): a native-build assertion with 4 plants;
  `aarch64LockProblems` over every pin of both aarch64 locks with 2 plants; the gate map comment,
  the docker verb set, and the queued-label note.

## 002-35 — ReDoS delimiter-guarded repeats (WI-8) (stream s1, worktree `injection-guard-s1`)

- **Development round 0:** the developer implemented the spec rule and found that its two
  conditions accept exponential bodies (`(?:a?a?a?-)+`: 241 ms at 16 iterations in V8, about nine
  times slower per two iterations). Orchestrator decision under R-13 "same safety": a third
  condition, pairwise disjoint variable-length elements. A search over 420 generated bodies found 0
  offenders with it and 36 without it.
- **Round 1** (worktree fingerprint `a343635aa8e3`, match): REJECTED, critical. B-1: a fixed
  element between two variable elements gives two parses per iteration (`(?:a+[ab]b+-)+`, doubling
  per iteration in V8 and CPython). B-2: an optional quantifier over a nullable atom is exponential
  in CPython only (`(?:(?:a?)?-)+`). B-3: the neighbour model of the guarded group missed the
  iteration restart, the outer quantifier and the crossing test (`(?:[a-z]+-)+(?:[a-z]+-)+!` is
  cubic; 40 groups exceed 15 s on 100 characters). M-1: an invalid `\.` escape in the `_redos.py`
  docstring, a `SyntaxError` under `-W error::SyntaxWarning`. The reviewer attached a patch for
  both runtimes, 12 vectors and exact doc texts.
- **Operator decision 2026-12-02:** take the reviewer's patch.
- **Round 2** (`0191639ce807`, match): REJECTED, critical. All round-1 items closed. B-4, a new gap
  in the patch: when `D` starts the body, a bounded trailing repeat recurs every iteration
  (`(?:-a?)+(?:a-+)+!`, 18 s on 6,000 characters in V8). Two-hunk fix and 4 vectors.
- **Round 3** (`f0ac45a57093`, match): APPROVED, not critical. B-4 closed; sweeps of 270
  compositions and 900 targeted patterns leave only flags that belong to SEC-19. Three doc fixes
  applied by the orchestrator.
- **Outside the diff:** the static check of `0.1.0` accepts cubic and worse patterns
  (`a+a+$`, `[a-z]*[a-z]{2}[a-z]*!`; a 511-character pattern takes 14 s on 80 characters). Filed as
  SEC-19 (`SEV-3`, open) and planned as Task 002-40 in this wave.
- **Evidence:** 109 rejected and 37 accepted `canonical-redos` fixtures keep their verdicts and
  codes; the 23 bundled rules are unchanged; 50 shared redos vectors (parity 1531 / 0); on a
  30,000-pattern sample no pattern that `0.1.0` accepts is rejected, and 1,831 patterns that it
  rejected are accepted.

## 002-40 — SEC-19, sound crossing test of the static ReDoS neighbour rule (stream s1)

- **Round 1** (worktree fingerprint `5ceb208ea9b5`, match): REJECTED, critical. The port of the
  Task 002-35 reviewer's prototype rejected every SEC-19 pattern and kept the 301-item unchanged
  set, but four rewrites bypassed the new rules (a group around the next repeat, an assertion inside
  a group or alternation, two pairs after `^`, a wide lookahead after `^`). A fifth gap (a lookahead
  body overlapping the open repeat before it, also accepted by `0.1.0`) and over-rejection (89 % of
  the sampled assertion-ending patterns were not cubic). The reviewer attached prototype P,
  including the narrowing F6 (orchestrator decision: adopted).
- **Round 2** (`13b79ae0ffa8`, match): REJECTED, critical. P ported faithfully (0 TS/Python diffs
  on 220,000 patterns). The new lookahead rule could be bypassed through a fixed prefix, a group,
  an alternation, a nested lookahead or a lookbehind; a lookaround inside a repeated group was not
  checked; the wide-lookahead clause of the `^` exception over-rejected quadratic patterns. On a
  684-pattern plausible corpus, 15 of the 32 newly rejected patterns are cubic; the narrowing N1
  frees 9 of the other 17. Prototype P3 (P2 + N1).
- **Operator decision 2026-12-02:** P3 and one last review round; further bypasses become SEC-19
  residuals.
- **Round 3** (`1c7b397125dd`, match): APPROVED, not critical. The port equals P3 except the
  stated removals of dead state; 0 diffs on 130,000 fresh patterns and a 2,646-case `simpleLookBody`
  sweep. Three residual classes, all cubic and all accepted by `0.1.0`, are recorded in SEC-19 as
  residuals 7 to 9 (`.*(secret.*)$`, `a*(a*b)`, `.*(?=c{1,3}.*x)`). Doc corrections applied by the
  orchestrator.
- **Evidence:** 109 rejected and 37 accepted `canonical-redos` fixtures, 82 `DELIMITER_CASES`, 50
  earlier corpus vectors and 23 bundled rules keep their verdicts; 108 shared redos vectors (parity
  1589 / 0); the 30,000 and 99,637-pattern samples have 0 patterns that `0.1.0` accepts and this
  change rejects. Known false rejections are recorded for the SEC-1 note in Task 002-38.

## Integration of 002-35, 002-40, 002-27b, 002-28, 002-22, 002-30

- Held until 2026-12-02 22:06 UTC, when cosign `3.1.6` met the 7-day tool age rule (gates 8 and 9
  install it). Fast-forwarded as one linear chain onto `8cebb66`: `945f9d7` (002-35), `6ce6869`
  (002-40), `ea3ca1a` (002-27b), `24f7349` (002-28), `bb3a7d1` (002-22), `fb4f493` (002-30).
- Combined regression on `fb4f493`: `npm test` 694 (693 pass, 1 opt-in skip), `pytest -W
  error::SyntaxWarning` 1175 passed / 5 skipped, `run-parity` 1589 / 0, `smoke-install-ts` passes,
  `bash -n` on both scripts, the CI surface fixture is current, checkov GitHub Actions schema 0
  errors.
- **CI:** run `46981773960` on `80a61a5`: all 17 jobs green, including the first runs of gate 9
  (checkov `dockerfile` 74 passed / 1 skipped, `github_actions` 416 passed; Trivy 0 HIGH /
  CRITICAL), gate 10 (native arm64 smoke), gate 11 (npm SBOM), the gate 8 image SBOM and the gate 5
  BPE tests. The `docs/audit/security-001.md` addendum records the IaC slots as RAN (AC-2.5).

## 002-38 — ledger closure, final documentation sweep, release preparation (stream s3)

- **Developer:** 19 known-issue records and 17 work-items closed per TASK §7 with the criteria,
  the task and the CI run in each note; L-2 flipped after the approval check (both `wi63-v2`
  digests equal the operator's approval in PR #1, comment `7356071053`); the digests pinned as
  literals in TC-UNIT-02 of `stub-max-units` (one-byte mutant fails in both runtimes); parity pins
  match a fresh run (1589 / 0); the `.AGENTS.md` and ARCHITECTURE sweep edits are listed in the
  PR description. TC-UNIT-01 (read-only ledger check against the branch base `56487f4`): 662
  assertions, 0 failures.
- **Orchestrator:** SEC-11 MINOR-9 (`U+001C..U+001F` gluing) confirmed fixed in both runtimes on
  `en-core`, so it is no residual; branch protection of `main` applied with the operator's
  confirmation (17 required checks, `strict: true`, `enforce_admins: false`) and recorded in the
  Q-9 note; gate 2 logs of runs `46908970488` and `46981773960` hold no safe-sibling
  `redos_probe_timeout` (TC-UNIT-02 7.4 to 14.0 s); SEC-18 recheck not yet due (2026-12-08).
- **Regression on `896c8ff`:** `npm test` 694 (693 pass, 1 opt-in skip), `pytest -W
  error::SyntaxWarning` 1175 passed / 5 skipped, `run-parity` 1589 / 0, `smoke-install-ts` passes;
  ledger contract check in sync; positional references OK.
