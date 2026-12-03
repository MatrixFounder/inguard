# Task 003-10: Version `0.3.0`, CHANGELOG `0.3.0`, README Link

## Use Case Connection

- UC-1: Policy author adds a custom pattern (A2, the CHANGELOG actions)
- UC-2: Maintainer merges a change under CI
- RTM: R-04, R-09
- Acceptance criteria: AC-9.1, AC-9.2 (all items but the SEC-18 line, which Task 003-11 adds),
  AC-9.5.

<!-- contract:goal -->

## Task Goal

Set version `0.3.0` in every manifest and constant and write the CHANGELOG `0.3.0` section, so that
a consumer of `0.2.0` finds each newly rejected shape with its action before the upgrade.

<!-- contract:changes -->

## Changes Description

Inputs: rule C-2 rules 1 to 10; ARCHITECTURE AD-14 and AD-17; the vector table of Task 003-03;
the loosened shapes of Task 003-05 (`docs/reviews/evidence-003-05-sec19.md`).

### Changes in Existing Files

#### File: `package.json`, `package-lock.json`

- `npm version 0.3.0 --no-git-tag-version --ignore-scripts`. `git diff` then shows the version
  lines only: `version` in both files and `packages[""].version` in the lock.

#### File: `pyproject.toml`

- `[project] version = "0.3.0"`.

#### File: `ts/src/index.ts`, `python/inguard/__init__.py`

- `PACKAGE_VERSION` reads `0.3.0`.

#### File: `ts/test/scaffold.test.mjs`, `python/tests/test_scaffold.py`

- The `PACKAGE_VERSION` literals read `0.3.0`.

#### File: `CHANGELOG.md`

A `## 0.3.0` section above `## 0.2.0`. Header: release line `redos-residuals-decision-spike`
(TASK 003) on top of `0.2.0`. The tag line is added after the merge (TASK §3).

- `### Breaking changes`, item 1, static ReDoS check, the shapes that rule C-2 now rejects with
  `polynomial_backtracking`:
  - one sub-item per class: variable-width elements in the overlap chain (R-01), rotated repeated
    groups (R-02), group bodies seen by the neighbour rule (R-03), and the five shapes of TASK
    D-13;
  - each sub-item gives one example from the `reject-t3-sec19-*` vectors;
  - the two actions of UC-1 A2: separate the two repeats with a required character that neither
    repeat can match; bound one of the two repeats to at most 32;
  - each rewrite example is an `accept-t3-*` vector of `corpus/redos.json` and is quoted with its
    pattern as the corpus holds it (AC-9.2);
  - the reason code is unchanged. Before the upgrade, check each custom pattern on a public path
    that runs the check: a rule pack that holds it fails `loadRulePack` / `load_rule_pack` with
    the reason; `redactSecrets` / `redact_secrets` with it throws; tool-policy `check` returns
    `deny` with `policy_invalid`. The packages do not export `checkRegexSafety`; the section
    corrects item 13 of `0.2.0`, which names it (code review round 1, M1; operator decision
    2026-12-03: documentation only).
- `### Breaking changes`, item 2, the four cap classes of rule C-2 rule 10, each in one sentence
  with its action, as AC-9.2 states them. No slow input is quoted.
- `### Changed`: the shapes that `0.2.0` rejects and `0.3.0` accepts (AC-4.10), grouped as the
  hand-back of Task 003-05 groups them, each with one example.
- `### Changed`: no bundled rule changed; no rule pack `version` changed (AD-14, rule 2; TASK D-8).
- `### Added`: `scripts/redos_sweep.py` and `scripts/redos-verdicts.mjs`, and the spike harness
  `eval/decision-spike/`. Neither ships in a package.
- `### Fixed`: the duplicate delimiter case of the TS canonical test (AC-4.1).
- `### Security`: SEC-19 gap 4, gap 6 and residuals 7 to 9 closed by rule C-2. Task 003-11 adds
  the SEC-18 recheck line here.

#### File: `README.md`

- A section `## Upgrading from 0.2.0` above `## Upgrading from 0.1.0`. It links
  [CHANGELOG `0.3.0`](CHANGELOG.md#030) and states that a custom pattern accepted by `0.2.0` can
  be rejected at construction (AC-9.5).

#### File: `ts/src/.AGENTS.md`, `python/inguard/.AGENTS.md`

- The `PACKAGE_VERSION` line reads `0.3.0`.

### Component Integration

`ts/test/version.test.mjs` checks that the three manifests and both constants carry one version.

## Execution Sequence

1. Version edits of all manifests, constants and literals in one commit. Run
   `npm run build && CI=true npm test` and `.venv/bin/python -m pytest python/tests`.
2. CHANGELOG and README in a second commit.
3. List every quoted pattern of the `0.3.0` section that is a corpus vector, with its id and
   `expected_safe`. The command is not committed:

   ```bash
   .venv/bin/python -c "import json,re;c={v['pattern']:(v['id'],v['expected_safe']) for v in json.load(open('corpus/redos.json'))['vectors']};s=open('CHANGELOG.md').read().split('## 0.2.0')[0];[print(*c[p],p) for p in re.findall(r'\`([^\`]+)\`',s) if p in c]"
   ```

   Each rewrite example prints with `True`, each reject example with `False`. A quoted pattern
   that is missing from the list is replaced by a corpus vector.
   The executor lists each quoted example with its vector id in the hand-back.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-9.1):** `ts/test/version.test.mjs` passes with `0.3.0` in the three manifests
   and both constants.
2. **TC-E2E-02 (AC-9.5):** the README link resolves to the `## 0.3.0` heading.

### Unit Tests

1. **TC-UNIT-01:** the scaffold tests in both runtimes pass with `0.3.0`.

### Regression Tests

- `npm run build && CI=true npm test`
- `.venv/bin/python -m pytest python/tests`
- `node scripts/run-parity.mjs`
- CI: covered by the 003-11 run (gates 2 and 3, whose install smokes check the version)

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-9.1: `package.json`, `package-lock.json` and `pyproject.toml` read `0.3.0`; the version
  test passes.
- [x] AC-9.2: the `0.3.0` section holds both breaking items, the loosened shapes, the bundled-rule
  statement; every rewrite example is an `accept-t3-*` vector.
- [x] AC-9.5: the README links the `0.3.0` section.
- [x] Full regression passes; both `.AGENTS.md` files updated.

## Hand-back Evidence

- The `git diff --stat` of the version commit.
- The table of quoted examples: pattern, vector id, `expected_safe`.
- CI: covered by the 003-11 run.

## Notes

`[DOCUMENTATION]`. The SEC-18 line of AC-9.2 needs the release read of AC-5.6, so Task 003-11
writes it.
