# Task 002-37: README, CHANGELOG, and the ARCHITECTURE Check of the Feature Tasks

## Use Case Connection

- UC-1: Operator deploys the sidecar
- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- RTM: R-03, R-04, R-06, R-07, R-08, R-09, R-10, R-11, R-14

<!-- contract:goal -->

## Task Goal

Write the `0.2.0` CHANGELOG and README changes, so that a consumer finds each breaking change
with its action. The task also checks the ARCHITECTURE sections of its dependencies against the
code.

<!-- contract:changes -->

## Changes Description

### New Files

- `CHANGELOG.md` — section `0.2.0` with "Breaking changes"; each item names the consumer action
  (AC-14.4, ARCHITECTURE §10.4):
  1. sidecar token and bind rule; `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1` (R-03);
  2. client construction errors for static URL defects, `allowInsecureHttp`, and
     `expectedModelSha256` (R-03);
  3. tokenizer digest default, the `unpinned` opt-out, and the code change from
     `model_sha256_mismatch` to `tokenizer_sha256_mismatch` (R-04);
  4. `detector_error`, `inguard.decision/2`, `inguard.audit/2`, the archived `/1` schemas (R-05);
  5. switch `rubric` to `wi63-v2` to get the `max_units` limit; `Finding.source` reads
     `judge:wi63-v2`; the `default-v1` `policy_sha256` changes and `version` is `1.1.0` (R-07);
  6. the re-measurement rule of AC-7.8 (R-07);
  7. YAML directive rejection for policies and rule packs (R-09);
  8. stricter construction errors and the new runtime "malformed result" errors (R-06);
  9. a non-JSON `ValueError` from a transport moves from `judge_error` to `judge_invalid`; every
     transport `ValueError` maps there, a non-parse error included (R-06);
  10. widened L1 matching, which can raise judge calls (R-08).

  Also in `0.2.0`, outside "Breaking changes" (Task 002-04 review N-1): a sidecar warm-up window
  overflow at startup reports `model_load_failed` with `detail: "WindowExceedsMaxTokens"` instead
  of `window_exceeds_max_tokens`.

### Changes in Existing Files

#### File: `README.md`

- Sidecar section:
  - the three supported topologies (a), (b), (c) of ARCHITECTURE §10.1;
  - the bind guard belongs to the CLI; `create_app` embedders own bind and auth and still get
    the token-length rule (AC-3.5);
  - token of 32 or more characters from a cryptographic random source, for example
    `python -c 'import secrets; print(secrets.token_hex(32))'`;
  - `INGUARD_ALLOW_UNAUTHENTICATED_BIND`: only `1` enables it; `0`, `false`, and any other value
    fail startup (AC-3.3);
  - `INGUARD_PORT` precedence; the `docker run` example with the token, without `--port`;
  - env table rows for `INGUARD_TOKENIZER_SHA256` (default digest, `unpinned`, failure codes),
    `INGUARD_AUTH_TOKEN`, `INGUARD_ALLOW_UNAUTHENTICATED_BIND`, `INGUARD_PORT` (AC-4.8);
  - `localhost` is resolved by the operating system; the client grammar accepts only the literal
    forms of rule C-10;
  - `401` responses are not rate-limited; deployments throttle them (SEC-13 residual).
- Client section:
  - the URL rule, the loopback grammar, `allowInsecureHttp`, and that a token over remote
    `http:` travels in clear text (AC-3.10);
  - `expectedModelSha256`; with an A1 override a mismatch can end in `pass` (SEC-16, AC-3.9).
- Judge section:
  - examples `llmJudge({ ... rubric: 'wi63-v2' ... })` and `LlmJudge(..., "wi63-v2", ...)`
    (AC-7.5);
  - `wi63-v2` is the shipped rubric; `wi63-v1` stays for recorded measurements and keeps the
    fixed "2"; `runGuard` does not report the mismatch (AC-7.7, AD-6);
  - re-measurement rule (AC-7.8);
  - lowercase single-word literal rubric workaround: add whitespace or punctuation (AC-6.6);
  - Python requires `Finding` instances; a dict finding is a malformed result (AC-6.4).
- Policies: only the error code is stable; wording and order of schema errors differ per runtime
  (AC-9.3).
- Testing note: `Connection: close` clients can lose an early `413`; undici and httpx keep the
  connection (AC-11.12).
- Upgrade: link to the CHANGELOG `0.2.0` section; stored `decision/1` documents validate against
  `decision/2`; stored `audit/1` rows validate against `schemas/archive/audit.schema.json`
  (AC-14.5).
- Schemas: list the nine runtime schemas (AC-10.9).
- The intro paragraph that begins "Failures are fail-closed by default" is wrapped to the width
  of the rest of the file (AC-11.7).

#### File: `docs/ARCHITECTURE.md` and `docs/architectures/*.md`

- Read these sections against the code merged by the dependencies of this task: §2.1
  (`detectors`, `rules`, `normalize`), §4.2, §4.3, §5.2, §7.1, §10.3.
- Edit only where code and text differ; the PR notes list each edit (AC-3.10, AC-4.8, AC-6.8,
  AC-7.7, AC-8.9, AC-14.2).
- The final sweep over every task, §10.2 (CI) and every `.AGENTS.md` included, is Task 002-38
  (plan review M-9).

#### Carried from the Task 002-10 code review

- `README.md` env table: the `INGUARD_PORT` row still says "Read by the image HEALTHCHECK only"
  (stale since Task 002-09, which wires it into the CLI); the `INGUARD_AUTH_TOKEN` row lacks the
  32-character minimum and the non-loopback-bind requirement.

#### Carried from the Task 002-13 code review

- CHANGELOG `0.2.0`, construction options (TS and Python): `maxTokens: null` / `max_tokens=None`
  now throws `TypeError` / `ValueError` (before: TS used 1024, Python stored `None`);
  `httpDetector` / `HttpDetector` reject `maxTokens` above `2^53 - 1`; TS `id: null` and
  `authToken: null` now mean absent, as Python `None` already did (C-11 null rule); TS `timeoutMs`
  becomes optional with the Python default `5000`, and `timeoutMs` / `timeout_ms` is checked at
  construction (`null` / `None`, non-integers and values outside `1..2^31 - 1` throw); `maxBatch` /
  `maxBodyBytes` above `2^53 - 1` and a `model` that is not a valid identifier string throw.

#### Carried from the P-4 fix (`35a89a0`) and SEC-17 (`da3b894`)

- CHANGELOG `Fixed`: the ReDoS probe child of `lintRulePack` / `lint_rule_pack` limits its own CPU
  time (`RLIMIT_CPU`, `N = 2 * ceil(T / 1000) + 1` s), so it no longer outlives a killed linter.
  TS starts the probe through `/bin/sh` (`ulimit -t`); on win32, or without an executable
  `/bin/sh`, only the parent's timeout applies.
- CHANGELOG `Security` (CI-only): the `eval/` promptfoo harness overrides `ws` under
  `engine.io-client` to `^8.23.0` (GHSA-37g9-w4hg-h9qr).

### Component Integration

Release Gate items that live in the PR description (renderings, oid, advisory, timings) are
assembled in Task 002-38.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** every README code example that names an option or variable of TASK 002 uses
   the name the code exports (`grep` of each name in `ts/src` and `python/inguard`).

### Unit Tests

1. **TC-UNIT-01 (AC-11.7):** `awk 'length > 100' README.md` prints nothing for the intro
   paragraph; its line width matches the file.
2. **TC-UNIT-02 (AC-14.4):** the CHANGELOG `0.2.0` section holds the ten items above; each names
   an action.
3. **TC-UNIT-03:** `scan_register.py README.md CHANGELOG.md` reports no `warn`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs` (reads the porting map of `docs/ARCHITECTURE.md`)

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-14.4: the CHANGELOG lists every breaking change with its consumer action.
- [ ] AC-14.5: the README links the section and states the stored-document rule.
- [ ] AC-3.5, AC-3.10, AC-4.8, AC-6.4, AC-6.6, AC-7.5, AC-7.7, AC-7.8, AC-9.3, AC-11.7, AC-11.12
  (README parts) are in place.
- [ ] AC-6.8, AC-8.9: ARCHITECTURE components match the code.
- [ ] AC-10.9 (README part): the README lists the nine runtime schemas.
- [ ] Full regression passes.

## Notes

`[DOCUMENTATION]` task. Ledger records are Task 002-38.
