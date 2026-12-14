# Code Reviews: TASK 007 (`horizon-weights-and-threshold`)

## Round 1, 2026-12-14

- **Reviewer:** `code-reviewer` subagent. **Scope:** `main...fe19299`.
- **Verdict:** merge after the documentation fixes. 0 BLOCKER, 1 MAJOR, 16 MINOR.
- **Recomputed by the reviewer** from the stored scores and labels: `wi-19-detector-reprobe.json` is
  byte-identical. The tables of the report, of TASK section 2.3 and of the CHANGELOG match, except F8.
- **Not checked by the reviewer:** the Hugging Face oids (the orchestrator compared them on 2026-12-14),
  the statements on the operator's private run, the container test, the parity runner.

| Finding | Content | Fix |
| --- | --- | --- |
| F1 MAJOR | the CHANGELOG offered `l2.threshold: 0.5` as the old routing; with the v2.3.1 weights it flags 90 of 105 attacks, `0.4.0` flagged 97 | the section on the v2.2 weights names the digest, the revision and the threshold together |
| F2 | the order of the upgrade was not stated; weights before policy loses attacks | CHANGELOG, README, AD-21 |
| F3 | a flag also adds a finding and an audit row, and a judge failure then gives `hold` | CHANGELOG, TASK section 2.1, AD-21 |
| F4 | P-1 named `all_windows` only | P-1 |
| F5 | two architecture rows named `68b61bf` | `deployment-and-ci-cd.md`, `technology-stack.md` |
| F6 | the steps to stay on v2.2 contradicted the steps to replace the pins | CHANGELOG |
| F7 | `detectors.<name>.threshold` has no effect, and no consumer document said so | CHANGELOG, a comment in both policy files |
| F8 | the report printed p = 0.023 for 0.02246 | 0.022 |
| F9 | the report called 0.5 the threshold of `default-v1` | "up to `0.4.0`" |
| F10 | the WI-19 index line stood under the open items | moved to `## Closed` |
| F11 | an open checkbox in the closed task 007-02 | ticked |
| F12 | the stub prefilter of the routing test flagged the window itself: `>` instead of `>=` in `run_guard` and `runGuard` survived | the test also runs without prefilter findings |
| F13 | `probe.py local --by` prints any Latin value without whitespace; three descriptions said "class names only" | the descriptions |
| F14 | two mutants of `_group_name` survived | three values added to the test |
| F15 | an assertion that cannot fail by itself | removed |
| F16 | "v2.2.2 or later" was open-ended | "v2.2.2 (v2.3.1 has the same file)" |
| F17 | no known issue named the attacks that nothing flags | SEC-21, README |

## Mutants

Run by the reviewer on a `git archive` copy of `fe19299`. M10, M11, P09 and P11 survived there; their
row gives the test that fails after the fix, run by the orchestrator on a copy of the corrected tree.

- **PIN-py**: `test_core_policy_audit.py::` `test_load_policy_default_v1_pinned_hash_and_frozen`,
  `test_e2e_default_v1_resolve_severity_decide_audit_golden_digest`,
  `test_r2_1_multi_document_yaml_rejected`, `test_r2_3a_yaml_character_gate`,
  `test_r2_3b_json_path_rules`, `test_r3_1_escaped_surrogate_pairs_combine_lone_rejected`;
  `test_assets.py::test_e2e_default_v1_policy_valid_and_zero_stop`;
  `test_stub_core_policy_audit.py::test_e2e_core_policy_severity_decide_and_audit`.
- **PIN-ts**: the tests of the same names in `assets.test.mjs`, `core-policy-audit.test.mjs` and
  `stub-core-policy-audit.test.mjs`.

| Id | Mutant | Failing tests |
| --- | --- | --- |
| M01 | `DEFAULT_HORIZON_MODEL_SHA256 = "682d805f…"` | `test_e2e_sidecar_routes_real_scores_and_cli_defaults`, `test_stub_04_horizon_pins_name_the_measured_revision` |
| M02 | `revision: 68b61bfa…` in both policies | PIN-py, PIN-ts |
| M04 | `l2.threshold: 0.5` in both policies | PIN-py, PIN-ts, `test_resolve_policy_default_v1_and_strict_review`, `test_task_007_default_v1_routes_a_window_at_the_fitted_threshold[0.0441-1]`, `TASK 007: default-v1 routes a window…` |
| M05 | `detectors.horizon-base.threshold: 0.5` in both policies | PIN-py, PIN-ts |
| M06 | `l2.threshold: 0.5` in `stop-eval-policy.yaml` only | `test_policy_drift_guard`, `policy drift guard: …` |
| M07 | `l2.threshold: 0.0442` in both policies | as M04 |
| M08 | `l2.get("threshold", 0.0441)` in `policy.py` | `test_a_policy_without_a_threshold_resolves_to_the_generic_default` |
| M09 | `l2.threshold ?? 0.0441` in `policy.ts` | `resolvePolicy: a policy without l2.threshold resolves to 0.5` |
| M10 | `if sc > policy.l2.threshold:` in `run_guard.py` | after the fix: `test_task_007_default_v1_routes_a_window_at_the_fitted_threshold[0.0441-1-False]` |
| M11 | `m.score > policy.l2.threshold` in `runGuard` | after the fix: `TASK 007 (esm, findings false): default-v1 routes a window at the fitted threshold` |
| M12, M14 | Python stub `else 0.1`, `else 0.0441` | `test_task_007_the_stub_prefilter_flags_listed_terms_only` |
| M13, M15 | TypeScript stub `: 0.1`, `: 0.0441` | `TASK 007 (esm)`, `TASK 007 (cjs): the stub prefilter flags listed terms only` |
| M16 | `_spike.HORIZON_MODEL_SHA256 = "2a54630d…"` | `test_stub_04_horizon_pins_name_the_measured_revision` |
| P01 | `r"[a-z0-9][a-z0-9_-]{0,31}"` | `test_unit_05_dataset_names_are_printed_as_written` |
| P02, P10 | `{0,64}`; a leading `-` allowed | `test_unit_05_every_other_value_gets_a_number_of_its_own` |
| P03 – P05 | `GROUP_NAME.match`; a space allowed; `"other"` without a number | `test_unit_05_local_threshold_of_the_report_and_groups`, `test_unit_05_local_group_name_is_matched_in_full`, `test_unit_05_every_other_value_gets_a_number_of_its_own` |
| P06, P07 | `if value is None:`; `if value == "":` | `test_unit_05_a_missing_group_value_prints_as_none` |
| P09 | `str(value)` as the key | after the fix: `test_unit_05_every_other_value_gets_a_number_of_its_own` |
| P11 | `@` allowed | after the fix: the same test |
