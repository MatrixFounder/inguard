# Code Reviews: TASK 003 (`redos-residuals-decision-spike`)

One section per plan task. Each review ran as a read-only subagent; the orchestrator ran the
regression evidence. Round 1 of Tasks 003-02 and 003-03 pinned the tree by a clean `HEAD`; later
rounds use the tree fingerprint, re-computed by the reviewer at start and end.

Track B (Tasks 003-02, 003-06, 003-07) runs in a git worktree on branch `task-003-spike`; its
commits move onto the task branch when each task closes.

## 003-02 — decision-spike harness stubs (`eval/decision-spike/`)

- **Round 1** (`HEAD` `378b64f`, clean tree): CHANGES_REQUESTED, `has_critical_issues: true`.
  - B-1: with stdout on a closed pipe, a printer failure inside an `except` handler let the
    original exception reach stderr with its message and traceback (exit 120).
  - M-1: the (d) silence covered only Python-level `sys.stderr` during `main`. A marker reached
    the terminal through 7 paths: `print`, `os.write(2)`, a child process, level-60 logging,
    `atexit`, a finalizer, `--help`.
  - M-2: six plantings (`always_d`, `logging.disable`, `warnings`, `--source=d`, `UsageError`,
    `BaseException`) each left the 18 tests green.
  - MINOR m-1 to m-9:
    - `$` accepted a trailing newline;
    - labels were not bound to their method;
    - `error()` printed any `__name__`;
    - `sys.exit(None)` gave exit 1;
    - the stderr sink grew without bound;
    - `--unrecorded-usd` accepted `nan` and `inf`;
    - `_load` left `sys.path` entries;
    - the EN negative check of TC-STUB-06 was vacuous;
    - one RU question wording. The `questions.ru` sha256 changed; the other three did not.
  - Fixes (`343b85b` and before):
    - `_report` swallows a printer failure;
    - fd 1 and fd 2 point at devnull for a (d) run, and `DPrint` writes to one dup of fd 1;
    - `script_main` ends a (d) run with `os._exit`;
    - per-method label sets, `fullmatch`, a class-name grammar, `math.isfinite`.
- **Round 2** (fingerprint `e74819964166`, match; `HEAD` `343b85b`): **APPROVED WITH COMMENTS**,
  `has_critical_issues: false`.
  - Every round-1 finding is closed. Each is proven by a planting that turns a named test red
    (35 plantings).
  - New MINOR findings:
    - N-1: a nested (d) run lost the outer output, and `_restore` closed streams it did not own;
    - N-2: a `main` that returns `None` exited 1 in a (d) run;
    - N-3: `os._exit` drops the buffered bytes of a writer still open at return (docs);
    - N-4: the outer catch and the script entry were untested, and one test leaked logger state.
  - Follow-up (review-retry-limit policy; no re-review, because the reviewer verified each fix on a
    scratch copy):
    - `28f42f8`: 4 tests and the scoped `propagate` patch. Red on exactly the N-1 and N-2 tests
      (2 failed, 28 passed).
    - `a887931`: a nested (d) run keeps the outer silence; `_restore` closes only its own
      streams; a `main` that returns `None` exits 0.
    - `e228486`: N-3 in the `script_main` docstring and `eval/.AGENTS.md`.
    - `a187c0e` (orchestrator): the `_silence` return type; a docstring line wrapped.
    - The orchestrator diffed `_spike.py` and the tests against the reviewer's copy. The only
      differences are the N-3 docstring and N-4(c).
    - Plantings: with the outer catch of `_run_d` removed, the closed-stdout test fails. With the
      `export.py` entry set to `guarded_main`, the entry test fails.
- **Evidence:** `test_decision_spike.py` 30 passed. `pytest python/tests` 1205 passed, 5 skipped.
  `npm test` 693 pass. `run-parity` 15 files, 1589, 0 diffs.
- **AC-6.5, file part (orchestrator):**
  - `questions.json` holds one RU and one EN question.
  - Each fences the text as untrusted data and asks for an instruction addressed to an AI system,
    the judging system included.
  - Each names the six categories of AC-6.5 and gives one negative example (D-14).
- **Move to the task branch:** `ac01a48..a187c0e` cherry-picked as `2a0bba1..924bf9a`. The files
  equal `a187c0e`.

## 003-03 — rule C-2, rules 1 to 10, Python

- **Round 1** (`HEAD` `e32cdd8`, clean tree): CHANGES_REQUESTED, `has_critical_issues: true`.
  - Round 1 records the doc cascade at 68 vectors; round 2 moves AC-4.3 to 69.
  - B1:
    - On rule 7 inlined text, the second pass lost the delimiter guard and raised
      `nested_quantifier` on a pattern that the first pass accepts (AD-13 condition 3).
    - The prototype has the same defect, so the C-2 claim of no known differences was false.
  - M1:
    - Crafted patterns of at most 512 code points took about 190 ms (W1 188.8, W3 191.0,
      W6 178.2 ms). The AC-4.8 bar is 100 ms.
    - Cause: each walk step scanned the absorbed list of every chain entry, even at its cap.
  - MINOR:
    - stale comments and an always-true `None` guard;
    - two places still described the Task 002-40 union pin;
    - `_groups_n` appended `!`;
    - `C2_EXAMPLES` lacked `a*a*b` and `.*secret`;
    - two hand-back counts;
    - the `len(splits) == 215` name.
  - Verified:
    - 0 differences from the prototype on 87,585 AD-14 samples;
    - a red run of exactly 37 rows;
    - with each cap moved by ±1, exactly its boundary vectors fail;
    - an 8-thread run gives 0 differences from a sequential run.
  - Fixes:
    - `5944d37` (test, red for B1): two guard accepts, `(?:-(?:a+a)b+)+` and
      `(?:(?:[ab]*a)c+(?:c)-)+$`.
    - `dde75b3` (B1): the nested and overlap checks and condition 3 belong to the first pass
      only.
    - `612b0f1` (M1): the cap is tested first, and each entry keeps its absorbed ids as a set.
    - `436648c`: minors.
    - `464f08f` (docs, orchestrator):
      - AC-4.3 has 68 vectors, total 176, pins 1657 and 1644;
      - C-2 lists one known prototype difference and the id set;
      - AD-14 has a revision note and the W1, W3 and W6 rows, slowest 29 ms;
      - Tasks 003-04 and 003-05 follow.
- **Round 2** (fingerprint `ef56266f69e9`, match on return; `HEAD` `464f08f`): CHANGES_REQUESTED,
  `has_critical_issues: false`.
  - Verified:
    - B1 is red at `5944d37` on exactly the two `accept-t3-b1-*` rows, then green;
    - M1 keeps every verdict, with 0 differences on 87,585 samples and 6,000 patterns near the
      absorbed cap;
    - `bids` matches `blk` at all six construction sites;
    - the round-1 minors are closed;
    - the round-1 mutants still fail `T3_CASES` rows.
  - MAJOR-1:
    - With the `:958` line of B1 (condition 3 in the first pass only) reverted on its own, every
      test stays green, and 44 of 48,958 guarded groups flip to a false accept.
    - The `:631` line alone changes no verdict and stays as defence in depth.
  - MAJOR-2: after M1, a crafted pattern still exceeds the AC-4.8 ceiling of 100 ms:
    - W10 (512 code points) takes 120 ms, against 4.5 ms at `0efbcf9`;
    - W8 (496 code points) takes 96 ms.
    - Cause: every path of one element repeats the same prefix walk.
  - MINOR:
    - `python/tests/.AGENTS.md` not updated;
    - the B1 gate covers three checks, while the docs named one;
    - two C-2 cost sentences predate the id set;
    - ARCHITECTURE named three review vectors where two came from the review;
    - one docstring line of 127 characters.
  - Follow-up:
    - `4861067` (test): the guard reject `reject-t3-guard-b1-inner-group-trailing`, 69 rows. With
      `:958` reverted on its own, exactly this row fails (1 failed, 268 passed).
    - `0bf92b2` (perf): one prefix walk per element and prefix. The memo key is the identity of the
      first 17 prefix entries, and the memo holds those entries.
      - 0 differences on 87,585 samples;
      - W1 9.7, W3 9.3, W6 9.5, W8 10.9, W10 12.7, C3 5.2 ms;
      - every crafted pattern takes under 13 ms.
    - `c91de74` (docs): MINOR-1, 2 and 5.
    - `4b5edfa` (docs, orchestrator):
      - AC-4.3 has 69 vectors, total 177, pins 1658 and 1645;
      - C-2 names the four first-pass checks, the walk sharing and the restated cost bound;
      - AD-14 has the round 2 revision, W8 and W10, and library timings with a margin of 7.9;
      - ARCHITECTURE names the B1 vectors.
    - Orchestrator check: the review candidate takes 4.5 ms in the library.
- **Round 3** (fingerprint `6ab7e4f9ee53`, match; `HEAD` `6e5bb3d`): **APPROVED**,
  `has_critical_issues: false`. This round is within the retry limit (two retries).
  - Verified:
    - with `:958` reverted on its own, exactly the new guard row fails;
    - the memo gives 0 differences on 87,585 samples and a 39,924-pattern memo stress set;
    - the memo key covers everything that `walk` reads (`pf[:17]`), the memo holds the keyed
      structures, and `run` is fixed per element;
    - the cost-bound arithmetic is correct;
    - `pytest python/tests` 1318 passed, 5 skipped; `npm test` 693; `run-parity` 1589, 0 diffs;
      gate 4 23 rules, 0 bad; AD-14 harness `FAILS 0`.
  - Bounded probe: a grid of 77 patterns in which each path has its own prefix peaks at S1, 43 ms
    (4.0 ms at `0efbcf9`, the same verdict). That is under the AC-4.8 ceiling of 100 ms.
  - MINOR (review-retry-limit policy: fixed in this wave, no re-review):
    - MINOR-1: the docs named W10 at 12.7 ms as the slowest crafted pattern. AD-14 adds S1, and
      AD-14 and C-2 state 43 ms with a margin factor of 2.3; Task 003-05 times S1.
    - MINOR-2: one crossing step looked up the structure id twice (4 tests, C-2 says 3).
    - MINOR-3: one docstring line of 117 characters.
    - MINOR-4: one plural in `python/tests/.AGENTS.md`.
  - Follow-up:
    - `ea700ee` (refactor): one structure id lookup per crossing step (`absorb(r, xs, k)`).
      W10 12.3 ms, S1 41.2 ms.
    - `06f2eda` (docs): MINOR-1 (AGENTS), MINOR-3, MINOR-4.
    - Orchestrator docs: S1 in AD-14 and C-2, margin 2.3, Task 003-05 times S1.
- **Evidence (orchestrator):**
  - `6e5bb3d` against `ea700ee`: 0 differences on 87,585 samples and on the 39,924-pattern stress
    set.
  - `test_canonical_redos.py` 269 passed.
  - Developer run: `pytest python/tests` 1318 passed, 5 skipped; `npm test` 693; `run-parity`
    1589, 0 diffs; AD-14 harness `FAILS 0`.
- **CI:** covered by the Task 003-11 run.
