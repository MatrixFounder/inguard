# Security Audit: TASK 001 (inguard v1)

- **Date:** 2026-11-30
- **Auditor:** security-auditor subagent. Report saved and remediation section added by the orchestrator.
- **Tree fingerprint:** `e76f1f64fd82` at start, `2c7ba1abe7d0` at return (drift by other processes; see §5).
- **Scope:** `ts/src/`, `python/inguard/`, `schemas/`, `assets/`, `docker/`, `eval/` (without `node_modules`), `scripts/`, `.github/workflows/`, `package.json` and `package-lock.json`, `pyproject.toml`, `docker/requirements-*.lock`.
  - `ts/test`, `python/tests` and `corpus/` were read only to classify scanner hits.
  - `reference/`, `node_modules/`, `.venv/`, `dist/` and the framework are out of scope.

## 1. Summary

| Item | Value |
| --- | --- |
| Verdict (audit run) | **FAIL**: one CRITICAL finding, C-1; the scan part also did not complete |
| Verdict after remediation | 0 CRITICAL / 0 HIGH; IaC scan slots NOT_RUN (§7) |
| scan_status | **NOT_RUN**: `external iac: checkov not_installed`, `external iac-misconfig: trivy not_installed` (scanner exit 3) |
| Adversarial review | Completed. Files changed by other processes during the audit were re-reviewed where in scope (CI workflow, scripts). |
| True-positive CRITICAL / HIGH | 1 / 0 |
| MEDIUM / LOW | 3 / 4 |
| Scanner CRITICAL/HIGH records triaged | 65 of 65; all false positive or re-rated |
| Unmitigated advisories | 1: GHSA-6q48-6c7w-9gw2 in pip's vendored certifi in the CI/dev install runtime (C-1) |

The TASK.md §6 acceptance gate is "0 CRITICAL/HIGH, zero unmitigated advisories". C-1 is in the build and test toolchain, not in the shipped library, wheel, npm package or sidecar image.

## 2. Automated scan

`run_audit.py . --scan-type all --output json --no-limit` exited 3 with 129 findings (39 critical, 26 high, 64 medium). The external tools that exited non-zero were semgrep, gitleaks, bandit and pip-audit (all exit 1). Each was re-run on its own for triage:

| Slot | Tool | Status | Triage |
| --- | --- | --- | --- |
| sast | semgrep | ran, exit 1 | `--config auto` results were missing from the JSON (`auto` needs metrics). Re-run with semgrep 1.180.0, `--metrics off`, packs p/default, p/typescript, p/javascript, p/python, p/nodejs, p/github-actions, p/dockerfile, p/secrets: 534 rules, 107 files, 12 findings, **0 true positives** (see below). |
| secrets-tree | gitleaks | ran, exit 1 | 43 hits: 20 in `corpus/`, 12 in `python/tests` (3 in `__pycache__`), 9 in `ts/test`, 2 in `reference/`. All synthetic fixtures or out of scope. |
| secrets-history | gitleaks | ran, exit 0 | No commits yet. |
| python-sast | bandit | ran, exit 1 | In scope: 0 HIGH. MEDIUM: B506 ×2 (SafeLoader subclasses, false positive), B610 (a test, false positive). LOW: asserts and literals in tests; B404/B603 subprocess with a fixed argv. All HIGH hits are in `.venv` or `reference/`. |
| python-deps | pip-audit | ran, exit 1 | Bare `pip-audit` audited its own Homebrew environment (certifi 2026.7.22 PYSEC-2026-4320; filelock 4.0.8). Project `.venv` (via `PIPAPI_PYTHON_LOCATION` and `--path`): no known vulnerabilities. Both docker locks (`-r … --require-hashes`): none. The certifi advisory started the copies-outside-the-dependency-tree procedure, which led to **C-1**. |
| npm-audit ×2 | npm | ran, exit 0 | Root and `eval/` lockfiles: 0 at every severity. |
| iac / iac-misconfig | checkov / trivy | **not_installed** | **NOT_RUN.** Dockerfile and workflow reviewed by hand (§4). The regex IaC scanner reported OK (60 files, 5 skipped). |
| mcp | (none) | No MCP or agentic configuration present. | |
| sbom | (regex) | MEDIUM: no SBOM | True positive (compliance); see I-2. |

semgrep findings:
- `python37-compatibility-importlib2` at `python/inguard/_resources.py:11`: compatibility lint, not security.
- `detect-non-literal-regexp`, 9 hits (`_redos.ts:1028`, `rules/index.ts:880@20a08a0`, `:953`, `secrets/index.ts:307`, `:414`, `:621`, `:647`, `tool_policy/index.ts:646`): each is a constant, an escaped literal, or a pattern that passes `checkRegexSafety` first (residual risk is the accepted SEC-1).
- `prototype-pollution-loop`, 3 hits (`tool_policy/index.ts:392`, `:395`, `:725`): read-only traversals guarded by `Object.hasOwn` and `isPlainRecord`.

### 2.1 Triage of every CRITICAL/HIGH scanner record

Reason codes:
- **R1:** synthetic test value in a redaction or auth test.
- **R2:** synthetic parity-corpus fixture (sequential digits, `Test`/`xxxx` bodies, one-line PEM fragments, the jwt.io sample).
- **R3:** the `Bearer` scheme literal in header-building code or auth middleware; no credential value.
- **R4:** out of scope (`reference/` is gitignored research material, never shipped).
- **R5:** a call to `RegExp.prototype.exec`, not code evaluation.
- **R6:** a Solidity "low-level call" rule matching `Object.prototype.*.call(...)` in TypeScript.

| # | Sev | Rule | Location | Verdict / reason |
| --- | --- | --- | --- | --- |
| 1 | CRITICAL | OpenAI Project Key | python/tests/test_core_policy_audit.py (x1) | FP R1 |
| 2 | CRITICAL | Bearer Token | python/tests/test_detectors_http.py (x2) | FP R1 |
| 3 | CRITICAL | Bearer Token | python/tests/test_secrets.py (x2) | FP R1 |
| 4 | CRITICAL | AWS Access Key | python/tests/test_secrets.py (x2) | FP R1 |
| 5 | CRITICAL | Private Key | python/tests/test_secrets.py (x2) | FP R1 |
| 6 | CRITICAL | Bearer Token | python/tests/test_sidecar_hardening.py (x6) | FP R1 |
| 7 | CRITICAL | Bearer Token | python/inguard/sidecar/middleware.py (x1) | FP R3 |
| 8 | CRITICAL | OpenAI Project Key | corpus/output.json (x2) | FP R2 |
| 9 | CRITICAL | Bearer Token | corpus/secrets.json (x9) | FP R2 |
| 10 | CRITICAL | AWS Access Key | corpus/secrets.json (x2) | FP R2 |
| 11 | CRITICAL | Database Connection String | corpus/secrets.json (x4) | FP R2 |
| 12 | CRITICAL | Private Key | corpus/secrets.json (x8) | FP R2 (PEM bodies are a single 47-character line) |
| 13 | CRITICAL | GitHub Token | corpus/secrets.json (x1) | FP R2 |
| 14 | CRITICAL | Slack Token | corpus/secrets.json (x1) | FP R2 |
| 15 | CRITICAL | OpenAI Project Key | corpus/secrets.json (x3) | FP R2 |
| 16 | CRITICAL | Google API Key | corpus/secrets.json (x1) | FP R2 |
| 17 | CRITICAL | Bearer Token | ts/src/detectors/http.ts (x2) | FP R3 (`Bearer ${authToken}`) |
| 18 | CRITICAL | Bearer Token | reference/table.json (x2) | FP R4 |
| 19 | CRITICAL | Bearer Token | reference/tools/run-data/inject-output.json (x6) | FP R4 |
| 20 | CRITICAL | Bearer Token | reference/raw/critic.json (x1) | FP R4 |
| 21 | CRITICAL | Bearer Token | reference/raw/repo-audit.json (x2) | FP R4 |
| 22 | CRITICAL | exec() usage | ts/src/core/policy.ts:372 | FP R5 |
| 23-28 | CRITICAL | exec() usage | ts/src/secrets/index.ts:428, 517, 716, 732, 1042, 1110 | FP R5 |
| 29-33 | CRITICAL | exec() usage | ts/src/output/index.ts:758, 849, 1598, 1832, 1921 | FP R5 |
| 34 | CRITICAL | exec() usage | ts/src/fence/index.ts:136 | FP R5 |
| 35 | CRITICAL | exec() usage | ts/src/rules/index.ts:1021 | FP R5 |
| 36-39 | CRITICAL | eval() usage | reference/probe/run_probe.py:80, 130, 172, 214 | FP R4 |
| 40 | HIGH | Missing Lock File (python) | repository | FP at HIGH; residual is MEDIUM M-1. The sidecar image installs from hash-locked `docker/requirements-*.lock`; npm lockfiles are committed; CI and dev venvs resolve without hashes. |
| 41-42 | HIGH | Generic / High-Entropy Secret | python/tests/test_sidecar_core.py | FP R1 (a canary string) |
| 43 | HIGH | Generic Secret | python/tests/test_detectors_judge.py | FP R1 |
| 44-46 | HIGH | Token / Generic / High-Entropy | python/tests/test_core_policy_audit.py | FP R1 |
| 47 | HIGH | Generic Secret | python/tests/test_stub_secrets.py | FP R1 |
| 48-49 | HIGH | Token / Generic Secret | python/tests/test_detectors_http.py | FP R1 |
| 50-51 | HIGH | Password / Generic Secret | python/tests/test_secrets.py | FP R1 |
| 52 | HIGH | Token | python/tests/test_sidecar_hardening.py | FP R1 |
| 53 | HIGH | JWT Token | corpus/secrets.json | FP R2 (jwt.io sample) |
| 54-55 | HIGH | API Key | reference/table.json, reference/tools/run-data/inject-output.json | FP R4 |
| 56 | HIGH | Unsafe YAML load | python/inguard/core/policy.py:433 | FP: `_Yaml12Loader` subclasses `yaml.SafeLoader`; tags, anchors, aliases and extra documents are rejected before the load. |
| 57 | HIGH | Unsafe YAML load | python/inguard/rules/__init__.py:708 | FP: `_UniqueKeySafeLoader` subclasses `yaml.SafeLoader`; rule packs are operator-trusted. |
| 58-64 | HIGH | Low-level call | ts/src/_canonical.ts:145-146; ts/src/core/policy.ts:87, 321, 475, 525; ts/src/core/audit.ts:174 | FP R6 |
| 65 | HIGH | Debug mode enabled | corpus/tool_policy.json | FP: `"debug": true` is a tool-call argument in a vector that must be denied. |

## 3. Findings

### CRITICAL

**C-1: The CI and dev install runtime trusts a revoked CA root through pip's vendored certifi.**
- **Advisory:** GHSA-6q48-6c7w-9gw2 / PYSEC-2026-4320, GitHub-reviewed CRITICAL, CWE-295, `CVSS:4.0/AV:N/AC:H/AT:P/PR:N/UI:N/VC:H/VI:H/VA:N`. certifi before 2026.10.18 bundles `emSign ECC Root CA - G3`; eight intermediate CAs under that root have compromised private keys.

| Runtime (entry point) | Copy | Version | Status at audit |
| --- | --- | --- | --- |
| Local `.venv` (pytest, parity, smoke scripts); pip from ensurepip of Python 3.14.8 | `.venv/lib/python3.14/site-packages/pip/_vendor/certifi` (pip 26.2.1) | 2026.06.17, covered | Unmitigated |
| CI venvs in `.github/workflows/ci.yml`; `python -m build` isolated environments; venvs in `scripts/smoke-install-py.sh` | pip bundled with the setup-python 3.12 and 3.14 interpreters | not determined (counted as covered) | Unmitigated (installs not hash-locked, see M-1) |
| Docker builder `docker/sidecar.Dockerfile` | pip in the pinned base image | not determined | Mitigated: every install uses `--require-hashes --only-binary=:all:` or a local `--no-index` wheel; the final stage uninstalls pip |

- **Effect:** `pip/_internal/cli/index_command.py` loads `certifi.where()` into pip's truststore SSL context in addition to the system store.
- **Exploit scenario:** an on-path attacker holding one of the revoked intermediate keys gets a certificate for `pypi.org` or `files.pythonhosted.org` accepted, substitutes a package in an unhashed CI install and runs code in the release-gate jobs (which can fake gate results). The CI token is `contents: read`, `persist-credentials: false`, no secrets, nothing published from CI. Shipped artifacts are not affected.
- **Remediation:** upgrade pip to ≥ 26.2.2 (26.3 vendors certifi 2026.10.23) right after every `python -m venv`, pinned by hash; recreate the local `.venv` the same way.

### HIGH

None.

### MEDIUM

**M-1: CI and dev Python environments install without a hash lock.** CWE-1357, CWE-829. `ci.yml` runs `pip install -e '.[sidecar,dev]'` / `'.[sidecar]'`; `pyproject.toml` gives the dev extras no upper bound; transitive dependencies resolve fresh on every run. A malicious new release of any dependency in the closure runs in every gate job. Fix: commit a hashed CI lock for the `.[sidecar,dev]` closure (linux, Python 3.12 and 3.14), install it with `--require-hashes`, then `pip install -e . --no-deps`; upper-bound the dev tools.

**M-2: The sidecar does not pin the tokenizer by default.** CWE-345. `python/inguard/sidecar/model.py` (`expected_tokenizer_sha256: str | None = None`); `app.py` only logs `tokenizer_unpinned`; the README `docker run` example omitted `INGUARD_TOKENIZER_SHA256`. An attacker who can write to the model mirror can swap `tokenizer.json` (the ONNX file is pinned) so that inputs map to benign-looking tokens, disabling the prefilter. Fix: ship a built-in Horizon tokenizer digest and fail closed on a mismatch, or require an explicit value; add the env var to the README example.

**M-3: A single character substitution removes every L1 hit, in both runtimes.** CWE-176. `GAP_EXPANSION` is `(?:[ \t]*\n[ \t]*|[ \t]+)` (`ts/src/rules/index.ts`, `python/inguard/rules/__init__.py`); `matchView` does not fold Latin diacritics. Replacing the separating spaces with U+2800, VT, FF, NEL or U+1680, putting a combining mark on each separator, gluing words with a stripped default-ignorable, or putting an acute accent on every Latin letter gives 0 hits from en-core and ru-core in both runtimes, while an LLM still reads the text. With `flagged_windows` the judge stage then depends on the classifier alone. Fix (match view only, 1:1 code-point offsets): treat every Unicode `White_Space`, U+2800 and a combining mark on a separator as a gap; fold Latin diacritics for the EN packs; add corpus parity vectors.

### LOW

**L-1: promptfoo also runs outside the network sandbox.** CWE-653. `ts/test/eval-kit.test.mjs` runs `promptfoo eval` on the host during `npm test`, protected only by the `PROMPTFOO_DISABLE_*` variables, the patch and a dead-port proxy; ARCHITECTURE §7.3 states the sandbox only for gate 7. Fix: run that test only inside the gate-7 sandbox, or move it there.

**L-2: The sidecar image is insecure by default.** CWE-1188, CWE-521. The Dockerfile binds `0.0.0.0` while auth is off unless `INGUARD_AUTH_TOKEN` is set; a one-character token is accepted; 401s are not rate-limited. Fix: refuse a non-loopback bind without a token unless the operator opts in; require ≥ 32 characters.

**L-3: Clients send the bearer token and window text in clear to remote hosts.** CWE-319. `ts/src/detectors/http.ts` and `python/inguard/detectors/http.py` accept `http:` for any host and do not compare the returned `model_sha256` with an expected value. Fix: reject `http:` for non-loopback hosts unless opted in; add an optional expected model digest.

**L-4: Audit digests of quotes can be dictionary-tested.** CWE-759. `quote_sha256 = sha256(as_said)` is unkeyed (R-04 design). Fix: optional per-tenant HMAC when audit rows leave the trust boundary.

### Informational

- **I-1:** the explicit fail-open option (`on_detector_error` / `channel_error_overrides`) turns attacker-induced A1 errors (`judge_error`, `judge_timeout`, `sidecar_413`, `adapter_missing`) into bypasses. The shipped default is `hold`; the README should warn.
- **I-2:** no SBOM. Generate CycloneDX for the npm package and the sidecar image.
- **I-3:** `pyproject.toml` sets no certifi floor; consider `certifi>=2026.10.18`.
- **I-4:** bare `pip-audit` in `run_audit.py` audits the scanner's own environment, not the project's.

## 4. Manual adversarial review

- **Sidecar auth and limits:** bearer middleware is the outer layer (refused before the body is read), SHA-256 digests compared with `compare_digest`, multiple `Authorization` headers rejected, route path derived as Starlette does, only `/healthz` open; streaming byte cap before parsing; batch limit before schema validation; lone surrogates, `RecursionError` and NaN rejected; logs carry codes, counts and exception type names only; model loading uses `resolve()` containment, a single read-and-hash, forced HF/ORT offline flags, no pickle or remote code. Result: M-2 and L-2 only.
- **SSRF and redirects:** `http:`/`https:` only, userinfo/query/fragment stripped, control characters, backslashes and `@` rejected, redirects blocked, `trust_env=False`, every non-200 an error. Result: L-3 only.
- **Fail-closed paths** (`runGuard`, `decide`, detectors): prefilter errors, unscored windows, judge findings for unsent windows, critical span retries, audit failures and top-level exceptions all resolve to `hold`; `decide` reads own data properties only; unknown codes give `hold`. Result: I-1 only.
- **Secrets in errors and logs:** schema errors carry paths and keywords only; policy errors are fixed strings; judge JSON errors map to codes; the audit allows only an `id128` whitelist and digests.
- **Judge / LLM01:** fresh 128-bit CSPRNG nonce per window, case-insensitive nonce check against the text, pinned templates and rubrics, model-supplied `severity` stripped, strict reply schema, `callId` regex-checked, severity computed in code.
- **LLM05 (`checkOutput`):** 90 exfiltration vectors gave identical TS and Python results; the only misses are the documented SEC-3 cases. The default policy denies every URL.
- **ReDoS:** `redactSecrets`, `checkOutput`, `sanitizeMarkdownText`, `normalize` and `scanRules` fuzzed in both runtimes (55 single-seed and 25 compound inputs at 100 kB and 400 kB): linear growth; worst ≈ 1.1 s at 400 kB in Python (accepted P-2).
- **Unicode smuggling:** tag characters, bidi controls, variation selectors, U+200B, U+3164 and U+115F inside words are removed. Result: M-3 only.
- **`tool_policy` (LLM06):** deny by default with `deny > approve > allow`; arguments snapshotted, reserved keys rejected; `deny_if` uses `Object.hasOwn`; local `$ref` only; O(T·P) glob matcher; `verifyApproval` compares the canonical hash in constant time and forbids self-approval.
- **Policy and rule YAML:** SafeLoader subclasses; policies also reject aliases, anchors and tags and bound depth and node count; rule-pack subprocess probes run with a fixed argv and data over stdin.
- **CI workflow:** `push` / `pull_request` triggers only; `permissions: contents: read`; `persist-credentials: false`; actions pinned to full SHAs; no `github.event` interpolation; `shell: bash` default; the promptfoo patch checks file hashes before and after. Result: C-1, M-1, L-1.
- **Docker image:** multi-stage, base pinned by digest, hash-locked installs, wheel installed with `--no-deps --no-index`, pip/setuptools/wheel removed, uid 10001, allowlist `.dockerignore`. Result: L-2, M-2. No container scanner ran (Q-1 and the NOT_RUN parts).
- **Supply chain:** root npm dependencies pinned exactly with no install scripts; `eval/` installs with `--ignore-scripts`. Result: C-1, M-1.
- **Dependencies without a public advisory:** none found.

## 5. Tree drift

Between 17:29 and 17:41 other processes (task 001-24 and 001-26 developers) modified `.github/workflows/ci.yml`, `README.md`, `assets/unicode/divergent-codepoints.json`, `docs/issues/q-5-*.md`, `scripts/{run-parity.mjs, smoke-install-py.sh, smoke-install-ts.sh, .AGENTS.md}`, several `ts/test/*` and `python/tests/*` files, and rebuilt `dist/`. Shipped sources did not change after the scan; in-scope changes (CI and scripts) were re-reviewed at their current state.

## 6. Unfinished parts

The `iac` (checkov) and `iac-misconfig` (trivy) scan slots did not run: neither tool is installed on the audit host. They remain NOT_RUN; see §7.

## 7. Remediation

Remediation iteration 1 (2026-11-30). The orchestrator verified C-1 independently before fixing it:
`.venv` pip 26.2.1 vendored `certifi==2026.6.17` whose `cacert.pem` contains `emSign ECC Root CA - G3`;
`pip-audit` reports PYSEC-2026-4320 / GHSA-6q48-6c7w-9gw2 for that version (fix 2026.10.18); the
`pip-26.3-py3-none-any.whl` downloaded from PyPI has sha256
`f3b60b20ffaadd4415ed7957212a38ac63fa4c5fa375bd0f4a797777940fad13` and vendors `certifi==2026.10.23`
without that root.

| Finding | Status | Change |
| --- | --- | --- |
| C-1 | **Fixed** | `scripts/requirements-pip.lock` pins `pip==26.3` by hash. In `.github/workflows/ci.yml` each of the 7 `python -m venv` steps is followed immediately by `<venv>/bin/python -m pip install --require-hashes --only-binary=:all: -r scripts/requirements-pip.lock`; no pip runs outside such a venv. `scripts/smoke-install-py.sh` does the same for every venv and builds with `python -m build --no-isolation` in a venv holding the hash-locked `docker/requirements-build.lock`. `ts/test/ci-workflow.test.mjs` test "C-1: …" enforces both (mutation-checked by the 001-26 reviewer). The local `.venv` was upgraded to pip 26.3. |
| M-1 | Open | KNOWN_ISSUES SEC-9; BACKLOG WI-13. |
| M-2 | Documented | KNOWN_ISSUES SEC-10; BACKLOG WI-14. README `docker run` example now sets `INGUARD_TOKENIZER_SHA256` and tells operators to always set it. |
| M-3 | Open | KNOWN_ISSUES SEC-11; BACKLOG WI-15. |
| L-1 | Documented | KNOWN_ISSUES SEC-12. |
| L-2 | Documented | KNOWN_ISSUES SEC-13; BACKLOG WI-17. |
| L-3 | Documented | KNOWN_ISSUES SEC-14; BACKLOG WI-17. |
| L-4 | By design (R-04) | KNOWN_ISSUES SEC-15. |
| I-1 | Documented | KNOWN_ISSUES SEC-16; README section "Fail-open settings". |
| I-2, I-3 | Backlog | BACKLOG WI-16. |
| I-4 | Noted | Tool hygiene of the audit scanner; the project `.venv` was audited separately (see the release gate). |
| Scan slots `iac`, `iac-misconfig` | **NOT_RUN** | checkov and trivy are not installed on the audit host; KNOWN_ISSUES Q-7. |

**Verdict after remediation:** 0 true-positive CRITICAL, 0 HIGH, 0 unmitigated advisories in the
audited scope. The TASK §6 gate ("0 CRITICAL/HIGH, zero unmitigated advisories") is met for the
scanned and manually reviewed scope. The scan is **incomplete** (`scan_status: NOT_RUN` for the two
IaC slots): the Dockerfile and the workflow were reviewed by hand only, and the operator decides
whether to accept that or run checkov and trivy first (Q-7).

```json
{"audit_status": "PASS_WITH_NOT_RUN_SLOTS", "scan_status": "NOT_RUN", "has_critical_issues": false, "critical_count": 0, "high_count": 0, "remediation_iterations": 1}
```

## Addendum A: first CI run of the IaC scan slots (TASK 002, Task 002-27b)

This addendum follows the JSON footer above, which records the original audit and stays unchanged.

| Item | Value |
| --- | --- |
| Date | 2026-12-02 |
| CI run | `46981773960` on `80a61a5`, all 17 jobs green |
| Job | `gate 9 - IaC scan (checkov, trivy)`, `ubuntu-24.04`, image `20261122.23` |
| checkov | `3.4.7`, hash-locked in `ci/locks/checkov.lock` |
| Trivy | `0.76.2`, sha256 from `ci/tools.sha256` |
| cosign | `3.1.6`; `verify-blob` of the Trivy checksum file: `Verified OK` |
| Slot `iac` (checkov) | **RAN**, 0 failed checks |
| Slot `iac-misconfig` (Trivy) | **RAN**, 0 HIGH / CRITICAL misconfigurations |

Details:

- checkov `dockerfile`: 74 passed, 0 failed, 1 skipped. checkov `github_actions`: 416 passed, 0
  failed, 0 skipped. A pinned `jq` proof requires that both check types ran checks.
- Trivy over `docker/sidecar.Dockerfile`: 0 HIGH / CRITICAL. A pinned `jq` proof requires
  `MisconfSummary.Successes > 0` for the Dockerfile target.
- Suppressions: checkov `CKV_DOCKER_7` on `docker/sidecar.Dockerfile` line 18. The inline reason:
  `FROM` uses `ARG PYTHON_IMAGE`, pinned by sha256 digest, and checkov reads `FROM` before the
  `ARG` substitution. `.trivyignore.yaml` has no entries.
- Trivy `0.76.2` has no scanner for GitHub workflow files (its `--misconfig-scanners` list has
  none), so its run over `.github/workflows` reports the target as not scanned. checkov
  `github_actions` is the scanner of record for `ci.yml`.

Result: 0 failed checks and 0 HIGH / CRITICAL misconfigurations in the two IaC slots. The §7 row
"Scan slots `iac`, `iac-misconfig`: NOT_RUN" describes the audit host. From this run on, gate 9
runs both slots on every pull request.
