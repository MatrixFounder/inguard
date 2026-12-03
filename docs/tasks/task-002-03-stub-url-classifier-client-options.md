# Task 002-03: Loopback Classifier, Option Validators, and Detector Corpora (Stubs)

## Use Case Connection

- UC-1: Operator deploys the sidecar
- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- RTM: R-03, R-06

<!-- contract:goal -->

## Task Goal

Add the loopback classifier, the option validators, and two shared corpora as stubs, so that
both runtimes return identical stub results on every URL, host, and option vector.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/_loopback.ts` — internal leaf module, not in the package `exports` map.
  - `export type UrlVerdict = 'allowed' | 'rejected'`.
  - `export function classifyDetectorUrl(url, opts): UrlVerdict` with `url: string` and
    `opts: { allowInsecureHttp: boolean }` — stub returns `'allowed'`.
  - `export function isLoopbackBindHost(host: string): boolean` — stub returns `false`.
  - Docstrings state the rule C-10 grammar that Task 002-08 implements.
- `python/inguard/_loopback.py` — the Python twin.
  - `classify_detector_url(url: str, *, allow_insecure_http: bool)` returns
    `Literal["allowed", "rejected"]` — stub returns `"allowed"`.
  - `is_loopback_bind_host(host: str) -> bool` — stub returns `False`.
- `ts/src/detectors/_options.ts` — internal module of option validators (rule C-10, C-11).
  - `checkRevision(value: unknown): void`, `checkMaxTokens(value: unknown): void`,
    `checkExpectedModelSha256(value: unknown): void`; each throws `TypeError` on a bad value.
  - Stub: every function returns without throwing.
- `python/inguard/detectors/_options.py` — `check_revision`, `check_max_tokens`,
  `check_expected_model_sha256`, each raising `ValueError`; stub: no raise.
- `corpus/detector_urls.json` — two sections with target outcomes.
  - `urls`: `{id, url, allow_insecure_http, expected: "allowed" | "rejected"}`.
  - `hosts`: `{id, host, expected: "loopback" | "non-loopback"}`.
- `corpus/detector_options.json` — `{"vectors": [{id, constructor, option, value, expected}]}`.
  - `constructor` is `llm_judge`, `http_detector`, or `sidecar_tokenizer`.
  - `option` is `revision`, `max_tokens`, or `expected_model_sha256`.
  - `expected` is `accepted` or `rejected`.
- `ts/test/detector-urls.test.mjs`, `python/tests/test_detector_urls.py`,
  `ts/test/detector-options.test.mjs`, `python/tests/test_detector_options.py` — corpus tests.

### Vectors of `corpus/detector_urls.json`

- Loopback forms of rule C-10 step 4: `http://localhost`, `http://LOCALHOST:8080`,
  `http://127.0.0.1:8080`, `http://127.255.0.1`, `http://[::1]:8080`,
  `http://[0:0:0:0:0:0:0:1]`, `HTTPS://Localhost`.
- Non-loopback forms of step 6: `http://127.1`, `http://0x7f.0.0.1`, `http://2130706433`,
  `http://0177.0.0.1`, `http://localhost.`, `http://[::ffff:127.0.0.1]`, `http://0.0.0.0`,
  `http://127.0.0.1.evil.com`.
- AC-3.8 forms: `http://10.0.0.5`, `HTTP://10.0.0.5`, `https://example.com`.
- One vector per static defect of AC-3.7: `ftp://127.0.0.1`, `http://user@127.0.0.1`,
  `http://127.0.0.1\x`, an unparsable URL such as `http://[::1`.
- Opt-in vectors: `http://10.0.0.5` with `allow_insecure_http: true` is `allowed`;
  `ftp://10.0.0.5` and `http://u@10.0.0.5` with the opt-in stay `rejected`.
- `hosts`: `localhost`, `LOCALHOST`, `127.0.0.1`, `::1`, `0:0:0:0:0:0:0:1` are `loopback`;
  `[::1]`, `0.0.0.0`, `::`, `127.1`, `localhost.`, the empty string are `non-loopback`.

### Vectors of `corpus/detector_options.json`

- `revision` on `llm_judge` and `http_detector` (AC-6.7):
  - accepted: `"r1"`; a string of 128 code points that holds astral characters;
  - rejected: `""`; 129 code points; `"a\u2028b"`; `"a\u001cb"` (Python `splitlines()` splits
    it, JS does not); `"a\nb"`; `"a\u200bb"`.
- `max_tokens` on `llm_judge` and `http_detector` (AC-6.7):
  - accepted: `1024`;
  - rejected: `0`, `-1`, `1.5`, `true`, `"5"`.
- `expected_model_sha256` on `http_detector` and `sidecar_tokenizer` (AC-3.9):
  - accepted: 64 lowercase hex characters;
  - rejected: 64 uppercase hex characters; a leading space before 64 lowercase hex characters;
    63 hex characters; the number `123`.

### Changes in Existing Files

#### File: `ts/src/detectors/http.ts`

- `SidecarTokenizerOptions` adds `allowInsecureHttp?: boolean` and `expectedModelSha256?: string`;
  `HttpDetectorOptions` inherits them (ARCHITECTURE §5.1).

#### File: `python/inguard/detectors/http.py`

- `SidecarTokenizer.__init__` and `HttpDetector.__init__` add keyword parameters
  `allow_insecure_http: bool = False` and `expected_model_sha256: str | None = None`.
- The stub stores both values; no behaviour changes.

#### File: `ts/test/parity-runner.mjs` and `python/tests/parity_runner.py`

- New evaluator `detector_urls`.
  - URL vector: construct `httpDetector` and `sidecarTokenizer` with the URL and the opt-in;
    output `{http_detector, sidecar_tokenizer}`, each `allowed` or `rejected` (throw).
  - Host vector: output `{verdict}` from `isLoopbackBindHost` / `is_loopback_bind_host`.
- New evaluator `detector_options`: per vector, `{verdict}` from the validator of `option`,
  `accepted` or `rejected` (throw).
- The TS runner imports `dist/esm/_loopback.js` and `dist/esm/detectors/_options.js` directly,
  as it does for `_canonical`.

#### File: `scripts/run-parity.mjs` and `ts/test/parity.test.mjs`

- `CORPORA` adds `detector_urls` and `detector_options`. The pins are recomputed from the run
  after rebasing (PLAN rule 4).

### Component Integration

- Task 002-08 replaces the classifier stubs and `checkExpectedModelSha256`, and wires them into
  both client constructors.
- Task 002-09 wires the host rule into the sidecar CLI.
- Task 002-13 replaces `checkRevision` and `checkMaxTokens` and wires them into `llmJudge` and
  `httpDetector`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** both runtimes evaluate `corpus/detector_urls.json`; `run-parity` compares them.
   - Expected Result: every URL vector constructs both clients (`allowed`); every host vector is
     `non-loopback`; parity `diffs=0`.
   - Note: the stub stage asserts the stub values. Task 002-08 asserts `expected`.
2. **TC-E2E-02:** both runtimes evaluate `corpus/detector_options.json` through the validators.
   - Expected Result: every vector is `accepted`; parity `diffs=0`.
   - Note: Tasks 002-08 and 002-13 assert `expected`.

### Unit Tests

1. **TC-UNIT-01:** corpus coverage of both files.
   - Expected Result: every form listed above is present once; ids are unique; `expected` is in
     the closed set. Fails when a required form is missing.
2. **TC-UNIT-02:** option surface.
   - Expected Result: TS constructors accept `allowInsecureHttp` and `expectedModelSha256`;
     Python constructors accept `allow_insecure_http` and `expected_model_sha256`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

> **Amended 2026-12-01 (code review rounds 1–2, C-10 amendments 1–2).** The vector lists above
> describe the round-1 corpus. The authoritative set is the amended rule C-10
> (`docs/architectures/interfaces-and-contract-rules.md`). It requires isolating vectors for S1, S2,
> S4, S5, S7, S8, S9 and S10, and mutant-killing vectors for S3 and S6. It also requires the strict
> opt-in type vectors and the `--host` loopback set. Both tests pin every required vector with its
> `expected`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] Stub modules, validators, and options exist in both runtimes with the signatures above.
- [x] `corpus/detector_urls.json` holds every vector form named in AC-3.8 and rule C-10.
- [x] `corpus/detector_options.json` holds every vector listed above.
- [x] TC-E2E-01, TC-E2E-02, and the unit tests pass on the stubs; parity pins match.
- [x] No infrastructure, container, or hardening file is touched.
- [x] Full regression passes; `.AGENTS.md` files of `ts/src`, `python/inguard`, and the test
  directories updated.

## Notes

`[STUB CREATION]` task.

**Why a leaf module.** The sidecar CLI and both clients use one grammar (AD-1). A leaf module
under `inguard` keeps the sidecar from importing the detector package.

**Why the runner calls the validators.** The validators are pure functions. Their parity holds at
the stub stage and after the logic tasks; the per-runtime tests of Tasks 002-08 and 002-13 run the
same vectors through the constructors.
