---
id: WI-18
type: work-item
status: open
opened_at: 2026-12-01
slug: wi-18-decision-model-detector-as-a-cheap-l2-prefilter
effort: M
value: 'a cheap L2 prefilter (about 0.3 s and 1e-5 USD per call) for consumers without the ONNX sidecar, and a path for whip-insight WI-63 option C'
source: operator request 2026-12-01; research of decision-models-playground and whip-insight (TASK 002 session)
---
# WI-18: Decision-model detector as a cheap L2 prefilter

**Request.** Work out a "decision model" as a cheap or alternative way to analyse input text. A
decision model answers closed questions with probabilities and writes no text (TypeSafe Jev,
Liquid d1, Microsoft-Decision-1). Parts of inguard are later to protect whip-insight from
malicious transcripts.

**Fit with inguard (research, 2026-12-01).**

- Prefilter slot (`kind: classifier`): fits the `Detector` contract as is. An adapter asks one
  `noul` question per window and returns `windowMeta[{windowIdx, score}]` with no findings.
  `runGuard` flags a window when `score >= l2.threshold`. It can live in the consumer, with no
  library change, or as a library adapter in both runtimes beside `httpDetector`.
- Judge slot: partial fit only. A decision model writes no text, so it cannot supply the `as_said`
  quote that `verifySpan` needs; unverified non-critical findings are dropped and an unverified
  critical finding holds (`critical_span_unverified`). A turn-pointer `choice` question could
  locate a unit, but that is an inference, not a documented design.
- Window size: inguard caps L2 windows at 1024 tokens (policy schema), while the models take 32K
  to 65K tokens, so calls scale per window. A document-level pre-check outside the windowing is a
  separate design option.
- A `Tokenizer` adapter is still required for windowing; errors map to `detector_error` after
  Task 002-11 (`rate_limited`, `too_long` have no closed code of their own).

**Measured in decision-models-playground (not on injection).**

- OpenRouter decisions API (`POST /api/alpha/decisions`, an alpha API): medians 264 ms (Jev 1.14),
  351 ms (d1.1), 295 ms (d1-latest) from a Mac. Cost per call: 0.0000399 USD (Jev, 950 input
  tokens) and 0.0000079 USD (d1.1, 394 tokens). Source: docs/SPIKE.md, 2026-11-09.
- Local d1-2B (MLX, Apple Silicon only): warm median 194 ms, load 1.7 s, about 2 GB; long state
  13,877 tokens in 9.4 s — docs/SPIKE.md §2.3–2.4.
- Calibration on 59 Russian phrases for a call tag: Brier 0.078 (Jev) to 0.219 (d1.1); the
  playground itself calls this a tool check, not a production threshold.

**whip-insight.** WI-63 (prompt-injection guard, concept) already names option C: "a guard can be
a decision config per type … behind the same route". The `/decision-run` route of skills-executor
handles fragmenting long conversations, fallback configs and metering; the guard step would be
`guard_input` right after `transcribe` / `text_input`.

**Gaps before relying on it.**

1. No accuracy measurement of any decision model on prompt injection exists. Measure recall and
   false-positive rate on the inguard corpora (`corpus/smoke_dataset.jsonl`, the eval dataset) and
   on Russian transcript samples, against the Horizon classifier, with a threshold per model
   snapshot.
2. Latency from the whip-insight Ubuntu VM to OpenRouter is not measured; local d1 runs only on
   macOS arm64; the d1-Omni llama-server path on Linux has not been run.
3. Licence: the d1 open weights are under LFM Open License v1.0 with a revenue condition.
4. The OpenRouter decisions endpoint is an alpha API; pin the model snapshot in `revision`.

**Operator decision (2026-12-01).** The operator agreed with the measurements above and with step
1: run the decision-model variants (models and thresholds) over the inguard datasets with the
playground and measure them, at a later time.

**Proposed steps.** (1) A measurement spike with the playground over the inguard corpora; (2) if the
numbers hold, a `decisionDetector` prefilter adapter in both runtimes, with corpus vectors and a
policy example; (3) the whip-insight `guard_input` step under WI-63.

> **TASK 003 spike outcome, 2026-12-04: defer (TASK 003 D-21).** The spike measured five
> decision-model snapshots against the Horizon classifier on sources (a) to (e). Report:
> [`wi-18-decision-model-spike.md`](../research/wi-18-decision-model-spike.md). No snapshot
> meets the go criterion D-15. Each misses G2 on the negatives of (a) and (b); `or-clef-flash`
> and `mlx-d1-2b` also miss G1 against Horizon. The next step is a follow-up task that measures
> a decision model beside Horizon, in AND and OR modes, and as the judge, by the list of D-21.
> Gap 1 is partly measured by the report; gaps 2 to 4 stay open. Status stays `open`. Recorded
> in Task 003-11 after CI run 47306304309 on `1a6518d`, all 17 jobs green.

> **TASK 004 outcome, 2026-12-08: defer (TASK 004 D-17).** TASK 004 measured five
> decision-model snapshots beside Horizon in AND and OR modes: cross-fitted thresholds, a second
> suffix per language, latency and cost per window on the local host, and a drift probe. Report:
> [`wi-18-composite-and-or.md`](../research/wi-18-composite-and-or.md). No variant meets the go
> criterion of TASK 004 AC-1.3. One variant reaches defer: OR with `or-jev-1.14`
> (`typesafe/jev-1.14-20261014`), final thresholds `t_H` 0.9897 and `t_D` 0.65. On (a) and (b)
> it finds 100 of 105 positives and flags 11 of 105 negatives (bar: at most 10; Horizon alone:
> 59). On the local host its p95 is 0.48 s per window and its cost 0.056 USD per 1,000 windows.
> TASK 005 takes this variant as the input of its measurement 6 (TASK 004 D-12). Open
> measurements:
>
> - the FPR on source (d), the transcripts, for the engine of the composite. It needs a local run
>   of the engine's weights (TASK 003 D-21 item 6). Whether the `or-jev-1.14` weights can run
>   locally is not checked. The Clef weights do not fit the memory of the local host (operator);
> - the judge role: TASK 003 D-21 measurements 3 and 4, and the judge calls of measurement 7
>   (TASK 005);
> - gap 2, the latency from the whip-insight VM; gaps 3 and 4. Gap 1 is measured on the
>   synthetic and public sets beside Horizon, not on transcripts for a cloud engine.
>
> Status stays `open`. Recorded in Task 004-17.
