---
id: Q-18
type: known-issue
status: fixed
opened_at: 2026-12-02
category: quality
severity: SEV-4
slug: q-18-python-memory-tests-read-the-parent-peak-rss-on-linux
resolved_at: 2026-12-02
resolved_by: orchestrator test fix on the task branch (VmHWM on Linux)
---
# Q-18: Python memory tests read the parent's peak RSS on Linux

> **Resolved 2026-12-02.** The child processes of both tests report their own peak RSS: `VmHWM` from
> `/proc/self/status` on Linux (the high-water mark of the new address space, which starts at `exec`)
> and `ru_maxrss` on macOS (bytes). The bounds (130, 300, 200 and 800 MB) are unchanged. Verified by
> CI run 46869815114 on `a5e0acb`: gate 3 green on Python 3.12 and 3.14.

CI run 46867662724 on `913914c` failed gate 3 on Python 3.12 and 3.14 in two tests added by Task 002-33 (`python/tests/test_output.py`): `test_memory_1000_identical_fragments_stay_near_the_baseline_in_a_child_process` (`assert 333.436 < 130`) and `test_memory_big_and_unique_fragments_and_short_fragment_shape_peak_rss_in_a_child_process` (`assert 336.568 < 300`). On the developer host (macOS) the same children measured 54–84 MB.

Cause: each child, started by `subprocess` from the pytest process, read `resource.getrusage(RUSAGE_SELF).ru_maxrss`. On Linux that value includes the peak RSS the process had before `exec`, that is, the forked copy of the pytest process (about 330 MB on the runner), so it did not measure the child's own work.
