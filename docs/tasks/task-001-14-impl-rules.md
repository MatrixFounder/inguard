# Task 001-14: Rules Evaluation and Dual-Runtime ReDoS Linter

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-6: Run library regression suite in CI
- RTM: R-11, R-14

<!-- contract:goal -->

## Task Goal

Implement portable YAML rule-pack loading, L1 scanning against `matchView`, and isolated subprocess
ReDoS linting in `rules` for TS and Python.

<!-- contract:changes -->

## Changes Description

### New Files

- `corpus/rules.json` — golden vectors covering RU/EN injection positives, hard negatives (benign
  Russian and English discussions), residual cases, and `lintRulePack` dialect/ReDoS failures.
- `ts/test/rules.test.mjs` — unit and corpus tests covering AC-6.4, AC-6.5, and owner canary test
  patterns.
- `python/tests/test_rules.py` — matching Python unit and corpus tests.

### Changes in Existing Files

#### File: `ts/src/rules/index.ts`

- Replace stubs in `loadRulePack(source)`, `scanRules(doc, pack)`, and `lintRulePack(pack, opts?)`
  (ported from `whip-insight/skills/default/call-analysis/lib/redos.js:10-60@416f7b39` and
  `obsidian-llm-wiki/tests/test_h6_injection_canary.py:47-116@2c34fffa`):
  - Parse YAML path or string via `yaml`, validate pack structure, expand `{{WB_L}}` to
    `(?<![А-Яа-яЁёA-Za-z0-9_])` and `{{WB_R}}` to `(?![А-Яа-яЁёA-Za-z0-9_])`, and compile with `gu`
    flags into a frozen `RulePack`.
  - Evaluate compiled rules against `matchView(normalize(unit.text).text)` and convert JS UTF-16
    match indices to Unicode code points. Map offsets to raw unit code points via
    `mapNormSpanToRaw`, emitting L1 `Finding[]` (`layer: 'L1'`, `source: 'rules:<pack>/<rule_id>'`,
    `addressee/target/mode: 'none'`, `severity: null`).
  - Run `_redos.checkRegexSafety` on every rule plus an isolated `child_process` worker probe with
    `REDOS_PROBE_MS = 50` and outer kill `START_ALLOWANCE_MS = 2000` on adversarial inputs.

#### File: `python/inguard/rules/__init__.py`

- Replace stubs in `load_rule_pack(source)`, `scan_rules(doc, pack)`, and
  `lint_rule_pack(pack, opts=None)` compiling with default Unicode `re` (no `re.I`) and isolated
  `subprocess` worker probe (`REDOS_PROBE_MS = 50`, `START_ALLOWANCE_MS = 2000`).

#### File: `ts/test/stub-rules.test.mjs`

- Update `rules` E2E stub assertions to real L1 findings and linter pass/fail reports.

#### File: `python/tests/test_stub_rules.py`

- Update Python `rules` E2E stub assertions to real L1 findings and linter pass/fail reports.

### Component Integration

`core.runGuard` (Task `001-20`) calls `loadRulePack` and `scanRules` before window escalation; CI
(Task `001-26`) invokes `lintRulePack` in both TS and Python.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Load `assets/rules/ru-core.yaml` and `assets/rules/en-core.yaml`, run
   `lintRulePack`, and scan `corpus/rules.json` in TS and Python.
   - Input Data: Bundled rule packs and `corpus/rules.json`.
   - Expected Result: Both bundled packs pass `lintRulePack`; both runtimes emit identical L1
     findings and code-point spans.

### Unit Tests

1. **TC-UNIT-01:** Verify `lintRulePack` rejects every forbidden construct in AC-6.4 across TS and
   Python.
   - Tested Function/Method: `lintRulePack` / `lint_rule_pack`.
   - Input Data: Synthetic rule packs with RU `\b`/`\B`, `\p{L}`, `\P{L}`, `\w`, `\W`, `\d`, `\D`,
     `(?i)`, `\1`, `(?<=a+)b`, and `513`-char pattern.
   - Expected Result: Every invalid rule fails with rule ID and reason in both runtimes.
2. **TC-UNIT-02:** Verify subprocess ReDoS probe catches catastrophic backtracking within timeout
   budget (AC-6.5).
   - Tested Function/Method: `lintRulePack` / `lint_rule_pack`.
   - Input Data: Synthetic rule with exponential backtracking pattern bypassing static check.
   - Expected Result: Isolated child process aborts and `lintRulePack` returns failure.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.4 and AC-6.5 pass in both TS and Python.
- [x] Bundled `ru-core.yaml` and `en-core.yaml` pass dual-runtime `lintRulePack` with zero hits on
  hard negatives.
- [x] L1 findings carry `severity: null` and code-point raw spans via `toSrc`.
- [x] `tdd-strict` followed; all unit, E2E, and regression tests pass.

## Notes

`[LOGIC IMPLEMENTATION]` (`tdd-strict`). L1 findings escalate windows to the judge and never map
directly to `mark` or `stop`.
