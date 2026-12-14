# 3. System Architecture

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

## 3.1. Architectural Style

`inguard` uses a **stateless dual-runtime library plus isolated inference sidecar** style inside a
single monorepo.

**Justification:**

- Consumer pipelines run in both Node (`whip-insight` `skills-executor`) and Python (evals,
  scripts, sidecar). Shared JSON Schemas and one golden corpus enforce identical decisions.
- ONNX weights (`model_quantized.onnx`, 611 MiB) exceed consumer worker memory limits, and JS
  tokenization diverges from Rust on consecutive spaces. Running inference and exact tokenization
  in a Python container isolates memory and preserves probe-baseline tokenization.
- Stateless pure functions require zero database drivers, zero credential storage, and scale
  horizontally behind any caller.

## 3.2. Directory Structure

Root `package.json` and root `pyproject.toml` allow direct installation from git tags
(`npm install git+...#v1.0.0`, `pip install git+...#v1.0.0`) and local tarballs/wheels (D-2).

```text
injection-guard/
  package.json                 # npm "inguard" 0.5.0: files=[dist,!dist/**/*.map,schemas,!schemas/archive,assets], prepare=build
  pyproject.toml               # hatchling 0.5.0: packages=[python/inguard], force-include
  CHANGELOG.md                 # 0.5.0, 0.4.0, 0.3.0 and 0.2.0 sections: breaking changes with the consumer action
  .trivyignore.yaml            # trivy suppressions, each with a `statement` (reason)
  tsconfig.base.json           # strict TS compiler defaults
  tsconfig.esm.json            # module=ES2022 -> dist/esm/ (+ package.json + _pkgRootShim.js)
  tsconfig.cjs.json            # module=CommonJS -> dist/cjs/ (+ package.json + _pkgRootShim.js)
  schemas/                     # Draft 2020-12 JSON Schemas (snake_case wire JSON)
    policy.schema.json
    finding.schema.json
    decision.schema.json       # inguard.decision/2
    audit.schema.json          # inguard.audit/2
    tool-policy.schema.json
    judge-response.schema.json
    sidecar-score.schema.json  # $defs/score_*, $defs/tokenize_*
    rules.schema.json          # inguard.rules/1 (rule packs)
    doc.schema.json            # inguard.doc/1 (Doc, Unit)
    archive/                   # decision.schema.json, audit.schema.json: the /1 files, repository only
  assets/                      # Shared immutable data assets
    templates/                 # RU/EN L0 fence templates + templates.sha256
    rules/                     # ru-core.yaml, en-core.yaml
    policies/                  # default-v1.yaml (mark/mark/audit/pass, no stop; rubric wi63-v2)
    rubrics/                   # wi63-v1.{ru,en}.txt (kept), wi63-v2.{ru,en}.txt + rubrics.sha256
    unicode/                   # divergent-codepoints.json (Unicode-version parity list)
    html/                      # entities.json (HTML5 character references for `checkOutput`)
  corpus/                      # Shared golden test vectors run by TS and Python
    canonical_hash.json        # RFC 8785 floats, control escapes, Cyrillic, astral keys
    normalize.json             # Cc/Cf/Zl/Zp, VS, U+E0041, ß, İ, ﬁ offsets
    fence.json
    secrets.json               # 19 kinds, overlaps, URL/base64/base64url, _is_masked, RU
    rules.json                 # + gap, diacritic, and mark evasion vectors (rule C-15)
    span.json                  # 1-unit, 2-unit, split giant unit, outside_window
    output.json
    tool_policy.json           # deny_fields, deny_if, globs, Rule of Two, strict bool
    run_guard.json             # precedence, A5 retry, A6 overrides, policy_missing, audit,
                               # detector_error, max_units 1/2/3 rubric text
    detector_urls.json         # URL -> allowed|rejected, --host -> loopback|non-loopback
    detector_options.json      # construction-check vectors of the detector options (rule C-11)
    schemas.json               # {schema, document, valid} vectors for the nine runtime schemas
    yaml_directives.json       # directive reject/accept vectors for policies and rule packs
    redos.json                 # checkRegexSafety accept/reject vectors (AD-13, AD-14; 177 after TASK 003)
    smoke_dataset.jsonl        # byte-identical copy of reference/probe/dataset.jsonl
  ts/
    src/                       # _canonical, _ids, _loopback, _redos, _yaml_gate, core,
                               # normalize, rules, secrets, fence, detectors, span, output,
                               # tool_policy, eval-kit
    scripts/                   # emit-pkg-markers.mjs (package.json + _pkgRootShim shims),
                               # run-tests.mjs, unicode-divergence.mjs
    test/                      # node --test unit + golden corpus parity suites
  python/
    inguard/                   # _canonical, _ids, _loopback, _redos, _resources, _unicode_sets,
                               # _yaml_gate, core, normalize, rules, secrets, fence, detectors,
                               # span, output, tool_policy, eval_kit, sidecar
    tests/                     # pytest unit, parity, synthetic ONNX, opt-in mirror
      synthetic/               # fixture builders (renamed from `fixtures`, AD-10): WordPiece + BPE
  eval/                        # offline promptfoo 0.126.0 config, provider, baseline.json,
                               # stop-eval-policy.yaml, deny-proxy.mjs (loopback deny proxy),
                               # pf-sandbox.sh (gate 7 sandbox script, no `eval` in workflows)
    decision-spike/            # WI-18 spike harness, maintainer-run (AD-15, AD-18): _spike.py,
                               # export.py, horizon.py, run.py, analyze.py, timing.py;
                               # not in any package or CI job
    detector-probe/            # WI-19 probe of local detectors, maintainer-run (TASK 006): probe.py,
                               # variants.json; not in any package or CI job
  scripts/                     # run-parity.mjs, parity-env.mjs, smoke-install-ts.sh,
                               # smoke-install-py.sh, check_wheel_metadata.py,
                               # requirements-pip.lock, install-trivy.sh, install-cosign.sh,
                               # redos_sweep.py + redos-verdicts.mjs (AD-14 evidence tool)
  docs/research/               # wi-18-decision-model-spike.{md,json}, wi-18-composite-and-or.{md,json},
                               # wi-18-composite-folds.json, wi-19-detector-reprobe.{md,json}:
                               # aggregate results and the fold table only
  ci/
    locks/                     # hash-locked CI closures (AD-11): dev-cp312, dev-cp314,
                               # core-cp312, core-cp314, pip-audit, checkov
    tools.sha256               # committed digests: trivy tarball + checksums, cosign binaries
  docker/
    sidecar.Dockerfile         # python:3.12-slim non-root image for inguard.sidecar
    test-sidecar-container.sh  # offline container smoke (--network=none, --read-only)
    generate-locks.py          # emits docker/requirements-*.lock and ci/locks/*.lock
    requirements-sidecar.lock, requirements-build.lock
  .github/workflows/
    ci.yml                     # build, parity, dual rule lint, sidecar, offline promptfoo,
                               # IaC scan, arm64 container, SBOM
  README.md                    # consumer install, JudgeTransport, sidecar flags
```

## 3.3. System Components

### System Component: TypeScript Package (`inguard`, npm)

- **Type:** Library package (ESM + CJS dual build).
- **Purpose:** Provide all 10 functional packages to `Node >= 22` consumers.
- **Implemented Functions:** All functions of `core`, `normalize`, `rules`, `secrets`, `fence`,
  `detectors`, `span`, `output`, `tool_policy`, `eval-kit`.
- **Technologies:** TypeScript `7.0.2`, `ajv` `8.20.0` (`ajv/dist/2020`), `yaml` `2.9.1`, Node
  built-ins (`crypto`, `fetch`, `test`).
- **Build and packaging:** `npm run build` runs `tsc -p tsconfig.esm.json` (`"module": "ES2022"`),
  `tsc -p tsconfig.cjs.json` (`"module": "CommonJS"`), and `emit-pkg-markers.mjs`. The script emits
  `dist/esm/package.json` (`{"type":"module"}`), `dist/cjs/package.json` (`{"type":"commonjs"}`),
  and target-specific `dist/esm/_pkgRootShim.js` (`import.meta.url`) and
  `dist/cjs/_pkgRootShim.js` (`__dirname`) shims with shared `_pkgRootShim.d.ts` (avoiding
  `TS1343`). `package.json` lists
  `"files": ["dist", "!dist/**/*.map", "schemas", "!schemas/archive", "assets"]`, `"prepare": "npm run build"`, and subpath `exports`
  with `"types"` nested inside EACH `"import"` and `"require"` condition (avoiding `TS1479`). A
  small loader unwraps CJS/ESM default exports for `ajv/dist/2020`.
- **Interfaces:**
  - Inbound: ESM `import` and CJS `require` via subpath exports `inguard/<pkg>`.
  - Outbound: HTTP `POST /v1/tokenize` and `POST /v1/score` to `inguard.sidecar`; consumer
    callback `JudgeTransport`.
- **Dependencies:** `schemas/`, `assets/`, `ajv`, `yaml`.

### System Component: Python Package (`inguard`, wheel/sdist)

- **Type:** Library package (`Python >= 3.12`) with optional extra `inguard[sidecar]`.
- **Purpose:** Provide `snake_case` parity for all 10 functional packages (`inguard.eval_kit`) plus
  the sidecar module.
- **Implemented Functions:** All functions of all 10 packages plus `inguard.sidecar`.
- **Technologies:** Python `>= 3.12`, `hatchling` build backend, `jsonschema` `4.26.0`, `PyYAML`
  `6.0.4`, `httpx` `0.29.0`, `certifi >= 2026.10.18` (floor, AD-11).
- **Archive exclusion:** `schemas/archive/` stays out of all three artifacts. The wheel lists the
  runtime schema files one by one in `force-include` (hatch `exclude` does not apply to
  force-included paths, so the archive is left out by omission). The sdist uses
  `exclude = ["schemas/archive"]`. The npm tarball uses the `files` negation above. The isolated
  install smoke asserts absence in the pack listing, the installed package, the wheel and the
  sdist.
- **Wheel and sdist bundling:** `pyproject.toml` configures `[tool.hatch.build.targets.wheel]`
  with `packages = ["python/inguard"]` and `force-include` mapping each runtime `schemas/*.schema.json` file
  (not the directory) and root `assets/` into `inguard/_bundled/`, plus `[tool.hatch.build.targets.sdist]` `include = ["python/inguard",
  "schemas", "assets", "pyproject.toml"]`. `inguard._resources` reads via
  `importlib.resources.files("inguard") / "_bundled"` in installed wheels and falls back to repo
  root in editable installs.
- **Interfaces:**
  - Inbound: Python imports `inguard.<pkg>`; CLI `python -m inguard.sidecar`.
  - Outbound: async HTTP via `httpx` to sidecar; consumer async `JudgeTransport`.
- **Dependencies:** `schemas/`, `assets/`, `jsonschema`, `pyyaml`, `httpx`.

### System Component: Classifier Sidecar (`inguard.sidecar`)

- **Type:** Isolated HTTP microservice container.
- **Purpose:** Load a local ONNX classifier and Rust tokenizer with `sha256` verification, serve
  exact tokenization, and score windows within a dedicated memory cap.
- **Implemented Functions:** Startup `sha256` verification, `GET /healthz`, `POST /v1/tokenize`,
  `POST /v1/score`.
- **Technologies:** Python `>= 3.12`, `jsonschema` `4.26.0`, `onnxruntime` `1.32.0`, `tokenizers`
  `0.23.3`, `starlette` `1.10.0`, `uvicorn` `0.55.0`.
- **Interfaces:**
  - Inbound: HTTP `GET /healthz`, `POST /v1/tokenize`, `POST /v1/score`. A non-loopback `--host`
    requires `INGUARD_AUTH_TOKEN` of 32 or more characters, or the explicit opt-in (rule C-9).
    Port from `--port`, else `INGUARD_PORT`, else `8080`.
  - Outbound: Read-only filesystem mount `--model-dir` (zero network egress, `HF_HUB_OFFLINE=1`).
- **Dependencies:** `schemas/`, local model mirror mounted read-only.

### System Component: Offline Evaluation Harness (`eval/`)

- **Type:** CI-only evaluation runner.
- **Purpose:** Execute baseline regression checks, dual-runtime rule linting, Wilson metrics, and
  latency reporting with active network isolation.
- **Implemented Functions:** UC-6 regression pipeline.
- **Technologies:** `promptfoo` `0.126.0` (offline flags + network deny), `eval-kit` / `eval_kit`.
- **Interfaces:**
  - Inbound: CI workflow trigger.
  - Outbound: in-process calls to `inguard` TS and Python packages only.

### System Component: Decision-Model Spike Harness (`eval/decision-spike/`, TASK 003 and TASK 004)

- **Type:** maintainer-run research harness. No CI job runs it; no package ships it.
- **Purpose:** measure decision models as an L2 prefilter against the Horizon classifier on the
  five data sources of TASK 003 R-06 (AD-15). TASK 004 adds the AND and OR composites with
  held-out thresholds, a second suffix, and latency per window on the local host (AD-18).
- **Implemented Functions:**
  - `export.py` — builds the windows of sources (a) to (e) and the source key `f`. It fences them
    for the decision engines and writes playground datasets (`dataset.yaml` with inline `noul`
    questions, `items.jsonl`), one dataset per source, split and language. It writes the
    local-only engine registry of AC-6.9.
    The operator runs it for source (d); with `--source d` it prints counts, the whole-file sha256
    and exception class names only (AC-6.9). Source `f` (TASK 004) builds the datasets `e1b` and
    `e2b` with the second suffix and writes to `windows/f/` (AD-18, rule 6).
  - `horizon.py` — scores the same windows with a local `inguard.sidecar` and `HttpDetector`. Its
    score file holds item id, window index and score only.
  - `run.py` — drives the two playground processes over their loopback API and enforces the
    spend cap of AC-6.11. It prints no response body and no `run_error` text. The operator starts
    the local-only process; the orchestrator reads none of its output (AD-15). Since TASK 004 it
    takes `--runs-dir` once per runs directory, sums the tag `wi18-composite` over all of them,
    and holds the cap at 0.60 USD (AD-18, rule 11).
  - `analyze.py` — reads the run records and the Horizon score files, computes the AC-6.7 metrics,
    picks the AC-6.8 thresholds, and writes `docs/research/wi-18-decision-model-spike.json`. It
    opens no `items.jsonl` and no window file, and follows the `--source d` print rule. Two modes
    join it in TASK 004: the fold table (`--folds-out`) and the composite computation
    (`--composite`), which writes `docs/research/wi-18-composite-and-or.json` (AD-18, rules 1 to
    5, 8 to 10 and 12).
  - `timing.py` (TASK 004) — times one window per call through `HttpDetector` against the local
    sidecar for the 223 windows of (a) and (b), and writes `timing/horizon-<dataset>.jsonl` in the
    work directory. It refuses a non-loopback URL and any source other than `a` and `b` (AD-18,
    rule 8).
  - `_spike.py` — the shared helper of the five scripts, standard library only. It holds:
    - constants: ports, pins, budget and both run tags;
    - the work-directory layout (TASK 004 adds `timing`, `composite_data`, `registry_composite`);
    - the item id format, the file hash, the print rule and the guarded entry point.
- **Technologies:** Python standard library plus the project `.venv` (`inguard`, `tokenizers`,
  `onnxruntime`); decision-models-playground at commit `4f88868` with its own `.venv`.
- **Interfaces:**
  - Inbound: maintainer command line.
  - Outbound, cloud process: `POST /api/datasets/{name}/estimate` and `/run` on
    `127.0.0.1:8790`.
  - Outbound, local-only process: the same API on `127.0.0.1:8792`.
  - Outbound, R-06 start of the cloud process (TASK 004): the same API on `127.0.0.1:8790`, with
    its own data directory `composite-data/`.
  - Outbound, `timing.py`: the sidecar on `127.0.0.1:8093` through `HttpDetector`.
  - Outbound, network: the Hugging Face API (dataset `sha`, rows, the pinned Horizon files) during
    export only.
- **Dependencies:** `corpus/smoke_dataset.jsonl`, `corpus/rules.json`, the transcript sample of
  TASK D-16, a work directory outside both repositories (AD-15). TASK 004 also reads the stored
  scores and run records of TASK 003 (TASK 004 D-8) and the committed fold table.

### System Component: ReDoS Sweep Tool (`scripts/redos_sweep.py`, TASK 003)

- **Type:** maintainer and reviewer tool. No CI job runs it.
- **Purpose:** produce the hand-back evidence of TASK AC-4.4 to AC-4.8 for rule C-2.
- **Implemented Functions:**
  - a seeded pattern generator, at least 30,000 patterns per run;
  - Python verdicts of the work tree and of a base revision, the latter from
    `git archive <base> python/inguard` extracted into a temporary directory;
  - TS verdicts of the work tree through `scripts/redos-verdicts.mjs` over `dist/`. The option
    `--dist DIR` points it at the `dist/` of another build, such as a base-revision worktree;
  - the list of patterns that the base accepts and the work tree rejects, and the runtime diff;
  - a timing mode: one child process per probe, a kill timeout of 10 s, the AC-4.4 bar. Probes run
    one after another, never in parallel, because CPU contention distorts the ratio. V8 probes run
    with `--no-regexp-tier-up`, so both probes of a pair run in native code. Without the flag, V8
    interprets the first match of a subject under 1,000 characters.
  - an input generator for the timing mode, modelled on `buildPatternProbes` of
    `ts/src/rules/index.ts` (`lintRulePack`):
    - It parses the pattern and takes, for each repeat with an upper bound above 1, a **pump unit**:
      the shortest string of its body. Alternation branches give one unit each.
    - A **candidate** is an input built from one path through the pattern. It holds the shortest
      strings of the required elements as prefix and separators, a pump of `n` units for each open
      repeat (or for one repeat, or for one pair of repeats), and a failing suffix.
    - The failing suffix drops the last code point of the final required element and appends a
      line feed and a character that occurs nowhere in the pattern. A `.` or `[^...]` repeat does not
      cross the line feed, and `$` matches only at the end.
    - Further candidates repeat one unit of the pattern (a body, an alternation branch or a literal
      run), alone and in pairs, and a variant that doubles the open repeats inside a group unit.
    - The strongest candidate counts. A stage 1 probe at `n = 256` ranks the candidates (at most 24),
      and a second at `n = 128` re-ranks the best eight. The best four go to stage 2, which doubles `n` from 16 until the `2n` probe takes at least
      100 ms, and stops at the first candidate that meets the bar.
  - three outcomes per pattern: **meets** (some candidate meets the AC-4.4 bar), **miss** (a
    candidate reached the 100 ms floor and no candidate meets the bar), and **not measured**. A
    pattern is not measured when the `2n` probe of every candidate stays under 100 ms at the input
    cap of 65,536 code points. It is listed apart and never counted as a miss.
- **Interfaces:** command line; JSON lines on standard output.
- **Dependencies:** `python/inguard/_redos.py`, `dist/esm/_redos.js` (`npm run build` first).

### System Component: CI Supply-Chain Tooling (`ci/`, `scripts/`, `docker/`)

- **Type:** CI-only build and scan tooling (TASK 002 R-01, R-02).
- **Purpose:** Install every Python closure from hash-locked files, scan IaC, and publish SBOMs.
- **Implemented Functions:** `docker/generate-locks.py` (lock emitter), `scripts/install-trivy.sh`
  and `scripts/install-cosign.sh` (digest- and signature-verified installers), gate 9 (IaC
  scan), gate 10 (arm64 container), gate 11 (npm SBOM), the SBOM step of gate 8.
- **Technologies:** `checkov` `3.4.7` (the lock; every release up to `3.4.14` requires
  `asteval==1.0.6`, SEC-18 recheck of 2026-12-03),
  `trivy` `0.76.2` (GitHub release, checked 2026-11-30), `cosign` `3.1.6` (GitHub release, checked
  2026-11-30), `npm sbom` (CycloneDX). Versions are re-checked when the locks are regenerated.
- **Interfaces:**
  - Inbound: CI workflow trigger.
  - Outbound: PyPI and GitHub release downloads during install steps only. No scanner downloads a
    checks bundle or vulnerability database at run time (AD-11).
- **Dependencies:** `ci/locks/*.lock`, `ci/tools.sha256`.

## 3.4. System Boundaries Figure

**Figure 2.** System boundaries — runtime interactions across consumer service, `inguard` library,
isolated ONNX sidecar, model mirror, LLM gateway, and audit store.

```mermaid
%%{init: {"layout": "dagre", "look": "classic", "flowchart": {"nodeSpacing": 45, "rankSpacing": 55, "wrappingWidth": 400}, "themeCSS": "foreignObject { overflow: visible; }"}}%%
flowchart TB
  accTitle: inguard system boundaries
  accDescr: Runtime trust boundaries connecting the consumer service, embedded inguard library, isolated ONNX sidecar container, local model mirror, LLM gateway, and audit store.

  App("Consumer service<br/>pipeline or copilot"):::wf
  Lib("inguard library<br/>TS or Python packages"):::wfNew
  Sidecar["inguard.sidecar<br/>isolated ONNX container"]:::svc
  Mirror[("Model mirror<br/>local ONNX")]:::db
  Gateway(["Consumer LLM gateway<br/>JudgeTransport"]):::ext
  Audit(["Consumer audit store<br/>inguard.audit/2"]):::ext

  App -->|"runGuard · fence · check"| Lib
  Lib -->|"tokenize · score"| Sidecar
  Sidecar -->|"load + verify sha256"| Mirror
  Lib -->|"JudgeTransport"| Gateway
  App -->|"persist AuditRecord"| Audit

  classDef ext fill:#FFFFFF,stroke:#607D8B,color:#263238,stroke-dasharray:4 3
  classDef wf fill:#E8F0FB,stroke:#2E5A8A,color:#0F2A47
  classDef wfNew fill:#FFF4E0,stroke:#B36B00,color:#4A2C00,stroke-width:2px
  classDef svc fill:#F5F5F5,stroke:#546E7A,color:#1F2A30
  classDef db fill:#F3EEF9,stroke:#5E35B1,color:#2A1653
```

- Blue rounded box (`wf`): consumer application host process.
- Amber rounded box (`wfNew`, 2 px border): embedded `inguard` TS or Python library.
- Gray rectangle (`svc`): isolated ONNX sidecar container.
- Purple cylinder (`db`): local ONNX model mirror verified by `sha256`.
- Dashed stadium (`ext`): consumer-owned LLM gateway and audit store.

