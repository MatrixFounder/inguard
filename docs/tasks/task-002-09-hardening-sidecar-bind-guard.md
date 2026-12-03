# Task 002-09: Sidecar Bind Guard, Token Length, Opt-In, and `INGUARD_PORT`

## Use Case Connection

- UC-1: Operator deploys the sidecar
- RTM: R-03

<!-- contract:goal -->

## Task Goal

Add the rule C-9 bind, token, opt-in, and port checks to the sidecar CLI, so that each
misconfiguration fails before bind.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `python/inguard/sidecar/middleware.py`

- Add `MIN_AUTH_TOKEN_LENGTH = 32`.
- `_validated_token(token)`: a non-empty token shorter than 32 characters raises `ValueError`, in
  addition to the `b64token` rule. `create_app` embedders get the rule (AC-3.2).

#### File: `python/inguard/sidecar/__main__.py`

- `build_arg_parser()`: `--port` is read as a string, default `None`.
- `parse_opt_in(raw)`: unset or empty is `False`; `"1"` is `True`; any other value raises
  `ValueError` (maps to `invalid_configuration`).
- `resolve_port(cli_port, environ)`: each of `--port` and `INGUARD_PORT`, when present, matches
  `^[1-9][0-9]{0,4}$` with a value at most `65535`, else `ValueError`. An overridden
  `INGUARD_PORT` is still validated. Precedence: `--port`, then `INGUARD_PORT`, then `8080`.
- `check_bind_guard(host: str, token: str, opt_in: bool)` (the Task 002-04 signature; `opt_in`
  is the value of `parse_opt_in`): non-loopback host per `is_loopback_bind_host` (Task 002-08),
  empty token, opt-in `False` → `"auth_token_required"`; otherwise `None`.
- `main()` order, first failing check reports:
  1. `config_from_env` (unchanged).
  2. `max_body_bytes_from_env()`, `auth_token_from_env()` (now with the length rule).
  3. `parse_opt_in(os.environ.get("INGUARD_ALLOW_UNAUTHENTICATED_BIND"))`, then
     `resolve_port(args.port, os.environ)`.
  4. `check_bind_guard(args.host, token, opt_in)`; nothing is bound, no model is loaded.
  5. `load_model` (unchanged here; Task 002-10 owns its codes).
  6. When the opt-in waived step 4, log the WARNING event `unauthenticated_bind_allowed`, then
     `create_app` and `_serve(app, host, port)`.

#### File: `docker/test-sidecar-container.sh`

- Generate a token of at least 32 characters from a cryptographic source
  (`python3 -c 'import secrets; print(secrets.token_hex(32))'`).
- Pass it as `INGUARD_AUTH_TOKEN`; every probe of `/v1/tokenize` and `/v1/score` sends
  `Authorization: Bearer <token>` (AC-3.4, AC-3.12).
- Add one run without a token: the container exits non-zero and its log holds
  `auth_token_required`.

#### File: `ts/test/sidecar-integration.test.mjs` and `python/tests/test_sidecar_hardening.py`

- Every test token has at least 32 characters.

#### File: `python/tests/test_stub_sidecar_startup.py`

- TC-UNIT-03 of Task 002-04 asserts the rule C-9 outcomes: `resolve_port(None, {})` is `8080`,
  `resolve_port(None, {"INGUARD_PORT": "9090"})` is `9090`, `parse_opt_in("1")` is `True`,
  `check_bind_guard("0.0.0.0", "", False)` is `"auth_token_required"`.

#### File: `python/tests/test_stub_sidecar.py`

- `python/tests/test_stub_sidecar.py:146@741fd84` `assert args.port == DEFAULT_PORT == 8080` changes: the
  parsed `--port` default is `None`, and `resolve_port(args.port, {})` is `DEFAULT_PORT`
  (`8080`).

#### File: `python/tests/test_detector_urls.py`

- Add a test that runs `check_bind_guard(host, "", False)` over the `hosts` section: `loopback`
  hosts return `None`, `non-loopback` hosts return `auth_token_required` (AC-3.8).

#### File: `python/inguard/.AGENTS.md`, `docker/.AGENTS.md`

- Describe the guard, the opt-in, the port rule, and the token-bearing smoke.

### Component Integration

The guard belongs to the CLI (AC-3.5); `create_app` keeps no host check. Task 002-29 removes the
port from the Dockerfile `CMD`, adds the `INGUARD_PORT=9090` smoke run, and the stop check.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `main()` on the synthetic fixture with a stubbed `_serve`.
   - Input Data: `--host 0.0.0.0` with a 32-character token; `--host 127.0.0.1` without a
     token.
   - Expected Result: both return `0`; `_serve` receives the resolved port.

### Unit Tests

1. **TC-UNIT-01 (AC-3.4):** `main()` with `--host 0.0.0.0`, stubbed `_serve`; startup code read
   from the `startup_failed` line on stderr.
   - no token → `auth_token_required`; empty token → `auth_token_required`;
   - 31 characters → `invalid_configuration`; 32 characters → `0`;
   - no token, opt-in `1` → `0` and one `unauthenticated_bind_allowed` WARNING line;
   - no token, opt-in `yes` → `invalid_configuration`; opt-in `0` → `invalid_configuration`;
   - loopback without token → `0`.
   - Fails when `check_bind_guard` is removed from `main()`.
2. **TC-UNIT-02 (AC-3.2):** 31-character token with opt-in `1` on `0.0.0.0` →
   `invalid_configuration`; `create_app` with a 31-character `INGUARD_AUTH_TOKEN` raises
   `ValueError`.
3. **TC-UNIT-03 (AC-3.6):** `--port 9091` with `INGUARD_PORT=70000` → `invalid_configuration`;
   `INGUARD_PORT=9090` alone → port `9090`; `--port 0`, `--port 08080`, `--port -1` →
   `invalid_configuration`; neither → `8080`.
4. **TC-UNIT-04 (rule C-9 trace):** `--host 0.0.0.0`, no token,
   `INGUARD_TOKENIZER_SHA256=zz` → `auth_token_required` (step 4 reports before step 5).

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs` (the gate 5 sidecar binds `127.0.0.1` and needs no token)
- CI: gate 8 (token-bearing container smoke and the token-less exit).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-3.1: TC-UNIT-01 no-token cases pass; nothing binds.
- [x] AC-3.2: TC-UNIT-02 passes; the rule lives in `_validated_token`.
- [x] AC-3.3: opt-in `1` waives only step 4 and logs `unauthenticated_bind_allowed`; other values
  fail.
- [x] AC-3.4: all seven unit cases pass; the container smoke starts once with a 32+ character
  token that the client sends (gate 8 run id in the hand-back).
- [x] AC-3.5 (code part): no host check in `create_app`.
- [x] AC-3.6 (code part): TC-UNIT-03 passes.
- [x] AC-3.8 (host section): the Python guard agrees with every `hosts` vector.
- [x] AC-3.12: the container script sends the token; the gate 5 parity sidecar sends one only
  when `INGUARD_AUTH_TOKEN` is set.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[HARDENING]`, `tdd-strict`, Python only plus the container smoke script.

**Why the smoke script changes here.** The image `CMD` binds `0.0.0.0`. From this task on, a
container without a token exits `auth_token_required` ⇒ gate 8 needs the token in the same
commit.
