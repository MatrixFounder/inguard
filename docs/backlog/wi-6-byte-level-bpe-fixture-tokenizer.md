---
id: WI-6
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-6-byte-level-bpe-fixture-tokenizer
effort: S
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-6: Byte-level BPE fixture tokenizer

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-10.10 and AC-10.12 passed in Task
> 002-22: a byte-level BPE fixture and live multi-byte tests in both runtimes; gate 5 runs them (CI
> run 46981773960).

The synthetic sidecar fixture uses WordPiece; a byte-level BPE fixture would exercise overlapping emoji offsets end to end.
