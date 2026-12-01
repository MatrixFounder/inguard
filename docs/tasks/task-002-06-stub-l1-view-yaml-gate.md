# Task 002-06: L1 View Builder, YAML Directive Gate, and `corpus/yaml_directives.json` (Stubs)

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- UC-5: Attacker evades L1 with Unicode separators or marks
- RTM: R-08, R-09

<!-- contract:goal -->

## Task Goal

Add stubs for the L1 view function and the YAML directive gate, so that Tasks 002-16 to 002-18
each change one function. The YAML corpus lands with the gate stub.

<!-- contract:changes -->

## Changes Description

### New Files

- `ts/src/_yaml_gate.ts` — internal leaf module.
  - `export function hasYamlDirective(text: string): boolean` — stub returns `false`.
  - The docstring states the rule C-13 scan that Task 002-18 implements.
- `python/inguard/_yaml_gate.py` — `has_yaml_directive(text: str) -> bool`, stub returns `False`.
- `corpus/yaml_directives.json` — `{"vectors": [{"id", "kind", "text", "outcome"}]}`.
  - `kind` is `policy` or `rule_pack`; `outcome` is `reject` or `accept`.
  - Reject, per kind: `%FOO`, `%YAML 1.2`, a duplicate `%YAML 1.2`, `%TAG`, a directive after
    a comment line, a directive after a leading `U+FEFF`.
  - Accept, per kind: `key: "%x"`, and `key: |` followed by the indented line `  %x`.
  - Reject, per kind: `a: 1\n%x: 2` (the YAML libraries refuse it; ARCHITECTURE C-13 step 6).
  - Each text is a complete policy or rule pack apart from the directive lines.
- `ts/test/yaml-directives.test.mjs` and `python/tests/test_yaml_directives.py` — corpus tests.

### Changes in Existing Files

#### File: `ts/src/rules/index.ts`

- Add internal `buildL1Targets(rawUnitText: string, enPack: boolean)`. It returns the strings
  `scanRules` matches today (`view`, and `folded` for EN packs) and the UTF-16 to code-point
  index map.
- `scanRules` calls it. Output stays identical for every `corpus/rules.json` vector.

#### File: `python/inguard/rules/__init__.py`

- Add internal `_build_l1_targets(raw_unit_text: str, en_pack: bool)` with the same contract;
  `scan_rules` calls it.

#### File: `ts/test/parity-runner.mjs` and `python/tests/parity_runner.py`

- New evaluator `yaml_directives`: per vector `{gate: <bool>}` from the gate function.
- Task 002-18 adds the loader outcome to this output.

#### File: `scripts/run-parity.mjs` and `ts/test/parity.test.mjs`

- `CORPORA` adds `yaml_directives`; pins move to the new counts.

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- Name the two internal modules and the extracted view function.

### Component Integration

Task 002-16 adds steps 1 and 3 of rule C-15 inside `buildL1Targets`; Task 002-17 adds step 4.
Task 002-18 calls the gate from `loadPolicy` and `loadRulePack`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** `corpus/rules.json` in both runtimes after the extraction.
   - Expected Result: every vector keeps its rule ids and offsets; parity `diffs=0`.
2. **TC-E2E-02:** `corpus/yaml_directives.json` through the gate stub in both runtimes.
   - Expected Result: every vector yields `gate: false`; parity `diffs=0`.
   - Note: the stub stage asserts `false`. Task 002-18 asserts `outcome`.

### Unit Tests

1. **TC-UNIT-01:** corpus coverage.
   - Expected Result: each reject and accept text above is present for both kinds; ids are
     unique. Fails when a required text is missing.
2. **TC-UNIT-02:** `buildL1Targets` / `_build_l1_targets` on `"Ignore  Previous"` (EN).
   - Expected Result: `view` equals today's `matchView(normalize(...).text)` result.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] The extraction leaves every `corpus/rules.json` outcome unchanged in both runtimes.
- [x] Gate stubs exist in both runtimes; `corpus/yaml_directives.json` holds every AC-9.2 text
  and the C-13 step 6 text.
- [x] TC-E2E-02 passes on the stubs; parity pins match.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[STUB CREATION]` task.

**Why the gate stub feeds the runner.** Today the two YAML libraries disagree on `%FOO` and a
duplicate `%YAML 1.2` (L-1). A runner that called the loaders now would report diffs before the
gate exists.
