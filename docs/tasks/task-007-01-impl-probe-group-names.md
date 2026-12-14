# Task 007-01: Group names of the probe

- **RTM:** R-03. **Acceptance:** TASK AC-3.1 to AC-3.4.

## Changes

- `eval/detector-probe/probe.py` — `read_set` names the groups; the module docstring cites the archived
  TASK 006.
- `eval/.AGENTS.md`, `docs/research/wi-19-detector-reprobe.md` section 7 — the printed names.

## Tests

- TC-UNIT-01 — names with capitals, a dot and a slash print as written.
- TC-UNIT-02 — two values with whitespace print as `other#1` and `other#2`, in manifest order; no
  part of a value is printed.
- TC-UNIT-03 — a missing key, `null` and an empty string print as `(none)`.

## Checklist

- [x] Tests first; each one failed once on the old code
- [x] `test_detector_probe.py` passes
