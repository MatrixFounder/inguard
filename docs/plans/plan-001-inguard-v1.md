# Development Plan: TASK 001 — inguard v1

- **Task ID:** 001 (`inguard-v1`)
- **Specification:** [TASK.md](../tasks/task-001-inguard-v1.md)
- **Architecture:** [ARCHITECTURE.md](../ARCHITECTURE.md)
- **Methodology:** Stub-First (`[STUB CREATION]` before `[LOGIC IMPLEMENTATION]`), `tdd-strict` on
  security-critical modules, separate hardening and infrastructure tasks.

## RTM Coverage Checklist

One checklist item maps one RTM requirement from [TASK.md](../tasks/task-001-inguard-v1.md) §1 to its implementing tasks:

- [x] [R-01] Fail-closed on detector or policy errors — Tasks `001-02`, `001-07`, `001-08`,
  `001-18`, `001-18a`, `001-19`, `001-20`
- [x] [R-02] Code-computed severity — Tasks `001-02`, `001-08`, `001-18a`, `001-19`, `001-20`
- [x] [R-03] L2 quote verification and critical retry — Tasks `001-06`, `001-08`, `001-15`,
  `001-20`
- [x] [R-04] Universal text-free audit record — Tasks `001-02`, `001-08`, `001-19`, `001-20`,
  `001-24`
- [x] [R-05] Classifier as window prefilter — Tasks `001-07`, `001-08`, `001-18`, `001-18a`,
  `001-20`
- [x] [R-06] Safe v1 default without `stop` — Tasks `001-03`, `001-08`, `001-19`, `001-20`,
  `001-26`
- [x] [R-07] L0 nonce fence and asset pins — Tasks `001-03`, `001-05`, `001-12`, `001-26`
- [x] [R-08] Configurable input secret redaction — Tasks `001-05`, `001-13`
- [x] [R-09] Pre-delivery output inspection — Tasks `001-06`, `001-16`
- [x] [R-10] Deny-by-default copilot tool policy — Tasks `001-02`, `001-06`, `001-17`
- [x] [R-11] CI regression and rule linting — Tasks `001-03`, `001-05`, `001-08`, `001-10`,
  `001-14`, `001-22`, `001-24`, `001-25`, `001-26`
- [x] [R-12] Isolated Python ONNX sidecar — Tasks `001-02`, `001-07`, `001-09`, `001-18`,
  `001-21`, `001-23`, `001-25`, `001-26`
- [x] [R-13] TS and Python parity on shared schemas — Tasks `001-01`, `001-02`, `001-04`,
  `001-08`, `001-10`, `001-11`, `001-15`, `001-17`, `001-19`, `001-20`, `001-22`, `001-24`,
  `001-26`
- [x] [R-14] Port owner assets with tests — Tasks `001-03`, `001-04`, `001-05`, `001-06`,
  `001-10`, `001-11`, `001-12`, `001-13`, `001-14`, `001-15`, `001-16`, `001-19`, `001-20`,
  `001-24`

<!-- contract:sequence -->

## Task Execution Sequence

### Stage 0: Setup, Schemas, and Assets

- [x] **Task 001-01** — Repo and dual-runtime build scaffold (`[SETUP]`)
  - Use Cases: UC-6
  - RTM: R-13
  - Description File: [task-001-01-repo-dual-runtime-scaffold.md](../tasks/task-001-01-repo-dual-runtime-scaffold.md)
  - Priority: Critical
  - Dependencies: none
- [x] **Task 001-02** — Seven JSON Schemas and dual-runtime loaders (`[SETUP]`)
  - Use Cases: UC-1, UC-5, UC-6, UC-7
  - RTM: R-01, R-02, R-04, R-10, R-12, R-13
  - Description File: [task-001-02-json-schemas-and-validators.md](../tasks/task-001-02-json-schemas-and-validators.md)
  - Priority: Critical
  - Dependencies: Task 001-01
- [x] **Task 001-03** — Pinned templates, rubrics, rules, and default policy (`[SETUP]`)
  - Use Cases: UC-1, UC-2, UC-6
  - RTM: R-06, R-07, R-11, R-14
  - Description File: [task-001-03-assets-policies-and-pins.md](../tasks/task-001-03-assets-policies-and-pins.md)
  - Priority: Critical
  - Dependencies: Task 001-02

### Stage 1: Structure Creation and Stubs

- [x] **Task 001-04** — Shared types, leaf helpers, and `normalize` stubs (`[STUB CREATION]`)
  - Use Cases: UC-1, UC-4, UC-6
  - RTM: R-13, R-14
  - Description File: [task-001-04-stub-leaf-and-normalize.md](../tasks/task-001-04-stub-leaf-and-normalize.md)
  - Priority: Critical
  - Dependencies: Task 001-02
- [x] **Task 001-05** — `fence`, `secrets`, and `rules` stubs (`[STUB CREATION]`)
  - Use Cases: UC-1, UC-2, UC-3, UC-6
  - RTM: R-07, R-08, R-11, R-14
  - Description File: [task-001-05-stub-fence-secrets-rules.md](../tasks/task-001-05-stub-fence-secrets-rules.md)
  - Priority: High
  - Dependencies: Task 001-03, Task 001-04
- [x] **Task 001-06** — `span`, `output`, and `tool_policy` stubs (`[STUB CREATION]`)
  - Use Cases: UC-1, UC-4, UC-5
  - RTM: R-03, R-09, R-10, R-14
  - Description File: [task-001-06-stub-span-output-tool-policy.md](../tasks/task-001-06-stub-span-output-tool-policy.md)
  - Priority: High
  - Dependencies: Task 001-04, Task 001-05
- [x] **Task 001-07** — `detectors` interfaces, stubs, and transport fixtures (`[STUB CREATION]`)
  - Use Cases: UC-1, UC-7
  - RTM: R-01, R-05, R-12
  - Description File: [task-001-07-stub-detectors.md](../tasks/task-001-07-stub-detectors.md)
  - Priority: High
  - Dependencies: Task 001-02, Task 001-04, Task 001-05
- [x] **Task 001-08** — `core`, `eval-kit`/`eval_kit`, and root barrel stubs (`[STUB CREATION]`)
  - Use Cases: UC-1, UC-3, UC-4, UC-5, UC-6
  - RTM: R-01, R-02, R-03, R-04, R-05, R-06, R-11, R-13
  - Description File: [task-001-08-stub-core-and-eval-kit.md](../tasks/task-001-08-stub-core-and-eval-kit.md)
  - Priority: Critical
  - Dependencies: Task 001-04, Task 001-05, Task 001-06, Task 001-07
- [x] **Task 001-09** — Python sidecar stubs and synthetic ONNX fixture (`[STUB CREATION]`)
  - Use Cases: UC-7
  - RTM: R-12
  - Description File: [task-001-09-stub-sidecar.md](../tasks/task-001-09-stub-sidecar.md)
  - Priority: High
  - Dependencies: Task 001-02

### Stage 2: Logic Implementation

- [x] **Task 001-10** — RFC 8785 `_canonical` and static `_redos` (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-1, UC-5, UC-6
  - RTM: R-11, R-13, R-14
  - Description File: [task-001-10-impl-canonical-and-redos.md](../tasks/task-001-10-impl-canonical-and-redos.md)
  - Priority: Critical
  - Dependencies: Task 001-04
- [x] **Task 001-11** — `normalize` and `matchView` logic (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1, UC-4
  - RTM: R-13, R-14
  - Description File: [task-001-11-impl-normalize.md](../tasks/task-001-11-impl-normalize.md)
  - Priority: Critical
  - Dependencies: Task 001-04
- [x] **Task 001-12** — `fence` nonce framing and `verifyAssetPins` (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-2
  - RTM: R-07, R-14
  - Description File: [task-001-12-impl-fence.md](../tasks/task-001-12-impl-fence.md)
  - Priority: High
  - Dependencies: Task 001-05
- [x] **Task 001-13** — `secrets` redaction and `encodeVariants` (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-3
  - RTM: R-08, R-14
  - Description File: [task-001-13-impl-secrets.md](../tasks/task-001-13-impl-secrets.md)
  - Priority: High
  - Dependencies: Task 001-05, Task 001-10
- [x] **Task 001-14** — `rules` evaluation and dual ReDoS linter (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-1, UC-6
  - RTM: R-11, R-14
  - Description File: [task-001-14-impl-rules.md](../tasks/task-001-14-impl-rules.md)
  - Priority: High
  - Dependencies: Task 001-05, Task 001-10, Task 001-11
- [x] **Task 001-15** — Multi-unit `span` verifier (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1
  - RTM: R-03, R-13, R-14
  - Description File: [task-001-15-impl-span.md](../tasks/task-001-15-impl-span.md)
  - Priority: High
  - Dependencies: Task 001-06, Task 001-11
- [x] **Task 001-16** — `output` inspection, `decideOutput`, and escaper (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-4
  - RTM: R-09, R-14
  - Description File: [task-001-16-impl-output.md](../tasks/task-001-16-impl-output.md)
  - Priority: High
  - Dependencies: Task 001-06, Task 001-11, Task 001-13
- [x] **Task 001-17** — `tool_policy` engine and approval verifier (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-5
  - RTM: R-10, R-13
  - Description File: [task-001-17-impl-tool-policy.md](../tasks/task-001-17-impl-tool-policy.md)
  - Priority: High
  - Dependencies: Task 001-06, Task 001-10
- [x] **Task 001-18** — `detectors` windowing, tokenizers, and `httpDetector`
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1, UC-7
  - RTM: R-01, R-05, R-12
  - Description File: [task-001-18-impl-detectors.md](../tasks/task-001-18-impl-detectors.md)
  - Priority: Critical
  - Dependencies: Task 001-07
- [x] **Task 001-18a** — `detectors` `llmJudge` and `detect` runner
  (`[LOGIC IMPLEMENTATION]`, `tdd-strict`)
  - Use Cases: UC-1
  - RTM: R-01, R-02, R-05
  - Description File: [task-001-18a-impl-llm-judge.md](../tasks/task-001-18a-impl-llm-judge.md)
  - Priority: Critical
  - Dependencies: Task 001-07, Task 001-12
- [x] **Task 001-19** — `core` policy, `severityOf`, `decide`, and audit (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-1, UC-3, UC-4, UC-5
  - RTM: R-01, R-02, R-04, R-06, R-13, R-14
  - Description File: [task-001-19-impl-core-policy-audit.md](../tasks/task-001-19-impl-core-policy-audit.md)
  - Priority: Critical
  - Dependencies: Task 001-08, Task 001-10
- [x] **Task 001-20** — `core.runGuard` orchestration and A5 retry loop (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-1
  - RTM: R-01, R-02, R-03, R-04, R-05, R-06, R-13, R-14
  - Description File: [task-001-20-impl-core-runguard.md](../tasks/task-001-20-impl-core-runguard.md)
  - Priority: Critical
  - Dependencies: Task 001-14, Task 001-15, Task 001-18, Task 001-18a, Task 001-19
- [x] **Task 001-21** — Python ONNX sidecar core and HTTP handlers (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-7
  - RTM: R-12
  - Description File: [task-001-21-impl-sidecar-core.md](../tasks/task-001-21-impl-sidecar-core.md)
  - Priority: High
  - Dependencies: Task 001-09
- [x] **Task 001-22** — `eval-kit` / `eval_kit` and offline promptfoo (`[LOGIC IMPLEMENTATION]`,
  `tdd-strict`)
  - Use Cases: UC-6
  - RTM: R-11, R-13
  - Description File: [task-001-22-impl-eval-kit.md](../tasks/task-001-22-impl-eval-kit.md)
  - Priority: High
  - Dependencies: Task 001-08, Task 001-16, Task 001-17, Task 001-20

### Stage 3: Security Hardening and Cross-Runtime Parity

- [x] **Task 001-23** — Sidecar bearer auth, streaming `413`, and live client tests (`[HARDENING]`,
  `tdd-strict`)
  - Use Cases: UC-7
  - RTM: R-12
  - Description File: [task-001-23-hardening-sidecar-auth-413.md](../tasks/task-001-23-hardening-sidecar-auth-413.md)
  - Priority: High
  - Dependencies: Task 001-18, Task 001-21
- [x] **Task 001-24** — Cross-runtime golden corpus parity and audit suite (`[TESTING]`)
  - Use Cases: UC-1, UC-6
  - RTM: R-04, R-11, R-13, R-14
  - Description File: [task-001-24-cross-runtime-parity-suite.md](../tasks/task-001-24-cross-runtime-parity-suite.md)
  - Priority: Critical
  - Dependencies: Task 001-13, Task 001-16, Task 001-17, Task 001-20, Task 001-22, Task 001-23

### Stage 4: Containerization, CI/CD, and Packaging

- [x] **Task 001-25** — Sidecar Dockerfile and offline deny proxy (`[INFRASTRUCTURE]`)
  - Use Cases: UC-6, UC-7
  - RTM: R-11, R-12
  - Description File: [task-001-25-infra-sidecar-docker.md](../tasks/task-001-25-infra-sidecar-docker.md)
  - Priority: High
  - Dependencies: Task 001-23
- [x] **Task 001-26** — GitHub Actions CI, isolated install smoke, and README (`[DEPLOYMENT]`)
  - Use Cases: UC-6, UC-7
  - RTM: R-06, R-07, R-11, R-12, R-13
  - Description File: [task-001-26-ci-packaging-release-gate.md](../tasks/task-001-26-ci-packaging-release-gate.md)
  - Priority: High
  - Dependencies: Task 001-24, Task 001-25

### Release Gate (after Task 001-26)

The [TASK.md](../tasks/task-001-inguard-v1.md) §6 Acceptance Gate closes v1. The orchestrator runs these steps after Task
001-26 is `done`:

- [x] Full regression: `npm run build && npm test`, `pytest python/tests/`,
  `node scripts/run-parity.mjs`, both isolated install smoke scripts.
  - 2026-11-30, local (macOS, Node 24, Python 3.14.8, `CI=true`): `npm test` 334/334, 0 skipped;
    `pytest` 534 passed, 5 skipped (real-mirror opt-in); `run-parity` 907 vectors, 0 diffs;
    `smoke-install-py.sh` wheel + sdist OK; `smoke-install-ts.sh` tarball (ESM + CJS) OK and
    `git+file://` OK (on commit `f67e1bd`).
- [x] `/security-audit` over `ts/src/`, `python/inguard/`, `schemas/`, `assets/`, `docker/`,
  `eval/`: `0` `CRITICAL`/`HIGH` findings. Findings below `HIGH` go to `docs/KNOWN_ISSUES.md`.
  - [docs/audit/security-001.md](../audit/security-001.md): C-1 (CRITICAL, pip-vendored certifi in
    the CI/dev toolchain) fixed in remediation iteration 1; 0 CRITICAL / 0 HIGH after remediation.
    MEDIUM/LOW: SEC-9..SEC-16. The `iac` / `iac-misconfig` scan slots are `NOT_RUN` (checkov and
    trivy not installed): Q-7.
- [x] `npm audit --audit-level=high` and `pip-audit`: zero unmitigated advisories.
  - `npm audit` root and `eval/`: 0 vulnerabilities. `pip-audit`: `.venv`, `docker/requirements-*.lock`
    and `scripts/requirements-pip.lock`: no known vulnerabilities.
- [x] Gates that need Docker or GitHub Actions (`docker/test-sidecar-container.sh`, offline
  `promptfoo` under `--network=none`) pass in CI. A local run without Docker records them as
  `not run`.
  - GitHub Actions run 46477045942 (commit `d6e9d51`): all 14 jobs of gates 1-8 pass, including
    `gate 8 - sidecar container smoke` and `gate 7 - offline promptfoo (network=none)`. Runs
    46459453802 and 46475493467 failed first on Node 22 / Python 3.12 only (npm 10 eval lock,
    Python 3.12 Unicode residual U+1171E, ReDoS probe timing, Node 22 `^` URL encoding (L-10),
    npm 10 `prepare` on `npm pack --ignore-scripts`); all fixed. Q-1 and Q-5 closed; residual
    arm64 / `STOPSIGNAL` coverage: Q-10.

## Schedule

<!-- contract:schedule -->

```json
{
  "schema": "plan-schedule/v1",
  "tasks": [
    {"id": "001-01", "title": "Repo dual-runtime setup", "stage": "Stage 0 Setup", "est": 2, "deps": [], "status": "done"},
    {"id": "001-02", "title": "Seven JSON schemas", "stage": "Stage 0 Setup", "est": 4, "deps": ["001-01"], "status": "done"},
    {"id": "001-03", "title": "Pinned assets and rules", "stage": "Stage 0 Setup", "est": 3, "deps": ["001-02"], "status": "done"},
    {"id": "001-04", "title": "Stub types and normalize", "stage": "Stage 1 Stubs", "est": 3, "deps": ["001-02"], "status": "done"},
    {"id": "001-05", "title": "Stub fence secrets rules", "stage": "Stage 1 Stubs", "est": 3, "deps": ["001-03", "001-04"], "status": "done"},
    {"id": "001-06", "title": "Stub span output tool", "stage": "Stage 1 Stubs", "est": 3, "deps": ["001-04", "001-05"], "status": "done"},
    {"id": "001-07", "title": "Stub detectors transport", "stage": "Stage 1 Stubs", "est": 3, "deps": ["001-02", "001-04", "001-05"], "status": "done"},
    {"id": "001-08", "title": "Stub core and eval-kit", "stage": "Stage 1 Stubs", "est": 3, "deps": ["001-04", "001-05", "001-06", "001-07"], "status": "done"},
    {"id": "001-09", "title": "Stub Python sidecar", "stage": "Stage 1 Stubs", "est": 3, "deps": ["001-02"], "status": "done"},
    {"id": "001-10", "title": "Impl canonical and redos", "stage": "Stage 2 Logic", "est": 3, "deps": ["001-04"], "status": "done"},
    {"id": "001-11", "title": "Impl normalize matchView", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-04"], "status": "done"},
    {"id": "001-12", "title": "Impl fence and pin check", "stage": "Stage 2 Logic", "est": 3, "deps": ["001-05"], "status": "done"},
    {"id": "001-13", "title": "Impl secrets redaction", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-05", "001-10"], "status": "done"},
    {"id": "001-14", "title": "Impl rules and linter", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-05", "001-10", "001-11"], "status": "done"},
    {"id": "001-15", "title": "Impl multi-unit span", "stage": "Stage 2 Logic", "est": 3, "deps": ["001-06", "001-11"], "status": "done"},
    {"id": "001-16", "title": "Impl output and escaper", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-06", "001-11", "001-13"], "status": "done"},
    {"id": "001-17", "title": "Impl tool policy engine", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-06", "001-10"], "status": "done"},
    {"id": "001-18", "title": "Impl windows HTTP client", "stage": "Stage 2 Logic", "est": 3, "deps": ["001-07"], "status": "done"},
    {"id": "001-18a", "title": "Impl llmJudge detect", "stage": "Stage 2 Logic", "est": 3, "deps": ["001-07", "001-12"], "status": "done"},
    {"id": "001-19", "title": "Impl core policy audit", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-08", "001-10"], "status": "done"},
    {"id": "001-20", "title": "Impl runGuard A5 retry", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-14", "001-15", "001-18", "001-18a", "001-19"], "status": "done"},
    {"id": "001-21", "title": "Impl sidecar ONNX core", "stage": "Stage 2 Logic", "est": 4, "deps": ["001-09"], "status": "done"},
    {"id": "001-22", "title": "Impl eval-kit promptfoo", "stage": "Stage 2 Logic", "est": 3, "deps": ["001-08", "001-16", "001-17", "001-20"], "status": "done"},
    {"id": "001-23", "title": "Sidecar auth and 413 cap", "stage": "Stage 3 Hardening", "est": 3, "deps": ["001-18", "001-21"], "status": "done"},
    {"id": "001-24", "title": "Cross-runtime parity", "stage": "Stage 3 Hardening", "est": 4, "deps": ["001-13", "001-16", "001-17", "001-20", "001-22", "001-23"], "status": "done"},
    {"id": "001-25", "title": "Sidecar Docker offline", "stage": "Stage 4 Infra CI", "est": 3, "deps": ["001-23"], "status": "done"},
    {"id": "001-26", "title": "CI pipeline and pkg", "stage": "Stage 4 Infra CI", "est": 3, "deps": ["001-24", "001-25"], "status": "done"}
  ]
}
```

<!-- generated:plan-gantt-start -->

**Plan chart.** Each bar starts when its last dependency ends and lasts its estimate; the axis counts estimate hours from the start, not dates.

```mermaid
%%{init: {"look": "classic", "themeVariables": {"doneTaskBkgColor": "#C8E6C9", "doneTaskBorderColor": "#2E7D32", "activeTaskBkgColor": "#FFF3C4", "activeTaskBorderColor": "#F9A825", "taskBkgColor": "#FFFFFF", "taskBorderColor": "#9E9E9E", "critBkgColor": "#FFFFFF", "critBorderColor": "#C62828", "taskTextColor": "#212121", "taskTextDarkColor": "#212121"}, "gantt": {"barHeight": 16, "barGap": 4, "topPadding": 50, "fontSize": 12, "sectionFontSize": 12, "numberSectionStyles": 2, "useWidth": 900, "leftPadding": 147, "rightPadding": 261}, "themeCSS": ".grid .tick line { stroke-opacity: 0.25; } .activeText0.taskTextOutsideRight, .activeText1.taskTextOutsideRight, .activeText2.taskTextOutsideRight, .activeText3.taskTextOutsideRight, .activeCritText0.taskTextOutsideRight, .activeCritText1.taskTextOutsideRight, .activeCritText2.taskTextOutsideRight, .activeCritText3.taskTextOutsideRight, .doneText0.taskTextOutsideRight, .doneText1.taskTextOutsideRight, .doneText2.taskTextOutsideRight, .doneText3.taskTextOutsideRight, .doneCritText0.taskTextOutsideRight, .doneCritText1.taskTextOutsideRight, .doneCritText2.taskTextOutsideRight, .doneCritText3.taskTextOutsideRight, .activeText0.taskTextOutsideLeft, .activeText1.taskTextOutsideLeft, .activeText2.taskTextOutsideLeft, .activeText3.taskTextOutsideLeft, .activeCritText0.taskTextOutsideLeft, .activeCritText1.taskTextOutsideLeft, .activeCritText2.taskTextOutsideLeft, .activeCritText3.taskTextOutsideLeft, .doneText0.taskTextOutsideLeft, .doneText1.taskTextOutsideLeft, .doneText2.taskTextOutsideLeft, .doneText3.taskTextOutsideLeft, .doneCritText0.taskTextOutsideLeft, .doneCritText1.taskTextOutsideLeft, .doneCritText2.taskTextOutsideLeft, .doneCritText3.taskTextOutsideLeft { fill: #ffffff !important; mix-blend-mode: difference; }"}}%%
gantt
  accTitle: Plan chart
  accDescr: Each bar starts when its last dependency ends and lasts its estimate, the axis counts estimate hours from the start, not dates.
  dateFormat x
  axisFormat %Q
  tickInterval 5millisecond
  todayMarker off
  section Stage 0 Setup
    001-01 Repo dual-runtime setup:done, crit, t001x01, 0, 2ms
    001-02 Seven JSON schemas:done, crit, t001x02, 2, 4ms
    001-03 Pinned assets and rules:done, crit, t001x03, 6, 3ms
  section Stage 1 Stubs
    001-04 Stub types and normalize:done, t001x04, 6, 3ms
    001-09 Stub Python sidecar:done, t001x09, 6, 3ms
    001-05 Stub fence secrets rules:done, crit, t001x05, 9, 3ms
    001-06 Stub span output tool:done, crit, t001x06, 12, 3ms
    001-07 Stub detectors transport:done, t001x07, 12, 3ms
    001-08 Stub core and eval-kit:done, crit, t001x08, 15, 3ms
  section Stage 2 Logic
    001-10 Impl canonical and redos:done, t001x10, 9, 3ms
    001-11 Impl normalize matchView:done, t001x11, 9, 4ms
    001-21 Impl sidecar ONNX core:done, t001x21, 9, 4ms
    001-12 Impl fence and pin check:done, t001x12, 12, 3ms
    001-13 Impl secrets redaction:done, t001x13, 12, 4ms
    001-14 Impl rules and linter:done, t001x14, 13, 4ms
    001-15 Impl multi-unit span:done, t001x15, 15, 3ms
    001-17 Impl tool policy engine:done, t001x17, 15, 4ms
    001-18 Impl windows HTTP client:done, t001x18, 15, 3ms
    001-18a Impl llmJudge detect:done, t001x18a, 15, 3ms
    001-16 Impl output and escaper:done, t001x16, 16, 4ms
    001-19 Impl core policy audit:done, crit, t001x19, 18, 4ms
    001-20 Impl runGuard A5 retry:done, crit, t001x20, 22, 4ms
    001-22 Impl eval-kit promptfoo:done, crit, t001x22, 26, 3ms
  section Stage 3 Hardening
    001-23 Sidecar auth and 413 cap:done, t001x23, 18, 3ms
    001-24 Cross-runtime parity:done, crit, t001x24, 29, 4ms
  section Stage 4 Infra CI
    001-25 Sidecar Docker offline:done, t001x25, 21, 3ms
    001-26 CI pipeline and pkg:done, crit, t001x26, 33, 3ms
```

Legend: green fill — done · red border — critical path.

Ready to start: none.

Critical path — 36 h by estimates, 11 of 11 tasks done, 0 h remaining: 001-01 → 001-02 → 001-03 → 001-05 → 001-06 → 001-08 → 001-19 → 001-20 → 001-22 → 001-24 → 001-26. Also at zero slack: 001-04, 001-07.

<!-- generated:plan-gantt-end -->

<!-- contract:coverage -->

## Use Case Coverage

| Use Case | Tasks |
| --- | --- |
| UC-1 | 001-02..001-08, 001-10, 001-11, 001-14, 001-15, 001-18, 001-18a, 001-19, 001-20, 001-24 |
| UC-2 | 001-03, 001-05, 001-12 |
| UC-3 | 001-05, 001-08, 001-13, 001-19 |
| UC-4 | 001-04, 001-06, 001-08, 001-11, 001-16, 001-19 |
| UC-5 | 001-02, 001-06, 001-08, 001-10, 001-17, 001-19 |
| UC-6 | 001-01, 001-02, 001-03, 001-04, 001-05, 001-08, 001-10, 001-14, 001-22, 001-24, 001-25, 001-26 |
| UC-7 | 001-02, 001-07, 001-09, 001-18, 001-21, 001-23, 001-25, 001-26 |
