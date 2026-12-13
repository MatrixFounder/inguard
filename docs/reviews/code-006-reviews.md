# Code Reviews: TASK 006 (`horizon-tokenizer-pin-and-reprobe`)

## Round 1, 2026-12-13

- **Reviewer:** `code-reviewer` subagent. **Scope:** the uncommitted tree on `97817e3`: the probe
  (`eval/detector-probe/`), its tests, the report, the digest change and the documents.
- **Verdict:** changes needed. 0 BLOCKER, 2 MAJOR, 8 MINOR.
- **Recomputed by the reviewer** with a script that imports neither `probe.py` nor `analyze.py`:
  every threshold, rate, interval, AUC and percentile of `docs/research/wi-19-detector-reprobe.json`,
  the anchor, H1 to H4 and the paired counts. All match.

| Finding | Content | Fix |
| --- | --- | --- |
| MAJOR-1 | `analyze` and the anchor had no test; 36 mutants that change a result survived | tests below; `.AGENTS.md` names them |
| MAJOR-2 | the report called the two `wolf-jev` scenes equal; at 0.5 they differ | report section 5, paired counts in the JSON |
| MINOR-1 | the headline named no threshold | report section 1 |
| MINOR-2 | the suffixed negatives (e2) and (e2b) were scored and not reported | `suffixed_negatives`, report section 3.4 |
| MINOR-3 | the window list summed to 1082, not to 1305 | report section 2 |
| MINOR-4 | the NeuralTrust claim was false against `horizon-small-v2.7` | "than Horizon base" |
| MINOR-5 | `data-model.md` named `default-v1` `1.1.0` | `1.1.1` |
| MINOR-6 | the failed start was stated without the `unpinned` case | CHANGELOG, SEC-20, README |
| MINOR-7 | `local` counted an item without text as not flagged, and a repeated id replaced the first one | `no_windows`; a repeated id stops the run |
| MINOR-8 | the criterion file was not committed | commit `b2c51d0` |

The orchestrator recomputed the numbers of MAJOR-2 and MINOR-2 with the changed `analyze` mode. They
equal the reviewer's. No earlier value of the JSON changed.

## Mutants after the fix

Run on 2026-12-13 on a copy of the tree with `python/tests/test_detector_probe.py -x`. The table
gives the first failing test of each mutant. The unchanged copy passes (72 tests).

| Text in `probe.py` | Mutant | First failing test |
| --- | --- | --- |
| `"met": worst <= ANCHOR_LIMIT` | `"met": True` | `test_e2e_analyze_anchor_limit[0.0011-False]` |
| `worst = max(` | `worst = min(` | `test_e2e_analyze_anchor_limit[0.0009-True]` |
| `if set(stored) != set(scores):` | `if False:` | `test_e2e_analyze_stops_when_a_stored_window_is_missing` |
| `ANCHOR_LIMIT = 0.001` | `ANCHOR_LIMIT = 0.1` | `test_e2e_analyze_anchor_limit[0.0009-True]` |
| `weights_verdict(rows[ANCHOR], rows[NEW_WEIGHTS])` | `weights_verdict(rows[NEW_WEIGHTS], rows[ANCHOR])` | `test_e2e_analyze_report_and_printed_lines` |
| `paired(labels, folds, tops[ANCHOR], rows[ANCHOR], tops[name], rows[name])` | `paired(labels, folds, tops[name], rows[name], tops[ANCHOR], rows[ANCHOR])` | `test_e2e_analyze_report_and_printed_lines` |
| `i.id.startswith("c-train-")` | `i.id.startswith("c-test-")` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `test = [i for i in c if i.id.startswith("c-test-")]` | `test = [i for i in c if i.id.startswith("c-train-")]` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `_spike.FPR_CEILING)` | `0.10)` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `"c_test": _at(test, sensitive)["all"]` | `"c_test": _at(test, final)["all"]` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `"ab": rows(_at(ab, sensitive))` | `"ab": rows(_at(ab, final))` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `**_at(test, final)["all"]` | `**_at(test, sensitive)["all"]` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `analyze.oof_rates(ab, folds, cross["folds"], "and")` | `analyze.insample_rates(ab, cross["final"], "and")` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `analyze.origin_rates(of(phrasing)` | `analyze.origin_rates(of("e1")` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `analyze.percentile(times, 0.95)` | `analyze.percentile(times, 0.5)` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `analyze.roc_auc(top(ab, "pos"), top(ab, "neg"))` | `analyze.roc_auc(top(ab, "neg"), top(ab, "pos"))` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `K2_FPR, K2_C_FPR, K3_DROP, K4_MS = 0.9405, 0.10, 0.05, 0.10` | `K2_FPR, K2_C_FPR, K3_DROP, K4_MS = 0.9405, 0.06, 0.05, 0.10` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |
| `K3_DROP, K4_MS = 0.9405, 0.10, 0.05, 0.10` | `K3_DROP, K4_MS = 0.9405, 0.10, 0.05, 0.06` | `test_unit_04_detector_verdict[over7-go-missed7]` |
| `H4_GAIN = 0.02,` | `H4_GAIN = 0.0,` | `test_unit_04_weights_verdict[over9-True-missed9]` |
| `H4_GAIN = 0.02, 0.05, 0.05` | `H4_GAIN = 0.02, 0.0, 0.05` | `test_unit_04_weights_verdict[over10-True-missed10]` |
| `H4_GAIN = 0.02, 0.05, 0.05` | `H4_GAIN = 0.02, 0.05, 0.0` | `test_unit_04_weights_verdict[over10-True-missed10]` |
| `max(drop("m3", "e1", "suffixed"), drop("m3", "e1b", "suffixed"))` | `drop("m3", "e1b", "suffixed")` | `test_unit_04_weights_verdict[over8-False-missed8]` |
| `gap < _half(r)` | `gap < 2 * _half(r)` | `test_unit_04_detector_verdict[over8-no-go-missed8]` |
| `"score": value, "ms"` | `"score": 0.0, "ms"` | `test_unit_05_score_writes_rows_and_prints_no_text` |
| `normalize(row["text"], NormalizeOptions(format_chars=True, nfkc=True)).text)]` | `row["text"])]` | `test_unit_05_canonical_window_is_the_normalized_corpus_row` |
| `OVERLAP_TOKENS = 128` | `OVERLAP_TOKENS = 0` | `test_unit_02_default_overlap_is_the_policy_value` |
| `not path.is_relative_to(base) or` | (removed) | `test_unit_01_listed_file_outside_the_model_directory_is_refused` |
| `re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", group)` | `re.match(r"[a-z0-9][a-z0-9_-]{0,31}", group)` | `test_unit_05_local_group_name_is_matched_in_full` |
| `sum(s >= threshold for s in values)` | `sum(s > threshold for s in values)` | `test_unit_05_local_takes_the_highest_window_and_counts_a_score_at_the_threshold` |
| `append(max((model.score(t)` | `append(min((model.score(t)` | `test_unit_05_local_takes_the_highest_window_and_counts_a_score_at_the_threshold` |
| `Unit(i=i, text=normalize(t, norm).text)` | `Unit(i=i, text=t)` | `test_unit_05_local_takes_the_highest_window_and_counts_a_score_at_the_threshold` |
| `if units:` | `if False:` | `test_unit_05_local_refuses_an_inconsistent_set[orphan]` |
| `if row["id"] in units:` | `if False:` | `test_unit_05_local_refuses_an_inconsistent_set[duplicate]` |
| `_line(("variant", name), ("verdict"` | `_line(("variant", name + next(iter(labels))), ("verdict"` | `test_e2e_analyze_report_and_printed_lines` |
| `s[i] >= VENDOR_THRESHOLD` | `s[i] >= 0.3` | `test_unit_04_paired_counts_and_exact_p` |
| `suffixed(p, "fpr")` | `suffixed(p, "recall")` | `test_unit_04_metrics_equal_a_brute_force_reading[1]` |

Three mutants change `variants.json`:

- the two `options` swapped, and the v2.2.2 revision set to `678a931…`: each fails
  `test_unit_01_shipped_variants_file`;
- one changed digit in the digest of `horizon-small-v2.7`: no test fails. `verify_files` refuses the
  file at run time (`test_unit_01_changed_file_stops_before_a_session`).

Two mutants of the reviewer are equivalent at these sample
sizes: `K1_RECALL` 0.935 and `K2_C_FPR` 0.04.
