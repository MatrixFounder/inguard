# Architecture: inguard v1

> This is a living INDEX. Section bodies live in docs/architectures/.

Release line `0.5.0` (TASK 007, `horizon-weights-and-threshold`) on top of `0.4.0` (TASK 006,
`horizon-tokenizer-pin-and-reprobe`), `0.3.0` (TASK 003,
`redos-residuals-decision-spike`), `0.2.0` (TASK 002, `v1-1-hardening`) and `0.1.0` (TASK 001, `inguard-v1`). TASK 004 (`decision-composite-and-or`)
changes no shipped code.
Section numbers (`section 5.2`, rule `C-9`) are stable across the chunks.

## Table of Contents

1. [Task Description](#1-task-description) (inline)
2. [Functional Architecture](architectures/functional-architecture.md)
3. [System Architecture](architectures/system-architecture.md)
4. [Data Model](architectures/data-model.md)
5. [Interfaces and Contract Rules](architectures/interfaces-and-contract-rules.md)
6. [Technology Stack](architectures/technology-stack.md)
7. [Security](architectures/security.md)
8. [Scalability and Performance](architectures/scalability-and-performance.md)
9. [Reliability and Fault Tolerance](architectures/reliability-and-fault-tolerance.md)
10. [Deployment and CI/CD](architectures/deployment-and-ci-cd.md)
11. [Open Questions](#11-open-questions) (inline)
12. [Architecture Decisions](architectures/architecture-decisions.md)

---

## 1. Task Description

Source of truth: [TASK.md](TASK.md) (TASK 007, `horizon-weights-and-threshold`). TASK 006
(`horizon-tokenizer-pin-and-reprobe`) is archived at
[task-006](tasks/task-006-horizon-tokenizer-pin-and-reprobe.md). TASK 004
(`decision-composite-and-or`) is archived at
[task-004](tasks/task-004-decision-composite-and-or.md). TASK 003
(`redos-residuals-decision-spike`) is archived at
[task-003](tasks/task-003-redos-residuals-decision-spike.md). TASK 002
(`v1-1-hardening`) is archived at [task-002](tasks/task-002-v1-1-hardening.md), TASK 001
(`inguard-v1`) at [tasks/task-001-inguard-v1.md](tasks/task-001-inguard-v1.md).

`inguard` v1 is a dual-runtime prompt-injection guard library (TypeScript and Python) paired with
an isolated Python ONNX classifier sidecar. It inspects untrusted external text, fences prompt
inputs, redacts configured secrets, inspects model outputs, enforces deny-by-default copilot tool
policies, and runs offline regression suites in CI.

TASK 002 closes the open known issues and work-items of TASK 001. Its scope:

- secure defaults for the sidecar and the detector clients;
- a fail-closed tokenizer digest;
- the closed code `detector_error`, with schema ids `inguard.decision/2` and `inguard.audit/2`;
- the judge rubric `wi63-v2` with `span.max_units`;
- wider L1 matching and one YAML directive rule;
- hash-locked CI with IaC scanners, SBOMs, and an arm64 job;
- shared parity infrastructure.

TASK 003 scope:

- rule C-2 closes SEC-19 gaps 4 and 6 and residuals 7 to 9 (AD-14);
- the SEC-18 recheck is recorded, and `ci/locks/checkov.lock` stays unchanged;
- a maintainer-run spike measures decision models as an L2 prefilter (AD-15);
- a `decisionDetector` adapter follows in a separate task, only after the operator's go decision
  (AD-16, TASK D-18);
- the release is `0.3.0` (AD-17).

TASK 004 scope (follow-up of TASK 003 D-21, measurements 1, 2, 5, 7 and 8):

- the spike harness measures two **composites** of Horizon and a decision engine (AD-18):
  - AND: a window is flagged when Horizon at its TASK 003 AC-6.8 threshold 0.0557 and the engine both
    flag it;
  - OR: a window is flagged when either **stage** flags it, with both thresholds fitted;
- thresholds are fitted by **cross-fitting**: 5 **folds** of the 210 labelled items of (a) and (b),
  each item judged at thresholds fitted on the other four folds;
- a second suffix per language and a latency and cost measurement per window on the local host;
- a dated snapshot of each engine, with a drift probe against the TASK 003 scores;
- the harness gains no shipped code, and the `decisionDetector` adapter stays a later task (AD-16).

TASK 006 scope:

- the default Horizon tokenizer digest names the v2.2.2 file, which keeps the text inside ANSI OSC
  sequences (AD-19, SEC-20);
- a maintainer-run probe measures eight variants of seven local classifiers on the stored TASK 003
  and TASK 004 windows. It ships no code and changes no default;
- the release is `0.4.0` (AD-20).

TASK 007 scope:

- the default weights are Horizon v2.3.1, and `default-v1` flags a window from the score 0.0441 on
  (AD-21);
- the release is `0.5.0` (AD-22).

Core boundaries inherited from [TASK 001](tasks/task-001-inguard-v1.md):

- **No LLM gateway bypass:** consumers inject `JudgeTransport`; `inguard` stores no provider keys.
- **No raw text in audit logs:** `AuditRecord` stores positions, closed codes, and SHA-256 digests
  only.
- **Fail-closed defaults:** detector, judge, schema, and policy errors resolve to `hold`; missing,
  invalid, or unlisted copilot tool policies resolve to `deny`.
- **No `stop` in default v1 policy:** `critical` and `high` map to `mark`, `medium` to `audit`,
  and `low` to `pass`.
- **Consumer-agnostic:** `inguard` owns no database and no consumer adapter (e.g., `whip-insight`
  maps `AuditRecord` to `cvj.job_decisions` in WI-63).

Invariants of every design choice: TS and Python parity on shared corpus vectors, and the action
precedence `stop > hold > mark > audit > pass` with the always-`hold` codes.

---

## 2. Functional Architecture

Ten functional packages and the sidecar, with identical contracts in TypeScript and Python, the `runGuard`
pipeline figure, and the TASK 002 interface changes (clients, judge, `detect`, sidecar CLI, L1 view).
→ [details](architectures/functional-architecture.md)

### 2.1. Functional Components

`core`, `normalize`, `rules`, `secrets`, `fence`, `detectors`, `span`, `output`, `tool_policy`,
`eval-kit`, `sidecar`. → [details](architectures/functional-architecture.md)

#### Owner Asset Porting Map (R-14)

| Target `inguard` package | Source repository and file (pinned) | Ported capability |
| --- | --- | --- |
| `normalize` | `whip-insight/skills/default/call-analysis/lib/normalize.js:59-156@416f7b39` | offset map, NFKC, `foldWord`, `foldHyphenated` |
| `normalize` | `agentic-development/.agent/skills/security-audit/scripts/audit/helpers.py:63-89@134f7ea6` | `Cc`/`Cf`/`Zl`/`Zp` category strip |
| `rules` / `_redos` | `whip-insight/skills/default/call-analysis/lib/redos.js:10-60@416f7b39` | `\b` ban, backreference ban, ReDoS child probe |
| `rules` | `obsidian-llm-wiki/scripts/wiki_skills/_common.py:206-261@2c34fffa` | EN injection canary families |
| `rules` / `eval-kit` | `obsidian-llm-wiki/tests/test_h6_injection_canary.py:47-116@2c34fffa` | positives, residuals, negatives CI pattern |
| `secrets` | `agentic-development/.agent/skills/run-feedback/scripts/feedback_lib/body.py:47-105@134f7ea6` | 17 `CREDENTIAL_PATTERNS`, `_is_masked` guard |
| `secrets` | `whip-insight/env-test/skills-executor/llm-log.js:86-175@416f7b39` | `secretsOf` encoding variants, `SHAPES` |
| `span` | `whip-insight/skills/default/call-analysis/lib/grounding.js:15-100@416f7b39` | folded-token run matching extended to `max_units` |
| `span` / `core` | `whip-insight/skills/default/call-analysis/lib/protocol-check.js:149-217@416f7b39` | per-finding drop codes and retry feedback semantics |
| `core` | `obsidian-llm-wiki/scripts/wiki_skills/wiki_verify_multi.py:69-74@2c34fffa` | code-driven severity ordering and `decide` |
| `fence` | `whip-insight/skills/default/call-analysis/test/protocol-assets.test.js:239-341@416f7b39` | `sha256` asset pin test pattern |
| `output` | `obsidian-llm-wiki/scripts/wiki_skills/_common.py:73-102@2c34fffa` | `sanitize_markdown_text` plain-prose escaper |

---

## 3. System Architecture

Stateless dual-runtime library plus isolated inference sidecar; directory tree with `ci/`,
`schemas/archive/`, the corpora, `eval/decision-spike/` and `docs/research/`; CI supply-chain
tooling, spike harness and ReDoS sweep components; Figure 2. TASK 004 adds a composite
mode and a timing script to the harness.
→ [details](architectures/system-architecture.md)

## 4. Data Model

Schema-first contracts: nine runtime schemas (`decision/2`, `audit/2`, `rules/1`, `doc/1` new), the
17-code `ErrorCode` enum, `SidecarConfig` with startup failure codes, rubric assets, the L1 view,
and the `0.1.0` to `0.2.0` migration table. → [details](architectures/data-model.md)

## 5. Interfaces and Contract Rules

Library API and constructor signatures in both runtimes, sidecar HTTP and CLI contract, judge
transport, and rules C-1 to C-15. New or extended: C-9 startup gate, C-10 URL and loopback,
C-11 `detector_error`, C-12 `{{MAX_UNITS}}`, C-13 YAML directives, C-14 performance paths,
C-15 L1 view. TASK 003 amends C-2 (SEC-19 residuals).
→ [details](architectures/interfaces-and-contract-rules.md)

## 6. Technology Stack

Pinned versions with check dates, including `certifi`, `checkov`, `trivy`, `cosign`, and the
arm64 runner. → [details](architectures/technology-stack.md)

## 7. Security

Authentication by default for non-loopback binds, client URL rules, tokenizer digest, CI supply
chain, and the attack-protection table. → [details](architectures/security.md)

## 8. Scalability and Performance

Caches (compiled tool policies, prepared document) and telemetry.
→ [details](architectures/scalability-and-performance.md)

## 9. Reliability and Fault Tolerance

Fail-closed error handling, `detector_error`, sidecar shutdown, alerts.
→ [details](architectures/reliability-and-fault-tolerance.md)

## 10. Deployment and CI/CD

Environments, 11 gates (17 jobs), hash-locked installs, IaC scanners, SBOMs, environment-variable
table, CHANGELOG and packaging. → [details](architectures/deployment-and-ci-cd.md)

---

## 11. Open Questions

Ids carry the TASK number to separate them from TASK 001. For TASK 003, T3-OQ-n is TASK OQ-n.

Open, TASK 004: none. Ids carry the TASK number: T4-OQ-n is TASK 004 OQ-n.

Resolved, TASK 004:

- T4-OQ-8 (where the composite code lives) → AD-18: a mode of `analyze.py`, with `timing.py` as
  the only new script. T4-OQ-9 (version) → no change, because no shipped code changes.
- T4-OQ-13 (in-sample comparison column) → kept, in AD-18 rule 3 and the JSON.

TASK amendments of TASK 004, applied by the orchestrator on 2026-12-07:

- AC-7.2: K5b judges the final stage-2 threshold `t_D` of each variant on the engine score alone;
- AC-6.2: one warm-up call before the 223 timed windows, as in report section 8.4 of TASK 003.

Open, TASK 003: none.

Resolved, TASK 003:

- T3-OQ-1 (transcript sample) → TASK D-16; retention keeps its default until the operator states
  otherwise.
- T3-OQ-2 (go criterion) → TASK D-15; the operator may replace it at the gate.
- T3-OQ-3 (bundled rules against gap 4) → TASK D-8; AD-14 needs no rewrite.
- T3-OQ-4 (over-rejection, AD14-Q1) → TASK D-17: narrow exactly as far as a measurement proves
  safe (AD-14 option B), and no further.
- T3-OQ-5 (Horizon scores source (d)) → TASK D-12, confirmed by the operator.

TASK amended in the Architecture phase (TASK 003):

- R-04, from AD-14:
  - §2.1 shapes table and the `DELIMITER_CASES` fact; D-13;
  - AC-4.1 (81 delimiter cases);
  - AC-4.3: 69 vectors and parity pins 1658 and 1645. They include:
    - the N1, cap and N4 vectors of round 2;
    - the two walk-stop vectors of round 3;
    - the rule 7 mutant vector `(^.*)(?:password|secret).*$`;
    - three B1 vectors from the code review of Task 003-03 (two accepts, one guard reject);
  - AC-4.4 (input generator, "not measured", hand-built witness inputs); AC-4.5; AC-4.6;
  - AC-4.8 (crafted worst-case patterns; two caps reject, two truncate);
  - AC-4.9 (`(?:xb+)?b+$`, the rule 6 reading vector, the four cap classes);
  - AC-4.10 (loosening check, also for the five accept vectors that `0efbcf9` rejects);
  - OQ-4 → D-17 (option B2 adopted).
- R-01, from AD-14: AC-1.4 reads "no open repeat" for `.*(?=c{1,3}x)`.
- R-06 and R-07, from AD-15 and AD-16:
  - source (e1) and (e2) in AC-6.1 and AC-6.7; fenced windows and named snapshots in AC-6.2;
  - the guard-aware question content of AC-6.5 (operator decision D-14);
  - the operator runs every source (d) step (UC-4, AC-6.9);
  - the second spend control (AC-6.11);
  - AC-7.1 states the recall drop on (e1), the recall on (e2), the 95th-percentile latency per
    call and the tokenizer limit; D-15 G3 reads (e1).
- R-08, from AD-16. D-18 moves R-08 out; its text is the follow-up task's starting text:
  - AC-8.1 (class `DecisionDetector`); AC-8.3 (`lang` per instance, fenced window);
  - AC-8.4 (`deadline_exceeded` for timeout, abort and deadline);
  - AC-8.5 (`revision` is the expected snapshot).
- R-09: AC-9.2 lists the D-13 shapes, the four cap classes with their actions and the newly
  accepted shapes.
- §4 and §8: D-15 (go criterion), D-16 (transcript sample) and D-17 (narrowing) resolve OQ-2,
  OQ-1 and OQ-4; D-12 is confirmed (OQ-5). AC-4.6 needs no operator decision at merge.
- D-18 moves R-08 out: RTM, the §2 scope line, UC-5, AC-7.3, AC-9.2, §3 and the WI-18 outcomes of
  §7 follow.

Open, TASK 002:

- **T2-OQ-4** — Is the RU and EN wording of the `{{MAX_UNITS}}` line in `wi63-v2.*.txt` correct?
  Blocks: merge of AC-7.1 and AC-7.9 until approved. Owner: operator (rubric owner). The operator
  reviews the wording in the pull request; the description shows renderings for N = 1, 2, and 5.
  This document fixes no wording.
- **T2-OQ-1 follow-up** — File a SEC record for marks that `normalize` leaves inside words (`Me`,
  `Mc`, divergent `Mn`) and for letters without a canonical decomposition. Blocks: nothing. Owner:
  operator or reviewer.

Resolved by the operator, 2026-11-30:

- **D-8** — Static URL defects are construction errors; `allowInsecureHttp` is the opt-in for
  remote `http:` (AD-1). The supported topologies are (a) same pod or host with a loopback bind,
  (b) TLS terminated by a proxy or service mesh, (c) `allowInsecureHttp` on a trusted network
  (sections 7.1 and 10.1).
- **D-9** — SEC-13 closes `mitigated`; `401` rate limiting is out of scope (AD-5).
- **T2-OQ-3** — Reject every `%` directive, including `%YAML 1.2`, in both runtimes, for
  policies and rule packs (AD-3).
- **T2-OQ-2** — All proposed names are accepted as written:
  - from the TASK: `detector_error`, `INGUARD_ALLOW_UNAUTHENTICATED_BIND`,
    `INGUARD_TOKENIZER_SHA256=unpinned`, `allowInsecureHttp` / `allow_insecure_http`,
    `eval/pf-sandbox.sh`, `auth_token_required`, `tokenizer_sha256_mismatch`,
    `tokenizer_sha256_invalid`;
  - added by this document: events `tokenizer_pin_disabled`, `unauthenticated_bind_allowed`;
    constant `TOKENIZER_SHA256_UNPINNED`; directories `ci/locks/`, `python/tests/synthetic/`;
    scripts `scripts/install-trivy.sh`, `scripts/install-cosign.sh`; files `ci/tools.sha256`,
    `.trivyignore.yaml`; corpora `detector_urls.json`, `schemas.json`, `yaml_directives.json`,
    `redos.json`; artifacts `sbom-npm.cdx.json`, `sbom-sidecar-image.cdx.json`.

TASK amended to match this document (resolved, not pending):

- AC-8.1 and AC-8.3 mechanism: `{{GAP}}` and the patterns stay unchanged and the view is folded
  1:1 (rule C-15, AD-7).
- AC-2.2: Trivy has no workflow scanner, so `checkov` covers `ci.yml` (section 10.2).
- AC-7.5 and OQ-5: `default-v1` `version` becomes `1.1.0` (AD-6).

These acceptance criteria have no architectural home and are PLAN-level:

- AC-10.2 (unit tests of the `Unit.i` check) and AC-11.9 (deny-proxy flush);
- AC-11.11 (harness readiness check) and AC-11.14 (harness ports);
- AC-12.6 (parallel probe test) and AC-12.7 (P-2 refresh);
- the token clause of AC-3.12.

README items are PLAN-level and are in the README: the three topologies, `localhost` resolved by
the operating system, and a token from a cryptographic random source. The CHANGELOG notes that
mapping every transport `ValueError` to `judge_invalid` also catches non-parse errors.

Carried from [TASK 001](tasks/task-001-inguard-v1.md), non-blocking:

- **OQ-4 (TASK 001)** — Does Gemma ToU restrict distributing the mmBERT tokenizer with
  `inguard`? Blocks: bundling Horizon weights with `inguard` distribution packages (does not block
  v1). Owner: legal.
- **OQ-7 (TASK 001)** — Which production model serves as the consumer judge? Blocks: enabling
  `stop` in consumer policy (does not block v1). Owner: PROT-001 measurement.

---

## 12. Architecture Decisions

AD-1 to AD-22 and the resolution of T2-OQ-1 to T2-OQ-8 with rejected alternatives. AD-18 holds
the composite measurement of TASK 004.
→ [details](architectures/architecture-decisions.md)
