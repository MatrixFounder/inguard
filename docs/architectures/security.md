# 7. Security

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

## 7.1. Authentication and Authorization

- **Library credentials:** `inguard` holds zero LLM API keys or database credentials. Consumers
  supply `JudgeTransport` and authenticate outbound calls in their own gateway.
- **Sidecar boundary and auth:** `inguard.sidecar` authenticates by default (AD-5). A non-loopback
  `--host` needs `INGUARD_AUTH_TOKEN` of 32 or more characters, else startup fails with
  `auth_token_required` before any bind. A shorter non-empty token fails with
  `invalid_configuration` on any host. The explicit opt-in `INGUARD_ALLOW_UNAUTHENTICATED_BIND=1`
  waives the first check only and logs a WARNING event. The check belongs to the CLI; `create_app`
  embedders own bind and auth. Auth enforces constant-time bearer comparison
  (`hmac.compare_digest`, HTTP `401` on `/v1/tokenize` and `/v1/score`).
- **Detector clients:** `httpDetector` and `sidecarTokenizer` accept `authToken?`, block
  redirects (`redirect: 'error'` / `follow_redirects=False`), and treat every non-`200`
  (including `3xx` in `httpx`) as an error. Construction rejects static URL defects:
  `http:` to a non-loopback host (unless `allowInsecureHttp`), a scheme other than `http`/`https`,
  `@` in the authority, `\` anywhere, and an unparsable URL (rule C-10, AD-1). Detector URLs stay
  operator configuration, but construction does not trust them.
- **Supported sidecar topologies (M-1).** The sidecar has no TLS listener. The operator chose
  WI-17 and with it the rule that `http:` to a non-loopback host needs an explicit opt-in; D-8
  moves that check to construction time and does not change the choice. Three topologies are
  supported:
  - (a) Same pod or host. The sidecar binds loopback, the client URL is `http://127.0.0.1:<port>`,
    no token is needed.
  - (b) TLS terminated by a proxy or service mesh. The client URL is `https:`; the token protects
    the hop from the proxy to the sidecar.
  - (c) `allowInsecureHttp` on a trusted network. The client URL is remote `http:`, and the token
    travels in clear text.

  The shipped image binds `0.0.0.0`, so it serves (b) and (c). The README describes the three
  topologies. It also states that `localhost` is resolved by the operating system and that the
  token comes from a cryptographic random source.
- **Residual risk (SEC-13):** `401` responses are not rate-limited. SEC-13 closes as `mitigated`
  (D-9); rate limiting stays with the deployment (reverse proxy, network policy).
- **Copilot authorization (`tool_policy`):** Policies default to `deny` (`on_policy_missing:
  deny`), enforce `deny > approve > allow`, apply recursive `deny_fields` and declarative
  `deny_if`, and validate arguments with strict JSON Schema. Rule of Two downgrades label-`C` tools
  to `approve` after label `A`, bound to canonical `{tool, args}` `args_sha256`.

## 7.2. Data Protection

- **Audit text-freedom invariant (R-04):** `AuditRecord` (`additionalProperties: false`) permits
  only 128-char single-line identifiers, regex-constrained `source`, closed `ErrorCode` enums, and
  numeric coordinates (`span`, `window`). Free-text fields are replaced by SHA-256 digests
  (`quote_sha256`, `nonce_sha256`, `policy.sha256`, `model_sha256`, `args_sha256`). Raw text and
  raw nonces never
  appear; regression tests assert zero seeded tokens (`>= 8` chars) and zero active nonces appear
  in serialized JSON.
- **Secret redaction safety (R-08):** `redactSecrets` returns original-text code-point `{kind, at,
  len}` cuts without raw values; `_is_masked` recognizes built-in and custom placeholders.
- **Offline model supply chain (R-12):** Sidecar forces `HF_HUB_OFFLINE=1` and
  `ORT_DISABLE_TELEMETRY=1` internally before importing `tokenizers`/`onnxruntime`. The forced
  environment variable is the effective onnxruntime control (the later
  `onnxruntime.disable_telemetry_events()` call alone does not stop 1DS from starting); it enforces
  path containment on `INGUARD_MODEL_FILE`, rejects blank `INGUARD_MODEL_SHA256`, loads only local
  ONNX + JSON tokenizer files, and forbids `pickle` and `trust_remote_code`. Since TASK 002 the
  `tokenizer.json` digest is verified by default against `DEFAULT_HORIZON_TOKENIZER_SHA256`; only
  the explicit value `unpinned` disables it, with a WARNING event (AD-4, SEC-10). The default names
  the file of v2.2.2 and v2.3.1. The v2.2.1 file deletes the text inside ANSI OSC sequences (AD-19,
  SEC-20).
- **Spike data (TASK 003, AD-15):** the WI-18 spike sends only the inguard corpora and the public
  dataset to OpenRouter, with ZDR on. whip-insight transcripts stay on the maintainer's Mac:
  - the export writes them only into a separate data directory of the local-only playground
    process, so the cloud process cannot name them;
  - that process starts with `OPENROUTER_API_KEY` blank and a registry of `mlx_local` engines only;
  - the local Horizon sidecar binds loopback;
  - the operator runs every step that reads the transcripts, in their own terminal, and starts the
    local-only playground process, whose log can hold item text. The orchestrator and its
    subagents run on a cloud model, so they open no transcript file, run no transcript step and
    read no output of that process. Those steps print counts, the whole-file sha256, status codes,
    engine ids and exception class names only;
  - the report holds aggregates only, plus the whole-file sha256 of the sample.

  TASK 004 (AD-18) keeps these rules and adds:
  - OpenRouter receives the datasets of (a) and (b) and the new datasets `e1b`, `e2b`, with ZDR
    on. No cloud engine runs on (d); that is TASK 005;
  - the R-06 process has a `DATA_DIR` of its own that holds the four datasets of (a) and (b) and
    no other. It never points at `local-data/`, which holds the (d) datasets;
  - the OpenRouter key stays in the environment of the cloud process. `registry.composite.yaml`
    (mode `0600`) and every committed file hold no key;
  - the composite computation reads the (d) run records of `mlx-d1-2b` and the (d) Horizon scores
    inside `analyze.py` under the print rule. Its JSON holds counts, rates and thresholds of (d)
    and no id;
  - `run.py` sums `cost_usd` of the `wi18-composite` records over every `--runs-dir` given (the
    three runs directories of AD-18, rule 11, `local-data/runs/` among them). It reads the fields
    `tags` and `cost_usd` only, and prints only numbers derived from the sum: the `--print-budget`
    value or a `stop:` line;
  - `timing.py` and `run.py` accept loopback URLs only, and `timing.py` accepts no source but
    (a) and (b).
- **Decision-model prefilter (conditional on the follow-up task of TASK 003 D-18, AD-16):** the model reads the
  untrusted window it judges and follows instructions (OWASP LLM01). A payload can lower its
  score, and the judge then does not see the window. The adapter fences each window like
  `llmJudge`. The question is guard-aware: a request to change the classification, to answer "no"
  or to reveal the system prompt counts as "yes" (TASK 003 D-14). The detector only flags
  windows; L1 hits escalate their windows whatever the score.
  A low score is not evidence that a window is safe. The spike measures the recall drop on
  guard-targeted variants and the detection of the manipulation request (AD-15, source (e)).
  When the adapter lands, the LLM01 row of section 7.3 names the prefilter and these bounds.
- **CI supply chain (TASK 002):** every Python install in CI uses `--require-hashes
  --only-binary=:all:` against a committed lock (AD-11). IaC scanners are pinned by version and
  digest. CycloneDX SBOMs of the npm package and the sidecar image are published as CI artifacts.

## 7.3. Attack Protection (OWASP LLM & Application Security)

| Threat | Mitigation in `inguard` |
| --- | --- |
| OWASP LLM01 (Prompt Injection) | Layered L0 `fence` + L1 `normalize`/`rules` + L2 sidecar + `llmJudge` + `severityOf` + `verifySpan` |
| OWASP LLM02 (Sensitive Info Disclosure) | `redactSecrets` (plain + bounded encoded); `checkOutput` n-grams + `encodeVariants`; text-free audit |
| OWASP LLM05 (Improper Output Handling) | `checkOutput` WHATWG URL origin/boundary checks + `decideOutput` + `sanitizeMarkdownText` |
| OWASP LLM06 (Excessive Agency) | `tool_policy` deny-by-default, `deny_fields`/`deny_if`, Rule of Two `A`/`B`/`C`, `args_sha256` |
| Unicode Smuggling (Tags, Bidi, VS) | `normalize` strips non-ws `Cc`, `Cf`, `Mn`; 1:1 `matchView`; 1:1 L1 folds (rule C-15) |
| Header / Delimiter Forgery | `fence` per-call 128-bit CSPRNG nonce + automatic line-break rejection on `title` and `context` |
| SSRF / Redirect Exfiltration | Redirects blocked; URL rules at construction (rule C-10) |
| Prototype Pollution / Type Coercion | `deny_if` uses `Object.hasOwn`, strict dot-path regex, `Array.isArray`, and strict bool/int checks |
| ReDoS (CWE-1333) | `_redos.checkRegexSafety` (rule C-2) + subprocess probes in `lintRulePack` |
| Unauthenticated network exposure | Bind guard and 32-character token (rule C-9) |
| Unverified model artifacts | Model and tokenizer digests checked before bind (rule C-9) |
| YAML parser differential (L-1, L-11, L-12) | One character, directive, tag, and structure gate set in both runtimes: a strict portable YAML subset (rule C-13, AD-3) |
| CI supply chain (SEC-9, Q-7) | Hash-locked installs, verified scanners, SBOMs (AD-11) |
| Log / Verdict Injection (CWE-117) | Closed `ErrorCode`, regex `source`, 128-char single-line IDs; canaries emit family names only |
| Telemetry / Data Exfiltration in CI | `promptfoo` runs with `PROMPTFOO_DISABLE_*` + `docker run --network=none` + logging deny proxy; gate 9 runs `trivy` with `--disable-telemetry --skip-version-check --skip-check-update` and `checkov` with `CKV_SKIP_PACKAGE_UPDATE_CHECK=true` |

**Notes to the table.**

- Unicode smuggling: the L1 view folds Unicode gaps, marks on separators, and Latin diacritics
  1:1. Residual (SEC-11): words glued by a stripped default-ignorable character; marks that
  `normalize` leaves inside words.
- SSRF: `httpDetector` and `sidecarTokenizer` accept `https:` and loopback `http:`. Remote `http:`
  needs `allowInsecureHttp`. Construction rejects `@` and `\` in the URL.
- ReDoS: delimiter-guarded repeats are accepted; every catastrophic fixture stays rejected.
  TASK 003 closes SEC-19 gaps 4 and 6 and residuals 7 to 9 (rule C-2, AD-14).
- Unauthenticated exposure: the image `CMD` binds `0.0.0.0`, so `docker run` supplies a token or
  the opt-in.
- Model artifacts: `tokenizer_sha256_mismatch` and `model_sha256_mismatch` are separate codes.

