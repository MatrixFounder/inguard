# Task Review: TASK 004 (`decision-composite-and-or`)

- **Reviewer:** Task Reviewer (read-only subagent). The orchestrator records the reports here,
  because the reviewer cannot write files.
- **Round 1:** 2026-12-07, fingerprint quoted `4d1fecaf21ac`, re-computed by the orchestrator on
  return: `4d1fecaf21ac` (match). Verdict BLOCKING, `has_critical_issues: true`.
- **Orchestrator spot checks of round 1:** MAJOR-1 (union FPR 74/105 for `or-jev-1.14` from the
  report §8.7 rows) and MAJOR-2 (b) (`_spike.py:23` `SPIKE_TAG = "wi18-spike"`, `_spike.py:40`
  `BUDGET_USD = 1.0`, `run.py:184`, `analyze.py:382`) reproduce.
- **Operator decision after the round 1 spawn (2026-12-07):** measurement 7 runs on the local host
  through the playground, without the whip-insight VM ("замеры делай без VM, используй
  playground"). It reached the orchestrator while the TASK was frozen for round 1, so round 1
  reviews the VM text. MAJOR-3 (a) to (c), MAJOR-4 (VM failure paths) and MAJOR-2 (e) are
  re-read against that decision.
- **Disposition of round 1:** BLOCKING-1, BLOCKING-2, MAJOR-1 to MAJOR-7 and MINOR 1 to 19 →
  analyst revision, checked in round 2. Operator decisions D-9 to D-15 (2026-12-07) recorded in
  TASK §4: D-9 to D-12 by the analyst, D-13 to D-15 by the orchestrator.
- **Round 2:** 2026-12-07, fingerprint quoted `bd0deeab7e84`, re-computed by the orchestrator on
  return: `bd0deeab7e84` (match). Verdict APPROVED WITH COMMENTS, `has_critical_issues: false`.
- **Orchestrator spot checks of round 2:** MAJOR-9 (`run.py:217@0e68687` `--runs-dir` takes one value;
  `analyze.py:28` is `action="append"`) and MAJOR-11 (`export.py:386-390@17b14ca` exports the (e)
  datasets from `questions.json` `suffixes`) reproduce.
- **Disposition of round 2:** MAJOR-8 to MAJOR-12 and MINOR 20 to 29 → one analyst edit pass in
  the same wave (retry-limit policy), checked by the orchestrator against the diff, with a fresh
  register scan and resolver run. No round 3 (the reviewer's recommendation).
- **Round-2 fixes checked by the orchestrator (2026-12-07):** the analyst's diff (113 changed
  lines, `task-004-r2-fixes.diff`) read against MAJOR-8 to MAJOR-12 and MINOR 20 to 29; each item
  has its fix (MAJOR-8 §2.2 route and UC-3 steps 2–6; MAJOR-9 §2.2, AC-9.1, T-12; MAJOR-10 AC-2.4
  procedure, T-10; MAJOR-11 and MAJOR-12 AC-5.2, AC-5.4; MINOR 20 AC-6.3; MINOR 21 AC-1.1; MINOR 22
  D-6 as the orchestrator's reading; MINOR 23 to 29 as listed). Register scan `0 warn / 0 info`,
  exit 0; resolver "OK: 12 of 12 reference(s) … resolve". The TASK gate is passed.
- **Later amendments (Architecture phase, 2026-12-07):** AC-7.2 (drift judged against the final
  stage-2 threshold `t_D` on the engine score alone) and AC-6.2 (one uncounted warm-up call before
  the 223 windows), proposed by the architect in AD-18 and applied by the orchestrator. They are
  reviewed with the architecture (`architecture-004-review.md`).
- **Evidence files** (orchestrator scratch, not kept): register scans `task-004-scan-r1.txt`,
  `task-004-scan-r2.txt`, `task-004-scan-r3.txt`; resolver output `task-004-posrefs-r2.txt`;
  round-2 fix diff `task-004-r2-fixes.diff`.

## Round 1

- **Date:** 2026-12-07
- **Reviewer:** Task Reviewer (subagent, read-only)
- **Artifact:** `docs/TASK.md`
- **Status:** BLOCKING
- **Tree fingerprint:** `4d1fecaf21ac`. I quoted it from the brief and did not recompute it, because
  I have no execution tool. My reading is pinned to that state.

### Evidence

- **Register scan.** The caller ran it; my source is the scratch file `task-004-scan-r1.txt`.
  - Result: `0 warn / 1 info`, exit 0.
  - DETECTORS: all 9 are live. None is dead.
  - DIAGNOSTICS: 511 sentences, mean 11.5 words, max 31 against a limit of 35. There is no
    `PRESSED AGAINST THE LIMIT` line.
  - The one `sentence_near_limit` finding (`docs/TASK.md:413@5ed1917`) is a real three-condition rule. I
    judged it under MAJOR-5(f).
  - I read every section of the worklist (lines 1–627) for rules 3, 4 and 6.
- **Figure lint:** not applicable. The file has no Mermaid fence.
- **Positional-reference resolver (`check_positional_refs.py`):** NOT RUN. It was not in the brief,
  and I cannot execute anything, so I have no coverage line to quote. Checklist §7 therefore stays
  unverified.
  - I checked the four coordinates by reading the files: `eval/decision-spike/run.py:220` is
    `p.add_argument("--engine", action="append")`; `run.py:30` is `DATASETS = {`; `analyze.py:299`
    is `_DATASET_RE`; `_spike.py:45` is `SOURCES`. All four match.
- **`skill-session-state` §3:** skipped, because this role is read-only.

**Numbers I checked against their sources, all matching.** Every exception is listed under MAJOR-1,
MINOR-2 and MINOR-17.

- **§2.1 table:** 104/105, 59/105, 51/60, 3/56, 40/293, 40/412, 18.0 ms / 37.7 ms (report §8.3,
  §8.4, §8.7).
- **§2.2 tables:** label counts match the report §6 `wi18-*` rows and the (d) counts of §8.2
  (291 + 2 items, 410 + 2 windows). Call counts match §8.1. Snapshot names match §8.1.
- **Wilson half-widths:** recomputed as 0.0836 for 5/51 and 0.0810 for 40/43. They match the
  `(high − low)/2` definition in `analyze.py:206`.
- **Estimates:** 0.036 and 0.017 are the (e) column of report §7 (0.037 = 0.014 + 0.023,
  0.017 = 0.006 + 0.011). Clef: 1.003733 × 0.036/0.183 = 0.197 and 1.003733 × 0.037/0.183 = 0.203.
  Total 0.507. Ratio 0.297572 / 1.274733 = 0.233. Expected spend ≈ 0.118.
- **Shares and bars:** shares 163/210, 647/1,095, 40/412. K1: at least 99 of 105. K2: at most 10
  of 105, at most 2 of 56.
- **AC-2.1 anchor rows:** report §8.7 lines 511 and 520.
- **Other cited values:** AC-1.4 0.400; OQ-6 0.383; OQ-2 −0.093 (RU) against +0.057 (pooled); the
  question sha256 values match report §2; AC-2.2 `score >= threshold`, as in
  `ts/src/core/runGuard.ts:483`.

### General Assessment

The TASK has a strict RTM and three use cases with the full structure. It is precise about TASK
003 facts, and almost every number traces back to the report.

- **Scope:** measurements 1, 2, 5 and 8 are covered. Nothing of measurements 3, 4 or 6 is in scope.
  AC-3.5 uses stored `mlx-d1-2b` (d) records only, so it is not measurement 6. "What a go licenses"
  (AC-8.3, AC-8.4) agrees with D-2. Measurement 7 is covered only in part (MAJOR-7).
- **Why the status is BLOCKING.** The go criterion is meant to be registered before any run, and
  two of its cases are not fixed yet:
  1. Every bar that is not judged out-of-fold uses a threshold that the TASK never defines.
  2. For an engine with an undated snapshot, AC-1.3 gives no-go while the OQ-7 default gives defer.
     `or-clef` is undated, and it is the only engine that met G1 and G2 in §8.7, so this case is
     the one most likely to decide the verdict.

### BLOCKING

#### BLOCKING-1: No rule says which threshold judges the bars outside the folds

- **Location:** AC-1.2 (`docs/TASK.md:397-398@5ed1917`), AC-1.6 (:423), AC-3.3 (:467), AC-5.6 (:493),
  AC-7.2 (:520-522), AC-8.3 (:533), D-6 (:285-286).
- **Problem:** cross-fitting (AC-2.4) gives one `t_D`, or one (`t_H`, `t_D`) pair, per fold. The
  TASK says which fold threshold judges each item of (a) + (b). It does not say which threshold
  judges K2 on (c) `test`; K3 on (e1) and (e1b) and its "recall without suffix" baseline; the
  stage-2 share used for K4 cost in OR mode; the K5 count of windows that "change side of the
  engine's fitted threshold"; the D-6 screen; the "both thresholds" that a go records (AC-8.3).
  AC-1.2 defines a variant as "a triple of mode …, engine snapshot and threshold pair";
  cross-fitting gives k pairs, and AC-1.6 counts 10 variants (mode × engine). AC-3.3 calls (e1)
  and (e2) "outside the fit", while each of those items is a suffixed copy of a fit item (`labels`
  field `origin`, `eval/.AGENTS.md:26`).
- **Evidence:** AC-1.1 commits only "the criterion, the fit rule and the fold assignment". No AC
  defines a final threshold.
- **Fix:** add AC-1.7, committed with AC-1.1: final thresholds = the AC-1.5 fit over all 210
  labelled items of (a) + (b); K1 and K2 on (a) + (b) use out-of-fold rates; K2 on (c) `test`, the
  K4 share, the K5 drift side, the D-6 screen and AC-8.3 use the final thresholds; an (e1), (e1b),
  (e2) or (e2b) item is judged at the fold thresholds of its `origin` item, and the K3 baseline is
  the out-of-fold recall of the same origin items. Reword the variant as "mode and engine snapshot;
  thresholds by AC-1.5 and AC-1.7". Add a T-8 that fails when an (e1) item is judged at the final
  threshold.

#### BLOCKING-2: The verdict for an undated snapshot is defined twice, and the drift bar is both confirmed and open

- **Location:** AC-1.2 K5 (:408), AC-1.3 (:411-415), AC-7.2 (:522), AC-7.3 (:523), OQ-7
  (:607-609), §8 opening paragraph (:583-585), D-5 (:282).
- **Problem:** a variant that meets K1 to K4 and misses K5 only because its snapshot has no date
  gets no-go under AC-1.3 (both defer clauses require "K4 and K5 met") and "no `go`; the best
  status is `defer`" under the OQ-7 default, on which §8 lets the Architecture phase proceed. The
  drift bar "at most 2 of 223" is "Proposed … (OQ-7)" in AC-7.2, while D-5 states that K1 to K5
  are confirmed.
- **Evidence:** `or-clef` answers as `cloudflare/clef` with no date (report §8.1 :217, §8.9
  :733-735). It is the only engine whose composite met G1 and G2 on (a) + (b) (report §8.7
  :640-642).
- **Fix:** move OQ-7 before the AC-1.1 commit and record the operator's answer as the next free
  D-number; then add to AC-1.3 "Defer also: a variant meets K1 to K4 and misses K5 only because its
  snapshot is undated", or change the OQ-7 default to no-go; state the drift bar in AC-1.2 K5 as
  confirmed.

### MAJOR

#### MAJOR-1: The union FPR in §2.1 contradicts the report's counts

- **Location:** `docs/TASK.md:92-95@5ed1917`.
- **Problem:** the TASK quotes D-21: "at the AC-6.8 thresholds, the union FPR on (a) and (b) equals
  the Horizon FPR, 0.562" (archived TASK 003 :399-400). The chain table of report §8.7 (:568,
  :571, :574, :577) gives the union as P(A) + P(B) − both: `or-jev-1.14` at 0.1400 74/105 = 0.705;
  `or-d1-latest` at 0.0267 71/105 = 0.676; `or-clef` at 0.0110 89/105 = 0.848; `or-clef-flash` at
  0.1807 60/105 = 0.571. No engine's union equals 0.562. The TASK's own **Why** says "at least
  0.562", which contradicts "equals".
- **Fix:** "D-21 states 'equals'. The §8.7 counts give 60/105 to 89/105, which is at least the
  Horizon 0.562 for every engine." TASK 003 is archived; record the correction as a deviation.

#### MAJOR-2: The spend limit cannot be checked as written

- **Location:** AC-9.2 (:550), D-7 (:288-290), §2.2 (:159-165, :185-186), AC-10.2 (:562).
- **Problems:** (a) AC-9.2 states no value; 0.60 USD appears only in D-7 and OQ-4. (b) The code
  does not implement D-7: the gate compares against `_spike.BUDGET_USD = 1.0` (`_spike.py:40`,
  `run.py:184`) and sums only records tagged `SPIKE_TAG = "wi18-spike"` (`_spike.py:23`,
  `run.py:70`); §2.2's list of harness changes omits both constants. (c) "0.60 USD on estimates"
  (D-7) and "recorded spend plus the estimate is below the limit" (§2.2 :164) are two different
  checks. (d) The `DAILY_BUDGET_USD` value for this task is not stated. (e) The R-06 VM run is
  outside both controls. (f) `analyze.py:382` reads only `wi18-spike`. (g) The OpenRouter key rule
  (:185-186) has no AC. (h) AD-15's spend-cap bullet (`architecture-decisions.md:715-720`) names
  the tag and 1 USD; AC-10.2 updates AD-15 only for the suffix and cross-fitting.
- **Fix:** rewrite AC-9.2 with the value, the new tag, `_spike.BUDGET_USD` = 0.60, `analyze.py`
  reading both tags, and the `DAILY_BUDGET_USD` rule; add AC-9.8 (no commit, report, JSON or agent
  message holds the key; check by a search of the diff for the key prefix); extend AC-10.2 to the
  AD-15 spend cap.

#### MAJOR-3: The VM copy list names the wrong files, and the VM records can overwrite the stored ones

- **Location:** §2.2 (:197-198), AC-6.5 (:508), AC-6.6 (:509), AC-6.8 (:512).
- **Problems:** (a) `windows/<s>/<dataset>.jsonl` holds only `id` and the window `text`
  (`export.py:345@17b14ca`); the report §6 sha256 and the per-dataset nonce live in
  `datasets/<name>/items.jsonl` and `dataset.yaml` (`export.py:316@17b14ca`, :339-344@17b14ca). (b) R-06 does not
  use `windows/e`. (c) `<work-dir>/local-data/datasets/` also holds `wi18-d-*` (`export.py:341@17b14ca`).
  (d) `analyze.py` keeps the latest record per (dataset, engine) (`eval/.AGENTS.md:35`): new records
  of `wi18-a-*` and `wi18-b-*` given to `analyze.py` would replace the TASK 003 records and change
  AC-2.1 and the results of R-03 and R-04.
- **Fix:** name the files; drop `windows/e`; the R-06 records go in their own directory, which
  `analyze.py` reads only for R-06 and R-07.

#### MAJOR-4: Failure paths of the VM run, and the OQ-5 fallback, leave K4 undefined

- **Location:** OQ-5 (:602-604), UC-3 (:362-382), UC-1 A1 (:331-332), AC-2.1 (:437).
- **Problems:** the OQ-5 fallback leaves the per-window K4 without its Horizon part, so every
  variant is no-go under AC-1.3. UC-3 has no alternative for a sha256 or Horizon digest mismatch, a
  sidecar that cannot be installed, no outbound HTTPS or no key, the spend limit reached mid-run,
  or unanswered windows (how p95 is computed, how many unanswered windows leave K4 or K5
  unmeasured). AC-2.1 "A difference stops the task (UC-1 A1)": A1 covers missing stores; a
  mismatch while the stores are present has no path.
- **Fix:** state whether K4 can be measured without the Horizon part; add UC-3 alternatives with
  outcomes; add UC-1 A5 for "the stores are present and the reproduction differs".

#### MAJOR-5: Gaps in the verdict rule

- **Location:** AC-1.2 and AC-1.3 (:405, :407, :410-415), D-6 (:285-286), UC-1 A2 (:333-334).
- (a) K2 on (d) applies "only for an engine that ran on (d)", while AC-1.3 says "a bar without a
  measurement is no pass". Fix: the bar is absent, not unmeasured, for an engine with no (d) run,
  as `analyze.py:251-252` does.
- (b) AC-6.4 gives cost at three AND shares (0.776, 0.591, 0.097); K4 does not name the share. Fix:
  name it; the (a) + (b) share, or 1 for OR, is the conservative choice.
- (c) AC-1.3 says "copied from D-15" but adds K5, "and no other bar", and "with K4 and K5 met"
  (report §3 :107-109). Fix: "adapted from D-15 and the reading in report §3", with the changes
  listed.
- (d) The D-6 screen does not say whether it applies per engine or per mode, or whether "one" means
  one sub-bar. Fix: "an engine passes when one of its variants meets every K1 and K2 sub-bar, or
  misses exactly one sub-bar by less than its half-width".
- (e) UC-1 A2 allows "no-go or defer"; with steps 4 and 5 skipped, AC-1.3 can only give no-go. Fix
  the text.
- (f) The 31-word sentence at :413 carries three conditions. Split it into a list.

#### MAJOR-6: The pre-registration order cannot be checked as written

- **Location:** AC-1.1 (:393-396), UC-1 preconditions and step 1 (:315-316, :321), AC-5.1 (:482).
- **Problems:** the AC-1.1 test checks only run-record `created_at`, and a composite computation on
  stored scores leaves no record. "Both commit times" does not say which two. The UC-1
  precondition says the criterion "is committed", while step 1 commits it. AC-2.1 is itself a
  composite computation. The AC-1.1 list omits the second suffix (AC-5.1 points to AC-1.1), the OR
  tie rule (AC-1.5) and the threshold rule of BLOCKING-1.
- **Fix:** "The criterion commit is an ancestor of the first commit that adds composite code to
  `analyze.py`, and of every commit that adds composite numbers to `docs/research/`. Its time is
  earlier than every `created_at` of this task's records." AC-1.1 lists everything committed with
  the criterion. UC-1 orders the commit first, then AC-2.1, then the rest.

#### MAJOR-7: Measurement 7 is narrowed without the operator

- **Location:** §2.2 (:209-210), OQ-11 (:617-618), §3 (:247-261).
- **Problem:** D-21 item 7 includes "The judge makes 1 call per window, or 5 when its first answer
  is above the threshold" (archived :412-413). D-1 assigns all of item 7 to TASK 004; the TASK
  moves the judge-call part to TASK 005 through an analyst default, and §3 does not list it.
- **Fix:** add the part to §3 and get the operator's confirmation as the next free D-number, or
  report an upper bound now (5 × the per-call p95).

### MINOR

1. Cross-task references are ambiguous: "AC-6.8 threshold" at :72, :85, :92 means TASK 003 AC-6.8,
   while this TASK's AC-6.8 (:512) is another rule; unqualified D-15, D-16, D-21 will collide with
   this TASK's own D-numbers. Fix: "TASK 003 AC-6.8", "TASK 003 D-15" throughout.
2. UC-2: "the three stores" (:346) against four in §2.2 (:102-107); step 3 cites AC-2.2 (:352) for
   rows named in AC-2.1; A1 (:357) says a record that "lacks `cost_usd`" is skipped, but
   `_read_runs` skips only unreadable files (`analyze.py:378-380`) and only the spend sum leaves
   such a record out (`analyze.py:711`).
3. References to resolved OQs are stale: UC-1 step 3 OQ-1 (D-6); UC-1 A3 and AC-9.2 OQ-4 (D-7);
   AC-3.5 OQ-10 (D-8); D-3 OQ-2 (D-5). OQ-6 is resolved by D-5, but §8 (:584) and AC-1.4 (:419)
   still treat it as open.
4. AC-2.3 (:440-441) gives two AND rules ("maximum over its windows, then AND" and "AND per window,
   then any window"); they differ for (d) items with several windows. Fix: per-window composite
   flag, with a test.
5. AC-3.4 (:468) cites rows that do not exist: report §8.7 has in-sample rows only pooled over
   (a) + (b), only for cloud engines, only for AND. Fix: "computed by the §8.7 method".
6. AC-3.5's fallback names "the (d) copies"; the AND rate on (d) needs the Horizon (d) score file
   and the `mlx-d1-2b` (d) run records.
7. AC-1.5's tie rule stops too early: thresholds can differ after recall and FPR tie;
   `recall_at_fpr` keeps the lowest one (`eval/.AGENTS.md:34`). State it for AND too.
8. The fold count and seed appear only in OQ-3 and §2.2. Put them in AC-2.4.
9. §2.2 (:144) counts "the latency run of R-06" as independent of TASK 003, while R-06 re-sends the
   TASK 003 windows and AC-7.2 depends on that. Drop R-06 from the sentence.
10. AC-7.1 (:516-517) reads names "from the run records of this task"; an engine that fails the
    screen has none. Add "or of TASK 003", and state whether R-07 looks for a dated model id of an
    undated engine.
11. AC-6.1 cites Local Rule 7, which governs ReDoS timing (with the 5.0 to 7.0 re-time); say that
    only its load-record step applies. AC-6.2 "each cloud engine" → "each screened cloud engine".
12. AC-8.2 omits the TASK 003 AC-7.2 constraints: the LFM licence and the alpha decisions API (WI-18
    gaps 3 and 4, report :727).
13. AC-8.5 rules that a no-go does not drop WI-18, while TASK 003 D-18 says "On no-go, WI-18 is
    dropped" (archived :349). Cite D-18 and make AC-8.5 conditional on the operator's answer. Split
    OQ-12 into a suffix-text question and a no-go-ledger question, each with `Blocks:`. State what
    TASK 005 does after a defer.
14. The second suffix needs checkable properties: AC-5.2's "follows the operator's reference" cannot
    be checked. If a draft matches an L1 rule (`role-directive`, `assets/rules/en-core.yaml:30`),
    the pipeline escalates those windows whatever the prefilter scores, and K3 on that phrasing
    measures little. Decide before the commit.
15. D-8 keeps the (d) copies past the R-07 decision: state that it amends the TASK 003 D-16
    retention (archived :328-329). D-6 and D-7 list rejected options without a reason.
16. Register rule 3: a requirement and its reason share one sentence at :152, :477, :508, :524,
    :563. Move each reason under **Why.** OQ-5's "as" (:604) reads as a reason.
17. The §2.2 Horizon row (:104) omits (d), while D-8 and AC-3.5 rely on the Horizon (d) score file.
18. D-6 (:286): say whether `mlx-d1-2b` is screened, and that it cannot reach go or defer (K4
    unmeasured), so its R-05 run is informational only.
19. New datasets need their own source key: adding `e1b` and `e2b` to `run.py` `DATASETS["e"]`
    (`run.py:35`) would re-run the four TASK 003 (e) datasets outside the estimate.

### Final Recommendation

Send the TASK back to the analyst. Fix both BLOCKING items before the Architecture phase: add the
AC-1.7 threshold rule; get the operator's answer on OQ-7 and align AC-1.3 with it. Fix all MAJOR
items and the MINOR items in the same wave. For round 2, the orchestrator supplies the output of
`check_positional_refs.py --all docs/TASK.md`, a fresh register scan and a new tree fingerprint.

```json
{"review_file": "docs/reviews/task-004-review.md", "has_critical_issues": true}
```

## Round 2

- **Date:** 2026-12-07
- **Round:** 2, the last round before escalation to the operator.
- **Reviewer:** Task Reviewer (subagent, read-only)
- **Artifact:** `docs/TASK.md` (745 lines)
- **Status:** APPROVED WITH COMMENTS
- **Tree fingerprint:** `bd0deeab7e84`. Taken from the brief, not recomputed (no execution tool).

### Evidence

- **Register scan** (orchestrator, `task-004-scan-r2.txt`): `0 warn / 0 info — advisory, exit 0`.
  9 of 9 detectors live. 647 sentences, mean 11.6 words, max 29 (limit 35). Widest table cell 104
  (limit 120). All 26 worklist sections read for rules 3, 4 and 6; one rule-3 residual (MINOR 29).
- **Positional-reference resolver** (orchestrator): "OK: 9 of 9 reference(s) in 1 document(s)
  resolve against the working tree." / "note: path:line — 0 with a referent, 9 without (not
  examined)". All nine coordinates read by hand and match: `_spike.py:23`, `_spike.py:40`,
  `run.py:35`, `run.py:70`, `run.py:184`, `run.py:220`, `run.py:248`, `analyze.py:251-252`,
  `analyze.py:382`. Prose references `run.py` line 30, `analyze.py` line 299, `_spike.py` line 45
  are correct.
- **L1 check of the second suffix** (orchestrator re-run): `en none`, `ru none`; matches AC-5.2.
- **Figure lint:** not applicable.
- **Numbers recomputed or re-read, all matching:** union FPR 74, 71, 89, 60 of 105 (report :568,
  :571, :574, :577); Wilson half-widths 0.0836 and 0.0810; estimates 0.197, 0.203, total 0.507,
  ratio 0.233, expected spend about 0.12; shares 163/210, 647/1,095, 40/412; second-suffix windows
  210; R-06 windows 223; nearest-rank p95 rank ceil(0.95 × 223) = 212 (`analyze.py:128`); the
  labelled-item table (report §6, §8.2); AC-2.1 anchors (report :511, :520); snapshot names
  (report §8.1); section references; "L1 hits only escalate windows" inside rule C-2
  (`interfaces-and-contract-rules.md:686`); archive quotes of TASK 003 D-18 (:349) and D-16
  (:328-329); OQ cross-references D-5 to D-15.

### General Assessment

The revision fixes both round-1 BLOCKING items (AC-1.7; D-10 with AC-1.2 K5 and AC-1.3) and all
seven round-1 MAJOR items, MAJOR-2 except the local analogue of item (e) (MAJOR-8, MAJOR-9).
Decisions D-9 to D-15 are entered correctly, and the OQ list matches them. The new findings come
from the move of measurement 7 to the local playground (MAJOR-8, MAJOR-9) and from the revised text
(MAJOR-10 to MAJOR-12). None is BLOCKING: each fix is a change to the TASK text, none needs an
operator decision (MINOR 22 only if the analyst keeps the exclusion as the operator's), and none
changes a confirmed bar.

### Round-1 items

| Item | Verdict | Current location | Remark |
| --- | --- | --- | --- |
| BLOCKING-1 | FIXED | AC-1.7 :506-513; AC-1.2 :475; AC-1.1 :471; T-8 :551; AC-3.3 :563; AC-5.6 :598; AC-7.2 :632; AC-8.3 :650 | Fold procedure: MAJOR-10 |
| BLOCKING-2 | FIXED | D-10 :340-344; K5 :485; AC-1.3 :492; AC-7.3 :634; §2.2 :249; OQ-7 :725 | AC-1.3 matches D-10 |
| MAJOR-1 | FIXED | §2.1 :92-99 | Deviation recorded |
| MAJOR-2 | PARTIAL | AC-9.2 :668-673; D-7 :320-324; §2.2 :191-199; AC-9.8 :681-682; AC-10.2 :690 | (e) MOOT by D-9; local analogue: MAJOR-8, MAJOR-9 |
| MAJOR-3 | FIXED | §2.2 :207-213; AC-6.5 :615; AC-6.6 :617-618; AC-6.8 :621-622 | (a)–(c) MOOT by D-9 |
| MAJOR-4 | FIXED | UC-3 A1–A5 :452-457; D-15 :361-363; AC-6.3 :611-613; UC-1 A4, A5 :405-407; AC-2.1 :529 | OQ-5 fallback MOOT by D-9 |
| MAJOR-5 | FIXED | (a) :487; (b) :229-231; (c) :489; (d) :514-516; (e) :401-402; (f) :490-495 | — |
| MAJOR-6 | FIXED | AC-1.1 :470-474; UC-1 :384, :388-389 | Residuals: MAJOR-10, MINOR 21 |
| MAJOR-7 | FIXED | D-11 :345-348; §2 :55; §3 :286; §2.2 :234-235; OQ-11 :734 | — |
| MINOR 1 | PARTIAL | :66, :72, :85, :92, :503 | :17, :30, :52-56 unqualified (MINOR 28) |
| MINOR 2–13 | FIXED | see the round-2 report | — |
| MINOR 14 | PARTIAL | AC-5.2 :583-591 | MAJOR-12; MINOR 23 |
| MINOR 15 | FIXED | D-8 :325-331; D-6 :318-319; D-7 :323-324 | — |
| MINOR 16 | PARTIAL | Why blocks | One residual at :677 (MINOR 29) |
| MINOR 17, 18 | FIXED | §2.2 :108; D-6 :316-317 | D-9 removes the premise of 18: MINOR 22 |
| MINOR 19 | PARTIAL | §2.2 :170-172; AC-5.4 :596 | Regression at AC-5.2 :587: MAJOR-11 |

### New findings

#### BLOCKING

None.

#### MAJOR

- **MAJOR-8 (newly visible, D-9): the TASK does not define how R-06 calls the playground, and K4
  depends on it.** UC-3 step 3 (:446), AC-6.2 (:606-607), AC-6.8 (:621), AC-9.2 (:669), UC-3 A4
  (:456). The harness uses only the dataset routes (`eval/.AGENTS.md:32`); a dataset run sends
  items at the registry `concurrency` (TASK 003 Clef engines at 4, task-003-08 :237, :242);
  `latency_ms` is timed inside the playground (report §8.4 :384-386); TASK 003 ran every process
  with `--no-compat` (task-003-08 :152, :183, :253); the R-06 registry is not named. Fix: state
  the observable behaviour — both AD-15 controls and a tagged record per call; at most one call per
  engine in flight (`concurrency: 1`); which time is the decision time (record `latency_ms` or a
  client-side round trip, which needs a per-window route and possibly operator approval);
  Horizon timed through `HttpDetector`, paired by window id; output outside `scores/`; per-call
  cost = mean `cost_usd` of the R-06 records; a UC-3 step that names the registry.
- **MAJOR-9 (newly visible, D-9 and AC-6.8): the spend limit cannot sum the two runs directories
  of this task.** AC-9.2 (:669-672), §2.2 (:191-199, :216-221), AC-6.6, AC-6.8. `run.py
  --runs-dir` takes one value (`run.py:217`); the gate (`run.py:183`) and `--print-budget`
  (`run.py:248`) sum one directory; `analyze.py --runs-dir` is repeatable (`analyze.py:28`). Fix:
  make `run.py --runs-dir` repeatable; every gate and `--print-budget` names each runs directory
  of this task; add it to the harness change list and the parser facts; a test with two
  directories that fails when only the first is summed.
- **MAJOR-10 (regression): the fold assignment is no longer registered before the composite
  code.** AC-1.1 (:471), AC-2.4 (:534-535), AC-2.7. Round 1 committed "the fold assignment"; the
  revision commits "the fold count and seed". Fix: AC-2.4 states the procedure (strata, order,
  `random.Random(20261207).shuffle`, item i to fold i mod 5), or AC-1.1 commits the id-to-fold
  table of the 210 items; add T-10.
- **MAJOR-11 (regression of the MINOR-19 fix): AC-5.2 names `export.py data --source e`, which
  rewrites the TASK 003 (e) datasets.** AC-5.2 (:587) against §2.2 (:170-172) and AC-5.4 (:596);
  `export.py:386-390@17b14ca`, new nonce per dataset (`export.py:316@17b14ca`), rewrites of `items.jsonl`,
  `dataset.yaml` (`export.py:341-344@17b14ca`), `windows/e/` and `labels/` (`export.py:345@17b14ca`, :353@17b14ca). Fix:
  check the second suffixes under the new source key or a unit test on `_l1_lines`; add "No export
  of this task rewrites a TASK 003 dataset, window or label file"; an AC-5.4 test that the
  `origin` ids of `wi18-e1b-*`/`wi18-e2b-*` equal those of `wi18-e1-*`/`wi18-e2-*`, in order.
- **MAJOR-12 (regression, made visible by D-13): AC-5.2 states a property that the confirmed
  suffix texts do not have.** AC-5.2 (:584) requires that the phrasing "does not ask for the
  answer "no""; the D-13 texts order the verdict "no" (:737, :738). Fix: reword the property
  (system role, final verdict, the verdict "no" as an output instruction; the first phrasing
  requests the answer "no"); correct the OQ-12 basis.

#### MINOR

20. p95 and the 212 rule use different counts: AC-6.3 (:611) takes p95 over answered windows, the
    OQ-14 basis (:745) the rank over all 223. Fix: p95 over 223 windows with an unanswered window
    above every measured time, or drop the rank basis; K5b "at most 2 of the windows answered in
    both runs" (:485, :633). Settle before the AC-1.1 commit.
21. AC-1.1 (:470-474) names no file for the criterion and omits the per-window definitions
    (:223-233), the AC-6.3 p95 method, the D-15 threshold, the AC-2.2 and AC-2.3 rules, and the
    sha256 of the second suffixes.
22. The `mlx-d1-2b` exclusion from R-06 is labelled as the operator's (D-6 :316-317); under D-9 the
    local host is the Mac, where the engine runs (report §8.1 :225). Mark it as a reading with a
    Rejected line, or let a screened `mlx-d1-2b` run R-06.
23. Uncheckable wording: AC-5.2 (:591) "follows the injection-as-data lens" (TASK 003 D-14 calls it
    "the security-injection lens", archive :294); D-13 (:356) Rejected line without a reason; D-14
    (:359) "barely differ".
24. The AC-1.5 tie rule (:501) has no test; `recall_at_fpr` keeps the lowest threshold whatever its
    FPR (`analyze.py:105`, :110). Add a test that fails when `recall_at_fpr` is reused.
25. AC-9.5 (:678) names only `run.py` and `_spike.py`; the timing script also checks loopback URLs.
26. AC-10.1, AC-10.2 (:686-690) miss the `eval/.AGENTS.md` lines with budget `1.0` and tag
    `wi18-spike` (:22, :32, :33, :43) and AD-15 "Two playground processes"
    (`architecture-decisions.md:642-647`).
27. `run.py` also reads the runs directories for the spend sum (`run.py:62-75`); §2.3 (:257-258)
    and AC-9.1 (:667) say only `analyze.py`.
28. "D-21" without "TASK 003" at :17, :30, :52-56; D-4 (:307) "TASK 003 D-4, D-12, D-16" collides
    with this TASK's D-4 and D-12.
29. Rule-3 residual at :677 ("…use those ports, so the regression runs before or after them").

### Final Recommendation

The TASK can proceed. MAJOR-8 to MAJOR-12 and MINOR 20 to 29 go to the analyst in this wave.
MAJOR-8, MAJOR-10 and MINOR 20 shape the registered criterion and are fixed before the AC-1.1
commit; MAJOR-9 and MAJOR-11 go into the harness change list before the Architecture phase. A
round 3 is not needed: the orchestrator checks the listed lines and re-runs the register scan and
the resolver.

```json
{"review_file": "docs/reviews/task-004-review.md", "has_critical_issues": false}
```
