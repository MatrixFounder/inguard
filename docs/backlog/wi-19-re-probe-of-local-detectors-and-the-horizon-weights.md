---
id: WI-19
type: work-item
status: done
opened_at: 2026-12-13
slug: wi-19-re-probe-of-local-detectors-and-the-horizon-weights
effort: S
value: 'fewer false positives of the L2 prefilter on Russian text, and a measured answer on Wolf Defender Jev'
source: operator request 2026-12-13 (alternatives to Horizon)
resolved_at: 2026-12-14
resolved_by: TASK 007
---
# WI-19: Re-probe of local detectors and the Horizon weights

> **Resolved 2026-12-14 (TASK 007, AD-21).** The operator ran the probe on a private set with real
> conversations and took the weights v2.3.1. `0.5.0` ships them with the threshold 0.0441 in
> `default-v1` `1.2.0`.

**Request.** Measure the detector snapshots that appeared after the probe of 2026-11-27: Horizon base
v2.3.1, Horizon small v2.7, Wolf Defender v2.2, Wolf Defender Jev and NeuralTrust small.

**Done in TASK 006 (2026-12-13).** Eight variants were scored on the stored windows of TASK 003 and
TASK 004. Report: [wi-19-detector-reprobe.md](../research/wi-19-detector-reprobe.md).

- No variant is `go` as a detector that judges alone.
- Horizon v2.3.1 passes the registered rule against v2.2.2.
- Wolf Defender Jev does not replace Horizon as the prefilter.

**Dropped.** Wolf Defender Jev as a second local opinion on Russian windows that Horizon flags. On the
operator's set it finds fewer attacks than Horizon and flags more clean conversations. No consumer needs
a check without a cloud judge. A new record opens when one does.

**Not measured.** The share of found attacks among those written for one product, v2.3.1 against v2.2.2.
The probe script separates the sources since TASK 007.
