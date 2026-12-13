# Task 006-02: Probe harness (WI-19)

- **RTM:** R-02. **Acceptance:** TASK AC-2.1 to AC-2.6.

## Changes

- `eval/detector-probe/variants.json` — repository, revision, file digests, adapter and scene of
  each variant of TASK §2.3.
- `eval/detector-probe/probe.py` — modes `score`, `analyze` and `local`.
  - `score` verifies the digests, loads the ONNX file with `onnxruntime` and writes one score file
    per variant and dataset into the work directory.
  - `analyze` computes M1 to M5 and the verdicts of TASK §6 with the functions of
    `eval/decision-spike/analyze.py`.
  - `local` scores one labelled file of the operator and prints counts per class.
- `python/tests/test_detector_probe.py`.

## Tests

- TC-UNIT-01 — a file with another digest stops the run before a session is created.
- TC-UNIT-02 — the classifier adapter returns the softmax value of the positive class.
- TC-UNIT-03 — the decision adapter builds the token layout of the vendor graph.
- TC-UNIT-04 — the verdict rules of TASK §6.2 and §6.3 on hand-built rates.
- TC-UNIT-05 — output of each mode holds no input text, on success and on a hostile file.

## Checklist

- [x] Tests first
- [x] No network call and no vendor code
