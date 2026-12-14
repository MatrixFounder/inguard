# Task 007-02: Weights v2.3.1 and threshold 0.0441

- **RTM:** R-01, R-02. **Acceptance:** TASK AC-1.1 to AC-1.4, AC-2.1 to AC-2.5.

## Changes

- `python/inguard/sidecar/model.py` — `DEFAULT_HORIZON_MODEL_SHA256` and the comment of the constants.
- `assets/policies/default-v1.yaml`, `eval/stop-eval-policy.yaml` — `revision`, both thresholds,
  `version` `1.2.0`.
- `python/inguard/eval_kit/__init__.py`, `ts/src/eval-kit/index.ts` — the low score of the offline stub.
- Pinned digests and versions in `python/tests/` and `ts/test/`.

## Tests

- TC-UNIT-01 — the default model digest equals the v2.3.1 literal and differs from the v2.2 value.
- TC-UNIT-02 — both thresholds of both policy files are 0.0441.
- TC-UNIT-03 — `runGuard` / `run_guard` with the resolved `default-v1`: the score 0.0441 reaches the
  judge, 0.044 does not.
- TC-UNIT-04 — the low score of the offline stub is below the threshold of the evaluation policy.
- TC-REAL-01 — opt-in: the v2.3.1 mirror passes, the v2.2.2 mirror stops the start.

## Checklist

- [x] Tests first; each one failed once on the old values
- [x] Offline evaluation: equal metrics before and after
- [x] Full regression of both runtimes
