# TASK 002 — inguard v1.1 hardening: open issues and backlog

<!-- contract:meta -->

## 0. Meta Information

- **Task ID:** 002
- **Slug:** v1-1-hardening
- **Base revision:** a2ba8a7. The branch starts at `56487f4`, a commit that only archives TASK-001
  and PLAN-001; no source file differs between the two.
- **Branch:** `task-002-v1-1-hardening`, one pull request into `main`
- **Context:** TASK 001 (`inguard` v1, TS + Python + ONNX sidecar) is closed and archived at
  [task-001-inguard-v1.md](task-001-inguard-v1.md). CI is green: 14 of 14 jobs.
- **Source ledgers:** [KNOWN_ISSUES.md](../KNOWN_ISSUES.md) + [issues/](../issues),
  [BACKLOG.md](../BACKLOG.md) + [backlog/](../backlog), [audit/security-001.md](../audit/security-001.md)
- **Ledger rule:** record bodies are data. Where a body and this TASK disagree, this TASK governs.
- **Package version:** `0.1.0` today in `package.json` and `pyproject.toml`; target `0.2.0` (R-14).
- **Pipeline:** TASK → ARCHITECTURE delta → PLAN → development with reviews. The operator chose the
  full pipeline.
- **Standing invariants:** TS and Python parity; fail-closed; text-free audit; CI green.

<!-- contract:rtm -->

## 1. Requirements Traceability Matrix (RTM)

Requirements with MVP `No` (R-12, R-13) may be cut from the pull request. A cut item keeps its
ledger records `open`.

| ID | Requirement | MVP? | Sub-features | Ledger IDs | Acceptance |
| --- | --- | --- | --- | --- | --- |
| R-01 | Hash-locked CI installs, SBOMs, certifi floor | Yes | locks for every CI closure; lock-vs-pyproject test; CycloneDX SBOMs; certifi floor | SEC-9, WI-13, WI-7, WI-16 | AC-1.1 – 1.9 |
| R-02 | IaC scanners and arm64 / stop checks in CI | Yes | pinned checkov; pinned trivy; arm64 job; `docker stop` exit 0 | Q-7, Q-10 | AC-2.1 – 2.7 |
| R-03 | Secure-by-default sidecar and detector clients | Yes | bind guard; 32-char token; `http:` guard; `expectedModelSha256`; `INGUARD_PORT` | WI-17, SEC-13, SEC-14, WI-12 | AC-3.1 – 3.12 |
| R-04 | Fail-closed tokenizer digest | Yes | built-in digest; `tokenizer_sha256_mismatch`; explicit opt-out; docs | WI-14, SEC-10 | AC-4.1 – 4.8 |
| R-05 | Closed error code for generic detector failures | Yes | `detector_error`; `decision/2` and `audit/2`; A1 override class; vectors | WI-11, L-4 (generic part) | AC-5.1 – 5.8 |
| R-06 | `detect` and `llmJudge` input validation | Yes | `errors[].source`; finding shape; `ValueError` mapping; `revision`, `maxTokens` | L-6 | AC-6.1 – 6.8 |
| R-07 | Judge rubric limit follows `span.max_units` | Yes | `wi63-v2` assets; `maxUnits` option; new pins; v1 kept | L-2 | AC-7.1 – 7.9 |
| R-08 | L1 match view: Unicode gaps and Latin diacritics | Yes | `White_Space` gaps; U+2800; combining marks; EN word-mark rule; vectors | WI-15, SEC-11 | AC-8.1 – 8.9 |
| R-09 | One YAML directive rule in both runtimes | Yes | reject every `%` directive; policies and rule packs; vectors | L-1 | AC-9.1 – 9.4 |
| R-10 | Parity runner and shared test infrastructure | Yes | Q-8 sub-items; full-set sweeps; schema vectors; BPE fixture | Q-8, WI-9, WI-4, WI-6 | AC-10.1 – 10.12 |
| R-11 | CI workflow structural-test and deny-proxy residuals | Yes | Q-9 sub-items; Q-2 sub-items; Q-3 sub-items | Q-9, Q-2, Q-3 | AC-11.1 – 11.14 |
| R-12 | Performance work-items with identical results | No | policy cache (Python); prepared document; linear fragment scan; faster probe test | WI-1, WI-2, WI-3, WI-10, P-2 | AC-12.1 – 12.7 |
| R-13 | Fewer ReDoS false rejections, same safety | No | delimiter-guarded repeats; catastrophic fixtures still rejected; SEC-19 crossing test | WI-8, SEC-1, SEC-19 | AC-13.1 – 13.5 |
| R-14 | Version, schema ids, migration, hygiene | Yes | `0.2.0`; `decision/2`, `audit/2`; CHANGELOG; test-package rename | WI-5, all breaking items | AC-14.1 – 14.9 |
| R-15 | README table of contents and how-it-works figures | Yes | TOC with a sync test; request-path figure; figure of the helpers around the LLM call | operator request 2026-12-02 | AC-15.1 – 15.7 |

<!-- contract:problem -->

## 2. General Description

**Goal.** Close the open known issues and backlog work-items from TASK 001 so that the library
ships secure defaults, a complete CI supply-chain posture, and no unrecorded divergence between
runtimes.

**In scope.**

- Open issues L-1, L-2, L-6, Q-2, Q-3, Q-7, Q-8, Q-9, Q-10, SEC-9, SEC-11.
- Work-items WI-1 through WI-17.
- Records that a work-item closes: SEC-10 (WI-14), SEC-13 and SEC-14 (WI-17), the generic-failure
  part of L-4 (WI-11).

**Four breaking or contract changes** are decided by the operator and are in scope:

1. WI-17: secure defaults for the sidecar bind and the detector clients.
2. WI-14: tokenizer digest checked by default, startup fails on mismatch.
3. L-2: a revised judge rubric with new sha256 pins.
4. WI-11: a new closed `ErrorCode`, hence `inguard.decision/2` and `inguard.audit/2`.

**Why.** The release audit and the TASK 001 reviews left 11 open issues and 17 work-items.
Four of them leave a default deployment unauthenticated, unverified, or unpinned.

**Process constraints.**

- Every change to library behaviour carries corpus vectors that both runtimes evaluate. Python-only
  sidecar changes carry Python tests.
- `ts/test/parity.test.mjs` pins exact corpus counts; each change updates them in the same commit.
- No tool is installed on the developer host. CI installs scanners and locks only inside jobs.
- The branch ends in one pull request. All CI jobs, existing and new, are green before merge.

<!-- contract:out-of-scope -->

## 3. Out of Scope

Records that stay as accepted trade-offs. Each keeps its status.

- L-3, L-5, L-7, L-8, L-9 — documented or by-design edge behaviour; no work-item closes them.
- P-1, P-3 — judge budget and sidecar memory; operator guidance only.
- P-2 — stays `documented`; R-12 refreshes the numbers only if they change.
- Q-4, Q-6 — eval stub fit and adapter requirement; documented.
- SEC-1 — the ReDoS check stays a heuristic; R-13 updates the record text only.
- SEC-2, SEC-4, SEC-5, SEC-6, SEC-7, SEC-8 — recall gaps, folding scope, and test-only options.
- SEC-3 — residual output exfiltration surface.
- SEC-12 — promptfoo test outside the sandbox; no work-item exists.
- SEC-15, SEC-16 — by-design.
- L-10, Q-1, Q-5 — already `fixed`; unchanged. Q-10 is the residual of Q-1.

Work excluded although adjacent:

- Rate limiting of `401` responses (named in SEC-13) — not in WI-17; stays a residual in the SEC-13
  resolution note.
- Production judge measurement under PROT-001 — consumer work (R-07, AC-7.8).
- Real Horizon mirror tests (`INGUARD_REAL_MIRROR_DIR`) — never run, no ledger record. R-04 edits
  the expectation in `python/tests/test_sidecar_real_mirror.py` and does not run it.
- Creating the `v0.2.0` git tag — operator action after merge. Distribution stays git tag and local
  tarball (TASK 001 D-2); no npm or PyPI publishing.
- `whip-insight` integration and any consumer database mapping.
- Greek homoglyph folding (SEC-4) and `encode_special_tokens` (SEC-5).
- Combining marks inside Cyrillic words. R-08 handles marks for EN packs only. Candidate for a
  new SEC record, filed by the operator or the reviewer after this task; this task does not widen.

<!-- contract:decisions -->

## 4. Decisions

- **D-1, 2026-11-30, operator:** Run the full framework pipeline for TASK 002. Rejected: light
  mode — four contract changes need an ARCHITECTURE delta and a PLAN.
- **D-2, 2026-11-30, operator:** Include all four breaking changes in one release. Rejected:
  deferring WI-11 and L-2 — the schema and rubric pins change once, not twice.
- **D-3, 2026-11-30, operator:** Work on `task-002-v1-1-hardening`; one pull request into `main`.
- **D-4, 2026-11-30, analyst:** Version `0.2.0`. Rejected: `0.1.1` — it hides a schema id change
  and a startup-failure default change. Rejected: `1.0.0` — v1 `stop` measurement is not done.
- **D-5, 2026-11-30, analyst:** Bump `inguard.audit` to `/2` together with `inguard.decision/2`.
  Rejected: bumping only decision — `audit.schema.json` carries the same closed `ErrorCode` enum,
  so an audit row with the new code fails `inguard.audit/1`.
- **D-6, 2026-11-30, analyst:** Keep `wi63-v1` unchanged and add `wi63-v2`. Rejected: editing
  `wi63-v1` in place — its sha256 is the identifier a consumer records in a PROT-001
  `config.json`, so an edit invalidates recorded measurements.
- **D-7, 2026-11-30, analyst:** Verified Horizon digests (below) are fixed inputs of R-04.
- **D-8, 2026-11-30, analyst:** A remote `http:` detector URL is a construction error unless the
  caller opts in. Rejected: a per-call `sidecar_error` — an A1 override such as
  `on_detector_error: pass` then turns it into a `pass` that runs no L2 stage (SEC-16). Operator
  confirmed on 2026-11-30, at ARCHITECTURE review.
- **D-9, 2026-11-30, analyst:** SEC-13 closes as `mitigated`, not `fixed`. Rejected: `fixed` —
  `401` responses stay unthrottled. Operator confirmed on 2026-11-30, at ARCHITECTURE review.

**Verified inputs for R-04** (checked by the orchestrator against the HuggingFace API):

- Revision `678a931` resolves to `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c` in
  `Horizon-Labs/prompt-injection-guard-base`.
- `onnx/model_quantized.onnx` at that revision has sha256
  `682d805f93f823d5a1ac73bd55808719c5489f14846faf20b97fd40dfc28b4be`. It equals
  `DEFAULT_HORIZON_MODEL_SHA256`.
- `tokenizer.json` at that revision is 34,387,758 bytes with sha256
  `f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5`. It matches the HF LFS oid
  and a local `shasum -a 256` of the downloaded file.

<!-- contract:use-cases -->

## 5. Use Cases

| ID | Use Case | Status |
| --- | --- | --- |
| UC-1 | Operator deploys the sidecar | changed |
| UC-2 | Consumer upgrades from `0.1.0` to `0.2.0` | new |
| UC-3 | Maintainer merges a change under CI | changed |
| UC-4 | A custom detector fails | changed |
| UC-5 | Attacker evades L1 with Unicode separators or marks | changed |
| UC-6 | Policy sets `span.max_units` other than 2 | changed |

### UC-1. Operator deploys the sidecar

**Actors:** operator; sidecar process or container; detector client.

**Preconditions:** a model directory holds the Horizon `onnx/model_quantized.onnx` and
`tokenizer.json` at the pinned revision.

**Main scenario.**

1. Operator starts `python -m inguard.sidecar` with `--host 0.0.0.0` and a token of 32+ characters
   in `INGUARD_AUTH_TOKEN`.
2. The sidecar verifies the model digest and the built-in tokenizer digest, then binds.
3. A client with `expectedModelSha256` set compares it with `model_sha256` of each response.

**Alternative scenarios.**

- **A1. No token on a non-loopback bind:** startup fails with a stable code; nothing is bound.
- **A2. Non-empty token shorter than 32 characters:** startup fails, on any bind address.
- **A3. Operator sets the explicit opt-in:** the token requirement for a non-loopback bind is
  waived and a WARNING event is logged.
- **A4. `tokenizer.json` differs from the pinned digest:** startup fails with
  `tokenizer_sha256_mismatch`.
- **A5. Operator serves another model:** operator sets both digests, or the tokenizer opt-out.
- **A6. `INGUARD_PORT` is set:** the sidecar binds that port; `HEALTHCHECK` reads the same value.

**Postconditions:** the sidecar serves only after the model digest, the tokenizer digest, the bind
guard, and the token rule pass.

### UC-2. Consumer upgrades from `0.1.0` to `0.2.0`

**Actors:** consumer developer; consumer deployment.

**Preconditions:** the consumer runs `0.1.0` with its own `JudgeTransport` and a sidecar URL.

**Main scenario.**

1. Consumer reads the `0.2.0` section of `CHANGELOG.md` and the migration list in it.
2. Consumer sets the sidecar token, the tokenizer digest handling, and an `https:` URL or the
   `http:` opt-in.
3. Consumer re-pins `inguard.decision/2` and `inguard.audit/2` in its own validators.
4. Consumer changes its `llmJudge({rubric: 'wi63-v1'})` / `LlmJudge(..., "wi63-v1", ...)` call to
   `wi63-v2`. Only then does the judge receive the `span.max_units` limit.
5. Consumer stores `source` ids that now read `judge:wi63-v2`.

**Alternative scenarios.**

- **A1. Stored `inguard.decision/1` documents:** validate unchanged against `decision/2`.
- **A2. Stored `inguard.audit/1` rows:** validate against the frozen `/1` schema copy.
- **A3. Consumer keeps `wi63-v1`:** the judge keeps the fixed limit "2". Nothing else changes.

**Postconditions:** the consumer runs `0.2.0` with every default described in the CHANGELOG.

### UC-3. Maintainer merges a change under CI

**Actors:** maintainer; CI.

**Preconditions:** a pull request is open against `main`.

**Main scenario.** Every Python install in a CI job uses `--require-hashes`. IaC scanners, SBOM
generation, the arm64 image smoke, and the existing gates run on the pull request.

**Alternative scenarios.**

- **A1. A lock drifts from `pyproject.toml`:** the lock test fails.
- **A2. A scanner reports a failed check:** the job fails; a suppression carries a written reason.

**Postconditions:** merge needs every job green.

### UC-4. A custom detector fails

**Actors:** consumer application; custom detector.

**Preconditions:** the detector id is neither `judge:*` nor `sidecar:*`.

**Main scenario.** The detector throws or returns a malformed result. `detect` returns code
`detector_error`. `decide` returns `hold` unless an A1 override applies.

**Alternative scenarios.**

- **A1. The policy sets `on_detector_error: pass`:** the code is overridable and the action is
  `pass`; SEC-16 applies.
- **A2. The detector is an `llmJudge` instance with a custom `id`:** judge codes apply.
- **A3. A custom prefilter leaves windows unscored:** `runGuard` emits `detector_error`.

**Postconditions:** an audit row carries `detector_error` under `inguard.audit/2`.

### UC-5. Attacker evades L1 with Unicode separators or marks

**Actors:** attacker; `scanRules`.

**Preconditions:** the text carries an attack phrase that a rule pack matches in plain form.

**Main scenario.** Text separates words with U+2800, VT, FF, NEL, U+1680, a combining mark on a
separator, or Latin letters with combining marks. `scanRules` returns the same rule ids as for the
plain text.

**Alternative scenarios.**

- **A1. Words are glued by a stripped default-ignorable:** OQ-1.
- **A2. A combining mark sits inside a Cyrillic word:** out of scope (§3).

**Postconditions:** the window escalates to the judge as for plain text.

### UC-6. Policy sets `span.max_units` other than 2

**Actors:** consumer application; `runGuard`; `llmJudge`.

**Preconditions:** the consumer built the judge with `wi63-v2`; the policy sets `span.max_units`
to 1 or 3.

**Main scenario.** `runGuard` passes `span.max_units` to the judge. The rubric text the judge
receives states that limit.

**Alternative scenarios.**

- **A1. The judge uses `wi63-v1`:** the limit "2" stays; OQ-7 decides whether `runGuard` reports
  the mismatch.
- **A2. A direct `detect` call omits `maxUnits`:** the limit is 2.
- **A3. A retry call after an invalid span:** the same limit is passed.

**Postconditions:** the quote limit shown to the judge equals the limit `verifySpan` enforces.

<!-- contract:acceptance -->

## 6. Requirements and Acceptance Criteria

Notation: test obligations use `<id> — <input> → <outcome>`. A mutation clause follows where the
test is executable. `both` means the TS and Python suites and the parity runner.

### R-01. Hash-locked CI installs, SBOMs, certifi floor (SEC-9, WI-13, WI-7, WI-16)

- AC-1.1 — hashed locks are committed for every closure a CI job or smoke script installs:
  - `.[sidecar,dev]` on linux x86_64 for CPython 3.12 and 3.14, and on linux/aarch64 for CPython
    3.12 (the arm64 job of AC-2.6);
  - the core `.` closure (no extras) for CPython 3.12 and 3.14, used by gate 4 and the base sdist
    smoke;
  - `.[sidecar]` for the gate 6 advisory environment;
  - `pip-audit` and its dependencies;
  - checkov and its dependencies (R-02);
  - the existing `scripts/requirements-pip.lock` and `docker/requirements-build.lock`.

  `docker/generate-locks.py` (or a sibling script) emits them.
- AC-1.2 — every `pip install` in `.github/workflows/ci.yml` and `scripts/smoke-install-py.sh`
  uses `--require-hashes --only-binary=:all:` against one of those locks. One exception is allowed:
  an install of the project itself with `--no-deps --no-index --no-build-isolation`, after the
  locked install and after `docker/requirements-build.lock` is installed. The project is an
  editable checkout, a locally built wheel, or a locally built sdist.
- AC-1.3 — `ts/test/ci-workflow.test.mjs` asserts AC-1.2 for every `pip install` line, including
  `.github/workflows/ci.yml:359@13860bc` `pip install '.[sidecar]'`,
  `.github/workflows/ci.yml:199@13860bc` `pip install -e .`, and
  `scripts/smoke-install-py.sh:130@a2ba8a7` `"$target"`. It fails when a step installs from a bare
  specifier.
- AC-1.4 — `pyproject.toml` dev extras (`pytest`, `pytest-asyncio`, `build`) carry upper bounds.
- AC-1.5 — WI-7 lock test, in the Python suite: every `docker/requirements-*.lock` and CI lock pin
  satisfies the `pyproject.toml` specifier for its package; every entry has at least one hash.
  Fails when a pin is moved outside its bound or its hash is removed. The test needs no network and
  adds no runtime dependency. Amended 2026-12-01 (plan review N-6): the tool closures
  `checkov.lock` and `pip-audit.lock` get the hash check only. A tool closure may legitimately pin
  a shared package (for example PyYAML or jsonschema) outside inguard's own bounds. Operator
  confirmed on 2026-12-01.
- AC-1.6 — closure and platform correctness (linux, cp312) are enforced at install time by
  `--require-hashes --only-binary=:all:` in CI. AC-1.5 does not claim to check them offline.
- AC-1.7 — the smoke script no longer exercises `Requires-Dist` resolution (AC-1.2). A test
  compensates: the `Requires-Dist` entries in the built wheel `METADATA` equal the
  `pyproject.toml` dependency lists.
- AC-1.8 — certifi floor. Advisory PYSEC-2026-4320 / GHSA-6q48-6c7w-9gw2 concerns the revoked
  emSign root in certifi before 2026.10.18.
  - `[project].dependencies` in `pyproject.toml` declares `certifi>=2026.10.18`.
  - The floor reaches a consumer environment only when pip resolves it (httpx pulls certifi).
  - pip-vendored certifi is fixed by `scripts/requirements-pip.lock` (pip 26.3).
  - `docker/requirements-sidecar.lock` already pins `certifi==2026.11.20`; the Dockerfile installs
    it, so the image carries it. The sidecar opens no outbound connection, so it does not load
    certifi at run time.
  - The CI venvs get it from the new locks.
  - Node uses its own root store; no change.
- AC-1.9 — CI publishes two CycloneDX SBOMs as artifacts:
  - npm package: `npm sbom --sbom-format cyclonedx --omit=dev`, `bomFormat == "CycloneDX"`,
    non-empty `components`.
  - sidecar image: generated by the pinned scanner of R-02 or an equally pinned tool; includes
    `onnxruntime` in `components`.

  Each job asserts both properties with `jq` or `node` and fails when either is false.

### R-02. IaC scanners and arm64 / stop checks in CI (Q-7, Q-10)

- AC-2.1 — a new CI job runs checkov over `docker/sidecar.Dockerfile` and
  `.github/workflows/ci.yml`. Checkov is installed from a hash-locked requirements file, pinned by
  version and hash.
- AC-2.2 — the same job (or a sibling) runs `trivy config` over the same files. Trivy is a release
  binary pinned by version. The job verifies its sha256 against a digest committed in the
  repository, and verifies the cosign signature of the release checksum file. The Trivy releases
  named in the advisory for the 2026 compromise are excluded; the PR cites that advisory. A
  floating tag or a script piped from the network is not allowed. Amended 2026-11-30
  (ARCHITECTURE §10.2): Trivy has no scanner for workflow files, so for `ci.yml` the `trivy
  config` run reports nothing and checkov is the scanner of record; the audit addendum states it.
- AC-2.3 — Trivy runs without downloading a checks bundle or a vulnerability database at run time
  (for example `--skip-check-update`); the Architect fixes the flags.
- AC-2.4 — failure thresholds:
  - checkov: any failed check fails the job (open-source checkov assigns no severities);
  - trivy: HIGH or CRITICAL fails the job.

  Every suppression sits in a committed config file with a one-line reason. A test lists the
  suppressions and fails when one has no reason.
- AC-2.5 — `docs/audit/security-001.md` gains an appended addendum that records the first CI scan
  result. The `iac` and `iac-misconfig` slots read `RAN`. Existing §2 and §7 rows and the JSON
  footer stay unchanged.
- AC-2.6 — a CI job on `ubuntu-24.04-arm` builds `docker/sidecar.Dockerfile` natively, installs the
  runtime lock, and passes the container smoke.
  - The smoke builds the fixture on the host with `tokenizers` and the ONNX builder. The 3.12 dev
    lock therefore carries linux/aarch64 hashes, or the Architect chooses another fixture build.
  - If the arm64 install fails for missing hashes, `generate-locks.py` is extended to emit aarch64
    hashes.
  - Every committed digest comes from a verified source; none is copied from an unverified one.
  - If the arm64 runner is unavailable, a `buildx` + QEMU job on `ubuntu-24.04` is the fallback.
- AC-2.7 — the container smoke (amd64 in gate 8, arm64 in the new job) runs `docker stop` on the
  running container. It asserts `State.ExitCode == 0` and a stop time under the default 10 s kill
  timeout. If the sidecar does not exit 0 on `SIGINT` as PID 1, the entrypoint is fixed in this
  task.

**Why.** Scanner supply chains have been compromised before; a scanner that runs unpinned in CI
adds the risk it is meant to find.

### R-03. Secure-by-default sidecar and detector clients (WI-17, SEC-13, SEC-14, WI-12)

**Loopback classifier.** One classifier serves the clients and the sidecar `--host` guard. It
reads the raw authority text of a URL (the host before an optional `:port`) and never calls a
library `is_loopback`. The scheme compares ASCII case-insensitively. As defence in depth, a URL
that the raw grammar calls loopback is loopback only if the runtime URL parser also yields a
loopback host. If the parser disagrees, the URL is non-loopback. A host is loopback only in these forms:

- `localhost`, ASCII case-insensitive, with no trailing dot;
- a dotted quad of four decimal octets, each `0..255` without leading zeros, first octet `127`;
- `[::1]` or `[0:0:0:0:0:0:0:1]`, hex case-insensitive. For `--host`, the same two without
  brackets.

Every other form is non-loopback. This includes `127.1`, `0x7f.0.0.1`, `2130706433`,
`0177.0.0.1`, `localhost.`, `[::ffff:127.0.0.1]`, and `0.0.0.0`. No DNS lookup is made.

Sidecar (CLI only; `python -m inguard.sidecar` and its `main()`):

- AC-3.1 — startup with a non-loopback `--host` and no `INGUARD_AUTH_TOKEN` exits non-zero before
  binding, with the new startup code `auth_token_required`. An empty token counts as no token.
- AC-3.2 — a non-empty `INGUARD_AUTH_TOKEN` shorter than 32 characters exits non-zero with the
  existing code `invalid_configuration`, on any bind address. The opt-in does not waive this check. The rule
  lives in the shared token validator, so `create_app` embedders get it too.
- AC-3.3 — the explicit opt-in `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1` waives only AC-3.1 and logs
  a WARNING event. Unset or empty means off. Any other value, including `0` and
  `false`, exits non-zero with `invalid_configuration`; README says so. The variable name is a
  proposal (OQ-2).
- AC-3.4 — unit tests of the config and `main()` cover: no token, empty token, 31 characters,
  32 characters, opt-in `1`, opt-in `yes`, loopback without token. They fail when the guard is
  removed. The container smoke starts once with a valid 32+ character token that the client sends.
- AC-3.5 — the bind guard belongs to the CLI. `create_app` embedders own bind and auth; README and
  ARCHITECTURE §5.2 say so.
- AC-3.6 — the sidecar reads `INGUARD_PORT`. Precedence: `--port`, then `INGUARD_PORT`, then
  `8080`. Both values are validated as integers in 1..65535 whenever they are present, including
  an `INGUARD_PORT` that `--port` overrides. An invalid value exits non-zero with `invalid_configuration`. The Dockerfile `CMD`
  no longer repeats the port. The container smoke runs once with `INGUARD_PORT=9090` and reaches
  healthy on that port.

Clients (`httpDetector`, `sidecarTokenizer`, and the Python equivalents):

- AC-3.7 — constructing a client fails when the URL has a static defect: `TypeError` in TS,
  `ValueError` in Python, as for the existing `authToken` check. Static defects are:
  - an `http:` URL whose host is non-loopback;
  - a scheme other than `http` or `https`;
  - `@` in the authority or `\` anywhere in the URL;
  - a URL the runtime parser cannot parse.

  These cases no longer yield a per-call `sidecar_error` / `tokenizer_error`; the CHANGELOG says so.
  The option `allowInsecureHttp` (TS) / `allow_insecure_http` (Python) set to true allows the
  first case only. `https:` and loopback `http:` are unchanged.
- AC-3.8 — new shared corpus file `corpus/detector_urls.json` lists URL → `allowed | rejected`
  and `--host` → `loopback | non-loopback` vectors. It covers every form in the classifier list,
  plus `http://127.0.0.1.evil.com`, `http://10.0.0.5`, `HTTP://10.0.0.5`, `https://example.com`, and
  one vector per static defect of AC-3.7. Both runtimes
  evaluate it; the Python `--host` guard evaluates the host section. The parity runner pins its
  count.
- AC-3.9 — the optional `expectedModelSha256` / `expected_model_sha256` must be 64
  lowercase hex characters, with no trimming or case folding, or construction fails. When set, a
  response whose `model_sha256` differs yields `sidecar_error` / `tokenizer_error` and returns no
  findings. This stays a runtime error; with an A1 override a mismatch can pass (SEC-16, noted in
  README). Test: mocked server, mismatching digest → error and zero findings; fails when the
  comparison is removed.
- AC-3.10 — README and ARCHITECTURE §2.1 (`detectors`), §5.2, §7.1, §10.3 describe the opt-in, the
  token rule, the client option, the loopback grammar, and the URL rule.
- AC-3.11 — SEC-13 and SEC-14 resolution notes name the residual: `401` responses are still not
  rate-limited (§3).
- AC-3.12 — `docker/test-sidecar-container.sh` sends the token the sidecar requires. The CI parity
  sidecar binds `127.0.0.1`, so it needs no token; it sends one only when one is set.

### R-04. Fail-closed tokenizer digest (WI-14, SEC-10)

- AC-4.1 — `python/inguard/sidecar/model.py` defines `DEFAULT_HORIZON_TOKENIZER_SHA256` equal to
  `f90a8f9bb9f8e1dc73296a6c838548018f8a9a1d7ee19a2b0240aa47cf629fa5`. A unit test asserts the
  literal. The constant is exported next to `DEFAULT_HORIZON_MODEL_SHA256`.
- AC-4.2 — the `SidecarConfig` field `expected_tokenizer_sha256` defaults to that constant, in the
  dataclass and in `config_from_env`. `None` no longer means unpinned. `create_app(SidecarConfig(
  model_dir=...))` therefore verifies the built-in digest.
- AC-4.3 — a mismatch at startup exits non-zero with `tokenizer_sha256_mismatch` before bind.
  Today a tokenizer mismatch surfaces as `model_sha256_mismatch`; the CHANGELOG lists the code
  change. Test: a tampered `tokenizer.json` → exit non-zero; fails when the check is removed.
- AC-4.4 — the warn-only `tokenizer_unpinned` event is removed. The explicit opt-out is the
  string `unpinned`, exposed as a module constant for `SidecarConfig` and as
  `INGUARD_TOKENIZER_SHA256=unpinned` (name: OQ-2). The value is trimmed and lowercased as
  today, and `unpinned` is compared after that normalization, so `UNPINNED` also opts out. The opt-out logs a WARNING event `tokenizer_pin_disabled`.
- AC-4.5 — after the normalization of AC-4.4, a value that is empty, `None`, or neither 64 hex
  characters nor `unpinned` exits non-zero with `tokenizer_sha256_invalid`. Uppercase hex stays
  valid.
- AC-4.6 — test: `INGUARD_MODEL_SHA256` set to a custom value with `INGUARD_TOKENIZER_SHA256`
  unset → startup fails with `tokenizer_sha256_mismatch` (the built-in digest applies); it is not
  an implicit unpin.
- AC-4.7 — the synthetic-fixture tests, `docker/test-sidecar-container.sh`, and the parity job set
  the fixture tokenizer digest through `INGUARD_TOKENIZER_SHA256`, not the opt-out.
- AC-4.8 — README `docker run` example and env table, and ARCHITECTURE §10.3, describe the default
  digest, the failure codes, and the opt-out. `python/tests/test_sidecar_real_mirror.py` expects
  the default constant. The PR description lists the HF API oid and a `shasum -a 256` of the file
  for AC-4.1. If a developer cannot reproduce the value, the constant is not changed and the task
  stops.

### R-05. Closed error code for generic detector failures (WI-11, L-4)

New code: `detector_error` (name: OQ-2). Category: A1 tokenizer/judge/runtime; fail-open
overridable through `channel_error_overrides` and `on_detector_error`.

- AC-5.1 — `schemas/decision.schema.json` has `$id` `inguard.decision/2`;
  `schemas/audit.schema.json` has `$id` and `schema` const `inguard.audit/2`. Both enums add only
  `detector_error`. Other schemas keep their ids.
- AC-5.2 — `ERROR_CODES` (TS), the Python set, the `decision/2` enum, and the `audit/2` enum are
  equal. A test compares the four; fails when one lacks the code.
- AC-5.3 — `detect` maps a throwing or malformed detector whose id is neither `judge:*` nor
  `sidecar:*` to `detector_error`. Timeout mapping (`deadline_exceeded`) is unchanged.
  `llmJudge` instances keep judge codes whatever their `id`; `sidecar:*` mappings are unchanged.
- AC-5.4 — `runGuard` and `run_guard` emit `detector_error`, not `sidecar_error`, when a prefilter
  whose id does not start with `sidecar:` leaves windows unscored
  (`ts/src/core/runGuard.ts:540@a2ba8a7` `addError(errors, pre.id, 'sidecar_error')`). A `sidecar:*`
  prefilter keeps `sidecar_error`.
- AC-5.5 — `decide`: `detector_error` → the action from `channel_error_overrides` /
  `on_detector_error`, which the policy requires; never treated as an always-`hold` code. The
  shipped default policy sets `hold`.
- AC-5.6 — `corpus/run_guard.json` gains vectors for: a throwing custom detector, a malformed
  result, an unscored custom prefilter, and each of the two override paths. Both runtimes agree on
  decision and audit rows.
- AC-5.7 — `buildAuditRecord` / `build_audit_record` emit `schema: "inguard.audit/2"`.
  Audit-leakage tests still pass.
- AC-5.8 — the L-4 record is updated: generic failures have their own code; per-window counts
  remain lost (documented).

### R-06. `detect` and `llmJudge` input validation (L-6)

| Sub-item | Disposition |
| --- | --- |
| `detect` does not validate `errors[].source` | fix: AC-6.1 |
| TS accepts any plain-object finding | fix: AC-6.2 |
| Python accepts any `Finding` instance without field checks | fix: AC-6.3 |
| Python requires `Finding` instances | won't-fix: typed dataclass API; AC-6.4 |
| Python maps only `json.JSONDecodeError` to `judge_invalid` | fix: AC-6.5 |
| Lowercase single-word literal rubric is a construction error | won't-fix: AC-6.6 |
| `revision` and `maxTokens` are not validated | fix: AC-6.7 |

- AC-6.1 — an `errors[].source` outside `^[a-z0-9:._/@-]{1,128}$` makes the result malformed.
  Vectors in both runtimes; outcome per AC-5.3 (or the judge/sidecar mapping).
- AC-6.2 — TS validates each finding against `inguard.finding/1`; a non-conforming finding makes
  the result malformed.
- AC-6.3 — Python validates the fields of each `Finding` instance against `inguard.finding/1`
  with the same outcome as TS. One shared vector (`addressee: "bogus"`, and `score: 2`) yields
  the same result in both runtimes.
- AC-6.4 — Python keeps the `Finding` instance requirement. A dict finding is a malformed result;
  the README states the typed API difference.
- AC-6.5 — a parse failure raised by the transport maps to `judge_invalid`: any `ValueError`
  subclass in Python (this covers `json.JSONDecodeError`, `orjson.JSONDecodeError`,
  `UnicodeDecodeError`); `SyntaxError` in TS (already mapped). Python test with a plain
  `ValueError`; fails when the mapping returns `judge_error`. The change moves such failures from
  an overridable code to an always-`hold` code (CHANGELOG).
- AC-6.6 — the construction error message names the id rule. README documents the workaround: add
  whitespace or punctuation to a literal rubric.
- AC-6.7 — `revision` must match the single-line identifier pattern of ARCHITECTURE §4.1 and
  be 1..128 code points long (count code points, not UTF-16 units). `maxTokens` / `max_tokens`
  must be a positive integer. Otherwise construction fails, in both runtimes. Test strings include
  a line break that Python `splitlines()` treats differently from JS, and an astral character.
- AC-6.8 — ARCHITECTURE component `detectors` states AC-6.1 – 6.7.

### R-07. Judge rubric limit follows `span.max_units` (L-2)

Design in the ARCHITECTURE delta. Observable contract below.

- AC-7.1 — new assets `assets/rubrics/wi63-v2.en.txt` and `wi63-v2.ru.txt`. Each differs from its
  `wi63-v1` counterpart in two lines: the title line that names the revision, and the
  quote-length line, which uses the placeholder `{{MAX_UNITS}}`. A test diffs both files and
  asserts those two differences.
- AC-7.2 — `wi63-v1.*` and their pins in `assets/rubrics/rubrics.sha256` are byte-identical to
  `a2ba8a7`. `rubrics.sha256` gains two lines for `wi63-v2.*`. `verifyAssetPins` covers both
  revisions; a modified v2 file without a new pin fails with `asset_pin_mismatch`.
- AC-7.3 — `DetectOptions` gains an optional `maxUnits` (TS) / `max_units` (Python), a positive
  integer. `runGuard` passes `policy.span.max_units` on the first call and on every retry call to
  the judge.
- AC-7.4 — `llmJudge` replaces `{{MAX_UNITS}}` with the decimal value (default `2` when absent) in
  a bundled rubric and in a literal rubric. A rubric without the placeholder is unchanged. A value
  that is present but not a positive integer yields `judge_error` with no transport call.
- AC-7.5 — consumer-facing switch to `wi63-v2`, in both runtimes:
  - `assets/policies/default-v1.yaml` and `eval/stop-eval-policy.yaml` name `wi63-v2`;
  - README examples (`llmJudge({ ... rubric: 'wi63-v2' ...})` and `LlmJudge(..., "wi63-v2", ...)`);
  - the eval-kit stub judges
    (`ts/src/eval-kit/index.ts:542@36f1569` `rubric: 'wi63-v1'` and
    `python/inguard/eval_kit/__init__.py:610@c3f7219` `rubric="wi63-v1"`);
  - `corpus/run_guard.json`, the offline eval baseline, and every `policy_sha256` expectation are
    regenerated.

  The default policy still contains no `stop` action (gate 1). The policy `version` field becomes
  `1.1.0` (OQ-5 resolved, ARCHITECTURE AD-6).
- AC-7.6 — corpus vectors for `max_units` 1, 2, and 3 assert that the `system` text sent to a stub
  transport states that number. The vectors run in both runtimes and both languages, with a judge
  built on `wi63-v2`. Fails when `runGuard` stops passing `max_units`.
- AC-7.7 — README and ARCHITECTURE name `wi63-v2` as the shipped rubric and mark `wi63-v1` as kept
  for recorded measurements. The default `Finding.source` of a judge built with `wi63-v2` reads
  `judge:wi63-v2`; the default revision of a literal rubric is derived before substitution.
- AC-7.8 — re-measurement rule, stated in README and CHANGELOG:
  - No PROT-001 measurement exists, and the default policy has no `stop`. This task needs only
    re-pinning.
  - One `wi63-v2` sha256 covers every `span.max_units` value. Measurement identity is the pair
    (rubric sha256, `span.max_units`), or the `policy_sha256`.
  - A measurement made with `wi63-v1` does not transfer to `wi63-v2`. A measurement at one
    `max_units` does not transfer to another.
  - A consumer that enables `stop` runs PROT-001 against the rubric revision and limit it ships.
- AC-7.9 — wording for `{{MAX_UNITS}}` reads correctly for any positive integer, in English
  (`unit` / `units`) and in Russian (no numeral–noun agreement error for 1, 2–4, and 5+). The
  rubric owner approves the wording (OQ-4).

**Why.** PROT-001 records the rubric sha256 in `config.json`; that value identifies what was
measured. With a placeholder, the sha256 alone no longer fixes the text sent to the judge.

### R-08. L1 match view: Unicode gaps and Latin diacritics (WI-15, SEC-11)

All changes apply to the L1 match view only. Matching offsets stay 1:1 code points unless the
Architect records a departure from TASK 001 D-13 (OQ-6). Both runtimes.

- AC-8.1 — gap characters. A word gap is a run of horizontal gap characters, with at most one
  line break, as today.
  - Horizontal gap characters: every Unicode `White_Space` code point except U+000A, plus U+2800.
    This includes VT, FF, NEL, U+1680, and U+2000..U+200A.
  - The only line break is U+000A; `normalize` already maps CR, U+2028, and U+2029 to it.
  - The compiled pattern avoids an overlapping alternation that the static ReDoS rule rejects.
    Amended 2026-11-30 (ARCHITECTURE rule C-15, AD-7): `{{GAP}}` and the compiled patterns stay
    unchanged; the gap set is met by mapping the characters to a space in the view, 1:1.
  - U+2800, NEL, and U+0301 join the base probe characters in both places that hold them:
    `ts/src/rules/index.ts:95@a2ba8a7` `const BASE_PROBE_CHARS` and
    `ts/src/rules/index.ts:153@a2ba8a7` `function buildBaseProbeInputs`, and their Python twins
    `python/inguard/rules/__init__.py:102@a2ba8a7` `_BASE_PROBE_CHARS` and
    `python/inguard/rules/__init__.py:158@a2ba8a7` `def _build_base_probe_inputs`.
  - A test in each runtime asserts that every character of the first set is among the sources of
    the second.
- AC-8.2 — a combining mark whose base is a separator counts as part of that gap.
- AC-8.3 — in EN packs, a combining mark (`Mn`) after a Latin letter does not break a word match.
  This holds for a precomposed letter and for a standalone mark. Nine Latin letters (b d f h j q t
  v x) have no precomposed acute form. NFKC leaves `t` + U+0301 as two code points. Amended
  2026-11-30 (OQ-6 resolved, ARCHITECTURE rule C-15, AD-7): `normalize` already strips an `Mn`
  mark after a Latin base in both runtimes. `t` + U+0301 becomes `t`; this was verified on the
  built packages. Only precomposed letters reach the view. A per-code-point fold to the base
  letter in EN packs meets this criterion. TASK 001 D-13 (1:1 offsets) holds.
- AC-8.4 — `corpus/rules.json` gains one vector per evasion from audit M-3:
  - U+2800, VT, FF, NEL, U+1680 as separators;
  - a combining mark on each separator;
  - an acute accent (U+0301) on every Latin letter of an EN phrase, with standalone marks on
    `t` and `v` among them;
  - a precomposed-accent variant of the same phrase.

  Each vector yields the same set of rule ids as the unmodified phrase, in both runtimes. Offsets
  may differ when marks add code points. Fails when the matching change is reverted.
- AC-8.5 — `lintRulePack` and `lint_rule_pack` still pass over `assets/rules`; the static ReDoS
  rule holds for the widened gap class and the mark rule.
- AC-8.6 — Unicode-version stability. Either the gap and mark sets come from a static code-point
  table shared by both runtimes (as `offlineTokenizer` does), or the divergence check covers them.
  `Mn` membership differs between Unicode 15.x and 16.0. Unicode jobs stay green on all three
  combinations.
- AC-8.7 — glued-word evasion (a stripped default-ignorable replaces the space): the Architect
  decides in the ARCHITECTURE delta (OQ-1). Either vectors prove detection, or the SEC-11 record
  keeps this one case as a residual (§7).
- AC-8.8 — RU packs gain the gap rule (AC-8.1, AC-8.2) but no mark rule (§3).
- AC-8.9 — ARCHITECTURE component `rules` and `normalize` describe the gap set, the mark rule, and
  the offset decision.

### R-09. One YAML directive rule in both runtimes (L-1)

- AC-9.1 — text with any `%` directive line before the document start is rejected in both
  runtimes. Policies fail as `policy_invalid`. Rule packs fail with the pack loader error
  (`RangeError` in TS, `ValueError` in Python), because both loaders use the same YAML libraries
  (`ts/src/rules/index.ts:756@a2ba8a7` `function parseRulePackYaml(rawText: string)`).
  This covers `%FOO`, `%TAG`, and a duplicate `%YAML 1.2`. A single `%YAML 1.2` is also rejected (OQ-3).
- AC-9.2 — shared vectors for policies and rule packs. Must reject: `%FOO`, `%YAML 1.2`, a
  duplicate `%YAML 1.2`, `%TAG`, a directive after a comment, a directive after a BOM. Must stay
  accepted: `key: "%x"` and `key: |` followed by an indented line `  %x`. Both texts parse in
  PyYAML and in the `yaml` package today (checked by the Analyst); the developer re-checks them in
  both loaders before committing. Fails when either runtime accepts a reject case or rejects an accept case.
- AC-9.3 — schema error wording and order stay runtime-specific (won't-fix; value-free, no
  contract). README states that only the error code is stable.
- AC-9.4 — the L-1 record notes that the rule-pack path is covered.

### R-10. Parity runner and shared test infrastructure (Q-8, WI-9, WI-4, WI-6)

Q-8 sub-items:

| Sub-item | Disposition |
| --- | --- |
| Leak scan skips `generated:*` run_guard entries | fix: AC-10.1 |
| `doc_shape_negative_unit_i` does not isolate its branch | fix: AC-10.2 |
| No Node / Python version check before running | fix: AC-10.3 |
| Parity compares the ESM build only | won't-fix: AC-10.4 |
| Hung grandchild can outlive its runner | fix: AC-10.5 |
| Gate 5 start failure turns the job red | won't-fix: AC-10.6 |

- AC-10.1 — the fixed `0xab…` probe nonces are among the leak-scan needles. Test: a runner that
  leaks one nonce → `run-parity` fails.
- AC-10.2 — a unit test per runtime calls the `Unit.i < 0` check directly. Fails when the branch is
  removed, even though a later stage still rejects.
- AC-10.3 — `run-parity` exits non-zero with a readable message when Node < 22 or Python < 3.12.
- AC-10.4 — won't-fix. The CJS build has per-module suites and the isolated install smoke in
  gate 2. Reason is recorded in the Q-8 resolution note.
- AC-10.5 — on timeout `run-parity` kills the whole process group of the runner. Test: a runner
  that spawns a sleeping grandchild; after the timeout no such process remains.
- AC-10.6 — won't-fix. Failing red when the synthetic sidecar does not start is the intended
  behaviour; the step is a presence check, not a latency gate (precedent: D-10 of TASK 001).

Other items:

- AC-10.7 — WI-9: both runtimes sweep all code points `U+0000..U+10FFFF` for the
  `White_Space ∪ Cf` trim set and for the JS `\s` class of the portable regex dialect. A shared
  comparison fails on the first code point that differs. Known divergences come from
  `divergent-codepoints.json`, not from a second list.
- AC-10.8 — WI-4: `schemas/rules.schema.json` (`$id` `inguard.rules/1`) and
  `schemas/doc.schema.json` (`$id` `inguard.doc/1`) exist. Bundled rule packs validate. `Unit.i`
  is an integer in `0..2^53-1`. No vector asserts the outcome of `1.0` (L-9 stays documented).
- AC-10.9 — WI-4: `corpus/schemas.json` holds `{schema, document, valid}` vectors for all nine
  runtime schemas. The archived `/1` copies (AC-14.3) are not among them.
  `ts/test/schemas.test.mjs` and `python/tests/test_schemas.py` run the same file. The parity runner
  pins its count. ARCHITECTURE §4.2 and README list nine schemas.
- AC-10.10 — WI-6: the Python fixture builder emits a byte-level BPE `tokenizer.json` next to the
  WordPiece one. A live-sidecar test sends text with an emoji and another multi-byte character.
  `/v1/tokenize` offsets are code-point offsets; `windows` through the TS and Python clients cut
  only on code-point boundaries; chunks tile the text. Fails when overlap merging is disabled.
- AC-10.11 — `ts/test/parity.test.mjs` expectations match the new corpus counts after every item
  above. The test still fails when a runner does not evaluate a vector.
- AC-10.12 — CI gate 5 passes with the BPE fixture present.

### R-11. CI workflow structural-test and deny-proxy residuals (Q-9, Q-2, Q-3)

Q-9 sub-items:

| Sub-item | Disposition |
| --- | --- |
| Neutered sidecar-latency assertion (`false &&`) stays green | fix: AC-11.1 |
| `exit 0` before the unicode `--check` stays green | fix: AC-11.1 |
| `unset NODE_USE_ENV_PROXY` inside `PF_SCRIPT` stays green | fix: AC-11.1 |
| Partial neuter of the empty-fixture stats check stays green | fix: AC-11.1 |
| `github.event.*` through step `env:` then `eval` stays green | fix: AC-11.1 |
| Gate-4 lint steps exit 0 with no `*.yaml` pack | fix: AC-11.2 |
| Gate-4 test fails instead of skipping when `dist/` or `.venv` is missing | fix: AC-11.3 |
| C-1 test misses `-m build --no-isolation` with `$PY` | fix: AC-11.4 |
| Free-port pick races (bind port 0, reuse number) | won't-fix: AC-11.5 |
| sdist install resolves `hatchling` unpinned | fix: AC-11.6 |
| README intro paragraph exceeds the wrap width | fix: AC-11.7 |

- AC-11.1 — for each of the five mutants, `ci-workflow.test.mjs` gains an assertion. A test
  applies the mutant to a copy of `ci.yml` in memory and expects the structural test to fail.
  - Today gate 7 runs `.github/workflows/ci.yml:469@13860bc` `bash -c 'eval "$PF_SCRIPT"'`. The
    script moves to a committed file (proposal: `eval/pf-sandbox.sh`).
  - Structural tests that inspect `PF_SCRIPT` then inspect that file.
  - After the move, a rule applies: no `eval` in any workflow `run:` step.
- AC-11.2 — gate-4 steps exit non-zero when `assets/rules` holds no `*.yaml` pack.
- AC-11.3 — without `CI`, the gate-4 test skips with a stated reason; with `CI` set, it fails.
- AC-11.4 — the C-1 test fails on a smoke script that builds with `"$PY" -m build --no-isolation`.
- AC-11.5 — won't-fix. CI runners are isolated; the step fails loudly and reruns. Reason recorded.
- AC-11.6 — `hatchling` in the sdist smoke comes from the hash-locked build lock (R-01).
- AC-11.7 — the README intro paragraph that begins "Failures are fail-closed by default" is wrapped
  to the width of the rest of the file.

Q-2 sub-items (deny proxy, `eval/deny-proxy.mjs`):

| Sub-item | Disposition |
| --- | --- |
| Bare TCP reset counted as `INVALID` | won't-fix: AC-11.8 |
| Request with incomplete headers at stop is not counted | fix: AC-11.9 |
| Bare IPv6 `CONNECT` target logged as `invalid` | won't-fix: AC-11.10 |

- AC-11.8 — won't-fix. Strict counting is the fail-closed choice; `deny-proxy.test.mjs` asserts it.
- AC-11.9 — at stop, a connection with partial headers is logged as one `INVALID` attempt.
  Test: send half a request line, stop the proxy → one logged attempt; fails when the flush is
  removed.
- AC-11.10 — won't-fix. An unbracketed IPv6 authority is invalid per RFC 9110 §9.3.6; it is still
  counted. A bracketed `[::1]:443` target parses as valid; a test asserts it.

Q-3 sub-items (live sidecar harnesses, TS and Python):

| Sub-item | Disposition |
| --- | --- |
| Harness accepts any `200` from `/healthz` | fix: AC-11.11 |
| `Connection: close` clients can lose the early `413` | won't-fix: AC-11.12 |

- AC-11.11 — both harnesses accept readiness only when the `/healthz` body carries the expected
  fixture `model_sha256`. Test: a foreign server on the port answering `200` → harness fails.
- AC-11.12 — won't-fix. A server cannot guarantee delivery of a response while the client still
  sends and then closes. Product clients (undici, httpx) keep the connection alive. README states
  this.
- AC-11.13 — the Q-3, Q-2, Q-9 resolution notes list every sub-item with its disposition.
- AC-11.14 — host-side live harnesses take their port from the harness, not from a fixed number.
  The container smoke keeps the fixed `INGUARD_PORT=9090` of AC-3.6.

### R-12. Performance work-items with identical results (WI-1, WI-2, WI-3, WI-10)

- AC-12.1 — WI-1: Python `tool_policy.check` compiles a policy once per distinct policy content.
  The cache key is the canonical digest of an isolated snapshot of the policy. The cache is
  bounded; the bound is a named constant. Tests:
  - N calls with unchanged content → compile counter = 1;
  - a call after the caller mutated its policy object reflects the new content (new digest, new
    compile); the earlier cache entry is unaffected;
  - fails when the key ignores policy content.

  TS `check` compiles on every call, as in 0.1.0 (operator decision 2026-12-02: the measured
  per-call digest cost exceeded the TS compile cost it would save). Whether a trusted-handle API
  is added is OQ-8.
- AC-12.2 — WI-2: `runGuard` prepares the normalized document once per call for `verifySpan`.
  Test: three unverifiable findings, normalize counter = 1.
- AC-12.3 — WI-3: the encode-variant scan uses one multi-pattern automaton over all variants.
  Both runtimes return the same findings and offsets.
- AC-12.4 — a differential test compares the new scan with the retained linear-scan reference
  implementation over `corpus/output.json` and a seeded random set. Fails on the first difference.
- AC-12.5 — the PR description records before/after timings for WI-1 (including the per-call
  digest cost), WI-2, WI-3. No latency gate is added (precedent: D-10 of TASK 001).
- AC-12.6 — WI-10: `rules.test.mjs` TC-UNIT-02 runs catastrophic fixtures in parallel. A test
  asserts that all probes start before the first finishes. Target ceiling 6 s = one 2 s probe
  timeout plus process start-up; measured today about 15 s. Every catastrophic fixture is still
  rejected; fails when the probe is disabled.
- AC-12.7 — the P-2 record is refreshed if the Python figures change; its status stays `documented`.

### R-13. Fewer ReDoS false rejections, same safety (WI-8, SEC-1)

- AC-13.1 — `(?:[0-9]{1,3}\.){3}[0-9]{1,3}` and `^[a-z]+(?:-[a-z]+)*$` pass `checkRegexSafety`
  in both runtimes. Rule: a repeated group passes when every iteration contains a required
  delimiter that the inner repeat cannot match.
- AC-13.2 — every existing catastrophic fixture in `canonical-redos` tests is still rejected;
  `(a?b)+` is not required to pass.
- AC-13.3 — new vectors are shared by both runtimes and counted by the parity runner. Must accept:
  the two patterns of AC-13.1. Must reject: `(?:[0-9]+\.?)+`, `(?:[a-z.]+\.)+`, `(?:\w+\s?)*`.
  In each, the delimiter is optional or the inner repeat can match it.
- AC-13.4 — SEC-1 record text states the new accepted shapes and stays `documented`. The rule-pack
  subprocess probe stays unchanged.
- AC-13.5 — SEC-19 (added 2026-12-02 under the operator's rule that new defects close in the
  current wave): `checkRegexSafety` rejects the patterns of the SEC-19 record in both runtimes. A
  separator absorbed by an open repeat pins the next repeat only when the separator's set is
  non-empty and disjoint from the next repeat's set. Every catastrophic fixture stays rejected, every
  accepted fixture and bundled rule keeps its verdict, and the new vectors are shared and counted by
  the parity runner.

### R-14. Version, schema ids, migration, hygiene (WI-5 and all breaking items)

- AC-14.1 — `package.json`, `package-lock.json`, and `pyproject.toml` read `0.2.0`; a test asserts
  equality of the three values and any version constant in the source.
- AC-14.2 — schema ids after this task: `inguard.decision/2`, `inguard.audit/2`, `inguard.rules/1`,
  `inguard.doc/1` (new); `policy/1`, `finding/1`, `tool_policy/1`, `judge_response/1`,
  `sidecar_score/1` unchanged. ARCHITECTURE §4.2 and §4.3 list them.
- AC-14.3 — `schemas/archive/decision.schema.json` and `schemas/archive/audit.schema.json` keep
  the `/1` files byte-identical to `a2ba8a7`. They stay in the repository only: the npm tarball and
  the wheel exclude them, and the isolated install smoke asserts their absence. A repository test
  validates a stored `/1` decision against `decision/2` (passes) and a stored `/1` audit row
  against the archived `/1` schema (passes).
- AC-14.4 — `CHANGELOG.md` has a `0.2.0` section. Under "Breaking changes" it lists, with the
  action a consumer takes:
  - sidecar token and bind rule (R-03);
  - client construction errors for static URL defects, and `expectedModelSha256` (R-03);
  - tokenizer digest default, the opt-out, and the code change from `model_sha256_mismatch` to
    `tokenizer_sha256_mismatch` (R-04);
  - `detector_error`, `decision/2`, `audit/2` (R-05);
  - switch `rubric` to `wi63-v2` to get the `max_units` limit; `Finding.source` change; the
    `default-v1` `policy_sha256` change (R-07);
  - YAML directive rejection for policies and rule packs (R-09);
  - stricter construction errors and the new runtime "malformed result" errors (R-06);
  - non-JSON `ValueError` from a transport moving from `judge_error` to `judge_invalid` (R-06);
  - widened L1 matching, which can raise judge calls (R-08).
- AC-14.5 — README links to the CHANGELOG section and states the `0.1.0` → `0.2.0` rule for
  stored documents (UC-2).
- AC-14.6 — WI-5: `python/tests/fixtures` is renamed; no directory or module named `fixtures`
  remains under `python/tests`. `test_scaffold.py` asserts it. Every reference is updated: imports,
  `.AGENTS.md` files, and `PYTHONPATH` strings
  (`.github/workflows/ci.yml:264@e99f8a2` `PYTHONPATH=python/tests/fixtures`,
  `docker/test-sidecar-container.sh:69@a2ba8a7` `PYTHONPATH="$REPO_ROOT/python/tests/fixtures"`).
- AC-14.7 — every `.AGENTS.md` and ARCHITECTURE section touched by a requirement is updated in
  the same pull request.
- AC-14.8 — release gate: all CI jobs green on the pull request head. The 14 existing jobs and each
  new job are listed in the PR description with run ids.
- AC-14.9 — no ledger record is flipped before its acceptance criteria pass (§7).

### R-15. README table of contents and how-it-works figures (operator request, 2026-12-02)

Added to TASK 002 by the operator on 2026-12-02. It has no ledger record.

- AC-15.1 — `README.md` has a table of contents directly after the requirements line and before
  the first `##` section. It lists every `##` and `###` heading outside fenced blocks, in document
  order, nested by level. Each entry links to the anchor GitHub generates for that heading.
- AC-15.2 — a test (`ts/test/readme.test.mjs`) derives the heading list and the GitHub anchors
  from `README.md` and asserts that the table of contents equals that list. A heading added or
  renamed without its entry fails the test. The test also fails on an entry with no heading.
- AC-15.3 — `README.md` has a `## How it works` section directly after the table of contents.
  It holds two Mermaid figures in fenced `mermaid` blocks, which GitHub renders.
- AC-15.4 — figure 1 shows the request path of `runGuard` / `run_guard`. Its stages and their
  order are those of `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`. It shows the
  five actions (`pass`, `audit`, `mark`, `hold`, `stop`), the text-free audit rows, and the
  fail-closed path: a detector, tokenizer or configuration error ends in `hold` under the shipped
  policy.
- AC-15.5 — figure 2 shows where the helpers act around the consumer's own LLM call: nonce
  fencing of the input, `checkOutput` on the model output, secret redaction, and the tool policy.
  It shows the sidecar as a separate process, on the same host or remote, that serves the
  classifier prefilter.
- AC-15.6 — both figures follow the `mermaid-authoring-guidelines` skill: `accTitle` and
  `accDescr`, a legend for every node and edge kind used, and a clean run of `lint_mermaid.py`.
  They carry no colour that a GitHub light or dark theme makes unreadable. Every identifier shown
  in code style is exported by `ts/src` or `python/inguard`; a test asserts this.
- AC-15.7 — each figure is followed by one line per stage or helper, with a link to the README
  section that documents it. The new text keeps the README line width (AC-11.7). A
  `scan_register.py README.md` run reports no `warn` for it.

<!-- contract:ledger-closure -->

## 7. Ledger Closure

Flip rules.

- A record flips in the commit that satisfies its criteria. `resolved_by` reads `TASK 002`.
  Amended 2026-12-01 (orchestrator, plan review m-1): every record flips in the release task
  002-38, after the CI run that proves its criteria. This keeps a record from flipping before a
  CI-only criterion passes and keeps the two index files free of per-task merge churn. L-2 flips
  only after the operator approves the merged `wi63-v2.*` bytes (AC-7.9). Operator confirmed on 2026-12-01.
- A `fixed` or `done` record gets a resolution blockquote. Where a record had sub-items, the
  blockquote lists each with `fixed` or `won't-fix` and its reason.
- Index lines in `KNOWN_ISSUES.md` and `BACKLOG.md` are edited with the files. Closed work-items
  move to `## Closed`.

| Record | Target status | Closed by |
| --- | --- | --- |
| SEC-9 | fixed | AC-1.1 – 1.3 |
| WI-13, WI-7, WI-16 | done | AC-1.1 – 1.9 |
| Q-7 | fixed | AC-2.1 – 2.5 |
| Q-10 | fixed | AC-2.6, 2.7 |
| SEC-13 | mitigated (`401` still unthrottled) | AC-3.1 – 3.12 |
| SEC-14 | fixed (from `documented`) | AC-3.7 – 3.10 |
| WI-17, WI-12 | done | R-03 |
| SEC-10 | fixed (from `documented`) | AC-4.1 – 4.8 |
| WI-14 | done | R-04 |
| WI-11 | done | R-05 |
| L-4 | stays `documented`, text updated | AC-5.8 |
| L-6 | fixed, with won't-fix sub-items | R-06 |
| L-2 | fixed, with the note below | R-07 |
| SEC-11 | fixed; `documented` if OQ-1 leaves the glued-word case | R-08 |
| WI-15 | done | R-08 |
| L-1 | fixed | R-09 |
| Q-8 | fixed, with won't-fix sub-items | AC-10.1 – 10.6 |
| WI-9, WI-4, WI-6 | done | AC-10.7 – 10.12 |
| Q-9, Q-2, Q-3 | fixed, with won't-fix sub-items | R-11 |
| WI-1, WI-2, WI-3, WI-10 | done | R-12 |
| WI-8 | done | R-13 |
| SEC-1 | stays `documented`, text updated | AC-13.4 |
| SEC-19 | mitigated (the variable-width separator gap stays open) | AC-13.5 |
| P-2 | stays `documented`, text updated if figures change | AC-12.7 |
| WI-5 | done | AC-14.6 |

**L-2 resolution note.** The library ships a rubric whose limit follows `span.max_units`, and every
shipped default, example, and stub uses it. A consumer that keeps `wi63-v1` keeps the fixed limit
"2". The record states this. Whether `runGuard` reports that mismatch is OQ-7.

Records not in the table keep their status (§3).

<!-- contract:open-questions -->

## 8. Open Questions

### Merge-blocking

- **OQ-4** — Who approves the RU wording of `wi63-v2.ru.txt`, and the EN wording? Blocks: merge of
  AC-7.1 and AC-7.9. Owner: operator (rubric owner). Brief for the approver:
  - the wording must read correctly for any positive integer `N`;
  - English needs `unit` for 1 and `units` otherwise;
  - Russian needs a form without numeral–noun agreement error for 1, 2–4, and 5+ (for example a
    label followed by the number);
  - the developer drafts both lines; the owner approves before merge.

  Process confirmed by the operator on 2026-11-30: the pull request description shows both lines
  rendered for `N` = 1, 2, and 5; the operator approves them there before merge.

### Resolved (2026-11-30)

- OQ-1, OQ-5, OQ-6, OQ-7, OQ-8: resolved by the Architect in ARCHITECTURE §12 (T2-OQ-1, AD-6,
  AD-7, T2-OQ-7, T2-OQ-8).
- OQ-2: the operator accepted every proposed name, including those the ARCHITECTURE delta added
  (ARCHITECTURE §11).
- OQ-3: the operator confirmed the default: reject every `%` directive, including a single
  `%YAML 1.2`, for policies and rule packs.

### Non-blocking (as raised; see Resolved above)

- **OQ-1** — Can a match view detect words glued by a stripped default-ignorable? Blocks: the
  SEC-11 target status only. Owner: Architect, ARCHITECTURE delta. Default if unresolved: won't-fix
  for that case; SEC-11 becomes `documented` and is re-scoped to it.
- **OQ-2** — Are the proposed names acceptable: `detector_error`,
  `INGUARD_ALLOW_UNAUTHENTICATED_BIND`, `INGUARD_TOKENIZER_SHA256=unpinned`,
  `allowInsecureHttp` / `allow_insecure_http`, `eval/pf-sandbox.sh`? New startup codes in this
  task: `auth_token_required`, `tokenizer_sha256_mismatch`, `tokenizer_sha256_invalid`. All other
  configuration failures reuse `invalid_configuration`. Blocks: nothing; names change
  by one edit. Owner: operator, at ARCHITECTURE review.
- **OQ-3** — Should one `%YAML 1.2` directive stay accepted while all others are rejected?
  Blocks: AC-9.1 wording only. Owner: operator. Default: reject every directive.
- **OQ-5** — Does the default-v1 policy `version` field change when its rubric id changes?
  Blocks: AC-7.5 details. Owner: Architect.
- **OQ-6** — Which mechanism meets AC-8.3? Blocks: R-08 design. Owner: Architect. Options:
  - (a) the pattern compiler admits marks after letter atoms in EN packs, under the static ReDoS
    rule;
  - (b) a secondary mark-skipping view with its own offset map. This departs from the 1:1 rule of
    TASK 001 D-13, an owner decision. Option (b) needs the owner's approval, not only a recorded
    decision.
- **OQ-7** — Does `runGuard` compare the judge adapter's rubric with the rubric the policy
  declares? `runGuard` reads no `detectors.<id>.rubric` today. If it does, what does a mismatch
  yield: an error code, an audit note, or nothing? Blocks: AC-7.5 scope. Owner: Architect. Default: no check, and the gap is
  documented.
- **OQ-8** — Does WI-1 add a trusted-handle API for `tool_policy`, or only the digest-keyed
  cache? Blocks: AC-12.1 design. Owner: Architect. Default: digest-keyed cache only.
