---
id: Q-9
type: known-issue
status: fixed
opened_at: 2026-11-30
category: quality
severity: SEV-4
slug: q-9-ci-workflow-structural-test-residuals
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# Q-9: CI workflow structural-test residuals

> **Resolved 2026-12-03 (TASK 002).** Requirement R-11 passed. Sub-items:
>
> - five mutants stay green: fixed (AC-11.1, Task 002-26). The mutants are a neutered
>   sidecar-latency assertion, `exit 0` before the unicode `--check`, `unset NODE_USE_ENV_PROXY` in
>   the sandbox script, a partial neuter of the empty-fixture stats check, and `github.event.*`
>   through step `env:` then `eval`. The script moved to `eval/pf-sandbox.sh`, each mutant has a
>   test on an in-memory copy of `ci.yml`, and no `run:` step may use `eval`;
> - gate 4 lint steps exit 0 with no `*.yaml` pack: fixed (AC-11.2, Task 002-26);
> - the gate 4 test fails instead of skipping without `dist/` or `.venv`: fixed (AC-11.3, Task
>   002-26); it skips without `CI` and fails with `CI`;
> - the C-1 test misses `"$PY" -m build --no-isolation`: fixed (AC-11.4, Task 002-26);
> - the free-port pick races: won't-fix (AC-11.5); CI runners are isolated, and the step fails
>   loudly and reruns;
> - the sdist install resolves `hatchling` unpinned: fixed (AC-11.6, Task 002-25); it comes from
>   `docker/requirements-build.lock`;
> - the README intro paragraph exceeds the wrap width: fixed (AC-11.7, Task 002-37).
>
> CI-only: run 46742519254 on `4b54668` (gate 4 and gate 7, TC-E2E-01 of 002-26), run 46694551848
> (002-25) and run 46874153764 (002-37).
>
> Residual of the mutant sub-items (Task 002-26 review). The executable surface of `ci.yml` is
> pinned against the committed fixture `ts/test/ci-surface.json`, and the `gateProblems` rules stay
> as the policy layer:
>
> - (a) an edit of `ci.yml` together with the fixture is caught by code review and by the policy
>   rules only; the rule gaps that the 002-26 review listed are known gaps of that layer;
> - (b) the committed scripts that `ci.yml` runs are covered by their own tests;
> - (c) the runner and docker environment outside the repository is not covered, and the test runs
>   inside the workflow it guards. An edit that stops `ci.yml` triggering on a pull request is
>   closed only by repository settings: required status checks on every gate name in branch
>   protection of `main` (none existed on 2026-12-01). Closed on 2026-12-03 by the operator's
>   decision: `gh api -X PUT repos/MatrixFounder/inguard/branches/main/protection` applied 17
>   required checks (every job name of `ci.yml`, from gate 1 to gate 11), `strict: true`, no
>   required reviews, `enforce_admins: false`, no push restrictions. Read back with
>   `gh api repos/MatrixFounder/inguard/branches/main/protection`: 17 checks, `strict: true`,
>   `enforce_admins: false`.
>
> A SIGKILL of the test runner leaves the temporary directory of the sandbox test behind.

Residuals from the Task 001-26 final review of `ts/test/ci-workflow.test.mjs` and `.github/workflows/ci.yml`:
- Mutants that stay green: the sidecar-latency assertion neutered with `false &&`; an `exit 0` before the unicode `--check`; `unset NODE_USE_ENV_PROXY` inside `PF_SCRIPT`; a `false &&` partial neuter of the empty-fixture stats check; `${{ github.event.* }}` passed through a step `env:` and then `eval`'d (contrived).
- Gate-4 lint steps exit 0 when `assets/rules` holds no `*.yaml` pack; gate 5 (`run-parity.mjs`) fails on an empty pack list.
- The gate-4 test fails instead of skipping locally when `dist/` or `.venv` is missing, also with `CI` unset.
- The C-1 test does not catch the smoke script building with `"$PY" -m build --no-isolation` instead of the build venv (that variant fails loudly: `.venv` has no hatchling).
- The parity fixture step picks a free port by binding port 0 and reusing the number (small race).
- The sdist target install in `scripts/smoke-install-py.sh` resolves hatchling unpinned, through the hash-pinned pip.
- `README.md` lines 9–10 exceed the usual wrap width (style).
