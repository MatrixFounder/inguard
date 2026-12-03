# Task Review: TASK 002 (`v1-1-hardening`) — round 1

- **Date:** 2026-11-30
- **Reviewer:** Task Reviewer (read-only subagent)
- **Artifact:** `docs/TASK.md` (652 lines)
- **Tree fingerprint (quoted):** `3255b2094e0f`, re-computed by the orchestrator on return: `3255b2094e0f` (match)
- **Verdict:** **CHANGES_REQUESTED**, `has_critical_issues: true`
- **Orchestrator spot-checks:** B-1 confirmed (`NFKC(c + U+0301)` stays two code points for exactly b d f h j q t v x); B-2 confirmed (no `rubric` reference in `ts/src/core/` or `python/inguard/core/`).

## Evidence used

- Register scan: exit 0, 0 warn / 1 info (TASK.md "head" = pull request head, literal, kept). No `--sections` worklist supplied.
- Figure lint: NOT RUN (no figure). Positional-reference resolver: NOT RUN (unverified; see m-6). Tests: NOT RUN (Analysis phase).

## General assessment

Coverage is complete: all 11 open issues and WI-1..WI-17 map to a requirement; every sub-item of L-6, Q-2, Q-3, Q-8, Q-9 has a disposition; RTM AC ranges match the numbering; the §7 closure table covers every in-scope record. The analyst's judgment calls are mostly sound (`audit/2` with `decision/2`, `0.2.0`, `wi63-v2` beside `wi63-v1`, reject every `%` directive, SEC-11 OQ-1 default, won't-fix lists, 401 rate limiting out of scope). Defects cluster in R-08 (mechanism cannot pass its own vector), R-07 (wrong premise on rubric selection), R-01/R-02 (CI ACs not satisfiable as written), R-03 (URL classification and the ASGI path), and internal contradictions.

## BLOCKING

- **B-1** (AC-8.3, AC-8.4, UC-5; high): the per-code-point NFD fold works only on precomposed letters. Nine Latin letters (b d f h j q t v x) have no precomposed acute form, so U+0301 stays standalone inside words such as "previous", "instructions", "the", "system" and the audit M-3 "acute on every letter" vector cannot pass. Fix: keep AC-8.4 as the observable requirement; restate AC-8.3 as "in EN packs a combining mark (`Mn`) after a Latin letter does not break a word"; hand the mechanism to the Architect (pattern compiler admits marks after letter atoms under the static ReDoS rule, or a mark-skipping secondary view with its own offset map — the latter departs from TASK 001 D-13 1:1 and needs a decision); add vectors with standalone U+0301 on `t` and `v`.
- **B-2** (UC-2 step 4, AC-7.5, AC-7.7, §7 L-2 row; high): the consumer chooses the rubric at judge construction (`llmJudge({transport, rubric, lang})`, `LlmJudge(...)`, no default); `runGuard`/`run_guard` never read `detectors.<id>.rubric`; README examples and the eval-kit stub judge hard-code `'wi63-v1'`. AC-7.5 changes declarative text and `policy_sha256` only; "default `Finding.source` reads `judge:wi63-v2`" has no mechanism; an upgrading consumer stays on v1 where nothing is substituted. Fix: consumer action in UC-2 and AC-14.4; README examples and the eval-kit stub judge (both runtimes) in AC-7.5; Architect decides whether `runGuard` checks the adapter against the policy's declared `rubric` and what a mismatch yields; L-2 resolution note says `wi63-v1` users keep the fixed "2".

## MAJOR

- **M-1** (AC-11.1; high): `ci.yml:469` gate 7 runs `bash -c 'eval "$PF_SCRIPT"'`, so "no `eval` in any `run:` step" fails today. Move the gate-7 script to a committed file (e.g. `eval/pf-sandbox.sh`), then state the rule; structural tests that inspect `PF_SCRIPT` follow the script.
- **M-2** (AC-7.1; high): both rubrics name the revision on line 1, so v2 differs in two lines (title id and quote-length line), not one.
- **M-3** (D-6, AC-7.8; medium): with `{{MAX_UNITS}}` one `wi63-v2` sha256 covers N system texts, and the default literal-rubric `revision` is computed before substitution. Measurement identity = (rubric sha256, `span.max_units`) or `policy_sha256`; a measurement at 2 does not transfer to 3.
- **M-4** (AC-1.1, AC-1.2, AC-1.5; high): installs outside the single exception — `scripts/smoke-install-py.sh:130@ee8925a` (`${WHEEL}[sidecar]` and the sdist with resolution), `ci.yml:359` (`pip install '.[sidecar]'`), `ci.yml:199` (`pip install -e .`); missing locks: pip-audit closure (`ci.yml:362`), checkov closure (AC-2.1). Enumerate every lock; widen the exception to `--no-deps` installs of the project (editable, or a locally built wheel/sdist with `--no-index`) after a locked install; acknowledge that the smoke then no longer exercises `Requires-Dist` resolution.
- **M-5** (AC-1.1, AC-2.5; medium-high): the arm64 job runs `docker/test-sidecar-container.sh`, which builds the fixture with a host interpreter needing `tokenizers` + the ONNX builder (gate 8 installs `.[sidecar,dev]`, `ci.yml:494-496`); locks are x86_64-only. Add aarch64 hashes to the CPython 3.12 dev lock or build the fixture another way.
- **M-6** (AC-2.2, AC-2.3; medium): open-source checkov assigns no severities without a platform API key, so a HIGH/CRITICAL threshold is not implementable — fail on any failed check, suppress via `--skip-check` in a committed config with reasons. `trivy config` downloads its checks bundle at run time (unpinned input) — use `--skip-check-update` and avoid the vulnerability-DB download for the SBOM.
- **M-7** (R-03 terms, AC-3.6, AC-3.7; high/low-medium): TS WHATWG host parsing turns `127.1`, `0x7f.0.0.1`, `2130706433`, `0177.0.0.1` into `127.0.0.1`; Python `urlsplit().hostname` keeps them and `ipaddress` rejects them; `[::ffff:127.0.0.1]` serializes differently and `IPv6Address.is_loopback` for mapped addresses changed across CPython patch levels; `localhost.` / `LOCALHOST` undefined. Define the classifier on the raw authority with an explicit grammar (exactly `localhost` case-insensitive, a dotted quad of four decimal octets without leading zeros with first octet 127, `[::1]`; state `[0:0:0:0:0:0:0:1]` and `[::ffff:127.x.x.x]`); everything else non-loopback; no library `is_loopback`; same classifier for the sidecar `--host` guard; all shapes in `corpus/detector_urls.json`.
- **M-8** (AC-3.1, AC-4.2, AC-4.3; high): `inguard.sidecar` exports `create_app`/`SidecarConfig`; `SidecarConfig.expected_tokenizer_sha256` defaults to `None` and AC-4.3 removes the only `None` signal, so `create_app(SidecarConfig(model_dir=...))` serves unpinned without warning. Default the dataclass field to the built-in digest with an explicit opt-out sentinel; put the 32-char rule in the shared token validator; state the bind guard is CLI-only and document that ASGI embedders own bind and auth.
- **M-9** (AC-3.6, AC-3.8; medium): remote `http:` as a per-call `sidecar_error`/`tokenizer_error` is A1-overridable; with `on_detector_error: pass` (SEC-16) the tokenizer fails, windows become `[]`, neither prefilter nor judge runs, result `pass` — the secure default silently disables L2. Make remote `http:` a construction error (consistent with the existing `authToken` construction check); keep the digest mismatch a runtime error and note SEC-16 there.
- **M-10** (L-6 row, AC-6.2, AC-6.3; high): Python `Finding` is an unvalidated frozen dataclass and `_is_valid_detect_result` checks only `isinstance`; TS would reject `addressee: "bogus"` / `score: 2` while Python accepts. Python validates each instance's fields against `inguard.finding/1` with the same outcome; one shared vector.
- **M-11** (AC-12.1; medium-high): content-digest keying vs "mutating the policy after the first call does not change a verdict" contradict each other. Restate: a call after a mutation reflects the new content; a cached entry is an isolated snapshot; name the key (canonical digest of the snapshot) and whether a tool-policy handle API is in scope; AC-12.5 timings include the per-call digest cost.
- **M-12** (AC-1.6; medium-high): name PYSEC-2026-4320 / GHSA-6q48-6c7w-9gw2 and the copies a runtime loads (consumer env via httpx — reached only on resolving installs; pip-vendored — already fixed by C-1; the sidecar image lock — already above the floor, say whether it is loaded; CI venvs — the new locks; Node — own root store). Name the table: `[project].dependencies`.
- **M-13** (AC-9.1; medium, not executed): rule packs use the same YAML libraries (`ts/src/rules/index.ts:759@20a08a0`, `python/inguard/rules/__init__.py:708@20a08a0`); apply the directive rule to rule-pack text with vectors, or narrow L-1 and file the rule-pack variant.

## MINOR

- **m-1** SEC-13 target status `fixed` overstates while 401 rate limiting remains: use `mitigated` or keep `documented` re-scoped.
- **m-2** AC-3.2: "a non-empty token shorter than 32" (empty = auth off today); AC-3.3: which opt-in values enable, whether others fail startup.
- **m-3** R-04: tokenizer mismatch today emits `model_sha256_mismatch` (`model.py:161-162@086cbb0`) — the switch is operator-visible (CHANGELOG); code for a malformed tokenizer digest; whether `unpinned` is matched after trim/lowercase; test that a custom `INGUARD_MODEL_SHA256` with the tokenizer digest unset yields a mismatch, not an implicit unpin.
- **m-4** AC-3.5: does 1..65535 apply to `--port` (argparse accepts 0/negative); is an invalid `INGUARD_PORT` an error when `--port` overrides it — validate both, always.
- **m-5** AC-11.14 contradicts AC-3.5 (fixed `INGUARD_PORT=9090` in the container smoke) and traces to no ledger item — scope to host-side live harnesses or drop.
- **m-6** AC-11.7 "README lines 9–10" will drift — cite the sentence ("Failures are fail-closed by default…").
- **m-7** rubric wording must read correctly for any N (EN plural; RU "1–1", genitive plural from 5) — put it in OQ-4's brief.
- **m-8** AC-7.3/7.4: Python option name; behaviour on invalid `maxUnits` inside `llmJudge.run` (`judge_error` vs fallback to 2).
- **m-9** WI-11 edges: `runGuard` emits `sidecar_error` for a prefilter leaving windows unscored even for custom ids (`runGuard.ts:540@e0226ef` + Python twin); state that `llmJudge` instances keep judge codes regardless of id.
- **m-10** AC-8.1: keep the one-line-break limit and name the line-break code points; avoid an overlapping alternation the static ReDoS rule rejects; add U+2800, NEL, U+0301 to the probe base characters (`rules/index.ts:95,155`).
- **m-11** AC-8.6 covers only the fold; `Mn` membership differs between Unicode 15.x and 16.0 — extend the divergence check or use a static code-point table.
- **m-12** define "same hits" as the same rule ids (offsets differ when marks add code points).
- **m-13** AC-9.2 vectors: `%TAG`, a directive after a comment or BOM; must-stay-accepted `%` inside a block scalar or quoted value and after `---`.
- **m-14** AC-13.3 must-reject near-misses: `(?:[0-9]+\.?)+`, `(?:[a-z.]+\.)+`, `(?:\w+\s?)*`.
- **m-15** AC-12.6 6 s ceiling: a target, or assert concurrency (all probes start before the first finishes).
- **m-16** "never copied from an unverified source" for every committed digest; verify trivy's signed checksums (cosign); exclude the releases named in the 2026 trivy compromise.
- **m-17** arm64 runner availability: add a buildx + QEMU fallback (Q-10 allows it).
- **m-18** AC-2.4: append an addendum to `security-001.md`; do not rewrite §2/§7 rows or the JSON footer.
- **m-19** `npm sbom` includes devDependencies by default — `--omit=dev` for "the npm package".
- **m-20** whether `schemas/archive/` ships in the npm tarball and the wheel; whether AC-10.9 "all schemas" includes the archive.
- **m-21** AC-14.4 CHANGELOG misses: `default-v1` `policy_sha256` change; tokenizer-mismatch code change; AC-6.4 moving non-JSON `ValueError` from `judge_error` (overridable) to `judge_invalid` (always hold); AC-6.1/6.2 runtime "malformed result" errors.
- **m-22** WI-5 rename: references also in `PYTHONPATH` strings (`ci.yml:264`, `docker/test-sidecar-container.sh:69`) — "every reference".
- **m-23** AC-6.6 parity: Python `splitlines()` vs JS line breaks; JS `.length` counts UTF-16 units — define both, count code points (reuse ARCHITECTURE §4.1 single-line identifier pattern).
- **m-24** RTM "MVP: No" consequence (cut items stay open); R-12 ledger cell lacks P-2, R-13 lacks SEC-1.
- **m-25** use cases lack actors, preconditions, postconditions; UC-4..UC-6 lack alternative scenarios.

## NIT

- **n-1** §3 publishing wording vs TASK 001 D-2 and README — say "tag only".
- **n-2** base `a2ba8a7` vs HEAD `56487f4` (archive-only commit) — say so.
- **n-3** §2 "vectors in both runtimes" cannot apply to Python-only sidecar changes — limit to library behaviour.
- **n-4** L-10 and Q-5 (already fixed) not mentioned in §3/§7.
- **n-5** AC-5.4 "hold by default" comes from the required `on_detector_error`; AC-5.2 "the schema enum" — two schemas.
- **n-6** AC-3.8 lowercase hex vs sidecar trim/lowercase — state the choice.
- **n-7** AC-3.4: where the five token cases are tested (unit tests of `main()`, not five container starts).
- **n-8** AC-12.5 cites TASK 001 D-10 (sidecar latency/RSS) — cite as precedent.
- **n-9** §8 heading "Non-Blocking" vs OQ-4 "Blocks: AC-7.1 merge".
- **n-10** AC-3.9 should list ARCHITECTURE §2.1 `detectors` and §7.1.
- **n-11** (out of ledger scope, low) a combining stress mark inside a Cyrillic word probably breaks RU hits — consider a new SEC record.
- **n-12** WI-7 "linux/cp312 closure" is enforced by `--require-hashes` at install time — say how AC-1.5's offline test is complemented.

## Final recommendation

Return TASK.md to the Analyst: fix B-1 and B-2; resolve M-1..M-13 (M-4/M-5/M-6 change the CI estimate; M-7/M-8/M-10 need explicit parity and fail-closed rules for the Architect); fold MINOR items where cheap; attach the positional-reference resolver output and run the register scan with `--sections --terms docs/ARCHITECTURE.md` before re-review.

---

# Round 2

- **Artifact:** `docs/TASK.md` (889 lines)
- **Tree fingerprint (quoted):** `b5091347e2e6`, re-computed by the orchestrator on return: `b5091347e2e6` (match)
- **Evidence:** register scan with `--sections --terms docs/ARCHITECTURE.md` exit 0 (0 warn, 1 literal info); positional-reference resolver `--all` exit 0 (11 of 11 resolve); figure lint and tests NOT RUN (no figure; Analysis phase).
- **Verdict:** **APPROVED** (APPROVED WITH COMMENTS), `has_critical_issues: false`. Condition: settle R2-1 before the ARCHITECTURE phase (no further round needed).

## Round-1 resolution

50 RESOLVED, 2 PARTIAL (M-12 → R2-10; m-3 → R2-3), 0 UNRESOLVED.

## New findings

- **R2-1 (MAJOR, medium):** D-8 and D-9 are labelled `operator`, but they are Analyst judgment calls — relabel to `analyst` or record operator confirmation.
- **R2-2 (MINOR):** D-8 covers only remote `http:`; other static URL defects (non-`http(s)` scheme, `@`, `\`, unparsable) still fail per call with an A1 code — extend construction-time validation or record the residual in the SEC-16 note and README.
- **R2-3 (MINOR):** digest casing and the `unpinned` match are ambiguous — validate after the existing trim + lowercase; state how `unpinned` compares; `None` yields `tokenizer_sha256_invalid`.
- **R2-4 (MINOR):** startup codes inconsistent — reuse `invalid_configuration` (`__main__.py:80-86@086cbb0`, ARCHITECTURE §10.3) or give every startup failure a code; list all new codes in OQ-2.
- **R2-5 (MINOR):** some AC-9.2 must-stay-accepted vectors are likely rejected by both parsers today (`%` line after `---`; `%` at column 0 in a top-level block scalar) — give exact accept texts proven accepted in both runtimes.
- **R2-6 (MINOR):** no core-only lock — add a `.` lock for CPython 3.12/3.14 or state the trade-off for gate 4 and the sdist base smoke.
- **R2-7 (MINOR):** `--no-index` project installs need `--no-build-isolation` with the build lock pre-installed — say so in AC-1.2.
- **R2-8 (MINOR):** AC-8.1 names `BASE_PROBE_CHARS` (`rules/index.ts:95@20a08a0`, the already-covered set); base probe inputs come from `buildBaseProbeInputs` (`:155`) — add to both and test the subset relation in both runtimes.
- **R2-9 (MINOR):** OQ-6 option (b) departs from owner decision TASK 001 D-13 — require owner approval, not just a recorded decision.
- **R2-10..R2-15 (NIT):** sidecar certifi "carried, not loaded"; align AC-1.1 architectures with AC-2.6; AC-3.12 parity sidecar binds 127.0.0.1; loopback classifier wording + `HTTP://10.0.0.5` vector + parsed-host defence in depth; defaults for OQ-7 (no check, documented) and OQ-8 (digest cache only); README note that `0`/`false` fail startup.

## Assessment of the Analyst's judgment calls

Agrees with `[::ffff:127.0.0.1]` non-loopback, the strict `1`-only opt-in, remote `http:` as a construction error, SEC-13 → `mitigated`, and the OQ-6/7/8 hand-offs (with R2-9 and R2-14).
