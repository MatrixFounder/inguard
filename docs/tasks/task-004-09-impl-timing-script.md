# Task 004-09: `timing.py` — Warm-up, One Window per Call, Loopback Check

## Use Case Connection

- UC-3: Operator measures latency and cost per window on the local host (steps 4 and 5,
  alternatives A1 and A3).
- RTM: R-06, R-09.
- Acceptance criteria: AC-6.2 (the Horizon timing script), AC-9.5, AC-2.7 (AT-4, AT-7).

<!-- contract:goal -->

## Task Goal

Replace the `timing.py` stub with the Horizon timing script of AD-18 rule 8: one warm-up call,
then one window per call in sequence, a client round trip per window, a loopback-only URL.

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

<!-- contract:changes -->

## Changes Description

### Changes in Existing Files

#### File: `eval/decision-spike/timing.py`

- `main` checks `_spike.is_loopback_http_url(args.sidecar_url)` right after parsing and calls
  `p.error` (exit 2) on a non-loopback URL, before any import of `inguard` and any connection.
- `--source` accepts `a` and `b` only, so (d) is unreachable.
- It reads `windows/<s>/wi18-<s>-*.jsonl` (`id`, `text`), sorted by name. No file → `files=0`,
  exit 1.
- It builds one `HttpDetector(url, MODEL, timeout_ms=120000,
  expected_model_sha256=_spike.HORIZON_MODEL_SHA256)` and one event loop for the run.
- Warm-up: one `run` call with the first window of the first file. It writes no row. A failed
  warm-up prints its error codes and stops with exit 1 before any file is written.
- Then one `run` call per window, in sequence, with no retry. `ms` is
  `(time.perf_counter() - t0) * 1000` around the call when a score comes back with no error;
  otherwise `null`.
- Output per dataset: `timing/horizon-<dataset>.jsonl`, rows `{"id": <window id>, "ms": ...}` in
  window order, one row per window id. Files are closed before `main` returns.
- Prints through `DPrint` only (AD-18 rule 12), so every line matches `LINE_RE`:
  - per dataset, in file name order: `timed=<windows with a number>` and
    `timing_sha256=<file sha256>`;
  - the library error codes through `DPrint.error_code`;
  - at the end `files` and `windows`.
  - It prints no `dataset=` line; the file name order names the dataset.
- Exit 1 when any window has `ms` null.

#### File: `python/tests/test_decision_spike.py`

- The tests below, red first. AT-4 and every test that passes a non-loopback URL run in-process
  under `net_guard` (PLAN rule 12). Subprocess tests pass loopback URLs only.

#### Files: `eval/.AGENTS.md`, `python/tests/.AGENTS.md`

- The `timing.py` entry: flags, warm-up, rows, prints, exit codes.

### Component Integration

Task 004-10 reads `timing/` and pairs it with the R-06 records. X runs the script on real data
in Task 004-15, while no playground run is active.

## Execution Sequence

1. **Red commit.** D runs the tests below once without markers (PLAN rule 2).
   - A failing test gets
     `@pytest.mark.xfail(strict=True, reason="EXPECTED_FAIL_REASON: stub of Task 004-03")`.
   - AT-4 is two test functions. `--source d` already exits 2 on the stub, so that function is
     a pin test without a marker. The URL function fails on the stub and carries the marker.
   - Commit message: `test(task-004-09): AT-4, AT-7 and timing tests (red: strict xfail)`.
2. **Green commit.** The script, the markers removed, both `.AGENTS.md` files. TC-STUB-02 of
   Task 004-03 retires in it (PLAN rule 3). Commit message:
   `feat(task-004-09): Horizon timing script`.
3. The key search of PLAN rule 13, then the local regression of PLAN rule 5.
4. The PLAN checkbox and `status: done`, then `plan_gantt.py --write` (PLAN rule 14).

<!-- contract:tests -->

## Test Cases

### End-to-end Tests

1. **AT-7** — `timing.py` on a synthetic file of three windows, one failing → the warm-up call
   writes no row, and `ms` is `null` for the failing window; fails when the warm-up row is
   written.
   - The fake sidecar (`_serve`) answers 500 for a window that holds `FAIL`. It sees four score
     calls.
   - Each row is `{id, ms}`, one row per window id: no duplicate id, three rows. Exit 1.
2. **TC-E2E-02 (prints):** two synthetic files, all windows answered → exit 0; fails when a
   `dataset=` line is printed.
   - Every printed line matches `LINE_RE`.
   - The `timing_sha256` lines equal the sha256 of the files in name order. `timed` equals the
     row count.

### Unit Tests

1. **AT-4** — two test functions, each under `net_guard`, each → exit 2 with no connection and
   no `timing/` directory; fails when the URL check is removed or moved after the detector is
   built:
   - `timing.main` with `--sidecar-url http://example.com` (marked);
   - `guarded_main` with `--source d` (pin test, no marker).
2. **TC-UNIT-02 (URL list):** each of `BAD_SIDECAR_URLS` → exit 2 under `net_guard`.
3. **TC-UNIT-03 (warm-up failure):** the fake answers 500 to every call → exit 1, no file
   written.
4. **TC-UNIT-04 (no retry):** a failing window gets one call, not two.

### Mutants (Local Rules 2 and 9, AC-9.5)

Each mutant touches the loopback check, so each runs under `net_guard`. The review records the
ids of the failing tests:

- URL check removed → AT-4, TC-UNIT-02;
- URL check after the detector is built → AT-4;
- `choices` widened to `_spike.SOURCES` → AT-4 (`--source d`);
- warm-up row written → AT-7;
- one retry on failure → TC-UNIT-04, AT-7.

### Regression Tests

- The steps of PLAN rule 5.

<!-- contract:acceptance -->

## Acceptance Criteria

- [x] AC-6.2: the script sends one warm-up call, then one window at a time in sequence, and
  writes the time and the window id to `timing/`.
- [x] AC-9.5: the URL-check mutants ran under `net_guard`; none reached the network.
- [x] AC-2.7: AT-4 and AT-7 pass and fail under their mutants.
- [x] Each mutant fails at least one test; the review lists the test ids.
- [x] Full regression passes; both `.AGENTS.md` files describe the script.

## Hand-back Evidence

- The red run (strict `xfail` count), the pin test without a marker, and the green run.
- The mutant table with the failing test ids, and the empty `net_guard` call list of each.

## Notes

`[LOGIC IMPLEMENTATION]`, tests first.

- Reading: one warm-up call per invocation. Task 004-15 runs `--source a` and `--source b`, so
  each sends one. TASK AC-6.2 names one warm-up before the 223 windows (PLAN rule 16).
- Reading: a failed warm-up stops the run before any file (UC-3 A3: the sidecar is unavailable).
