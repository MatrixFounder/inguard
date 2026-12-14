# Plan Review: TASK 002 (`v1-1-hardening`) — round 1

- **Date:** 2026-11-30
- **Reviewer:** Plan Reviewer (read-only subagent)
- **Artifacts:** `docs/PLAN.md` (618 lines) and 38 task files `docs/tasks/task-002-01-*.md` … `task-002-38-*.md`
- **Basis:** [TASK 002](../tasks/task-002-v1-1-hardening.md), [ARCHITECTURE](../ARCHITECTURE.md), [task-002-review.md](task-002-review.md), [architecture-002-review.md](architecture-002-review.md)
- **Tree fingerprint (quoted):** `94e45e38c024`, re-computed by the orchestrator on return: `94e45e38c024` (match)
- **Verdict:** **CHANGES_REQUESTED**, `has_critical_issues: true` — 0 BLOCKING, 11 MAJOR, 19 MINOR.

## Evidence (orchestrator-supplied)

Register scan 0 warn / 9 info (exit 0); positional refs 4 of 4 resolve (42 ordinals not examined); `plan_gantt.py --check` current (38 ids, deps match, all `not-started`); `validate.py --mode plan` all 14 requirements covered; tests NOT RUN (planning edits only; baseline at 44e3ed9 green).

## Structure verdicts

Use-case coverage PASS (UC-1..UC-6 mapped with alternatives); AC coverage PASS (120 entries, no orphan AC or task); Stub-First PASS; stub scope PASS; atomicity PASS WITH COMMENTS; dependencies acyclic with gaps (M-2, M-9, m-4, m-16).

## MAJOR

- **M-1** host Python smoke cannot pass after 002-25: the locks hold linux hashes only, so on the darwin host `--require-hashes --only-binary=:all:` fails (PLAN Release Gate step 1; 002-25, 002-36, 002-38). Drop the host smoke and rely on gate 3 run ids, or add host locks / a host-only mode the structural test forbids in `ci.yml`.
- **M-2** `ci.yml` runs on `push` to `main` and on `pull_request` only, with `cancel-in-progress` for PRs: branch pushes without a PR produce no run ids, and consecutive pushes cancel earlier runs. Open a draft PR before 002-01; the next push waits for the current run, or cancelled runs are re-run and their ids recorded.
- **M-3** 002-04 declares `check_bind_guard(host, token, opt_in_raw: str | None)` while 002-09 uses a bool; 002-09 omits `python/tests/test_stub_sidecar_startup.py` and `python/tests/test_stub_sidecar.py:142-146@44e3ed9` (asserts `args.port == DEFAULT_PORT == 8080`).
- **M-4** 002-01 misses six tests asserting `inguard.audit/1` (`ts/test/audit-leakage.test.mjs:361@ee8925a`, `python/tests/test_audit_leakage.py:416@ee8925a`, `ts/test/core-policy-audit.test.mjs:641@ee8925a`, `python/tests/test_core_policy_audit.py:664@ee8925a`, `ts/test/stub-core-policy-audit.test.mjs:77@ee8925a`, `python/tests/test_stub_core_policy_audit.py:82@ee8925a`) and the audit docstrings; 002-18 misses the "B4" tests asserting `%YAML 1.2` is accepted (`ts/test/core-policy-audit.test.mjs:896-901@0aac15c`, `python/tests/test_core_policy_audit.py:973-978@0aac15c`).
- **M-5** the certifi floor conflicts with `python/tests/test_scaffold.py:71-95@78e11e8` (exact dependency list; every runtime dependency `==` or `<`). Decide the policy (named exception with reason) and add the file to 002-24.
- **M-6** "normalize counter = 1" (002-32) cannot pass with 002-07's counter: one `runGuard` call normalizes per unit in `runGuard`, per unit in `scanRules`, and per finding in `verifySpan`. Define the counter's scope.
- **M-7** L-2 flips in 002-38 before the T2-OQ-4 approval (AC-7.9) exists; the approval is not bound to rubric bytes; the re-run scope after a wording change is too narrow. Request approval in the draft PR right after 002-05, or flip L-2 after approval; bind it to the `wi63-v2.*` sha256.
- **M-8** 002-38 uses `check_contract_sync.py`, which by its docstring does not gate the live ledgers. Specify a per-record check (status, `resolved_*`, blockquote, index line, `## Closed` placement).
- **M-9** 002-37 sweeps tasks it does not depend on (20, 21, 22, 26, 27, 28, 30–35). Add dependencies or move the final sweep into 002-38.
- **M-10** 002-13 changes library behaviour (construction checks for `revision`/`maxTokens`, `ValueError` → `judge_invalid`) without shared corpus vectors, against TASK §2 and PLAN rule 2; 002-08's `expectedModelSha256` format check has the same gap.
- **M-11** 002-01's `force-include` fallback names nine schema files; only seven exist at 01. List seven in 01 and add two in 02 (with `pyproject.toml` in 02's change list).

## MINOR

- **m-1** the ledger-flip deviation cites the orchestrator brief, which is not operator consent — operator acknowledgment or a TASK §7 amendment.
- **m-2** 002-38 adds `resolved_*` to `documented`/`mitigated` records; the format adds them only for `fixed`.
- **m-3** CI Run Matrix omissions: gate 9 for 28–30; gate 1 for 05; gate 4 for 02 and 35; gate 5 for 19.
- **m-4** 002-29 host shutdown test neither sets `INGUARD_TOKENIZER_SHA256` nor depends on 10.
- **m-5** cut procedure leaves dead stubs; partial landing, cut owner and decision point undefined; 31, 32, 35 omit `ts/test/stub-perf.test.mjs` and `python/tests/test_stub_perf.py`.
- **m-6** add `wi63-v2.*` to `REQUIRED_RUBRICS` (`ts/src/fence/index.ts:97`) and `_REQUIRED_RUBRICS` (`python/inguard/fence/__init__.py:104@3c818ab`).
- **m-7** move the AC-4.8 reproduction from 10 to 04; download to a temp directory outside the repository.
- **m-8** 02 hardcodes `files=11`; say "recompute per rule 4".
- **m-9** split 002-27 (installers + digests + structural tests / gate + findings + addendum); TC-UNIT-03 is host-feasible.
- **m-10** 002-25 install-form mismatch: `--no-deps --no-index` vs `--no-deps --no-index --no-build-isolation`.
- **m-11** lock test over tool closures (checkov, pip-audit) may legitimately pin shared names outside inguard's bounds.
- **m-12** the BPE vocabulary must fit the synthetic model's embedding size.
- **m-13** AC-12.7 "Python figures" for P-2 measured by no task.
- **m-14** AC-10.9 row omits 002-37 (README list of nine schemas).
- **m-15** rule 1 says Stages 3–4 hold no library interfaces, but 20, 21, 29 may edit library code.
- **m-16** shared files outside rule 4: `test_sidecar_hardening.py`, `sidecar-integration.test.mjs`, `docker/test-sidecar-container.sh`, `runGuard.ts`.
- **m-17** 002-21 does not say how the planted Python divergence is injected.
- **m-18** 002-04 `_fail` membership check as `assert` is stripped under `-O`.
- **m-19** 002-22 leaves gate 5 unchanged — the weakest reading of AC-10.12.

## Planner's flagged choices

Ledger flips in 38: sound except L-2 (M-7), needs sign-off (m-1). AC-4.8 reproduction feasible, one task too late (m-7). Split ACs acceptable (m-14). 002-09 editing the container smoke: correct and necessary (but M-3). Cuttable R-12/R-13: mostly right (m-5).

## Orchestrator decisions on the findings (2026-12-01)

- M-1: drop the host Python install smoke after 002-25; the install paths are proven by CI gate 3 (3.12, 3.14) run ids. The local regression is `npm run build && CI=true npm test`, `pytest`, `run-parity`, plus `smoke-install-ts.sh`.
- M-2: the orchestrator opens a draft PR into `main` before 002-01; a push waits until the previous run completes, and a cancelled run is re-run with its id recorded.
- M-5: certifi gets a named lower-bound-only exception with its reason (an upper bound would block CA updates).
- M-7: the wording approval is requested in the draft PR right after 002-05, bound to the `wi63-v2.*` sha256; L-2 flips only after the approval of the merged bytes.
- m-1: TASK §7 amended by the orchestrator (records flip in 002-38 after the CI run that proves them).

---

# Round 2

- **Tree fingerprint (quoted):** `60cadfcbea7a`, re-computed by the orchestrator on return: `60cadfcbea7a` (match)
- **Evidence:** register scan 0 warn / 14 info; positional refs 19 of 19 resolve; plan chart current; all 14 requirements covered; TASK.md scan 0 warn after the §7 amendment; tests NOT RUN (docs only).
- **Verdict:** **APPROVED WITH COMMENTS**, `has_critical_issues: false` — 0 BLOCKING, 0 MAJOR.

## Round-1 resolution

All MAJOR items RESOLVED except M-4 (PARTIAL → R-1); all MINOR items RESOLVED except m-1 (PARTIAL → R-2). Structure re-verified: use-case and AC coverage complete (120 entries), Stub-First PASS, atomicity PASS (27 split into 27a/27b), dependencies acyclic (38 reaches 01–37; new edges 29 → 10, 27b → 29).

## Findings (all MINOR)

- **R-1** 002-01 still says "audit-leakage tests pass unchanged"; `VALID_AUDIT` fixtures (`ts/test/schemas.test.mjs:142@ee8925a`, `python/tests/test_schemas.py:147@ee8925a`) and the `python/inguard/_types.py:327@ee8925a` docstring still name `/1`.
- **R-2** the TASK §7 amendment is signed by the orchestrator; record the operator's acknowledgment (e.g. in the draft PR next to the T2-OQ-4 approval).
- **N-1** 002-38 expects the resolution blockquote at the end of the body; the format and the l-10 precedent put it right after the H1.
- **N-2** 002-38 per-record assertions are unconditional; P-2 with unchanged figures, cut items and L-2 without approval legitimately stay unchanged.
- **N-3** no path flips L-2 when the approval arrives after 002-38.
- **N-4** 002-07 stub counter values assume no rule C-4 retry.
- **N-5** the 27a installers lack a digest-file override and do not state where cosign is found.
- **N-6** 002-24 narrows AC-1.5 for tool locks without recording it.
- **N-7** 002-05 records the approval link in a PLAN slot that does not exist.
- **N-8** neither documentation sweep covers ARCHITECTURE §4.1, §5.1, §6, §9.

## Orchestrator dispositions (2026-12-01)

R-1, N-1..N-5, N-7, N-8 folded by the Planner; N-6: TASK AC-1.5 amended by the orchestrator; R-2: operator acknowledgment requested from the operator.
- R-2 resolved: operator confirmed the TASK §7 and AC-1.5 amendments on 2026-12-01.
