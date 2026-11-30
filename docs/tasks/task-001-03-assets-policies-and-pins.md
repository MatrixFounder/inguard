# Task 001-03: Pinned Templates, Rubrics, Rules, and Default Policy

## Use Case Connection

- UC-1: Inspect external text before an LLM step
- UC-2: Fence external text inside a prompt
- UC-6: Run library regression suite in CI
- RTM: R-06, R-07, R-11, R-14

<!-- contract:goal -->

## Task Goal

Author the shipped default v1 policy, RU/EN fence templates, RU/EN judge rubrics with `sha256`
manifests, portable L1 rule packs, and smoke corpus.

<!-- contract:changes -->

## Changes Description

### New Files

- `assets/policies/default-v1.yaml` — shipped v1 policy (`schema: "inguard.policy/1"`, zero `stop`
  actions, `critical: mark`, `high: mark`, `medium: audit`, `low: pass`, `on_detector_error: hold`,
  `span.max_units: 2`, `span.max_retries: 1`, `span.on_invalid_critical_span: hold`).
- `assets/templates/fence-standard.ru.txt` — RU `[system]` and `[user]` nonce fence template.
- `assets/templates/fence-standard.en.txt` — EN `[system]` and `[user]` nonce fence template.
- `assets/templates/fence-judge.ru.txt` — RU judge `[system]` and `[user]` nonce fence template.
- `assets/templates/fence-judge.en.txt` — EN judge `[system]` and `[user]` nonce fence template.
- `assets/templates/templates.sha256` — pinned SHA-256 manifest for all template files.
- `assets/rubrics/wi63-v1.ru.txt` — RU judge rubric matching `inguard.judge_response/1` enums.
- `assets/rubrics/wi63-v1.en.txt` — EN judge rubric matching `inguard.judge_response/1` enums.
- `assets/rubrics/rubrics.sha256` — pinned SHA-256 manifest for all rubric files.
- `assets/rules/ru-core.yaml` — portable RU L1 rule pack ported from
  `reference/probe/l1_patterns.py` using `{{WB_L}}`/`{{WB_R}}` macros (no `\b`/`\B`).
- `assets/rules/en-core.yaml` — portable EN L1 rule pack ported from
  `obsidian-llm-wiki/scripts/wiki_skills/_common.py:206-261@2c34fffa` using portable regex syntax.
- `corpus/smoke_dataset.jsonl` — smoke dataset, a byte-identical copy of `reference/probe/dataset.jsonl`
  including `xe2379838` and `xec0ef2c7`.
- `ts/test/assets.test.mjs` — validates `default-v1.yaml` against `policy.schema.json`, verifies
  zero `stop` actions, and checks `sha256` manifests.
- `python/tests/test_assets.py` — matching Python asset and manifest verification test.

### Changes in Existing Files

None.

### Component Integration

`fence`, `rules`, `detectors.llmJudge`, and `core.runGuard` load these bundled assets via `_pkgRoot`
(TS) and `_resources` (Python).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01:** Load `assets/policies/default-v1.yaml` and verify schema conformance and `AC-1.9`.
   - Input Data: `assets/policies/default-v1.yaml`.
   - Expected Result: Passes `policy.schema.json`; contains no `stop` action; maps `critical`/`high`
     to `mark`, `medium` to `audit`, `low` to `pass`.

### Unit Tests

1. **TC-UNIT-01:** Every entry in `templates.sha256` and `rubrics.sha256` matches on-disk SHA-256.
   - Tested Function/Method: Asset manifest verification helper in tests.
   - Input Data: All files in `assets/templates/` and `assets/rubrics/`.
   - Expected Result: Exact 64-hex SHA-256 match and zero unpinned files.
2. **TC-UNIT-02:** `ru-core.yaml` and `en-core.yaml` contain zero `\b`/`\B` on RU, zero
   `\p`/`\P`/`\w`/`\W`/`\d`/`\D`, and all regexes stay within `512` chars.
   - Tested Function/Method: YAML asset structural test.
   - Input Data: `assets/rules/ru-core.yaml`, `assets/rules/en-core.yaml`.
   - Expected Result: All rules parse with zero YAML errors and carry required `id`, `family`, and
     `pattern` fields.

### Regression Tests

- Run `npm run build && node --test ts/test/*.test.mjs` and `pytest python/tests/`.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] `assets/policies/default-v1.yaml` passes `policy.schema.json` and satisfies AC-1.9.
- [x] All RU/EN templates and rubrics match `templates.sha256` and `rubrics.sha256`.
- [x] `ru-core.yaml` and `en-core.yaml` port owner families without forbidden regex constructs.
- [x] `corpus/smoke_dataset.jsonl` parses as valid JSONL and includes `xe2379838` and `xec0ef2c7`.

## Notes

`fence.verifyAssetPins` (Task `001-12`) and `rules.lintRulePack` (Task `001-14`) consume these
exact manifests and YAML packs at runtime and in CI.
