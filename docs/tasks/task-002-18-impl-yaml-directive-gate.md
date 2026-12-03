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

Replace the stub with the rule C-13 scan as amended (2026-12-01, amendments 3 and 4; the
authoritative text is `docs/architectures/interfaces-and-contract-rules.md`). The steps below are
the original outline; the carried sections at the end of this list add the rule-pack character
gate, the `U+0020` / `U+0009` space definition, and the exotic-break and BOM rejects:

1. Remove one leading `U+FEFF`.
2. Read lines (`\n`, `\r\n`, `\r`) from the start. Skip a line that is empty, spaces-only, or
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
  - `ts/test/core-policy-audit.test.mjs:901@0aac15c` `` loadPolicy(`%YAML 1.2\n---\n${DEFAULT_YAML}`) ``;
  - `python/tests/test_core_policy_audit.py:976@0aac15c` `load_policy(f"%YAML 1.2\n---\n{DEFAULT_YAML}")`.
- Both change to expect `PolicyError` (`policy_invalid`) for `%YAML 1.1`, `%YAML 1.2`, and
  `%YAML 1.3` (T2-OQ-3). The test titles state that every directive is rejected.

#### File: `ts/test/yaml-directives.test.mjs` and `python/tests/test_yaml_directives.py`

- Assert `outcome` for every vector through the loader, and the gate verdict.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Describe the gate and its place in both loaders.

#### Carried from the Task 002-06 code review (C-13 amendments 3 and 4, 2026-12-01)

Rule C-13 now has two gates (ARCHITECTURE `interfaces-and-contract-rules.md`, AD-3):

- Gate A, first: rejects `U+0085`, `U+2028`, `U+2029` anywhere and `U+FEFF` anywhere except as the
  single first code point. For policies this is the existing character gate; for rule packs it is
  new (`RangeError` / `ValueError` from the rule-pack loader).
- Gate B, the directive gate. It strips one leading `U+FEFF` and splits lines on `\n`, `\r\n`,
  `\r`. A space is `U+0020` / `U+0009` only. It skips empty, spaces-only and `#` lines. A line
  starting with `%` is a reject; any other line ends the run.
- L-1 closes in Task 002-38 only with both gates in place for rule packs.

Vectors for `corpus/yaml_directives.json`; check each accept vector through both loaders before
commit. `<pack>` is a minimal valid rule pack, `<policy>` a minimal valid policy.

- Existing, keep: `rule_pack:reject-stray-percent-line`, `rule_pack:accept-quoted-percent`.
- Rule packs, reject (Gate B): `\t# c\n%FOO\n---\n<pack>`; `\t\n%FOO\n---\n<pack>`;
  `# c\n%FOO\n---\n<pack>`.
- Rule packs, reject (Gate A):
  - `\u0085%FOO\n---\n<pack>`, and the same with `\u2028` and with `\u2029`;
  - `# c\n\uFEFF%FOO\n---\n<pack>`; `# c\n\uFEFF\n---\n<pack>`;
  - `# c\u0085%TAG !! tag:example.com,2000:\n---\n<pack>`, and the same with `\u2028`, `\u2029`;
  - `# c\u0085%FOO\n---\n<pack>`; `--- # c\u0085%TAG !! tag:example.com,2000:\n<pack>`;
  - a pack with `pattern: "ignore` + raw `U+0085` + `previous"`;
  - a pack with `description: "a` + raw `U+2028` + `b"`.
- Rule packs, accept (identical result in both runtimes): `# c\n---\n<pack>`;
  `\t\n# c\n---\n<pack>`; a pack with `pattern: "ignore\x85previous"` written as the YAML escape
  (it loads; lint rejects that literal under C-15); a pack with `description: "a\x85b"`.
- Policies, reject (`policy_invalid`): `\u0085%FOO\n---\n<policy>`;
  `# c\u0085%TAG !! tag:example.com,2000:\n---\n<policy>`; `# c\n\uFEFF%FOO\n---\n<policy>`;
  `--- # c\u0085%TAG !! tag:example.com,2000:\n<policy>`.
- Extend the test reference gates (`ts/test/yaml-directives.test.mjs`,
  `python/tests/test_yaml_directives.py`) to both gates.

#### Carried: Gate C, explicit YAML tags (L-11, operator rule: close new issues now)

- Rule C-13 now has Gate C (amended 2026-12-01): a policy or rule-pack text is rejected when any
  node carries an explicit tag (`!`, `!!`, `!<...>`, local `!foo`) on a scalar, mapping or sequence.
  Detect on the parsed node tree: Python `yaml.parse` events with a non-`None` `tag`; TS
  `parseDocument(text, {schema: 'failsafe'})` nodes with a defined `tag`. Same errors as Gate B.
- Vectors for `corpus/yaml_directives.json`:
  - rule-pack rejects: `description: !!null ""`, `!!int "1"`, `!!bool "true"`, `!!str x`, `!foo x`,
    `! x`, `!<tag:yaml.org,2002:str> x`, a rule entry `- !!map {...}`, `rules: !!seq []`;
  - policy rejects: `policy_id: !!str x`, `version: !foo "1"`, a `defaults:` mapping tagged
    `!!map`;
  - accepts, identical in both runtimes: `"wow!"`, `wow!`, `'a !!int b'`, `x !!int`, a block scalar
    line `!!int 1`, a comment `# !!null`, the bundled packs and `default-v1`.
- On landing, L-11 flips to `fixed` (record and index line) in the same commit.

### Component Integration

Before committing, the developer re-checks both accept texts and the `a: 1\n%x: 2` text in
PyYAML and the `yaml` package (AC-9.2, rule C-13 step 6).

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

- [x] AC-9.1: directive texts are rejected by both loaders in both runtimes with the stated
  error kinds.
- [x] AC-9.2: TC-E2E-01 passes; the developer's re-check of both libraries is in the hand-back.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[LOGIC IMPLEMENTATION]`, `tdd-strict`. README text on runtime-specific error wording (AC-9.3)
is Task 002-37; the L-1 record note (AC-9.4) is Task 002-38.
