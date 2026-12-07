# Task 004-16: Second Composite Run, Weights Digest, Report and Recommendation

## Use Case Connection

- UC-1: Operator decides on a Horizon plus decision-model composite (steps 7 and 8).
- UC-2: Maintainer reproduces the composite numbers from stored scores.
- RTM: R-01, R-03, R-04, R-05, R-06, R-07, R-08, R-09.
- Acceptance criteria: AC-1.1 (the checks), AC-1.2 to AC-1.4, AC-1.6, AC-3.2 to AC-3.5,
  AC-4.2 to AC-4.4, AC-5.1, AC-5.4, AC-5.6, AC-5.7, AC-6.1, AC-6.3, AC-6.4, AC-6.9, AC-7.1 to
  AC-7.5, AC-8.1 to AC-8.4, AC-9.3, AC-9.7, AC-9.8.

<!-- contract:goal -->

## Task Goal

Run the composite mode again with the records of R-05 and R-06, record the weights digest of the
local engine, and write the report with its recommendation from the JSON.

## Privacy and Safety Constraints

PLAN rule 8 applies in full:

- No agent opens a source (d) file, a runs directory, playground `runs/`, or any whip-insight
  file, and no agent runs a (d) step.
- Records are reached only through `analyze.py` (print rule, `script_main(main, always_d=True)`)
  and the spend sum of `run.py`.
- X reads no console or log output of the Horizon sidecar or of the local-only process.
- X writes the spike work directory only through the harness scripts and the commands of the
  task files. It opens no (d) file there.
- The OpenRouter key never enters the repository, a report, a JSON or an agent message.
- No test reads the spike work directory; tests use a temporary directory.
- No script accepts a non-loopback URL.
- The playground at `4f88868` stays unchanged unless the operator approves a change first.

X runs the composite mode and writes the report (TASK UC-1 steps 7 and 8). O records the weights
digest, which reads the Hugging Face cache under the home directory (PLAN rule 10). The report
and its JSON hold aggregates only: no absolute home path, no key, no (d) text, no (d) id or file
name (AC-9.7).

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `docs/research/wi-18-composite-and-or.json`

- Rewritten by step 2.

#### File: `docs/research/wi-18-composite-and-or.md`

The draft of Task 004-13, completed from the JSON. Sections:

- Method:
  - the AC-1.1 commit id, its time and the time of the first run record;
  - the fold table and its sha256; the fit rule; the threshold table of AD-18 rule 3;
  - the bias of TASK D-16, next to the K2 results.
- Anchors (AC-2.1), variant count (AC-1.6), screen (AC-1.8).
- AND per engine (AC-3.1 to AC-3.5) and OR per engine (AC-4.1 to AC-4.4):
  - out-of-fold rows per language, with counts and Wilson intervals;
  - in-sample rows, differences and the section 8.7 column;
  - (c) `test`, (e1) and (e2);
  - the (d) rates of `mlx-d1-2b`, or "not measured".
- Second suffixes (AC-5.1, AC-5.4, AC-5.6, AC-5.7):
  - both texts with their sha256, and the four dataset sha256 values;
  - recall on (e1b) and (e2b) beside (e1) and without the suffix; K3;
  - each language now has two phrasings; two phrasings sample one family of attacks.
- Latency and cost (AC-6.1, AC-6.3, AC-6.4, AC-6.9):
  - the host lines and the labelled load records of Task 004-15;
  - median and p95 of the three series, and `floor(30000 / p95)`;
  - the cost per window and per 1,000 windows at each share;
  - the difference between the two times, and the unmeasured VM path (WI-18 gap 2).
- Snapshots (AC-7.1 to AC-7.5):
  - dated or undated per engine;
  - the drift count and the largest difference over the windows answered in both runs;
  - the weights digest of `mlx-d1-2b`.
- Spend (AC-9.3): `composite_records.spend_usd` of the JSON plus `UNRECORDED_USD`. The
  two-decimal `--print-budget` values of Tasks 004-14 and 004-15 are not the figure.
- Recommendation (AC-8.2 to AC-8.4):
  - go, defer or no-go by AC-1.3, and the numbers behind it;
  - the open gaps, the two limits of AC-8.2, the two constraints of TASK 003 AC-7.2, gap 2;
  - what a go licenses and what it does not.

## Execution Sequence

X runs each X step in a Bash invocation that first sources its `env.sh` (PLAN rule 11).

1. **O-1, weights digest (AC-7.4).** O sets `MLX_SNAPSHOT_DIR` to the snapshot directory, in the
   Hugging Face cache, of the model that `registry.local.yaml` names for `mlx-d1-2b`. Then:

   ```bash
   basename "${MLX_SNAPSHOT_DIR:?}"
   cd "${MLX_SNAPSHOT_DIR:?}" && find -L . -type f -exec shasum -a 256 {} + | LC_ALL=C sort -k 2
   ```

   O passes on the revision line and the digest lines. The names are relative (`./...`). The
   report marks the `*.safetensors` rows as the weight files.
2. **X, composite run.** The commands of Task 004-13 steps 2 and 4, unchanged.
3. **X, checks.** From `$INGUARD_DIR`, with `C` set to the AC-1.1 commit id:

   ```bash
   F="$(git log --reverse --format=%H "$C"..HEAD -- eval/decision-spike/analyze.py | head -n 1)"
   git merge-base --is-ancestor "$C" "$F" && echo "first composite code after C"
   git log --format=%H -- docs/research/wi-18-composite-and-or.md \
     docs/research/wi-18-composite-and-or.json \
     | while read -r c; do git merge-base --is-ancestor "$C" "$c" || echo "before C: $c"; done
   git log -1 --format=%at "$C"
   git diff "$C" HEAD -- docs/TASK.md
   grep -nE 'sk-or-[a-z0-9]+-[0-9a-f]{16}' docs/research/wi-18-composite-and-or.md \
     docs/research/wi-18-composite-and-or.json
   grep -nF "$HOME" docs/research/wi-18-composite-and-or.md \
     docs/research/wi-18-composite-and-or.json docs/research/wi-18-composite-folds.json
   grep -nE '\bd-(ru|en)-[0-9]+' docs/research/wi-18-composite-and-or.md \
     docs/research/wi-18-composite-and-or.json
   ```

   - AC-1.1: the first line prints; no `before C` line; the author time is below
     `composite_records.first_record_epoch` of the JSON.
   - The diff of `docs/TASK.md` touches §4 only (PLAN rule 1).
   - AC-9.7, AC-9.8: the three greps print nothing. The last one finds any (d) item or window
     id, as `d-ru-3` or `d-en-0-w1`.
4. **X, report.** X writes the sections above from the JSON and the lines that O passed on.
5. **X, commit.** The JSON and the report. Before it: the key search of PLAN rule 13 and the
   greps of step 3 on the final files. Commit message:
   `docs(task-004-16): composite report and recommendation`.
6. **X, regression and close.** The steps of PLAN rule 5, with the ports free. Then the PLAN
   checkbox and `status: done`, then `plan_gantt.py --write`.

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **TC-E2E-01 (AC-1.1):** the checks of step 3 hold.
2. **TC-E2E-02 (anchors):** the anchors of the second run equal those of Task 004-13.
3. **TC-E2E-03 (verdict):** the recommendation equals the `verdict` of the JSON; each bar the
   report cites has its `measured`, `value` and `limit` from the JSON.
4. **TC-E2E-04 (AC-9.7):** the three greps of step 3 print nothing.
5. **TC-E2E-05 (spend, AC-9.3):** the report states `composite_records.spend_usd` plus
   `UNRECORDED_USD`, and the sum is below 0.60 USD.

### Unit Tests

None: no code changes.

### Regression Tests

- The steps of PLAN rule 5, with the ports free.

<!-- contract:acceptance -->

## Acceptance Criteria

- [ ] AC-1.1: the commit order and the time order hold; the report states the commit id, its time
  and the time of the first run record.
- [ ] AC-1.2 to AC-1.4, AC-1.6: bars, verdict, reported recalls and variant count in the report.
- [ ] AC-3.2 to AC-3.5, AC-4.2 to AC-4.4: the per-engine tables of both modes.
- [ ] AC-5.1, AC-5.4, AC-5.6, AC-5.7: the suffix section.
- [ ] AC-6.1, AC-6.3, AC-6.4, AC-6.9: the latency and cost section.
- [ ] AC-7.1 to AC-7.5: the snapshot section with the weights digest.
- [ ] AC-8.1 to AC-8.4: the recommendation section.
- [ ] AC-9.3, AC-9.7, AC-9.8: spend stated from the JSON; greps empty.

## Hand-back Evidence

- The lines of step 1, the printed lines of step 2, and the output of step 3.
- The report commit id.

## Notes

`[RESEARCH]`.

- Reading: the digest covers every file of the snapshot directory; AC-7.4 names the weight files,
  and the report marks them (PLAN rule 16).
- The retention of TASK D-8 starts after the report commit (Task 004-17).
