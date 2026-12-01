# Code Reviews: TASK 002 (`v1-1-hardening`)

One section per plan task. Each review ran as a read-only subagent against a tree fingerprint the
orchestrator re-computed on return; the orchestrator ran the regression evidence.

## 002-01 — `detector_error`, `decision/2`, `audit/2`, archived `/1` schemas

- **Round 1** (fingerprint `3d9d0086eb27`, match): CHANGES_REQUESTED, `has_critical_issues: false`.
  - M-1 `docs/architectures/system-architecture.md` described a wheel `exclude` that does not reach
    force-included paths (leak reproduced with three patterns under hatchling 1.33.0).
  - M-2 stale `.AGENTS.md` in `ts/test`, `python/tests`, `scripts`.
  - M-3 no test pinned the schema `$id` values (reverting either `$id` left every suite green).
  - MINOR: unused constant; stale `type: ignore`; smoke headers; TC-UNIT-04 could not fail on its
    first assertion; TS TC-UNIT-04 covered CJS only; Python `ErrorCode` `Literal` unchecked;
    TC-UNIT-03 lacked a negative check; schema titles still "v1" (no action); stale doc line
    references (orchestrator: pinned to `@a2ba8a7` / `@ee8925a`).
  - Developer deviations accepted: per-file wheel `force-include`; `E2E_GOLDEN_SHA256` update;
    extra installed-archive smoke check; titles kept; only `audit_sha256` goldens changed.
- **Round 2** (fingerprint `4eebd1e09797`, match): **APPROVED**, `has_critical_issues: false`. All
  findings resolved; reviewer mutants (decision/audit `$id` revert, loosened audit const, bystander
  `$id`, ESM-only `decide` mutant, ignored `on_detector_error`, `Literal` without the code) each turn
  the new tests red in both runtimes.
- **Evidence (orchestrator):** `npm test` 339/339, `pytest` 539 passed / 5 skipped, `run-parity` 907 / 0,
  `smoke-install-ts.sh` and `smoke-install-py.sh` exit 0, `git grep` for `/1` ids in source: none.
- **CI:** run `46545245731` on `20a08a0`: all jobs green.

## 002-02 — `inguard.rules/1`, `inguard.doc/1`, shared schema corpus

- **Round 1** (fingerprint `56b8e589cf2e`, match): CHANGES_REQUESTED, `has_critical_issues: true`.
  - B-1 no test killed the new `loadRulePack` / `load_rule_pack` schema gate (deleting it left every
    suite green; TC-UNIT-02 passed on an older branch).
  - MAJOR-1 `rules/1` `lang` accepted `RU` / `ru-RU`, which the loader rejects (the reduction belongs
    to `checkRegexSafety` `opts.lang`, rule C-2) — closed to `enum: ["ru","en"]`; task line amended.
  - MINOR: a new Python-only rejection of `description: !!null` (reverted; older value divergence
    filed as L-11); stale counts and docstrings; misplaced banner; stale doc references (pinned
    `@20a08a0`); `run-parity` golden check crashed instead of failing; `doc/1` null note.
- **Round 2** (fingerprint `ce45ff8568dd`, match): **APPROVED**, `has_critical_issues: false`. Gate mutants
  (TS and Python), the `!!null` regression mutant, the round-1 loader file and a `lang` revert are each
  killed; 17 edge packs behave exactly as at `20a08a0` in both runtimes. Cosmetic leftovers (docstring
  wording, `.AGENTS.md` entries) applied by the orchestrator; the two schema files keep expanded
  arrays (content identical).
- **Evidence (orchestrator):** `npm test` 345/345, `pytest` 545 passed / 5 skipped, `run-parity` 11 files /
  938 / 0, both smoke scripts exit 0 (wheel holds nine runtime schemas), positional refs 0 errors.
