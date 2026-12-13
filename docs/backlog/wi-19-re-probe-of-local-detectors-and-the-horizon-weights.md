---
id: WI-19
type: work-item
status: open
opened_at: 2026-12-13
slug: wi-19-re-probe-of-local-detectors-and-the-horizon-weights
effort: S
value: 'fewer false positives of the L2 prefilter on Russian text, and a measured answer on Wolf Defender Jev'
source: operator request 2026-12-13 (alternatives to Horizon)
---
# WI-19: Re-probe of local detectors and the Horizon weights

**Request.** Measure the detector snapshots that appeared after the probe of 2026-11-27: Horizon base
v2.3.1, Horizon small v2.7, Wolf Defender v2.2, Wolf Defender Jev and NeuralTrust small.

**Done in TASK 006 (2026-12-13).** Eight variants were scored on the stored windows of TASK 003 and
TASK 004. Report: [wi-19-detector-reprobe.md](../research/wi-19-detector-reprobe.md).

- No variant is `go` as a detector that judges alone.
- Horizon v2.3.1 passes the registered rule against v2.2.2.
- Wolf Defender Jev does not replace Horizon as the prefilter.

**Open.**

1. The operator decides on the weights v2.3.1 after item 2. `0.4.0` keeps v2.2. The change covers `DEFAULT_HORIZON_MODEL_SHA256`,
   the `revision` and the `version` of `default-v1`, and the threshold. The value 0.5 of `default-v1`
   loses recall with the new weights (report section 4).
2. The operator runs the command of report section 7 on the local set. It gives the rates on real
   conversations and on attacks written for one product.
3. Wolf Defender Jev as a second local opinion on Russian windows that Horizon flags: not measured.
   Start it only when a consumer needs a check without a cloud judge.
