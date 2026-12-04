# Code Reviews: TASK 003 (`redos-residuals-decision-spike`)

One section per plan task. Each review ran as a read-only subagent; the orchestrator ran the
regression evidence. Round 1 of Tasks 003-02 and 003-03 pinned the tree by a clean `HEAD`; later
rounds use the tree fingerprint, re-computed by the reviewer at start and end.

Track B (Tasks 003-02, 003-06, 003-07) runs in a git worktree on branch `task-003-spike`; its
commits move onto the task branch when each task closes.

## 003-01 — ReDoS Sweep Tool (`scripts/redos_sweep.py`, `scripts/redos-verdicts.mjs`)

- **Round 1** (fingerprint `6475e0a2418c`, match; `HEAD` `cb65b54`): CHANGES_REQUESTED,
  `has_critical_issues: true`.
  - The developer first worked in the track B worktree. Its first commit was cherry-picked to the
    task branch as `3af34c4` and dropped from `task-003-spike`; every result was re-run in the main
    checkout.
  - Verified:
    - the AC-4.4 constants and boundaries on a fake prober;
    - the ranking stages;
    - the seven witnesses;
    - `sample` determinism (sha256 `a5b92640…`) and its building blocks;
    - the 15 crafted rows and their code-point counts;
    - the `--dist` loading and the warm-up of the verdict runner;
    - no orphan process after a kill;
    - no temp dir left behind.
  - BLOCKER-1:
    - V8 interprets the first match of a subject under 1,000 characters and compiles a longer one
      to native code. A deciding pair across that length divided native time by interpreter time:
      ratios 1.5 to 1.6 where `--no-regexp-tier-up` gives 6.8 to 7.0.
    - The 7 V8 misses of TC-E2E-03 were this artefact. The bias goes toward `miss`, so AC-4.10 could
      clear a pattern that is cubic only in V8.
  - MINOR-1: killed confirm probes gave `Infinity` and `killed: false`, which bypassed the 1.6 s
    rule.
  - MINOR-2: the fourth outcome `error` was not documented.
  - Orchestrator docs: system-architecture §3.3 and the task file name the V8 flag.
- **Round 2** (fingerprint `0ba6df1e980a`, match; `HEAD` `cb47369`): **APPROVED**,
  `has_critical_issues: false`.
  - BLOCKER-1 fixed: every timing probe runs as `node --no-regexp-tier-up`. TC-E2E-03 in V8 gives
    21 of 21 meets at 6.17 to 7.74; the 7 former V8 misses meet at 6.17 to 7.38.
  - MINOR-1 fixed: a killed confirm probe counts as 10,000 ms and a median at the kill is a kill.
    5,000 fuzzed `stage2` runs print no `inf` or `nan` and agree with AC-4.4.
  - MINOR-2 fixed: the outcome `error` is documented in the docstring and `scripts/.AGENTS.md`.
  - TC-E2E-04 misses in both runtimes (3.83 to 4.09); TC-E2E-05 keeps sha256 `a5b92640…`.
  - Observation: the V8 margin at the deciding pair is 6.2 to 7.7. CPython meets all 21 at 7.0
    to 8.3.
  - Observation: a probe killed at `n = 16` was reported as `miss`; the reviewer reproduced it
    with `(?:a|a)*c` on pump `aaaa`. AC-4.4 did not cover the case, and the error direction
    clears a pattern in AC-4.10.
- **Follow-up of round 2** (orchestrator, close-new-issues rule; no re-review):
  - TASK AC-4.4 and the task file: a pattern whose probe at the smallest `n`, 16, is killed
    meets the bar; the `2n` probe is skipped.
  - `6451dee`: `stage2` returns `meets` with `n = 16`, `t_2n_ms` null and `killed` true.
  - Fake prober: all probes killed → `stage2` and `time` give `meets` at `n = 16`. A killed `2n`
    after 200 ms at `n` → `meets`; after 2,000 ms → no meet.
  - `(?:a|a)*c`, both runtimes, real children: `meets` (the candidate with pump `a` is killed at
    `2n = 32` after 3.4 ms in CPython and 0.5 ms in V8 at `n`; the 1.6 s rule applies). No child
    is left over.
  - TC-E2E-04 still misses in both runtimes (3.79 to 4.49). Python suite: 1349 passed, 5 skipped.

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

## 003-04 — rule C-2, rules 1 to 10, TS; 69 shared vectors; pins 1658 and 1645

- **Round 1** (fingerprint `61f8c404e391`, match; `HEAD` `c1ca871`): CHANGES_REQUESTED,
  `has_critical_issues: false`.
  - Verified:
    - `ts/src/_redos.ts` at `a3f63f0` equals `0efbcf9`; the red run fails the same 37 ids in ESM
      and CJS (32 rejects accepted, 5 accepts rejected); parity `compared=1658 diffs=37`;
    - green: npm 699 of 700 (1 skipped), pytest 1350 passed, 5 skipped, parity
      `compared=1658 diffs=0`, `corpus-items=1645`;
    - mutants M-R01 (9 rows), M-R02 (5), M-R03 (1 row and the wrap test); B1 condition 3 fails
      `reject-t3-guard-b1-inner-group-trailing`; each cap moved by one flips its boundary rows;
    - TS against Python on ok and reason: 0 differences on 292,092 reviewer patterns (caps, walk,
      memo, 80,000 guarded groups, a 34,092-pattern cap-edge set); the developer's 30,000 sweep
      and 340,000 random patterns: 0 differences;
    - every table lives per check or per element; `entryEqual` covers the 9 fields; `bids` is
      built at the 6 sites of `blk`;
    - speed, fresh process, best of 5: S1 18.4 ms, W1 to W10 6.8 to 7.3 ms in TS (Python S1
      42.7 ms); ceiling 100 ms;
    - the corpus is append-only (108 to 177); the test lists equal the Python lists;
      `DELIMITER_CASES` has 81 distinct entries.
  - MAJOR-1: the walk-memo key boundary of C-2 rule 10 ("each has, or each lacks, a 17th") had no
    test. With `WALK_CAP + 1` changed to `WALK_CAP`, every test stays green in both runtimes and
    `(?:-xa*){2,}(?:aaaaaaaaaaaaaaaa(?:b*x|-(?:xa*-)+y)|z)!` is accepted; it is cubic in V8.
    Orchestrator: the flip is confirmed in Python. The vector stays out of `T3_CASES` and the
    corpus, so AC-4.3 keeps 69 and 177 and the pins.
  - MINOR-1: the TS twins asserted inside a loop, so a failure named one row and never reached
    CJS.
  - MINOR-2: test labels used the Task 003-03 numbers; one `EXPECTED_FAIL_REASON` marker sat on a
    test that passes in red; the `ts/test/.AGENTS.md` sentence named every new test.
  - MINOR-3: the `Chain.identity` comment gave the wrong reason; the memo kept an unread `head`.
  - Note: `inlineGroups` takes and returns code-point arrays, not `string`; no behaviour
    difference.
  - Fixes: `3a507da` (test: the memo-key test `MEMO_KEY_CASES` in TS, ESM and CJS, and Python,
    outside `T3_CASES` and the corpus; row-collecting TS twins; task-file labels), `a2f240f`
    (refactor: the memo drops `head`; `identTab` pins the objects), `d21f812` (docs).
- **Round 2** (fingerprint `2acbe88e32c8`, match; `HEAD` `116a02d`): **APPROVED**,
  `has_critical_issues: false`.
  - Verified:
    - MEMO-16 fails only the new test, in ESM, CJS and Python; HEAD passes;
    - the refactor keeps every verdict: 0 differences on 242,092 patterns (cap-edge, memo, walk,
      chain, paths, absorbed, guarded groups, random); the TS verdict files equal round 1;
    - the lists of both runtimes are equal; npm 700 of 701 (1 skipped), pytest 1429 passed,
      5 skipped, parity `compared=1658 diffs=0`;
    - speed after the refactor: S1 15.7 ms, W1 to W10 6.2 to 6.7 ms in TS.
  - R2-MINOR-1: the TS twins asserted once per build inside the build loop, so a flip in both
    builds was listed for ESM only.
  - Follow-up (retry-limit rule; no re-review): `d787bd6` asserts once after the loop. Planted
    `CHAIN_CAP = 33` and MEMO-16 in both dists list `esm:` and `cjs:` rows. npm 700 of 701
    (1 skipped), parity `compared=1658 diffs=0`; the orchestrator's run of
    `canonical-redos.test.mjs`: 15 of 15 pass.

## 003-05 — SEC-19 evidence run (no code change)

- No code review: the task changes no file. The orchestrator checked the raw outputs against the
  hand-back; the evidence is in `docs/reviews/evidence-003-05-sec19.md`.
- Defect stop in step 3: loosened pattern 19852 `(.+ax?|(?:x)|(?:b))-*a` met the bar in V8 at
  6.02 on a loaded host (a Bluetooth daemon at 98 % of one core, a virtual machine at 75 %).
  - The orchestrator's analysis: the pattern is `.+ a x? -* a`, quadratic.
  - The operator stopped the load. Three re-timings in both runtimes: miss, ratios 3.89 to 4.12.
  - No defect; 0 of 72 loosened patterns meet the bar.
- The 16 borderline patterns of steps 1 and 2 (a ratio from 5.0 to 7.0) were re-timed on the
  unloaded host: 16 of 16 meet, as in the loaded run.
- Step 4 ran on the unloaded host: every check passes in both runtimes.

## 003-06 — spike `analyze.py`: metrics, thresholds, D-15

- **Round 1** (fingerprint `7acd50f067e3`, match; `HEAD` `731a640` in the worktree):
  CHANGES_REQUESTED, `has_critical_issues: true`.
  - Verified:
    - the red run of 12 tests fails with `NotImplementedError`;
    - hand checks of `roc_auc`, `wilson`, `threshold_at_fpr`, `recall_at_fpr`, `percentile` and
      `brier`;
    - the D-15 boundaries;
    - the AD-15 read set, with an audit hook and decoy (d) files never opened;
    - hostile records: markers in keys, ids and values never reach stdout or the JSON.
  - B-1: the JSON lacked the (e1) recall on the origin items, and Horizon had no (e1) drop at all
    (task file, AC-6.7, AC-7.1).
  - C-1 (MAJOR): an engine that ran on (d) without an answered (d) window lost the (d) bar of G2
    and could reach `go`.
  - T-1 and T-2 (MAJOR): 23 of 39 planted mutants survived:
    - 11 in the D-15 rules;
    - 10 in the `build_report` wiring, among them the threshold fit, the G3 pairing, the latest
      record and the third-class exclusion.
  - MINOR:
    - M-1: hostile numbers raised `OverflowError` or `TypeError`;
    - M-2: `datasets[].items` held the window count;
    - M-3: Horizon scores were not range-checked, and per-group coverage was not reported;
    - M-4: the Horizon score `id` form. Task 003-07 now pins it (orchestrator, `77f3b2b`).
  - Developer interpretations checked:
    - the defer reading;
    - missing data gives `no-go`;
    - the cloud cost rule;
    - `spend_usd` without unrecorded charges, which AC-6.11 and Task 003-08 add apart.
  - The orchestrator rebased the worktree branch onto the task branch after `77f3b2b`, so the
    commits became `7afa5fe..6723f94` with content equal to `731a640`.
- **Round 2** (fingerprint `34187d5b097b`, match; `HEAD` `992fcff`): **APPROVED**,
  `has_critical_issues: false`.
  - Round-1 fixes: `a84845c` (test), `692f53f` (fix), `992fcff` (docs).
  - Red run of `a84845c` on the round-0 code: 10 failed, 47 passed. Green: 57 passed.
  - Every round-1 finding is closed:
    - a hand-computed case matches the `origin` and `reference` values, Horizon included;
    - the (d) cases A and B give `no-go`;
    - hostile numbers and Horizon lines exit 0 without a marker in the output;
    - 21 of the 21 non-equivalent round-1 mutants now fail. The survivors `near_le` (a
      measure-zero tie) and `raf_first` (an equivalent mutant) were accepted in round 1.
  - MINOR (review-retry-limit policy: fixed in this wave, no re-review):
    - N-1: an (e1) group showed its recall over all (e1) items beside the origin recall over the
      paired items, so a subtraction understated the drop.
    - N-2: three mutants survived: a loose sha filter, the origin recall at 0.5, and Horizon
      `unanswered` set to 0.
    - N-3: two `eval/.AGENTS.md` sentences, one on `total_items` and one on uncounted non-object
      lines.
  - Follow-up:
    - `4b83377` (test): red on N-1 and N-3b (3 failed, 58 passed).
    - `8045422` (fix): `origin.e1_recall` over the same pairs as `origin.recall`; non-object score
      and label lines are counted as skipped.
    - `fb7aef5` (docs).
    - Developer plantings: the 3 N-2 mutants and the N-1 and N-3b reverts each fail.
- **Move to the task branch:** `77f3b2b..fb7aef5` cherry-picked; the files equal `fb7aef5`.
- **Evidence (orchestrator):**
  - The fix commit touches only `analyze.py`.
  - `test_decision_spike.py` 61 passed.
  - With `sha_of_loose` planted in a copy: 1 failed, 60 passed.
  - Developer run: `pytest python/tests` 1349 passed, 5 skipped; `npm test` 693; `run-parity` 1589,
    0 diffs.

## 003-07 — spike `export.py`, `horizon.py`, `run.py` (worktree `task-003-spike`)

- **Round 1** (fingerprint `cbcb53e7421e`, match; `HEAD` `0ed0efe`): CHANGES_REQUESTED,
  `has_critical_issues: true`.
  - Verified:
    - the playground forms at `4f88868`: routes, SSE framing, `DatasetRunIn`, run ids, records;
    - the exports of (a), (b) and (e): sha256, row counts, keys, nonce per dataset, question;
    - windows and fence: `default-v1`, 1024 tokens, overlap 128, one line per item;
    - labels: (a) 38/29/13, (b) 67/76, (e) 105 and 105;
    - `horizon-files` digests and revision; the spend arithmetic on hostile records;
    - the guard bypass check: with the print guards neutralized, TC-E2E-01 fails;
    - red run `37 failed, 57 passed`; regression 1384 passed, 5 skipped; npm 693 of 694 (1
      skipped); parity 1589 compared, 0 diffs.
  - Mutants: 72; 50 killed, 14 survived (test gaps), 6 equivalent, 2 not run.
  - MAJOR-1: `--sidecar-url` accepted any https host. Under `--source d`, `export.py data` and
    `horizon.py` would send (d) text to it; the model-digest check runs on the response only.
  - MINOR-1: a negative estimate passed the first spend control.
  - MINOR-2: the first-control boundary was not pinned (M01).
  - MINOR-3: the fail-closed paths and the local-run exemption were untested (M04, M09, M10, M21,
    M22).
  - MINOR-4: the window and tokenizer settings were not pinned (M54, M55, M56, M58, M59).
  - MINOR-5: a loopback test used `http://example.com:8790`.
  - MINOR-6: the tripwire docs overstated the setup failure; a failed bind leaked the bound
    sockets; `hits` was never cleared.
  - MINOR-7: `scan_positives` took its language from `pack`, not from D-11's Cyrillic rule.
    Orchestrator: D-11 and the task file name `pack` (`d5504c2`); the behaviour stays.
  - MINOR-8: the (d) engine check was a deny-list of `openrouter*` kinds.
  - MINOR-9: `_OPENER` followed redirects; `ProxyHandler({})` was not pinned.
  - MINOR-10: registry mode, (d) order, the (c) label check and two `--transcripts` directories
    were untested.
  - Incident: the reviewer's mutant M23 removed the loopback check of `run.py`. The test then
    opened a TCP connection to `example.com:8790` and hung for 42 s; the body could only be the
    estimate request (engine ids and tags). No (d) data and no OpenRouter call. MINOR-5 closes
    the cause.
  - Fixes `7b9404c` (test, red for MAJOR-1: 20 failed, 20 teardown errors), `1add3f3`
    (`_spike.is_loopback_http_url` in `export.py data`, `horizon.py` and `run.py --api`),
    `e25fa24` (tests), `bb07aff` (MINOR-1, -8, -9, -10, the stop line), `4679f22` (docs),
    `18f86e8` (a raw U+200B escaped for the source-hygiene test).
- **Round 2** (fingerprint `bc63b7d46f31`, match; `HEAD` `18f86e8`): **APPROVED**,
  `has_critical_issues: false`.
  - Every mutant ran under an in-process egress guard (non-loopback hosts and port 1082 raise
    before the socket call); the guard log holds only its self-test.
  - Verified:
    - the helper accepts the three URLs of Task 003-08 and rejects `[::1]`, `127.1`,
      `0.0.0.0`, `127.0.0.2`, userinfo forms, backslash forms and out-of-range ports;
    - the 13 round-1 survivors are killed; M71 is equivalent after `fchmod`, and the mutant of
      `fchmod` is killed; M23, M69 and 14 new mutants of the fixes are killed;
    - the module reload of the proxy test leaves no state behind;
    - spike file 138 passed; full suite 1426 passed, 5 skipped; npm 693 of 694 (1 skipped);
      parity 1589 compared, 0 diffs.
  - MINOR-1 and MINOR-2 (docs): `eval/.AGENTS.md` did not name the no-redirect opener and the
    `/` path. Fixed in `c0f6d89` (orchestrator, retry-limit rule; no re-review).
  - Closed on the task branch: the 14 commits `fb7aef5..c0f6d89` cherry-picked as `c689480` to
    `03544e4`; `eval/` and the spike test file equal `task-003-spike`. Combined-tree run at
    `d21f812`: npm 700 of 701 (1 skipped), pytest 1429 passed, 5 skipped, parity 1658, 0 diffs.

## 003-10 — version `0.3.0`, CHANGELOG `0.3.0`, README upgrade section

- **Round 1** (fingerprint `7336495a94b1`, match; `HEAD` `3d880bd`): REJECTED,
  `has_critical_issues: true`.
  - Verified:
    - the version commit `5b47c39` touches 9 files, version lines only; `git grep 0.2.0` outside
      the CHANGELOG and docs finds only the intended README lines;
    - step 3 of the task file: 11 reject examples print `False` with `reject-t3-sec19-*` ids,
      and 6 rewrite examples print `True` with `accept-t3-*` ids;
    - `0.2.0` Python accepts the 11 and rejects the 4 loosened samples, `HEAD` the opposite; TS
      and Python agree on 52 patterns;
    - bundled rules: `git diff v0.2.0..HEAD -- assets/` is empty, both packs stay at `1.2.0`;
    - npm 700 of 701 (1 skipped), parity `compared=1658 diffs=0`, targeted pytest 284 passed;
      plants: pyproject `0.3.1` fails `version.test.mjs`, a missing TOC entry fails
      `readme.test.mjs`.
  - BLOCKING-1: "A group wrapper such as `.*(secret.*)$` is accepted when `-` separates the
    repeats" is false. `.` matches `-`; `.*(-secret.*)$` and three other placements are rejected
    in both runtimes. The bound action fixes the pair: `.{0,32}(secret.*)$` is accepted,
    `.{0,33}(secret.*)$` rejected.
  - MAJOR-1: the CHANGELOG and README told consumers to run each custom pattern through
    `checkRegexSafety`. The npm package does not export it, and Python does not list
    `check_regex_safety` in `__all__`. The gap is older: `0.2.0` item 13 names it.
    Operator decision, 2026-12-03: documentation only. `7d50d95` amends the task file: the
    action names the public paths and the section corrects item 13 of `0.2.0`.
  - MINOR-1: the lead of item 1 omits the premise "two unbounded repeats that can match the same
    characters"; without it the group shapes read too broadly.
  - MINOR-2: "(a lookahead ends the pattern)" gives the wrong reason;
    `.*(?:password|secret).*(?=\s)` is rejected.
  - MINOR-3: the bound action had no example although `accept-t3-near-bounded-word-run` depends on
    the bound at 32.
  - MINOR-4: the G3 shape text says "neither is in a group" and its sample shows both pairs in
    parentheses.
  - MINOR-5: the G4 clause "a lookahead or an optional element sits near them" has no source in
    the evidence.
  - MINOR-6: README "rejected at construction" does not hold for tool-policy `check` and
    `redactSecrets`, which check per call.
  - Fixes: `d132468` (CHANGELOG and README: B1 sentence replaced; the three public paths in item 1
    and the README; m1 to m6). The developer checked each action sentence in Python and each
    public path in both runtimes with `(?:ab)+a(?:ba)+!`. npm 700 of 701 (1 skipped), parity
    `compared=1658 diffs=0`, pytest 1291 passed, 5 skipped, without `test_decision_spike.py`
    (its ports were held by the spike processes). `d489d09` (orchestrator): reflows one line of
    109 characters; no word change.
- **Round 2** (fingerprint `ff481195b735`, match; `HEAD` `d489d09`): REJECTED,
  `has_critical_issues: true`.
  - Verified:
    - B1, M1 and m1 to m6 fixed in the text; the three public paths behave as item 1 states in
      both runtimes (pattern `.*(secret.*)$`, in-process); `checkRegexSafety` is not exported;
    - `git diff --stat 3d880bd..d489d09` is empty for the sources, `assets`, `schemas`,
      `corpus` and the manifests; step 3 prints 11 `False` and the rewrite examples `True`;
    - `readme.test.mjs` passes; no full regression (the spike processes held the ports and a
      local model run was in progress).
  - BLOCKING-1: the round-1 replacement sentence "A group does not change the verdict: rewrite
    the pattern as if its parentheses were absent" holds for a plain group only (rule 7). For a
    group with a quantifier or several branches the rewrite changes the verdict and the matched
    input: `(?:ab)+a(?:ba)+!` is rejected, `ab+aba+!` accepted. The reviewer had suggested the
    sentence in round 1. Orchestrator: the three pairs are confirmed in Python.
  - MINOR-1: "in one of two ways" is followed by three sub-bullets.
  - MINOR-2: `[a-z]+(-[0-9]+)` shows no separator at work; `[a-z]+([0-9]+)` is accepted too.
  - MINOR-3: the tool-policy path names only `matches`; a JSON Schema `pattern` key in the
    policy gives `policy_invalid` too.
  - Fixes: `1c733c3`, CHANGELOG. The "two ways" list ends after the bound item. A sibling bullet
    states the plain-group rule, with `a+(?:-a)[ab]*x!` (`accept-t3-near-inlined-separator`) as
    the separator example. The tool-policy path names `matches` and the JSON Schema `pattern` /
    `patternProperties` keys, each checked in both runtimes. The bullet does not quote
    `.*secret.*$`, a corpus reject outside the `reject-t3-sec19-*` set, so step 3 prints `False`
    for the 11 examples only.
- **Round 3** (fingerprint `fcc21debb172`, match; `HEAD` `1c733c3`): **APPROVED**,
  `has_critical_issues: false`.
  - Verified:
    - N-B1 and N-m1 to N-m3 fixed; `a+(?:-a)[ab]*x!` accepted and `a+(?:a)[ab]*x!` rejected in
      both runtimes; `pattern` and `patternProperties` under `args_schema` and `args_schema_not`
      give `deny` / `policy_invalid` in both runtimes;
    - the judgement call holds: `.*(secret.*)$` and `.*secret.*$` are both rejected;
    - step 3 prints `False` for the 11 `reject-t3-sec19-*` examples only; no line over 100
      characters; the register scan gives 0 warnings in the changed hunks.
  - R3-MINOR-1: "A plain group … does not change the verdict" is too general. Rule 7 inlines a
    plain group for the overlap rule only; a plain group around the delimiter of a repeated group
    gives `nested_quantifier` (AD-13): `^[a-z]+(?:-[a-z]+)*$` is accepted,
    `^[a-z]+(?:(?:-)[a-z]+)*$` rejected. The reviewer had suggested the clause in round 2.
    Orchestrator: the three pairs are confirmed in Python.
  - Follow-up (retry-limit rule; no re-review): the orchestrator scopes the clause to the overlap
    rule: "does not hide two overlapping repeats". Step 3 re-run, line lengths and register scan
    checked.

## 003-08 — spike runs, report and recommendation (no code change)

- No code review: the task changes no code. The orchestrator checked the printed lines and the
  analysis JSON against the task file.
- Step 6: the estimate for three engines, 1.108 USD, was at least the 0.90 USD daily cap. Operator
  decision, 2026-12-03: drop `or-d1.1` (TASK D-19); estimate 0.271 USD.
- Defect stop in step 11 (O-4): the task-file command gave two directories to one
  `--transcripts`, and `export.py` takes one directory per flag (`action="append"`).
  - argparse exited 2 before any read. The three commands printed `error=UsageError`,
    `error=FileNotFoundError`, `http_status=404` twice and `runs=0`.
  - No (d) dataset file was written and no run started (directory entry counts only).
  - Fix `8bf3391` (task file and `eval/.AGENTS.md`). The operator re-ran step 11:
    `txt_files=293`.
- TC-E2E-01: the draft `d789c72` was committed at 20:41:39 UTC; the first cloud run record was
  created at 20:42:05 UTC.
- TC-E2E-02: each of the 2 runs of (d) printed `engine=mlx-d1-2b:mlx_local` and no other engine.
- TC-E2E-03: recorded spend 0.067073 USD, charges without a run record 0 USD; total below 1 USD.
- TC-E2E-04: `analyze.py` exit 0. The JSON holds 53 distinct strings, all in the AC-6.10
  grammar, none `invalid`; its hex values are the 12 dataset sha256 values and 2 commit ids.
- Verdict of `analyze.py`: no-go. Report and summary: `docs/research/wi-18-decision-model-spike.md`
  and `docs/research/wi-18-decision-model-spike-summary.md`. Figures: 2 · lint 0 error ·
  rendered 11.17.2 + 10.9.8 + dark: pass.
- Horizon latency, operator request after step 12: `horizon.py` records no time, so the JSON
  holds none. A scratch script timed the 1,095 windows of (a), (b), (c) and (e) through
  `HttpDetector`, one window per call: median 18.0 ms, p95 37.7 ms. (d) was not timed. Both
  documents label the numbers as measured after the runs.
- Regression with the spike ports free: npm 700 of 701 (1 skipped), pytest 1429 passed,
  5 skipped, parity `compared=1658 diffs=0`; `source-hygiene.test.mjs` re-run after the last
  document edit.
- Two-stage check, operator question after step 12 (report section 8.7, summary section 7). A
  scratch script combined the stored item scores of Horizon and each cloud engine on (a), (b),
  (c) and (e), with no new call and no (d) file. `mlx-d1-2b` not computed: its records lie beside
  the (d) records.
- CI of PR #3 (run 47203784886, head `8bf3391`): gate 3, Python 3.12 and 3.14, 68 setup errors and
  2 failures in `test_decision_spike.py`, `Errno 98` on the fixed ports. Cause: the tripwire closed
  its listening sockets while its accept thread was still in `accept()`; Linux keeps the port
  bound until that call returns. Fix `b225249` (developer, `tdd-strict`): `release` joins the
  accept thread before the close; new test `test_guard_tripwire_release_leaves_no_accept_in_flight`
  (red before, green after). pytest 1430 passed, 5 skipped; parity 0 diffs. Orchestrator review of
  the diff; the Linux proof is the next CI run.
- CI of PR #3, run on head `d39d715`: 17 of 17 checks passed, the Linux proof of `b225249`.
- TASK D-20, operator decision 2026-12-04: `or-clef` (`cloudflare/clef`) and `or-clef-flash`
  (`cloudflare/clef-flash`) added on (a), (b), (c) and (e). No code change: `analyze.py` reads the
  engines from the run records.
  - Registry `registry.clef.yaml` in `$SPIKE_WORK_DIR`, outside both checkouts; the playground's
    `config.yaml` stayed unread. Both engines `zdr: true`, ZDR endpoints per the catalog.
  - Estimate 1.003733 USD, above the 0.90 USD stop with the recorded 0.067073 USD. The operator
    accepted it; the Clef runs ran under `DAILY_BUDGET_USD=1.01`.
  - TC-E2E-05: draft `b7b3fe2` committed at 22:04:14 UTC; the first Clef run record was created
    at 22:04:23 UTC. 10 run records, each with the two Clef engines only, none budget-stopped.
  - Spend 0.230499 USD for Clef; total 0.297572 USD; charges without a run record 0 USD.
  - TC-E2E-04: `analyze.py` exit 0; 59 distinct strings, all in the AC-6.10 grammar, none
    `invalid`; hex values: 12 dataset sha256 values, the `inguard` commit, the Horizon revision.
  - Verdict: no-go for all five snapshots. `or-clef` misses G2 on (a) and (b) (0.724);
    `or-clef-flash` misses G1 against Horizon (0.800). Outside D-15, `or-clef` at 0.5, alone or
    after Horizon, reaches the G1 and G2 values of (a), (b) and (c) `test`; the report labels it
    in-sample.
  - Both documents mark the best value per metric in the engine-comparison tables, in green
    inline math (operator request). GitHub's markdown API rendered a probe table intact.
  - Figures: 3 · lint 0 error · rendered 11.17.2 + 10.9.8 + dark: pass. Regression with the
    spike ports free: npm 700 of 701 (1 skipped), pytest 1430 passed, 5 skipped, parity
    `compared=1658 diffs=0`; `source-hygiene.test.mjs` pass after the last document edit.
- Two-stage check, operator review 2026-12-04: the operator asked whether the check used the
  conditional share P(B | A). Recount from the stored scores: each rate of section 8.7 is the
  count of items flagged by both stages, so it equals P(A) × P(B | A). No number was judged.
  - Report section 8.7 now holds the chain decomposition per engine and threshold, the product
    under independent errors, and the best stage-2 threshold per engine, fitted on (a) and (b).
  - Findings: the errors of Horizon and each engine are correlated (P(B | A) above P(B) on the
    harmless items in all 12 rows). At 0.5 and 0.8 the check flags the same harmless items as
    the engine alone, or one fewer. `or-clef` is the best stage 2 on (a) and (b), in-sample.
  - Every table of report section 8 and of the summary now has a note on its computation.

## 003-09 — the operator's decision (no code change)

- No code review: the task records a decision.
- Operator's answer, 2026-12-04: "defer и записать, что еще измерить". On the Horizon sidecar in
  whip-insight: "будет, если надо".
- The decision is TASK §4 D-21: D-19 and D-20 record operator decisions of Task 003-08. The task
  files of 003-09 and 003-11 now name D-21.
- D-21 names the bars missed under D-15 and eight measurements for a later go. It also records
  the operator's direction: AND and OR modes beside Horizon, the judge form, an injected
  transport. Report section 9 and summary section 9 restate them.
- Task 003-11 gains one item: on defer, a `Status` bullet at the top of AD-16 that names D-21.
- PLAN schedule: 003-08 and 003-10 set to `done` (the task list had them checked; the schedule
  block did not), 003-09 `in-progress` until the retention step; plan chart regenerated.
- WI-18 draft for Task 003-11 (backlog record, outcome defer → `open`):

  > **TASK 003 spike outcome, 2026-12-04: defer (TASK 003 D-21).** The spike measured five
  > decision-model snapshots against the Horizon classifier on sources (a) to (e). Report:
  > [`wi-18-decision-model-spike.md`](../research/wi-18-decision-model-spike.md). No snapshot
  > meets the go criterion D-15. Each misses G2 on the negatives of (a) and (b); `or-clef-flash`
  > and `mlx-d1-2b` also miss G1 against Horizon. The next step is a follow-up task that measures
  > a decision model beside Horizon, in AND and OR modes, and as the judge, by the list of D-21.
  > Gap 1 is partly measured by the report; gaps 2 to 4 stay open. Status stays `open`.

- Retention (step 4): the operator ran the deletion command ("команду выполнил"). Check by
  directory-entry counts only: `windows/d` absent, 0 entries `wi18-d-*` in `local-data/datasets`.
  The (d) run records and the (d) score file stay (D-16 default).
- PLAN: 003-09 closed.
- Operator request after the decision: a table of contents in the report and the summary, levels 2
  and 3. Each anchor matches the heading id in GitHub's HTML of the pushed files (27 of 27).

## 003-11 — ledger closure, SEC-18 recheck record, PR description (no code change)

- Precondition (step 1): CI run 47306304309 on `1a6518d`, 17 of 17 jobs green. Every record edit
  names it; the run precedes the edit commits (AC-9.7).
- Developer commits `8cf675a` (SEC-18, `ci/locks/.AGENTS.md`, CHANGELOG), `4a2b7fe` (SEC-19,
  SEC-1, WI-18, index line), `078b010` (AD-16 `Status` bullet, `system-architecture.md`,
  `eval/.AGENTS.md`).
  - SEC-18 release read of 2026-12-04: latest checkov 3.4.14, uploaded 2026-12-01 12:20 UTC; no
    newer release, so the first trigger has not fired and no work-item is filed. The orchestrator
    repeated the read with the same result. `ci/locks/checkov.lock` equals `0efbcf9`.
  - SEC-19 `fixed` (`resolved_by: TASK 003 (CI run 47306304309)`): 26 of 26 new reject vectors
    meet the bar; 0 of the 72 loosened patterns meet it after the quiet re-timing; the remaining
    false rejections are listed in SEC-1 (D-17, AC-4.9).
  - SEC-1 and SEC-18 stay `documented`; WI-18 stays `open` with the 003-09 draft text.
  - Regression at `078b010`: npm 700 of 701 (1 skipped), pytest 1430 passed, 5 skipped, parity
    `compared=1658 diffs=0`.
- Orchestrator fix `c41fdb4` before the review: the SEC-19 note maps gap 4, residuals 7 to 9 to
  the C-2 rules and names the failing mutant rows. The repository held only the counts; the ids
  come from the Python mutant run of the Task 003-03 review, round 2. The PR body draft had the
  loosened counts as 0, 38 and 33 (71); corrected to 0, 39 and 33 (72).
- **Round 1** (`HEAD` `c41fdb4`): CHANGES_REQUESTED, `has_critical_issues: false`, 10 MINOR.
  - F1: the SEC-18 record text did not name the CI run. F2: its first trigger named only
    `ci/locks/checkov.lock`, while D-7 regenerates all eight locks.
  - F3: residual 8, residual 9 and the D-13 shapes named no mutant. F4: the D-13 timing range
    mixed step-1 and quiet readings, and the gap 4 detail was unlabelled.
  - F5 to F8, PR body: the vector-total history, the M-R02 runtime wording, the missing speed
    table, the report given as a path instead of a link.
  - F9: the CHANGELOG SEC-18 line and the AD-16 `Status` bullet were not wrapped at 100.
    F10: the SEC-1 heuristic caveat rendered inside the last shape bullet.
  - Fix `4b776be` (orchestrator) and the PR body draft. The speed table renders as 17 rows through
    GitHub's markdown API.
- **Round 2** (`HEAD` `4b776be`): APPROVED, `has_critical_issues: false`. All ten fixed, nothing
  broken. Register scan: no new warning; the PR body's only warning is the attribution glyph.
- Ledger check (step 6): SEC-1 `documented`, SEC-18 `documented`, SEC-19 `fixed`, WI-18 `open`;
  each frontmatter status equals its index line.
- Not fixed, earlier text: 19 register warnings in `eval/.AGENTS.md` and 1 in
  `architecture-decisions.md:236`, on lines this task does not touch.

## Release Gate — TASK 003, `0.3.0`

- CI run 47312449947 on `19cdbc4` (the head that carries the Task 003-11 commits): 17 of 17 jobs
  green (AC-9.6).
- Local regression on `19cdbc4`: npm 700 of 701 (1 skipped, 0 failed); pytest 1430 passed,
  5 skipped; `node scripts/run-parity.mjs`: `compared=1658`, `corpus-items=1645`, 0 diffs (AC-4.3);
  `bash scripts/smoke-install-ts.sh`: all install paths passed.
- AC-5.2: `git diff --exit-code 0efbcf9 -- ci/locks/checkov.lock` exits 0.
- AC-7.3: TASK §4 holds D-21; WI-18 holds the defer outcome (`open`). AC-9.7: each record edit of
  Task 003-11 names CI run 47306304309, which precedes the edit commits.
- TASK D-22 (operator, 2026-12-04): the operator created the tag `v0.3.0` locally on `19cdbc4` and
  asked the orchestrator to reconcile it and merge the PR. The CHANGELOG release line is in this
  PR, and the orchestrator creates the GitHub release.
  - This commit is the last commit of the branch. The tag moves to it with the same message.
  - The PR merges with a merge commit, as PR #1 of `0.2.0` did.

