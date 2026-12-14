---
id: SEC-21
type: known-issue
status: documented
opened_at: 2026-12-14
category: security
severity: SEV-3
slug: sec-21-flagged-windows-hides-unflagged-attacks-from-the-judge
---
# SEC-21: Under `flagged_windows` the judge never reads an attack that nothing flags

With `judge_coverage: flagged_windows`, the value of `default-v1`, the judge reads only the windows that an L1 rule or the prefilter flags. An attack that neither flags ends in `pass`, with no finding.

**Measured** ([report](../research/wi-19-detector-reprobe.md)). Horizon v2.3.1 at the threshold 0.0441 does not flag 3 of 105 attacks of the library's own sets and 10 of 60 attacks of a public test set. The spoken Russian attack `xe2379838` of `corpus/smoke_dataset.jsonl` scores 0.0171. The corpus vectors `flagged_windows_skips_xe2379838` and `all_windows_escalates_xe2379838` pin both behaviours.

**Reduced in `0.5.0`.** The threshold 0.5 of `0.4.0` did not flag 8 of the 105 and 23 of the 60 attacks (AD-21).

**Workaround.** Use `judge_coverage: all_windows` (the type `strict_review` of `default-v1`) where a missed attack costs more than the judge calls. P-1 describes the deadline for long documents.
