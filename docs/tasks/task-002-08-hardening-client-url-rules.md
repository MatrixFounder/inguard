# Task 002-08: Client URL Rules and `expectedModelSha256`

## Use Case Connection

- UC-1: Operator deploys the sidecar
- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- RTM: R-03

<!-- contract:goal -->

## Task Goal

Implement the rule C-10 classifier and the construction-time URL rule in both detector clients of
both runtimes, and the `expectedModelSha256` check, so that every `corpus/detector_urls.json`
vector yields its expected outcome.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/_loopback.ts` and `python/inguard/_loopback.py`

Replace both stubs with rule C-10 of
[interfaces-and-contract-rules.md](../architectures/interfaces-and-contract-rules.md):

1. Scheme: text before the first `:`, ASCII-lowercased, is `http` or `https`; the remainder
   starts with `//`. Otherwise: static defect.
2. Authority: text after `//` up to the first `/`, `?`, or `#`. A `@` in it, or `\` anywhere in
   the URL: static defect.
3. Host and port: a `[` authority takes the host up to `]`; the rest is empty or `:` + digits.
   Otherwise the host ends at the first `:`. Any other shape is non-loopback.
4. Loopback hosts: `localhost` (ASCII case-insensitive, no trailing dot); a dotted quad of four
   decimal octets `0..255`, no leading zeros, first octet `127`; `[::1]` or
   `[0:0:0:0:0:0:0:1]` (hex case-insensitive). `isLoopbackBindHost` accepts the two IPv6 forms
   without brackets and rejects bracketed ones.
5. Parser agreement: a step-4 loopback host counts only if the runtime parser agrees.
   - TS: lowercased `new URL(url).hostname` is `localhost`, a dotted quad with first octet `127`,
     or `[::1]`.
   - Python: lowercased `httpx.URL(url).host` is `localhost`, a dotted quad with first octet
     `127`, or `::1`.
   - A parser exception: static defect.
6. Every other host is non-loopback. No DNS lookup, no library `is_loopback`.

`classifyDetectorUrl` returns `rejected` for a static defect, and for `http:` with a non-loopback
host unless `allowInsecureHttp` is `true`.

#### Carried from the Task 002-03 code review (round 3)

- R3-m1: `URL_BAD_CHARS` now includes every lone surrogate `U+D800..U+DFFF` (amended C-10).
  Implement it in both classifiers and add the vector `https://example.com/` + `\ud800`,
  expected `rejected`, to `corpus/detector_urls.json` and both `REQUIRED_URLS` lists.
- R3-m2: the public option stays `allowInsecureHttp?: boolean` (TS); the classifier parameter is
  `unknown`. The interface block and C-10 now say so; keep `detector-urls.test.mjs` pinning
  `boolean` on the public option.

#### File: `ts/src/detectors/http.ts`

- `sidecarTokenizer(opts)` and `httpDetector(opts)` call `classifyDetectorUrl(opts.url,
  {allowInsecureHttp: opts.allowInsecureHttp === true})` first; `rejected` throws `TypeError`.
- A non-boolean `allowInsecureHttp` throws `TypeError`.
- `expectedModelSha256`: both constructors call `checkExpectedModelSha256`
  (`ts/src/detectors/_options.ts`, Task 002-03). A value that does not match `^[0-9a-f]{64}$`
  throws `TypeError`; no trimming, no case folding.
- When set, every response of a public call whose `model_sha256` differs yields
  `tokenizer_error` (tokenizer) / `sidecar_error` (detector) and no findings.

#### File: `python/inguard/detectors/http.py`

- `SidecarTokenizer.__init__` and `HttpDetector.__init__` apply the same rules and raise
  `ValueError`; the digest check is `check_expected_model_sha256` of
  `python/inguard/detectors/_options.py`.
- The response comparison mirrors TS.

#### File: `ts/test/detector-urls.test.mjs` and `python/tests/test_detector_urls.py`

- Assert `expected` for every vector (URL section through both constructors; host section
  through `isLoopbackBindHost` / `is_loopback_bind_host`).

#### File: `ts/src/detectors/_options.ts` and `python/inguard/detectors/_options.py`

- Replace the `checkExpectedModelSha256` / `check_expected_model_sha256` stub with the rule
  above. `checkRevision` and `checkMaxTokens` stay stubs (Task 002-13).

#### File: `ts/test/detector-options.test.mjs` and `python/tests/test_detector_options.py`

- For every `expected_model_sha256` vector of `corpus/detector_options.json`: the validator
  verdict and the construction of the named client both equal `expected`.

#### File: `ts/test/detectors-http.test.mjs` and `python/tests/test_detectors_http.py`

- Existing tests that build a client on a remote `http:` URL pass `allowInsecureHttp` or move
  to loopback.
- Tests that expected a per-call `sidecar_error` / `tokenizer_error` for a static defect now
  expect the construction error (AC-3.7).

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the URL rule, the opt-in, and the digest option.

### Component Integration

The per-call `endpoint === null` path stays as defence; construction makes it unreachable. Task
002-09 calls `is_loopback_bind_host` from the sidecar CLI.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-3.8):** `corpus/detector_urls.json` in both runtimes and `run-parity`.
   - Expected Result: every URL vector equals `expected` for both clients; every host vector
     equals `expected`; parity `diffs=0`.
   - Fails when step 4 accepts a non-canonical form such as `127.1` or `localhost.`.
2. **TC-E2E-02 (AC-3.9):** mocked sidecar returns `model_sha256` = `"b" * 64`; the client is built
   with `expectedModelSha256` = `"a" * 64`.
   - Expected Result: `httpDetector` yields `sidecar_error` and zero findings; `sidecarTokenizer`
     raises `TokenizerError('tokenizer_error')`. Fails when the comparison is removed.

### Unit Tests

1. **TC-UNIT-01 (AC-3.7):** each static defect throws `TypeError` / `ValueError` at
   construction; with `allowInsecureHttp: true` only `http://10.0.0.5` constructs.
2. **TC-UNIT-02 (AC-3.9):** the `expected_model_sha256` vectors of
   `corpus/detector_options.json` in both runtimes and `run-parity`.
   - Expected Result: verdict and construction equal `expected`; parity `diffs=0`. Fails when the
     check trims or lowercases the value.
3. **TC-UNIT-03:** `https://example.com` and `http://127.0.0.1:8080` construct unchanged.
4. **TC-UNIT-04:** step 5 as an internal function of the parser host.
   - Input Data: parser hosts `127.0.0.1.evil.com`, `[::ffff:7f00:1]`, `example.com`.
   - Expected Result: no agreement for any of them. Fails when step 5 is removed.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs` (the live sidecar URL of gate 5 is loopback `http:`)

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-3.7: static defects are construction errors in both clients of both runtimes; the
  opt-in waives only remote `http:`.
- [ ] AC-3.8: every vector of `corpus/detector_urls.json` yields `expected` in both runtimes.
- [ ] AC-3.9: TC-E2E-02 and TC-UNIT-02 pass in both runtimes.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[HARDENING]`, `tdd-strict`: TC-E2E-01 with the target outcomes is the first failing test.

**Why construction time.** A per-call `sidecar_error` is A1-overridable; with
`on_detector_error: pass` it ends in `pass` with no L2 stage (TASK D-8, SEC-16).
