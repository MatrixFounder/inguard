---
id: Q-17
type: known-issue
status: mitigated
opened_at: 2026-12-02
category: quality
severity: SEV-4
slug: q-17-gate-7-npm-ci-can-hang-after-it-finishes
---
# Q-17: gate 7 `npm ci` can hang after it finishes

> **Mitigated 2026-12-02 (Task 002-28).** All nine `npm ci` calls of `ci.yml` run with
> `--no-audit` under a step `timeout-minutes` of 10, or 15 where pip installs and the build share
> the step. A structural test pins the inventory and rejects aliases and abbreviations of a clean
> install. The cause is unknown: npm 11 exits inside the write callbacks of stdout and stderr, and
> the hang came after the audit had printed its result. The step timeout is the mitigation: a hang
> fails its step within minutes instead of cancelling the job at the job timeout.

CI run 46856009734 on `cdbf9cb` (attempt 1): in job `gate 7 - offline promptfoo (network=none)`, step "Install and patch promptfoo 0.126.0", `npm ci --prefix eval --ignore-scripts` printed `added 558 packages` and `found 0 vulnerabilities` at 09:56:31 and then did not exit. The patch command after it never started. The job timeout (30 minutes) cancelled the job at 10:26:21; the runner's cleanup terminated the orphan `npm ci` process (pid 2353). The commit did not change `eval/`, the six previous runs passed this step, and the re-run of the job (attempt 2) passed in 41 s. The hang is therefore not caused by the change, but one hang costs a whole job timeout and reports `cancelled`, not a failure with a cause.

Cause: unknown. npm 11 exits only from the write callbacks of its exit handler, so the hang can come from the exit path whatever the audit did; `--no-audit` removes one network call but is not shown to remove the cause. The mitigation is a step-level timeout, so a hang fails fast with a named step instead of cancelling the job after 30 minutes (Task 002-28 review, round 2).

Expected: a hung install step fails within a few minutes with a step-level timeout, and the install performs no network call the gate does not need. `npm ci` runs an audit by default; gate 6 already audits `eval/` (`npm audit --prefix eval --audit-level=high`), so gate 7 does not need it.
