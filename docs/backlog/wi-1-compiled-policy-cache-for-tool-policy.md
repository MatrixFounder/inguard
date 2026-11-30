---
id: WI-1
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-1-compiled-policy-cache-for-tool-policy
effort: M
source: TASK 001 inguard v1 code reviews
---
# WI-1: Compiled-policy cache for tool_policy

Cache compiled policies (keyed by the trusted handle or canonical digest) so `check()` does not re-validate and recompile per call. Python ~460 µs/call vs TS ~36 µs today.
