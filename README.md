# inguard

inguard is a dual-runtime (TypeScript and Python) prompt-injection guard library for services that
put untrusted text in front of an LLM. The function `runGuard` / `run_guard` runs deterministic
rules (L1), an optional classifier prefilter served by a sidecar, and an optional LLM judge.
It then returns a `Decision` (`pass`, `audit`, `mark`, `hold`, or `stop`) plus text-free audit
rows. Around it sit helpers for nonce fencing, secret redaction, model-output checks and a
deny-by-default tool policy.
Both runtimes share one policy format, one rule pack and one test corpus. A parity gate holds them
to identical results. Failures are fail-closed by default. With the shipped policy
(`on_detector_error: hold`), detector, tokenizer and configuration errors end in `hold`. They do
not end in a silent `pass`.

Requirements: Node >= 22 and/or Python >= 3.12. The package is not published to a registry; you
install a pinned git tag or a release artifact.

**Contents**

- [How it works](#how-it-works)
- [Install](#install)
- [Upgrading from 0.4.0](#upgrading-from-040)
- [Upgrading from 0.3.0](#upgrading-from-030)
- [Upgrading from 0.2.0](#upgrading-from-020)
- [Upgrading from 0.1.0](#upgrading-from-010)
- [Quick start: `runGuard`](#quick-start-runguard)
  - [Detector clients: URL rule and options](#detector-clients-url-rule-and-options)
  - [`JudgeTransport`: your LLM call](#judgetransport-your-llm-call)
  - [Judge rubrics and measurement](#judge-rubrics-and-measurement)
- [Helpers](#helpers)
- [Sidecar deployment](#sidecar-deployment)
  - [Topologies](#topologies)
  - [Authentication and bind guard](#authentication-and-bind-guard)
  - [Run the container](#run-the-container)
  - [Warning: do not enable `NODE_USE_ENV_PROXY`
    for sidecar traffic](#warning-do-not-enable-node_use_env_proxy-for-sidecar-traffic)
- [Web consumers: harden rendered markdown](#web-consumers-harden-rendered-markdown)
- [Fail-open settings](#fail-open-settings)
- [Policy files and error messages](#policy-files-and-error-messages)
- [What v1 does not do](#what-v1-does-not-do)
- [Development](#development)

## How it works

**Figure 1.** Request path of `runGuard` / `run_guard`, in the order the code runs it.

```mermaid
%%{init: {"layout": "dagre", "look": "classic", "flowchart": {"nodeSpacing": 45, "rankSpacing": 55, "wrappingWidth": 400}, "themeCSS": "foreignObject { overflow: visible; }"}}%%
flowchart TB
  accTitle: Request path of runGuard
  accDescr: A document and a policy pass through policy resolution, normalization, L1 rules, windows, an optional classifier prefilter, an optional LLM judge, severity and span verification, and a decision. A configuration error always ends in hold; a detector or tokenizer error ends in hold under the shipped policy. Audit rows are text-free.
  DOC(["Doc and policy input<br/>from the consumer"])
  POL("Policy resolution<br/>channel and unit checks")
  NORM("Normalization<br/>normalize()")
  L1("L1 rules<br/>scanRules")
  WIN["Windows<br/>windows() · sidecarTokenizer"]
  PRE["Classifier prefilter<br/>optional · sidecar"]
  JUD["LLM judge<br/>optional · consumer transport"]
  SPAN("Severity and span check<br/>severityOf · verifySpan")
  DEC("Decision<br/>pass · audit · mark · hold · stop")
  HOLD("hold, fail-closed<br/>on_detector_error: hold")
  AUD(["Audit rows<br/>text-free"])
  DOC --> POL
  POL --> NORM
  NORM --> L1
  L1 --> WIN
  WIN --> PRE
  PRE --> JUD
  JUD -->|"judge findings"| SPAN
  SPAN --> DEC
  DEC --> AUD
  POL -.->|"config error · always"| HOLD
  DEC -.->|"detector · tokenizer"| HOLD
  HOLD --> AUD
  class DOC,AUD ext
  class POL,NORM,L1,SPAN,DEC wf
  class WIN,PRE,JUD svc
  class HOLD wfNew
  classDef ext fill:#FFFFFF,stroke:#607D8B,color:#263238,stroke-dasharray:4 3
  classDef wf fill:#E8F0FB,stroke:#2E5A8A,color:#0F2A47
  classDef wfNew fill:#FFF4E0,stroke:#B36B00,color:#4A2C00,stroke-width:2px
  classDef svc fill:#F5F5F5,stroke:#546E7A,color:#1F2A30
```

Legend:

- dashed stadium: data that crosses the library boundary;
- blue rounded box: a stage that runs in the process;
- grey rectangle: a stage that calls out (the sidecar, or your LLM transport); the policy can
  switch it off;
- orange box with a thick border: the fail-closed result;
- solid arrow: the next step; dashed arrow: an error path that ends in `hold`.

- Input and policy resolution: a missing policy, a channel that the policy does not list, or a
  wrong unit order ends in `hold`. See [Quick start: `runGuard`](#quick-start-runguard) and
  [Policy files and error messages](#policy-files-and-error-messages).
- Normalization: `normalize` folds each unit as the policy sets (`normalize.format_chars`,
  `normalize.nfkc`). No README section covers it; see
  [the `normalize` component](docs/architectures/functional-architecture.md#component-normalize).
- L1 rules: `scanRules` runs the rule packs that the policy names. A hit marks its windows for
  the judge and never sets the action by itself. See
  [Policy files and error messages](#policy-files-and-error-messages).
- Windows: `windows` cuts the text into token windows with the sidecar tokenizer. See
  [Detector clients: URL rule and options](#detector-clients-url-rule-and-options).
- Classifier prefilter: `httpDetector` scores the windows on the sidecar. A score at or above the
  threshold marks the window for the judge and never sets the action by itself. See
  [Sidecar deployment](#sidecar-deployment).
- LLM judge: `llmJudge` sends the marked windows (every window under
  `judge_coverage: all_windows`) through your transport. Only its findings carry a severity. See
  [`JudgeTransport`: your LLM call](#judgetransport-your-llm-call).
- Severity and span check: `severityOf` rates each judge finding and `verifySpan` checks its
  quote. A critical finding whose quote fails goes back to the judge, up to `span.max_retries`
  times. See [Judge rubrics and measurement](#judge-rubrics-and-measurement).
- Decision: `decide` maps the severities and the errors to `pass`, `audit`, `mark`, `hold` or
  `stop`. See [Quick start: `runGuard`](#quick-start-runguard) and
  [What v1 does not do](#what-v1-does-not-do).
- Fail-closed path: a configuration error ends in `hold` under every policy, and so do
  `judge_invalid` and `critical_span_unverified`. A detector or tokenizer error, a timeout
  included, ends in `hold` under the shipped policy (`on_detector_error: hold`). A fail-open
  setting can turn it into `pass`. See [Fail-open settings](#fail-open-settings).
- Audit rows: text-free rows come back with the decision. See
  [Quick start: `runGuard`](#quick-start-runguard).

**Figure 2.** Helpers around your own LLM call, and the sidecar that serves `runGuard`.

```mermaid
%%{init: {"layout": "dagre", "look": "classic", "flowchart": {"nodeSpacing": 45, "rankSpacing": 55, "wrappingWidth": 400}, "themeCSS": "foreignObject { overflow: visible; }"}}%%
flowchart TB
  accTitle: Helpers around the consumer's LLM call
  accDescr: Untrusted input is inspected by runGuard and its secrets are redacted. Unless the decision is hold or stop, the redacted text is fenced with a nonce and sent in the consumer's own LLM call. checkOutput scans the model output, secrets included, and reports findings. A tool call goes through the tool policy. The sidecar is a separate process, on the same host or remote, that serves the classifier prefilter and the tokenizer of runGuard.
  UNT(["Untrusted input"])
  GUARD("runGuard<br/>figure 1")
  SIDE["Sidecar<br/>separate process · local or remote"]
  RED("Secret redaction<br/>redactSecrets")
  FEN("Nonce fencing<br/>fence")
  LLM(["Consumer's LLM call<br/>your own client"])
  OUT("Output check<br/>checkOutput · secret scan")
  TOOL("Tool policy<br/>toolPolicy")
  UNT --> GUARD
  UNT --> RED
  GUARD <-.->|"prefilter · tokens"| SIDE
  GUARD -->|"unless hold or stop"| FEN
  RED -->|"redacted text"| FEN
  FEN --> LLM
  LLM -->|"model output"| OUT
  LLM -->|"tool call"| TOOL
  class UNT,LLM ext
  class GUARD,RED,FEN,OUT,TOOL wf
  class SIDE svc
  classDef ext fill:#FFFFFF,stroke:#607D8B,color:#263238,stroke-dasharray:4 3
  classDef wf fill:#E8F0FB,stroke:#2E5A8A,color:#0F2A47
  classDef svc fill:#F5F5F5,stroke:#546E7A,color:#1F2A30
```

Legend:

- dashed stadium: something you own or send;
- blue rounded box: an inguard helper;
- grey rectangle: a separate process;
- solid arrow: the next step, labelled with its condition or its data;
- dashed two-headed arrow: an HTTP call and its reply.

- `runGuard`: inspects the untrusted input. On `hold` or `stop`, do not send the input to the
  model. See [Quick start: `runGuard`](#quick-start-runguard).
- Sidecar: a separate process, on the same host or remote, that serves the prefilter and the
  tokenizer. See [Sidecar deployment](#sidecar-deployment).
- `fence`: wraps untrusted text in nonce delimiters. See [Helpers](#helpers).
- Your LLM call: inguard never calls an LLM itself. See
  [`JudgeTransport`: your LLM call](#judgetransport-your-llm-call).
- `checkOutput`: checks the model output for protected fragments, disallowed URLs and images, and
  secrets. It calls `redactSecrets` to find secrets and reports findings; it does not change the
  text. See [Helpers](#helpers) and
  [Web consumers: harden rendered markdown](#web-consumers-harden-rendered-markdown).
- `redactSecrets`: replaces credentials in the input with placeholders. The redacted text is what
  you fence and send. See [Helpers](#helpers).
- `toolPolicy`: decides a tool call, deny by default. See [Helpers](#helpers).

## Install

TypeScript (npm package name `inguard`):

```sh
# From a git tag: npm runs `prepare`, which builds dist/ (needs devDependencies).
# This path does NOT work with --ignore-scripts (a git checkout contains no dist/).
npm install "git+https://github.com/<org>/inguard.git#vX.Y.Z"

# From a prebuilt tarball (works with --ignore-scripts)
npm ci && npm pack            # in a checkout; produces inguard-X.Y.Z.tgz
npm install ./inguard-X.Y.Z.tgz
```

Python:

```sh
pip install "git+https://github.com/<org>/inguard.git@vX.Y.Z"
pip install ./inguard-X.Y.Z-py3-none-any.whl          # or the .tar.gz sdist
pip install "./inguard-X.Y.Z-py3-none-any.whl[sidecar]"   # sidecar deployments only
```

Schemas and assets (default policy, rule packs, fence templates, rubrics) are bundled in both
packages; nothing is read from a repository checkout at runtime. TypeScript subpaths:
`inguard/core`, `/normalize`, `/rules`, `/secrets`, `/fence`, `/detectors`, `/span`, `/output`,
`/tool_policy`, `/eval-kit` (ESM and CJS). Python modules: `inguard.core`, `inguard.normalize`,
`inguard.rules`, `inguard.secrets`, `inguard.fence`, `inguard.detectors`, `inguard.span`,
`inguard.output`, `inguard.tool_policy`, `inguard.eval_kit` (plus `inguard.sidecar`).

The packages bundle nine runtime schemas in `schemas/`:

- `policy.schema.json` (`inguard.policy/1`)
- `finding.schema.json` (`inguard.finding/1`)
- `decision.schema.json` (`inguard.decision/2`)
- `audit.schema.json` (`inguard.audit/2`)
- `tool-policy.schema.json` (`inguard.tool_policy/1`)
- `judge-response.schema.json` (`inguard.judge_response/1`)
- `sidecar-score.schema.json` (`inguard.sidecar_score/1`)
- `rules.schema.json` (`inguard.rules/1`)
- `doc.schema.json` (`inguard.doc/1`)

The archived `/1` copies of the decision and audit schemas are not runtime schemas.

## Upgrading from 0.4.0

The [CHANGELOG `0.5.0` section](CHANGELOG.md#050) lists both breaking changes with the action to
take:

1. Upgrade the guard hosts first. `default-v1` flags a window from the score 0.0441 on, not from 0.5.
   More windows reach the judge: check its budget, rate limit and deadline. A judge failure on such a
   window gives `hold`.
2. A policy of your own keeps its `l2.threshold`. Fit it again for the new weights, or take 0.0441.
3. Then put the Horizon v2.3.1 `onnx/model_quantized.onnx` into the sidecar mirror and upgrade the
   sidecar. With the default digest it does not start over a mirror that holds the v2.2 file. Change
   `expectedModelSha256` / `expected_model_sha256` of the clients in the same step.

## Upgrading from 0.3.0

The [CHANGELOG `0.4.0` section](CHANGELOG.md#040) lists both breaking changes with the action to
take:

- Put the Horizon v2.2.2 `tokenizer.json` into the sidecar mirror (v2.3.1 has the same file). With the
  default digest the sidecar does not start over a mirror that holds the old file. With
  `INGUARD_TOKENIZER_SHA256=unpinned` it starts and stays exposed to SEC-20.
- The `policy_sha256` of `default-v1` changes, because its `revision` and its `version` change.

## Upgrading from 0.2.0

The [CHANGELOG `0.3.0` section](CHANGELOG.md#030) lists every breaking change with the action to
take. A custom pattern that `0.2.0` accepted can be rejected where the library checks it, with
the reason `polynomial_backtracking`. Before you upgrade, check each custom pattern on a public
path that runs the check:

- a rule pack that holds it fails `loadRulePack` / `load_rule_pack` (`RangeError` / `ValueError`);
- `redactSecrets` / `redact_secrets` with it throws;
- tool-policy `check` returns `deny` with `policy_invalid`.

The packages do not export `checkRegexSafety` / `check_regex_safety`.

## Upgrading from 0.1.0

The [CHANGELOG `0.2.0` section](CHANGELOG.md#020) lists every breaking change with the action to
take. Read it before you upgrade.

Stored documents follow these rules:

- A stored `inguard.decision/1` document validates against `inguard.decision/2` unchanged.
- A stored `inguard.audit/1` row validates against `schemas/archive/audit.schema.json`.
- New audit rows carry `inguard.audit/2`. Validate them against `schemas/audit.schema.json`.
- `schemas/archive/` is in the repository only. The npm package and the wheel do not contain it.

## Quick start: `runGuard`

The shipped `default-v1` policy enables a prefilter, a judge and token windowing. If any of the three
adapters is missing, `runGuard` does not fall back: it returns `hold` with `adapter_missing` (L1
rules still run). You must therefore pass all of:

- `prefilter`: `httpDetector(...)` (TS) / `HttpDetector(...)` (Python) pointing at the sidecar;
- `tokenizer`: `sidecarTokenizer(...)` / `SidecarTokenizer(...)` (exact token counts from the same
  sidecar; `offlineTokenizer()` exists for tests only);
- `judge`: `llmJudge({ transport, rubric, lang })` / `LlmJudge(transport, rubric, lang)`.

TypeScript:

```ts
import fs from 'node:fs';
import { loadPolicy, runGuard, resolvePackagePath, httpDetector, sidecarTokenizer, llmJudge } from 'inguard';

const policy = loadPolicy(fs.readFileSync(resolvePackagePath('assets', 'policies', 'default-v1.yaml'), 'utf8'));

const { decision, audit } = await runGuard(
  { channel: 'text_input', lang: 'en', units: [{ i: 0, text: userText }] },
  { policyDoc: policy, key: { tenant: 'default', type: 'default' } },
  {
    prefilter: httpDetector({ url: SIDECAR_URL, model: 'horizon-base', timeoutMs: 5000, authToken: TOKEN }),
    tokenizer: sidecarTokenizer({ url: SIDECAR_URL, timeoutMs: 5000, authToken: TOKEN }),
    judge: llmJudge({ transport: myJudgeTransport, rubric: 'wi63-v2', lang: 'en' }),
    deadlineMs: 20_000,
  },
);
if (decision.action === 'hold' || decision.action === 'stop') { /* do not forward to the model */ }
```

Python:

```python
import asyncio
from inguard._resources import get_resource_dir
from inguard.core import load_policy, run_guard
from inguard.core.types import Adapters, Doc, PolicyKey, PolicyLookupInput, Unit
from inguard.detectors import HttpDetector, LlmJudge, SidecarTokenizer

policy = load_policy((get_resource_dir("assets") / "policies" / "default-v1.yaml").read_text("utf-8"))
adapters = Adapters(
    prefilter=HttpDetector(SIDECAR_URL, "horizon-base", timeout_ms=5000, auth_token=TOKEN),
    tokenizer=SidecarTokenizer(SIDECAR_URL, timeout_ms=5000, auth_token=TOKEN),
    judge=LlmJudge(my_judge_transport, "wi63-v2", "en"),
    deadline_ms=20_000,
)
doc = Doc(channel="text_input", lang="en", units=(Unit(i=0, text=user_text),))
result = asyncio.run(run_guard(doc, PolicyLookupInput(policy, PolicyKey("default", "default")), adapters))
```

`runGuard` never throws. `decision.action` is the enforcement result, `decision.findings` and
`decision.errors` explain it, and `audit` is a list of text-free rows for you to persist.

### Detector clients: URL rule and options

`httpDetector`, `sidecarTokenizer`, `HttpDetector`, and `SidecarTokenizer` check `url` when you
build them. A static defect throws `TypeError` (TypeScript) or `ValueError` (Python). Build the
clients at startup, not per request. The static defects are:

- a scheme other than `http` or `https`, or a URL without `//` after the scheme;
- `@` in the authority, or `\` anywhere in the URL;
- a control, space, or other bad character, a malformed host, or a malformed port;
- a URL over 2048 code points, or a URL that the runtime parser rejects;
- `http:` to a host that is not loopback.

Only the last defect is waived by `allowInsecureHttp: true` (Python `allow_insecure_http=True`).
`false`, `null` / `None`, and an absent option waive nothing. A non-boolean value, such as `'true'`
or `1`, is a construction error. A token that travels over remote `http:` is sent in clear text.
Use `https:`, or a trusted network.

The loopback grammar accepts these literal forms and no others:

- `localhost`, in any ASCII case, without a trailing dot;
- a dotted quad of four decimal octets without leading zeros, with first octet `127`;
- `[::1]` and `[0:0:0:0:0:0:0:1]`.

Forms such as `127.1`, `0x7f.0.0.1`, `2130706433`, `localhost.`, `[::ffff:127.0.0.1]`, and
`0.0.0.0` are not loopback. The client makes no DNS lookup to decide this. It connects to
`localhost` as written, and the operating system resolves that name. Write `127.0.0.1` or `[::1]`
when the address family matters.

`expectedModelSha256` (Python `expected_model_sha256`) takes 64 lowercase hex characters, with no
trimming or case folding. A response whose `model_sha256` differs gives `sidecar_error` /
`tokenizer_error` and no findings. The mismatch is a runtime error. With `on_detector_error: pass`
or another fail-open override, it can end in `pass`.

```ts
const prefilter = httpDetector({
  url: 'https://guard.internal.example:8443', model: 'horizon-base',
  authToken: TOKEN, expectedModelSha256: SIDECAR_MODEL_SHA256,
});
// Remote http: needs allowInsecureHttp: true, and the token is then sent in clear text.
```

```python
prefilter = HttpDetector("http://10.0.0.5:8080", "horizon-base", auth_token=TOKEN,
                         allow_insecure_http=True, expected_model_sha256=SIDECAR_MODEL_SHA256)
```

### `JudgeTransport`: your LLM call

inguard never calls an LLM itself. You supply one function that sends the framed prompt through
your own client, and inguard validates what comes back:

```ts
type JudgeTransport = (req: {
  purpose: 'guard';
  system: string;        // fenced system prompt incl. rubric (built by inguard)
  user: string;          // fenced window text (fresh nonce per attempt)
  jsonSchema: object;    // schemas/judge-response.schema.json: request structured output with it
  deadlineMs: number;
  attempt: number;       // > 1 on a span-verification retry
  signal?: AbortSignal;
}) => Promise<{ json: unknown; callId?: string }>;
```

Return the parsed object, or the model's raw JSON text, in `json`.

Python: the transport is an `async` callable that receives a frozen dataclass `JudgeRequest`
(`purpose`, `system`, `user`, `json_schema`, `deadline_ms`, `attempt`; no `signal`) and returns
either a mapping with a `"json"` key (optional `"call_id"`) or a `JudgeResponse(json=..., call_id=...)`
from `inguard.detectors.types`:

```python
from inguard.detectors.types import JudgeRequest, JudgeResponse

async def my_judge_transport(req: JudgeRequest) -> JudgeResponse:
    raw = await my_llm_client.complete(system=req.system, user=req.user,
                                       schema=req.json_schema, timeout_s=req.deadline_ms / 1000)
    return JudgeResponse(json=raw, call_id=None)   # or: return {"json": raw}
```

A throw, timeout, or schema-invalid answer becomes `judge_error` / `judge_timeout` /
`judge_invalid`. With the shipped policy each resolves to `hold`.

In Python, every `ValueError` that the transport raises becomes `judge_invalid`: a JSON parse
error and any other `ValueError`. `judge_invalid` resolves to `hold` under every policy. A fail-open
`on_detector_error` cannot override it.

A custom detector that throws, or returns a malformed result, ends in `detector_error`. A result is
malformed when a finding does not validate against `inguard.finding/1`, when an error code is
outside the closed set, or when `errors[].source` is outside `^[a-z0-9:._/@-]{1,128}$`.

Do not match inguard errors with `instanceof` in TypeScript (ESM and CJS copies are distinct
classes): compare `err.name` / `err.code`.

### Judge rubrics and measurement

`wi63-v2` is the shipped rubric. The policy `default-v1` names it, and the examples above use it.
Its quote-length line holds the placeholder `{{MAX_UNITS}}`. `llmJudge` replaces the placeholder
with the `span.max_units` of the policy on every call, and `runGuard` passes that value. A judge
built on `wi63-v2` writes `Finding.source` as `judge:wi63-v2`.

`wi63-v1` stays in the package for recorded measurements. It keeps the fixed quote limit "2".
`runGuard` does not compare the rubric of the judge with the rubric that the policy names, so it
reports no mismatch. A judge on `wi63-v1` under a policy with `max_units: 3` states "2" in the
prompt, and `verifySpan` still accepts three units.

Re-measurement rule:

- No PROT-001 measurement exists for either rubric, and `default-v1` has no `stop` action.
- One `wi63-v2` SHA-256 covers every `span.max_units` value. A measurement is identified by the
  pair (rubric SHA-256, `span.max_units`), or by `policy_sha256`.
- A measurement made with `wi63-v1` does not transfer to `wi63-v2`. A measurement at one
  `max_units` does not transfer to another.
- A consumer that enables `stop` runs PROT-001 against the rubric revision and the `max_units`
  limit that it ships.

A `rubric` string that matches `^[a-z0-9][a-z0-9._-]{0,63}$` names a bundled rubric. A literal
rubric that is one lowercase word, such as `strict`, matches that pattern, and construction fails
with an "unknown bundled rubric id" error. Add whitespace, an uppercase letter, or another
character outside `a-z`, `0-9`, `.`, `_`, `-` to make it literal text.

Python requires `Finding` instances from a detector. A dict finding is a malformed result. This is
a typed-API difference: TypeScript accepts plain-object findings that validate against
`inguard.finding/1`.

## Helpers

```ts
import { fence, redactSecrets, checkOutput, toolPolicy } from 'inguard';

const f = fence(untrusted, { lang: 'en', label: 'transcript' });   // nonce-delimited { system, user, ... }
const { text, cuts } = redactSecrets(raw);                        // credentials -> placeholders, value-free cuts
const findings = checkOutput(modelOutput, { /* protected fragments, URL policy */ });
const verdict = toolPolicy.check({ tool, args }, myToolPolicy, sessionLabels);   // deny by default
```

Python: `inguard.fence.fence`, `inguard.secrets.redact_secrets`, `inguard.output.check_output`,
`inguard.tool_policy.check` (same shapes, snake_case). `fence` refuses single-line label/ID
violations and nonce collisions; `toolPolicy` binds approvals to the SHA-256 of the exact args.

## Sidecar deployment

The prefilter and the tokenizer talk to `inguard.sidecar`, an ONNX classifier service (Python,
`inguard[sidecar]`). Build the image from `docker/sidecar.Dockerfile` (non-root uid 10001, pinned
base digest, hash-locked dependencies, no model weights inside). Mount your read-only mirror of the
model and run it hardened.

### Topologies

The sidecar has no TLS listener. Three topologies are supported:

- (a) Same pod or host. The sidecar binds loopback, the client URL is `http://127.0.0.1:<port>`,
  and no token is needed. Run `python -m inguard.sidecar` with the default `--host 127.0.0.1`.
- (b) TLS terminated by a proxy or service mesh. The client URL is `https:`, and the token
  protects the hop from the proxy to the sidecar.
- (c) `allowInsecureHttp` on a trusted network. The client URL is remote `http:`, and the token
  travels in clear text.

The shipped image binds `0.0.0.0`, so it serves (b) and (c). It always needs a token, or the
opt-in below.

### Authentication and bind guard

The bind guard belongs to the CLI (`python -m inguard.sidecar` and its `main()`):

- A non-loopback `--host` needs a non-empty `INGUARD_AUTH_TOKEN`. Without one, startup fails with
  `auth_token_required` before the sidecar binds.
- A non-empty token under 32 characters fails with `invalid_configuration` on any host.
- `create_app` embedders own bind and auth. They still get the token-length rule.

Use a token of 32 or more characters from a cryptographic random source, for example
`python -c 'import secrets; print(secrets.token_hex(32))'`. Pass the same value to the clients as
`authToken` / `auth_token`.

`INGUARD_ALLOW_UNAUTHENTICATED_BIND=1` waives the missing-token check and nothing else. Only `1`
enables it. Unset or empty means off. `0`, `false`, and any other value fail startup with
`invalid_configuration`. When the opt-in waives the check, the sidecar logs the WARNING event
`unauthenticated_bind_allowed`.

The sidecar does not rate-limit `401` responses. Throttle them in the deployment, for example at a
reverse proxy or with a network policy.

### Run the container

```sh
export INGUARD_AUTH_TOKEN="$(python -c 'import secrets; print(secrets.token_hex(32))')"
docker build -f docker/sidecar.Dockerfile -t inguard-sidecar .
docker run -d --name inguard-sidecar \
  --read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges \
  --memory=3g --cpus=2 \
  -v /mirror/horizon-ada120c:/model:ro \
  -e INGUARD_MODEL_SHA256=<64-hex digest of the ONNX file> \
  -e INGUARD_AUTH_TOKEN \
  -p 127.0.0.1:8080:8080 \
  inguard-sidecar
```

`-e INGUARD_AUTH_TOKEN` passes the value from your shell by name, so it stays out of the process
list. The command has no `--port`. The server and the image `HEALTHCHECK` read `INGUARD_PORT`
(default `8080`). To move the port, add `-e INGUARD_PORT=9090` and publish `-p 127.0.0.1:9090:9090`.

Port precedence is `--port`, then `INGUARD_PORT`, then `8080`. Each value must be a decimal
integer in `1..65535` without a sign or leading zeros. Both values are validated whenever they are
present, including an `INGUARD_PORT` that `--port` overrides. An invalid value fails startup with
`invalid_configuration`.

The example sets no `INGUARD_TOKENIZER_SHA256`. The default is the pinned Horizon `tokenizer.json`
digest, so the check is on unless you turn it off. The mirror holds
`Horizon-Labs/prompt-injection-guard-base` at revision
`ada120c45cc8b32ef3e692b84f9cb3810bb3ed89` (v2.3.1). Do not use the `tokenizer.json` of revision
`678a931` (v2.2.1): it deletes the text inside ANSI OSC sequences before the classifier reads it
(SEC-20). Any other tokenizer file needs its own digest.
The only opt-out is the value `unpinned` (trimmed and case-insensitive, so `UNPINNED` also opts
out). The sidecar then logs a `tokenizer_pin_disabled` warning. A blank or malformed value fails
startup with `tokenizer_sha256_invalid`, and a digest mismatch fails with
`tokenizer_sha256_mismatch`. A custom `INGUARD_MODEL_SHA256` does not unpin the tokenizer.

The prefilter threshold belongs to the weights. `default-v1` uses 0.0441, fitted on Horizon v2.3.1: the
lowest threshold that flags at most 5 % of the harmless texts of a public training set. With other
weights, fit a threshold of your own and set `l2.threshold` in your policy. A policy without
`l2.threshold` resolves to 0.5, which loses attacks with Horizon
([measurement](docs/research/wi-19-detector-reprobe.md)).

The container needs no network access at all (`HF_HUB_OFFLINE=1`; zero hub egress). Memory: a
2 MiB `/v1/tokenize` request with offsets peaks near 770 MB RSS, so use **3 GiB for the Horizon
model**; `1g` is enough only for the small synthetic test fixture. You can also lower
`INGUARD_MAX_BODY_BYTES` to shrink the peak. Expose the port only to the guard hosts.

| Variable | Default | Purpose |
| --- | --- | --- |
| `INGUARD_MODEL_SHA256` | Horizon base digest | 64-hex digest of the ONNX file; blank or mismatch fails startup |
| `INGUARD_TOKENIZER_SHA256` | Horizon `tokenizer.json` digest | 64-hex digest, or `unpinned` to opt out (note 1) |
| `INGUARD_MODEL_DIR`, `INGUARD_MODEL_FILE` | CLI `--model-dir`; `onnx/model_quantized.onnx` | Model directory and the contained ONNX path |
| `INGUARD_AUTH_TOKEN` | unset | Bearer token of 32 or more characters; required for a non-loopback bind (note 2) |
| `INGUARD_ALLOW_UNAUTHENTICATED_BIND` | unset (off) | `1` waives the missing-token check for a non-loopback bind (note 3) |
| `INGUARD_PORT` | `8080` | Server port when `--port` is absent; the image `HEALTHCHECK` reads it too |
| `INGUARD_MAX_BODY_BYTES` | `2097152` | Streamed payload cap; larger bodies get `413 payload_too_large` (note 4) |
| `INGUARD_MAX_WINDOWS` | `128` | Windows per `/v1/score` batch |
| `INGUARD_MAX_TOKENIZE_TEXTS` | `256` | Texts per `/v1/tokenize` batch |
| `INGUARD_MAX_CONCURRENCY` | `1` | Concurrent ONNX inferences |
| `HF_HUB_OFFLINE` | `1` (forced) | Blocks Hugging Face Hub access |
| `ORT_DISABLE_TELEMETRY` | `1` (forced) | Keeps onnxruntime telemetry off; keep it in your own image (note 5) |

Notes to the table:

1. The value is trimmed and lowercased. `unpinned` opts out and logs `tokenizer_pin_disabled`. A
   blank or malformed value fails with `tokenizer_sha256_invalid`. A mismatch fails with
   `tokenizer_sha256_mismatch`.
2. The value must be an RFC 6750 `b64token` (letters, digits, `-._~+/`, trailing `=`). A
   non-loopback `--host` without a token fails with `auth_token_required`. A value under 32
   characters fails with `invalid_configuration`. Auth covers every route except `/healthz`.
3. Only `1` enables the opt-in. Any other non-empty value fails with `invalid_configuration`. The
   opt-in does not waive the 32-character rule.
4. An invalid value fails startup.
5. Without it, onnxruntime uploads telemetry to `mobile.events.data.microsoft.com` on networked
   hosts.

Set the same token and size limits on the client side (`authToken`, `maxBodyBytes`). Endpoints:
`GET /healthz`, `POST /v1/tokenize`, `POST /v1/score`.

A test client that sends a body and then closes the connection (`Connection: close`) can lose an
early `413` response. A server cannot guarantee delivery while the client still sends and then
closes. The product clients (undici and httpx) keep the connection, so they receive the `413`.

### Warning: do not enable `NODE_USE_ENV_PROXY` for sidecar traffic

The Python clients ignore proxy environment variables. Node `fetch` honours `HTTP_PROXY` /
`HTTPS_PROXY` only when the host process sets `NODE_USE_ENV_PROXY` or installs a global dispatcher.
Do not enable either for the process that talks to the sidecar: prompt text would be routed through
that proxy. The safe configuration is to leave `NODE_USE_ENV_PROXY` unset and install no global
dispatcher in that process. If you must enable it anyway, `NO_PROXY` has to list the sidecar host
(and every other internal inguard endpoint), and you must verify with a proxy log that no sidecar
request goes through it.

## Web consumers: harden rendered markdown

`checkOutput` and `decideOutput` (server side) catch disallowed URLs, images and secrets in model
output, and `sanitizeMarkdownText` cleans markdown text. For browser rendering, also add
`rehype-harden` **>= 1.1.9** to your markdown pipeline so a missed exfiltration URL still cannot
load:

```tsx
import ReactMarkdown from 'react-markdown';
import { harden } from 'rehype-harden';   // >= 1.1.9

<ReactMarkdown
  rehypePlugins={[[harden, {
    defaultOrigin: 'https://app.example.com',
    allowedLinkPrefixes: ['https://app.example.com/', 'https://docs.example.com/'],
    allowedImagePrefixes: ['https://app.example.com/assets/'],
    allowDataImages: false,
  }]]}
>
  {safeText}
</ReactMarkdown>
```

Keep the link/image allow-lists equal to the URL policy in your inguard `output.urls` settings.

## Fail-open settings

`on_detector_error` and `channel_error_overrides` decide what happens when a detector fails. The
default is `hold`. Setting either to a fail-open action (`pass`, `audit`, `mark`) lets an attacker
bypass detection entirely when they can induce detector errors. Examples are a judge refusal or
timeout, an oversized input that triggers `sidecar_413`, and an input crafted to make the sidecar
slow. Use fail-open only for channels where an undetected injection is acceptable. Keep `hold` for
everything that can reach tools or sensitive data.

## Policy files and error messages

Both runtimes load the same policy and rule-pack YAML through one strict subset. Text outside it
is rejected. Examples:

- a `%` directive line, a `...` line, or a line that starts with `? ` or `: `;
- a block scalar, a multi-line quoted scalar, or a non-empty flow collection;
- an anchor, an alias, or a tag;
- a tab or other control character;
- more than 64 nested collections.

The CHANGELOG `0.2.0` item 7 lists the full set. A policy that is a JSON object keeps its JSON
syntax.

Only the error code of a rejected policy or rule pack is stable (`policy_invalid`, or the loader
error class). The wording and the order of schema errors differ between the runtimes. Do not match
on message text.

## What v1 does not do

- The shipped `default-v1` policy contains **no `stop` action**: findings result in `pass`, `audit`,
  `mark` or `hold`. Enabling `stop` for a conversation type is a consumer policy decision and needs
  a measurement first (PROT-001: recall and false-positive rate on your own traffic).
- It is not a complete defense: it reduces, and makes auditable, the injection risk of untrusted
  text; keep least-privilege tools, output checks and human approval for sensitive actions.
- Under `judge_coverage: flagged_windows`, the value of `default-v1`, the judge reads only the windows
  that a rule or the prefilter flags. An attack that neither flags passes (SEC-21). The type
  `strict_review` sends every window to the judge, at the cost of more judge calls.
- It ships no model weights, no hosted service and no persistence: you own the sidecar mirror, the
  LLM transport and the audit storage.
- There is no hard latency guarantee; `scripts/run-parity.mjs` only reports telemetry.

See [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) for the current limitations (published with each
release).

## Development

```sh
npm ci && npm run build && npm test                        # TypeScript (Node >= 22)
python -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r scripts/requirements-pip.lock   # first: pip's own TLS roots
.venv/bin/python -m pip install -e '.[sidecar,dev]'
.venv/bin/python -m pytest
bash scripts/smoke-install-ts.sh && bash scripts/smoke-install-py.sh   # isolated install smoke
```

CI (`.github/workflows/ci.yml`) runs the release gates: schemas and asset pins, both runtimes,
isolated installs, dual rule linting, cross-runtime parity, dependency advisories, an offline
`promptfoo 0.126.0` run behind a deny proxy, and the sidecar container smoke test.
