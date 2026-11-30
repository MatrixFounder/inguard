# Task 002-18: YAML Directive Gate for Policies and Rule Packs

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- RTM: R-09

<!-- contract:goal -->

## Task Goal

Call the rule C-13 directive gate from the policy and rule-pack loaders, so that both runtimes
reject every leading `%` directive line.

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `ts/src/_yaml_gate.ts` and `python/inguard/_yaml_gate.py`

Replace the stub with the rule C-13 scan:

1. Remove one leading `U+FEFF`.
2. Read lines (`\n`, `\r\n`, `\r`) from the start. Skip a line that is empty, whitespace-only, or
   whose first non-space character is `#`.
3. A line whose first code point is `%` → return `true`. Any other line, `---` included, ends the
   scan → return `false`.

#### File: `ts/src/core/policy.ts` and `python/inguard/core/policy.py`

- YAML policy text: after the character gate and before the bracket pre-check, a `true` gate
  result throws `PolicyError` (`policy_invalid`). JSON text is unaffected.

#### File: `ts/src/rules/index.ts` and `python/inguard/rules/__init__.py`

- `parseRulePackYaml` (TS) and the Python pack parser call the gate first; `true` raises
  `RangeError` (TS) / `ValueError` (Python).

#### File: `ts/test/parity-runner.mjs` and `python/tests/parity_runner.py`

- The `yaml_directives` evaluator adds `loader`: `{rejected: <bool>}` for rule packs and
  `{rejected: <bool>, code: <string|null>}` for policies, next to `gate`.

#### File: `ts/test/core-policy-audit.test.mjs` and `python/tests/test_core_policy_audit.py`

- The "B4" tests assert today that `%YAML 1.2` is accepted:
  - `ts/test/core-policy-audit.test.mjs:901` `` loadPolicy(`%YAML 1.2\n---\n${DEFAULT_YAML}`) ``;
  - `python/tests/test_core_policy_audit.py:976` `load_policy(f"%YAML 1.2\n---\n{DEFAULT_YAML}")`.
- Both change to expect `PolicyError` (`policy_invalid`) for `%YAML 1.1`, `%YAML 1.2`, and
  `%YAML 1.3` (T2-OQ-3). The test titles state that every directive is rejected.

#### File: `ts/test/yaml-directives.test.mjs` and `python/tests/test_yaml_directives.py`

- Assert `outcome` for every vector through the loader, and the gate verdict.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the gate and its place in both loaders.

### Component Integration

Before committing, the developer re-checks both accept texts and the `a: 1\n%x: 2` text in
PyYAML and the `yaml` package (AC-9.2, rule C-13 step 5).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-9.2):** `corpus/yaml_directives.json` in both runtimes and `run-parity`.
   - Expected Result: every reject text fails, every accept text loads, for both kinds; policies
     fail with `policy_invalid`; parity `diffs=0`.
   - Fails when either runtime accepts a reject case or rejects an accept case.

### Unit Tests

1. **TC-UNIT-01 (AC-9.1):** gate verdicts: `%FOO` → `true`; `# c\n%FOO\n---` → `true`;
   `---\n%x: 1` → `false`; `\uFEFF%YAML 1.2` → `true`.
2. **TC-UNIT-02 (AC-9.1):** a single `%YAML 1.2` line before a valid policy → `policy_invalid`
   in both runtimes (T2-OQ-3).
3. **TC-UNIT-03:** `corpus/rules.json` and the bundled packs load unchanged.
4. **TC-UNIT-04:** the updated B4 tests pass in both runtimes. Fails when `%YAML 1.2` is
   accepted again.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: gate 4 (packs load through the gate).

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-9.1: directive texts are rejected by both loaders in both runtimes with the stated
  error kinds.
- [ ] AC-9.2: TC-E2E-01 passes; the developer's re-check of both libraries is in the hand-back.
- [ ] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. README text on runtime-specific error wording (AC-9.3)
is Task 002-37; the L-1 record note (AC-9.4) is Task 002-38.
