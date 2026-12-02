---
id: P-4
type: known-issue
status: fixed
opened_at: 2026-12-01
category: performance
severity: SEV-3
slug: p-4-redos-probe-child-outlives-a-killed-linter
resolved_at: 2026-12-02
resolved_by: TASK 002 stream s3 (commit 35a89a0)
---
# P-4: ReDoS probe child outlives a killed linter

> **Resolved 2026-12-02** (`35a89a0`). The probe child limits its own CPU time: TS starts it as
> `/bin/sh -c 'ulimit -t N; exec node -e …'`, Python resets and unblocks `SIGXCPU` and sets
> `RLIMIT_CPU` to `(N, N)`, with `N = 2 * ceil(T / 1000) + 1` CPU seconds for the outer timeout `T`.
> Orphan tests in both runtimes kill the parent only after the child has burned 0.3 CPU-s, require
> the child to outlive the parent, and judge by the child's CPU time (gone at >= N - 1, red above
> N + 2); Python also with `SIGXCPU` ignored and blocked by the parent. Gaps: win32, and TS without
> an executable `/bin/sh`, keep the parent-only timeout (documented). Verified by CI run 46811279144 on
> `78fcbe3` (Linux).

`lintRulePack` / `lint_rule_pack` run the ReDoS probes of a rule pack in a child process:

- TS: `runProbeBatch` in `ts/src/rules/index.ts` calls `spawnSync(process.execPath, ['-e', PROBE_WORKER_JS], { timeout, killSignal: 'SIGKILL' })`.
- Python: `_run_probe_batch` in `python/inguard/rules/__init__.py` calls `subprocess.run([sys.executable, "-I", "-c", _PROBE_WORKER_PY], timeout=...)`.

The timeout is enforced by the parent only. When the parent process is killed while it waits (a test-runner or parity timeout that kills only the direct child, a supervisor that SIGKILLs a worker, Ctrl-C of a wrapper), the probe child is reparented to PID 1 and keeps running. On a pattern with catastrophic backtracking it never ends.

Observed on 2026-12-01 on the developer host: seven orphaned `node -e` probe workers (PPID 1, the `re = new RegExp(item.pattern, 'u')` worker script), started between 15:16 and 22:02 from test runs in the `injection-guard-s1` and `injection-guard-s3` worktrees and from a reviewer's scratch copy, each at about 40 % CPU for 1 to 8 hours (about 3 cores in total). They were killed by PID. The CPU load they caused is a candidate cause of the single unidentified pytest failure in the Task 002-20 integration regression (the rerun and six later runs, two under artificial load, passed).

Expected: a probe child ends on its own within its budget plus a fixed allowance, whether or not its parent is alive. The limit must be enforced by the child or the kernel (for example `RLIMIT_CPU`, or a watchdog thread that the regex work cannot block), not only by the parent's timeout.
