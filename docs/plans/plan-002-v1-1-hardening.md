# Development Plan: TASK 002 — inguard v1.1 hardening

- **Task ID:** 002 (`v1-1-hardening`)
- **Specification:** [TASK.md](../tasks/task-002-v1-1-hardening.md), reviewed in
  [task-002-review.md](../reviews/task-002-review.md)
- **Architecture:** [ARCHITECTURE.md](../ARCHITECTURE.md), Index Mode. Rules C-9 to C-15 are in
  [interfaces-and-contract-rules.md](../architectures/interfaces-and-contract-rules.md); CI in
  [deployment-and-ci-cd.md](../architectures/deployment-and-ci-cd.md); decisions AD-1 to AD-13 in
  [architecture-decisions.md](../architectures/architecture-decisions.md).
- **Plan review:** [plan-002-review.md](../reviews/plan-002-review.md), round 1 folded in.
- **Branch:** `task-002-v1-1-hardening`, one pull request into `main` (TASK D-3).
- **Format reference:** [plan-001-inguard-v1.md](plan-001-inguard-v1.md).

## Planning Rules

1. **Stub-first in a modification.** A new library interface lands before its logic.
   - A new library module, option, constant, schema, or corpus file lands in Stage 0 or Stage 1.
   - Its tests assert the stub behaviour and pass.
   - The logic task replaces the stub and updates those tests to the target outcome.
   - A behaviour change of an existing function with no new interface is one `tdd-strict` task.
     Its first commit is the failing test.
   - Stage 3 and Stage 4 tasks are single tasks (`planning-decision-tree` §1 decision rule).
     They add no public library interface. A library edit there is internal and comes with its
     test: a test-only export (002-20), a table move (002-21), the shutdown return code (002-29).
2. **Cross-runtime parity.** Every library behaviour change lands in TS and Python in the same
   task, with shared corpus vectors. A Python-only sidecar change carries Python tests.
3. **Parity pins.** `ts/test/parity.test.mjs` pins the corpus counts (at plan time `894` corpus items,
   `907` compared, `74` audit arrays, `files=10`; the file itself is the current value). A task that adds a vector or a corpus file
   updates the pins in the same commit.
4. **Merge order on shared files.** Tasks merge into the branch one at a time. A task that edits
   one of these files rebases on the tasks merged before it, then recomputes its pins and goldens
   from its own run:
   - the parity pins in `ts/test/parity.test.mjs`, and `corpus/run_guard.json`;
   - `.github/workflows/ci.yml` and `ts/test/ci-workflow.test.mjs`;
   - `ts/src/core/runGuard.ts` and `python/inguard/core/run_guard.py`;
   - `python/tests/test_sidecar_hardening.py`, `ts/test/sidecar-integration.test.mjs`,
     `docker/test-sidecar-container.sh`.
   - `ts/test/exports-surface.test.mjs` and `python/tests/test_exports_surface.py` (added by Task
     002-06): a task that adds or removes a public runtime export updates both in the same change.
5. **Local regression.** Every task ends with these three commands passing:
   - `npm run build && CI=true npm test`
   - `.venv/bin/python -m pytest python/tests`
   - `node scripts/run-parity.mjs`
6. **CI-only gates.** The developer host has Node 24 and Python 3.14, no Docker, no checkov, no
   trivy. A task listed in the CI run matrix records the run id of each named job in its
   hand-back.
   - The orchestrator opens a draft pull request from `task-002-v1-1-hardening` into `main`
     before Task 002-01. `ci.yml` runs on `pull_request` only for branches; a push without the
     PR yields no run.
   - A push waits until the run of the previous push completes. Runs of one PR cancel each
     other (`cancel-in-progress`).
   - A cancelled run is re-run; the hand-back records the id of the completed run.
7. **Host limits.** Python packages go only into `.venv`. No system tool is installed on the
   host. Lock generation uses network access to PyPI, npm, and GitHub. From Task 002-25 on,
   `scripts/smoke-install-py.sh` installs from linux-only locks and runs in CI only.
8. **Cuttable items.** R-12 and R-13 have MVP `No`. Stage 5 and Task 002-07 serve only them.
   The cut procedure is in the Notes.
9. **Documentation.** Each task updates the `.AGENTS.md` files of the directories it edits
   (AC-14.7). The ARCHITECTURE delta already describes the target state. A task that deviates
   from it records the deviation in the PR notes and edits the chunk in the same commit. Task
   002-38 runs the final sweep over all tasks.

**Why rule 4.** Pins and goldens are exact counts and digests. Two tasks computed in parallel
produce two different values for the same line.

**Why the draft PR (rule 6).** `ci.yml` triggers on `push` to `main` and on `pull_request`
(plan review M-2) ⇒ a branch push without an open PR produces no run id.

## RTM Coverage Checklist

One item maps one RTM requirement of [TASK.md](../tasks/task-002-v1-1-hardening.md) §1 to its tasks:

- [ ] [R-01] Hash-locked CI installs, SBOMs, certifi floor — Tasks `002-24`, `002-25`,
  `002-28`, `002-38`
- [ ] [R-02] IaC scanners and arm64 / stop checks in CI — Tasks `002-27a`, `002-27b`,
  `002-29`, `002-30`, `002-38`
- [ ] [R-03] Secure-by-default sidecar and detector clients — Tasks `002-03`, `002-04`,
  `002-08`, `002-09`, `002-29`, `002-37`, `002-38`
- [ ] [R-04] Fail-closed tokenizer digest — Tasks `002-04`, `002-10`, `002-37`, `002-38`
- [ ] [R-05] Closed error code for generic detector failures — Tasks `002-01`, `002-11`,
  `002-38`
- [ ] [R-06] `detect` and `llmJudge` input validation — Tasks `002-03`, `002-12`, `002-13`,
  `002-37`, `002-38`
- [ ] [R-07] Judge rubric limit follows `span.max_units` — Tasks `002-05`, `002-14`, `002-15`,
  `002-37`, `002-38`
- [ ] [R-08] L1 match view: Unicode gaps and Latin diacritics — Tasks `002-06`, `002-16`,
  `002-17`, `002-37`, `002-38`
- [ ] [R-09] One YAML directive rule in both runtimes — Tasks `002-06`, `002-18`, `002-37`,
  `002-38`
- [ ] [R-10] Parity runner and shared test infrastructure — Tasks `002-02`, `002-20`,
  `002-21`, `002-22`, `002-37`, `002-38`
- [ ] [R-11] CI workflow structural-test and deny-proxy residuals — Tasks `002-23`, `002-25`,
  `002-26`, `002-37`, `002-38`
- [ ] [R-12] Performance work-items with identical results (MVP `No`, cuttable) — Tasks
  `002-07`, `002-31`, `002-32`, `002-33`, `002-34`, `002-38`
- [ ] [R-13] Fewer ReDoS false rejections, same safety (MVP `No`, cuttable) — Tasks `002-07`,
  `002-35`, `002-38`
- [ ] [R-14] Version, schema ids, migration, hygiene — Tasks `002-01`, `002-02`, `002-19`,
  `002-36`, `002-37`, `002-38`
- [ ] [R-15] README table of contents and how-it-works figures (operator request, 2026-12-02) —
  Task `002-39`

<!-- contract:sequence -->

## Task Execution Sequence

### Stage 0: Contracts

- [x] [R-05] [R-14] **Task 002-01** — `detector_error`, `decision/2`, `audit/2`, archived `/1`
  schemas (`[SETUP]`, `tdd-strict`)
  - Use Cases: UC-2, UC-4
  - Description File: [002-01](../tasks/task-002-01-contract-detector-error-schema-v2.md)
  - Priority: Critical
  - Dependencies: none
- [x] [R-10] [R-14] **Task 002-02** — `rules/1`, `doc/1` schemas and `corpus/schemas.json`
  (`[SETUP]`, `tdd-strict`)
  - Use Cases: UC-2, UC-3
  - Description File: [002-02](../tasks/task-002-02-contract-rules-doc-schemas.md)
  - Priority: Critical
  - Dependencies: Task 002-01

### Stage 1: Stubs

- [x] [R-03] [R-06] **Task 002-03** — Loopback classifier, option validators,
  `corpus/detector_urls.json`, `corpus/detector_options.json` (`[STUB CREATION]`)
  - Use Cases: UC-1, UC-2
  - Description File: [002-03](../tasks/task-002-03-stub-url-classifier-client-options.md)
  - Priority: Critical
  - Dependencies: none
- [x] [R-03] [R-04] **Task 002-04** — Sidecar startup contract: digest constants, startup codes,
  CLI helpers, digest reproduction (`[STUB CREATION]`)
  - Use Cases: UC-1
  - Description File: [002-04](../tasks/task-002-04-stub-sidecar-startup-contract.md)
  - Priority: Critical
  - Dependencies: none
- [x] [R-07] **Task 002-05** — `maxUnits` option, `wi63-v2` rubric assets and pins, wording
  approval request (`[STUB CREATION]`)
  - Use Cases: UC-2, UC-6
  - Description File: [002-05](../tasks/task-002-05-stub-max-units-rubric-v2.md)
  - Priority: High
  - Dependencies: none
- [x] [R-08] [R-09] **Task 002-06** — L1 view builder, YAML directive gate,
  `corpus/yaml_directives.json` (`[STUB CREATION]`)
  - Use Cases: UC-2, UC-5
  - Description File: [002-06](../tasks/task-002-06-stub-l1-view-yaml-gate.md)
  - Priority: High
  - Dependencies: Task 002-02
- [x] [R-12] [R-13] **Task 002-07** — Performance counters, reference paths, `corpus/redos.json`
  (`[STUB CREATION]`, cuttable)
  - Use Cases: UC-3
  - Description File: [002-07](../tasks/task-002-07-stub-perf-counters-redos-corpus.md)
  - Priority: Medium
  - Dependencies: none

### Stage 2: Logic and Hardening

- [x] [R-03] **Task 002-08** — Client URL rules and `expectedModelSha256` (`[HARDENING]`,
  `tdd-strict`)
  - Use Cases: UC-1, UC-2
  - Description File: [002-08](../tasks/task-002-08-hardening-client-url-rules.md)
  - Priority: Critical
  - Dependencies: Task 002-03
- [x] [R-03] **Task 002-09** — Sidecar bind guard, token length, opt-in, `INGUARD_PORT`
  (`[HARDENING]`, `tdd-strict`)
  - Use Cases: UC-1
  - Description File: [002-09](../tasks/task-002-09-hardening-sidecar-bind-guard.md)
  - Priority: Critical
  - Dependencies: Task 002-04, Task 002-08
- [x] [R-04] **Task 002-10** — Fail-closed tokenizer digest (`[HARDENING]`, `tdd-strict`)
  - Use Cases: UC-1, UC-2
  - Description File: [002-10](../tasks/task-002-10-hardening-tokenizer-digest.md)
  - Priority: Critical
  - Dependencies: Task 002-04
- [x] [R-05] **Task 002-11** — `detector_error` mapping, prefilter coverage, override vectors
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-4
  - Description File: [002-11](../tasks/task-002-11-impl-detector-error-mapping.md)
  - Priority: Critical
  - Dependencies: Task 002-01
- [x] [R-06] **Task 002-12** — Detect-result validation (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-4
  - Description File: [002-12](../tasks/task-002-12-impl-detect-result-validation.md)
  - Priority: High
  - Dependencies: Task 002-11
- [x] [R-06] **Task 002-13** — Construction checks and transport `ValueError` mapping
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-2, UC-4
  - Description File: [002-13](../tasks/task-002-13-impl-construction-checks.md)
  - Priority: High
  - Dependencies: Task 002-08, Task 002-12
- [x] [R-07] **Task 002-14** — `{{MAX_UNITS}}` substitution and `runGuard` `max_units`
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-6
  - Description File: [002-14](../tasks/task-002-14-impl-max-units-substitution.md)
  - Priority: High
  - Dependencies: Task 002-05, Task 002-13
- [x] [R-07] **Task 002-15** — Shipped defaults switch to `wi63-v2` (`[LOGIC IMPLEMENTATION]`)
  - Use Cases: UC-2, UC-6
  - Description File: [002-15](../tasks/task-002-15-impl-switch-to-wi63-v2.md)
  - Priority: High
  - Dependencies: Task 002-14
- [x] [R-08] **Task 002-16** — L1 gap fold and raw pre-pass (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-5
  - Description File: [002-16](../tasks/task-002-16-impl-l1-gap-fold.md)
  - Priority: High
  - Dependencies: Task 002-06
- [x] [R-08] **Task 002-17** — EN diacritic fold, divergence column, lint additions
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-5
  - Description File: [002-17](../tasks/task-002-17-impl-l1-diacritic-fold.md)
  - Priority: High
  - Dependencies: Task 002-16
- [x] [R-09] **Task 002-18** — YAML directive gate for policies and rule packs
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-2
  - Description File: [002-18](../tasks/task-002-18-impl-yaml-directive-gate.md)
  - Priority: High
  - Dependencies: Task 002-06

### Stage 3: Test Infrastructure

- [x] [R-14] **Task 002-19** — Rename `python/tests/fixtures` to `python/tests/synthetic`
  (`[TESTING]`)
  - Use Cases: UC-3
  - Description File: [002-19](../tasks/task-002-19-testing-rename-synthetic-fixtures.md)
  - Priority: Medium
  - Dependencies: none
- [x] [R-10] **Task 002-20** — Parity runner residuals of Q-8 (`[TESTING]`)
  - Use Cases: UC-3
  - Description File: [002-20](../tasks/task-002-20-testing-parity-runner-residuals.md)
  - Priority: High
  - Dependencies: none
- [x] [R-10] **Task 002-21** — Full-set Unicode sweeps of WI-9 (`[TESTING]`)
  - Use Cases: UC-3, UC-5
  - Description File: [002-21](../tasks/task-002-21-testing-unicode-full-set-sweeps.md)
  - Priority: Medium
  - Dependencies: Task 002-17
- [x] [R-10] **Task 002-22** — Byte-level BPE fixture and live multi-byte test (`[TESTING]`)
  - Use Cases: UC-1, UC-3
  - Description File: [002-22](../tasks/task-002-22-testing-bpe-fixture-live.md)
  - Priority: Medium
  - Dependencies: Task 002-10, Task 002-19
- [x] [R-11] **Task 002-23** — Deny-proxy and live-harness residuals of Q-2 and Q-3
  (`[TESTING]`)
  - Use Cases: UC-3
  - Description File: [002-23](../tasks/task-002-23-testing-deny-proxy-harness.md)
  - Priority: Medium
  - Dependencies: Task 002-10

### Stage 4: CI Supply Chain and Infrastructure

- [x] [R-01] **Task 002-24** — Hash locks, dev bounds, certifi floor, lock test
  (`[INFRASTRUCTURE]`)
  - Use Cases: UC-3
  - Description File: [002-24](../tasks/task-002-24-infra-hash-locks.md)
  - Priority: Critical
  - Dependencies: none
- [x] [R-01] [R-11] **Task 002-25** — Hashed installs in CI and the smoke script
  (`[DEPLOYMENT]`)
  - Use Cases: UC-3
  - Description File: [002-25](../tasks/task-002-25-deploy-hashed-ci-installs.md)
  - Priority: Critical
  - Dependencies: Task 002-01, Task 002-19, Task 002-24
- [x] [R-11] **Task 002-26** — Gate 7 script move and CI structural tests (`[DEPLOYMENT]`)
  - Use Cases: UC-3
  - Description File: [002-26](../tasks/task-002-26-deploy-ci-structural-tests.md)
  - Priority: High
  - Dependencies: Task 002-25
- [x] [R-02] **Task 002-27a** — Verified Trivy and cosign installers, tool digests, suppression
  test (`[INFRASTRUCTURE]`)
  - Use Cases: UC-3
  - Description File: [002-27a](../tasks/task-002-27a-infra-iac-tool-installers.md)
  - Priority: High
  - Dependencies: none
- [x] [R-02] **Task 002-27b** — IaC scan job, findings, audit addendum (`[INFRASTRUCTURE]`)
  - Use Cases: UC-3
  - Description File: [002-27b](../tasks/task-002-27b-infra-iac-scan-gate.md)
  - Priority: High
  - Dependencies: Task 002-24, Task 002-26, Task 002-27a, Task 002-29
- [x] [R-01] **Task 002-28** — CycloneDX SBOMs of the npm package and the sidecar image
  (`[INFRASTRUCTURE]`)
  - Use Cases: UC-3
  - Description File: [002-28](../tasks/task-002-28-infra-sbom-artifacts.md)
  - Priority: High
  - Dependencies: Task 002-27b
- [x] [R-02] [R-03] **Task 002-29** — Container port, `CMD`, and `docker stop` exit code
  (`[INFRASTRUCTURE]`)
  - Use Cases: UC-1
  - Description File: [002-29](../tasks/task-002-29-infra-container-port-stop.md)
  - Priority: High
  - Dependencies: Task 002-09, Task 002-10, Task 002-19, Task 002-25
- [x] [R-02] **Task 002-30** — arm64 container smoke job (`[INFRASTRUCTURE]`)
  - Use Cases: UC-1, UC-3
  - Description File: [002-30](../tasks/task-002-30-infra-arm64-gate.md)
  - Priority: High
  - Dependencies: Task 002-24, Task 002-28, Task 002-29

### Stage 5: Performance (MVP `No`, cuttable)

- [x] [R-12] **Task 002-31** — `tool_policy` digest-keyed compile cache
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-3
  - Description File: [002-31](../tasks/task-002-31-perf-tool-policy-cache.md)
  - Priority: Medium
  - Dependencies: Task 002-07
- [x] [R-12] **Task 002-32** — Prepared document for `verifySpan` (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-3
  - Description File: [002-32](../tasks/task-002-32-perf-prepared-document.md)
  - Priority: Medium
  - Dependencies: Task 002-07, Task 002-15
- [x] [R-12] **Task 002-33** — Encode-variant automaton with differential test
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-3
  - Description File: [002-33](../tasks/task-002-33-perf-encode-variant-automaton.md)
  - Priority: Medium
  - Dependencies: Task 002-07
- [x] [R-12] **Task 002-34** — Parallel ReDoS probe test (`[TESTING]`)
  - Use Cases: UC-3
  - Description File: [002-34](../tasks/task-002-34-perf-parallel-probe-test.md)
  - Priority: Medium
  - Dependencies: Task 002-17
- [x] [R-13] **Task 002-35** — ReDoS delimiter-guarded repeats (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-3
  - Description File: [002-35](../tasks/task-002-35-impl-redos-delimiter-repeats.md)
  - Priority: Medium
  - Dependencies: Task 002-07
- [x] [R-13] **Task 002-40** — SEC-19: sound crossing test of the static ReDoS neighbour rule
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-3
  - Description File: [002-40](../tasks/task-002-40-impl-redos-crossing-test.md)
  - Priority: High
  - Dependencies: Task 002-35

### Stage 6: Documentation and Release

- [x] [R-14] **Task 002-36** — Version `0.2.0` in every manifest and constant
  (`[DOCUMENTATION]`)
  - Use Cases: UC-2
  - Description File: [002-36](../tasks/task-002-36-release-version-0-2-0.md)
  - Priority: High
  - Dependencies: Task 002-24
- [x] [R-03] [R-04] [R-06] [R-07] [R-08] [R-09] [R-10] [R-11] [R-14] **Task 002-37** — README,
  CHANGELOG, and the ARCHITECTURE check of the feature tasks (`[DOCUMENTATION]`)
  - Use Cases: UC-1, UC-2
  - Description File: [002-37](../tasks/task-002-37-docs-readme-changelog.md)
  - Priority: High
  - Dependencies: Task 002-08, Task 002-09, Task 002-10, Task 002-13, Task 002-15,
    Task 002-17, Task 002-18, Task 002-23, Task 002-29, Task 002-36
- [x] [R-15] **Task 002-39** — README table of contents and how-it-works figures
  (`[DOCUMENTATION]`)
  - Use Cases: UC-1, UC-2
  - Description File: [002-39](../tasks/task-002-39-docs-readme-toc-figures.md)
  - Priority: Medium
  - Dependencies: Task 002-37
- [x] [R-01] [R-02] [R-03] [R-04] [R-05] [R-06] [R-07] [R-08] [R-09] [R-10] [R-11] [R-12] [R-13]
  [R-14] **Task 002-38** — Ledger closure, final documentation sweep, release preparation
  (`[RELEASE]`)
  - Use Cases: UC-2, UC-3
  - Description File: [002-38](../tasks/task-002-38-release-ledger-closure.md)
  - Priority: Critical
  - Dependencies: Task 002-20, Task 002-21, Task 002-22, Task 002-30, Task 002-31,
    Task 002-32, Task 002-33, Task 002-34, Task 002-35, Task 002-37, Task 002-39, Task 002-40

### Release Gate (after Task 002-38)

The orchestrator runs these steps after Task 002-38 is `done`. Every item blocks the merge.

- [x] [R-14] Local regression on the pull request head:
  - `npm run build && CI=true npm test`
  - `.venv/bin/python -m pytest python/tests`
  - `node scripts/run-parity.mjs`
  - `bash scripts/smoke-install-ts.sh`
  - The Python install smoke is CI-only (rule 7); the gate 3 run ids of Python 3.12 and 3.14
    prove the wheel and sdist install paths.
- [x] [R-14] AC-14.8: all 17 CI jobs pass on the pull request head. The PR description lists
  the 14 existing jobs and gates 9, 10, 11, each with its run id.
- [x] [R-07] T2-OQ-4, AC-7.9: the operator's approval of the `wi63-v2` RU and EN
  `{{MAX_UNITS}}` line exists in the PR.
  - The executor of Task 002-05 requested it in the draft PR right after 002-05 landed.
  - The approval names the sha256 of `assets/rubrics/wi63-v2.ru.txt` and
    `assets/rubrics/wi63-v2.en.txt`.
  - Both files at the pull request head have exactly those digests. A later wording change
    voids the approval (re-run scope in Task 002-05).
  - An approval that arrives after Task 002-38 is `done` triggers the L-2 follow-up of Task
    002-38 first; the Release Gate checks then run again.
- [x] [R-04] AC-4.8: the PR description lists the Hugging Face API oid and the
  `shasum -a 256` of `tokenizer.json` at revision `678a931cd44e0d00c86a6dc9bb23652f8a08cb6c`.
- [x] [R-02] AC-2.2: the PR description cites advisory GHSA-69fq-xp46-6x23 and names the
  excluded Trivy releases `v0.69.4`, `v0.69.5`, `v0.69.6`.
- [x] [R-12] AC-12.5, only if R-12 landed: the PR description holds the before and after
  timings of WI-1 (with the per-call digest cost), WI-2, and WI-3.
- [x] [R-14] AC-14.9: every record flipped in Task 002-38 names the criteria that passed; L-2
  flipped only after the approval above.

Release Gate result, 2026-12-03: every item met. Local regression on `896c8ff` (`npm test` 694, 693
pass, 1 opt-in skip; `pytest` 1175 passed / 5 skipped; `run-parity` 1589 / 0; `smoke-install-ts`
passes); CI run `47039923819` on the pull request head `ba9d5cb`: all 17 jobs green, including the
gate 3 Python install smokes of 3.12 and 3.14. The `wi63-v2` digests at the head equal the approved
ones. The pull request is ready for the operator's merge.

The `v0.2.0` tag is an operator action after the merge (TASK §3).

## Schedule

<!-- contract:schedule -->

```json
{
  "schema": "plan-schedule/v1",
  "tasks": [
    {"id": "002-01", "title": "Error code, schema v2", "stage": "Stage 0 Contracts", "est": 4, "deps": [], "status": "done"},
    {"id": "002-02", "title": "Rules and doc schemas", "stage": "Stage 0 Contracts", "est": 4, "deps": ["002-01"], "status": "done"},
    {"id": "002-03", "title": "Stub URL and options", "stage": "Stage 1 Stubs", "est": 4, "deps": [], "status": "done"},
    {"id": "002-04", "title": "Stub sidecar startup", "stage": "Stage 1 Stubs", "est": 3, "deps": [], "status": "done"},
    {"id": "002-05", "title": "Stub maxUnits, wi63-v2", "stage": "Stage 1 Stubs", "est": 3, "deps": [], "status": "done"},
    {"id": "002-06", "title": "Stub L1 view, YAML gate", "stage": "Stage 1 Stubs", "est": 3, "deps": ["002-02"], "status": "done"},
    {"id": "002-07", "title": "Stub perf counters, redos", "stage": "Stage 1 Stubs", "est": 3, "deps": [], "status": "done"},
    {"id": "002-08", "title": "Client URL rules", "stage": "Stage 2 Logic", "est": 4, "deps": ["002-03"], "status": "done"},
    {"id": "002-09", "title": "Sidecar bind guard, port", "stage": "Stage 2 Logic", "est": 4, "deps": ["002-04", "002-08"], "status": "done"},
    {"id": "002-10", "title": "Fail-closed tokenizer pin", "stage": "Stage 2 Logic", "est": 3, "deps": ["002-04"], "status": "done"},
    {"id": "002-11", "title": "detector_error mapping", "stage": "Stage 2 Logic", "est": 3, "deps": ["002-01"], "status": "done"},
    {"id": "002-12", "title": "Detect result validation", "stage": "Stage 2 Logic", "est": 3, "deps": ["002-11"], "status": "done"},
    {"id": "002-13", "title": "Construction checks", "stage": "Stage 2 Logic", "est": 4, "deps": ["002-08", "002-12"], "status": "done"},
    {"id": "002-14", "title": "MAX_UNITS substitution", "stage": "Stage 2 Logic", "est": 3, "deps": ["002-05", "002-13"], "status": "done"},
    {"id": "002-15", "title": "Ship wi63-v2 defaults", "stage": "Stage 2 Logic", "est": 4, "deps": ["002-14"], "status": "done"},
    {"id": "002-16", "title": "L1 gap fold", "stage": "Stage 2 Logic", "est": 4, "deps": ["002-06"], "status": "done"},
    {"id": "002-17", "title": "L1 diacritic fold, lint", "stage": "Stage 2 Logic", "est": 4, "deps": ["002-16"], "status": "done"},
    {"id": "002-18", "title": "YAML directive gate", "stage": "Stage 2 Logic", "est": 3, "deps": ["002-06"], "status": "done"},
    {"id": "002-19", "title": "Rename test fixtures", "stage": "Stage 3 Test infra", "est": 2, "deps": [], "status": "done"},
    {"id": "002-20", "title": "Parity runner residuals", "stage": "Stage 3 Test infra", "est": 3, "deps": [], "status": "done"},
    {"id": "002-21", "title": "Unicode full-set sweeps", "stage": "Stage 3 Test infra", "est": 3, "deps": ["002-17"], "status": "done"},
    {"id": "002-22", "title": "BPE fixture live test", "stage": "Stage 3 Test infra", "est": 3, "deps": ["002-10", "002-19"], "status": "done"},
    {"id": "002-23", "title": "Deny proxy, harness", "stage": "Stage 3 Test infra", "est": 3, "deps": ["002-10"], "status": "done"},
    {"id": "002-24", "title": "Hash locks and bounds", "stage": "Stage 4 CI supply chain", "est": 4, "deps": [], "status": "done"},
    {"id": "002-25", "title": "Hashed CI installs", "stage": "Stage 4 CI supply chain", "est": 4, "deps": ["002-01", "002-19", "002-24"], "status": "done"},
    {"id": "002-26", "title": "Gate 7 script, CI tests", "stage": "Stage 4 CI supply chain", "est": 4, "deps": ["002-25"], "status": "done"},
    {"id": "002-27a", "title": "IaC tool installers", "stage": "Stage 4 CI supply chain", "est": 3, "deps": [], "status": "done"},
    {"id": "002-27b", "title": "IaC scan gate", "stage": "Stage 4 CI supply chain", "est": 3, "deps": ["002-24", "002-26", "002-27a", "002-29"], "status": "done"},
    {"id": "002-28", "title": "SBOM artifacts", "stage": "Stage 4 CI supply chain", "est": 3, "deps": ["002-27b"], "status": "done"},
    {"id": "002-29", "title": "Container port and stop", "stage": "Stage 4 CI supply chain", "est": 3, "deps": ["002-09", "002-10", "002-19", "002-25"], "status": "done"},
    {"id": "002-30", "title": "arm64 container gate", "stage": "Stage 4 CI supply chain", "est": 3, "deps": ["002-24", "002-28", "002-29"], "status": "done"},
    {"id": "002-31", "title": "Tool policy cache", "stage": "Stage 5 Performance", "est": 3, "deps": ["002-07"], "status": "done"},
    {"id": "002-32", "title": "Prepared document", "stage": "Stage 5 Performance", "est": 3, "deps": ["002-07", "002-15"], "status": "done"},
    {"id": "002-33", "title": "Encode-variant automaton", "stage": "Stage 5 Performance", "est": 4, "deps": ["002-07"], "status": "done"},
    {"id": "002-34", "title": "Parallel probe test", "stage": "Stage 5 Performance", "est": 2, "deps": ["002-17"], "status": "done"},
    {"id": "002-35", "title": "ReDoS delimiter repeats", "stage": "Stage 5 Performance", "est": 3, "deps": ["002-07"], "status": "done"},
    {"id": "002-36", "title": "Version 0.2.0", "stage": "Stage 6 Docs release", "est": 2, "deps": ["002-24"], "status": "done"},
    {"id": "002-37", "title": "README and CHANGELOG", "stage": "Stage 6 Docs release", "est": 4, "deps": ["002-08", "002-09", "002-10", "002-13", "002-15", "002-17", "002-18", "002-23", "002-29", "002-36"], "status": "done"},
    {"id": "002-39", "title": "README TOC and figures", "stage": "Stage 6 Docs release", "est": 2, "deps": ["002-37"], "status": "done"},
    {"id": "002-40", "title": "SEC-19 ReDoS crossing test", "stage": "Stage 5 Performance", "est": 3, "deps": ["002-35"], "status": "done"},
    {"id": "002-38", "title": "Ledger closure, release", "stage": "Stage 6 Docs release", "est": 4, "deps": ["002-20", "002-21", "002-22", "002-30", "002-31", "002-32", "002-33", "002-34", "002-35", "002-37", "002-39", "002-40"], "status": "done"}
  ]
}
```

<!-- generated:plan-gantt-start -->

**Plan chart.** Each bar starts when its last dependency ends and lasts its estimate; the axis counts estimate hours from the start, not dates.

```mermaid
%%{init: {"look": "classic", "themeVariables": {"doneTaskBkgColor": "#C8E6C9", "doneTaskBorderColor": "#2E7D32", "activeTaskBkgColor": "#FFF3C4", "activeTaskBorderColor": "#F9A825", "taskBkgColor": "#FFFFFF", "taskBorderColor": "#9E9E9E", "critBkgColor": "#FFFFFF", "critBorderColor": "#C62828", "taskTextColor": "#212121", "taskTextDarkColor": "#212121"}, "gantt": {"barHeight": 16, "barGap": 4, "topPadding": 50, "fontSize": 12, "sectionFontSize": 12, "numberSectionStyles": 2, "useWidth": 900, "leftPadding": 190, "rightPadding": 311, "topAxis": true}, "themeCSS": ".grid .tick line { stroke-opacity: 0.25; } .activeText0.taskTextOutsideRight, .activeText1.taskTextOutsideRight, .activeText2.taskTextOutsideRight, .activeText3.taskTextOutsideRight, .activeCritText0.taskTextOutsideRight, .activeCritText1.taskTextOutsideRight, .activeCritText2.taskTextOutsideRight, .activeCritText3.taskTextOutsideRight, .doneText0.taskTextOutsideRight, .doneText1.taskTextOutsideRight, .doneText2.taskTextOutsideRight, .doneText3.taskTextOutsideRight, .doneCritText0.taskTextOutsideRight, .doneCritText1.taskTextOutsideRight, .doneCritText2.taskTextOutsideRight, .doneCritText3.taskTextOutsideRight, .activeText0.taskTextOutsideLeft, .activeText1.taskTextOutsideLeft, .activeText2.taskTextOutsideLeft, .activeText3.taskTextOutsideLeft, .activeCritText0.taskTextOutsideLeft, .activeCritText1.taskTextOutsideLeft, .activeCritText2.taskTextOutsideLeft, .activeCritText3.taskTextOutsideLeft, .doneText0.taskTextOutsideLeft, .doneText1.taskTextOutsideLeft, .doneText2.taskTextOutsideLeft, .doneText3.taskTextOutsideLeft, .doneCritText0.taskTextOutsideLeft, .doneCritText1.taskTextOutsideLeft, .doneCritText2.taskTextOutsideLeft, .doneCritText3.taskTextOutsideLeft { fill: #ffffff !important; mix-blend-mode: difference; }"}}%%
gantt
  accTitle: Plan chart
  accDescr: Each bar starts when its last dependency ends and lasts its estimate, the axis counts estimate hours from the start, not dates.
  dateFormat x
  axisFormat %Q
  tickInterval 5millisecond
  todayMarker off
  section Stage 0 Contracts
    002-01 Error code, schema v2:done, crit, t002x01, 0, 4ms
    002-02 Rules and doc schemas:done, t002x02, 4, 4ms
  section Stage 1 Stubs
    002-03 Stub URL and options:done, t002x03, 0, 4ms
    002-04 Stub sidecar startup:done, t002x04, 0, 3ms
    002-05 Stub maxUnits, wi63-v2:done, t002x05, 0, 3ms
    002-07 Stub perf counters, redos:done, t002x07, 0, 3ms
    002-06 Stub L1 view, YAML gate:done, t002x06, 8, 3ms
  section Stage 2 Logic
    002-10 Fail-closed tokenizer pin:done, t002x10, 3, 3ms
    002-08 Client URL rules:done, t002x08, 4, 4ms
    002-11 detector_error mapping:done, crit, t002x11, 4, 3ms
    002-12 Detect result validation:done, crit, t002x12, 7, 3ms
    002-09 Sidecar bind guard, port:done, t002x09, 8, 4ms
    002-13 Construction checks:done, crit, t002x13, 10, 4ms
    002-16 L1 gap fold:done, t002x16, 11, 4ms
    002-18 YAML directive gate:done, t002x18, 11, 3ms
    002-14 MAX_UNITS substitution:done, crit, t002x14, 14, 3ms
    002-17 L1 diacritic fold, lint:done, t002x17, 15, 4ms
    002-15 Ship wi63-v2 defaults:done, crit, t002x15, 17, 4ms
  section Stage 3 Test infra
    002-19 Rename test fixtures:done, t002x19, 0, 2ms
    002-20 Parity runner residuals:done, t002x20, 0, 3ms
    002-22 BPE fixture live test:done, t002x22, 6, 3ms
    002-23 Deny proxy, harness:done, t002x23, 6, 3ms
    002-21 Unicode full-set sweeps:done, t002x21, 19, 3ms
  section Stage 4 CI supply chain
    002-24 Hash locks and bounds:done, t002x24, 0, 4ms
    002-27a IaC tool installers:done, t002x27a, 0, 3ms
    002-25 Hashed CI installs:done, t002x25, 4, 4ms
    002-26 Gate 7 script, CI tests:done, t002x26, 8, 4ms
    002-29 Container port and stop:done, t002x29, 12, 3ms
    002-27b IaC scan gate:done, t002x27b, 15, 3ms
    002-28 SBOM artifacts:done, t002x28, 18, 3ms
    002-30 arm64 container gate:done, t002x30, 21, 3ms
  section Stage 5 Performance
    002-31 Tool policy cache:done, t002x31, 3, 3ms
    002-33 Encode-variant automaton:done, t002x33, 3, 4ms
    002-35 ReDoS delimiter repeats:done, t002x35, 3, 3ms
    002-40 SEC-19 ReDoS crossing…:done, t002x40, 6, 3ms
    002-34 Parallel probe test:done, t002x34, 19, 2ms
    002-32 Prepared document:done, t002x32, 21, 3ms
  section Stage 6 Docs release
    002-36 Version 0.2.0:done, t002x36, 4, 2ms
    002-37 README and CHANGELOG:done, crit, t002x37, 21, 4ms
    002-39 README TOC and figures:done, crit, t002x39, 25, 2ms
    002-38 Ledger closure, release:done, crit, t002x38, 27, 4ms
```

Legend: green fill — done · red border — critical path.

Ready to start: none.

Critical path — 31 h by estimates, 9 of 9 tasks done, 0 h remaining: 002-01 → 002-11 → 002-12 → 002-13 → 002-14 → 002-15 → 002-37 → 002-39 → 002-38.

<!-- generated:plan-gantt-end -->

<!-- contract:coverage -->

## Use Case Coverage

| Use Case | Tasks |
| --- | --- |
| UC-1 | 002-03, 002-04, 002-08, 002-09, 002-10, 002-22, 002-29, 002-30, 002-37 |
| UC-2 | 002-01..002-03, 002-05, 002-06, 002-08, 002-10, 002-13, 002-15, 002-18, 002-36..002-38 |
| UC-3 | 002-02, 002-07, 002-19..002-26, 002-27a, 002-27b, 002-28, 002-30..002-35, 002-38 |
| UC-4 | 002-01, 002-11, 002-12, 002-13 |
| UC-5 | 002-06, 002-16, 002-17, 002-21 |
| UC-6 | 002-05, 002-14, 002-15 |

Use cases of [TASK.md](../tasks/task-002-v1-1-hardening.md) §5:

- UC-1 Operator deploys the sidecar.
- UC-2 Consumer upgrades from `0.1.0` to `0.2.0`.
- UC-3 Maintainer merges a change under CI.
- UC-4 A custom detector fails.
- UC-5 Attacker evades L1 with Unicode separators or marks.
- UC-6 Policy sets `span.max_units` other than 2.

R-12 and R-13 have no use case of their own. Their acceptance runs under UC-3.

## Acceptance Criteria Coverage

Every acceptance criterion of [TASK.md](../tasks/task-002-v1-1-hardening.md) §6 maps to at least one task.

| AC | Tasks | AC | Tasks |
| --- | --- | --- | --- |
| AC-1.1 | 002-24 | AC-7.1 | 002-05 |
| AC-1.2 | 002-25 | AC-7.2 | 002-05 |
| AC-1.3 | 002-25 | AC-7.3 | 002-14 |
| AC-1.4 | 002-24 | AC-7.4 | 002-14 |
| AC-1.5 | 002-24 | AC-7.5 | 002-15 (code), 002-37 (README) |
| AC-1.6 | 002-24, 002-25 | AC-7.6 | 002-14 |
| AC-1.7 | 002-25 | AC-7.7 | 002-14 (source id), 002-37 |
| AC-1.8 | 002-24 | AC-7.8 | 002-37 |
| AC-1.9 | 002-28 | AC-7.9 | 002-05 (draft, approval request), Release Gate |
| AC-2.1 | 002-27b | AC-8.1 | 002-16 |
| AC-2.2 | 002-27a, 002-27b, Release Gate | AC-8.2 | 002-16 |
| AC-2.3 | 002-27b | AC-8.3 | 002-17 |
| AC-2.4 | 002-27a (test), 002-27b | AC-8.4 | 002-16, 002-17 |
| AC-2.5 | 002-27b | AC-8.5 | 002-16, 002-17 |
| AC-2.6 | 002-24 (aarch64 hashes), 002-30 | AC-8.6 | 002-16, 002-17 |
| AC-2.7 | 002-29 | AC-8.7 | 002-38 (SEC-11 residual) |
| AC-3.1 | 002-09 | AC-8.8 | 002-16 |
| AC-3.2 | 002-09 | AC-8.9 | 002-37 |
| AC-3.3 | 002-09 | AC-9.1 | 002-18 |
| AC-3.4 | 002-09 | AC-9.2 | 002-06 (vectors), 002-18 |
| AC-3.5 | 002-09, 002-37 | AC-9.3 | 002-37 |
| AC-3.6 | 002-09 (code), 002-29 (container) | AC-9.4 | 002-38 |
| AC-3.7 | 002-08 | AC-10.1 | 002-20 |
| AC-3.8 | 002-03 (vectors), 002-08, 002-09 | AC-10.2 | 002-20 |
| AC-3.9 | 002-03 (vectors), 002-08 | AC-10.3 | 002-20 |
| AC-3.10 | 002-37 | AC-10.4 | 002-38 (won't-fix note) |
| AC-3.11 | 002-38 | AC-10.5 | 002-20 |
| AC-3.12 | 002-09 | AC-10.6 | 002-38 (won't-fix note) |
| AC-4.1 | 002-04, 002-10 | AC-10.7 | 002-21 |
| AC-4.2 | 002-10 | AC-10.8 | 002-02 |
| AC-4.3 | 002-10 | AC-10.9 | 002-02, 002-37 (README list) |
| AC-4.4 | 002-10 | AC-10.10 | 002-22 |
| AC-4.5 | 002-10 | AC-10.11 | every vector task, 002-38 |
| AC-4.6 | 002-10 | AC-10.12 | 002-22 |
| AC-4.7 | 002-10 | AC-11.1 | 002-26 |
| AC-4.8 | 002-04 (evidence), 002-10, 002-37, Release Gate | AC-11.2 | 002-26 |
| AC-5.1 | 002-01 | AC-11.3 | 002-26 |
| AC-5.2 | 002-01 | AC-11.4 | 002-26 |
| AC-5.3 | 002-11 | AC-11.5 | 002-38 (won't-fix note) |
| AC-5.4 | 002-11 | AC-11.6 | 002-25 |
| AC-5.5 | 002-01, 002-11 | AC-11.7 | 002-37 |
| AC-5.6 | 002-11 | AC-11.8 | 002-23 |
| AC-5.7 | 002-01 | AC-11.9 | 002-23 |
| AC-5.8 | 002-38 | AC-11.10 | 002-23 |
| AC-6.1 | 002-12 | AC-11.11 | 002-23 |
| AC-6.2 | 002-12 | AC-11.12 | 002-37 |
| AC-6.3 | 002-12 | AC-11.13 | 002-38 |
| AC-6.4 | 002-12, 002-37 | AC-11.14 | 002-23 |
| AC-6.5 | 002-13 | AC-12.1 | 002-31 |
| AC-6.6 | 002-13, 002-37 | AC-12.2 | 002-32 |
| AC-6.7 | 002-03 (vectors), 002-13 | AC-12.3 | 002-33 |
| AC-6.8 | 002-37 | AC-12.4 | 002-33 |
| AC-13.1 | 002-35 | AC-12.5 | 002-31, 002-32, 002-33, Release Gate |
| AC-13.2 | 002-35 | AC-12.6 | 002-34 |
| AC-13.3 | 002-07 (vectors), 002-35 | AC-12.7 | 002-31, 002-33 (figures), 002-38 |
| AC-13.4 | 002-38 | AC-14.1 | 002-36 |
| AC-14.2 | 002-01, 002-02 | AC-14.3 | 002-01 |
| AC-14.4 | 002-37 | AC-14.5 | 002-37 |
| AC-14.6 | 002-19 | AC-14.7 | every task, 002-38 (final sweep) |
| AC-14.8 | Release Gate | AC-14.9 | 002-38 |

PLAN-level items of ARCHITECTURE §11:

- AC-10.2, AC-11.9, AC-11.11, AC-11.14, AC-12.6, AC-12.7 — Tasks 002-20, 002-23, 002-34,
  002-38.
- The token clause of AC-3.12 — Task 002-09.
- README: the three sidecar topologies, `localhost` resolved by the operating system, a token
  from a cryptographic random source — Task 002-37.
- CHANGELOG: every transport `ValueError` maps to `judge_invalid`, a non-parse error included —
  Task 002-37.

## CI Run Matrix

Every task that edits library code or a corpus observes gates 2, 3, and 5 on its push. Their
Node 22 and Python 3.12 entries exist only in CI. The table names the further jobs each task
needs. Gate 9 scans `docker/sidecar.Dockerfile` and `.github/workflows/ci.yml` from Task 002-27b
on, so every later task that edits either file observes gate 9.

| Task | Further CI jobs |
| --- | --- |
| 002-01 | gate 1; smoke installs of gates 2 and 3 (archive absent) |
| 002-02 | gate 1 (schema corpus); gate 4 (packs validate against `rules/1`) |
| 002-05 | gate 1 (rubric pins) |
| 002-09 | gate 8 (token-bearing container smoke) |
| 002-10 | gate 8 (fixture tokenizer digest) |
| 002-15 | gate 1 (default-v1 without `stop`), gate 7 (baseline check) |
| 002-16, 002-17 | gate 4; gate 3 unicode, three entries |
| 002-18 | gate 4 |
| 002-19 | gate 5 (fixture step), gate 8 (renamed `PYTHONPATH`) |
| 002-21 | gate 3 unicode, three entries |
| 002-22 | gate 5 with the BPE fixture built and its live tests run (AC-10.12) |
| 002-23 | gate 7 (deny proxy) |
| 002-24 | gates 6 and 8 (regenerated sidecar lock) |
| 002-25 | all 14 existing jobs |
| 002-26 | gates 4 and 7 |
| 002-27b | gate 9 (new) |
| 002-28 | gates 8, 9, and 11 (new) |
| 002-29 | gate 8 |
| 002-30 | gates 9 and 10 (new) |
| 002-35 | gate 4 (lint uses the changed static check) |
| 002-36 | smoke installs of gates 2 and 3 |
| 002-38 | all 17 jobs on the pull request head |

## Notes

- **Ledger closure.** TASK §7 (amended 2026-12-01): every record flips in Task 002-38, after the
  CI run that proves its criteria. L-2 flips only after the operator approves the merged
  `wi63-v2.*` bytes.
- **Open question carried.** T2-OQ-4 blocks the merge only. Task 002-05 drafts both lines and
  requests the approval in the draft PR; the Release Gate checks it.
- **Not planned.** The T2-OQ-1 follow-up SEC record (owner: operator or reviewer) and the
  `v0.2.0` tag (operator action) are outside this plan.
- **Cut procedure for R-12 and R-13.**
  - Owner: the operator. Decision point: before Task 002-07 starts. Default: both land.
  - The unit of a cut is one task of Stage 5 with its work-items: 002-31 (WI-1), 002-32
    (WI-2), 002-33 (WI-3), 002-34 (WI-10), 002-35 (WI-8, SEC-1 text).
  - A landed task closes its work-items in Task 002-38. A cut task's work-items stay `open`.
  - A cut after Task 002-07 landed removes the matching stub parts of 002-07 in the cut commit:
    counters, delegating modules, `corpus/redos.json` and its pins, and their stub tests.
  - With every Stage 5 task cut, Task 002-07 is not run at all.
  - The executor removes the cut entries from the schedule block and from the dependencies of
    Task 002-38, then runs `plan_gantt.py --write`.
  - P-2 is refreshed only from the figures of a landed task (AC-12.7).
