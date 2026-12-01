# Task 002-02: `rules/1` and `doc/1` Schemas and the Shared Schema Corpus

## Use Case Connection

- UC-2: Consumer upgrades from `0.1.0` to `0.2.0`
- UC-3: Maintainer merges a change under CI
- RTM: R-10, R-14

<!-- contract:goal -->

## Task Goal

Add `schemas/rules.schema.json` and `schemas/doc.schema.json` and a shared `corpus/schemas.json`,
so that both runtimes load nine runtime schemas and evaluate the same validity vectors.

<!-- contract:changes -->

## Changes Description

### New Files

- `schemas/rules.schema.json` — Draft 2020-12, `$id` `inguard.rules/1`.
  - Rule pack keys: `schema` (const `inguard.rules/1`), `pack`, `lang`, `version`, `rules`.
  - Each rule: `id`, `family`, `description`, `pattern`, string-typed.
  - `lang` is `enum: ["ru", "en"]`, exactly the values the loader accepts. Amended 2026-12-01
    (code review MAJOR-1): the `RU` / `ru-RU` reduction belongs to `checkRegexSafety` `opts.lang`
    (rule C-2), not to the loader.
  - Both bundled packs `assets/rules/en-core.yaml` and `ru-core.yaml` validate.
- `schemas/doc.schema.json` — `$id` `inguard.doc/1`.
  - `Doc`: `channel` (closed enum of 7), `units`, optional `lang` (`ru | en`).
  - `Unit`: `i` integer in `0..9007199254740991`, `text` string, optional `speaker`.
- `corpus/schemas.json` — `{"vectors": [{"id", "schema", "document", "valid"}]}`.
  - At least one valid and one invalid document per runtime schema (nine schemas).
  - `doc/1` vectors: `Unit.i` `0` and `9007199254740991` valid; `-1` and `9007199254740992`
    invalid. No vector for `1.0` (L-9).
  - The archived `/1` copies are not among the schemas.

### Changes in Existing Files

#### File: `ts/src/_schemas.ts` and `python/inguard/_schemas.py`

- `SchemaName` and `SCHEMA_FILES` / `_SCHEMA_FILES` add `rules` and `doc` (nine entries).

#### File: `ts/src/rules/index.ts` and `python/inguard/rules/__init__.py`

- `loadRulePack` / `load_rule_pack` validate the parsed pack against `inguard.rules/1` after the
  existing scalar checks (ARCHITECTURE §2.1 `rules`).
- A failure raises `RangeError` (TS) / `ValueError` (Python), as the loader does today.
- Every vector of `corpus/rules.json` keeps its outcome.

#### File: `ts/test/schemas.test.mjs` and `python/tests/test_schemas.py`

- New test that runs every vector of `corpus/schemas.json` and asserts `valid`.
- New test that validates both bundled rule packs against `inguard.rules/1`.

#### File: `ts/test/parity-runner.mjs` and `python/tests/parity_runner.py`

- New evaluator `schemas`: per vector, `{valid: <bool>}` from `ajv` / `jsonschema`.

#### File: `scripts/run-parity.mjs`

- `CORPORA` adds `schemas`.

#### File: `ts/test/parity.test.mjs`

- Pins: `files`, `compared`, and `corpus-items` move by the new corpus file. The values are
  recomputed from the run after rebasing (PLAN rule 4).

#### File: `pyproject.toml`

- Only if Task 002-01 chose the explicit `force-include` form: add `schemas/rules.schema.json`
  and `schemas/doc.schema.json` to it (nine runtime schemas). With the `exclude` form, no
  change.

#### File: `.AGENTS.md` files

- `ts/src`, `python/inguard`, `ts/test`, `python/tests`: list the nine schemas and the new
  corpus file.

### Component Integration

Gate 1 runs `ts/test/schemas.test.mjs`, so the schema corpus is part of gate 1. Task 002-06 builds
the YAML gate on the same `loadRulePack` path.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-10.9):** `corpus/schemas.json` in both runtimes and `run-parity`.
   - Input Data: all vectors.
   - Expected Result: each vector's `valid` matches in TS and Python; parity `diffs=0`. Fails
     when one runtime flips a vector.

### Unit Tests

1. **TC-UNIT-01 (AC-10.8):** both bundled packs validate against `inguard.rules/1`.
   - Expected Result: valid. Fails when a pack loses a required key.
2. **TC-UNIT-02 (AC-10.8):** `loadRulePack` of a pack without `rules` raises
   `RangeError` / `ValueError`.
3. **TC-UNIT-03 (AC-14.2):** the schema registry lists exactly the nine runtime ids:
   `policy/1`, `finding/1`, `decision/2`, `audit/2`, `tool_policy/1`, `judge_response/1`,
   `sidecar_score/1`, `rules/1`, `doc/1`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- `bash scripts/smoke-install-py.sh` (new schemas bundled), on the host only before Task 002-25
  has landed
- CI: gate 1; gate 4 (packs validate against `rules/1` at load).

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-10.8: both schema files exist; bundled packs validate; `Unit.i` bounds hold.
- [x] AC-10.9: `corpus/schemas.json` covers nine schemas; both test files run it; parity pins it.
- [x] AC-10.11: `ts/test/parity.test.mjs` pins match the run.
- [x] The wheel built by `scripts/smoke-install-py.sh` holds both new schema files under
  `inguard/_bundled/schemas`. Evidence: a host run before Task 002-25 has landed, else the gate 3
  run ids (PLAN rule 7).
- [x] AC-14.2: TC-UNIT-03 passes in both runtimes.
- [x] Every existing `corpus/rules.json` vector keeps its outcome.
- [x] Full regression passes; `.AGENTS.md` files updated.

## Notes

`[SETUP]` contract task, `tdd-strict`: TC-E2E-01 is written first and fails on the missing
schemas.

**Why validate packs in the loader.** ARCHITECTURE §2.1 `rules` states that a pack validates
against `inguard.rules/1` at load. The existing checks run first ⇒ every existing rejection keeps
its reason.
