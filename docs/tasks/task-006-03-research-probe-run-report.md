# Task 006-03: Probe run and report (WI-19)

- **RTM:** R-02, R-03. **Acceptance:** TASK AC-2.1, AC-2.3, AC-3.1 to AC-3.4.

## Steps

1. Record the sha256 of `docs/TASK.md` before the first scoring run.
2. Score the anchor `horizon-base-v2.2.2` and compare it with the stored scores (AC-2.3).
3. Score the other variants.
4. Run `analyze`; write `docs/research/wi-19-detector-reprobe.json` and the report
   `docs/research/wi-19-detector-reprobe.md`.
5. Run the operator command once on synthetic data.
6. Update WI-19.

## Checklist

- [x] Anchor reproduced
- [x] Verdicts by TASK §6
- [x] Report, ledger
