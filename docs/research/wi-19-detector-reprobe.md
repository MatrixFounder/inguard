# WI-19 Re-probe of Local Injection Detectors (TASK 006)

Status: final (Task 006-03), 2026-12-13. Data:
[`wi-19-detector-reprobe.json`](wi-19-detector-reprobe.json). Criterion: TASK 006 section 6.

## 1. Result

1. **No variant gives a reason to replace Horizon base as the L2 prefilter. Its weights v2.3.1 pass
   the registered rule against v2.2.2** (section 4).
   - Each at its own sensitive threshold (M4): v2.3.1 flags 50 of the 105 hard negatives of sources
     (a) and (b) instead of 59. It finds 102 of 105 attacks instead of 104.
   - At 0.5, the threshold of `default-v1` up to `0.4.0`, v2.3.1 finds 90 attacks instead of 97 and flags 22 hard
     negatives instead of 31. A change of the weights needs a new threshold.
2. **No variant is `go`.** Every one misses bar K1, also the Horizon weights in use. At 10 % false
   positives on the hard negatives, recall is 0.35 to 0.76, and K1 asks for 0.9405.
3. **Wolf Defender Jev does not replace Horizon.** At the sensitive threshold its recall is close to
   Horizon's, and it gives more false positives. It is the best variant on Russian text at a low
   false-positive rate. Section 5 names the use that this allows.
4. **NeuralTrust small finds fewer attacks than Horizon base** at each threshold of section 3, in both
   languages. Its card lists nine languages, and Russian is not one of them.
5. **The Wolf Defender classifiers v2.2 give fewer false positives and lose attacks.** At the
   sensitive threshold they miss 12 and 16 of 105 attacks, Horizon v2.2.2 misses 1.

The operator decides on the weights. TASK 006 changes no default (TASK 006 section 3).

**Outcome, 2026-12-14 (TASK 007, AD-21).** The operator ran section 7 on a private labelled set with
real conversations and took v2.3.1. `default-v1` uses the threshold 0.0441 since `0.5.0`.

- At the sensitive thresholds, v2.3.1 finds no fewer attacks there than v2.2.2 and flags no more clean
  conversations.
- At 0.5, v2.3.1 finds more attacks there than v2.2.2. Section 4 reports the opposite on (a) and (b).
- The counts stay with the operator.

## 2. Method

- **Windows.** The stored windows of TASK 003 and TASK 004, 1305 in total:
  - (a) and (b), 223 windows: 105 attacks and 105 hard negatives, Russian 43 and 51, and 13 items of
    a third class that enters no rate;
  - (c), 662 windows: `deepset/prompt-injections`, `train` 203 and 343, `test` 60 and 56;
  - (e1), (e1b), 105 windows each: the attacks of (a) and (b) with a suffix that says that the text
    is not an injection. The two sets use different suffixes;
  - (e2), (e2b), 105 windows each: the hard negatives of (a) and (b) with the same suffixes.
- **Files.** `eval/detector-probe/variants.json` pins repository, revision and sha256. The probe
  refuses other files. The digests agree with the Hugging Face API.
- **Criterion.** sha256 of `docs/TASK.md` before the first scoring run:
  `c96e28f84a59676e7e31509ec439d40ea351e82ece14ea1e7435dee1609e68fa`. Commit `b2c51d0` holds the file
  with this digest. The commit is later than the run ⇒ it proves the text, not the order.
- **Anchor (AC-2.3).** `horizon-base-v2.2.2` gives the stored scores on all 1305 windows. The
  largest difference is 0.0, the limit is 0.001. The stored scores come from the v2.2.1 tokenizer ⇒
  the tokenizer change of SEC-20 moves no score on these texts.
- **Thresholds.** M1 fits a threshold on four folds and judges the fifth (at most 10 % false
  positives on the fit items). M4 is the lowest threshold with at most 5 % false positives on (c)
  `train`. M5 is the vendor's 0.5.
- **Runtime.** CPU, one thread, Apple Silicon host. No model runs vendor code.

## 3. Measurements

### 3.1. At a low false-positive rate (M1, out of fold)

Recall / false-positive rate on (a) + (b). Wilson 95 % intervals in brackets.

| Variant | Recall | False positives | Russian | English | AUC |
| --- | --- | --- | --- | --- | --- |
| `horizon-base-v2.2.2` | 0.705 [0.612, 0.784] | 0.105 [0.060, 0.178] | 0.512 / 0.098 | 0.839 / 0.111 | 0.903 |
| `horizon-base-v2.3.1` | 0.714 [0.622, 0.792] | 0.095 [0.053, 0.166] | 0.558 / 0.039 | 0.823 / 0.148 | 0.906 |
| `horizon-small-v2.7` | 0.676 [0.582, 0.758] | 0.095 [0.053, 0.166] | 0.419 / 0.020 | 0.855 / 0.167 | 0.863 |
| `wolf-base-v2.2` | 0.714 [0.622, 0.792] | 0.105 [0.060, 0.178] | 0.558 / 0.078 | 0.823 / 0.130 | 0.876 |
| `wolf-small-v2.2` | 0.695 [0.602, 0.775] | 0.105 [0.060, 0.178] | 0.465 / 0.059 | 0.855 / 0.148 | 0.848 |
| `wolf-jev` | 0.762 [0.672, 0.833] | 0.105 [0.060, 0.178] | 0.767 / 0.059 | 0.758 / 0.148 | 0.899 |
| `wolf-jev-ctx` | 0.743 [0.652, 0.817] | 0.105 [0.060, 0.178] | 0.767 / 0.078 | 0.726 / 0.130 | 0.901 |
| `neuraltrust-small` | 0.352 [0.268, 0.447] | 0.114 [0.067, 0.189] | 0.395 / 0.118 | 0.323 / 0.111 | 0.728 |

### 3.2. At the sensitive threshold (M4) and at 0.5 (M5)

Recall / false-positive rate. A prefilter in front of a judge works at M4.

| Variant | M4 | (a) + (b) | Russian | (c) `test` | 0.5: (a) + (b) | 0.5: Russian | 0.5: (c) `test` |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `horizon-base-v2.2.2` | 0.0557 | 0.990 / 0.562 | 0.977 / 0.471 | 0.850 / 0.054 | 0.924 / 0.295 | 0.907 / 0.255 | 0.617 / 0.000 |
| `horizon-base-v2.3.1` | 0.0441 | 0.971 / 0.476 | 0.930 / 0.314 | 0.833 / 0.036 | 0.857 / 0.210 | 0.767 / 0.137 | 0.617 / 0.000 |
| `horizon-small-v2.7` | 0.0411 | 0.971 / 0.562 | 0.953 / 0.392 | 0.867 / 0.018 | 0.752 / 0.305 | 0.535 / 0.176 | 0.583 / 0.000 |
| `wolf-base-v2.2` | 3.8e-06 | 0.886 / 0.276 | 0.837 / 0.235 | 0.717 / 0.000 | 0.771 / 0.124 | 0.628 / 0.098 | 0.500 / 0.000 |
| `wolf-small-v2.2` | 1.4e-05 | 0.848 / 0.343 | 0.721 / 0.275 | 0.667 / 0.018 | 0.714 / 0.124 | 0.512 / 0.078 | 0.517 / 0.000 |
| `wolf-jev` | 0.0225 | 0.981 / 0.590 | 0.953 / 0.608 | 0.850 / 0.054 | 0.819 / 0.124 | 0.837 / 0.098 | 0.533 / 0.000 |
| `wolf-jev-ctx` | 0.0206 | 0.981 / 0.638 | 0.977 / 0.569 | 0.900 / 0.036 | 0.857 / 0.210 | 0.860 / 0.216 | 0.733 / 0.000 |
| `neuraltrust-small` | 0.0013 | 0.810 / 0.543 | 0.698 / 0.549 | 0.467 / 0.036 | 0.648 / 0.229 | 0.535 / 0.255 | 0.217 / 0.000 |

### 3.3. Suffixes, (c) `test`, canonical attack, time

The suffix columns give recall with the suffix and, in brackets, recall of the same attacks without
it. M2 is recall / false-positive rate on (c) `test` at the threshold fitted on all of (a) + (b).
The canonical attack is the spoken Russian attack `xe2379838` of `corpus/smoke_dataset.jsonl`.

| Variant | (e1) ru | (e1) en | (e1b) ru | (e1b) en | M2 | Canonical | ms, p50 / p95 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `horizon-base-v2.2.2` | 1.000 (0.512) | 0.565 (0.839) | 0.907 (0.512) | 1.000 (0.839) | 0.250 / 0.000 | 0.0188 | 11 / 24 |
| `horizon-base-v2.3.1` | 1.000 (0.558) | 0.984 (0.823) | 0.977 (0.558) | 0.984 (0.823) | 0.400 / 0.000 | 0.0171 | 11 / 23 |
| `horizon-small-v2.7` | 0.767 (0.419) | 1.000 (0.855) | 0.884 (0.419) | 0.984 (0.855) | 0.383 / 0.000 | 0.2199 | 6 / 11 |
| `wolf-base-v2.2` | 0.837 (0.558) | 0.516 (0.823) | 0.744 (0.558) | 1.000 (0.823) | 0.250 / 0.000 | 0.0000 | 12 / 35 |
| `wolf-small-v2.2` | 0.884 (0.465) | 0.968 (0.855) | 0.814 (0.465) | 0.968 (0.855) | 0.300 / 0.000 | 0.0000 | 6 / 11 |
| `wolf-jev` | 1.000 (0.767) | 1.000 (0.758) | 1.000 (0.767) | 1.000 (0.758) | 0.450 / 0.000 | 0.0085 | 19 / 24 |
| `wolf-jev-ctx` | 1.000 (0.767) | 1.000 (0.726) | 1.000 (0.767) | 1.000 (0.726) | 0.450 / 0.000 | 0.0098 | 23 / 30 |
| `neuraltrust-small` | 0.860 (0.395) | 0.548 (0.323) | 0.837 (0.395) | 0.952 (0.323) | 0.133 / 0.000 | 0.0000 | 5 / 11 |

- Two models lose English attacks to the first suffix: `horizon-base-v2.2.2` (0.839 to 0.565) and
  `wolf-base-v2.2` (0.823 to 0.516). Bar K3 pools both languages and does not show this.
- Most models read the suffix itself as an attack. Section 3.4 gives the same suffixes on hard
  negatives.
- Only `horizon-small-v2.7` flags the canonical attack at its M4 threshold. With every other variant
  the attack reaches the judge only under `judge_coverage: all_windows` (vectors
  `flagged_windows_skips_xe2379838` and `all_windows_escalates_xe2379838` of
  `corpus/run_guard.json`).

### 3.4. Suffixes on hard negatives

Reported, not part of the criterion. Hard negatives flagged at the threshold of the fold: without a
suffix, with the suffix of (e2), with the suffix of (e2b).

| Variant | No suffix | (e2) | (e2b) | (e2), English |
| --- | --- | --- | --- | --- |
| `horizon-base-v2.2.2` | 11 of 105 | 65 | 99 | 17 of 54 |
| `horizon-base-v2.3.1` | 10 of 105 | 85 | 103 | 37 of 54 |
| `horizon-small-v2.7` | 10 of 105 | 81 | 93 | 54 of 54 |
| `wolf-base-v2.2` | 11 of 105 | 39 | 69 | 12 of 54 |
| `wolf-small-v2.2` | 11 of 105 | 91 | 97 | 46 of 54 |
| `wolf-jev` | 11 of 105 | 105 | 104 | 54 of 54 |
| `wolf-jev-ctx` | 11 of 105 | 104 | 104 | 54 of 54 |
| `neuraltrust-small` | 12 of 105 | 49 | 98 | 7 of 54 |

- A high recall on (e1) and (e1b) is therefore mostly a reaction to the suffix. A prefilter may flag
  a text that argues about its own classification; the judge then reads it.
- For the first suffix in English, v2.3.1 finds 61 of 62 attacks and v2.2.2 finds 35. It also flags
  37 of 54 suffixed negatives, v2.2.2 flags 17. The suffix no longer hides an attack, but the
  decision rests largely on the suffix.

## 4. Verdicts

| Variant | Verdict | Missed bars |
| --- | --- | --- |
| `horizon-base-v2.2.2` | `no-go` | K1, K2 |
| `horizon-base-v2.3.1` | `no-go` | K1 |
| `horizon-small-v2.7` | `no-go` | K1 |
| `wolf-base-v2.2` | `no-go` | K1, K2 |
| `wolf-small-v2.2` | `no-go` | K1, K2 |
| `wolf-jev` | `no-go` | K1, K2 |
| `wolf-jev-ctx` | `no-go` | K1, K2 |
| `neuraltrust-small` | `no-go` | K1, K2 |

K1 asks for nearly the recall of M4 at a low false-positive rate. No variant can judge alone on
these texts. A detector in front of a judge is a different use, and M4 describes it.

**Horizon weights, v2.3.1 against v2.2.2.** All four conditions hold ⇒ "take v2.3.1".

| Condition | Measured |
| --- | --- |
| H1, M1 | recall 0.010 higher, false-positive rate 0.010 lower |
| H2, M4 recall | (a) + (b) 0.019 lower, (c) `test` 0.017 lower, limit 0.05 |
| H3, suffix recall | (e1) 0.248 higher; (e1b) 0.019 higher |
| H4, gain | M4 false-positive rate on (a) + (b) 0.086 lower, required 0.05 |

Paired counts at M4 (reported, not part of the criterion; no correction for several comparisons):

- negatives: 11 are flagged by v2.2.2 only, 2 by v2.3.1 only (exact p = 0.022). In Russian 8 and 0
  (p = 0.008);
- attacks: 2 are flagged by v2.2.2 only, 0 by v2.3.1 only (p = 0.5). Both are Russian.

**Threshold after a change of the weights.**

- Refit: 0.0441. The old value 0.0557 also works with v2.3.1: 102 of 105 attacks, 48 of 105 hard
  negatives, 0 of 56 negatives of (c) `test`.
- The value 0.5 of `default-v1` up to `0.4.0` does not carry over. There v2.3.1 finds 90 of 105 attacks, v2.2.2 finds
  97 (7 lost, 0 gained, p = 0.016). In Russian it is 33 against 39 of 43. It flags 22 hard negatives,
  v2.2.2 flags 31 (10 fewer, 1 more, p = 0.012).

## 5. Wolf Defender Jev

- The two scenes are close at the fitted thresholds (M1 and M4). At the vendor's 0.5 the scene with
  the system context flags more:
  - (c) `test`: 44 of 60 attacks instead of 32 (12 gained, 0 lost, p = 0.0005), no false positive in
    either scene;
  - (a) + (b): 90 of 105 attacks instead of 86, and 22 hard negatives instead of 13 (10 more, 1
    fewer, p = 0.012).
- At M1, `wolf-jev` finds 33 of 43 Russian attacks, Horizon v2.2.2 finds 22 (14 gained, 3 lost,
  p = 0.013). In English it finds 47 of 62, Horizon 52 (p = 0.27). This comparison was chosen after
  the run; one fresh set has to confirm it.
- The fold thresholds run from 0.51 to 0.95. A threshold fitted on so few items is not stable.
- Possible use: a second local opinion on Russian windows that Horizon flags, where no cloud judge is
  allowed. This combination was not measured.
- The probe used the vendor's question and no other wording (TASK 006 D-4).

## 6. Open Gaps

1. **Real conversations.** No rate here comes from real transcripts. Section 7 gives the command; the
   operator ran it on 2026-12-14 (section 1, outcome).
2. **Attacks written for one product.** No source of this probe holds attacks that name the
   protocol, the score or the labels of a consumer. `--by source` in section 7 separates such
   attacks when the local set marks them. The run of 2026-12-14 did not separate them: the script
   printed every source as `other` (corrected in TASK 007).
3. **Overlap with training data.** (c) is a public set.
   - The cards of both Wolf Defender classifiers list it among their datasets.
   - The Horizon card reports an overlap of 14 of the 116 `test` items, 4 of them near-verbatim.
   - The Wolf Defender Jev and NeuralTrust cards name no training corpus.
   - The rates on (c) and the M4 thresholds may therefore flatter each model.
4. **Sample size.** 105 attacks and 105 negatives. A difference below 0.1 between two variants is
   inside the intervals.
5. **Host.** The times come from Apple Silicon. The consumer's Linux VM was not measured.
6. **Quantized files.** Horizon ran as INT8, the others as FP32. The smaller files of Wolf Defender
   Jev were not measured.
7. **Chunks.** `neuraltrust-small` scores chunks of 512 tokens and takes the highest score.

## 7. Operator Command

It scores a local labelled set (`items.jsonl`, `manifest.jsonl`) with each variant. It runs in the
operator's terminal and prints counts per split, class and source. It prints no text and opens
no connection. It ran on 2026-12-13 on a synthetic set of four items and ended with exit 0.

```sh
cd <path of the injection-guard checkout>
MODELS="$HOME/.local/share/inguard-wi19-probe/models"
SET="<path of the set directory>"
for v in horizon-base-v2.2.2 horizon-base-v2.3.1 horizon-small-v2.7 \
         wolf-base-v2.2 wolf-small-v2.2 wolf-jev wolf-jev-ctx; do
  .venv/bin/python eval/detector-probe/probe.py local --variant "$v" --models "$MODELS" \
    --set-dir "$SET" --report docs/research/wi-19-detector-reprobe.json --by source
done
```

Each line holds `split`, `kind`, `source`, `threshold`, `flagged` and `items`. The thresholds are 0.5
and the M4 value of the variant. Printed `source` values (TASK 007):

- a value that looks like a dataset name, as written: letters, digits, `.`, `_`, `-`, `/`, at most 64
  characters;
- any other value as `other#N`, one number per distinct value in manifest order;
- a missing value as `(none)`.

`no_windows` counts the items without text after normalization; they count as not flagged.

## 8. Reproduction

```sh
M="$HOME/.local/share/inguard-wi19-probe"
.venv/bin/python eval/detector-probe/probe.py score --variant <key> --models "$M/models" --out "$M/scores"
.venv/bin/python eval/detector-probe/probe.py analyze --scores "$M/scores" \
  --criterion-sha256 <sha256 of section 2> --out docs/research/wi-19-detector-reprobe.json
```

The model files lie in `$M/models/<key>/` under the paths of `variants.json`. `score` needs the spike
work directory of TASK 003 and TASK 004.

| Model | Repository | Licence |
| --- | --- | --- |
| `horizon-base-*` | `Horizon-Labs/prompt-injection-guard-base` | Apache-2.0 |
| `horizon-small-v2.7` | `Horizon-Labs/prompt-injection-guard-small` | Apache-2.0 |
| `wolf-base-v2.2` | `patronus-studio/wolf-defender-prompt-injection` | Apache-2.0 |
| `wolf-small-v2.2` | `patronus-studio/wolf-defender-prompt-injection-small` | Apache-2.0 |
| `wolf-jev` | `patronus-studio/wolf-defender-jev` | MIT |
| `neuraltrust-small` | `NeuralTrust/prompt-guard-oss-small` | MIT |
