# 10. Deployment and CI/CD

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

## 10.1. Environments

| Environment | Library install | Sidecar model | Network policy |
| --- | --- | --- | --- |
| Local dev | editable TS/Python workspace | synthetic ONNX test fixture | offline (`HF_HUB_OFFLINE=1`) |
| CI (GitHub Actions) | isolated tarball + wheel + sdist smoke; every Python install hash-locked | synthetic ONNX fixture in pytest | `docker --network=none` + deny proxy |
| CI arm64 (`ubuntu-24.04-arm`) | hash-locked cp312 closure with aarch64 hashes | synthetic ONNX fixture, native image build | `docker --network=none` |
| Staging / Production | consumer pins git tag or tarball | read-only mirror of Horizon base `@678a931` | topology (a), (b), or (c) below; zero hub egress |

**Supported sidecar topologies.** The sidecar has no TLS listener. WI-17, an operator decision,
rejects `http:` to a non-loopback host unless the caller opts in; D-8 moves that check to
construction time. "Internal HTTP only" is therefore not a supported topology on its own.

- (a) Same pod or host: loopback bind, client URL `http://127.0.0.1:<port>`, no token.
- (b) TLS terminated by a proxy or service mesh: client URL `https:`, token on the proxy hop.
- (c) `allowInsecureHttp` on a trusted network: remote `http:`, token sent in clear text.

The README describes the three topologies.

## 10.2. CI/CD Pipeline (`.github/workflows/ci.yml`)

1. **Schema & Asset Pin Verification:** validate all nine runtime `schemas/*.schema.json` (and
   the `corpus/schemas.json` vectors), `templates.sha256`, `rubrics.sha256` (both rubric
   revisions), and default v1 policy (`no stop`).
2. **TypeScript Build & Isolated Install (`Node >= 22`):** compile ESM + CJS with `tsc` +
   `emit-pkg-markers.mjs`, run `node --test`, test `npm pack` and `npm install git+file://...`
   under both ESM and CJS in an isolated temp directory.
3. **Python Build & Isolated Wheel/Sdist Smoke (`Python >= 3.12`):** run `pytest` (unit, parity,
   synthetic ONNX sidecar) and build wheel and sdist via `python -m build`. Install both the `.whl`
   and `.tar.gz` sdist in isolated temp directories outside the repo tree and verify bundled
   `schemas/` and `assets/` load. `schemas/archive/` must be absent from the wheel, the sdist,
   and the npm tarball (isolated install smoke). The `Requires-Dist` entries of the built wheel
   equal the `pyproject.toml` dependency lists (a test replaces the resolution the smoke no
   longer performs).
4. **Dual-Runtime Rule Linter:** run `lintRulePack` (portable dialect + ReDoS probes) in BOTH TS
   and Python across `assets/rules/`.
5. **Cross-Runtime Parity Gate:** assert TS and Python emit identical `Decision`, code-point spans,
   `AuditRecord` fields, `secrets.cuts`, `checkOutput` findings, `tool_policy` verdicts, and RFC
   8785 SHA-256 digests on every vector in `corpus/`. The job also builds a byte-level BPE fixture
   and runs the live BPE tests of both runtimes on it (`ts/test/sidecar-bpe.test.mjs`,
   `python/tests/test_sidecar_bpe.py`, Task 002-22); each test starts its own sidecar on port 0.
6. **Dependency Advisory Gate:** run `npm audit --audit-level=high` and `pip-audit`, failing on any
   unmitigated `CRITICAL`/`HIGH` advisory.
7. **Offline Eval (`promptfoo 0.126.0`):** run inside `docker run --network=none` (loopback `lo` up
   inside the container, avoiding Ubuntu 24.04 AppArmor `unshare` blocks) with
   `PROMPTFOO_DISABLE_TELEMETRY=1`, `PROMPTFOO_DISABLE_REMOTE_GENERATION=true`,
   `PROMPTFOO_DISABLE_UPDATE=1`, and `PROMPTFOO_DISABLE_SHARING=1`. Point `HTTP_PROXY`/`HTTPS_PROXY`
   at a local loopback logging deny stub that fails CI on any attempt to reach `*.promptfoo.app` or
   `*.promptfoo.dev`. `promptfoo 0.126.0` sends one `telemetry disabled` event to
   `r.promptfoo.app` even with `PROMPTFOO_DISABLE_TELEMETRY=1`; after `npm ci --prefix eval`,
   `eval/patch-promptfoo.mjs` verifies the sha256 of the four affected `dist` files and replaces
   that call with a no-op (decision 2026-11-30, owner), so the deny stub sees zero requests. The
   promptfoo run is a smoke and empty-response gate; the regression gate is
   `node eval/make-baseline.mjs --check` plus the eval-kit test suites.
8. **Sidecar Container Smoke:** `docker/test-sidecar-container.sh` builds the image and runs it
   `--network=none --read-only --cap-drop=ALL` with a 32-character token that the client sends.
   A second run sets `INGUARD_PORT=9090` and must reach `healthy` on that port. After the last
   assertion the script runs `docker stop`, asserts `State.ExitCode == 0` and a stop under the
   10 s kill timeout. The fixture tokenizer digest comes from `INGUARD_TOKENIZER_SHA256`, never
   from the opt-out. The job generates the image SBOM (below).
9. **IaC Scan (new):** `checkov` and `trivy config` over `docker/sidecar.Dockerfile` and
   `.github/workflows/ci.yml`.
10. **arm64 Container Smoke (new):** the same smoke script on `ubuntu-24.04-arm`, native build
   (job `container-arm64`, Task 002-30). The job installs the same hash-locked venv as gate 8 and
   is pinned step by step. A structural test rejects a `--platform` or `DOCKER_DEFAULT_PLATFORM`
   override in the script and the Dockerfile, and checks that every pin of both aarch64 locks has
   a hashed pure or cp312 / abi3 manylinux aarch64 wheel. An unavailable runner label shows as a
   job that stays queued; `timeout-minutes` does not end a queued job.
11. **npm SBOM (new):** CycloneDX SBOM of the npm package.

**Hash-locked installs (AD-11).** Every `pip install` in `ci.yml` and
`scripts/smoke-install-py.sh` reads a committed lock with `--require-hashes
--only-binary=:all:`. One form is allowed without a lock: the project itself,
`--no-deps --no-index --no-build-isolation`, installed after the locks and after
`docker/requirements-build.lock` (editable checkout, locally built wheel, or locally built sdist).
`ts/test/ci-workflow.test.mjs` asserts this for every `pip install` line, including the lines that
install `'.[sidecar]'`, `-e .`, and `"$target"`, and fails on a bare specifier. `docker/generate-locks.py`
emits every lock; `Requires-Python` markers and platform tags are fixed per lock.

| Lock | Platform | Consumers |
| --- | --- | --- |
| `scripts/requirements-pip.lock` | any | pip bootstrap of every venv |
| `docker/requirements-build.lock` | any | image builder; sdist smoke; `--no-build-isolation` installs |
| `docker/requirements-sidecar.lock` | cp312, linux x86_64 + aarch64 | image runtime; gate 6 `.[sidecar]` environment |
| `ci/locks/dev-cp312.lock` | cp312, linux x86_64 + aarch64 | `.[sidecar,dev]`: gates 2, 3, 5, 8, arm64 job |
| `ci/locks/dev-cp314.lock` | cp314, linux x86_64 | `.[sidecar,dev]`: Python 3.14 entries of gates 3 and 5 |
| `ci/locks/core-cp312.lock`, `core-cp314.lock` | cp312 / cp314, linux x86_64 | core `.` closure: gate 4, base sdist smoke |
| `ci/locks/pip-audit.lock` | cp312, linux x86_64 | gate 6 audit environment |
| `ci/locks/checkov.lock` | cp312, linux x86_64 | gate 9 |

The unicode job (gate 3) installs nothing: it runs the standard library only, so it needs no lock.
A Python test (WI-7) checks, without network, that every pin of `docker/requirements-*.lock` and
`ci/locks/*.lock` satisfies the `pyproject.toml` specifier of its package and that every entry has
at least one hash. It fails when a pin leaves its bound or a hash is removed. Closure and
platform correctness are enforced at install time by `--require-hashes`; the test does not claim
them.

**IaC scanners (AD-11).**

- `checkov`: installed from `ci/locks/checkov.lock`. Command: `checkov -f docker/sidecar.Dockerfile
  -f .github/workflows/ci.yml --framework dockerfile github_actions --skip-download --compact
  --quiet -o cli -o json --output-file-path console,"$RUNNER_TEMP/checkov-results.json"`, with
  step env `CKV_SKIP_PACKAGE_UPDATE_CHECK: 'true'`. Any failed check fails the job; open-source
  checkov assigns no severity.
- checkov `3.4.7` drops a workflow that fails its bundled GitHub Actions schema without any
  output, and exits `0` for it (Task 002-27b review, B-1). Two rules guard against it. `ci.yml`
  keeps `concurrency.cancel-in-progress` a literal boolean: an expression there fails the schema's
  `oneOf`. A pinned `jq -e` line after checkov requires the JSON report to hold both check types,
  `dockerfile` and `github_actions`, each with at least one passed or failed check.
- `trivy`: installed by `scripts/install-trivy.sh` from the release tarball
  `trivy_0.76.2_Linux-64bit.tar.gz`.
  1. The tarball sha256 and the checksum-file sha256 are compared with `ci/tools.sha256`.
  2. `cosign verify-blob` checks the sigstore bundle of the checksum file against the Trivy
     release workflow identity at tag `v0.76.2`. The identity is an exact string or the anchored
     regexp `^https://github\.com/aquasecurity/trivy/\.github/workflows/[^@]+@refs/tags/v0\.76\.2$`;
     the developer takes the workflow file name from the bundle certificate. If a release ships
     `.sig` and `.pem` files instead of a bundle, the command uses `--signature` and
     `--certificate`.
  3. The tarball digest must appear in the verified checksum file.
  4. Command, once for `docker` and once for `.github/workflows`: `trivy config --exit-code 1
     --severity HIGH,CRITICAL --skip-check-update --skip-version-check --disable-telemetry
     --cache-dir "$RUNNER_TEMP/trivy-cache" --config "" --ignorefile .trivyignore.yaml --quiet
     <path>`. HIGH or CRITICAL fails the job. `--config ""` loads no `trivy.yaml` (Trivy `0.76.2`:
     an empty path disables loading; a missing non-empty path is an error). The cache directory
     does not exist before the scan, so Trivy uses the checks embedded in the binary; an existing
     `<cache>/policy/content` would replace them. The
     step starts with `test ! -e "$RUNNER_TEMP/trivy-cache"`. The `docker` scan also writes
     `--format json --output "$RUNNER_TEMP/trivy-docker.json"`, and a pinned `jq -e` line requires
     `MisconfSummary.Successes > 0` for the `sidecar.Dockerfile` target, so a scan that ran no check
     fails the job. The installer scripts may not create a cache path (structural test).
- `cosign`: installed by `scripts/install-cosign.sh`, release binary `3.1.6`, sha256 from
  `ci/tools.sha256`. The command is `verify-blob --bundle <file> --certificate-identity <the exact
  Trivy release workflow identity at the tag> --certificate-oidc-issuer
  https://token.actions.githubusercontent.com` (the exact string is used; the anchored regexp
  above is the fallback only if the identity cannot be read from the bundle). The test pins the
  exact argument list; `--insecure-*`, `--trusted-root`, `--offline`, `--private-infrastructure`
  and `-regexp` forms are rejected (Task 002-27a review, M-2).

- `ci/tools.sha256` digests come from the release checksum file
  (`trivy_0.76.2_checksums.txt`), cross-checked against the digest that the GitHub release API
  reports for each asset. A digest copied from one source only is not accepted. The `cosign`
  binary digest comes from the same two sources. Because both sources are served by the same
  release, a version bump also checks the publisher's signature at pin time and records it: the
  Trivy checksum file's sigstore bundle (identity above), and the `cosign-linux-amd64` sigstore
  bundle (identity `keyless@projectsigstore.iam.gserviceaccount.com`, issuer
  `https://accounts.google.com`), each chaining to the Fulcio root at its log time.
- Minimum release age for tool binaries: a release of `trivy` or `cosign` is at least 7 days old
  when a CI job first runs it (the commit that wires it into a job, Task 002-27b). `cosign`
  `3.1.6` was published on 2026-11-25 22:06 UTC and qualifies from 2026-12-02 22:06 UTC; `trivy`
  `0.76.2` was published on 2026-11-05 (Task 002-27a review, m-7).
- Minimum release age: every PyPI release in a lock, including the whole checkov closure, is at
  least 7 days old at lock time, or the previous release is pinned. The checkov lock pins `3.4.7`;
  `3.4.13` and `3.4.14` (2026-12-01) meet the rule on 2026-12-08 (SEC-18 schedules the recheck).
- Fallback if the checkov closure has a package without a wheel: pin a checkov release whose
  closure is binary-only. If none exists, the exception is recorded for that one package with the
  sdist hash and its build requirements in the lock; AC-1.2 then names the exception.
- No tag, no `latest`, no `curl | sh`, no `trivy-action`, no `setup-trivy`. Releases `v0.69.4`,
  `v0.69.5`, `v0.69.6` are excluded (advisory GHSA-69fq-xp46-6x23, compromise of 2026-03-19 to
  2026-03-22); the PR cites the advisory.
- Trivy ships its checks inside the binary; `--skip-check-update` stops the checks-bundle
  download. `trivy config` needs no vulnerability database. A step that downloads either fails
  review.
- Trivy has no scanner for GitHub workflow files (its `--misconfig-scanners` list has none), so
  the workflow run reports nothing; `checkov` `github_actions` covers the workflow. The audit
  addendum states this.
- Suppressions: `checkov` uses an inline `#checkov:skip=<id>:<reason>` comment, `trivy` uses
  `.trivyignore.yaml` entries with a `statement`. A test lists every suppression and fails when
  one has no reason.
- Gate 9 order: the scanner-config absence checks, checkov with the `jq` proof, the `cosign` and
  `trivy` installers, both Trivy scans, then the installer end-to-end test
  (`INGUARD_TEST_NETWORK=1`). No repository code runs between the config checks and the scans.
  The workflow-level `env` keys and the job-level `env` keys are pinned to an allowlist, so a
  `CKV_*` or `TRIVY_*` variable cannot switch a scanner's checks off.
- `docs/audit/security-001.md` gains an appended addendum with the first CI scan result; the
  `iac` and `iac-misconfig` slots read `RAN`. Existing sections and the JSON footer stay unchanged.
- The exact flags are fixed here; the developer confirms each against `--help` of the pinned
  version before commit and records any difference in the PR.

**SBOMs (AD-11).** Both are CycloneDX JSON artifacts. Each job asserts with `jq` that
`.bomFormat == "CycloneDX"` and `.components` is non-empty; the image SBOM also asserts that
`onnxruntime` is among `.components[].name`, and the npm SBOM asserts that the dev dependency
`typescript` is not.

| Artifact | Command | Job |
| --- | --- | --- |
| `sbom-npm.cdx.json` | `npm sbom --sbom-format cyclonedx --omit=dev` after `npm ci --ignore-scripts --no-audit` | gate 11 |
| `sbom-sidecar-image.cdx.json` | `docker save`, then `trivy image --input <tar> --format cyclonedx` plus the flags below | gate 8 |

Image SBOM flags: `--skip-version-check`, `--scanners license`, `--skip-db-update
--skip-java-db-update`, `--disable-telemetry`, an absent `--cache-dir` under `$RUNNER_TEMP`,
`--config ""`, and `--module-dir "$RUNNER_TEMP/trivy-cache/modules"`.
`trivy image` `0.76.2` accepts `vuln`, `misconfig`, `secret`, `license` and `crypto` and has no
`none`; `license` opens no vulnerability database and fetches no checks bundle, and the CycloneDX
output still lists the OS and Python packages (`onnxruntime` is asserted). The Java DB is opened
only for a `.jar`, `.war`, `.ear` or `.par` file; the image has none, and such a file would fail the
run (`--skip-java-db-update` on a first run). The step asserts that the cache directory and
`trivy.yaml` are absent before the run and that the cache holds only `fanal` after it. The
explicit `--module-dir` replaces the default module directory under `$HOME/.trivy` (or
`$XDG_DATA_HOME/.trivy`), so the step reads nothing there. The check is a run with an empty cache
directory: it must succeed and download nothing (Task 002-28).

Job `container` (gate 8) is pinned step by step: header, `uses` shapes, the venv and advisory
steps, the build step `bash docker/test-sidecar-container.sh`, the installers, the SBOM step, the
`jq` assertion and the upload. The structural test rejects any added, removed or changed step.
Every run step of `ci.yml` is also checked for lexical background forms (a bare `&`, `coproc`,
`disown`, process substitution, a detached container, the `nohup`, `setsid`, `systemd-run`, `at`
and `batch` wrappers). The only allowed `&` is the gate 5 sidecar start. An interpreter can still
spawn a detached child, so for gates 8, 9 and 11 the step pin is the control.

**npm installs (Q-17).** Every `npm ci` in `ci.yml` runs with `--no-audit` under a step
`timeout-minutes` of 10, or 15 where pip installs and the build share the step. A hung install
fails its step with a name instead of cancelling the job at the job timeout. Every npm call names
a canonical subcommand from a closed list (`ci`, `run`, `test`, `audit`, `sbom`), because npm
resolves aliases and unique prefixes such as `ic` or `install-cl` to a clean install.

**CI workflow structural tests (R-11).** `ts/test/ci-workflow.test.mjs` applies each of five
mutants to an in-memory copy of `ci.yml` and expects the structural test to fail:

- a neutered sidecar-latency assertion (`false &&`);
- an `exit 0` before the unicode `--check`;
- `unset NODE_USE_ENV_PROXY` inside the sandbox script;
- a partial neuter of the empty-fixture stats check;
- `github.event.*` passed through step `env:` into `eval`.

The gate 7 script moves from the `PF_SCRIPT` variable (`bash -c 'eval "$PF_SCRIPT"'`) to
`eval/pf-sandbox.sh`. Structural tests inspect that file. A rule forbids `eval` in any workflow
`run:` step. Further changes:

- Gate 4 steps exit non-zero when `assets/rules` holds no `*.yaml`.
- The gate 4 test skips with a stated reason without `CI` and fails with `CI` set.
- The C-1 test fails on `"$PY" -m build --no-isolation`.
- The sdist smoke takes `hatchling` from `docker/requirements-build.lock`.

**Job inventory.** The workflow has 17 jobs. They are gate 1, gate 2 (2 Node versions), gate 3
python (2), gate 3 unicode (3), gate 4, gate 5 (2), and gates 6 to 11. All 17 are green on the
pull request head before merge. The PR description lists each with its run id.

## 10.3. Configuration

| Variable | Component | Default | Purpose |
| --- | --- | --- | --- |
| `HF_HUB_OFFLINE` | sidecar | `1` (forced) | Blocks HuggingFace Hub network access |
| `ORT_DISABLE_TELEMETRY` | sidecar | `1` (forced) | Disables onnxruntime 1DS telemetry (otherwise uploads to `mobile.events.data.microsoft.com` from networked hosts) |
| `INGUARD_MODEL_DIR` | sidecar | required (CLI overrides) | Path to local read-only model directory |
| `INGUARD_MODEL_FILE` | sidecar | `onnx/model_quantized.onnx` | Contained relative path to ONNX file inside model dir |
| `INGUARD_MODEL_SHA256` | sidecar | Horizon base digest | Non-empty 64-hex ONNX digest; blank fails closed (note 1) |
| `INGUARD_TOKENIZER_SHA256` | sidecar | `DEFAULT_HORIZON_TOKENIZER_SHA256` | 64-hex digest of `tokenizer.json`; `unpinned` opts out (note 2) |
| `INGUARD_AUTH_TOKEN` | sidecar | unset | Bearer token, 32 or more characters; required for a non-loopback `--host` (note 3) |
| `INGUARD_ALLOW_UNAUTHENTICATED_BIND` | sidecar | unset (off) | `1` waives the token requirement for a non-loopback `--host` (note 4) |
| `INGUARD_PORT` | sidecar, Docker `HEALTHCHECK` | `8080` | TCP port when `--port` is absent (note 5) |
| `INGUARD_MAX_BODY_BYTES` | sidecar | `2097152` (2 MiB) | Max streamed payload before HTTP `413 {"error":"payload_too_large"}` (no `Connection: close`: the server discards the rest of the body so clients receive the `413`); invalid value fails startup `invalid_configuration` before the model loads |
| `INGUARD_MAX_WINDOWS` | sidecar | `128` | Max windows per `/v1/score` batch before HTTP `400` |
| `INGUARD_MAX_TOKENIZE_TEXTS` | sidecar | `256` | Max texts per `/v1/tokenize` batch before HTTP `400` |
| `INGUARD_MAX_CONCURRENCY` | sidecar | `1` | Max concurrent ONNX inference tasks (`asyncio.Semaphore`) |
| `INGUARD_REAL_MIRROR_DIR` | pytest (opt-in) | unset | Enables the real Horizon mirror test (note 6) |

**Notes to the table.**

1. A mismatch is `model_sha256_mismatch`. A blank or malformed value is the same code.
2. The value is trimmed and lowercased. `unpinned` disables the check and logs the WARNING event
   `tokenizer_pin_disabled`. An empty value or any other form fails `tokenizer_sha256_invalid`.
   A mismatch fails `tokenizer_sha256_mismatch`. A custom `INGUARD_MODEL_SHA256` does not unpin
   the tokenizer.
3. Constant-time bearer auth (`401 {"error":"unauthorized"}`, `WWW-Authenticate: Bearer`) on every
   route except exactly `/healthz` (route path = `path` minus `root_path`). The value must match
   RFC 6750 `b64token`. A non-empty value under 32 characters fails `invalid_configuration` on any
   host. An empty value counts as unset. More than one `Authorization` header gives `401`. Auth
   runs before the application reads the body (uvicorn may still read and discard it).
4. Logs the WARNING event `unauthenticated_bind_allowed` when it waives the check. Unset or empty
   is off. Any other value (`0`, `false`, `yes`) fails `invalid_configuration`. It does not waive
   the 32-character rule.
5. `--port` wins. Each value, when present, must match `^[1-9][0-9]{0,4}$` and be at most
   `65535`, else `invalid_configuration`; an overridden `INGUARD_PORT` is still validated. The image
   `CMD` no longer repeats the port.
6. `test_sidecar_real_mirror.py` expects the default tokenizer constant. CI does not run it.

**CLI flags.** `--model-dir` (overrides `INGUARD_MODEL_DIR`), `--host` (default `127.0.0.1`;
non-loopback needs a token or the opt-in), `--port` (read as a string, validated as above).

**Library options (not environment).**

| Option (TS / Python) | Component | Default | Purpose |
| --- | --- | --- | --- |
| `allowInsecureHttp` / `allow_insecure_http` | `httpDetector`, `sidecarTokenizer` | `false` | Allows `http:` to a non-loopback host; waives nothing else |
| `expectedModelSha256` / `expected_model_sha256` | same | unset | 64 lowercase hex; a response with another `model_sha256` yields `sidecar_error` / `tokenizer_error` |
| `maxUnits` / `max_units` | `detect`, `llmJudge.run` | `2` | Quote limit substituted for `{{MAX_UNITS}}`; `runGuard` passes `policy.span.max_units` |
| `revision`, `maxTokens` / `max_tokens` | `httpDetector`, `llmJudge` | model id or rubric id; `1024` | Validated at construction (rule C-11) |
| `TOKENIZER_SHA256_UNPINNED` (Python constant) | `SidecarConfig` | n/a | The string `unpinned` for embedders that build `SidecarConfig` directly |

## 10.4. Packaging and Distribution

- **Version:** `0.2.0` in `package.json`, `package-lock.json`, `pyproject.toml`, and any version
  constant in the sources; a test asserts equality (AD-12). The operator creates the `v0.2.0` tag
  after merge. Distribution stays git tag and local tarball (TASK 001 D-2); no npm or PyPI
  publishing.
- **CHANGELOG:** `CHANGELOG.md` has a `0.2.0` section. Its "Breaking changes" list gives each
  change with the consumer action:
  - sidecar token and bind rule;
  - client construction errors and `expectedModelSha256`;
  - tokenizer digest default, the opt-out, and the code change from `model_sha256_mismatch` to
    `tokenizer_sha256_mismatch`;
  - `detector_error`, `decision/2`, `audit/2`;
  - `wi63-v2`, the `Finding.source` change, and the `default-v1` `policy_sha256` change;
  - the re-measurement rule for the judge (AC-7.8);
  - YAML directive rejection and the strict portable YAML subset (rule C-13);
  - stricter construction errors and the new "malformed result" errors;
  - the `ValueError` move from `judge_error` to `judge_invalid`; every `ValueError` a transport
    raises is now `judge_invalid`, including a non-parse error;
  - widened and narrowed L1 matching, which can raise judge calls;
  - Python tool policy: one value per key (`tool_policy.check`, `verify_approval`);
  - static ReDoS check: delimiter-guarded repeats and the neighbour rule (Task 002-35);
  - static ReDoS check: cubic patterns rejected (SEC-19, Task 002-40).

  README links to the section and states the `0.1.0` -> `0.2.0` rule for stored documents
  (section 4.3). Outside "Breaking changes", the section records the `model_load_failed` detail
  `WindowExceedsMaxTokens` of a warm-up overflow.
- **Release artifact (TS):** tag `vX.Y.Z` in GitHub repo `inguard`; consumers install via
  `npm install git+https://github.com/<org>/inguard.git#vX.Y.Z` (`prepare` builds `dist/`) or
  prebuilt `npm pack` tarball (for `--ignore-scripts` environments).
- **Release artifact (Python):** consumers install via
  `pip install "git+https://github.com/<org>/inguard.git@vX.Y.Z"` or wheel/sdist with bundled
  `schemas/` and `assets/` (`inguard[sidecar]` extra for sidecar deployments).
- **Sidecar image:** built from `docker/sidecar.Dockerfile`: non-root `USER`, pinned base digest,
  pinned build tools, runtime dependencies from the hash-locked
  `docker/requirements-sidecar.lock` (`--require-hashes --only-binary=:all:`).
  - Run flags: `--read-only`, `--cap-drop=ALL`, `-v /mirror/horizon-678a931:/model:ro`, explicit
    `--memory` and `--cpus`, and `-e INGUARD_AUTH_TOKEN` (name only; the value of 32 or more
    characters comes from the shell).
  - `CMD` is `--model-dir /model --host 0.0.0.0`. It binds `0.0.0.0`, so a container without a
    token or the opt-in exits `auth_token_required`.
  - The port comes from `INGUARD_PORT`, which also feeds the `HEALTHCHECK`.
  - The base image reference `python:3.12-slim@sha256:<digest>` must be the multi-platform index
    digest, so one `ARG` serves amd64 and arm64. Gate 10 fails on a pull error otherwise.
  - The Hugging Face revision `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c` supplies the default
    digests.
- **Platforms:** the image is built and smoke-tested natively on linux/amd64 (gate 8) and
  linux/arm64 (gate 10). `docker/requirements-sidecar.lock` carries hashes for both. If the arm64
  runner is unavailable, a `buildx` + QEMU job on `ubuntu-24.04` replaces gate 10.

