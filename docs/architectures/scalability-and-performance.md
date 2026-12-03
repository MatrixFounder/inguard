# 8. Scalability and Performance

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

## 8.1. Scaling Strategy

- **Library tier:** Pure stateless functions scale horizontally with the consumer process. Zero
  shared mutable state across concurrent `runGuard` calls.
- **Sidecar tier:** Stateless HTTP service (`POST /v1/tokenize`, `POST /v1/score`). Scales
  horizontally via multiple container replicas, each pinned to explicit `--cpus` and `mem_limit`
  with `asyncio.Semaphore(INGUARD_MAX_CONCURRENCY)` (`1` per replica).

## 8.2. Caching

- **Compiled rule packs and regex safety:** `loadRulePack` compiles portable regexes once into an
  immutable `RulePack`; `_redos.checkRegexSafety` memoizes validated patterns in a bounded cache.
- **Compiled JSON Schema validators:** `ajv/dist/2020` and `jsonschema` validators compile
  `schemas/*.schema.json` once at module load.
- **Policy digest cache:** `loadPolicy` computes `policy_sha256 = sha256(jcs(policyDoc))` once
  inside an immutable policy handle; callers passing an unfrozen plain dict/object compute fresh.
- **Compiled tool policies:** Python `tool_policy.check` keeps a bounded LRU of compiled policies
  keyed by `sha256(jcs(snapshot))`, at most `TOOL_POLICY_CACHE_MAX_ENTRIES = 64` entries (AD-8,
  rule C-14). Only successful compiles are stored. TS `check` compiles on every call, because
  its compile costs less than the per-call digest (`compileUserSchema` already caches the `ajv`
  schema compile).
- **Prepared document:** one normalized document per `runGuard` call serves every `verifySpan`
  (rule C-14). Nothing persists across calls.
- **Sidecar model session:** ONNX `InferenceSession` (`CPUExecutionProvider`, `intra_op_num_threads`
  matching CPU quota) and Rust `Tokenizer` load once at startup.

## 8.3. Performance Telemetry

Per decision D-10, v1 sets no hard numeric latency/RSS gate. CI measures and reports:

- detector-free `inguard` library overhead (`normalize` + `rules` + `verifySpan` + `decide`) on
  the golden corpus;
- per-window sidecar latency (`latencies_ms`) on the synthetic ONNX test fixture;
- before and after timings of the TASK 002 performance work (policy cache including the per-call
  digest cost, prepared document, automaton) in the pull request; no latency gate is added;
- optional real-mirror benchmark (`W in {512, 1024}`, 1 thread) when `INGUARD_REAL_MIRROR_DIR` is
  configured.

